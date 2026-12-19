"""只用本机模拟进程验证长时等待。加 --long 实时跨过原有两道超时，不消耗 Codex 额度。"""
from pathlib import Path
import os,sys,time,json,tempfile,shutil,subprocess,runpy,concurrent.futures
from types import SimpleNamespace
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'studio'))

def offline_child(kind,delay):
    payload=sys.stdin.buffer.read()
    assert payload
    time.sleep(float(delay))
    if kind=='plan':
        sys.stderr.write('gpt-6.3-astra')
        print(json.dumps({'action':'答疑','reply':'配色保留水墨与暖金。'}))
    else:
        ident='12345678-1234-1234-1234-123456789abc'
        folder=Path(os.environ['CODEX_HOME'])/'generated_images'/ident
        folder.mkdir(parents=True)
        shutil.copyfile(root/'studio/ai/黄鹤楼/A.png',folder/'test.png')
        print(json.dumps(dict(type='thread.started',thread_id=ident)))
        print(json.dumps(dict(type='item.completed',item={'tool':'image_generation'})))
def test_client():
    env=runpy.run_path(str(root/'调用工作室.py'))
    client=env['Client'].__new__(env['Client'])
    result=iter([{'status':'running','step':'构思'},{'status':'done','step':'完成'}])
    client.status=lambda key:next(result)
    faux=SimpleNamespace(monotonic=lambda:clock[0],sleep=lambda seconds:clock.__setitem__(0,clock[0]+86400))
    clock=[0]
    with patch.dict(client.wait.__func__.__globals__,{'time':faux}):
        assert client.wait('a'*16)['status']=='done'
        client.status=lambda key:{'status':'running','step':'画面'}
        try:client.wait('a'*16,timeout=1)
        except TimeoutError:pass
        else:raise AssertionError('应保留显式指定的等待时长')
    print('PASS 客户端在模拟 24 小时后返回结果，显式等待选项有效',flush=True)
def main():
    import agent,draw
    test_client()
    wait={'plan':115,'art':375} if '--long' in sys.argv else {'plan':.05,'art':.1}
    calls=[]
    real=subprocess.run
    with tempfile.TemporaryDirectory(dir=root) as wd:
        folder=Path(wd)
        (folder/'runtime').mkdir()
        def mock_run(cmd,**opts):
            assert cmd[0]=='local-fake' and cmd[1]=='exec' and 'gpt-6.3-astra' in cmd
            assert 'model_reasoning_effort="high"' in cmd
            assert opts.get('timeout') is None
            purpose='plan' if '--output-schema' in cmd else 'art'
            calls.append(purpose)
            start=time.monotonic()
            print('START',purpose,wait[purpose],flush=True)
            result=real([sys.executable,'-B',str(Path(__file__).resolve()),'--child',purpose,str(wait[purpose])],**opts)
            elapsed=time.monotonic()-start
            assert elapsed>=wait[purpose] and result.returncode==0,(elapsed,result.returncode)
            print('PASS',purpose,round(elapsed,1),'seconds',flush=True)
            return result
        def environment():
            env={k:v for k,v in os.environ.items() if k.upper() in {'SYSTEMROOT','WINDIR','TEMP','TMP','PATH','PYTHONUTF8'}}
            return dict(env,CODEX_HOME=str(folder))
        fake=SimpleNamespace(run=mock_run,TimeoutExpired=subprocess.TimeoutExpired)
        with patch.object(agent,'ROOT',folder),patch.object(agent,'check',lambda:agent.MODEL),patch.object(agent,'exe',lambda:'local-fake'),patch.object(agent,'env',environment),patch.object(agent,'sp',fake),patch.object(draw,'sp',fake):
            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                f=pool.submit(agent.chat,'黄鹤楼配色怎么改？')
                g=pool.submit(draw.native,'黄鹤楼',folder/'sample.png')
                assert f.result()['action']=='答疑'
                assert g.result()['sha256'] and (folder/'sample.png').is_file()
        assert sorted(calls)==['art','plan']
    print('PASS 两项均只启动一次，未联网，未调用实际设计模型',flush=True)
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--child':offline_child(*sys.argv[2:])
    else:main()

