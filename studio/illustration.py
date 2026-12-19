"""画作与印刷版式独立。插画按原宽高比完整置入，题词、边框和可见 AI 标识由本机排版。"""
from art import Art,colors,Image,SPECS,NAMES
from agent import ROOT,MODEL
from pathlib import Path
from draw import native
import providers
import hashlib,json,shutil,time,re
HHL='黄鹤楼'
TITLES={'A':'烟雨鹤归','B':'月满江楼','C':'丹霞飞鹤'}
STYLE={'A':'中国浅绛水墨界画，淡墨层次和绢纸肌理，主景清楚','B':'蓝金套色夜景版画，暖色灯火、湖蓝天空，构图壮阔','C':'精致朱砂剪纸团花，完整的圆形外框，均匀留白，图形鲜明'}
def names_for(p):
    return {k:p[k].get('name') or (TITLES if p['scene']==HHL else NAMES)[k] for k in 'ABC'}
def material_folder(digest):
    if not re.fullmatch('[a-f0-9]{64}',digest):raise ValueError('原画编号错误')
    return ROOT/'runtime'/'artwork'/digest
def attachment(p,k):
    if p.get('assets',{}).get(k):
        return material_folder(p['assets'][k])/'master.png'
    if p['scene']==HHL:return ROOT/'studio'/'ai'/HHL/(k+'.png')
    return None
def info(path):
    d=json.loads(path.with_suffix('.json').read_text('utf8'))
    if hashlib.sha256(path.read_bytes()).hexdigest()!=d['sha256']:raise ValueError('原画校验未通过')
    return d
def prompt_for(p,k):
    details=p[k].get('brief','')
    tower='武汉武昌蛇山黄鹤楼主楼。五层飞檐、攒尖顶，最上面一个金色宝顶屋檐，下方还必须有四道檐，每道檐下各一层朱柱回廊，向上逐层收分，金黄色琉璃瓦，四边套八边平面，翘角清楚。只允许黄鹤楼作主角，不能用船只代替楼身。' if p['theme']==HHL else ''
    return (f'请创作一张独立的正方形文创主画，主题「{p["theme"]}」。{tower}\n画面设计：{details or STYLE[k]}。'
        '仅生成一张原创插画，方图，主体完整清楚，四周留出适当构图空间。尽可能高分辨率。尊重真实建筑结构、外形、特征。'
        '不要任何文字、署名、水印、现成标志、成品样机或拼图，不照搬已有作品。')
def prepare(p,old=None,progress=lambda s:None,profile=None):
    if p.get('action')=='答疑':return p
    redraw=p.get('redraw','')
    if old and old['theme']==p['theme'] and old['scene']==p['scene'] and old.get('assets'):
        p['assets']=dict(old['assets'])
    if p['scene']=='新主题' and not p.get('assets'):redraw='ABC'
    if p.get('action')=='重绘' and not redraw:redraw='ABC'
    if not redraw:return p
    profile=profile or providers.resolve('codex','image')
    import tempfile
    for k in 'ABC':
        if k not in redraw:continue
        text=prompt_for(p,k)
        with tempfile.TemporaryDirectory(dir=ROOT/'runtime') as td:
            src=Path(td)/'master.png'
            update=lambda msg:progress(k+' 款 · '+msg)
            d=native(text,src,update) if profile.id=='codex' else providers.paint(profile,text,src,update)
            digest=d['sha256'];dest=material_folder(digest)
            # 相同像素可能来自不同请求。保留旧稿的生成记录，不覆盖旧稿出处。
            if dest.exists():
                digest=hashlib.sha256(src.with_suffix('.json').read_bytes()).hexdigest()
                dest=material_folder(digest)
            if not dest.exists():
                dest.mkdir(parents=True)
                for ext in ['.png','.json']:shutil.copyfile(src.with_suffix(ext),dest/('master'+ext))
            if info(dest/'master.png')['sha256']!=d['sha256']:raise ValueError('原画记录冲突，未覆盖历史文件。')
            p.setdefault('assets',{})[k]=digest
    originals=[attachment(p,k) for k in 'ABC']
    fingerprints=[info(path)['sha256'] for path in originals if path]
    if len(fingerprints)!=len(set(fingerprints)):raise ValueError('模型返回了重复原画。请为各款选用不同的画面后重新生成。')
    return p

def independent(img,code,p):
    # 在独立图案的画外增加署名栏，原画像素不重采样。
    W,H=img.size;foot=max(48,round(W*.047))
    ink='#222e2a'

    from PIL import ImageDraw
    from art import font
    plate=Image.new('RGB',(W,H+foot),'#fbf7ee')
    plate.paste(img,(0,0));d=ImageDraw.Draw(plate)
    d.text((round(W*.02),H+foot//2),code+'   /   '+p['theme']+'   ·   '+names_for(p)[code],font=font(round(foot*.45),False,580),fill=ink,anchor='lm')
    d.text((W-round(W*.02),H+foot//2),'AI 生成',font=font(round(foot*.45),False,650),fill=ink,anchor='rm')
    return plate
def place(a,img,x,y,width,height):
    # 输出纸张使用物理尺度，图像等比容纳；不裁掉檐角、飞鹤和圆形剪纸外沿。
    x1,y1=a.pt(x,y);x2,y2=a.pt(x+width,y+height)
    r=min((x2-x1)/img.width,(y2-y1)/img.height)
    dims=tuple(max(1,round(v*r)) for v in img.size)
    piece=img.resize(dims,Image.Resampling.LANCZOS)
    a.im.paste(piece,((x1+x2-dims[0])//2,(y1+y2-dims[1])//2))
    return 300/r
def vertical(a,x,y,text,size,ink,span,weight=840):
    n=len(text);step=min(size*1.22,span/max(n,1))
    for j,t in enumerate(text):a.txt(x,y+step*(j-(n-1)/2),t,min(size,step*.88),ink,size*1.1,True,weight)
def print_art(p,k,kind,img,mini=False):
    """实际印花版三款。袋面另提供 140 × 150 mm 小印花，适合要求原生 300 ppi 的工艺。"""
    w,h,b=SPECS[kind]
    if mini:w,h,b=140,150,0
    v=p[k];title=p['theme'];sub=v['caption'];color,deep,warm,pale,contrast=colors(v['color'],v.get('tone',0))
    label=names_for(p)[k]
    dark=k=='B'
    paper='#f8f1e2' if k=='A' else deep if dark else '#fcf4e6'
    text='#fff0cb' if dark else deep
    red='#b73023' if k!='C' else color
    yel='#d0a150' if k!='C' else '#aa5035'
    ink='#292f29' if not dark else '#fff4dd'
    location='武昌' if p['scene']==HHL else '记游'
    tag='WUHAN   /   WUCHANG' if p['scene']==HHL else 'ART   /   SERIES   0'+str('ABC'.index(k)+1)
    a=Art(w,h,b,300,'#fcf8ec' if kind=='back' else paper)
    W=a.W;X=W/2
    def seal(x,y,s):
        a.rect(x-s/2,y-s,s,s*2,red,4)
        vertical(a,x,y,location,s*.78,'#fff3db',s*1.78,730)
    if kind=='card':
        # 左右两种装帧。正文和图像与纸边保持距离，出血由版面底色延展。
        right=dark;left=405 if right else 49
        side=906
        a.rect(-60 if right else 1000,-60,475,1120,color)
        a.rect(-60 if right else 1014,-60,459,1120,deep if not dark else color)
        if k=='C':
            a.rect(16,18,W-32,964,yel,0,3)
        if right:
            a.rect(426,35,954,930,yel,0,3)
            left=450
        else:a.rect(37,34,930,932,yel,0,3)
        # 对 1024 方图等较小来源，保留原始细节密度并在画框中居中。
        side=min(side,(min(img.size)-2)*25400/(h*300))
        inset=(906-side)/2
        eff=place(a,img,left+inset,47+inset,side,side)
        mid=199 if right else (W+1014)/2
        a.txt(mid,101,tag,22,'#fff0cb',322,False,660,2)
        for z in [153,800]:a.rect(mid-126,z,252,2,'#ebd8ae')
        tx=mid+35 if right else mid+42
        vertical(a,tx,455 if len(title)<=3 else 431,title,117*v.get("title_scale",1),'#fff1d4',460)
        vertical(a,mid-88,461,sub,37,'#ffe8bd',514,540)
        seal(mid+36,724,42)
        a.txt(mid,861,label,30,'#ffefc7',307,True,760,7)
        a.txt(mid,922,'AI 生成',24,'#fff7df',210,False,600,2)
    elif kind=='back':
        darkink='#2c3c34'
        for j in range(6):a.rect(74+j*63,80,49,63,deep,0,3)
        a.line([(X,98),(X,883)],deep,2)
        a.rect(W-267,76,189,231,deep,0,3)
        eff=place(a,img,W-248,94,151,151)
        a.txt(W-172,273,'贴邮票处',23,darkink,145)
        a.txt(306,244,title,65*v.get("title_scale",1),deep,470,True,870,6)
        a.txt(306,329,sub,31,deep,470,True,580,4)
        a.txt(X+111,325,'致',32,deep,72,True)
        for j in range(4):a.rect(X+92,436+107*j,X-181,2,deep)
        a.txt(308,913,k+'   /   '+label+'   ·   AI 生成',25,darkink,450)
        a.txt(W-289,913,'POSTCARD   /   '+tag,21,darkink,481,False,650,1)
    elif kind=='mag':
        side=730
        a.rect(-95,817,W+190,330,deep if not dark else color)
        if k!='C':a.rect(X-side/2-14,46,side+28,side+28,yel,0,4)
        eff=place(a,img,X-side/2,60,side,side)
        a.txt(X-89,902,title,71*v.get("title_scale",1),'#fff4dd',552,True,850,8)
        a.rect(713,872,3,65,'#dfbf80')
        a.txt(821,902,'AI 生成',35,'#fff6e5',145)
    else:
        # 280 × 300 mm 印花。另出同版式 140 × 150 mm 高密度净图。
        side=min(684,min(img.size)*25.4*1000/(300*151))
        side=min(side,684)
        y=112+(684-side)/2;left=X-side/2
        a.rect(31,31,W-62,938,yel,0,2.5)
        a.rect(39,39,W-78,922,yel,0,1.2)
        for u in [74,W-74]:a.star(u,77,14,yel)
        a.txt(X,76,tag,18,text,W-225,False,690,5)
        a.rect(left-8,y-8,side+16,side+16,yel,0,2)
        eff=place(a,img,left,y,side,side)
        for i in [-1,1]:
            u=X+i*(W/2-77)
            for o in [0,1,2]:
                a.rect(u-3*o,181+o*24,1.6,539-o*48,yel)
        a.txt(X,855,title,68*v.get("title_scale",1),text,W*.62,True,880,12)
        a.txt(X,923,sub,27,text,W*.63,True,660,5)
        a.txt(134,918,k+'  /  03',18,text,129,False,690,2)
        a.txt(W-132,918,'AI 生成',19,text,124)
    return a.im,round(eff,2)


