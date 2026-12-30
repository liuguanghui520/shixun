"""Small, editor-only Cinema review. No Player, web server or external session.

D:/MiniConda/envs/cv_hw1/python.exe -B engine/CarTwinCinema/Assets/Editor/cinema_review.py A
Append --help for custom shots, camera, lighting, exposure brackets and action poses.
"""
import argparse
from bisect import bisect_right
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont, ImageStat

PROJECT=Path(__file__).resolve().parents[2]
ROOT=PROJECT.parents[1]
CACHE=ROOT/'.cache/cinema/01'
BASE=ROOT/'.cache/cinema/review'
EDITOR=Path('D:/TuanJie/2022.3.62t20/Editor/Tuanjie.exe')
PHASE={'day':0,'gold':1,'night':2}
DEFAULTS=('focus:gold','tower:gold','site:gold','office:gold','island:gold',
          'normal:gold','fleet:gold','repair:gold','office:night','repair:night')
KNOWN=set('focus tower site office island normal fleet repair receiver block detail back yard work film glint'.split())
CUTS=(0,7,13,20,26,33)


def require(value,message):
    if not value:raise ValueError(message)


def arguments():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('label',help='New subfolder under .cache/cinema/review, e.g. A or A2')
    p.add_argument('--shots',default=','.join(DEFAULTS),
                   help='Comma-separated shot[:day/gold/night], available '+','.join(sorted(KNOWN)))
    p.add_argument('--phase',choices=list(PHASE),help='Override time for all requested cameras')
    p.add_argument('--size',default='960x540',help='Physical width x height, maximum 2048x1152')
    p.add_argument('--ldr',action='store_true',help='Use an ARGB32 sRGB destination instead of ARGBHalf linear')
    p.add_argument('--pair',action='store_true',help='Compare both explicit URP destinations on the first frame')
    p.add_argument('--control',action='store_true',help='Record ordinary renders before and immediately after the first explicit camera request')
    p.add_argument('--ev',default='0',help='Comma-separated exposure offsets, e.g. --ev=-0.25,0,0.25')
    p.add_argument('--aa',choices=['preset','on','off','both'],default='preset',help='URP FXAA, no MSAA')
    p.add_argument('--no-grade',action='store_true',help='Legacy colour response and bloom')
    p.add_argument('--split',action='store_true',help='Use the alternate golden-hour LUT (station, grade, HDR, tier 3)')
    p.add_argument('--no-contacts',action='store_true',help='Bypass only the station contact shading for this comparison')
    p.add_argument('--close-focus',action='store_true',help='Request the optional far blur on eligible close-up repair views')
    p.add_argument('--no-resolve',action='store_true',help='Disable isolated highlight filtering')
    p.add_argument('--no-quality-aa',action='store_true',help='Use stock FXAA when AA is on')
    p.add_argument('--no-dither',action='store_true',help='Disable display dithering')
    p.add_argument('--tier',type=int,choices=range(4),default=3)
    p.add_argument('--sun',type=float,default=0,help='Sun azimuth offset in degrees')
    p.add_argument('--orbit',type=float,default=0,help='Camera yaw offset in degrees')
    p.add_argument('--pitch',type=float,default=0,help='Camera pitch offset in degrees')
    p.add_argument('--zoom',type=float,default=1,help='Camera distance multiplier, or a fixed-eye lens multiplier in glint')
    p.add_argument('--power',type=float,default=1,help='Beam display gain, 0 to 3')
    p.add_argument('--vehicle',choices=['CAR_001','CAR_002','CAR_003'],default='CAR_002')
    p.add_argument('--metres',type=float,default=0,help='Held location on the original route')
    p.add_argument('--time',help='Comma-separated repair, film or glint seconds. Untimed glint keeps the manual view.')
    p.add_argument('--variants',default='-1',help='Film proofs only. -1 selected path, 0,1,2 compare three paths per cut. 3,4,5 are gold H00000 optical studies only.')
    p.add_argument('--repair',choices=['auto','wide','bed','tool'],default='wide')
    p.add_argument('--camera',choices=['normal','top','rear3','cockpit'],default='normal')
    p.add_argument('--arm',type=float,default=0,help='Cleaner arm at work bay, 0 to 1')
    p.add_argument('--brush',action='store_true')
    p.add_argument('--pan',type=float,default=0)
    p.add_argument('--tilt',type=float,default=0)
    p.add_argument('--frames',type=int,default=14,help='Settling frames per image')
    p.add_argument('--no-guide',action='store_true')
    p.add_argument('--no-facilities',action='store_true')
    p.add_argument('--no-headlamps',action='store_true')
    p.add_argument('--sheet-only',action='store_true',help='Inspect and lay out previously captured originals')
    return p.parse_args()


def make_plan(a):
    width,height=map(int,a.size.lower().split('x'))
    require(320<=width<=2048 and 180<=height<=1152 and 4<=a.frames<=180,'Invalid size or frame count')
    for value,lo,hi,key in [(a.sun,-180,180,'sun'),(a.orbit,-360,360,'orbit'),(a.pitch,-80,85,'pitch'),
            (a.power,0,3,'power'),(a.zoom,.32,2.4,'zoom'),(a.metres,0,100000,'metres'),(a.arm,0,1,'arm'),
            (a.pan,-180,180,'pan'),(a.tilt,-45,60,'tilt')]:
        require(lo<=value<=hi,'Invalid '+key)
    # The Cinema web console enables FXAA in every fresh preset.
    aas=[False,True] if a.aa=='both' else [a.aa!='off']
    takes=[]
    for entry in a.shots.split(','):
        shot,_,mood=entry.strip().partition(':')
        mood=a.phase or mood or 'gold'
        require(shot in KNOWN and mood in PHASE,'Unknown camera/phase '+entry)
        vehicle={'work':'CAR_001','repair':'CAR_002'}.get(shot,a.vehicle)
        times=[0.]
        variants=[-1]
        if shot=='film':
            times=list(map(float,(a.time or '3.5,10,16.5,23,29.5,36.5').split(',')))
            variants=list(map(int,a.variants.split(',')))
            require(1<=len(variants)<=3 and len(set(variants))==len(variants) and
                    all(v in (-1,0,1,2,3,4,5) for v in variants),'Invalid variant list')
            if max(variants)>=3:
                require(min(variants)>=3 and mood=='gold' and a.sun==0 and a.tier==3 and
                        len(times)==1,'Mirror studies require a single film:gold time, variants 3-5, tier 3 and the original light')
        elif shot=='repair':
            times=list(map(float,(a.time or '13.5').split(',')))
        elif shot=='glint' and a.time is not None:
            require(mood in ('day','gold') and a.tier==3 and a.zoom==1 and a.pitch==a.orbit==0,
                    'Timed glint needs day or gold at tier 3 with no manual orbit or zoom')
            times=list(map(float,a.time.split(',')))
        for sec,variant in ((s,v) for s in times for v in variants):
            require(0<=sec<=(40 if shot=='film' else 8 if shot=='glint' else 24),'Invalid '+shot+' time')
            for ev in map(float,a.ev.split(',')):
                require(-1<=ev<=1,'EV must be in [-1,1]')
                for aa in aas:
                    tag=f'{len(takes)+1:02}-{shot}-{mood}'
                    if shot=='film':
                        tag+=f'-s{bisect_right(CUTS,sec)}'
                        if variant>=0:tag+=f'-v{variant}'
                    pair=(a.pair or a.label=='A') and len(takes)==0
                    control=a.control and len(takes)==0
                    takes.append(dict(name=tag,shot=shot,phase=PHASE[mood],vehicle=vehicle,repair=a.repair,
                        pair=pair,ldr=a.ldr,control=control,variant=variant,
                        grade=not a.no_grade,split=a.split,contacts=not a.no_contacts,
                        closeFocus=a.close_focus,glintMove=shot=='glint' and a.time is not None,
                        resolve=not a.no_resolve,qualityAA=not a.no_quality_aa,
                        dither=not a.no_dither,
                        rs=a.camera if shot=='normal' else 'normal',tier=a.tier,sun=a.sun,orbit=a.orbit,
                        pitch=a.pitch,zoom=a.zoom,ev=ev,power=a.power,metres=a.metres,time=sec,
                        arm=a.arm if shot=='work' else 0.,pan=a.pan,tilt=a.tilt,
                        brush=shot=='work' and a.brush and a.arm>=.99,aa=aa,facilities=not a.no_facilities,
                        lamps=not a.no_headlamps,guide=not a.no_guide,
                        frames=max(a.frames,8 if pair or control else 4,
                                   72 if shot=='work' and a.arm>0 else 14 if shot in ('normal','repair','fleet') else 4)))
    require(1<=len(takes)<=48,'Use 1 to 48 small frames per batch')
    return dict(width=width,height=height,takes=takes)


def editor(plan_path):
    require(PROJECT.name=='CarTwinCinema' and EDITOR.is_file(),'Wrong project or editor')
    require(not (PROJECT/'Temp/UnityLockfile').exists(),'Cinema editor may already be in use')
    log=plan_path.parent/'editor.log'
    temp=CACHE/'tmp'
    temp.mkdir(parents=True,exist_ok=True)
    upm=ROOT/'.cache/upm'
    env=dict(os.environ,CAR_CINEMA_PLAN=str(plan_path),TEMP=str(temp),TMP=str(temp),
             UPM_CACHE_ROOT=str(upm),UPM_NPM_CACHE_PATH=str(upm/'npm'),UPM_CACHE_PATH=str(upm/'packages'),
             BEE_CACHE_DIRECTORY=str(CACHE/'bee'),DOTNET_PROCESSOR_COUNT='2')
    cmd=[str(EDITOR),'-batchmode','-force-d3d11','-job-worker-count','2','-projectPath',str(PROJECT),
         '-screen-width','960','-screen-height','540','-executeMethod','CinemaReview.Run','-logFile',str(log)]
    print('Editor only / D3D11 /',plan_path,flush=True)
    proc=subprocess.Popen(cmd,cwd=PROJECT,stdin=subprocess.DEVNULL,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
    print('Editor PID',proc.pid,'log',log,flush=True)
    code=proc.wait()
    text=log.read_text(encoding='utf8',errors='replace') if log.exists() else ''
    for line in text.splitlines():
        if line.startswith('[Cinema]') or 'error CS' in line or 'Shader error in' in line:print(line[:400])
    require(code==0 and '[Cinema] PASS' in text,'Review failed, see editor.log (exit '+str(code)+')')


def compose(out,plan):
    takes=plan['takes']
    w,h=plan['width'],plan['height']
    nx=1 if len(takes)==1 else 2 if len(takes)%2==0 else 3
    if len({t.get('variant',-1) for t in takes})==3:nx=3
    tw=min(w,480 if nx==3 else 552,round(420*w/h))
    th=round(tw*h/w)
    page=Image.new('RGB',(nx*(tw+12)+12,math.ceil(len(takes)/nx)*(th+45)+54),(20,25,31))
    draw=ImageDraw.Draw(page)
    def font(size):
        try:return ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf',size)
        except OSError:return ImageFont.load_default()
    title=font(18)
    caption=font(14)
    draw.text((13,11),f'CAR   /   CINEMA   {out.name}      +      Tuanjie editor    D3D11    URP     {w} x {h}',fill=(232,236,240),font=title)
    summary=[]
    for i,take in enumerate(takes):
        tag=take['name']
        info=json.loads((out/(tag+'.json')).read_text(encoding='utf-8-sig'))
        x=12+(i%nx)*(tw+12)
        y=45+(i//nx)*(th+45)
        with Image.open(out/(tag+'.png')) as source:
            shape=(take.get('width') or w,take.get('height') or h)
            require(source.size==shape and info['mode']==take['shot'] and info['api']=='Direct3D11',tag+' size or camera mismatch')
            img=source.convert('RGB')
            thumb=img.resize((tw,th),Image.Resampling.LANCZOS)
        luma=ImageStat.Stat(thumb.convert('L'))
        swatch=thumb.resize((96,54))
        colors=list(swatch.get_flattened_data() if hasattr(swatch,'get_flattened_data') else swatch.getdata())
        pink=sum(r>205 and b>195 and g<55 for r,g,b in colors)/len(colors)
        require(luma.stddev[0]>1 and pink<.005,tag+' empty or error-material frame')
        page.paste(thumb,(x,y))
        action=f"   {take['repair']} {take['time']:g}s" if take['shot']=='repair' else ''
        if take.get('glintMove'):
            require(info['glintSelected'] and not info['glintPlaying'] and
                    abs(info['glintTime']-take['time'])<.001,tag+' glint state mismatch')
            action=f"  {take['time']:g}s"
        if take['shot']=='film':
            require(info['filmShot']==bisect_right(CUTS,take['time']) and not info['guideVisible'] and
                    not info['filmPlaying'] and abs(info['filmTime']-take['time'])<.001,tag+' film state mismatch')
            action=f"  {take['time']:g}s"
        label=f"{tag}{action}   |   EV {info['exposure']:+.3f}   {'FXAA' if take['aa'] else 'AA off'}   {info['beams']} beams"
        if tw<360:label=f"{tag}{action}"
        draw.text((x,y+th+5),label,font=caption,fill=(220,226,228))
        summary.append(dict(name=tag,mean=round(luma.mean[0],2),contrast=round(luma.stddev[0],2),
                            magenta=pink,editor=info['editor'],gpu=info['gpu']))
    page.save(out/'contact.jpg',quality=94,subsampling=0)
    (out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
    print('Contact sheet',out/'contact.jpg')


def main():
    a=arguments()
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,48}(/[A-Za-z0-9][A-Za-z0-9_-]{0,48})?',a.label),
            'Use an isolated review name')
    out=BASE/a.label
    path=out/'plan.json'
    if not a.sheet_only:
        plan=make_plan(a)
        out.mkdir(exist_ok=True,parents=True)
        require(not any(out.iterdir()),'Review folder not empty. Choose a new label.')
        path.write_text(json.dumps(plan,indent=2,allow_nan=False),encoding='utf8')
        editor(path)
    compose(out,json.loads(path.read_text(encoding='utf8')))


if __name__=='__main__':main()
