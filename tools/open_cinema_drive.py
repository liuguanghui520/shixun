"""Launch the local single-tower driving simulator in a separate high-performance Edge window."""
from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'
GPU_FLAGS = ('--force-high-performance-gpu', '--use-webgpu-power-preference=default-high-performance')


def options(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--film', action='store_true', help='Start the 40-second film instead of the driving console.')
    parser.add_argument('--film-time', type=float, metavar='SECONDS', help='Open the film paused at 0 to 40 seconds.')
    args = parser.parse_args(argv)
    if args.film_time is not None and not 0 <= args.film_time <= 40:
        parser.error('--film-time must be between 0 and 40 seconds.')
    return args


def landing_url(origin: str, *, film=False, film_time=None) -> str:
    """Accept only a bare, dynamically bound local simulator origin."""
    match = re.fullmatch(r'http://127\.0\.0\.1:([1-9][0-9]{3,4})', origin)
    if not match or not 1024 <= int(match[1]) <= 65535 or match[1] == '5204':
        raise ValueError('无效的本机模拟地址。')
    if film_time is not None:
        if not math.isfinite(film_time) or not 0 <= film_time <= 40:
            raise ValueError('--film-time must be between 0 and 40 seconds.')
        film = True
    view = 'film' if film else 'normal'
    link = f'{origin}/pv/index.html?renderer=webgpu&scene=station&tour=0&view={view}&quality=cinema&light=gold'
    if film:
        link += '&present=1'
    if film_time is not None:
        link += '&filmTime=' + format(abs(film_time), '.9f').rstrip('0').rstrip('.')
    return link


def find_edge() -> Path:
    for name in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA'):
        if base := os.environ.get(name):
            path = Path(base) / 'Microsoft/Edge/Application/msedge.exe'
            if path.is_absolute() and path.is_file():
                return path
    raise FileNotFoundError('找不到 Microsoft Edge，请确认已安装。')


def start_edge(edge: Path, url: str):
    # A running browser may ignore fresh GPU preferences when its existing
    # profile is reused. Never attach to, or change, a user's own profile.
    cache = ROOT / '.cache'
    cache.mkdir(exist_ok=True)
    if cache.resolve(strict=True) != cache:
        raise OSError('驾驶窗口需要项目内独立的缓存目录。')
    profile = tempfile.mkdtemp(prefix='edge-cinema-drive-', dir=cache)
    return subprocess.Popen(
        [str(edge), f'--user-data-dir={profile}', '--no-first-run', '--no-default-browser-check',
         '--disable-sync', '--disable-background-mode', *GPU_FLAGS, f'--app={url}'],
        cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def local_drive():
    if __package__:
        from .cinema_drive import drive
    else:
        # The .cmd runs with -I. Import only from this installation's tools.
        if str(TOOLS) not in sys.path:
            sys.path.insert(0, str(TOOLS))
        from cinema_drive import drive
    return drive()


def main(argv=None) -> int:
    args = options(argv)
    try:
        edge = find_edge()
        print('正在核对单塔电站资源。仅本机模拟，独立 Edge 窗口优先使用高性能显卡。', flush=True)
        with local_drive() as origin:
            url = landing_url(origin, film=args.film, film_time=args.film_time)
            start_edge(edge, url)
            print('本次临时地址', flush=True)
            print(url, flush=True)
            if args.film or args.film_time is not None:
                print('电影摄影中按 Esc 返回驾驶控制台。', flush=True)
            else:
                print('在右侧“车辆控制”调节目标车速。初始停车，巡航演示已关闭。', flush=True)
            try:
                input('驾驶期间请保留此窗口。结束时先关闭独立 Edge 窗口，再按回车停止本次模拟。')
            except (EOFError, KeyboardInterrupt):
                pass
        print('\n本次模拟已关闭。')
        return 0
    except KeyboardInterrupt:
        print('\n已取消启动。')
        return 130
    except (OSError, ValueError, ImportError, RuntimeError, zipfile.BadZipFile) as exc:
        print(f'单塔电站启动失败。{exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
