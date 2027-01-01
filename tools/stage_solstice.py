"""Publish a verified PV WebGPU build without changing RS or previous releases."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

if __package__:
    from .stage_gpu import PARTS, ROOT, sha
else:
    from stage_gpu import PARTS, ROOT, sha


def prefer_discrete(data):
    # Tuanjie 2022.3.62t20 supplies an optional options object. Preserve its
    # feature level and fallback settings, change only the adapter preference.
    old = b'gpu["requestAdapter"](opts)'
    new = b'gpu["requestAdapter"](Object.assign({},opts,{powerPreference:"high-performance"}))'
    if data.count(new) == 1 and old not in data:
        return data
    if data.count(old) != 1 or new in data:
        raise ValueError('Unexpected WebGPU adapter initialization. Check the Tuanjie SDK version.')
    return data.replace(old, new, 1)


def publish(build=ROOT / 'build'):
    source = build / 'staging/solstice/webgpu'
    dest = build / 'solstice'
    dest.mkdir(exist_ok=True, parents=True)
    names = {k: 'Build/webgpu.' + ext for k, ext in PARTS.items()}
    assets = list(names.values())
    assets.extend(path.relative_to(source).as_posix()
                  for path in sorted((source / 'StreamingAssets').rglob('*')) if path.is_file())
    with tempfile.TemporaryDirectory(dir=dest, prefix='.pv-') as temp:
        work = Path(temp)
        files = {}
        for relative in assets:
            path = source / relative
            if not path.is_file() or source.resolve() not in path.resolve().parents or not path.stat().st_size:
                raise ValueError(f'Missing, empty or out-of-tree PV asset: {relative}')
            target = work / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if relative == names['frameworkUrl']:
                data = prefer_discrete(path.read_bytes())
                files[relative] = hashlib.sha256(data).hexdigest()
                target.write_bytes(data)
            else:
                if relative == names['codeUrl']:
                    with path.open('rb') as stream:
                        if stream.read(4) != b'\0asm':
                            raise ValueError('Expected uncompressed WASM')
                files[relative] = sha(path)
                shutil.copyfile(path, target)
            if sha(target) != files[relative]:
                raise ValueError(f'Read-back checksum mismatch: {relative}')
        version = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()[:16]
        release = dest / version
        if not release.exists():
            work.rename(release)
        else:
            for relative, digest in files.items():
                if sha(release / relative) != digest:
                    raise ValueError(f'Existing PV release checksum mismatch: {relative}')
        prefix = f'/unity-webgpu/{version}/'
        manifest = {'buildId': version, 'api': 'WebGPU', 'sha256': files,
                    'streamingAssetsUrl': prefix + 'StreamingAssets'}
        manifest.update({name: prefix + path for name, path in names.items()})
        website = build / 'web-solstice/pv'
        website.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf8', dir=dest, delete=False) as f:
            json.dump(manifest, f, indent=2)
            f.write('\n')
        os.replace(f.name, website / 'manifest.json')
    return manifest


if __name__ == '__main__':
    result = publish()
    print('Published Solstice', result['buildId'], 'WebGPU high-performance', len(result['sha256']), 'files')
