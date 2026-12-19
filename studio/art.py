"""江岸图案库。全部图形由几何图元和字型排版生成。"""
from PIL import Image,ImageDraw,ImageFont,ImageColor
from functools import lru_cache
import math,random
from pathlib import Path
from agent import COLORS
palettes=dict(zip(COLORS,[
'bd4230 542926 f2ac62 95c9c4 174848','24549b 10284b f5bb54 9fcfd7 cb4833','137161 0a3934 ecb650 a8d1b6 e45c38','eea727 533320 fbd778 93ced4 bd3e24','d75972 592440 fdb46e f7caca 146657','745294 302644 eaae82 c5b4de eb7156','16829c 0c3446 f4c36c 99dcd9 e15b35']))
def colors(name,tone=0):
    items=['#'+c for c in palettes[name].split()]
    if not tone:return items
    # 只调整排版底色与色块，保留插画颜色。避免过度降低图文对比度。
    result=[]
    for c in items:
        rgb=ImageColor.getrgb(c)
        end=255 if tone>0 else 0
        a=min(.22,abs(float(tone)))
        result.append('#'+''.join(f'{round(v*(1-a)+end*a):02x}' for v in rgb))
    return result
PAPER='#fff2d6'
@lru_cache(130)
def font(size,serif,weight):
    f=ImageFont.truetype('C:/Windows/Fonts/Noto'+('Serif' if serif else 'Sans')+'SC-VF.ttf',size)
    f.set_variation_by_axes([weight]);return f
class Art:
    def __init__(s,w,h,b,dpi,bg):
        s.W=w/h*1000;s.H=1000;s.k=h*dpi/25400;s.off=b*dpi/25.4
        s.im=Image.new('RGB',(math.ceil((w+2*b)*dpi/25.4),math.ceil((h+2*b)*dpi/25.4)),bg)
        s.d=ImageDraw.Draw(s.im)
    def pt(s,x,y):return round(x*s.k+s.off),round(y*s.k+s.off)
    def rect(s,x,y,w,h,c,r=0,stroke=0):
        if w<=0 or h<=0:return
        s.d.rounded_rectangle([s.pt(x,y),s.pt(x+w,y+h)],radius=int(r*s.k),fill=None if stroke else c,outline=c if stroke else None,width=max(1,round(stroke*s.k)))
    def line(s,pts,c,t=3):
        s.d.line([s.pt(*p) for p in pts],c,max(1,round(t*s.k)),joint='curve')
    def poly(s,pts,c):s.d.polygon([s.pt(*p) for p in pts],c)
    def circle(s,x,y,r,c,t=0):
        s.d.ellipse([s.pt(x-r,y-r),s.pt(x+r,y+r)],None if t else c,c if t else None,max(1,round(t*s.k)))
    def txt(s,x,y,text,size,c,maxw=800,serif=False,wt=700,space=0):
        def get(sz):
            f=font(max(2,round(sz*s.k)),serif,wt); sizes=[f.getlength(a) for a in text]
            return f,sizes,sum(sizes)+(len(text)-1)*s.k*space
        f,sz,w=get(size)
        if w>maxw*s.k:
            frac=maxw*s.k/w;space*=frac;f,sz,w=get(size*frac)
        X,Y=s.pt(x,y);X-=w/2
        for ch,l in zip(text,sz):
            s.d.text((round(X),Y),ch,c,font=f,anchor='lm')
            X+=l+space*s.k
    def star(s,x,y,r,c):
        s.poly([(x+r*math.cos(i*math.pi/4)*(1 if i%2==0 else .26),y+r*math.sin(i*math.pi/4)*(1 if i%2==0 else .26)) for i in range(8)],c)
def icon(a,name,x,y,size,f,g,b):
    k=size/100;X=lambda u:x+u*k;Y=lambda v:y+v*k
    def L(p,c=f,t=4):a.line([(X(i),Y(j)) for i,j in p],c,t*k)
    def P(p,c=f):a.poly([(X(i),Y(j)) for i,j in p],c)
    def C(i,j,r,c=f,t=0):a.circle(X(i),Y(j),r*k,c,t*k)
    def R(i,j,w,h,c=f,r=0):a.rect(X(i),Y(j),w*k,h*k,c,r*k)
    if name=='单车':
        for u in [-28,28]:
            C(u,13,18,f,4);C(u,13,3)
            for i in range(4):
                z=i*math.pi/4;dx=16*math.cos(z);dy=16*math.sin(z);L([(u-dx,13-dy),(u+dx,13+dy)],f,1)
        L([(-28,13),(-13,-12),(17,-12),(-5,13),(-28,13)],g)
        L([(-5,13),(-15,-23)],g);L([(-24,-23),(-8,-23)],f,5)
        L([(28,13),(14,-28),(24,-30)],f);C(-5,13,5,g)
    elif name=='猫':
        C(0,10,33);P([(-32,6),(-31,-33),(-9,-15),(11,-15),(32,-33),(32,8)])
        for u in [-14,14]:C(u,5,6,g);C(u,5,3,b)
        P([(-4,13),(4,13),(0,18)],g)
        for i in [-1,1]:
            for j in [0,8]:L([(21*i,14+j),(43*i,10+2*j)],g,2)
    elif name=='咖啡':
        C(27,4,13,f,6);R(-31,-8,57,37,f,13);R(-31,-8,57,12)
        R(-40,33,80,5,g,2)
        for u in [-16,0,16]:L([(u,-16),(u+3,-23),(u-2,-30),(u,-38)],g,3)
        C(-2,8,9,g);L([(-6,15),(1,8),(3,1)],f,2)
    elif name=='轮船':
        P([(-46,8),(46,8),(31,27),(-32,27)])
        R(-28,-11,54,14,g);R(-18,-21,36,10);R(-12,-36,8,14,g)
        for i in range(-21,22,10):R(i,-7,6,6,b)
        for i in range(-30,40,20):L([(i-10,37),(i,33),(i+10,37)],g)
    elif name=='花':
        for i in range(8):
            z=i*math.pi/4;C(25*math.sin(z),25*math.cos(z),15)
        C(0,0,15,g);C(0,0,7,b)
    elif name=='梧桐':
        p=[(0,-46),(11,-18),(24,-27),(21,-7),(43,-18),(37,0),(45,4),(22,19),(26,28),(2,24)]
        P(p+[(-u,v) for u,v in p[::-1]])
        L([(0,21),(6,44)],f);L([(0,24),(0,-25)],g,2)
        for i in [-1,1]:L([(0,18),(i*27,-3)],g,2)
    elif name=='路灯':
        R(-4,-4,8,45);R(-13,35,26,7);C(0,-39,5,g)
        P([(-24,-24),(0,-38),(24,-24),(15,0),(-15,0)])
        P([(-16,-20),(16,-20),(10,-5),(-10,-5)],g);R(-2,-21,4,17)
    elif name=='雨伞':
        C(0,1,40);R(-42,1,84,43,b);L([(0,-45),(0,31),(-6,38),(-14,36),(-17,28)],f)
        P([(-17,1),(-11,-25),(0,-39),(11,-25),(17,1)],g)
    elif name=='月门':
        R(-40,-34,80,71);C(0,7,28,g);C(0,7,23,b);R(-46,-40,92,6,g);R(-46,37,92,4,g)
        C(6,0,9,g);P([(-21,16),(-9,4),(10,20),(21,11),(16,23),(0,29),(-15,24)])
    else:
        C(0,-10,29);R(-29,-10,58,48);C(0,-10,22,g);R(-22,-10,44,40,g)
        R(-3,-34,6,68);R(-25,-10,50,6);R(-25,10,50,4);R(-37,36,74,6)
def arch(a,x,y,w,h,c):
    a.circle(x,y+w/2,w/2,c);a.rect(x-w/2,y+w/2,w,h-w/2,c)
def facade(a,x,left,right,top,bottom,n,wall,ink,trim,lit,sl=0,shop=False):
    # 以两条檐线的斜率生成透视窗列
    W=right-left
    def pt(t,v):return x+left+t*W,top+sl*t+(bottom-top-sl*t)*v
    def box(t,v,w,h,c):
        a.poly([pt(t,v),pt(t+w,v),pt(t+w,v+h),pt(t,v+h)],c)
    box(0,0,1,1,wall)
    for row in range(2,34):
        for j in range(n*3):
            if (j*11+row*7)%13<3:box((j+.5*(row%2))/(n*3),row/35,.69/(n*3),.010,ink if row%4==0 else trim)
    for y,t,c in [(-.02,.024,ink),(.004,.025,trim),(.05,.013,ink),(.31,.014,trim),(.59,.022,ink),(.61,.022,trim),(.95,.05,ink)]:box(0,y,1,t,c)
    for j in range(n):
        u=(j+.5)/n
        for row,v in enumerate([.092,.366,.674]):
            px,py=pt(u,v);w=W/n*(.64 if row==2 else .5);h=pt(u,v+.187+.09*(row==2))[1]-py
            w=min(w,h*.93)
            if row!=1:
                arch(a,px,py,w+10,h+5,trim);arch(a,px,py+5,w,h,ink)
                for z in range(3):
                    a.rect(px-w*.37+z*w*.27,py+w*.48,w*.20,h-w*.55,lit if (row+j+z)%5!=2 else wall)
                a.rect(px-w*.4,py+h*.66,w*.8,4,ink)
            else:
                a.rect(px-w*.5-5,py-5,w+10,h+10,trim);a.rect(px-w*.5,py,w,h,ink)
                for z in [-.36,.06]:a.rect(px+z*w,py+7,w*.29,h-16,lit)
                a.rect(px-w*.4,py+h*.33,w*.8,4,ink)
            a.rect(px-w*.65,py+h,w*1.3,5,trim)
        if j%2==0:
            box(j/n+.04/n,.488,.92/n,.023,ink);box(j/n+.04/n,.577,.92/n,.02,ink)
            for z in range(8):box((j+.06+z*.12)/n,.5,.023/n,.08,ink)
    if shop:
        for j in range(n*4):
            box(j/(n*4),.64,1/(n*4),.09,trim if j%2 else ink)
def tree(a,x,y,f,g,h,seed):
    rng=random.Random(seed)
    for sign in [-1,1]:
        a.line([(x,y),(x+sign*12,y-230),(x+sign*85,y-345)],f,20)
        a.line([(x,y-130),(x+sign*92,y-223),(x+sign*160,y-241)],f,10)
    for j in range(60):
        u=rng.uniform(-175,175);v=rng.uniform(-420,-235)+u*u*.002
        a.circle(x+u,y+v,rng.uniform(25,75),g if j<22 else f if j<42 else h)
    for j in range(65):
        u=rng.uniform(-190,190);v=rng.uniform(-465,-192)+u*u*.002
        a.poly([(x+u,y+v),(x+u+13,y+v-8),(x+u+8,y+v+4)],g if j%3 else PAPER)
def scene(a,p,X,Y,W,h,wall,ink,trim,light,shadow):
    floor=Y+h
    if p=='江景':
        a.rect(X-W*.5,Y+.55*h,W,.45*h,shadow)
        for j in range(23):
            H=h*(.1+(17*j%11)*.022);a.rect(X-W*.5+W*j/23,Y+.56*h-H,W/24,H,ink)
        icon(a,'轮船',X,Y+h*.52,h*.97,wall,trim,ink)
        for j in range(27):
            u=(j*7%27)/27-.5;a.rect(X+u*W,Y+h*(.64+.34*j/27),W*.093,4,trim)
    elif p=='月门':
        facade(a,X,-W/2,W/2,Y+.11*h,floor,10,wall,ink,trim,light)
        w=min(.89*h,W*.56);a.rect(X-w*.5,Y,w,h,shadow)
        for j in range(29):a.rect(X-w*.5,Y+j*h/29,w,1.6,wall)
        a.rect(X-w*.56,Y-.02*h,w*1.12,18,ink);a.rect(X-w*.53,Y+.02*h,w*1.06,7,trim)
        for scale,c in [(1,trim),(.94,ink),(.87,light)]:
            a.circle(X,Y+h*.63,w*.40*scale,c)
        a.rect(X-w*.31,Y+.63*h,w*.62,.37*h,ink)
        for i in [-1,1]:
            a.poly([(X+i*w*.31,Y+.63*h),(X+i*w*.09,Y+.72*h),(X+i*w*.09,Y+.9*h),(X+i*w*.31,floor)],wall)
            for j in range(4):a.rect(X+i*w*(.115+.05*j)-4,Y+h*(.74-.015*j),9,h*(.11+.039*j),shadow)
        a.rect(X-.27*w,Y+.067*h,w*.54,h*.136,ink)
        a.txt(X,Y+h*.13,'咸 安 坊' if h>250 else '◆',h*.085,trim,w*.48,True)
    elif p=='巴公':
        u=W*.083
        facade(a,X,-W/2,-u,Y+.27*h,floor,5,wall,ink,trim,light,-.27*h)
        facade(a,X,u,W/2,Y,floor,5,shadow,ink,trim,light,.27*h)
        facade(a,X,-u,u,Y-.025*h,floor,2,wall,ink,trim,light)
        a.rect(X-u-10,Y-.07*h,2*u+20,h*.045,ink)
        for v in [.26,.54]:
            a.rect(X-u-14,Y+h*v,2*u+28,10,ink)
            a.rect(X-u-14,Y+h*(v-.077),2*u+28,5,ink)
            for j in range(12):a.rect(X-u-12+j*(2*u+22)/11,Y+h*(v-.077),3,h*.08,ink)
    else:
        for i,(l,r,y,n,c) in enumerate([(-.5,-.22,.26,3,shadow),(-.22,.13,0,4,wall),(.13,.36,.19,3,shadow),(.36,.5,.31,2,wall)]):
            facade(a,X,W*l,W*r,Y+y*h,floor,n,c,ink,trim,light,0,i!=1)
            if i==1:
                a.poly([(X+W*l,Y-6),(X+W*(l+r)/2,Y-60),(X+W*r,Y-6)],ink)
                a.poly([(X+W*l+21,Y-9),(X+W*(l+r)/2,Y-51),(X+W*r-21,Y-9)],wall)
                a.circle(X+W*(l+r)/2,Y-25,12,trim)

SPECS={'card':(148,105,3),'back':(148,105,3),'bag':(280,300,3),'mag':(70,70,5)}
NAMES={'A':'街角日光','B':'夜窗来信','C':'巷里拾趣'}
def render(p,key,kind,dpi=300,bleed=True):
    w,h,b=SPECS[kind];v=p[key];c,d,g,l,e=colors(v['color'],v.get('tone',0));paper=PAPER
    a=Art(w,h,b if bleed else 0,dpi, paper if kind=='back' or key=='C' else l if key=='A' else d)
    W=a.W;X=W/2;T=p['theme'];cap=v['caption'];where=p['scene'];mot=p['motif'];small=kind=='mag'
    mark='AI 生成'; m=33 if small else 22
    if kind=='back':
        for j in range(6):a.rect(75+j*65,75,51,65,c,0,3)
        a.line([(X,182),(X,820)],d,2)
        a.rect(W-271,72,190,225,c,0,4);a.rect(W-259,84,166,201,c,0,2)
        icon(a,mot,W-176,166,110,c,d,paper)
        a.txt(W-176,242,'贴邮票处',23,d,148)
        a.txt(285,234,T,63*v.get("title_scale",1),d,440,True,850,7)
        a.txt(285,319,cap,34,c,450,True,650,6)
        for j in range(4):a.rect(X+80,440+101*j,X-173,2,d)
        a.txt(316,902,'江岸寄物    /    '+NAMES[key]+'    ·    '+mark,25,d,510)
        a.txt(W-276,902,'WUHAN   /   POSTCARD',22,d,398,False,700,3)
    elif key=='A':
        a.circle(X+W*.22,368,153,g)
        for x,y in [(X-335,293),(X+332,217),(X-231,389)]:
            for j in range(3):a.rect(x+j*35,y+j*12,102-j*12,8,paper,4)
        for u,z in [(0,0),(46,-34),(89,4)]:
            x=X+86+u;y=337+z;a.line([(x-14,y-9),(x,y),(x+15,y-13)],d,4)
        a.rect(-120,797,W+240,350,paper)
        a.rect(-120,787,W+240,31,d)
        scene(a,where,X,420,W+180,383,'#bd4a32' if where=='巴公' else c,d,paper,g,'#833726' if where=='巴公' else e)
        for i,x in enumerate([W*.014,W*.986]):
            tree(a,x,834,'#103f39','#61966a','#236655',45+i)
        a.txt(X,90,'W U H A N   /   J I A N G A N',25,d,W*.75,False,800,3)
        a.txt(X,200,T,134*v.get("title_scale",1),d,W*.78,True,880,12)
        for z in range(19):a.rect((z*237)%int(W),825+z%3*13,45,4,c)
        a.circle(X,817,79,paper);a.circle(X,817,70,d,4)
        icon(a,mot,X,816,116,d,c,paper)
        a.txt(X,928,cap,39,d,W*.52,True,800,5)
        a.txt(W*.849,921,mark,m,d,W*.17)
        a.txt(W*.151,921,'HANKOU',m,d,W*.17,False,850,2)
    elif key=='B':
        for i,t in [(42,4),(54,2)]:a.rect(i,i,W-i*2,1000-i*2,g,42,t)
        # 日月与拱形窗棂
        rad=min(280,X-115)
        for r,f in [(rad+37,g),(rad+32,d),(rad+20,g),(rad+17,c),(rad,g),(rad-6,d)]:
            arch(a,X,449-r,r*2,257+r,f)
        for j in range(37):
            ang=j*math.pi/36
            a.line([(X-r*math.cos(ang),449-r*math.sin(ang)) for r in [113,rad-9]],g,2)
        a.circle(X,444,133,d);a.circle(X,444,123,g);a.circle(X,444,112,d)
        a.circle(X,410,70,paper);a.circle(X-27,389,62,d)
        for x,y,r in [(-52,432,14),(-16,375,16),(84,401,8),(9,329,10)]:a.star(X+x,y,r,g)
        scene(a,where,X,526,rad*2-8,180,c,d,g,paper,c)
        a.rect(X-rad-40,704,rad*2+80,100,d)
        a.rect(X-rad-38,702,rad*2+76,7,g)
        for sign in [-1,1]:
            u=X+sign*((X+rad+34)/2-22)
            for j in range(3):
                a.line([(u+j*sign*11,442),(u+j*sign*11,650-j*20)],g,3)
            for y,r in [(153,35),(251,10),(306,21),(391,9),(716,22),(815,10)]:a.star(u,y,r,g)
            a.line([(X+sign*84,761),(X+sign*(rad+13),761)],g,3)
        icon(a,mot,X,763,92,g,paper,d)
        a.txt(X,102,'H A N K O U    /    N I G H T',22,g,W*.68,False,700,3)
        a.txt(X,846,T,82*v.get("title_scale",1),paper,W*.64,True,750,12)
        a.txt(X,915,cap,32,g,W*.55,True,650,6)
        a.txt(W-146,901,mark,m,paper,128)
    else:
        n=5 if W>1100 else 3;unit=min((W-142)/n,218);top=76
        tiles=[(c,paper,d),(g,d,c),(d,paper,g),(l,d,c),(e,paper,d)]
        seq=[mot,p['extra'],'花',{'月门':'月门','巴公':'拱窗','街巷':'梧桐','江景':'轮船'}[where],mot,'咖啡','单车','花',p['extra'],'猫',mot,'路灯','梧桐','雨伞',mot]
        for j in range(3):
            for i in range(n):
                x=X+(i-n/2)*unit;y=top+j*unit
                bg,f,s=tiles[(i+j*3)%5]
                a.rect(x+3,y+3,unit-6,unit-6,bg,unit*(.48 if (i+j)%2 else .1))
                icon(a,seq[j*n+i],x+unit/2,y+unit/2,unit*.81,f,s,bg)
        a.txt(X,805,T,95*v.get("title_scale",1),d,W*.75,False,900,9)
        a.txt(X,909,cap,38,d,W*.55,False,650,4)
        a.txt(W*.851,908,mark,m,d,W*.16)
        a.txt(W*.149,908,'WH  /  03',m,d,W*.16)
    return a.im


