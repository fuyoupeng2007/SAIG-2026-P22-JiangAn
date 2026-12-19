"""从送印 PDF 回读，不复用预览尺寸。送印净文件、带裁切标记文件、验收示意图相互独立。"""
from pathlib import Path
import pymupdf as pdf
from PIL import Image,ImageDraw
from art import font,SPECS
import io, math
PT=72/25.4
COLORS=['#c13e34','#0062a0','#137054']
INK='#173a33';GRAY='#52615c';OFF='#faf9f3'
SAFE={'card':4,'back':4,'bag':8,'mag':4}

def marked(src,dst):
    margin=8
    with pdf.open(src) as a,pdf.open() as out:
        for i,old in enumerate(a):
            w,h=old.rect.width/PT,old.rect.height/PT
            b=old.trimbox.x0/PT
            page=out.new_page(width=(w+2*margin)*PT,height=(h+2*margin)*PT)
            outer=pdf.Rect(margin*PT,margin*PT,(w+margin)*PT,(h+margin)*PT)
            page.show_pdf_page(outer,a,i,keep_proportion=False)
            page.set_bleedbox(outer)
            page.set_trimbox(pdf.Rect((margin+b)*PT,(margin+b)*PT,(w+margin-b)*PT,(h+margin-b)*PT))
            for dx,dy in [(1,1),(-1,1),(1,-1),(-1,-1)]:
                u=margin+(w if dx==1 else 0)
                v=margin+(h if dy==1 else 0)
                def ln(x,y,x1,y1):page.draw_line((x*PT,y*PT),(x1*PT,y1*PT),color=(0,0,0,1),width=.28)
                ln(u+dx*1.5,v-dy*b,u+dx*6.5,v-dy*b)
                ln(u-dx*b,v+dy*1.5,u-dx*b,v+dy*6.5)
        out.set_metadata(dict(title=src.stem+' · 含裁切标记 · AI 生成',subject=a.metadata['subject'],author='江岸寄物'))
        out.save(dst,garbage=4,deflate=True)
    with pdf.open(src) as a,pdf.open(dst) as b:
        if len(a)!=len(b):raise ValueError('裁切版页数不符')
        for p,q in zip(a,b):
            if len(q.get_drawings())!=8:raise ValueError('四角裁切标记异常')
            for r,s in [(p.trimbox,q.trimbox),(p.bleedbox,q.bleedbox)]:
                if max(abs(v+margin*PT-u) for v,u in zip(r,s))>.04:raise ValueError('裁切版页面框偏移')
            if p.get_images()[0][2:6]!=q.get_images()[0][2:6]:raise ValueError('裁切版图片不一致')
            if any((ln['rect'] & q.bleedbox).get_area()>0 for ln in q.get_drawings()):raise ValueError('裁切线进入出血区')

class Sheet:
    def __init__(s):
        s.im=Image.new('RGB',(2970,2100),OFF);s.d=ImageDraw.Draw(s.im)
    def box(s,x,y,w,h,c,t=0,r=0):
        s.d.rounded_rectangle((x,y,x+w,y+h),radius=r,outline=c if t else None,fill=None if t else c,width=t or 1)
    def text(s,x,y,val,size,c=INK,wt=550,anchor='lm',serif=False):
        s.d.text((x,y),val,c,font=font(size,serif,wt),anchor=anchor)
    def line(s,x,y,xx,yy,c,t=3):
        s.d.line([x,y,xx,yy],fill=c,width=t)
    def dashed(s,x,y,w,h,c,t=4):
        for k in range(0,w,20):
            for yy in [y,y+h]:s.line(x+k,yy,x+min(k+12,w),yy,c,t)
        for k in range(0,h,20):
            for xx in [x,x+w]:s.line(xx,y+k,xx,y+min(k+12,h),c,t)
    def dimension(s,x,y,x1,y1,label):
        hor=y==y1
        s.line(x,y,x1,y1,INK,2)
        for u,v,t in [(x,y,1),(x1,y1,-1)]:
            if hor:
                s.line(u,v-12,u,v+12,INK)
                s.line(u,v,u+t*13,v-6,INK)
                s.line(u,v,u+t*13,v+6,INK)
            else:
                s.line(u-12,v,u+12,v,INK)
                s.line(u,v,u-6,v+t*13,INK)
                s.line(u,v,u+6,v+t*13,INK)
        X=(x+x1)//2;Y=(y+y1)//2
        s.box(X-40,Y-22,80,44,'white');s.text(X,Y,str(label),32,INK,700,'mm')
    def panel(s,col,title,pg,kind,desc):
        x=90+col*940;mid=x+455
        s.box(x,405,910,1340,'#ffffff',r=24)
        s.text(x+48,489,title,53,INK,820)
        s.text(x+48,573,desc,34,GRAY)
        w,h,b=SPECS[kind]
        safe=SAFE[kind]
        scale=min(696/(w+2*b),650/(h+2*b))
        W,H=round((w+2*b)*scale),round((h+2*b)*scale)
        X,Y=mid-W//2-12,972-H//2
        pix=pg.get_pixmap(matrix=pdf.Matrix(W/pg.rect.width,H/pg.rect.height),alpha=False)
        img=Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
        s.im.paste(img,(X,Y))
        off=round(scale*b);inner=round(scale*(b+safe))
        for color,width in [('white',9),(COLORS[0],5)]:s.box(X,Y,W,H,color,width)
        for color,width in [('white',8),(COLORS[1],4)]:s.box(X+off,Y+off,W-2*off,H-2*off,color,width)
        for color,width in [('white',8),(COLORS[2],4)]:s.dashed(X+inner,Y+inner,W-2*inner,H-2*inner,color,width)
        s.dimension(X+off,Y+H+44,X+W-off,Y+H+44,w)
        s.dimension(X+W+51,Y+off,X+W+51,Y+H-off,h)
        s.line(x+48,1408,x+862,1408,'#dcded5',2)
        for j,(name,num,c) in enumerate([('裁切后净尺寸',f'{w} × {h} mm',COLORS[1]),('四边各加',f'{b} mm 出血',COLORS[0]),('含出血交稿',f'{w+2*b} × {h+2*b} mm',INK),('建议图文内缩',f'至少 {safe} mm',COLORS[2])]):
            yy=1464+75*j
            s.text(x+48,yy,name,35,GRAY)
            s.text(x+856,yy,num,37,c,720,'rm')

def proof(out,p,names,ident,png):
    with pdf.open() as doc:
        for k in 'ABC':
            s=Sheet();s.text(92,103,'22    /    老街文创图案设计助手     ·     AI 生成',35,GRAY,630)
            s.text(2880,103,'验收示意图    /    请勿送印',38,COLORS[0],760,'rm')
            s.text(87,218,f"{p['theme']}    {k}  ·  {names[k]} ",79,INK,860,'lm',True)
            for x,c,txt in zip([100,1000,1920],COLORS,['红实线    稿件外缘，底色延伸到这里','蓝实线    裁切线，沿此线裁成成品','绿虚线    安全线，重要图文放在线内']):
                if c==COLORS[2]:
                    for dx in range(0,80,20):s.line(x+dx,334,x+dx+13,334,c,7)
                else:s.line(x,334,x+76,334,c,7)
                s.text(x+98,334,txt,36,c,660)
            for i,(prod,kind,title,caption) in enumerate([
                ('明信片','card','01     双面明信片','A6 横式，正反面同尺寸'),
                ('帆布袋','bag','02     帆布袋印花','袋身 380 × 420 mm，印花居中'),
                ('冰箱贴','mag','03     方形软磁冰箱贴','70 mm 方形，圆角按承印方刀模')]):
                with pdf.open(out/f'{k}-{prod}.pdf') as src:s.panel(i,title,src[0],kind,caption)
            s.text(94,1831,'红线与蓝线之间是出血。裁切时这圈会被切掉，哪怕刀口稍有偏移，成品边缘也不容易露白。',45,INK,700)
            s.text(94,1917,'袋面转印裁切预留 3 mm。直接印花可用包内净稿，左右留 50 mm、上下留 60 mm。图例为缩放示意，尺寸以毫米标注为准。',35,GRAY)
            s.line(94,1982,2875,1982,'#b9beb0',3)
            s.text(94,2033,'江岸寄物     /     送印请使用「02 印刷稿」中的 100% 原尺寸 PDF。辅助线仅用于本页。',31,GRAY)
            s.text(2875,2033,str('ABC'.index(k)+1)+'     /     3',34,INK,700,'rm')
            bf=io.BytesIO();s.im.save(bf,'JPEG',quality=93,subsampling=0)
            page=doc.new_page(width=297*PT,height=210*PT);page.insert_image(page.rect,stream=bf.getvalue())
            png(s.im.resize((1485,1050),Image.Resampling.LANCZOS),out/(k+'-proof.png'),ident+'-'+k+'-proof',127)
        doc.set_metadata(dict(title=p['theme']+' · 尺寸与出血图解 · AI 生成',author='江岸寄物'))
        doc.save(out/'尺寸与出血图解.pdf')

