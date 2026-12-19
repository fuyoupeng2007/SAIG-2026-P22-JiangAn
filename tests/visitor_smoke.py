"""访客隔离自检。只在本机临时目录中执行，测试结束不保存邀请和会话。"""
from pathlib import Path
from urllib.request import Request,build_opener,ProxyHandler,HTTPCookieProcessor
from urllib.error import HTTPError
import sys,tempfile,threading,re,json,secrets
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'studio'))
import visitor

def main():
    with tempfile.TemporaryDirectory(dir=root/'runtime') as tmp:
        visitor.STORE=Path(tmp)
        visitor.init_store()
        with visitor.Server(0) as server:
            loop=threading.Thread(target=server.serve_forever,daemon=True)
            loop.start()
            try:
                test(server.origin)
            finally:
                server.shutdown();loop.join(timeout=8)

def test(origin):
    def request(client,path,body=None,key=None,site=origin):
        headers={'Origin':site}
        if key:headers['X-Session']=key
        if body is not None:
            if isinstance(body,bytes):
                headers['Content-Type']='application/octet-stream'
            else:
                body=json.dumps(body).encode('utf-8')
                headers['Content-Type']='application/json'
        try:
            with client.open(Request(origin+path,headers=headers,data=body),timeout=15) as r:return r.status,r.read()
        except HTTPError as e:return e.code,e.read()
    invite=visitor.issue(1,2)
    expired=visitor.issue(-1,1)
    users=[build_opener(ProxyHandler({}),HTTPCookieProcessor()) for _ in range(3)]
    keys=[]
    for browser in users[:2]:
        assert request(browser,'/library')[0]==401
        assert request(browser,'/join',dict(invite=expired))[0]==401
        assert request(browser,'/join',dict(invite=invite))[0]==200
        html=request(browser,'/?manage=1')[1].decode()
        assert 'management=false,guest=true' in html and '语音输入' in html
        key=re.search(r"const sessionKey='([0-9a-f]{64})'",html).group(1)
        keys.append(key)
        for path in ('/providers','/api/v1/models','/help/config','/status','/openapi.json','/runtime','/data/1111111111111111'):
            assert request(browser,path)[0]==404
        assert request(browser,'/data/4')[0]==200
        assert json.loads(request(browser,'/library')[1])['items']==[]
        assert request(browser,'/folder',{},key)[0]==404
        assert request(browser,'/make',{'mode':'ai','message':'预览','chat_profile':'remote'},key)[0]==400
        assert request(browser,'/make',{},key,'https://example.invalid')[0]==403
        assert request(browser,'/speech',b'1234',key)[0]==422
    assert request(users[2],'/join',dict(invite=invite))[0]==401
    assert keys[0]!=keys[1]
    assert request(users[1],'/speech',b'1234',keys[0])[0]==403
    with visitor.db() as db:
        sid=next(s[0] for s in db.execute('SELECT sid FROM visitor') if visitor.csrf_for(s[0])==keys[0])
    pid=secrets.token_hex(8)
    visitor.attach(sid,pid)
    visitor.studio.jobs[pid]=dict(status='running',id=pid,step='test')
    assert request(users[0],'/job/'+pid)[0]==200
    assert request(users[1],'/job/'+pid)[0]==404
    assert request(users[1],'/make',dict(mode='local',base=pid,plan={}),keys[1])[0]==404
    with visitor.db() as db:
        db.execute('DELETE FROM visitor');db.execute('DELETE FROM invite')
    for user in users:assert request(user,'/library')[0]==401
    assert not list(visitor.STORE.rglob('*.wav'))
    print('通过 · 访客会话、过期和次数、作品隔离、管理接口隔离、转写校验与撤销')
if __name__=='__main__':main()

