"""Read-only release and launch entry verification. No GUI, socket or process."""
from pathlib import Path
from datetime import datetime
import json
import sys

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT/'tools/wash_c'))
import flow_f_manual as launch
import run
import drive_e_manual as owner


def main():
    check = run.rel.require
    check(ROOT == launch.ROOT and launch.CACHE == ROOT/'.cache/flowF/manual' and
          launch.DOWNLOADS == ROOT/'output/FlowF/Downloads', 'Drive or profile')
    cmd = ROOT/'Start-FlowF-RTX.cmd'
    paths = [cmd, Path(launch.__file__), Path(owner.__file__), Path(run.__file__),
             Path(run.rel.__file__), Path(run.preview.__file__), ROOT/'tools/cinema_drive.py',
             ROOT/'tools/open_cinema_drive.py', ROOT/'build/wash-c/active.txt']
    digests = {p.relative_to(ROOT).as_posix(): run.rel.digest(p) for p in paths}
    check('pythonw.exe" -I -B -X utf8 "%~dp0tools\\wash_c\\flow_f_manual.py"' in cmd.read_text(),
          'Command')
    check((ROOT/'.venv/Scripts/pythonw.exe').is_file() and run.find_edge().is_file(), 'Runtime')
    check((ROOT/'build/wash-c/active.txt').read_text().strip() == launch.VERSION, 'Handoff pointer')
    meta, web, engine = run.rel.read(version=launch.VERSION)
    check(run.rel.sha(web['/pv/manifest.json']) == launch.MANIFEST, 'Release manifest')
    run.check_drive_release(meta, web, engine)
    index = web['/pv/index.html']
    page = launch.start_page(index, launch.VERSION)
    cold = ROOT/'modeling/SolarTower/FlowF/Acceptance/Manual/Static.json'
    history = run.rel.digest(cold)
    check(history == '586024d724316301622430443a9ac9eb7eec4a09b90a5ca257c73d96519f4463',
          'Original verification record changed')
    original = json.loads(cold.read_bytes())
    prior_check = run.rel.digest(cold.parent/'History/check.py.txt')
    check(prior_check == 'd096acfc7fd508b2e031a3be5af7dee20d8e1818d3a12d89a94c751b815c76e1' and
          run.rel.digest(cold.parent/'History/flow_f_manual.py.txt') ==
          original['digests']['tools/wash_c/flow_f_manual.py'], 'Cold evidence inputs')
    check(original['manifestSHA256'] == launch.MANIFEST and
          original['entrySHA256'] == 'de460f2703f9bc0bef1241abd2f695e34f90f44eac8b7ca63727b3af38c8161f',
          'Cold launch identity')
    check(run.rel.sha(page) == '033fc328ae6782aa0da936abd4b7d09056f578e4ea029a2b9c4ec69b12992879' and
          run.rel.digest(Path(launch.__file__)) ==
          '672039a037d605a160c963801fe59f430d9e0c5b57690af4144c8438201e5619',
          'Prepared launch entry differs from review')
    before = run.rel.Index(index)
    after = run.rel.Index(page)
    check(before.links == after.links and before.scripts == after.scripts and
          b'<script type="module"' in index and b' async' not in index and
          b'<div id="app">' in index, 'Module order or references')
    code = b'\n'.join(web[url] for url in before.scripts)
    keys = ('station-flow','flow-show','flow_pause','data-flow','data-flow-step','data-flow-paused',
            'data-drive-ready','data-drive-frame','data-drive-mode','data-drive-vehicle',
            'data-vehicle-id','data-curtain','data-api','data-build-id','data-status',
            'station-repair','repair-exit','vehicle-','drive-open','data-station-view',
            'data-repair-prep-result','data-repair-phase','data-repair-playing',
            'car-pv','car-cinema-render','car-repair')
    check(all(k.encode() in code for k in keys), 'Flow F bindings')
    controls = ['station-repair','repair-exit','vehicle-CAR_003','drive-open','station-flow']
    check(all(page.count(("press('"+k+"'").encode()) == 1 for k in controls) and
          b"v.time-6.65" in page and b"!== 'prepared'" in page and b'/api/' not in page,
          'Repair warmup bindings')
    check(launch.LANDING.encode() in page and page.count(b'button.click()') == 1 and
          '巡检已启动'.encode() in page and b'scale:null' in page and b'history.replaceState' in page,
          'One-shot entry')
    for bad, version in ((index,b'xx'),(index+index,launch.VERSION.encode()),(b'',launch.VERSION.encode())):
        try:
            launch.start_page(bad,version.decode())
        except ValueError:
            continue
        raise ValueError('Invalid page or build ID accepted')
    adapter = json.loads(run.preview.ADAPTER)
    check(adapter == dict(mode='sim',replay=None,ingestAuth='disabled') and
          run.preview.HOST == '127.0.0.1', 'Simulator')
    fleet = run.preview._fleet()
    check(set(fleet.cars) == {'CAR_001','CAR_002','CAR_003'}, 'Fleet')
    for car in fleet.cars.values():
        check(car['source'] == 'sim' and car['online'] and car['engine'] and
              not (car['speed'] or car['leftDoor'] or car['rightDoor']), 'Initial state')
    return dict(time=datetime.now().astimezone().isoformat(), scope='offline', version=launch.VERSION,
                manifestSHA256=launch.MANIFEST, web=len(web)-1, engine=len(engine),
                previousCheckSHA256=history, previousEntrySHA256=original['entrySHA256'],
                previousLauncherSHA256=original['digests']['tools/wash_c/flow_f_manual.py'],
                previousCheckScriptSHA256=prior_check,
                controls=controls,
                entrySHA256=run.rel.sha(page), entryBytes=len(page), boundFields=keys,
                rejected=3, initialCars=len(fleet.cars), adapter=adapter,
                preferences=run.GPU_FLAGS, digests=digests)


if __name__ == '__main__':
    print(json.dumps(main(), indent=2, ensure_ascii=False))
