"""Independent double precision evaluation of nozzle axes and drop sparsity.
Read only project sources, no editor or network. Writes a JSON report on D."""
import math,json,hashlib
from pathlib import Path
from math import sin,sqrt
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
SH=ROOT/'engine/CarTwinWashC/Assets/Shaders'
def frac(x):return x-math.floor(x)
def rand(i):return frac(sin(i*1.486+71.3)*9451.247)
def bead(x,y):
    a,b,c=frac(x*.1013),frac(y*.0812),frac(x*.1037)
    n=a*(b+27.97)+b*(c+27.97)+c*(a+27.97)
    return frac((a+b+2*n)*(c+n))
def unit_y(x,y,z):return y/sqrt(x*x+y*y+z*z)
def water():
    out={'formulaPrecision':'CPU float64, not GPU pixels','sourceSHA256':{}}
    for name,symbols in [('WashCSpray.shader',['.003-dist','1.481+.247','WCRand','axis*.058','-.08*t*t','.505*radial']),
                         ('WashCSurface.hlsl',['WCBead(cells,.53','WCBead(secondary,.62','phase*.97','phase*2.32']),
                         ('WashCPile.shader',['.00072-d','.013*fold*fold'])]:
        raw=(SH/name).read_bytes()
        assert all(sym.encode() in raw for sym in symbols)
        out['sourceSHA256'][name]=hashlib.sha256(raw).hexdigest()
    drops=[]
    for x,y,gate,k in [(110,54,.53,.97),(199,136,.62,2.32)]:
        n=sum(bead(i+31.13,j+31.13)>gate+.095 for i in range(x) for j in range(y))
        assert .22<n/(x*y)<.44
        drops.append({'grid':[x,y],'aboveHalfWeight':n,'fraction':n/(x*y),
                      'carrierSlopeMps':-.51*k/(10.7 if x==110 else 27.2)})
    out['cells']=drops
    rawCross=0;minimum=1;maxJet=0;minJet=1;minHalf=1;maxHalf=0
    groups=dict(core=0,veil=0,fling=0,drop=0)
    for i in range(585):
        b,k=divmod(i,39); r=rand(i+37);p=rand(i+9); row=k//13
        s=-1 if row==0 else 1
        dx,dy,y=(s*.055,-1,.210) if row!=2 else (.98,-.15,.54)
        a=unit_y(dx,dy,0)
        v=unit_y(dy,dx,0)
        nozzle=y+a*.058
        kind='core' if not b else 'veil' if b%5==2 else 'fling' if b%3==1 else 'drop'
        groups[kind]+=1
        for step in range(60):
            clock=step/8
            t=frac(clock*(4.6+1.9*r)+p); e=.5+.5*sin(clock*(5.7+4.1*p)+i*.93)
            d=.4945
            if kind=='core':
                half=.146+.051*r+.018*e
                end=.4945+nozzle+2*half*a
                minJet=min(minJet,end);maxJet=max(maxJet,end)
                d+=nozzle+half*a
                w=.047
            else:
                if kind=='fling':
                    angle=.43+.73*r+.12*e
                    delta=unit_y(-math.cos(angle),sin(angle),.54*(p-.5))
                    assert delta>0
                    d+=-.505*math.cos(angle)+delta*t*(.41+.33*p)-.08*t*t
                else:
                    d+=nozzle+t*(.39+.16*r)*unit_y(v+.19*(r-.5),a+.08*(p-.5),.43*(p-.5)+.074*(e-.5))
                d-=.68*t*t*.182
                w,half=(.044+.083*t,.061+.094*t) if kind=='veil' else (.0014+.0035*p,.003+.013*r)
                if kind!='veil':
                    minHalf=min(minHalf,w); maxHalf=max(maxHalf,w)
            # conservative orthonormal quad support regardless of view
            unbounded=d-sqrt(w*w+half*half)
            rawCross+=unbounded<.003
            minimum=min(minimum,max(.003,unbounded))
    assert sum(groups.values())==585 and groups['core']==39
    assert minimum>=.003 and minJet>0 and .0014<=minHalf<=maxHalf<=.0049
    out['jets']={'fullTierBillboards':groups,'positions':585*60,'halfWidthBoundsM':[minHalf,maxHalf],
                 'coreEndPlaneDistanceM':[minJet,maxJet],'boundsTouchingGuard':rawCross,'postGuardLowerBoundM':minimum}
    out['note']='Rows 1 and 2 distribute forward, row 3 skims the roll. Cell weights are lattice statistics. Carrier rates exclude spatial warping. CPU sine hashes need not equal GPU hash values.'
    path=ROOT/'.cache/washC/03/water.json'
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(out,indent=2),'utf8')
    print(out['jets'],drops)
if __name__=='__main__':water()
