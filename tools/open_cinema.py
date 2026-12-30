"""Open the single-tower thermal plant with its own high-performance Edge profile."""
import argparse
from http.client import HTTPConnection, HTTPException
import json
import math
import re
import os
from pathlib import Path
import subprocess
import sys
import time

if __package__:
    from .rs_startup import ROOT, ready
else:
    from rs_startup import ROOT, ready

PORT = 5204
MANIFEST = '/pv/manifest.json'
URL = f'http://127.0.0.1:{PORT}/pv/index.html?renderer=webgpu&scene=station&tour=0&view=film&quality=cinema&light=gold&present=1'


def landing_url(film_time=None):
    if film_time is None:
        return URL
    if not math.isfinite(film_time) or not 0 <= film_time <= 40:
        raise ValueError('--film-time should be between 0 and 40 seconds.')
    # URL parser accepts decimal seconds. Avoid exponent notation for subframes.
    return URL + '&filmTime=' + format(abs(film_time), '.9f').rstrip('0').rstrip('.')


def simulator_ready(build_id):
    if not ready(PORT, MANIFEST, build_id):
        return False
    # A matching player can also serve a replay or an opt-in input feed.
    # Never replace the existing service or bring it up as a cinema session.
    http = HTTPConnection('127.0.0.1', PORT, timeout=4)
    try:
        http.request('GET', '/api/adapter')
        with http.getresponse() as response:
            info = json.loads(response.read(65536)) if response.status == 200 else None
        if not isinstance(info, dict) or info.get('mode') != 'sim' or info.get('ingestAuth') != 'disabled':
            raise SystemExit('5204 is not running the local Cinema simulator. Its current service was left untouched.')
        return True
    except (OSError, HTTPException, ValueError) as exc:
        raise SystemExit(f'Cannot verify local Cinema simulator: {exc}') from exc
    finally:
        http.close()


def ensure_server():
    web = ROOT / 'build/web-cinema'
    path = web / MANIFEST.lstrip('/')
    if not path.is_file() or not (web / 'pv/index.html').is_file():
        raise SystemExit('Cinema is not published. Missing the local 5204 page or WebGPU manifest.')
    info = json.loads(path.read_text(encoding='utf-8-sig'))
    build_id = info.get('buildId')
    if info.get('api') != 'WebGPU' or not isinstance(build_id, str) or not re.fullmatch('[0-9a-f]{16}', build_id):
        raise SystemExit('Invalid Cinema WebGPU manifest.')
    bundle = ROOT / 'build/cinema' / build_id
    prefix = f'/unity-webgpu/{build_id}/'
    for key in ('loaderUrl', 'dataUrl', 'frameworkUrl', 'codeUrl', 'streamingAssetsUrl'):
        url = info.get(key)
        if not isinstance(url, str) or not url.startswith(prefix):
            raise SystemExit(f'Missing or foreign Cinema asset: {key}')
        rel = url[len(prefix):]
        if not re.fullmatch(r'[A-Za-z0-9_./-]+', rel) or any(part in ('', '.', '..') for part in rel.split('/')):
            raise SystemExit(f'Invalid asset path: {key}')
        if key != 'streamingAssetsUrl' and not (bundle / rel).is_file():
            raise SystemExit(f'Unpublished Cinema resource: {key}')
    if simulator_ready(build_id):
        return
    log = ROOT / 'logs' / f'cinema-launch-{PORT}.log'
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('ab') as output:
        server = subprocess.Popen(
            [sys.executable, '-B', '-u', 'server/cinema.py', '--port', str(PORT)],
            cwd=ROOT, creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL,
            stdout=output, stderr=subprocess.STDOUT)
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        time.sleep(.25)
        if simulator_ready(build_id):
            return
        if server.poll() is not None:
            break
    raise SystemExit(f'Cannot start Cinema on port {PORT}. See {log}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--film-time', type=float, help='Seek to a frame in the 40 second film and pause')
    args = parser.parse_args()
    try:
        landing = landing_url(args.film_time)
    except ValueError as exc:
        parser.error(str(exc))
    paths = (Path(os.environ[var]) / 'Microsoft/Edge/Application/msedge.exe'
             for var in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA') if var in os.environ)
    edge = next((path for path in paths if path.is_file()), None)
    if edge is None:
        raise SystemExit('Microsoft Edge not found.')
    ensure_server()
    profile = ROOT / '.cache/edge-cinema-rtx'
    profile.mkdir(parents=True, exist_ok=True)
    print(landing, flush=True)
    subprocess.Popen([str(edge), f'--user-data-dir={profile}', '--no-first-run',
                      '--no-default-browser-check', '--no-proxy-server', '--disable-sync', '--disable-background-mode',
                      '--force-high-performance-gpu', '--use-webgpu-power-preference=default-high-performance',
                      f'--app={landing}'], cwd=ROOT)


if __name__ == '__main__':
    main()
