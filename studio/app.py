"""只监听回环地址。浏览器只可提交有限参数，不能访问目录树、执行任意命令。"""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import unquote,urlsplit,quote
import secrets,threading,mimetypes,webbrowser,os,re,traceback
from press import *
import agent,shutil,providers,voice
import socket
R=ROOT/'runtime';R.mkdir(exist_ok=True)
TOKEN=secrets.token_urlsafe(24)
mutex=threading.Lock()
jobs={}
pack_lock=threading.Lock()
API_KEY=secrets.token_urlsafe(36)
API_PREFIX='/api/v1'
def start_job(d,public=False):
    if not isinstance(d,dict):raise ValueError('需要 JSON 对象。')
    mode=d.get('mode','ai')
    if not isinstance(mode,str) or mode not in (('ai','export') if public else ('ai','local')):
        raise ValueError('无此工作模式。')
    allowed={'mode','base'}
    if mode=='ai':allowed.update(('message','history','fresh','chat_profile','image_profile'))
    if mode=='local':allowed.add('plan')
    if set(d)-allowed:raise ValueError('存在未支持字段。接口仅接受已配置的模型 ID。')
    d['mode']=mode
    base=d.get('base','')
    if not isinstance(base,str):raise ValueError('base 需要样稿或作品编号字符串。')
    if base:
        if not (directory(base)/'设计参数.json').is_file():raise ValueError('未找到引用的设计。')
        if len(base)==16 and not (directory(base)/'全部文件.zip').is_file():raise ValueError('引用的作品尚未完成。')
        if read(base).get('version',1)<2:raise ValueError('旧版记录仅供存档，请从新版样稿开始。')
    elif mode!='ai':raise ValueError('离线导出需要指定 base。')
    if mode=='ai':
        if not isinstance(d.get('message'),str) or not d['message'].strip() or len(d['message'])>480:
            raise ValueError('message 应为 1 至 480 个字符。')
        if type(d.get('fresh',False))!=bool:raise ValueError('fresh 需为布尔值。')
        history=d.get('history',[])
        if not isinstance(history,list) or len(history)>4 or any(not isinstance(h,list) or len(h)!=2 or not all(isinstance(t,str) and len(t)<=1600 for t in h) for h in history):
            raise ValueError('history 最多为四组 [问题,答复]。')
        try:json.dumps([d['message'],history],ensure_ascii=False).encode('utf8')
        except UnicodeError:raise ValueError('请发送完整的 UTF-8 文本。') from None
        d['_chat']=providers.resolve(d.get('chat_profile','codex'),'chat')
        d['_image']=providers.resolve(d.get('image_profile','codex'),'image')
    if not mutex.acquire(False):return None
    id=secrets.token_hex(8)
    try:
        if len(jobs)>=100:jobs.pop(next(iter(jobs)))
        jobs[id]=dict(id=id,status='running',step='准备画布')
        threading.Thread(target=make,args=(id,d),daemon=True).start()
    except Exception:
        jobs.pop(id,None);mutex.release();raise
    return id
def progress_for(id):
    if not re.fullmatch('[0-9a-f]{16}',id):raise KeyError()
    if id in jobs:return dict(jobs[id])
    if (directory(id)/'全部文件.zip').is_file():
        return dict(id=id,status='done',result=read(id),step='已完成',archive=f'{API_PREFIX}/jobs/{id}/archive')
    raise KeyError()


def directory(id):
    if re.fullmatch('[1234]',id):return ROOT/'samples'/id
    if re.fullmatch('[0-9a-f]{16}',id):return R/id
    raise ValueError('无此作品')
def read(id):
    return json.loads((directory(id)/'设计参数.json').read_text('utf8'))
def make(id,d):
    job=jobs[id]
    try:
        old=read(d['base'])['plan'] if d.get('base') else None
        if d['mode']=='ai':
            planner=d['_chat'];painter=d['_image']
            job['step']=planner.id+' 正在理解主题'
            if not d.get('message','').strip():raise ValueError('请先输入主题或修改意见')
            plan=agent.chat(d['message'],old,d.get('history',[]),bool(d.get('fresh')),planner)
            if plan.get('action')=='答疑':
                job.update(answer=plan['reply'],run=plan['run'],step='已答复',status='done')
                return
            job.update(design=plan['reply'],receipt=plan['run'])
            prepare(plan,old,lambda msg:job.update(step=msg),painter)
            engine=planner.label()
        elif d['mode']=='export':
            plan=old;engine='离线复用 · '+read(d['base'])['engine'][:120]
        else:
            if not old:raise ValueError('先载入一份样稿')
            # 本地调参只允许调整当前项目可控的排版字段。
            plan={key:old[key] for key in ('scene','theme','motif','extra','assets','A','B','C') if key in old}
            for k in 'ABC':
                plan[k].update(color=d['plan'][k]['color'],caption=d['plan'][k]['caption'])
            if plan['scene'] in ['街巷','江景','巴公','月门']:
                for key in ['motif','extra']:
                    if d['plan'][key] not in agent.ICONS[:10]:raise ValueError('该主题不支持此图标')
                    plan[key]=d['plan'][key]
            validate(plan);engine='本机参数排版 · AI 图形库'
            plan['reply']='已更新题词和配色，原稿也帮你留着。'
        result=build(plan,directory(id),engine,lambda v:job.update(step=v))
        job.update(result=result,step='已完成',status='done',archive=f'{API_PREFIX}/jobs/{id}/archive')
    except Exception as ex:
        with (R/'debug.log').open('a',encoding='utf8') as log:traceback.print_exc(file=log)
        reason=str(ex)[:180] if isinstance(ex,ValueError) else '任务未完成，请检查网络、磁盘空间及本机字体，详情见 runtime/debug.log。'
        job.update(status='failed',error=reason,step='未完成')
    finally:mutex.release()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def setup(self):
        super().setup()
        self.connection.settimeout(45)
    def render(self,csrf,admin=False,guest=False):
        html=(ROOT/'studio/index.html').read_text('utf-8-sig')
        html=html.replace('__KEY__',csrf).replace('__ADMIN__',str(admin and not guest).lower()).replace('__GUEST__',str(guest).lower())
        return self.send(html.encode('utf8'),'text/html; charset=utf-8')
    def speech(self):
        if self.headers.get_content_type()!='application/octet-stream':
            return self.send(dict(error='需要麦克风录音。'),code=415)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=voice.MAX_BYTES:return self.send(dict(error='一次最多录 30 秒。'),code=413)
            if size%2:return self.send(dict(error='请重新录制完整的音频。'),code=400)
            audio=self.rfile.read(size)
            if len(audio)!=size:return self.send(dict(error='音频传输中断，请重新录制。'),code=400)
            result=voice.transcribe(audio)
            return self.send({'text':result})
        except voice.VoiceError as ex:return self.send(dict(error=str(ex)),code=422)
        except (ValueError,ConnectionError,socket.timeout):return self.send(dict(error='录音没有完整收到，请重试。'),code=400)
    def script(self,path):
        if path not in ('/capture.js','/listen.js'):raise KeyError()
        return self.send((ROOT/'studio'/path[1:]).read_text('utf-8-sig').encode('utf8'),'text/javascript; charset=utf-8')
    def send(self,data,kind='application/json; charset=utf-8',name=None,code=200):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code);self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Permissions-Policy','microphone=(self), camera=(), geolocation=()')
        self.send_header('Content-Security-Policy',"frame-ancestors 'none'; default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:")
        if name:self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+quote(name))
        try:self.end_headers();self.wfile.write(data)
        except ConnectionError:pass
    def good(self):return self.headers.get('Host')=='127.0.0.1:'+str(self.server.server_port)
    def api(self,path):
        auth=self.headers.get('Authorization','')
        if 'Origin' in self.headers or not secrets.compare_digest(auth.encode('utf8'),('Bearer '+API_KEY).encode()):
            return self.send(dict(error='仅允许带有效本机令牌的脚本请求。'),code=401)
        try:
            if self.command=='GET':
                if path==API_PREFIX+'/models':return self.send(providers.catalog())
                if path==API_PREFIX+'/schema':return self.send(agent.PLAN)
                if path==API_PREFIX+'/openapi.json':
                    spec=json.loads((ROOT/'openapi.json').read_text('utf-8-sig'))
                    spec['servers'][0]['variables']['port']['default']=str(self.server.server_port)
                    return self.send(spec)
                preview=re.fullmatch(r'/api/v1/jobs/([a-f0-9]{16})/proofs(?:/([ABC])/(card|back|bag|mag)/(diagram[.]png|lines[.]png|lines[.]pdf))?',path)
                if preview:
                    id,k,face,fmt=preview.groups()
                    progress_for(id)
                    if not (directory(id)/'全部文件.zip').is_file():return self.send(dict(error='任务尚未出稿或仅有文字答复。'),code=409)
                    name=single.PROOF_PACK if not k else single.names(k,face)[{'diagram.png':0,'lines.pdf':1,'lines.png':2}[fmt]]
                    return self.serve_file(directory(id)/name,id,True)
                match=re.fullmatch(r'/api/v1/jobs/([a-f0-9]{16})(/archive)?',path)
                if match:
                    id=match[1];value=progress_for(id)
                    if not match[2]:return self.send(value)
                    file=directory(id)/'全部文件.zip'
                    if not file.exists():return self.send(dict(error='任务尚未出稿或仅有文字答复。'),code=409)
                    return self.serve_file(file,id,True)
            elif self.command=='POST' and path==API_PREFIX+'/jobs':
                if self.headers.get_content_type()!='application/json':return self.send(dict(error='需要 application/json。'),code=415)
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=36000:return self.send(dict(error='请求大小无效。'),code=413)
                body=json.loads(self.rfile.read(length).decode('utf-8-sig'))
                id=start_job(body,public=True)
                if not id:return self.send(dict(error='工作室忙，本次请求未提交。'),code=409)
                return self.send(dict(id=id,status='running',poll=API_PREFIX+'/jobs/'+id),code=202)
        except (UnicodeError,json.JSONDecodeError,RecursionError):return self.send(dict(error='请提交 UTF-8 JSON。'),code=400)
        except (OSError,KeyError):return self.send(dict(error='未找到对应记录。'),code=404)
        except ValueError as exc:return self.send(dict(error=str(exc)[:140]),code=400)
        return self.send(dict(error='接口不存在。'),code=404)
    def serve_file(self,f,id,download):
        size=f.stat().st_size
        kind=mimetypes.guess_type(f.name)[0] or 'application/octet-stream'
        self.send_response(200);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(size))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control','no-store')
        if f.suffix not in ['.png','.pdf'] or download:
            filename=f.name
            if f.suffix=='.zip':
                suffix='-12张单品出血图.zip' if f.name==single.PROOF_PACK else '-三款全套.zip'
                filename=read(id)['plan']['theme']+suffix
            self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+quote(filename))
        self.end_headers()
        with f.open('rb') as buf:
            try:shutil.copyfileobj(buf,self.wfile,1024*512)
            except ConnectionError:pass


    def do_GET(self):
        if not self.good():return self.send({},code=403)
        u=unquote(urlsplit(self.path).path)
        try:
            if u in ('/capture.js','/listen.js'):return self.script(u)
            if u.startswith(API_PREFIX+'/'):return self.api(u)
            if u=='/providers':return self.send(providers.catalog())
            if u=='/help/config':
                return self.send((ROOT/'模型接口.example.json').read_bytes(),'application/json; charset=utf-8','模型接口.example.json')
            if u=='/help/api':
                return self.send((ROOT/'API接入说明.md').read_text('utf-8-sig').encode('utf8'),'text/plain; charset=utf-8')
            if u=='/':
                return self.render(TOKEN,admin='manage=1' in urlsplit(self.path).query.split('&'))
            if u=='/library':
                items=[]
                for f in sorted(R.glob('*/设计参数.json'),key=lambda x:x.stat().st_mtime,reverse=True):
                    if re.fullmatch('[0-9a-f]{16}', f.parent.name) and (f.parent/'全部文件.zip').exists():
                        data=read(f.parent.name);items.append([f.parent.name,data['plan']['theme'],data['created'],data.get('version',1)])
                return self.send(dict(colors=agent.COLORS,icons=agent.ICONS,scenes=agent.SCENES,items=items,refs=SOURCES))
            a=u.split('/')
            if a[1]=='job':return self.send(progress_for(a[2]))
            if a[1]=='version':return self.send(dict(version=5,api='v1',active=mutex.locked()))
            if a[1]=='data':return self.send(read(a[2]))
            if a[1]=='files' and len(a)==4 and re.fullmatch(r'[\w\-]+\.(png|pdf|csv|json|txt|zip)',a[3]):
                f=directory(a[2])/a[3]
                if a[3]==single.PROOF_PACK and not f.exists():
                    with pack_lock:
                        if not f.exists():single.save_diagrams(f.parent)
                if a[3]=='全部文件.zip' and a[2] in ('1','2','3','4') and not f.exists():
                    with pack_lock:
                        if not f.exists():save_zip(f.parent)
                return self.serve_file(f,a[2],'?' in self.path)
        except (OSError,ValueError,KeyError,IndexError):pass
        self.send(dict(error='暂时找不到这份设计，请刷新后从我的设计重新打开。'),code=404)
    def do_POST(self):
        if not self.good():return self.send({},code=403)
        if self.path.startswith(API_PREFIX+'/'):return self.api(urlsplit(self.path).path)
        if self.headers.get('X-Session')!=TOKEN or self.headers.get('Origin')!='http://'+self.headers['Host']:return self.send({},code=403)
        if self.path=='/speech':return self.speech()
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<36000:raise ValueError('输入过长')
            d=json.loads(self.rfile.read(size))
            if self.path=='/status':return self.send(dict(model=agent.check()))
            if self.path=='/folder':
                directory_id=directory(d['id']);read(d['id']);os.startfile(str(directory_id));return self.send({})
            if self.path!='/make':raise ValueError('参数无效')
            id=start_job(d)
            if not id:return self.send(dict(error='正在制作另一组作品，请稍后再试。'),code=409)
            return self.send(dict(id=id))
        except Exception as e:self.send(dict(error=str(e)[:180]),code=400)
if __name__=='__main__':
    ThreadingHTTPServer.allow_reuse_address=False
    for port in range(21822,21842):
        try:server=ThreadingHTTPServer(('127.0.0.1',port),Handler);break
        except OSError:continue
    else:raise RuntimeError('端口占用')
    url='http://127.0.0.1:'+str(port)+'/'
    (R/f'local-api-{port}.token').write_text(API_KEY,'ascii')
    (R/'local.url.txt').write_text(url)
    print('江岸寄物  '+url+'   关闭此窗口即可停止服务。',flush=True)
    if '--open' in sys.argv:webbrowser.open(url)
    server.serve_forever()



