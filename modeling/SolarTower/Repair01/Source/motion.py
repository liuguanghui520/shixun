"""Six rotary axes, SI units. Authored in the truck's +X right, +Y forward, +Z up frame."""
import math as M
import json,struct
from pathlib import Path
import numpy as np
D=Path(__file__).resolve().parents[1]
C=D.parents[2]/'engine/CarTwinRepair/Assets/Resources/Works'
DEG=M.pi/180
# Rigid assembly. J2/J3/J5 use a negative Y axis to make positive angle lift the tool.
groups=['Base','J1','J2','J3','J4','J5','J6','Tool','Scan','Housing','Rotor','Status']
axes={'J1':(0,0,1),'J2':(0,-1,0),'J3':(0,-1,0),'J4':(1,0,0),'J5':(0,-1,0),'J6':(1,0,0),'Rotor':(1,0,0)}
shift=[[.25,-1.42,.811],[0,0,0],[0,-.19,.264],[.78,0,0],[.515,.19,0],[.125,0,0],[.100,0,0]]
truck=(8.18,-168.55,0)
origin=(1.558,-1.559,1.646)
tip=(1.552,-1.559,1.646)
rate=120
def smooth(a,b,t):
    t=min(1,max(0,(t-a)/(b-a)))
    return t*t*t*(10+t*(-15+6*t))
def mix(a,b,t):return a+(b-a)*t
def rx(a):
    c,s=M.cos(a),M.sin(a);return np.array([[1,0,0],[0,c,-s],[0,s,c]])
def rz(a):
    c,s=M.cos(a),M.sin(a);return np.array([[c,-s,0],[s,c,0],[0,0,1]])
def pitch(a):
    c,s=M.cos(a),M.sin(a);return np.array([[c,0,-s],[0,1,0],[s,0,c]])
def solve(x,y,z,spin=0,yaw=0,up=0):
    # Elbow-up analytical IK. Offset of the shoulder is cancelled by the elbow housing.
    target=rz(yaw*DEG)@pitch(up*DEG)
    a,b,h=np.array((x-.25,y+1.42,z-1.075))-.290*target[:,0]
    v=M.hypot(a,b); r=M.atan2(b,a)
    e=-M.acos((v*v+h*h-.780**2-.640**2)/(2*.780*.640))
    s=M.atan2(h,v)-M.atan2(.640*M.sin(e),.780+.640*M.cos(e))
    u=(rz(r)@pitch(s+e)).T@target
    roll=M.atan2(-u[1,0],u[2,0]);bend=M.atan2(M.hypot(u[1,0],u[2,0]),u[0,0])
    residual=(rx(roll)@pitch(bend)).T@u
    return np.array([r,s,e,roll,bend,M.atan2(residual[2,1],residual[1,1])+spin*DEG])/DEG
def pose(t):
    # Hold rigidly while driving. The shoulder only slews after the wrist lifts out of the stow channel.
    close=90*smooth(15,16.1,t)
    if t<=9.5 or t>=18.0:
        u=t if t<=9.5 else 9.5-(t-18)*4.5/5.4
        gate=solve(1.302,-1.505,1.702,yaw=-3,up=-2)
        spin=0 if t<=9.5 else 90
        st=smooth(7.75,9.5,u)
        q=np.array([-90+82*smooth(6.15,8.6,u),94*smooth(5.48,7.05,u),-180+104*smooth(6.56,7.94,u),
                     -12*smooth(7.8,8.65,u),-99*smooth(5.0,6.15,u)+101*smooth(7.52,8.6,u),0.])
        ang=mix(q,gate,st)
        if spin:ang[5]+=90*smooth(8.20,9.50,u)
    elif t<=13:
        a=smooth(9.5,11.45,t);b=smooth(11.45,13,t)
        ang=solve(1.302+.075*a+.093*b,-1.505-.112*a+.058*b,1.702-.138*a+.082*b,0,-3+7*a-4*b,-2+6*a-4*b)
    elif t<=16.35:
        ang=solve(mix(1.470,1.552,smooth(13,14.4,t)),-1.559,1.646,close)
    else:
        a=smooth(16.35,17.35,t);b=smooth(17.12,18,t)
        ang=solve(1.552-.128*a-.122*b,-1.559+.054*b,1.646+.056*b,90,-3*b,-2*b)
    return np.append(ang,close)
def transform(rot,loc):
    p=np.eye(4);p[:3,:3]=rot;p[:3,3]=loc
    return p
def fk(q):
    m={'Base':transform(np.eye(3),shift[0])}
    for n,rot in enumerate([rz,pitch,pitch,rx,pitch,rx],1):
        m[groups[n]]=m[groups[n-1]]@transform(rot(q[n-1]*DEG),shift[n])
    m['Tool']=m['Scan']=m['J6']
    m['Housing']=m['Status']=transform(rz(-M.pi/2),origin)
    m['Rotor']=m['Housing']@transform(rz(M.pi/2)@rx(q[-1]*DEG)@rz(-M.pi/2),(0,0,0))
    return m
def travel(t):return 8.4*(1-smooth(0,4.65,t))
def generate():
    curve=np.array([pose(i/rate) for i in range(rate*24+1)],dtype='<f4')
    assert np.max(abs(np.diff(curve,axis=0)))<4
    errors=[];tilt=[]
    for i in range(int(14.4*rate),int(16.35*rate)+1):
        m=fk(curve[i].astype('d'))
        errors.append(max(abs((m['Tool']@[.190,0,0,1])[:3]-tip)))
        tilt.append(max(abs(m['Tool'][:3,2]-m['Rotor'][:3,2])))
    info=dict(hz=rate,duration=24,tips=tip,maxTipErrorMM=max(errors)*1000,maxAxisError=max(tilt),
              minDegrees=curve.min(0).tolist(),maxDegrees=curve.max(0).tolist(),
              peakRate=(np.abs(np.diff(curve,axis=0)).max(0)*rate).tolist())
    assert max(errors)<.000005 and max(tilt)<.00001
    print(json.dumps(info,indent=1))
    assert abs(curve[0,:6]-curve[-1,:6]).max()<.001
    (D/'Reports/motion.json').write_text(json.dumps(info,indent=2),encoding='utf8')
    (C/'ServiceMotion.bytes').write_bytes(struct.pack('<III',rate,len(curve),7)+curve.tobytes())
if __name__=='__main__':generate()
