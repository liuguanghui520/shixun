"""Bake the two clear-sky domes used for the heliostat field.

Spherical atmosphere; length in km. Transport follows the LUT decomposition in
Hillaire 2020. The camera stays in the lowest few km; altitude-dependent aerial
perspective is evaluated separately in HeliosAir.hlsl. No sun disc in the LUT.
"""
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'engine/CarTwinHelios/Assets/Resources/Works/HeliosSky.bytes'
R=6360.
TOP=R+100
W,H=256,128
BR=np.array([.005802,.013558,.033100])
BO=np.array([.00065,.001881,.000085])
GROUND=np.array([.26,.186,.117])
PI=np.pi

def medium(h,aerosol):
    h=h[...,None].clip(0)
    ray=BR*np.exp(-h/8.)
    mie=aerosol*np.exp(-h/1.28)
    ozone=BO*np.maximum(0.,1.-abs(h-25)/15)
    return ray,mie,ray+mie*1.13+ozone

def lerp2(t,u,v):
    u=u.clip(0,1)*(t.shape[1]-1)
    v=v.clip(0,1)*(t.shape[0]-1)
    i,j=np.minimum(u.astype(int),t.shape[1]-2),np.minimum(v.astype(int),t.shape[0]-2)
    u,v=(u-i)[...,None],(v-j)[...,None]
    return (t[j,i]*(1-u)+t[j,i+1]*u)*(1-v)+(t[j+1,i]*(1-u)+t[j+1,i+1]*u)*v

def path(r,mu,n):
    a=r*mu
    disc=a*a+R**2-r*r
    floor=(a<0)&(disc>=0)
    length=np.where(floor,-a-np.sqrt(disc.clip(0)),np.sqrt(a*a+TOP**2-r*r)-a)
    knots=np.linspace(0,1,n+1)**2
    edges=length[...,None]*knots
    mid=(edges[...,:-1]+edges[...,1:])*.5
    h=np.sqrt(r[...,None]**2+mid*(mid+2*a[...,None]))-R
    return h,mid,np.diff(edges),floor,length

def transmission(aerosol):
    mu,h=np.meshgrid(np.linspace(-.26,1,256),np.linspace(.001,10,64)**2)
    y,_,ds,blocked,_=path(R+h,mu,88)
    d=np.sum(medium(y,aerosol)[2]*ds[...,None],axis=-2)
    return np.where(blocked[...,None],0,np.exp(-d))

def solve(r,mu,ms,nu,n,aerosol,tr,multi=None):
    h,t,ds,hit,length=path(r,mu,n)
    beta,mie,ext=medium(h,aerosol)
    solar=(ms*r)[...,None]+nu[...,None]*t
    sun=lerp2(tr,(solar/(R+h)+.26)/1.26,np.sqrt(h.clip(0))*.1)
    # Analytical segment integral, weighted by transmittance at its start.
    tau=ext*ds[...,None]
    T=np.exp(-np.cumsum(tau,axis=-2))
    weight=np.concatenate((np.ones_like(T[...,:1,:]),T[...,:-1,:]),axis=-2)*(-np.expm1(-tau))/np.maximum(ext,1e-12)
    g=.795
    angle=nu[...,None,None]
    rayPhase=3/(16*PI)*(1+angle**2)
    miePhase=(1-g*g)/(4*PI)/(1+g*g-2*g*angle)**1.5
    src=(beta*rayPhase+mie*miePhase)*sun
    if multi is not None:
        src+=(beta+mie)*lerp2(multi,(solar/(R+h)+.26)/1.26,np.sqrt(h.clip(0))*.1)
    radiance=(weight*src).sum(axis=-2)
    ratio=(weight*(beta+mie)).sum(axis=-2)
    if hit.any():
        cosG=((ms*r+nu*length)/R).clip(0,1)
        back=hit[...,None]*T[...,-1,:]*GROUND
        radiance+=back*lerp2(tr,(cosG+.26)/1.26,cosG*0)*cosG[...,None]/PI
        ratio+=back
    return radiance,ratio

def multi_lut(aerosol,tr):
    # Deterministic quadrature on the sphere. Average the transported
    # radiance, then sum successive isotropic scattering orders.
    ms,h=np.meshgrid(np.linspace(-.26,1,40),np.linspace(.02,10,24)**2)
    total=np.zeros(ms.shape+(3,))
    ratio=total.copy()
    for c in (np.arange(12)+.5)/6-1:
        for phi in (np.arange(6)+.5)/6*PI:
            a,b=solve(h+R,0*h+c,ms,c*ms+np.sqrt((1-c*c)*(1-ms**2))*np.cos(phi),28,aerosol,tr)
            total+=a
            ratio+=b
    return total/np.maximum(72-ratio,4.)

def sky(sun,aerosol,scale):
    tr=transmission(aerosol)
    multi=multi_lut(aerosol,tr)
    s=sun[1]/np.linalg.norm(sun)
    rgb=[]
    for row in range(0,H,8):
        phi,y=np.meshgrid(np.linspace(0,PI,W),np.arange(row,row+8)/(H-1))
        mu=np.sin(y*y*(.5*PI))
        nu=s*mu+np.sqrt((1-s*s)*(1-mu*mu))*np.cos(phi)
        L,_=solve(mu*0+R+.002,mu,mu*0+s,nu,64,aerosol,tr,multi)
        rgb.append(L*scale)
    dome=np.concatenate(rgb)
    print('Elevation',round(np.degrees(np.arcsin(s)),2),'zenith',dome[-1,0],'horizon',dome[0,W//2],'peak',dome.max())
    assert np.isfinite(dome).all() and dome.min()>=0 and dome.max()<512
    return dome

if __name__=='__main__':
    day=sky([.69,1,-1.04],.0044,[10.4,10.7,11.75])
    gold=sky([-.97,.42,-.2],.0091,[11.3,10.2,9.7])
    hdr=np.ones((H*2,W,4),dtype='<f2')
    hdr[:H,:,:3]=day
    hdr[H:,:,:3]=gold
    DEST.write_bytes(hdr.tobytes())
    print(DEST.name, DEST.stat().st_size)

