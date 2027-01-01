"""Single-process Flow F replay, isolated managed fixture only.
From the project root, load tools/Use-CarPaths.ps1 and run the local Python
interpreter with -I -B, then this file. No editor, browser, network or player.
"""
from pathlib import Path
from hashlib import sha256
import json
import os
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
STAGE = ROOT/'.cache/flowF/motion'
BASE = ROOT/'modeling/SolarTower/DriveE/Acceptance/Tests'
if (ROOT.drive.upper() != 'D:' or ROOT != Path.cwd() or
        ROOT != Path(os.environ['CAR_PROJECT_ROOT']) or STAGE.resolve() != STAGE):
    raise RuntimeError("Use the project D: paths from the root")
STAGE.mkdir(parents=True, exist_ok=True)

def edit(s, a, b):
    if s.count(a) != 1:
        raise RuntimeError("Review the changed E fixture: " + a)
    return s.replace(a, b)

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def run():
    # Pin the retained low-memory runner. Only instantiate its guarded
    # compile and mono probes, in Flow F's own private scratch directory.
    source = BASE/'run.py'
    if digest(source) != "11659d256290bcd4c03f8bad12792f0a0958b70743b4f1b147a828ba496c552a":
        raise RuntimeError("E harness changed")
    code = source.read_text(encoding='utf8')
    code = code[:code.index("def offline()")] + code[code.index("def engine()"):code.index("if __name__==")]
    code = edit(code, ".cache/driveE/R1/tests", ".cache/flowF/motion")
    code = edit(code, "(stage/'Bridge.cs').write_text(text,encoding='utf8')", """
    text=patch(text,'            new CarBridge().Protocol();',
               '            if(Environment.GetEnvironmentVariable("CAR_FLOW_CHECK")=="yes"){ RunFlowF(); return; }\\n            new CarBridge().Protocol();')
    text=patch(text,'            FinishDriveD(dt);','            FinishDriveD(dt); AfterDriveDFrame();')
    text=patch(text,'internal void Reset(){Progress=0;}',
        'internal readonly WashCEffectsMask glass=new WashCEffectsMask(); internal void Reset(){Progress=0;glass.Clear();}')
    text=patch(text,'vehicle.ArmActual=washing.Current.arm;', 'vehicle.ArmActual=washing.Current.arm; washOwned=washing.Active; pvArm=vehicle.ArmActual; pvBrush=washing.Running;')
    (stage/'Bridge.cs').write_text(text,encoding='utf8')
    tests=(here/'DriveETests.cs').read_text(encoding='utf8')
    tests=patch(tests,'if(washing.Phase=="done")Site.Wash.Progress=1;', '''
            var p=washing.Current;
            Site.glass.Tick(washing.Delta,contactC && !(denyGlass && p.lane>0),washing.Paused,sprayingC,
                p.lane,p.lift*5-2.5,1,0,.496,0);
            Site.Progress=Site.glass.Progress;''')
    (stage/'FixtureE.cs').write_text(tests,encoding='utf8')
    env['CAR_FLOW_CHECK']='yes'
    """)
    code = edit(code, "prior/'Traffic.cs',here/'DriveETests.cs'", """
        prior/'Traffic.cs',stage/'FixtureE.cs',flow/'Probe.cs',runtime/'WashCEffectsMask.cs',
        runtime/'FlowFSequence.cs',runtime/'FlowFRoute.cs'""")
    code = edit(code, "prior/'TestBridge.cs',here/'run.py'", """
        prior/'TestBridge.cs',here/'run.py',here/'DriveETests.cs',flow/'check.py'""")
    sys.argv[:] = [sys.argv[0], '--low']
    scope = dict(__name__='fixture', __file__=str(source), flow=HERE)
    exec(compile(code, str(source), 'exec'),scope)
    result = scope['engine']()
    if result:
        raise SystemExit(result)
    lines = (STAGE/'bridge.log').read_text(encoding='utf-8-sig')
    print(lines)
    if not lines.endswith('Flow F PASS\n'):
        raise RuntimeError("Incomplete replay")
    output = {'scope':'Managed scene adapters; production motion, work orders and mask, nominal brush contact',
              'inputs':json.loads((STAGE/'inputs.json').read_text(encoding='utf8')),
              'trace':lines.splitlines()}
    if '--record' in sys.orig_argv:
        (HERE/'Expected.json').write_text(json.dumps(output,indent=2)+'\n', encoding='utf8')
    elif json.loads((HERE/'Expected.json').read_text(encoding='utf8')) != output:
        raise RuntimeError('Replay differs from retained evidence')

if __name__ == '__main__':
    run()
