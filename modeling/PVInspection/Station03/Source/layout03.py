"""World plan. Local X east, Y north, Z up, units in metres.
Only modelled pieces. Tables, roads and vehicles remain in their original frames.
"""
from pathlib import Path
import csv,json,math,sys
S=Path(__file__).resolve().parents[1]
# key: first two switch radii, far cutoff and static ground pivots
def groups():
    inv=[];dc=[]
    for side in (1,-1):
        for start in (0,48):
            for z in (24,-24,74,-74):
                # Keep the reserved cells for the base, office, charging and store free.
                if (side==-1 and start==0 and abs(z)>60) or (side==1 and ((start==48 and z==24) or (start==0 and z==74))):continue
                dc.append((side*(start+7.5),z))
                inv.append((side*(start+10.35),z))
    return {
      'main':(28,106,920,[(117.5,-57),(134.5,-57)]),
      'bay':(26,107,920,[(126+9*j,-34) for j in (-1.5,-.5,.5,1.5)]),
      'yard':(58,143,1100,[(126,-50)]),
      'combiner':(9.5,41,280,dc),
      'inverter':(10,46,320,inv),
      'office':(37,109,1040,[(-24,81)]),
      'garage':(42,130,1040,[(79,31)]),
      'store':(35,110,1040,[(-31,-80)]),
      'apron':(70,143,960,[(0,0)])}
def index():
    return [{'name':key,'near':a,'middle':b,'far':d,'points':[{'x':x,'z':z} for x,z in points]} for key,(a,b,d,points) in groups().items()]
def write():
    dest=S.parents[2]/'engine/CarTwinWorks/Assets/Resources/Works'
    dest.mkdir(exist_ok=True,parents=True)
    text=json.dumps({'pieces':index()},indent=2)
    (S/'Reports/Layout.json').write_text(text,'utf8')
    (dest/'Layout.json').write_text(text,'utf8')
    print({k:len(a[-1]) for k,a in groups().items()})
if __name__=='__main__':write()
