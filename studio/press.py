from art import *
from agent import ROOT,validate
import csv,io,json,hashlib,zipfile,datetime,time,sys
from PIL import ImageCms,ImageFilter,ImageChops,PngImagePlugin
import pymupdf as pdf
import providers
PT=72/25.4
PRESETS=json.loads((ROOT/'studio/presets.json').read_text('utf8'))
LABELS=dict(card='明信片正面',back='明信片背面',bag='帆布袋印花',mag='冰箱贴')
SOURCES=[
('明信片','A6 双面模板，四边 3 mm，300 dpi','https://assets.ctfassets.net/d3bnr0l99nhx/5jZcppmgLnyvRuwpPI130V/c3fd76deabae3b13832d1687c736ae3c/Postcard_-_A6_-_Double_Sided.pdf'),
('帆布袋','袋身 380×420，印区 280×300 mm，3 mm 为项目另加的裁切余量','https://www.promostore.de/media/Standskizzen/200/Baumwolltasche-mit-lange-Henkeln-Fairtrade_Standskizze.pdf'),
('冰箱贴','70 mm 圆角方形软磁，四边 5 mm，圆角以工厂刀模为准','https://badgerdesign.com/wp-content/uploads/2021/09/Square-70mmx70mm.pdf'),
('街巷','梧桐与老街氛围','https://www.wuhan.gov.cn/sy/kwh/202512/t20251207_2691303.shtml'),
('巴公','红砖、地上三层与拱券','https://www.wuhan.gov.cn/zjwh/whly/202205/t20220524_1976148.shtml'),
('月门','咸安坊月亮门、巴公房子转角','https://www.wuhan.gov.cn/sy/whyw/202606/t20260612_2776504.shtml')]
def meta(id):
    return json.dumps(dict(Label='1',ContentProducer='江岸寄物',ProduceID=id,ReservedCode1='',ContentPropagator='',PropagateID='',ReservedCode2=''),ensure_ascii=False)
def png(im,path,id,dpi=300):
    m=PngImagePlugin.PngInfo();m.add_itxt('AIGC',meta(id));m.add_itxt('Description','AI 生成 · 江岸寄物')
    im.save(path,dpi=(dpi,dpi),pnginfo=m,compress_level=3)
@lru_cache(1)
def transform():
    return ImageCms.buildTransform(ImageCms.createProfile('sRGB'),ImageCms.getOpenProfile('C:/Windows/System32/spool/drivers/color/RSWOP.icm'),'RGB','CMYK')
def page(doc,img,kind):
    w,h,b=SPECS[kind];pg=doc.new_page(width=(w+2*b)*PT,height=(h+2*b)*PT)
    pg.set_bleedbox(pg.rect);pg.set_trimbox(pdf.Rect(b*PT,b*PT,(w+b)*PT,(h+b)*PT))
    cm=ImageCms.applyTransform(img,transform())
    pix=pdf.Pixmap(pdf.csCMYK,*cm.size,cm.tobytes(),False)
    ref=pg.insert_image(pg.rect,pixmap=pix,keep_proportion=False)
    doc.xref_set_key(ref,"ColorSpace","/DeviceCMYK")
def verify(path,kinds):
    checks=[]
    with pdf.open(path) as doc:
        if len(doc)!=len(kinds):raise ValueError('页数异常')
        for pg,kind in zip(doc,kinds):
            w,h,b=SPECS[kind]
            for box,dims in [(pg.trimbox,[b,b,w+b,h+b]),(pg.bleedbox,[0,0,w+2*b,h+2*b]),(pg.mediabox,[0,0,w+2*b,h+2*b])]:
                if max(abs(v/PT-u) for u,v in zip(dims,box))>.01:raise ValueError('页面尺寸异常')
            info=pg.get_images()[0]
            rect=pg.get_image_rects(info[0])[0]
            if max(abs(i-j) for i,j in zip(rect,pg.rect))>.04:raise ValueError("图像未延伸到整个出血范围")
            nx,ny=info[2:4];dpi=min(nx*25.4/(w+2*b),ny*25.4/(h+2*b))
            if dpi<299.99 or info[5]!='DeviceCMYK':raise ValueError('色彩或像素异常')
            checks.append(dict(file=path.name,page=pg.number+1,kind=kind,trim=f'{w} × {h}',full=f'{w+2*b} × {h+2*b}',bleed=b,px=f'{nx} × {ny}',dpi=round(dpi,2),color=info[5]))
    return checks
def mock(images):
    # 独立绘制袋坯、缝线、投影，不加载照片。
    im=Image.new('RGB',(1540,980),'#e9e3d8')
    def lay(obj,x,y,ang,blur=17):
        obj=obj.convert('RGBA').rotate(ang,Image.Resampling.BICUBIC,expand=True)
        shadow=Image.new('L',im.size);shadow.paste(obj.getchannel('A'),(x+10,y+21))
        im.paste('#594636',(0,0,*im.size),shadow.filter(ImageFilter.GaussianBlur(blur)).point(lambda v:v*.43))
        im.paste(obj,(x,y),obj)
    bag=Image.new('RGBA',(640,924));dr=ImageDraw.Draw(bag)
    for i in [0,16]:
        dr.rounded_rectangle((149+i,28+i,466+i,530+i),150,outline='#bcae95' if not i else '#ecdfc5',width=41)
    dr.rounded_rectangle((11,217,628,898),23,fill='#f7e9ce')
    dr.line([(14,263),(625,263)],'#d2bfa1',3)
    for u in [24,615]:
        for y in range(227,880,10):dr.line([(u,y),(u,y+5)],'#c2b294',2)
    for u in [166,441]:
        dr.rectangle((u,217,u+40,267),'#eaddc5','#c8b99e',2)
        dr.line([(u,217),(u+40,267),(u+40,217),(u,267)],'#c8b99e',2)
    bag.paste(images['bag'].resize((455,487),Image.Resampling.LANCZOS),(92,314))
    for i in range(17):
        u=14+i*36;dr.line([(u,878),(u+29,878)],'#d0bfa3',2)
    textured=ImageChops.multiply(bag.convert('RGB'),Image.effect_noise(bag.size,9).point(lambda a:min(255,a+120)).convert('RGB'))
    textured.putalpha(bag.getchannel('A'));lay(textured,748,0,-4)
    card=Image.new('RGB',(624,450),'#fffbef');card.paste(images['card'].resize((602,427),Image.Resampling.LANCZOS),(11,11))
    lay(card,65,86,6)
    mag=images['mag'].resize((270,270),Image.Resampling.LANCZOS)
    mask=Image.new('L',mag.size);ImageDraw.Draw(mask).rounded_rectangle((0,0,269,269),18,255)
    mag.putalpha(mask);lay(mag,335,602,-9,11)
    return im
def write_csv(path,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(rows)
from illustration import attachment,info,independent,print_art,prepare,names_for
from proof import marked,proof
import single
SOURCES+= [
('黄鹤楼','武汉市武昌区 · 五层飞檐、攒尖楼顶与金色琉璃瓦','https://www.wuchang.gov.cn/sghjjrfwz/bjww/202307/t20230704_2226374.html'),
('黄鹤楼','武汉市政府 · 现楼建筑形制与设计档案','https://www.wuhan.gov.cn/zjwh/whrw/202608/t20260826_2838750.shtml'),
('出血','Adobe · 裁切偏差与印刷标记','https://helpx.adobe.com/cn/illustrator/using/printers-marks-bleeds.html'),
('印花','Printful · 按面料工艺选择原图精度','https://help.printful.com/hc/en-us/articles/50264138559377-Is-there-a-difference-in-quality-between-150-and-300-DPI')]
def references(p):
    return [s for s in SOURCES if s[0] in ('明信片','帆布袋','冰箱贴','出血','印花',p['scene'])]
def archive_name(f):
    n=f.name
    if single.category(n):d=single.category(n)
    elif n.endswith('-独立图案.png'):d='01 独立图案'
    elif n=='尺寸与出血图解.pdf' or n.endswith('-proof.png') or n=='印前核验.csv':d='03 尺寸检查'
    elif n.endswith('-裁切标记.pdf'):d='02 印刷稿/可选_带角线'
    elif n.endswith('.pdf'):d='02 印刷稿'
    elif n.endswith('净稿.png'):d='02 印刷稿/可选_袋面直印'
    elif n.endswith('show.png') or n.endswith('card.png') or n.endswith('back.png') or n.endswith('-mag.png') or n.endswith('-bag.png'):d='04 效果预览'
    elif n=='送印说明.txt':return '00 请先读送印说明.txt'
    elif n in ['印前核验.csv','设计参数.json','素材来源表.csv','原画记录.json']:d='05 来源与复用'
    else:return None
    return d+'/'+n
def save_zip(out):
    tmp=out/'export.part'
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for path in sorted(out.iterdir()):
            name=archive_name(path)
            if name and path.is_file():z.write(path,name)
    tmp.replace(out/'全部文件.zip')
def build(p,out,engine='本地参数排版',progress=lambda x:None):
    validate(p);out=Path(out);out.mkdir(exist_ok=True,parents=True)
    names=names_for(p)
    ident=hashlib.sha256(json.dumps(p,ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:16]
    checks=[];originals={};rows=[['对应产物','图案与内容','来源与方法','用途与授权说明','标识或编号','源文件或参考地址']]
    for k in 'ABC':
        progress('正在制作 '+k+' · '+names[k]);images={}
        path=attachment(p,k)
        if path:
            if not path.is_file():raise ValueError('未找到本机对应原画，不能用其他建筑代替。请在原工作室复用或发起重新绘制。')
            record=info(path);originals[k]=record
            original=Image.open(path).convert('RGB')
            png(independent(original,k,p),out/(k+'-独立图案.png'),ident+'-'+k+'-art')
            master=record['generator']+' / '+record['model']
            rows.append([k+'-独立图案.png',p['theme']+' · '+names[k]+'，原画 '+'×'.join(map(str,original.size))+' px',master,'本项目 AI 生成；未嵌入参考网页图片','AI 生成 · '+record['sha256'],'原画记录.json / '+k])
        else:
            if p['scene']=='新主题':raise ValueError('原创主题还没有对应插画，已停止出稿。')
            master='项目原创几何绘图程序'
            png(render(p,k,'mag',600,False),out/(k+'-独立图案.png'),ident+'-'+k+'-art',600)
            rows.append([k+'-独立图案.png',p['theme']+' / '+p['scene']+' / '+p['motif']+' / '+names[k],master,'AI 生成图形，独立方形稿','AI 生成 · '+ident+'-'+k,'studio/art.py'])
        for product,kinds in [('明信片',['card','back']),('帆布袋',['bag']),('冰箱贴',['mag'])]:
            doc=pdf.open();id=ident+'-'+k+'-'+kinds[0];ppi=[]
            pdfpath=out/(k+'-'+product+'.pdf')
            for kind in kinds:
                if path:
                    img,density=print_art(p,k,kind,original)
                    if density<(149.9 if kind=='bag' else 299.9):raise ValueError('原图细节不足，已停止送印导出。')
                    ppi.append(density)
                else:img=render(p,k,kind);ppi.append('程序直绘')
                page(doc,img,kind)
                w,h,b=SPECS[kind]
                crop=img.crop((round(b*300/25.4),round(b*300/25.4),round(b*300/25.4)+round(w*300/25.4),round(b*300/25.4)+round(h*300/25.4)))
                if kind=='bag':
                    png(crop,out/(k+'-印花净稿.png'),id)
                    if path:
                        mini,density=print_art(p,k,kind,original,True)
                        if density<299.9:raise ValueError('小印花精度不足')
                        png(mini,out/(k+'-精细小印花净稿.png'),id+'-S')
                crop.thumbnail((1100,1100),Image.Resampling.LANCZOS);images[kind]=crop
                png(crop,out/(k+'-'+kind+'.png'),id,96)
            doc.set_metadata(dict(title=p['theme']+' · '+names[k]+' · '+product+' | AI 生成',author='江岸寄物',subject='AIGC '+meta(id),keywords='CMYK / SWOP / AI 生成'))
            doc.save(pdfpath,deflate=True,garbage=3);doc.close()
            marked(pdfpath,out/(pdfpath.stem+'-裁切标记.pdf'))
            for row,density in zip(verify(pdfpath,kinds),ppi):
                row.update(native=density,marks='四角8条，位于出血外');checks.append(row)
            rows.append([pdfpath.name+' 及对应净稿、角线和预览',p['theme']+' · '+names[k]+' / '+p[k]['caption']+' / '+p[k]['color'],engine+' · '+master,'AI 生成主画与本机排版，不使用网页图片','AI 生成 · '+id,k+'-独立图案.png + 设计参数.json'])
        png(mock(images),out/(k+'-show.png'),ident+'-'+k,96)
    progress('回读文件并标示裁切线、出血与安全区')
    proof(out,p,names,ident,png)
    single.generate(out,p,names,ident,progress)
    rows+=[['全部产品样机和图解','袋坯、卡纸、磁贴、投影、线框和单张尺寸示意','程序排版','本项目 AI 生成','非实拍，不可送印','studio/press.py + proof.py + single.py'],
           ['全部排字','Noto Serif SC、Noto Sans SC','本机 Windows 字体','SIL OFL 1.1，栅格排字，不分发字库','仅用于排版','https://github.com/notofonts/noto-cjk'],
           ['全部送印 PDF','CMYK 色彩转换','本机 RSWOP.icm','仅作转换，不分发色彩文件','打样时按厂方 ICC 复核','Windows / Agfa SWOP']]
    refs=references(p)
    rows += [[a,b,'公开规格与文字核对','仅作参考，未使用网站图片与排版图层','建筑为意象插画，非测绘图',c] for a,b,c in refs]
    write_csv(out/'素材来源表.csv',rows)
    write_csv(out/'印前核验.csv',[['文件','页','类型','净尺寸 mm','含出血 mm','单边出血 mm','版面像素','版面 ppi','色彩','主画原始有效 ppi','角线副本']]+[list(q.values()) for q in checks])
    data=dict(version=2,plan=p,engine=engine,created=datetime.datetime.now().isoformat(timespec='seconds'),checks=checks,id=ident,names=names,refs=refs,illustrated=list(originals),artCredits={k:{'model':v['model'],'generator':v['generator']} for k,v in originals.items()})
    (out/'设计参数.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
    if originals:(out/'原画记录.json').write_text(json.dumps(originals,ensure_ascii=False,indent=2),'utf8')
    (out/'送印说明.txt').write_text(f"""江岸寄物 · {p['theme']}　/　AI 生成
A {names['A']}　　B {names['B']}　　C {names['C']}
先看 01 三张独立图案，再看 02 内的九份 PDF。03 是尺寸说明，04 是示意图，05 是素材表与重排参数。

【印刷厂】请用「02 印刷稿」顶层的九份 CMYK PDF。按原始尺寸 100% 输出，不缩放，不再添加出血。三款各 4 页，包括明信片正反面、袋面、软磁。
如需裁切标记，改用「可选_带角线」内相应文件。额外白边仅用于放角线，每边 8 mm，在出血范围以外。两种交稿只能选一种，不重复印。
【单张出血图】03 尺寸检查内含每款明信片正面、背面、帆布袋印花和冰箱贴的独立文件。01 子目录为 12 张带尺寸箭头的 PNG，02 和 03 子目录为按交稿大小叠加标线的 PNG 与单页 PDF。尺寸示意用来检查，不可交给印厂代替 02 印刷稿。
【验收】尺寸与出血图解中的红线是稿件边缘，蓝线是成品边缘，绿色虚线是建议的图文安全线。四周多印的一圈底色或图像会在裁切时被切掉，以减少刀口小偏差引起的白边。说明图上的颜色辅助线不出现在送印原稿。
明信片 | 148×105 mm，四边各 3 mm，交稿 154×111 mm。正背两页同向，建议 300 g 可书写卡纸，横向短边翻转试印一张。
帆布袋 | 袋身 380×420 mm。印区 280×300 mm 居中，左右各 50 mm，上下各 60 mm。转印裁切 PDF 286×306 mm，本方案每边预留 3 mm。直印使用印花净稿 PNG（含设计底色），不是将整袋裁为 280×300 mm。
冰箱贴 | 70×70 mm 方形软磁，每边 5 mm，交稿 80×80 mm。边界框为正方形，圆角与最终刀模由厂方确认。
送印原稿 | DeviceCMYK，按本机 Agfa SWOP 转换，版面至少 300 ppi。材质、设备和色彩配置以承印方为准，先打样再量产。保留 AI 标识，出片前确认建筑和文案。"""+("""
【有独立插画的款式】单张原图保留像素，附 AI 标识栏。印前核验表同时列出最终版面及原图按实际印幅折算的精度。纸卡及软磁主画至少 300 ppi，大幅袋面主画按不低于 150 ppi 预留，建议适用的直喷工艺。需要原始细节 300 ppi 时改选 140×150 mm 精细小印花净稿，居中定位；不得把该文件扩大为大印区。""" if originals else ''),'utf-8-sig')
    progress('正在封装三款图案与送印文件')
    save_zip(out)
    return data

if __name__=='__main__':
    import argparse
    from agent import chat
    args=argparse.ArgumentParser();args.add_argument('--demo',type=int,choices=[1,2,3,4]);args.add_argument('--theme');args.add_argument('--plan');args.add_argument('--revise');args.add_argument('--out')
    args.add_argument('--chat-profile',default='codex')
    args.add_argument('--image-profile',default='codex')
    args.add_argument('--fresh',action='store_true')
    a=args.parse_args();(ROOT/'runtime').mkdir(exist_ok=True)
    if a.fresh and not (a.theme or a.revise):args.error('--fresh 配合 --theme 或 --revise 使用')
    if a.theme or a.revise:
        planner=providers.resolve(a.chat_profile,'chat')
        painter=providers.resolve(a.image_profile,'image')
    if a.revise and a.plan:
        prev=json.loads(Path(a.plan).read_text('utf-8-sig'));p=chat(a.revise,prev.get('plan',prev),fresh=a.fresh,profile=planner);source=planner.label()
    elif a.revise:args.error('--revise 需要 --plan 指定原始参数')
    elif a.theme:p=chat(a.theme,fresh=a.fresh,profile=planner);source=planner.label()
    elif a.plan:p=json.loads(Path(a.plan).read_text('utf-8-sig'));p=p.get('plan',p);source='本地设计参数复用'
    else:p=PRESETS[(a.demo or 1)-1];source='Codex gpt-6.3-astra / high 预设'
    if a.revise or a.theme:
        if p.get('action')=='答疑':
            print(p['reply']);raise SystemExit(0)
        prepare(p,prev.get('plan',prev) if a.revise else None,print,painter)
    folder=Path(a.out) if a.out else ROOT/'runtime'/format(time.time_ns(),'016x')
    if folder.exists() and any(folder.iterdir()):raise SystemExit('请指定空文件夹')
    build(p,folder,source,print);print(folder)




