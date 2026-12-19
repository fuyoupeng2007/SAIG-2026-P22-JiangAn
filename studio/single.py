"""逐张读取印刷 PDF 的 MediaBox、TrimBox、BleedBox，另做带尺寸的单图与 1:1 标线页。"""
from pathlib import Path
import io, math, json, zipfile
import pymupdf as pdf
from PIL import Image, ImageDraw, PngImagePlugin
from art import font, SPECS
from proof import SAFE, PT

FACES={'card':('明信片','明信片正面',0),'back':('明信片','明信片背面',1),
       'bag':('帆布袋','帆布袋印花',0),'mag':('冰箱贴','冰箱贴',0)}
RED='#c23930';BLUE='#08609b';GREEN='#087057';INK='#173f38';GRAY='#51655e'
PAPER='#f9f9f4';HAIR='#cbd3cb';WHITE='#ffffff'
EXT=('-出血尺寸图.png','-原尺寸标线.pdf','-原尺寸标线.png')
PROOF_PACK='12张单品出血图.zip'
PROOF_FOLDERS=('01 单张出血尺寸图','03 原尺寸标线 PDF','02 原尺寸标线 PNG')
def category(filename):
    for suffix,folder in zip(EXT,PROOF_FOLDERS):
        if filename.endswith(suffix):return '03 尺寸检查/'+folder
    return ''
def save_diagrams(path):
    dst=path/PROOF_PACK
    tmp=path/'proofs.part'
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_STORED) as z:
        for k in 'ABC':
            for face in FACES:
                n=names(k,face)[0]
                z.write(path/n,n)
    tmp.replace(dst)

def names(k,face):
    return tuple(k+'-'+FACES[face][1]+part for part in EXT)
def all_files():
    return [n for k in 'ABC' for face in FACES for n in names(k,face)]
def measured(page,face):
    w,h,b=SPECS[face]
    full=page.bleedbox;trim=page.trimbox
    vals=[full.width,full.height,trim.width,trim.height,trim.x0-full.x0,trim.y0-full.y0,full.x1-trim.x1,full.y1-trim.y1]
    targets=[w+2*b,h+2*b,w,h,b,b,b,b]
    if page.rotation or max(abs(v/PT-t) for v,t in zip(vals,targets))>.012 or max(abs(a-b) for a,b in zip(full,page.rect))>.03:
        raise ValueError('实际送印稿的裁切或出血尺寸不符，已暂停制作标线图。')
    return tuple(round(u/PT) for u in vals[:5])
def rgb(color):return tuple(int(color[i:i+2],16)/255 for i in (1,3,5))
def metadata(ident):
    return json.dumps(dict(Label='1',ContentProducer='江岸寄物',ProduceID=ident,ReservedCode1='',ContentPropagator='',PropagateID='',ReservedCode2=''),ensure_ascii=False)
def preview(page,w,h,clip=None):
    area=clip or page.rect
    pm=page.get_pixmap(matrix=pdf.Matrix(w/area.width,h/area.height),clip=clip,alpha=False)
    return Image.frombytes('RGB',(pm.width,pm.height),pm.samples).crop((0,0,w,h))
def tagged_png(im,path,ident,dpi):
    meta=PngImagePlugin.PngInfo();meta.add_itxt('AIGC',metadata(ident));meta.add_itxt('Description','AI 生成 · 单张出血尺寸示意 · 请勿送印')
    im.save(path,dpi=(dpi,dpi),pnginfo=meta,compress_level=3)
class Diagram:
    def __init__(self):
        self.im=Image.new('RGB',(2480,1754),PAPER)
        self.d=ImageDraw.Draw(self.im)
    def text(self,x,y,content,sz,fill=INK,bold=600,anchor='lm',serif=False,limit=None):
        f=font(sz,serif,bold)
        if limit and f.getlength(content)>limit:f=font(max(14,int(sz*limit/f.getlength(content))),serif,bold)
        self.d.text((x,y),content,fill,font=f,anchor=anchor)
    def line(self,x,y,xx,yy,c=INK,t=3):
        self.d.line([x,y,xx,yy],fill=c,width=t)
    def segment(self,a,b,c,d,col,width=4,dash=False):
        if not dash:return self.line(a,b,c,d,col,width)
        distance=max(abs(c-a),abs(d-b))
        if not distance:return
        dx=(c-a)/distance;dy=(d-b)/distance
        for j in range(0,round(distance),26):
            end=min(j+16,distance)
            self.line(round(a+dx*j),round(b+dy*j),round(a+dx*end),round(b+dy*end),col,width)
    def frame(self,x,y,w,h,col,dashed=False,corner=False):
        edges=[(x,y,x+w,y),(x,y,x,y+h)]
        if not corner:edges+=[(x+w,y,x+w,y+h),(x,y+h,x+w,y+h)]
        for color,width in [(WHITE,9),(col,5)]:
            for edge in edges:self.segment(*edge,color,width,dashed)
    def dim(self,x,y,xx,yy,offset,txt,col):
        hor=(y==yy);sign=1 if offset>0 else -1
        dx,dy=(0,1) if hor else (1,0)
        for u,v in [(x,y),(xx,yy)]:
            self.line(u+dx*sign*9,v+dy*sign*9,u+dx*(offset+sign*15),v+dy*(offset+sign*15),col,2)
        ax,ay,bx,by=x+dx*offset,y+dy*offset,xx+dx*offset,yy+dy*offset
        self.line(ax,ay,bx,by,col,3)
        for u,v,q in [(ax,ay,1),(bx,by,-1)]:
            self.d.polygon([(u,v),(u+dy*q*25+dx*9,v+dx*q*25+dy*9),(u+dy*q*25-dx*9,v+dx*q*25-dy*9)],col)
        f=font(39,False,730)
        length=math.ceil(f.getlength(txt))+52
        box=Image.new('RGB',(length,66),PAPER)
        ImageDraw.Draw(box).text((length//2,30),txt,col,font=f,anchor='mm')
        if not hor:box=box.transpose(Image.Transpose.ROTATE_90 if offset<0 else Image.Transpose.ROTATE_270)
        self.im.paste(box,((ax+bx-box.width)//2,(ay+by-box.height)//2))
    def draw(self,page,p,k,face,name):
        fw,fh,w,h,b=measured(page,face)
        safe=SAFE[face];isbag=face=='bag';label=FACES[face][1]
        self.d.rounded_rectangle([84,70,212,198],21,fill=INK)
        self.text(148,127,k,85,WHITE,790,'mm',True)
        self.text(254,88,p['theme']+'   /   '+name,37,GRAY,640,limit=1100)
        self.text(248,167,label+' · 出血尺寸图',70,INK,860,serif=True)
        self.text(2392,90,'江岸寄物     /     AI 生成',35,GRAY,600,'rm')
        self.text(2392,169,'尺寸示意图，请勿送印',42,RED,720,'rm')
        self.line(84,260,2396,260,HAIR,3)
        scale=min(1276/fw,1020/fh)
        W,H=round(fw*scale),round(fh*scale)
        X,Y=836-W//2,901-H//2
        self.im.paste(preview(page,W,H),(X,Y))
        ox,oy=round(W*b/fw),round(H*b/fh)
        ix,iy=round(W*(b+safe)/fw),round(H*(b+safe)/fh)
        self.frame(X,Y,W,H,RED)
        self.frame(X+ox,Y+oy,W-ox*2,H-oy*2,BLUE)
        self.frame(X+ix,Y+iy,W-ix*2,H-iy*2,GREEN,True)
        self.dim(X,Y,X+W,Y,-75,'含出血  '+str(fw)+' mm',RED)
        self.dim(X+W,Y,X+W,Y+H,75,str(fh)+' mm',RED)
        self.dim(X+ox,Y+H-oy,X+W-ox,Y+H-oy,oy+75,('净印区' if isbag else '成品')+'  '+str(w)+' mm',BLUE)
        self.dim(X+ox,Y+oy,X+ox,Y+H-oy,-ox-75,str(h)+' mm',BLUE)
        self.line(1634,332,1634,1471,HAIR,2)
        x=1714;right=2391
        for j,(col,tag,nx,ny) in enumerate([(RED,'含出血交稿尺寸',fw,fh),(BLUE,'裁切后净印区' if isbag else '裁切后成品尺寸',w,h)]):
            y=360+j*223
            self.line(x,y,x+73,y,col,8)
            self.text(x+98,y-1,tag,38,col,680)
            self.text(x-2,y+94,f'{nx} × {ny} mm',70,INK,800,limit=670)
        self.line(x,775,right,775,HAIR,2)
        self.text(x,844,'上下左右各出血',40,GRAY)
        self.text(right,842,f'{b} mm',54,RED,800,'rm')
        self.text(x,940,'建议安全线内缩',40,GRAY)
        self.text(right,938,f'{safe} mm',54,GREEN,800,'rm')
        self.line(x,1007,right,1007,HAIR,2)
        self.text(x,1082,'左上角放大',38,INK,720)
        x1=x+2;y1=1178;cw=302;ch=250
        sc=192/(safe+b)
        clip=pdf.Rect(0,0,cw/sc*PT,ch/sc*PT)
        self.im.paste(preview(page,cw,ch,clip),(x1,y1))
        for m,color,title,dash in [(0,RED,'交稿外缘',False),(b,BLUE,'裁切线',False),(b+safe,GREEN,'图文安全线',True)]:
            u=round(m*sc)
            self.frame(x1+u,y1+u,cw-u,ch-u,color,dash,True)
            self.segment(x1+cw+12,y1+u,x1+cw+91,y1+u,color,4,dash)
            self.text(x1+cw+113,y1+u-2,title,34,color,700)
        self.line(84,1540,2396,1540,HAIR,3)
        self.text(85,1608,f'红线到蓝线之间是出血，每边 {b} mm。标题和主体建议留在绿色虚线内。',41,INK,680,limit=2305)
        hint={'card':'正背同尺寸。双面印刷用同款明信片 PDF 的两页，正背同向，按原尺寸输出。',
              'back':'背面与正面同向。右上方为贴邮票处，虚线仅标示安全范围，不会印到成品上。',
              'bag':'图示为转印裁切范围。袋身 380 × 420 mm，净印区居中，左右各留 50 mm、上下各留 60 mm。',
              'mag':'按方形软磁标注，圆角和最终刀模由承印厂确认。不要自行重复添加出血。'}[face]
        self.text(85,1684,hint,34,GRAY,540,limit=2075)
        self.text(2392,1684,'尺寸单位  mm',32,GRAY,660,'rm')
        return self.im

def bar(pg,center,y,height,maxwidth,text,col):
    # 在出血边内加微型尺寸签，不覆盖成品图文。
    size=86;f=font(size,False,710)
    wid=math.ceil(f.getlength(text))+102
    im=Image.new('RGB',(wid,130),col)
    ImageDraw.Draw(im).text((wid//2,61),text,fill=WHITE,font=f,anchor='mm')
    buf=io.BytesIO();im.save(buf,'PNG')
    width=min(height*wid/130,maxwidth)
    height=width*130/wid
    pg.insert_image(pdf.Rect((center-width/2)*PT,(y-height/2)*PT,(center+width/2)*PT,(y+height/2)*PT),stream=buf.getvalue(),keep_proportion=False)
def exact_pdf(src,num,dst,k,face,p,name,ident):
    fw,fh,w,h,b=measured(src[num],face);safe=SAFE[face]
    with pdf.open() as target:
        target.insert_pdf(src,from_page=num,to_page=num)
        page=target[0]
        # 原图和成品框保持原位，矢量标线只在本页副本出现。
        page.set_bleedbox(page.rect)
        page.set_trimbox(pdf.Rect(b*PT,b*PT,(fw-b)*PT,(fh-b)*PT))
        axis=0.23 if face!='bag' else 0.33
        for pos,color,dashes in [(0,RED,None),(b,BLUE,None),(b+safe,GREEN,'[6 4] 0')]:
            rect=pdf.Rect(pos*PT,pos*PT,(fw-pos)*PT,(fh-pos)*PT)
            for col,thickness in [(WHITE,axis+.24),(color,axis)]:
                page.draw_rect(rect,color=rgb(col),width=thickness*PT*(2 if not pos else 1),dashes=dashes)
        bar(page,fw/2,b*.52,b*.70,fw-2*b,'含出血 '+str(fw)+' × '+str(fh)+' mm    /    四边各 '+str(b)+' mm    /    示意勿印',RED)
        label='净印区' if face=='bag' else '成品'
        bar(page,fw/2,fh-b*.52,b*.70,fw-2*b,f'{label} {w} × {h} mm    /    安全线内缩 {safe} mm    /    AI 生成',BLUE)
        title=f"{p['theme']} · {k} {name} · {FACES[face][1]} · 原尺寸标线示意 · AI 生成 · 勿送印"
        target.set_metadata(dict(title=title,author='江岸寄物',subject='AIGC '+metadata(ident),keywords=f'Bleed {fw}x{fh} mm / Trim {w}x{h} mm / {b} mm / Proof only'))
        target.save(dst,deflate=True,garbage=3)
    with pdf.open(dst) as doc:
        if len(doc)!=1 or measured(doc[0],face)!=(fw,fh,w,h,b):raise ValueError('单张标线 PDF 尺寸异常。')
        strokes=doc[0].get_drawings()
        if len(strokes)!=6:raise ValueError('单张标线不完整。')
        for drawing,d in zip(strokes[1::2],(0,b,b+safe)):
            if max(abs(u/PT-v) for u,v in zip(drawing['rect'],(d,d,fw-d,fh-d)))>.015:raise ValueError('单张标线几何偏移。')
def generate_face(src,num,out,p,k,face,name,ident):
    dest1,dest2,dest3=[out/n for n in names(k,face)]
    key=ident+'-'+k+'-'+face
    tagged_png(Diagram().draw(src[num],p,k,face,name),dest1,key+'-diagram',300)
    exact_pdf(src,num,dest2,k,face,p,name,key+'-lines')
    with pdf.open(dest2) as doc:
        page=doc[0]
        pix=page.get_pixmap(dpi=300,alpha=False)
        if (pix.width,pix.height)!=tuple(src[num].get_images()[0][2:4]):raise ValueError('原尺寸位图像素与印刷稿不一致。')
        tagged_png(Image.frombytes('RGB',(pix.width,pix.height),pix.samples),dest3,key+'-true',300)
def generate(out,p,labels,ident,progress=lambda s:None):
    for k in 'ABC':
        progress('正在标注 '+k+' 款的四张单品出血图')
        for face,(prod,_,num) in FACES.items():
            with pdf.open(out/f'{k}-{prod}.pdf') as src:
                generate_face(src,num,out,p,k,face,labels[k],ident)
    save_diagrams(out)
def regenerate(path):
    path=Path(path)
    data=json.loads((path/'设计参数.json').read_text('utf8'))
    if data.get('version',1)<2:raise ValueError('需使用带成品框和出血框的新版作品。')
    generate(path,data['plan'],data['names'],data['id'],print)
if __name__=='__main__':
    import sys
    for path in sys.argv[1:]:regenerate(path)
