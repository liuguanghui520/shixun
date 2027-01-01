"""Cinema weather. Preserve Helios' 256² RGBAHalf binding and relative azimuth.

RGB holds spherical transport for each physical sun. Unused A stores four
separate 1-D height/slope functions for distant geology, never a sky image.
"""
from pathlib import Path
import os,sys,importlib.util
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
import numpy as np
from scipy.ndimage import gaussian_filter1d, map_coordinates

ROOT=next(x for x in Path(__file__).resolve().parents if (x/'engine/CarTwinSolstice').is_dir())
PREVIEW=ROOT/'.cache/cinema/land'
OUT=(PREVIEW if PREVIEW in Path(__file__).resolve().parents else ROOT/'engine/CarTwinCinema/Assets')/'Resources/Works'
ART=PREVIEW/'Landscape' if PREVIEW in Path(__file__).resolve().parents else ROOT/'modeling/SolarTower/Cinema/Landscape'

def atmosphere():
    # Reuse the project's path solver and 72-way quadrature with private
    # coefficients. No writing or state changes in the original module.
    spec=importlib.util.spec_from_file_location('cinema_spherical',ROOT/'tools/helios_air.py')
    air=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(air)
    def medium(h,aerosol):
        height=h[...,None].clip(0)
        ray=air.BR*.91*np.exp(-height/8.)
        free=aerosol*np.exp(-height/1.21)
        dust=(.009 if aerosol<.005 else .017)*np.exp(-height/.207)
        ozone=air.BO*np.maximum(0,1.-abs(height-24.5)/15.)
        mie=free+dust*np.array([1.01,1.,.96])
        return ray,mie,ray+free*1.125+dust*1.204+ozone
    air.medium=medium
    air.GROUND=np.array([.225,.181,.141])
    day=air.sky([.69,1,-1.04],.0036,[9.83,10.41,11.73])
    west=air.sky([-.97,.42,-.2],.0091,[11.04,9.52,8.59])
    return np.concatenate((day,west))

def ranges():
    # Samples are geocentric; h is expressed as h/radius. Interpolation
    # always sees a copy of the next row's first sample at a row end.
    N=8160
    atlas=np.zeros((256,256),dtype='f')
    a=np.arange(N)*2*np.pi/N
    row=np.arange(32)[:,None]*255+np.arange(256)[None,:]
    rng=np.random.default_rng(40978)
    def field(length):
        k=max(7,int(N/length))
        noise=rng.standard_normal(k)
        return map_coordinates(noise,[np.arange(N)*k/N],order=3,mode='grid-wrap')
    # Pairs of strike azimuth and width in degrees, relative height.
    # The farthest ridge has less angular texture, not a uniform mountain wall.
    groups=[
      (7600,  [(-47,26,.032),(-1,26,.014),(55,22,.036),(119,24,.033),(210,24,.018),(270,39,.030)]),
      (11200, [(-29,32,.056),(48,21,.040),(115,28,.036),(174,13,.034),(260,29,.061)]),
      (16900, [(-65,32,.045),(5,24,.058),(82,35,.045),(165,22,.057),(238,21,.042)]),
      (24600, [(-41,22,.065),(34,31,.055),(74,23,.060),(131,24,.022),(180,31,.052),(242,29,.045)])]
    for j,(radius,masses) in enumerate(groups):
        crest=.006+.002*j
        for bearing,width,height in masses:
            theta=np.abs((np.degrees(a)-bearing+180)%360-180)/width
            crest+=height*np.exp(-theta*theta)
        folded=field(193)*.0041+field(91)*.0034+field(46)*.0027+field(20)*.0015
        micro=field(10)*.00084+field(5)*.00046+field(2)*.000219
        scale=np.clip(.36+crest*12,.36,1.)
        top=crest+scale*(folded+micro)
        # Earth-curvature drop relative to a tangent at the tower.
        top=np.maximum(.002,top-radius/(2*6360000.))
        shoulder=gaussian_filter1d(top,6,mode='wrap')
        flank=np.clip((np.roll(shoulder,4)-np.roll(shoulder,-4))/(8*2*np.pi/N),-1.6,1.6)
        atlas[j*64:j*64+32]=top[row%N]
        atlas[j*64+32:j*64+64]=flank[row%N]
        assert np.all(top<.155)
        for off in [j*64,j*64+32]:
            block=atlas[off:off+32]
            assert np.array_equal(block[:,-1],np.roll(block[:,0],-1))
        print(radius,'crest metres',np.round(np.percentile(top*radius,[0,25,75,100]),1))
    return atlas

if __name__=='__main__':
    OUT.mkdir(exist_ok=True,parents=True)
    ART.mkdir(exist_ok=True,parents=True)
    file=OUT/'HeliosSky.bytes'
    if '--ranges' in sys.argv:
        t=np.fromfile(file,'<f2').reshape(256,256,4)
    else:
        t=np.empty((256,256,4),dtype='<f2')
        t[:,:,:3]=atmosphere()
    t[:,:,3]=ranges()
    assert np.all(np.isfinite(t)) and np.all(t[:,:,:3]>=0)
    t.tofile(file)
    print(file.name,file.stat().st_size)
