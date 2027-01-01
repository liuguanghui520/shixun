"""One local Drive E simulator per Windows session, owned by its native Edge process."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).absolute().parents[2]
CACHE = ROOT / '.cache/driveE/manual'
DOWNLOADS = ROOT / 'output/DriveE/Downloads'
TITLE = '光热电站 · 手动驾驶'


def exclusive():
    # The OS releases the handle even after a crash. No stale lock files.
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateMutexW
    create.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    create.restype = wintypes.HANDLE
    handle = create(None, False, r'Local\Car_DriveE_Manual_Edge')
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        raise RuntimeError('独显驾驶窗口已在运行或正在启动。请切回原窗口，避免重复占用内存。')


def prepare(run, cache, downloads):
    mkdir = run.drive_dir
    paths = {'TEMP': 'tmp', 'TMP': 'tmp', 'TMPDIR': 'tmp', 'XDG_CACHE_HOME': 'xdg/cache',
             'XDG_DATA_HOME': 'xdg/data', 'XDG_STATE_HOME': 'xdg/state',
             'PYTHONPYCACHEPREFIX': 'pycache', 'CUDA_CACHE_PATH': 'gpu',
             '__GL_SHADER_DISK_CACHE_PATH': 'gpu'}
    for key, subdir in paths.items():
        os.environ[key] = str(mkdir(cache / subdir))
    tempfile.tempdir = os.environ['TEMP']
    os.environ['CHROME_LOG_FILE'] = str(mkdir(cache / 'logs') / 'edge.log')
    mkdir(cache / 'crash')
    profile = mkdir(cache / 'Edge')
    mkdir(profile / 'cache')
    target = str(mkdir(downloads))
    prefs = mkdir(profile / 'Default') / 'Preferences'
    # Only this launcher's dedicated profile. Keep unrelated browser preferences.
    values = json.loads(run.rel.leaf(prefs).read_bytes()) if prefs.exists() else {}
    changed = False
    for key in ('download', 'savefile'):
        section = values.setdefault(key, {})
        if section.get('default_directory') != target:
            section['default_directory'] = target
            changed = True
    if changed:
        with tempfile.NamedTemporaryFile('w', dir=prefs.parent, encoding='utf8', delete=False) as f:
            json.dump(values, f, ensure_ascii=False, separators=(',', ':'))
        os.replace(f.name, prefs)
    return profile


def start_page(landing):
    # The local origin has a fresh port. Match the preview's 1.5x starting scale.
    return ('''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>光热电站 · 手动驾驶</title><body style="background:#10343b;color:#fff">
正在进入光热电站…<script>
try {
  const key = 'car.cinema.quality.v1'
  if (!localStorage.getItem(key))
    localStorage.setItem(key, JSON.stringify({tier:3, aa:true, scale:1.5}))
} catch {}
location.replace(''' + json.dumps(landing) + ''')
</script></body></html>''').encode('utf8')


def launch(run, cache, downloads):
    edge = run.find_edge()
    profile = prepare(run, cache, downloads)
    # The handoff has its own active.txt. Explicit selection affects only this copy.
    _, web, engine = run.rel.read()
    web['/start.html'] = start_page(run.LANDING)
    with run._DriveServer(web, engine, run.preview._fleet(), None) as server:
        server.RequestHandlerClass = run.Handler
        args = [str(edge), f'--user-data-dir={profile}', '--profile-directory=Default',
                f'--disk-cache-dir={profile / "cache"}', f'--disk-cache-size={run.EDGE_DISK_CACHE_BYTES}',
                f'--crash-dumps-dir={cache / "crash"}', f'--log-file={os.environ["CHROME_LOG_FILE"]}',
                '--no-first-run', '--no-default-browser-check', '--disable-sync',
                '--disable-background-mode', '--disable-background-networking',
                '--window-size=1100,720', *run.GPU_FLAGS, '--app=' + server.origin + '/start.html']
        worker = threading.Thread(target=server.serve_forever, name='drive-e-loopback')
        worker.start()
        try:
            edge_process = subprocess.Popen(args, cwd=ROOT, stdin=subprocess.DEVNULL,
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            status = edge_process.wait()
            if status:
                raise RuntimeError(f'独立 Edge 进程已退出，退出码 {status}。')
        finally:
            server.shutdown()
            server.disconnect()
            worker.join()


def main():
    if sys.version_info < (3, 11):
        raise RuntimeError('需要 Python 3.11 或更高版本。请按 Handoff/Start.md 在本机创建 .venv。')
    if (len(sys.argv) != 1 or ROOT.drive.upper() != 'D:' or ROOT == Path(ROOT.anchor)
            or Path(__file__).resolve().parent != ROOT / 'tools/wash_c'):
        raise ValueError('请将完整项目放到 D 盘物理子目录，双击 Start-DriveE-RTX.cmd。')
    exclusive()
    sys.path.insert(0, str(ROOT / 'tools/wash_c'))
    try:
        import run
        launch(run, CACHE, DOWNLOADS)
    except ModuleNotFoundError as exc:
        raise RuntimeError(f'缺少模块 {exc.name}。请按 Handoff/Start.md 检查项目内容和 .venv 依赖。') from exc


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(None, str(exc), TITLE, 0x30)
        sys.exit(1)
