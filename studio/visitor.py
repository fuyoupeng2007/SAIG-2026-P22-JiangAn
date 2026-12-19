"""面向受邀设计者的独立入口。仅在 127.0.0.1 监听，不转发工作室的管理接口。"""
from pathlib import Path
from urllib.parse import urlsplit,unquote
from http.cookies import SimpleCookie,CookieError
from http.server import ThreadingHTTPServer
from contextlib import contextmanager
import os,time,sys,json,re,sqlite3,secrets,hashlib,hmac,threading,subprocess as sp,shutil,webbrowser
import app as studio
from single import PROOF_PACK,save_diagrams
ROOT=studio.ROOT
STORE=ROOT/'runtime'/'visitors'
ID=r'[a-f0-9]{16}'
PAGE_SECRET=secrets.token_bytes(32)
INSTANCE_ID=secrets.token_hex(16)  # 仅核对当前转发目标，不用于访客认证
def digest(text):return hashlib.sha256(text.encode('utf8')).hexdigest()
def now():return int(time.time())
def csrf_for(sid):return hmac.new(PAGE_SECRET,sid.encode('ascii'),'sha256').hexdigest()
def project_allowed(value):return isinstance(value,str) and bool(re.fullmatch(r'(?:[1234]|[0-9a-f]{16})',value))
def session_file():return STORE/'visitors.sqlite3'
def init_store():
    STORE.mkdir(exist_ok=True,parents=True)
    # 访客工程与主人目录隔离。此程序为单独进程，不在主人服务中启用。
    studio.R=STORE/'designs'
    studio.R.mkdir(exist_ok=True)
    with db() as c:
        c.executescript("""
CREATE TABLE IF NOT EXISTS invite(hash TEXT PRIMARY KEY, expires INTEGER NOT NULL, remaining INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS visitor(sid TEXT PRIMARY KEY, invitation TEXT NOT NULL, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS design(id TEXT PRIMARY KEY, owner TEXT NOT NULL, created INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS owner_design ON design(owner,created);
CREATE TABLE IF NOT EXISTS counters(scope TEXT, kind TEXT, slot INTEGER, uses INTEGER, PRIMARY KEY(scope,kind,slot));
""")
        c.execute('DELETE FROM counters WHERE slot<?',(now()-2*86400,))
        c.execute('DELETE FROM visitor WHERE expires<?',(now(),))
        c.execute('DELETE FROM invite WHERE expires<?',(now(),))
@contextmanager
def db():
    c=sqlite3.connect(session_file(),timeout=7)
    try:
        with c:yield c
    finally:c.close()

def issue(hours=24,uses=8):
    key=secrets.token_urlsafe(32)
    with db() as c:
        c.execute('INSERT INTO invite VALUES (?,?,?)',(digest(key),now()+int(hours)*3600,uses))
    return key
def consume(key):
    if not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',key):return None
    invitation=digest(key);token=secrets.token_urlsafe(32)
    with db() as c:
        changed=c.execute('UPDATE invite SET remaining=remaining-1 WHERE hash=? AND expires>? AND remaining>0',(invitation,now())).rowcount
        if changed!=1:return None
        c.execute('INSERT INTO visitor VALUES(?,?,?)',(digest(token),invitation,now()+604800))
    return token
def belongs(sid,pid):
    if not project_allowed(pid):return False
    if len(pid)==1:return True
    with db() as c:
        return c.execute('SELECT 1 FROM design WHERE owner=? AND id=?',(sid,pid)).fetchone() is not None
def attach(sid,pid):
    with db() as c:c.execute('INSERT INTO design VALUES(?,?,?)',(pid,sid,now()))
def portfolio(sid):
    items=[]
    with db() as c:
        ids=c.execute('SELECT id FROM design WHERE owner=? ORDER BY created DESC LIMIT 100',(sid,)).fetchall()
    for (pid,) in ids:
        if not (studio.directory(pid)/'全部文件.zip').is_file():continue
        try:
            d=studio.read(pid)
            items.append([pid,d['plan']['theme'],d['created'],d['version']])
        except (OSError,KeyError,ValueError):continue
    return items
def take(scope,kind,period,limit):
    slot=now()//period*period
    with db() as c:
        n=c.execute('INSERT INTO counters VALUES(?,?,?,1) ON CONFLICT(scope,kind,slot) DO UPDATE SET uses=uses+1 WHERE uses<?',(scope,kind,slot,limit)).rowcount
        return n==1

class VisitorHandler(studio.Handler):
    server_version='Design'
    sys_version=''
    def fail(self,code,why='暂时无法打开这项内容。'):
        return self.send(dict(error=why),code=code)
    def end_headers(self):
        if getattr(self,'check_instance',False):self.send_header('X-Design-Instance',INSTANCE_ID)
        if getattr(self,'set_cookie',None):self.send_header('Set-Cookie',self.set_cookie)
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        super().end_headers()
    def origin_ok(self):
        return (self.headers.get('Host')==self.server.authority and
                (not self.server.secure or self.headers.get('X-Forwarded-Proto')=='https'))
    def session(self):
        try:
            jar=SimpleCookie();jar.load(self.headers.get('Cookie',''))
            item=jar.get(self.server.cookie_name)
            if not item or not re.fullmatch(r'[A-Za-z0-9_-]{43}',item.value):return None
            sid=digest(item.value)
            with db() as c:
                row=c.execute('SELECT invitation FROM visitor WHERE sid=? AND expires>?',(sid,now())).fetchone()
            if row:self.invitation=row[0];return sid
        except (ValueError,CookieError):pass
        return None
    def access_page(self):
        self.check_instance=True
        page=(ROOT/'studio'/'welcome.html').read_text('utf-8-sig')
        return self.send(page.encode(),'text/html; charset=utf-8')
    def do_GET(self):
        if not self.origin_ok():return self.fail(403)
        try:
            path=unquote(urlsplit(self.path).path)
            sid=self.session()
            if path=='/':
                return self.render(csrf_for(sid),guest=True) if sid else self.access_page()
            if not sid:return self.fail(401,'请用邀请链接打开。')
            if path in ('/capture.js','/listen.js'):return self.script(path)
            if path=='/library':
                return self.send(dict(colors=studio.agent.COLORS,icons=studio.agent.ICONS,scenes=studio.agent.SCENES,items=portfolio(sid),refs=[]))
            a=path.split('/')
            if len(a) not in (3,4):return self.fail(404)
            pid=a[2]
            if not belongs(sid,pid):return self.fail(404)
            if len(a)==3 and a[1]=='job' and len(pid)==16:
                obj=studio.progress_for(pid)
                obj.pop('archive',None)
                if obj.get('status')=='failed':
                    obj['error']='这次设计没有完成，之前的稿件已保留。请稍后重试。'
                return self.send(obj)
            if len(pid)>1 and not (studio.directory(pid)/'全部文件.zip').is_file():return self.fail(404)
            if len(a)==3 and a[1]=='data':return self.send(studio.read(pid))
            if len(a)==4 and a[1]=='files':
                name=a[3]
                if not re.fullmatch(r'[\w\-]+\.(png|pdf|csv|json|txt|zip)',name):return self.fail(404)
                file=studio.directory(pid)/name
                if name not in ('全部文件.zip',PROOF_PACK) and not studio.archive_name(file):return self.fail(404)
                if len(pid)==1 and name in ('全部文件.zip',PROOF_PACK) and not file.exists():
                    with studio.pack_lock:
                        if not file.exists():(studio.save_zip if name=='全部文件.zip' else save_diagrams)(file.parent)
                if not file.is_file() or file.is_symlink():return self.fail(404)
                return self.serve_file(file,pid,'?' in self.path)
        except (ValueError,OSError,IndexError,KeyError):return self.fail(404)
        return self.fail(404)
    def incoming(self,limit):
        if self.headers.get_content_type()!='application/json':raise ValueError()
        n=int(self.headers.get('Content-Length','0'))
        if not 0<n<=limit:raise ValueError()
        obj=json.loads(self.rfile.read(n).decode('utf-8'))
        if not isinstance(obj,dict):raise ValueError()
        return obj
    def do_POST(self):
        if not self.origin_ok() or self.headers.get('Origin')!=self.server.origin or 'Transfer-Encoding' in self.headers:
            return self.fail(403)
        try:
            if self.path=='/join':
                if not take('all','join',60,60):return self.fail(429,'请求过多，请稍后再试。')
                token=consume(self.incoming(256).get('invite'))
                if not token:return self.fail(401,'此邀请链接已经失效，请联系邀请人。')
                self.set_cookie=self.server.cookie_name+'='+token+'; Path=/; HttpOnly; Max-Age=604800; SameSite=Lax'+('; Secure' if self.server.secure else '')
                return self.send(dict(ok=True))
            sid=self.session()
            if not sid:return self.fail(401)
            if not hmac.compare_digest(self.headers.get('X-Session','').encode('utf8'),csrf_for(sid).encode('ascii')):return self.fail(403)
            if self.path=='/speech':
                if not take(sid,'speech',60,15):return self.fail(429,'说得有点快，稍后再试。')
                # 对网关允许的边界请求读到末尾，避免上传时发生传输重置。
                n=int(self.headers.get('Content-Length','0'))
                if studio.voice.MAX_BYTES<n<=1_000_000:
                    self.connection.settimeout(7)
                    for _ in range((n+16383)//16384):
                        size=min(n,16384)
                        if len(self.rfile.read(size))!=size:break
                        n-=size
                    return self.fail(413,'一次最多录 30 秒。')
                return self.speech()
            if self.path!='/make':return self.fail(404)
            body=self.incoming(26000)
            mode=body.get('mode','ai')
            allowed={'mode','base','message','history','fresh'} if mode=='ai' else {'mode','base','plan'}
            if mode not in ('ai','local') or set(body)-allowed or body.get('fresh',False) is not False:return self.fail(400,'请只提交设计想法或配色调整。')
            base=body.get('base','')
            if not isinstance(base,str) or (base and not belongs(sid,base)):return self.fail(404)
            if mode=='local' and not isinstance(body.get('plan'),dict):return self.fail(400)
            if mode=='ai' and (not isinstance(body.get('message'),str) or len(body['message'])>420):return self.fail(400)
            if studio.mutex.locked():return self.fail(409,'工作室正在画另一组设计。请稍后再发，文字已保留。')
            if not take(sid,'make',3600,10) or not take(self.invitation,'total',86400,40):
                return self.fail(429,'本轮体验次数已用完，原有设计仍可查看。')
            if shutil.disk_usage(STORE).free<3*1024**3:return self.fail(507,'工作室存储空间不足，请联系邀请人。')
            # 设计入口只接受有限字段。模型和绘图工具均由本机服务固定。
            job=studio.start_job(body)
            if not job:return self.fail(409,'工作室正在画另一组设计，请稍后再发。')
            attach(sid,job)
            return self.send(dict(id=job))
        except (UnicodeError,KeyError,IndexError,TypeError,ValueError,RecursionError):return self.fail(400,'请检查设计内容，重新提交。')
        except (sqlite3.Error,OSError):return self.fail(503,'工作室连接中断，请稍后再试。')

class Server(ThreadingHTTPServer):
    allow_reuse_address=False
    request_queue_size=32
    def __init__(self,port,origin=None):
        super().__init__(('127.0.0.1',port),VisitorHandler)
        self.secure=bool(origin)
        self.origin=origin or 'http://127.0.0.1:'+str(self.server_port)
        self.authority=urlsplit(self.origin).netloc
        self.cookie_name='__Host-JiangAnDesign' if self.secure else 'JiangAnPreview'+str(self.server_port)


def read_cloud():
    f=ROOT/'云端入口.local.json'
    if not f.exists():raise ValueError('请按《访客与云端部署》配置云端入口.local.json。')
    obj=json.loads(f.read_text('utf-8-sig'))
    if not isinstance(obj,dict) or set(obj)!={'domain','ssh_host','remote_port','local_port'}:raise ValueError('云端入口配置应与示例字段一致。')
    domain=obj['domain'];alias=obj['ssh_host']
    if not isinstance(domain,str) or not re.fullmatch(r'(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}',domain) or domain.endswith(('.invalid','.example','.localhost')) or domain=='design.example.com':
        raise ValueError('请填写自己的域名，省略 https:// 和路径。')
    if not isinstance(alias,str) or not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}',alias):raise ValueError('ssh_host 请填写已经配置可信主机密钥的 OpenSSH 主机别名。')
    if any(type(obj[k])!=int or not 1024<=obj[k]<=65535 for k in ('remote_port','local_port')):raise ValueError('端口需在 1024 至 65535 之间。')
    return obj

def tunnel_args(conf,port):
    ssh=shutil.which('ssh.exe') or shutil.which('ssh')
    if not ssh:raise ValueError('未安装本机 OpenSSH 客户端。')
    return [ssh,'-nNT','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ExitOnForwardFailure=yes',
            '-o','ForwardAgent=no','-o','ForwardX11=no','-o','ConnectTimeout=12','-o','ServerAliveInterval=25','-o','ServerAliveCountMax=3',
            '-R','127.0.0.1:'+str(conf['remote_port'])+':127.0.0.1:'+str(port),conf['ssh_host']]
def verify_entry(origin,context=None):
    import urllib.request,urllib.error
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args):return None
    client=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=context),NoRedirect())
    with client.open(origin+'/',timeout=4) as r:
        return r.status==200 and r.geturl()==origin+'/' and r.headers.get('X-Design-Instance')==INSTANCE_ID

def wait_until_ready(server,tunnel):
    deadline=time.monotonic()+26
    while time.monotonic()<deadline:
        if tunnel.poll() is not None:
            raise ValueError('SSH 连接未建立，请核对主机别名、可信主机公钥、转发权限与端口。')
        try:
            if verify_entry(server.origin):return
        except (OSError,ValueError):pass
        time.sleep(.6)
    raise ValueError('未确认 HTTPS 入口通往本机，未生成新邀请。请检查域名解析、证书、Caddy 和转发端口后重试。')

def main():
    import argparse
    parser=argparse.ArgumentParser(description='江岸寄物 · 受邀访客入口')
    choice=parser.add_mutually_exclusive_group()
    choice.add_argument('--cloud',action='store_true',help='使用已经配置的自有云主机')
    choice.add_argument('--revoke',action='store_true',help='撤销当前所有访客入口和会话，保留作品')
    parser.add_argument('--open',action='store_true',help='预览时打开浏览器')
    args=parser.parse_args()
    init_store()
    if args.revoke:
        with db() as c:
            c.execute('DELETE FROM visitor');c.execute('DELETE FROM invite')
        print('已撤销全部邀请与访客会话，作品仍保存在本机。');return
    conf=read_cloud() if args.cloud else None
    port=conf['local_port'] if conf else 21922
    tunnel=None;runner=None
    with Server(port,('https://'+conf['domain']) if conf else None) as server:
        try:
            if conf:
                print('正在连接自有服务器，只转发访客入口。',flush=True)
                tunnel=sp.Popen(tunnel_args(conf,server.server_port),creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
                runner=threading.Thread(target=server.serve_forever,daemon=True)
                runner.start()
                wait_until_ready(server,tunnel)
                print('已核实 HTTPS 入口连接到这台设计主机。',flush=True)
            link=server.origin+'/#join='+issue()
            kind='云端邀请' if conf else '本机访客预览'
            (STORE/(kind+'.txt')).write_text(link,'utf8')
            print(kind+'链接已保存在 runtime/visitors/'+kind+'.txt',flush=True)
            print('请仅发给受邀者，24 小时内可在 8 台设备首次打开。关闭本窗口停止访客服务。',flush=True)
            if not conf and args.open:webbrowser.open(link)
            if tunnel:
                while tunnel.poll() is None:time.sleep(.5)
                print('SSH 通道已断开，访客入口已停止。请核对网络后重启。',flush=True)
            else:server.serve_forever()
        finally:
            if runner and runner.is_alive():
                server.shutdown();runner.join(timeout=3)
            if tunnel and tunnel.poll() is None:
                tunnel.terminate();tunnel.wait(timeout=8)
if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:pass
    except (ValueError,OSError) as e:sys.exit(str(e))
