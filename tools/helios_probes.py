"""Rebuild the airborne station reflection atlas with the VS 2022 CPU baker.

Run python tools/helios_probes.py from the project root. No Python dependencies,
no Unity process. Pass --check to validate the existing resource without writes
or --verify to re-bake in the cache and check for a byte-identical output.
"""
from pathlib import Path
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'engine/CarTwinHelios/Assets/Resources/Works'
WORK = ROOT / '.cache/helios/env'
NAME = 'HeliosEnv.bytes'


def validate(path):
    data = path.read_bytes()
    assert struct.unpack_from('<4I', data) == (0x31564548, 256, 128, 42)
    offset = 16
    layers = set()
    for layer in range(42):
        start = offset
        for level in range(9):
            width, height = 256 >> level, max(1, 128 >> level)
            size = width * height * 4
            pixels = data[offset:offset + size]
            assert len(pixels) == size
            # All channels are stored in premultiplied form. The baker caps
            # surface radiance below four, including the heated receiver.
            alpha = pixels[3::4]
            for channel in range(3):
                assert all(c <= a for c, a in zip(pixels[channel::4], alpha)), (layer, level)
            if level == 0:
                assert min(alpha) == 0 and max(alpha) >= 176
                assert max(pixels[0::4]) > 12
                coverage = sum(alpha) / (255 * len(alpha))
                assert .004 < coverage < .72, (layer, coverage)
            offset += size
        layers.add(hashlib.sha256(data[start:offset]).digest())
    assert offset == len(data) and len(layers) == 42
    print('HEV1 3 presets, 14 probes each, 9 mips,', len(data), 'bytes', hashlib.sha256(data).hexdigest())


def build(verify=False):
    WORK.mkdir(parents=True, exist_ok=True)
    layout = json.loads((ASSETS / 'Layout.json').read_text(encoding='utf-8-sig'))
    with (WORK / 'layout.txt').open('w', encoding='ascii') as out:
        for part in layout['pieces']:
            assert part['name'].isalnum()
            print(part['name'], len(part['points']), file=out)
            for pin in part['points']:
                assert math.isfinite(pin['x']) and math.isfinite(pin['z'])
                print(pin['x'], pin['z'], file=out)
    source = Path(__file__).resolve().with_suffix('.cpp')
    env = dict(os.environ, TEMP=str(WORK), TMP=str(WORK))
    if shutil.which('cl'):
        command = ['cl', '/nologo', '/O2', '/MT', '/std:c++17', '/EHsc', str(source)]
    else:
        vc = Path(os.environ['ProgramFiles']) / 'Microsoft Visual Studio/2022/Community/VC/Auxiliary/Build/vcvars64.bat'
        if not vc.is_file():
            raise RuntimeError('Use a Visual Studio x64 developer shell.')
        batch = WORK / 'build.cmd'
        batch.write_text('@echo off\ncall "%HELIOS_VC%" >nul || exit /b 1\n'
                         'cl /nologo /O2 /MT /std:c++17 /EHsc "%HELIOS_CPP%"\n', encoding='ascii')
        env.update(HELIOS_VC=str(vc), HELIOS_CPP=str(source))
        command = ['cmd.exe', '/d', '/c', 'build.cmd']
    subprocess.run(command, check=True, cwd=WORK, env=env)
    subprocess.run([str(WORK / 'helios_probes.exe'), str(ASSETS)], check=True, cwd=WORK, env=env)
    validate(WORK / NAME)
    if verify:
        if (WORK / NAME).read_bytes() != (ASSETS / NAME).read_bytes():
            raise ValueError('HEV1 differs from the reference resource')
        print('Verified exact byte agreement')
    else:
        os.replace(WORK / NAME, ASSETS / NAME)


if __name__ == '__main__':
    if sys.argv[1:] == ['--check']:
        validate(ASSETS / NAME)
    elif sys.argv[1:] == ['--verify']:
        build(verify=True)
    elif len(sys.argv) == 1:
        build()
    else:
        raise SystemExit(__doc__)
