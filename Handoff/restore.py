"""Restore the two large Flow F files in a Windows checkout, using the Python standard library."""
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

ROOT = Path(__file__).absolute().parents[1]
PARTS = 'Handoff/Parts'
CHUNK = 16 * 1024 * 1024
BLOCK = 1024 * 1024
INDEX_SHA = '9d41e0283776b76cf1c368ba10638d62d33630d53ed3682af1543f1db6e8c2b7'
SUMS_SHA = 'beea7fc1c7f5698d380a38602c5b23f379f4bb88c00dca47676d0fd75114266e'
TARGETS = {
    'build/wash-c/7b8c009b30eb2be8/Build/webgpu.data':
        (286092763, '3db2dc771008e360ef74f7b3211f8985748fa336bb36f4d7a9fb4bfb9fedd666'),
    'modeling/SolarTower/Models/Site.blend':
        (161653470, '646b1632ee778e3173bd2b5f8fdd28c4fcc4ccd685eb09d3f1a52bf13cb93bb6'),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def directory(path):
    require(path.is_absolute() and path.is_relative_to(ROOT) and '..' not in path.parts,
            f'路径超出项目范围  {path}')
    here = Path(path.anchor)
    for name in ('', *path.parts[1:]):
        here /= name
        info = here.lstat()
        require(stat.S_ISDIR(info.st_mode) and not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                f'需要真实目录，拒绝重定向  {here}')


def checked_file(path, *, optional=False, size=None):
    directory(path.parent)
    try:
        info = path.lstat()
    except FileNotFoundError:
        if optional:
            return None
        raise
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and
            not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            f'拒绝链接或特殊文件  {path}')
    if size is not None:
        require(info.st_size == size, f'大小不符  {path}')
    return (info.st_dev, info.st_ino)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def inventory():
    require(sys.version_info >= (3, 11) and os.name == 'nt' and ROOT.drive.upper() == 'D:' and
            ROOT != Path(ROOT.anchor), '需要 Windows、Python 3.11 及以上版本和 D 盘物理项目目录。')
    entry = ROOT / 'Handoff/restore.py'
    require(Path(__file__).absolute() == entry, '请从项目的 Handoff/restore.py 运行。')
    checked_file(entry)
    sums = ROOT / 'SHA256SUMS.txt'
    index = ROOT / PARTS / 'index.json'
    checked_file(sums)
    checked_file(index)
    require(sha(sums) == SUMS_SHA, '交付清单与本次版本不符。')
    raw = index.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == INDEX_SHA, '分卷索引与本次版本不符。')
    meta = json.loads(raw)
    require(meta['schema'] == 1 and meta['chunkBytes'] == CHUNK and
            [f['path'] for f in meta['files']] == list(TARGETS), '索引内容不符。')
    listing = set(sums.read_text('utf-8').splitlines())
    jobs = []
    for item in meta['files']:
        rel = item['path']
        size, digest = TARGETS[rel]
        dest = ROOT / rel
        require(item['bytes'] == size and item['sha256'] == digest and digest + '  ' + rel in listing,
                f'交付件摘要不符  {rel}')
        require(len(item['parts']) == (size + CHUNK - 1) // CHUNK, f'分卷数量不符  {rel}')
        for i, part in enumerate(item['parts']):
            expected = f'{PARTS}/{dest.name}/{i + 1:03d}.part'
            require(part['path'] == expected and part['bytes'] == min(CHUNK, size - i * CHUNK),
                    f'分卷顺序或尺寸不符  {expected}')
            checked_file(ROOT / expected, size=part['bytes'])
        exists = checked_file(dest, optional=True) is not None
        if exists:
            require(dest.stat().st_size == size and sha(dest) == digest, f'现有文件不同，拒绝覆盖  {rel}')
        jobs.append((item, dest, exists))
    return jobs


def stitch(item, output):
    total = hashlib.sha256()
    for part in item['parts']:
        src = ROOT / part['path']
        checked_file(src, size=part['bytes'])
        digest = hashlib.sha256()
        amount = 0
        with src.open('rb') as source:
            while block := source.read(BLOCK):
                amount += len(block)
                digest.update(block)
                total.update(block)
                if output is not None:
                    output.write(block)
        require(amount == part['bytes'] and digest.hexdigest() == part['sha256'],
                f'分卷校验失败  {part["path"]}')
    require(total.hexdigest() == item['sha256'], f'合并内容校验失败  {item["path"]}')


def restore():
    jobs = inventory()
    pending = []
    committed = False
    try:
        for item, dest, exists in jobs:
            if exists:
                stitch(item, None)
            else:
                directory(dest.parent)
                with tempfile.NamedTemporaryFile(dir=dest.parent, prefix='.flowf-', suffix='.tmp', delete=False) as out:
                    tmp = Path(out.name)
                    pending.append((tmp, dest, checked_file(tmp)))
                    stitch(item, out)
                    out.flush()
                    os.fsync(out.fileno())
                checked_file(tmp, size=item['bytes'])
                require(sha(tmp) == item['sha256'], f'写入后摘要错误  {dest}')
        # Windows rename fails if a file has appeared since preflight.
        for tmp, dest, identity in pending:
            require(checked_file(tmp) == identity and checked_file(dest, optional=True) is None,
                    f'目录内容变化，拒绝覆盖  {dest}')
            os.rename(tmp, dest)
        for item, dest, _ in jobs:
            checked_file(dest, size=item['bytes'])
            require(sha(dest) == item['sha256'], f'落地复核失败  {dest}')
        committed = True
    finally:
        if not committed:
            # Roll back only files created by this call, never a pre-existing target.
            for tmp, dest, identity in reversed(pending):
                for path in (tmp, dest):
                    try:
                        if checked_file(path, optional=True) == identity:
                            path.unlink()
                    except (OSError, ValueError):
                        print('请检查临时文件或目标路径', path, file=sys.stderr)
    for item, _, exists in jobs:
        print('已核对，跳过' if exists else '已还原并核对', item['path'], item['bytes'], 'B')


if __name__ == '__main__':
    try:
        require(len(sys.argv) == 1, '还原工具无需参数。')
        restore()
    except (OSError, ValueError) as exc:
        raise SystemExit('还原已停止。' + str(exc)) from None

