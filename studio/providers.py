"""模型出口。只读取本机主动启用的静态配置，客户端不能传地址、请求头或密钥。"""
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from dataclasses import dataclass,field
from PIL import Image
import os,json,re,hashlib,base64,io,time

ROOT=Path(__file__).resolve().parents[1]
SETTINGS=ROOT/'模型接口.local.json'
NATIVE='codex'
PIN='gpt-6.3-astra'
LIMITS={'chat':512*1024,'image':32*1024*1024}
ROUTES={'chat':'/chat/completions','image':'/images/generations'}
class ModelError(ValueError):pass

@dataclass(frozen=True)
class Profile:
    id:str
    kind:str
    model:str
    scope:str
    url:str=field(default='',repr=False)
    key_env:str=field(default='',repr=False)
    fmt:str=''
    size:str=''
    timeout:int=120
    def public(self):
        return dict(id=self.id,kind=self.kind,model=self.model,scope=self.scope,
                    ready=not self.key_env or bool(os.environ.get(self.key_env)))
    def label(self):
        return 'Codex '+PIN+' / high' if self.id==NATIVE else self.id+' / '+self.model

def _load():
    if not SETTINGS.is_file():return {}
    try:
        data=json.loads(SETTINGS.read_text('utf-8-sig'))
        if set(data)!= {'profiles'} or not isinstance(data['profiles'],dict):raise ValueError()
        return data['profiles']
    except (UnicodeError,OSError,ValueError,TypeError,RecursionError):
        raise ModelError('模型接口.local.json 格式错误，请与示例比较。') from None

def _parse(name,d):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,39}',name) or name.lower()==NATIVE:
        raise ModelError('配置 ID 请用英文、数字、下划线或短横线，codex 为保留名称。')
    if not isinstance(d,dict) or d.get('enabled') is not True or d.get('approved') is not True:
        raise ModelError('该模型未启用或尚未确认授权。')
    if set(d)-{'kind','model','enabled','approved','cost','key_env','format','size','timeout','base_url'}:
        raise ModelError('模型配置有未知字段。密钥请仅通过 key_env 指定环境变量名。')
    kind=d.get('kind');model=d.get('model','');key=d.get('key_env','')
    if kind not in ('chat','image'):raise ModelError('模型用途须为 chat 或 image。')
    if not isinstance(model,str) or model=='CHANGE_ME' or not re.fullmatch(r'[A-Za-z0-9_\u4e00-\u9fff][A-Za-z0-9_.@:/+\u4e00-\u9fff-]{0,149}',model):
        raise ModelError('请填写实际模型 ID。')
    if not isinstance(key,str) or key and not re.fullmatch(r'JIANGAN_[A-Z0-9_]{1,64}',key):
        raise ModelError('请填写 JIANGAN_ 开头的环境变量名称，不要在文件里写密钥。')
    raw=d.get('base_url')
    if not isinstance(raw,str) or not raw.isascii() or any(ord(c)<=32 or c in '\\#?%' for c in raw):
        raise ModelError('请填写纯净的模型服务根地址，不带凭据、参数或片段。')
    try:
        u=urlsplit(raw)
        if u.port==0 or u.username is not None or not u.hostname or '..' in u.path or not re.fullmatch(r'[A-Za-z0-9./_~-]*',u.path):raise ValueError()
    except (ValueError,TypeError):raise ModelError('模型地址无效。') from None
    local=u.hostname in ('127.0.0.1','::1','localhost')
    if local:
        if d.get('cost')!='local_free' or u.scheme not in ('http','https'):raise ModelError('本机服务只允许已核实免费的 local_free。')
    elif u.scheme!='https' or d.get('cost')!='included' or u.hostname.endswith('.invalid') or not re.fullmatch(r'[A-Za-z0-9.-]+',u.hostname):
        raise ModelError('远端仅可接入已授权、确认套餐内且使用 HTTPS 的服务。禁止按量计费。')
    fmt=d.get('format','json_object' if kind=='chat' else 'auto')
    if fmt not in (('json_schema','json_object','prompt') if kind=='chat' else ('auto','b64_json')):
        raise ModelError('所选响应格式不适用于该用途。')
    size=d.get('size','')
    if not isinstance(size,str) or size and size not in ('1024x1024','1280x1280','1536x1536','2048x2048'):
        raise ModelError('生图尺寸请用 1024、1280、1536 或 2048 的方图，或留空。')
    timeout=d.get('timeout',120 if kind=='chat' else 360)
    if type(timeout)!=int or not 1<=timeout<=600:raise ModelError('timeout 需为 1 到 600 的整数秒。')
    return Profile(name,kind,model,'local' if local else 'included',raw.rstrip('/')+ROUTES[kind],key,fmt,size,timeout)

def resolve(name,kind):
    if name==NATIVE:return Profile(NATIVE,kind,PIN,'subscription')
    if not isinstance(name,str):raise ModelError('模型 ID 需为字符串。')
    p=_parse(name,_load().get(name))
    if p.kind!=kind:raise ModelError('模型用途不匹配，已取消调用。')
    if not p.public()['ready']:raise ModelError('模型密钥环境变量未配置，已暂停调用。')
    return p

def catalog():
    rows=[resolve(NATIVE,k).public() for k in ('chat','image')];issues=[]
    try:items=_load()
    except ModelError as ex:items={};issues.append(str(ex))
    for n,v in items.items():
        if isinstance(v,dict) and v.get('enabled') is False:continue
        try:rows.append(_parse(n,v).public())
        except ModelError as ex:issues.append(str(ex))
    return dict(defaults={'chat':NATIVE,'image':NATIVE},profiles=rows,issues=issues)

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None

def _post(p,body):
    headers={'Content-Type':'application/json','Accept':'application/json'}
    key=os.environ.get(p.key_env,'') if p.key_env else ''
    if p.key_env:
        if not key or not key.isascii() or any(ord(c)<33 or ord(c)>126 for c in key):
            raise ModelError('环境变量中的凭据缺失或格式无效。')
        headers['Authorization']='Bearer '+key
    # 禁用系统代理与重定向，避免配置的认证头随重定向流向其他域。
    try:
        req=Request(p.url,data=json.dumps(body,ensure_ascii=False).encode('utf8'),headers=headers,method='POST')
        limit=LIMITS[p.kind]
        with build_opener(ProxyHandler({}),_NoRedirect()).open(req,timeout=p.timeout) as response:
            raw=response.read(limit+1)
        if len(raw)>limit:raise ModelError('模型响应过大，已中止。')
        if key and len(key)>=8 and key.encode() in raw:raise ModelError('服务响应包含凭据信息，已拒绝写入。')
        data=json.loads(raw.decode('utf-8-sig'))
        if not isinstance(data,dict) or 'error' in data:raise ModelError('兼容服务返回了错误，未自动重试。')
        if 'model' in data and data['model']!=p.model:raise ModelError('返回的模型 ID 与指定值不符，停止处理。')
        return data
    except ModelError:raise
    except HTTPError as e:
        e.close()
        raise ModelError(f'模型服务返回 HTTP {e.code}。请核对模型 ID、授权和接口路径。') from None
    except (OSError,URLError,TimeoutError):raise ModelError('模型服务连接失败或超时，未切换模型。') from None
    except Exception:raise ModelError('模型服务未返回可识别的 JSON。') from None

def _shape(value,schema):
    if schema['type']=='object':
        if not isinstance(value,dict) or set(value)!=set(schema['properties']):return False
        return all(_shape(value[k],shape) for k,shape in schema['properties'].items())
    return isinstance(value,str) and len(value)<=1600 and ('enum' not in schema or value in schema['enum'])

def design(p,prompt,schema):
    contract='Only output one JSON object following this JSON Schema. No other text.\n'+json.dumps(schema,ensure_ascii=False)
    body={'model':p.model,'messages':[{'role':'system','content':contract},{'role':'user','content':prompt}],'stream':False}
    if p.fmt=='json_object':body['response_format']={'type':'json_object'}
    if p.fmt=='json_schema':body['response_format']={'type':'json_schema','json_schema':{'name':'DesignPlan','schema':schema,'strict':True}}
    t=time.monotonic()
    res=_post(p,body)
    try:
        content=res['choices'][0]['message']['content'].strip()
        if content.startswith('```') and content.endswith('```'):content=content[3:-3].removeprefix('json').strip()
        parsed=json.loads(content)
        if not _shape(parsed,schema):raise ValueError()
        raw=json.dumps(parsed,ensure_ascii=False).encode('utf8')
        token=os.environ.get(p.key_env,'') if p.key_env else ''
        if token and len(token)>=8 and token.encode('utf8') in raw:raise ValueError()
    except Exception:raise ModelError('对话服务未返回完整设计 JSON。请使用可输出结构化数据的模型。') from None
    parsed['run']={'model':p.model,'profile':p.id,'protocol':'chat/completions',
                   'seconds':round(time.monotonic()-t,1),'receipt':hashlib.sha256(content.encode()).hexdigest()[:16]}
    return parsed

def paint(p,prompt,dst,notify):
    body={'model':p.model,'prompt':prompt,'n':1}
    if p.size:body['size']=p.size
    if p.fmt=='b64_json':body['response_format']='b64_json'
    notify(p.id+' 正在绘制');t=time.monotonic()
    res=_post(p,body)
    try:
        if len(res['data'])!=1:raise ValueError()
        blob=base64.b64decode(res['data'][0]['b64_json'],validate=True)
        with Image.open(io.BytesIO(blob)) as im:
            if im.format not in ('PNG','JPEG','WEBP') or getattr(im,'n_frames',1)!=1:raise ValueError()
            w,h=im.size
            if w!=h or not 1024<=w<=4096:raise ModelError('印刷需要 1024 至 4096 像素的正方形主图。')
            im.load()
            # 仅保留图像像素。丢弃上游文件中的 EXIF、文本注释等附加数据。
            if im.mode=='RGB':
                new=Image.new('RGB',im.size);new.paste(im);new.save(dst,'PNG')
            else:
                rgba=im.convert('RGBA')
                white=Image.new('RGB',(w,h),'white')
                white.paste(rgba,mask=rgba.getchannel('A'))
                white.save(dst,'PNG')
    except ModelError:raise
    except Exception:raise ModelError('请返回一张有效图片的 data[0].b64_json，工作室不会跟随图片网址。') from None
    rec={'generator':p.id+' / images/generations','model':p.model,'prompt':prompt,
         'pixels':[w,h],'sha256':hashlib.sha256(dst.read_bytes()).hexdigest(),'elapsed':round(time.monotonic()-t,1)}
    dst.with_suffix('.json').write_text(json.dumps(rec,ensure_ascii=False,indent=2),'utf8')
    return rec

