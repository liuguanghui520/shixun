"""Three orthogonal control drawings of actual guide assembly. No perspective camera."""
from pathlib import Path
import json
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import os,sys
BASE=Path(__file__).resolve().parents[1];ROOT=BASE.parents[3]
CACHE=ROOT/'.cache/washC/01'
DST=CACHE if '--candidate' in sys.argv else BASE/'Reference'
data=np.load(CACHE/'rise.npz')
manifest,colors=json.loads(str(data['all']))
swatches=json.loads((BASE/'PBR/Atlas.json').read_text('utf8'))['tiles']
ink='#153849'
dark='#0b2839'
accent='#008991'
pale='#548093'
grid='#dce7eb'
amber='#e69030'
font=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/'msyh.ttc'
fonts={i:ImageFont.truetype(str(font),i) for i in (16,18,20,24,26,32,38)}
im=Image.new('RGB',(1900,1340),'#f3f7f9')
d=ImageDraw.Draw(im)
def label(x,y,t,sz=20,fill=ink):
    d.text((x,y),t,font=fonts[sz],fill=fill,anchor='lm')
def plate(x,y,w,h,title,axes):
    d.rounded_rectangle((x,y,x+w,y+h),radius=14,fill='white',outline=grid,width=2)
    label(x+26,y+34,title,24)
    label(x+w-196,y+34,axes,16,pale)
    d.line([(x+24,y+64),(x+w-24,y+64)],fill=grid,width=2)
label(42,54,'CAR_001     清洗滑台与转位座',38)
label(42,104,'工作悬停，行程 66%    /    三组正投影    /    单位 mm    /    可视化设计',20,pale)
label(1520,54,'WASH C     •     01',32,accent)
label(1520,102,'运动核查用图，非制造依据',18,pale)
# Snapshot Blender coordinates are original +X,+Z,+Y. Orthographic axes use these.
palette=np.asarray([row[1] for row in swatches],float)
v=[];t=[];c=[];offset=0
for n in manifest:
    if not n.startswith('WC_'):continue
    q=data[n+'_v'];tri=data[n+'_t'];uv=data[n+'_uv'];ij=(uv[tri[:,0]]*4).astype(int)
    v.append(q);t.append(tri+offset);c.append(palette[ij[:,0]+4*ij[:,1]])
    offset+=len(q)
v=np.concatenate(v);t=np.concatenate(t);c=np.concatenate(c)
def panel(x,y,w,h,title,axes,a,b,ca,cb,scale):
    plate(x,y,w,h,title,axes)
    s=scale
    origin=np.array([x+w*.5-ca*s,y+30+h*.5+cb*s])
    def pt(u,v):return tuple(np.rint(origin+[u*s,-v*s]).astype(int))
    for k in range(-8,9):
        gx,gy=pt(k*.5,k*.5)
        if x+24<gx<x+w-24:d.line((gx,y+76,gx,y+h-24),fill=grid)
        if y+78<gy<y+h-24:d.line((x+24,gy,x+w-24,gy),fill=grid)
    p=(origin+v[:,[a,b]]*np.array([s,-s]))[t]
    q=v[t,3-a-b]
    n=np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]) if np.__version__.startswith('1.') else (p[:,1,0]-p[:,0,0])*(p[:,2,1]-p[:,0,1])-(p[:,1,1]-p[:,0,1])*(p[:,2,0]-p[:,0,0])
    sign=np.cross(np.eye(3)[a],np.eye(3)[b])[3-a-b]
    brightness=.87+.13*(q.mean(1)-q.min())/max(.001,q.max()-q.min())
    col=np.clip(c*brightness[:,None],0,255).astype(int)
    for i in np.argsort(q.mean(1)*sign):
        if n[i]>=-.03:continue
        d.polygon(list(map(tuple,p[i].round().astype(int))),fill=tuple(col[i]))
    return pt
# Separate two rail views at common scale. Fit the end view at higher enlargement.
a=panel(40,148,1140,578,'01    导轨正视','沿滚刷轴向',1,2,1.285,.813,232)
b=panel(40,742,1140,558,'02    导轨俯视','沿法向',1,0,1.285,-.221,232)
c1=panel(1200,148,660,578,'03    末端视图','沿坡向',0,2,-.21,.79,350)
plate(1200,742,660,558,'04    装配取值','工作姿态')
for j,(key,val) in enumerate([('固定轨 / 滑动节','1 / 4'),('单节本体长度','1 782'),('导轨最小搭接','714.5'),('双联缸中心距','164'),('转位座外径 / 旋转角','470 / 90°'),('每道拖链节数 / 节距','36 / 44'),('弯曲中心半径','52'),('滚刷中心名义法向距','680')]):
    y=842+j*52
    label(1230,y,key)
    label(1640,y,val,20,accent)
    if j!=7:d.line((1230,y+26,1830,y+26),fill=grid)
def scale_line(x,y,length,size):
    d.line((x,y,x+length,y),fill=ink,width=3)
    for p in (x,x+length):d.line((p,y-6,p,y+6),fill=ink,width=3)
    label(x+length+15,y,size,16,pale)
scale_line(90,676,232,'1 000')
scale_line(90,1250,232,'1 000')
scale_line(1245,676,175,'500')
im.save(DST/'Orthos.png')
print(len(v),len(t))
