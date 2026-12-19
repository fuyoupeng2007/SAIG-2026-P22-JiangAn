import sys,zipfile,hashlib,io,json,os,csv
from pathlib import Path
from PIL import Image
base=Path(sys.argv[1] if len(sys.argv)>1 else Path(__file__).resolve().parents[1]).resolve()
import pymupdf as pdf
import single
def dim(a,mm):
 assert abs(a*25.4/72-mm)<0.02,(a,mm)
counter=0
for f in sorted((base/'samples').glob('[1234]')):
 data=json.loads((f/'设计参数.json').read_text('utf8'))
 assert len(data['checks'])==12
 assert len(list(f.glob('*-独立图案.png')))==3
 if (f/'全部文件.zip').exists():
  with zipfile.ZipFile(f/'全部文件.zip') as z:
   assert z.testzip()==None
   assert len([n for n in z.namelist() if n.split('/')[0]=='01 独立图案'])==3
   assert len([n for n in z.namelist() if n.startswith('02 印刷稿/') and n.count('/')==1])==9
   assert all(not n.startswith('runtime') for n in z.namelist())
 with pdf.open(f/'尺寸与出血图解.pdf') as book:assert len(book)==3
 for k in 'ABC':
  for name,w,h,b,tot in [('明信片',148,105,3,2),('帆布袋',280,300,3,1),('冰箱贴',70,70,5,1)]:
   with pdf.open(f/f'{k}-{name}.pdf') as doc,pdf.open(f/f'{k}-{name}-裁切标记.pdf') as marks:
    assert len(doc)==len(marks)==tot
    for i,page in enumerate(doc):
     marked=marks[i]; counter+=1
     assert not page.get_drawings()
     xref=page.get_images()[0][0]
     dims=page.get_images()[0][2:6]
     assert dims[-1]=='DeviceCMYK' and dims[2]==8
     assert min(dims[0]*25.4/(w+2*b),dims[1]*25.4/(h+2*b))>=299.995
     assert hashlib.sha256(doc.xref_stream_raw(xref)).digest()==hashlib.sha256(marks.xref_stream_raw(marked.get_images()[0][0])).digest()
     for pg,extra in [(page,0),(marked,8)]:
      for box,offset,X,Y in [(pg.trimbox,b+extra,w,h),(pg.bleedbox,extra,w+2*b,h+2*b),(pg.mediabox,0,w+2*b+2*extra,h+2*b+2*extra)]:
       dim(box.x0,offset);dim(box.y0,offset);dim(box.width,X);dim(box.height,Y)
      rect=pg.get_image_rects(pg.get_images()[0][0])[0]
      assert max(abs(x-y) for x,y in zip(rect,pg.bleedbox))<.04
     assert len(marked.get_drawings())==8
     for obj in marked.get_drawings():
      r= obj['rect']; bl=marked.bleedbox
      assert r.x1<bl.x0 or r.x0>bl.x1 or r.y1<bl.y0 or r.y0>bl.y1
     assert 'AI 生成' in doc.metadata['title'] and 'AIGC' in doc.metadata['subject']
     pic=page.get_pixmap(matrix=pdf.Matrix(.25,.25),alpha=False)
     assert len(set(pic.samples))>50
  for img in f.glob(k+'*.png'):
   with Image.open(img) as im:
    assert 'AIGC' in im.info
    if '精细' in img.name:
     assert im.width>=1653 and im.height>=1771 and im.info['dpi'][0]>299.9
    im.verify()
 for k in 'ABC':
  for face,(prod,label,index) in single.FACES.items():
   sheet,vector,raster=[f/n for n in single.names(k,face)]
   with pdf.open(f/f'{k}-{prod}.pdf') as source,pdf.open(vector) as marked:
    orig=source[index];pg=marked[0]
    assert len(marked)==1 and single.measured(pg,face)==single.measured(orig,face)
    w,h,b=single.SPECS[face]
    assert '勿送印' in marked.metadata['title'] and 'AIGC' in marked.metadata['subject']
    def master(doc,page):
     img=next(x for x in page.get_images() if x[5]=='DeviceCMYK')
     return hashlib.sha256(doc.xref_stream_raw(img[0])).digest()
    assert master(source,orig)==master(marked,pg)
    linework=pg.get_drawings()
    assert len(linework)==6
    for stroke,d,color in zip(linework[1::2],(0,b,b+single.SAFE[face]),(single.RED,single.BLUE,single.GREEN)):
     dim(stroke['rect'].x0,d);dim(stroke['rect'].y0,d)
     dim(stroke['rect'].width,w+2*b-2*d);dim(stroke['rect'].height,h+2*b-2*d)
     assert max(abs(i-j) for i,j in zip(single.rgb(color),stroke['color']))<.005
    assert '6 4' in linework[-1]['dashes']
    with Image.open(raster) as img:
     assert img.size==tuple(orig.get_images()[0][2:4]) and abs(img.info['dpi'][0]-300)<.1
    with Image.open(sheet) as img:assert img.size==(2480,1754)
 if f.name=='4':
  assert '黄鹤楼' in data['plan']['theme']
  for k in 'ABC':
   file=base/'studio'/'ai'/'黄鹤楼'/(k+'.png')
   assert hashlib.sha256(file.read_bytes()).hexdigest()==json.loads((f/'原画记录.json').read_text('utf8'))[k]['sha256']
 print('PASS',f.name,data['plan']['theme'],flush=True)
print('pass',counter,'single diagrams, original CMYK images and guide geometry checked')
print('pass',counter,'pages x 2 versions, full bleed and original ink bytes match')

