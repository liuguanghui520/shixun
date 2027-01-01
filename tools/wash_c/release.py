"""Wash C content map and immutable releases. Inspection never writes or binds a port."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
from html.parser import HTMLParser

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / 'build'
CACHE = ROOT / '.cache/washC/delivery'
TOOLS = ROOT / 'tools'
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
from stage_gpu import PARTS
from stage_solstice import prefer_discrete

URLS = {k: 'Build/webgpu.' + suffix for k, suffix in PARTS.items()}
EDITION = 'wash-c'
MARK = 'CarTwinWashC'
WEB_EXT = {'.html', '.js', '.css', '.svg', '.jpg', '.png', '.webp', '.woff2', '.ico', '.json'}
ID = re.compile('[0-9a-f]{16}')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fixed(p):
    """All callers supply absolute local paths. Reject redirected ancestors, even missing leaves."""
    require(p.is_absolute() and '..' not in p.parts, f'Invalid path: {p}')
    require(p.resolve() == p, f'Redirected path: {p}')
    return p


def cache_env():
    """Only child processes get redirected. No global installer or user settings."""
    require(CACHE.drive.upper() == 'D:', 'Use the D: workspace for Wash C')
    dirs = {
        'TEMP': 'tmp', 'TMP': 'tmp', 'TMPDIR': 'tmp', 'UPM_CACHE_ROOT': 'upm',
        'UPM_NPM_CACHE_PATH': 'upm/npm', 'UPM_CACHE_PATH': 'upm/packages',
        'BEE_CACHE_DIRECTORY': 'bee', 'EM_CACHE': 'em', 'DOTNET_CLI_HOME': 'dotnet',
        'NUGET_PACKAGES': 'nuget', 'npm_config_cache': 'npm', 'XDG_CACHE_HOME': 'xdg',
    }
    values = {k: str(fixed(CACHE / d)) for k, d in dirs.items()}
    return dict(os.environ, **values, DOTNET_PROCESSOR_COUNT='2', PYTHONDONTWRITEBYTECODE='1')


def leaf(p):
    s = fixed(p).lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_size and s.st_nlink == 1, f'Invalid or linked file: {p}')
    return p


def stamp(p):
    s = leaf(p).stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns


def files(folder):
    fixed(folder)
    for path in sorted(folder.iterdir()):
        fixed(path)
        require(re.fullmatch(r'[\w.-]+', path.name) and not path.name.endswith('.'),
                f'Unexpected asset name: {path.name}')
        if path.is_dir():
            yield from files(path)
        else:
            yield leaf(path)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def digest(path):
    with leaf(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(',', ':')) + '\n').encode()


class Index(HTMLParser):
    def __init__(self, raw):
        super().__init__()
        self.tags, self.scripts, self.links = [], [], []
        self.feed(raw.decode('utf-8-sig'))
        self.close()
        require(self.tags == [EDITION], 'Missing or conflicting wash-c HTML edition')

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'meta' and a.get('name') == 'car-edition':
            self.tags.append(a.get('content'))
        if tag == 'script' and 'src' in a:
            self.scripts.append(a['src'])
        if tag == 'link' and a.get('rel') in ('stylesheet', 'modulepreload', 'icon'):
            self.links.append(a.get('href', ''))


def verify_web(web):
    index = Index(web['index.html']) if 'index.html' in web else None
    require(index and index.scripts, 'Missing compiled site entry')
    for url in index.scripts + index.links:
        require(url.startswith('/pv/') and url[4:] in web, f'Unexpected site dependency {url}')
    script = b'\n'.join(web[s[4:]] for s in index.scripts)
    for token in (b'wash-start', b'car-washc', b'SetWashC', b'/pv/manifest.json'):
        require(token in script, f'Missing Wash C module entry {token!r}')
    require(not re.search(rb'(?:127\.0\.0\.1|localhost):(?:5190|52\d\d)\b', script),
            'Old service endpoint in application')


def metadata(engine, site):
    # The UI is part of the version: the same engine with a new UI has a different ID.
    base = dict(edition=EDITION, schema=1, api='WebGPU', sha256=engine, webSha256=site)
    version = sha(encode(base))[:16]
    url = '/unity-webgpu/' + version + '/'
    return dict(base, buildId=version, streamingAssetsUrl=url + 'StreamingAssets',
                **{k: url + v for k, v in URLS.items()})


def inspect(engine, site, *, staged=False):
    """Return metadata, UI bytes, checked disk handles by name, and normalized framework."""
    marker = leaf(engine / 'wash-c.id').read_text(encoding='utf-8-sig').strip()
    require(marker == MARK, 'Wrong engine edition')
    web = {}
    for p in files(site):
        key = p.relative_to(site).as_posix()
        require(key != 'manifest.json' and p.suffix in WEB_EXT, f'Unexpected web asset: {key}')
        web[key] = p.read_bytes()
    verify_web(web)
    paths = [leaf(engine / name) for name in URLS.values()]
    stream = fixed(engine / 'StreamingAssets')
    if stream.exists():
        paths.extend(files(stream))
    hashes, checked = {}, {}
    for p in paths:
        key = p.relative_to(engine).as_posix()
        before = stamp(p)
        if key == URLS['frameworkUrl']:
            raw = p.read_bytes()
            require(b'car-washc' in raw and b'car-cinema' in raw, 'Wrong WebGPU event bridge')
            framework = prefer_discrete(raw)
            require(staged or raw == framework, 'High-performance adapter setting missing')
            hashes[key] = sha(framework)
        else:
            if key == URLS['codeUrl']:
                with p.open('rb') as f:
                    require(f.read(8) == b'\0asm\1\0\0\0', 'Invalid uncompressed WebAssembly header')
            hashes[key] = digest(p)
        require(before == stamp(p), 'Changed while reading: ' + key)
        checked[key] = (p, before)
    return metadata(hashes, {k: sha(v) for k, v in web.items()}), web, checked, framework


def candidate(build=BUILD):
    return inspect(build / 'staging/wash-c/webgpu', build / 'web-wash-c/pv', staged=True)


def read(build=BUILD, version=None):
    """Verify exactly one immutable version, before creating a simulator or Edge profile."""
    home = fixed(build / EDITION)
    if version is None:
        version = leaf(home / 'active.txt').read_text('ascii').strip()
    require(ID.fullmatch(version), 'Invalid Wash C release ID')
    root = fixed(home / version)
    raw = leaf(root / 'manifest.json').read_bytes()
    meta, web, disk, _ = inspect(root, root / 'pv')
    require(meta['buildId'] == version and encode(meta) == raw, 'Release manifest or content mismatch')
    web['manifest.json'] = raw
    return (meta, {'/pv/' + k: v for k, v in web.items()},
            {f'/unity-webgpu/{version}/' + k: v for k, v in disk.items()})


def stage(expected):
    """Store a complete snapshot without changing the active version."""
    return store_snapshot(expected, candidate())


def store_snapshot(expected, inspected):
    # Also used by the UI-only path with the active, immutable engine.
    meta, web, disk, framework = inspected
    require(meta == expected, 'Candidate differs from completed build record')
    home = fixed(BUILD / EDITION)
    home.mkdir(parents=True, exist_ok=True)
    target = fixed(home / meta['buildId'])
    if not target.exists():
        pending_root = fixed(CACHE / 'pending')
        pending_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=pending_root, prefix='snapshot-') as tmp:
            pending = Path(tmp) / 'version'
            pending.mkdir()
            for key, (src, old) in disk.items():
                dst = pending / key
                dst.parent.mkdir(exist_ok=True, parents=True)
                if key == URLS['frameworkUrl']:
                    dst.write_bytes(framework)
                else:
                    shutil.copyfile(src, dst)
                require(old == stamp(src) and digest(dst) == meta['sha256'][key], 'Changed: ' + key)
            for key, blob in web.items():
                dst = pending / 'pv' / key
                dst.parent.mkdir(exist_ok=True, parents=True)
                dst.write_bytes(blob)
            (pending / 'wash-c.id').write_text(MARK, encoding='ascii')
            (pending / 'manifest.json').write_bytes(encode(meta))
            require(inspect(pending, pending / 'pv')[0] == meta, 'Snapshot verification failed')
            require(fixed(pending).is_relative_to(pending_root), 'Unexpected release path')
            pending.rename(target)
    return read(version=meta['buildId'])[0]


def select(version):
    """Explicitly activate a verified snapshot, including rollback by ID."""
    require(version, 'Specify a release ID')
    meta = read(version=version)[0]
    pointer = fixed(BUILD / EDITION / 'active.txt')
    pending_root = fixed(CACHE / 'pending')
    pending_root.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=pending_root, mode='wb', delete=False) as out:
        tmp = Path(out.name)
        out.write((version + '\n').encode('ascii'))
    try:
        os.replace(tmp, pointer)
    finally:
        tmp.unlink(missing_ok=True)
    return meta
