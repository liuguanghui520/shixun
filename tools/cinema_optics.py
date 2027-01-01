"""Offline Cinema 05 optics checks. No Unity editor, browser, GPU or live scene required.

At repo root: .venv/Scripts/python.exe -X utf8 -B tools/cinema_optics.py
The bundled .NET runtime compiles only the two production calculators plus
the CPU probe beside this file. All reports and intermediates stay in cache.
"""
import json
import math
import os
from pathlib import Path
import random
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'engine/CarTwinCinema/Assets'
CACHE = ROOT / '.cache/cinema/02'
SDK = Path(os.environ.get('CINEMA_TUANJIE_DATA', 'D:/TuanJie/2022.3.62t20/Editor/Data'))


def partitions():
    runtime = SDK / 'NetCoreRuntime'
    shared = max((runtime / 'shared/Microsoft.NETCore.App').iterdir(),
                 key=lambda p: tuple(map(int, p.name.split('.'))))
    env = dict(os.environ, DOTNET_PROCESSOR_COUNT='2', DOTNET_CLI_HOME=str(CACHE),
               TMP=str(CACHE), TEMP=str(CACHE), DOTNET_CLI_TELEMETRY_OPTOUT='1',
               DOTNET_NOLOGO='1')
    dll = CACHE / 'cinema-optics.dll'
    runtime_cfg = {'runtimeOptions': {'tfm': 'net6.0', 'framework': {
        'name': 'Microsoft.NETCore.App', 'version': shared.name}}}
    dll.with_suffix('.runtimeconfig.json').write_text(json.dumps(runtime_cfg), encoding='utf8')
    rsp = CACHE / 'cinema-optics.rsp'
    args = ['-nologo', '-deterministic', '-parallel-', '-target:exe', '-nostdlib+',
            '-langversion:9.0', '-out:"' + str(dll) + '"']
    args += ['-r:"' + str(shared/('System.'+lib+'.dll')) + '"' for lib in
             ('Private.CoreLib','Runtime','Collections','Linq','Text.Json','Console','Memory')]
    args += ['"' + str(p) + '"' for p in (ASSETS/'CarRuntime/SolsticeVolume.cs',
                                           ASSETS/'CarRuntime/HeliosFlux.cs',
                                           Path(__file__).with_name('cinema_optics_probe.cs').resolve())]
    rsp.write_text('\n'.join(args), encoding='utf8')
    dotnet = runtime / 'dotnet.exe'
    subprocess.run([dotnet, SDK/'DotNetSdkRoslyn/csc.dll', '-noconfig', '@'+str(rsp)],
                   cwd=CACHE, env=env, check=True)
    plan = ASSETS / 'Resources/Works/HeliostatPlan.bytes'
    raw = subprocess.check_output([dotnet, dll, plan], cwd=CACHE, env=env)
    data = json.loads(raw)
    assert data['heliostats'] == 25594 and data['peaks'][0] == data['peaks'][-1]
    chords = [x.pop('chords') for x in data['counts']]
    (CACHE/'bundles.json').write_text(json.dumps(chords), encoding='utf8')
    return data


def phi(x):
    a = min(6., abs(x) * .70710678)
    k = 1 + a*(.278393+a*(.230389+a*(.000972+a*.078108)))
    tail = .5 / k**4
    return 1-tail if x >= 0 else tail


def test_integral():
    # In the local beam frame D=(0,0,1), V=(s,0,mu), source C=(s*t,off,cd).
    # Compute a separate integral over the actual visible interval for each
    # width. Include exact axial rays, clipped slivers and fully hidden segments.
    shader = (ASSETS/'Shaders/SolsticeBeam.shader').read_text(encoding='utf8')
    for expr in ('NormalCDF((hi-t)/span)', 'axisRay=ray-mu*D', 'Cull Front',
                 'dot(axisRay,axisRay)', '.278393', '.72134752', '_Partition'):
        assert expr in shader, 'Review the reference for changed kernel: '+expr
    rng = random.Random(27163)
    errors, shortest = [], []
    empty = covered = grazing = 0
    cases = 24000
    for i in range(cases):
        if i % 10 == 0:
            mu = (1., -1., 0.)[(i//10) % 3]
        elif i % 5 == 1:
            mu = (1. if i%2 else -1.)*(1.-10**rng.uniform(-11., -3.))
        else:
            mu = rng.uniform(-1, 1)
        sin = math.sqrt(max(0., 1.-mu*mu))
        q = max(1.e-12, sin*sin)
        inv = 1/math.sqrt(q)
        t0 = rng.uniform(-5., 1660.)
        length = rng.uniform(166., 293.)
        axial = rng.uniform(-20., length+20)
        cd = mu*t0-axial
        t = (sin*t0)*sin/q
        radius = rng.uniform(1.3, 5.)
        offset = radius*rng.uniform(0., 3.44)
        lo = rng.uniform(.01, 1.6)
        hi = t0+rng.uniform(-8., 10.)*radius*min(5., inv)
        if abs(mu)>1.e-6:
            start, end = sorted((cd/mu,(cd+length)/mu))
            lo,hi=max(lo,start),min(hi,end)
        elif cd>0. or -cd>length:
            hi = lo
        if hi<=lo:
            empty += 1
            continue
        if abs(mu)>.999:
            grazing += 1
        for w in (radius, radius*rng.uniform(.22,.489)):
            span = inv*w
            chord = (hi-lo)/span
            a,b = (lo-t)/span,(hi-t)/span
            # Compare the unit-mass integral before extinction, gain and taper.
            radial = math.exp(-.5*(offset/w)**2)
            approx = radial * max(0., phi(b)-phi(a))
            if chord < .09:
                u = max(0.,min(1.,(chord-.025)/.065))
                mid = .39894228*chord*radial*math.exp(-.5*((.5*(hi+lo)-t0)*sin/w)**2)
                approx = mid+(approx-mid)*u*u*(3-2*u)
            if sin>0:
                reference = radial*.5*(math.erf(b/math.sqrt(2.))-math.erf(a/math.sqrt(2.)))
            else:
                reference = radial*chord/math.sqrt(2*math.pi)
            err = abs(approx-reference)
            errors.append(err)
            if chord<.025:
                shortest.append(err/max(1.e-12,chord))
            if b<=-5.:
                covered += 1
                assert approx<.0006
    assert empty>100 and covered>200 and grazing>200
    assert max(errors)<.00055 and max(shortest)<.0001
    return dict(rays=cases,empty=empty,lobes=len(errors),hidden_lobes=covered,
                max_abs_error=max(errors),mean_abs_error=sum(errors)/len(errors),
                near_axial=grazing,max_short_error_per_sigma=max(shortest))


if __name__ == '__main__':
    CACHE.mkdir(parents=True, exist_ok=True)
    result = partitions()
    result.update(integral=test_integral(),
                  scope='CPU C# geometry, layer and weight guards, linear flux map peaks. '
                        'Python checks normalized finite Gaussian chords against erf. '
                        'Does not measure WebGPU precision, temporal quality, exposure or frame time.')
    report = json.dumps(result, indent=2)
    (CACHE/'integral.json').write_text(report+'\n', encoding='utf8')
    print(report)
    assert not any(x['outsidePanel'] for x in result['counts']), 'Beam axis outside receiver'
