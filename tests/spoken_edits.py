"""常见口述用词和多轮改稿自检。用本地样稿代替联网对话，检查选款、保留字段及调节范围。"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from copy import deepcopy
import sys,json
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'studio'))
import agent
base=json.loads((root/'samples/4/设计参数.json').read_text('utf-8-sig'))['plan']
def run(text,old=base,history=None):
    fixed=deepcopy(old)
    for k in 'ABC':
        for attr in ('title_scale','tone'):fixed[k].pop(attr,None)
    fixed.update(action='设计',redraw='',reply='初步设计。')
    with patch.object(agent.providers,'design',return_value=fixed):
        return agent.chat(text,deepcopy(old),history,profile=SimpleNamespace(id='test'))
def changes(p,old=base):
    return ''.join(k for k in 'ABC' if p[k]!=old[k])
def test():
    for name,target in [('第二款','B'),('第二张','B'),('第3幅','C'),('第 1 个','A'),('第三版','C'),('第2套','B'),('二号','B'),('3号','C'),('b 款','B'),('A版','A')]:
        edited=run('把'+name+'的标题缩小一点，颜色再淡一点。')
        assert changes(edited)==target,(name,changes(edited))
        assert edited[target]['title_scale']==.84 and edited[target]['tone']==.12
        assert edited[target]['caption']==base[target]['caption']
    for q in ['三款的标题都小一点','三个都把标题放大一点','把所有款的颜色都加深一点']:
        assert changes(run(q))=='ABC',q
    assert changes(run('第一张和第二张的标题小一点'))=='AB'
    split=run('第一款标题小一点，第二款颜色淡一点')
    assert changes(split)=='AB'
    assert 'tone' not in split['A'] and split['A']['title_scale']==.84
    assert 'title_scale' not in split['B'] and split['B']['tone']==.12
    first='第二张的标题缩小一点，颜色淡一点'
    p=run(first)
    history=[[first,p['reply']]]
    follow=run('再小一点',p,history)
    assert changes(follow,p)=='B' and follow['B']['title_scale']==.71 and follow['B']['tone']==.12
    assert run('再小一点',p,None)['B']['title_scale']==.71
    history.append(['再小一点',follow['reply']])
    repeat=run('再小点',follow,history)
    assert changes(repeat,follow)=='B' and repeat['B']['title_scale']==.67
    assert changes(run('再小点',repeat,history),repeat)==''
    assert changes(run('第一款再小一点',p,history),p)=='A'
    assert changes(run('当前选中的是 C 款。再小一点',p,history),p)=='C'
    reverse=run('再深一点',p,history[:1])
    assert reverse['B']['tone']==0 and changes(reverse,p)=='B'
    assert changes(run('把颜色淡一点',p,history[:1]),p)=='B'
    assert agent.target_variants('汉口三号楼前的猫')==set()
    assert agent.target_variants('把第二个字改成鹤')==set()
    assert agent.continue_edit('题词改成江月照归鹤',history)=='题词改成江月照归鹤'
    assert agent.continue_edit('我想设计武汉东湖',history)=='我想设计武汉东湖'
    assert agent.continue_edit('再小一点',[['把小鸟的图案缩小一点','只改了白鹤。']])=='再小一点'
    other=deepcopy(base)
    for k in 'ABC':other[k]['caption']='江水东流'
    other.update(reply='测试',action='设计',redraw='')
    with patch.object(agent.providers,'design',return_value=other):
        locked=agent.chat('只把第三套的题词改成江水东流',deepcopy(base),profile=SimpleNamespace(id='test'))
    assert changes(locked)=='C'
    print('通过 · 款式称呼、连续调整、不同款分开调整、原稿保护、数值上限与误匹配')
if __name__=='__main__':test()

