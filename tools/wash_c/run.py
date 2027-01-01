"""Launch only the selected Wash C release. No access to the legacy release resolver."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release as rel
from cinema_drive import _DriveHandler, _DriveServer, preview
from open_cinema_drive import GPU_FLAGS, find_edge

LANDING = '/pv/index.html?renderer=webgpu&scene=station&tour=0&view=drive&quality=cinema&light=gold'
EXTRA_TYPES = {'.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp',
               '.ico': 'image/x-icon', '.woff2': 'font/woff2'}


def landing_url(origin):
    m = re.fullmatch(r'http://127\.0\.0\.1:([1-9]\d{3,4})', origin, flags=re.ASCII)
    rel.require(m and 1024 <= int(m[1]) <= 65535 and int(m[1]) != 5190
                and not 5200 <= int(m[1]) < 5300, 'Expected a temporary local driving session')
    return origin + LANDING


class Handler(_DriveHandler):
    """Keep the original host, origin, POST and SSE protocol; extend asset MIME types locally."""
    def _asset_or_api(self):
        key, _, query = self.path.partition('?')
        s = self.server
        ext = Path(key).suffix
        if ext in preview.TYPES or (key not in s.web and key not in s.engine):
            return super().do_HEAD() if self.command == 'HEAD' else super().do_GET()
        self.path_key = key
        if query:
            return self.send_error(400)
        mime = EXTRA_TYPES.get(ext, 'application/octet-stream')
        if key in s.web:
            return self._bytes(s.web[key], mime)
        src, stamp = s.engine[key]
        try:
            f = rel.leaf(src).open('rb')
        except (OSError, ValueError):
            return self.send_error(503)
        with f:
            if preview._stamp(os.fstat(f.fileno())) != stamp:
                return self.send_error(503)
            self._head(200, mime, stamp[2])
            if self.command == 'GET':
                shutil.copyfileobj(f, self.wfile, length=256 * 1024)

    do_GET = do_HEAD = _asset_or_api


WORKSPACE = rel.ROOT
# Edge may override the HTTP disk cache request. It does not cap the profile or GPU memory.
EDGE_DISK_CACHE_BYTES = 32 * 1024 * 1024


def drive_dir(folder):
    """Check each component without walking through a junction or creating its children."""
    rel.require(folder.drive.upper() == 'D:' and folder.is_relative_to(WORKSPACE)
                and '..' not in folder.parts, 'Unexpected Drive D folder')
    current = Path(folder.anchor)
    for name in folder.parts[1:]:
        current /= name
        try:
            s = current.lstat()
        except FileNotFoundError:
            if current == WORKSPACE or not current.is_relative_to(WORKSPACE):
                raise
            current.mkdir(exist_ok=True)
            s = current.lstat()
        rel.require(stat.S_ISDIR(s.st_mode) and not s.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                    f'Linked or invalid Drive D folder: {current}')
    return rel.fixed(folder)


def new_profile():
    rel.require(rel.ROOT == WORKSPACE and rel.CACHE == WORKSPACE / '.cache/washC/delivery',
                'Unexpected Drive D project or cache root')
    profiles = drive_dir(rel.CACHE / 'edge')
    drive_dir(rel.CACHE / 'tmp')
    downloads = drive_dir(WORKSPACE / 'output/DriveD/Downloads')
    profile = Path(tempfile.mkdtemp(prefix='drive-', dir=profiles))
    rel.require(profile.parent == profiles and not any(drive_dir(profile).iterdir()),
                'Expected a fresh private Edge profile')
    cache = profile / 'cache'
    cache.mkdir()
    drive_dir(cache)
    default = profile / 'Default'
    default.mkdir()
    prefs = drive_dir(default) / 'Preferences'
    # Blob downloads and Save As use separate preferences. Leave all safety settings intact.
    with prefs.open('x', encoding='utf-8') as f:
        json.dump({key: {'default_directory': str(downloads)} for key in ('download', 'savefile')}, f)
    rel.leaf(prefs)
    return profile


def edge_args(edge, profile, origin):
    return [str(edge), f'--user-data-dir={profile}', f'--disk-cache-dir={profile / "cache"}',
            f'--disk-cache-size={EDGE_DISK_CACHE_BYTES}',
            '--profile-directory=Default', '--no-first-run', '--no-default-browser-check', '--disable-sync',
            '--disable-background-mode', *GPU_FLAGS, '--app=' + landing_url(origin)]


def check_drive_release(meta, web, engine):
    """An intact C snapshot may predate keyboard driving. Never mix generations."""
    scripts = b'\n'.join(blob for url, blob in web.items() if url.endswith('.js'))
    rel.require(all(token in scripts for token in (b'SetDriveD', b'car-drive-d', b'drive-console')),
                'Selected site has no Drive D controls')
    framework, expected = engine[meta['frameworkUrl']]
    rel.require(rel.stamp(framework) == expected and b'car-drive-d' in framework.read_bytes(),
                'Selected engine has no Drive D event bridge')


def launch():
    meta, web, engine = rel.read()
    check_drive_release(meta, web, engine)
    env, edge = rel.cache_env(), find_edge()
    fleet = preview._fleet()
    for vehicle_id in ('CAR_001', 'CAR_002', 'CAR_003'):
        initial = fleet.cars[vehicle_id]
        rel.require(initial['source'] == 'sim' and initial['online'] and initial['engine']
                    and not any(initial[k] for k in ('speed', 'leftDoor', 'rightDoor')),
                    'Invalid initial simulated vehicle state')
    profile = new_profile()
    with _DriveServer(web, engine, fleet, None) as server:
        server.RequestHandlerClass = Handler
        url = landing_url(server.origin)
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), name='wash-c-drive')
        thread.start()
        try:
            subprocess.Popen(edge_args(edge, profile, server.origin), env=env, cwd=rel.ROOT,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print('Drive D', meta['buildId'], '· 仅本机模拟 · 独立 Edge 优先使用高性能显卡')
            print(url)
            print('本次 Edge 磁盘缓存目录（退出后保留）', profile / 'cache')
            print('从 CSP 01 出发。选择车辆后用 WASD 驾驶，空格制动，驶至南侧第二环路口后按 F 作业。')
            try:
                input('请保留本窗口。结束时先关闭独立 Edge 窗口，再按回车停止模拟。')
            except (EOFError, KeyboardInterrupt):
                pass
        finally:
            server.shutdown()
            server.disconnect()
            thread.join()


if __name__ == '__main__':
    if len(sys.argv) != 1:
        sys.exit('No arguments accepted. Use Build-WashC.ps1 -Action Inspect to verify without opening.')
    try:
        launch()
    except (ValueError, OSError, RuntimeError) as exc:
        sys.exit(f'Wash C 未启动或连接已关闭。{exc}')
