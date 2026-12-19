"""本机回环协议自检。仅在临时副本启用模拟接口，不读取真实模型配置、不运行 Codex。"""
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
from PIL import Image
import subprocess as sp,os,sys,json,zipfile,shutil,tempfile,threading,base64,io,secrets,time,hashlib
from urllib.parse import quote
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'studio'))
import providers
PLAN=json.loads((ROOT/'samples/4/设计参数.json').read_text('utf8'))['plan']
PLAN.pop('run',None)
KEY=secrets.token_urlsafe(24)
CALLS=[]
REQ={'chat_profile':'chat','image_profile':'draw'}
IMAGES=[]
for color in ('#437259','#364878','#924030'):
    f=io.BytesIO();Image.new('RGB',(1024,1024),color).save(f,'PNG')
    IMAGES.append(base64.b64encode(f.getvalue()).decode('ascii'))
class Fixture(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def respond(self,data,code=200):
        raw=json.dumps(data,ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        if code==302:self.send_header('Location','/forbidden')
        self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers()
        self.wfile.write(raw)
    def do_GET(self):
        CALLS.append(('redirect','',''));self.respond({},400)
    def do_POST(self):
        assert self.headers.get('Authorization')=='Bearer '+KEY
        body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        m=body.get('model','');CALLS.append((self.path,m,body))
        if self.path=='/v1/chat/completions':
            assert body['stream'] is False
            assert KEY not in json.dumps(body)
            if m=='unavailable':return self.respond({'error':KEY},503)
            if m=='redirect':return self.respond({},302)
            if m=='wrong':return self.respond({'model':'other'})
            if m=='malformed':return self.respond({'choices':[{'message':{'content':'{}'}}]})
            if m=='echo':return self.respond({'error':KEY})
            if m=='json-schema':
                assert body['response_format']['json_schema']['strict'] is True
            elif m=='prompt-only':assert 'response_format' not in body
            else:assert body['response_format']=={'type':'json_object'}
            msg=body['messages'][1]['content'].split('\n')[-1]
            prompt=json.loads(msg);query=prompt['input']
            p=json.loads(json.dumps(PLAN))
            if '问' in query or '出血' in query:
                p.update(action='答疑',reply='模拟答复，出血是裁切线外多印的一圈。')
            elif '改题词' in query:
                assert prompt['current']['theme']=='黄鹤楼'
                p['B']['caption']='江月照归鹤';p['A']['caption']='不可修改我'
            elif '三款' in query:
                time.sleep(0.25)
            return self.respond({'model':m,'choices':[{'message':{'content':json.dumps(p,ensure_ascii=False)}}]})
        assert self.path=='/v1/images/generations'
        assert body['size']=='1024x1024' and body['n']==1 and '黄鹤楼' in body['prompt']
        assert set(body)=={'size','prompt','n','model','response_format'} and body['response_format']=='b64_json'
        if m=='link':return self.respond({'data':[{'url':'http://127.0.0.1/forbidden'}]})
        if m=='broken':return self.respond({'data':[{'b64_json':'AA=='}]})
        idx=(len([x for x in CALLS if x[1]=='illustrator'])-1)%3
        self.respond({'model':m,'data':[{'b64_json':IMAGES[idx]}]})

def configs(addr):
    chat=dict(kind='chat',model='designer',base_url=addr,key_env='JIANGAN_TEST_KEY',cost='local_free',approved=True,enabled=True,format='json_object',timeout=10)
    image=dict(chat,kind='image',model='illustrator',size='1024x1024',format='b64_json')
    profiles={'chat':chat,'draw':image,'schema':dict(chat,model='json-schema',format='json_schema'),
              'prompt':dict(chat,model='prompt-only',format='prompt'),'missing':dict(chat,key_env='JIANGAN_TEST_ABSENT'),
              'closed':dict(chat,enabled=False),'metered':dict(chat,cost='paid'),'pending':dict(chat,approved=False)}
    for key in ('wrong','unavailable','redirect','malformed','echo'):profiles[key]=dict(chat,model=key)
    for key in ('link','broken'):profiles[key]=dict(image,model=key)
    for bad in [dict(chat,approved=False),dict(chat,enabled=False),dict(chat,cost='metered'),dict(chat,key='literal'),
                dict(chat,base_url='https://remote.example/v1'),dict(chat,base_url='http://remote.example/v1',cost='included'),
                dict(chat,base_url='https://invalid:pass@provider.example/v1',cost='included'),dict(chat,key_env='OTHER_KEY'),
                dict(chat,base_url=addr+'?extra=1'),dict(chat,model='CHANGE_ME')]:
        try:providers._parse('bad',bad)
        except providers.ModelError:continue
        raise AssertionError('非法模型配置被接受')
    assert providers._parse('included',dict(chat,cost='included',base_url='https://provider.example/v1')).scope=='included'
    return dict(profiles=profiles)

def ui(url):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pp:
        b=pp.chromium.launch(channel='chrome',headless=True)
        page=b.new_page(viewport={'width':1366,'height':820})
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(url+'?manage=1');page.locator('#title').filter(has_text='黄鹤楼').wait_for()
        page.locator('.modelBtn').click()
        assert page.locator('#route_chat').input_value()=='codex'
        page.select_option('#route_chat','chat');page.select_option('#route_image','draw')
        assert page.locator('#route_chat option[value=missing]').is_disabled()
        page.locator('#dialogbody .primary').click()
        page.fill('#prompt','出血是什么？');page.click('#send')
        page.locator('#messages').filter(has_text='模拟答复').wait_for(timeout=12000)
        assert page.locator('#tabs button.on').inner_text()=='印刷与出血'
        page.locator('.modelBtn').click();page.get_by_text('恢复 Codex',exact=True).click()
        page.locator('#dialogbody .primary').click()
        assert '模拟答复' not in page.locator('#messages').inner_text()
        page.reload();page.locator('#title').filter(has_text='黄鹤楼').wait_for()
        page.locator('.modelBtn').click();assert page.locator('#route_image').input_value()=='codex'
        assert not errors,errors
        b.close()
    print('PASS 浏览器模型切换、问答、恢复默认和历史隔离',flush=True)

def exercise(root,proc,env):
    line=proc.stdout.readline().decode('utf-8')
    if not line:raise RuntimeError('服务未启动')
    url=line.split()[1];port=url.rstrip('/').split(':')[-1]
    token=(root/'runtime'/f'local-api-{port}.token').read_text('ascii')
    op=build_opener(ProxyHandler({}))
    def request(path,body=None,code=200,auth=True,headers=None):
        h={'Content-Type':'application/json'}
        if auth:h['Authorization']='Bearer '+token
        if headers:h.update(headers)
        req=Request(url+path,headers=h,data=json.dumps(body,ensure_ascii=False).encode() if body is not None else None)
        try:r=op.open(req,timeout=60)
        except HTTPError as ex:r=ex
        with r:
            raw=r.read()
            assert KEY.encode() not in raw and token.encode() not in raw
            assert r.code==code,(r.code,code,path,raw[:240])
            return json.loads(raw) if r.headers.get_content_type()=='application/json' else raw
    prefix='api/v1/jobs'
    def start(b):return request(prefix,b,202)['id']
    def wait(j,fail=None):
        stop=time.monotonic()+145
        while time.monotonic()<stop:
            obj=request(prefix+'/'+j)
            if obj['status']=='running':time.sleep(.12);continue
            if fail:assert obj['status']=='failed' and fail in obj['error'],obj.get('error')
            else:assert obj['status']=='done',obj.get('error')
            return obj
        raise TimeoutError(j)
    assert request('version')['version']==5
    request('api/v1/models',code=401,auth=False)
    request('api/v1/models',code=401,headers={'Origin':'http://localhost'})
    request('api/v1/jobs/0000000000000000',code=404)
    request('runtime/local-api-'+port+'.token',code=404)
    request(quote('模型接口.local.json'),code=404)
    assert request('api/v1/openapi.json')['servers'][0]['variables']['port']['default']==port
    assert all(not p['enabled'] for p in request('help/config')['profiles'].values())
    assert b'api/v1' in request('help/api')
    catalog=request('api/v1/models')
    assert catalog['defaults']==dict(chat='codex',image='codex')
    assert not any(x['id'] in ('pending','closed','metered') for x in catalog['profiles'])
    assert all(x['ready'] is False for x in catalog['profiles'] if x['id']=='missing')
    assert all(x not in json.dumps(catalog) for x in ('JIANGAN_TEST_KEY','127.0.0.1','base_url','key_env'))
    assert 'A' in request('api/v1/schema')['properties']
    request(prefix,{},415,headers={'Content-Type':'text/plain'})
    for body in ({},{'base':'4','mode':'local'},{'mode':'export','base':'../4'},{'message':'a','key':'xx'},
                 {'message':'a','base_url':'http://127.0.0.1/'},{'message':'a','fresh':'false'},{'message':'a','history':[123]},
                 {'message':'a','image_profile':'chat'},{'message':'x'*481},{'message':'a','base':4}):
        request(prefix,body,400)
    for x in ('pending','closed','missing','undefined','metered','draw'):
        request(prefix,dict(message='x',chat_profile=x),400)
    assert not CALLS
    print('PASS 认证、跨站拦截、配置授权、密钥隔离、调用字段与模型用途',flush=True)
    for mock,err in [('wrong','模型 ID'),('unavailable','503'),('redirect','302'),('malformed','设计 JSON'),('echo','凭据')]:
        count=len(CALLS);wait(start(dict(REQ,message='问',chat_profile=mock)),err)
        assert len(CALLS)==count+1
    for mock in ('link','broken'):
        count=len(CALLS)
        wait(start(dict(REQ,message='黄鹤楼',image_profile=mock,fresh=True)),'b64_json')
        assert len(CALLS)==count+2
    for mock in ('chat','schema','prompt'):
        j=start(dict(REQ,message='问出血是什么',chat_profile=mock))
        answer=wait(j);assert '模拟答复' in answer['answer'] and 'archive' not in answer
        request(prefix+'/'+j+'/archive',code=409)
    print('PASS 三种对话协议、拒绝重定向和错误响应、无重试、无降级、纯答疑',flush=True)
    before=len(CALLS);job=start(dict(REQ,message='黄鹤楼三款',fresh=True))
    request(prefix,dict(mode='export',base='4'),409)
    result=wait(job)['result'];assert len(CALLS)==before+4
    assert [q[1] for q in CALLS[before:]]==['designer','illustrator','illustrator','illustrator']
    assert result['plan']['run']['profile']=='chat' and result['engine']=='chat / designer'
    assert all(v['model']=='illustrator' for v in result['artCredits'].values())
    assert len(result['checks'])==12
    for v in result['checks']:
        assert v['color']=='DeviceCMYK' and v['native']>=(150 if v['kind']=='bag' else 300)
        assert v['bleed']==(5 if v['kind']=='mag' else 3)
    assert len(set(result['plan']['assets'].values()))==3
    z=request(prefix+'/'+job+'/archive')
    single_path=prefix+'/'+job+'/proofs'
    with zipfile.ZipFile(io.BytesIO(request(single_path))) as images:
        assert not images.testzip() and len(images.namelist())==12
        assert request(single_path+'/A/card/diagram.png')==images.read('A-明信片正面-出血尺寸图.png')
    assert request(single_path+'/B/back/lines.png')==(root/'runtime'/job/'B-明信片背面-原尺寸标线.png').read_bytes()
    assert request(single_path+'/C/mag/lines.pdf')==(root/'runtime'/job/'C-冰箱贴-原尺寸标线.pdf').read_bytes()
    request(single_path+'/D/card/diagram.png',code=404)
    request(single_path+'/A/bag/lines.pdf',code=401,auth=False)
    with zipfile.ZipFile(io.BytesIO(z)) as package:
        assert not package.testzip() and len(package.namelist())==87
        assert len([n for n in package.namelist() if n.endswith('-出血尺寸图.png')])==12
        assert len([n for n in package.namelist() if n.endswith('-原尺寸标线.pdf')])==12
        assert len([n for n in package.namelist() if n.endswith('-原尺寸标线.png')])==12
        assert len([n for n in package.namelist() if n.startswith('02 ') and n.count('/')==1 and n.endswith('.pdf')])==9
        for n in package.namelist():
            if n.endswith(('.json','.csv','.txt')):
                text=package.read(n)
                assert not any(v in text for v in [KEY.encode(),token.encode(),b'JIANGAN_TEST_KEY',b'127.0.0.1'])
        assert b'illustrator' in package.read('05 来源与复用/素材来源表.csv')
    print('PASS 模拟对话 → 3 次 1024 方图 → 9 份 CMYK 印稿、12 页核验、12 张单品出血图与原尺寸标线、87 项 ZIP',flush=True)
    before=len(CALLS)
    edited=wait(start(dict(REQ,message='只给 B 改题词',base=job)))['result']
    assert edited['plan']['B']['caption']=='江月照归鹤' and edited['plan']['A']==result['plan']['A']
    assert edited['plan']['assets']==result['plan']['assets'] and len(CALLS)==before+1
    print('PASS 修改 B 款保留 A、C 和原画，不额外画图',flush=True)
    def client(*args):
        p=sp.run([sys.executable,'-B','调用工作室.py',*args],cwd=root,env=env,capture_output=True,timeout=155)
        assert p.returncode==0,p.stderr.decode('utf8',errors='replace')[:400]
        return p.stdout.decode('utf8')
    assert json.loads(client('--models'))==catalog
    assert json.loads(client('--schema'))['type']=='object'
    assert job in client('--job',job,'--download')
    assert hashlib.sha256((root/'runtime'/'downloads'/(job+'.zip')).read_bytes()).digest()==hashlib.sha256(z).digest()
    assert '模拟答复' in client('--message','问出血','--chat-profile','chat','--image-profile','draw')
    before=len(CALLS)
    assert '核验页数 12' in client('--export','--base','4') and len(CALLS)==before
    cli=sp.run([sys.executable,'-B','studio/press.py','--theme','问出血','--chat-profile','schema','--image-profile','draw'],cwd=root,env=env,capture_output=True,timeout=30)
    assert cli.returncode==0 and '模拟答复' in cli.stdout.decode('utf8')
    assert KEY.encode() not in (root/'runtime/debug.log').read_bytes()
    print('PASS 命令行、离线复刻、下载哈希和日志脱敏',flush=True)
    if '--ui' in sys.argv:ui(url)

def main():
    runtime=ROOT/'runtime';runtime.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=runtime,prefix='api-check-') as folder:
        root=Path(folder)
        shutil.copytree(ROOT/'studio',root/'studio',ignore=shutil.ignore_patterns('__pycache__','*.local.json','*.token'))
        for doc in ['调用工作室.py','API接入说明.md','模型接口.example.json','openapi.json']:
            shutil.copyfile(ROOT/doc,root/doc)
        (root/'samples'/'4').mkdir(parents=True)
        for f in (ROOT/'samples'/'4').iterdir():
            if f.name=='设计参数.json' or f.suffix=='.png' and f.name.endswith(('-show.png','-card.png','-proof.png','-出血尺寸图.png','-原尺寸标线.png')):
                shutil.copyfile(f,root/'samples'/'4'/f.name)
        with (root/'studio'/'agent.py').open('a',encoding='utf8') as out:
            out.write('\n\ndef check():\n    raise ValueError("模拟测试关闭真实模型")\n')
        with ThreadingHTTPServer(('127.0.0.1',0),Fixture) as fake:
            threading.Thread(target=fake.serve_forever,daemon=True).start()
            conf=configs('http://127.0.0.1:'+str(fake.server_port)+'/v1')
            (root/'模型接口.local.json').write_text(json.dumps(conf),'utf8')
            env=dict(os.environ,PYTHONUTF8='1',JIANGAN_TEST_KEY=KEY)
            env.pop('JIANGAN_TEST_ABSENT',None)
            proc=sp.Popen([sys.executable,'-B','studio/app.py'],cwd=root,env=env,stdout=sp.PIPE,creationflags=0x08000000)
            try:exercise(root,proc,env)
            finally:proc.terminate();proc.wait(timeout=20);proc.stdout.close();fake.shutdown()
    print('ALL PASS · 仅使用 127.0.0.1 的临时模拟服务')
if __name__=='__main__':main()
