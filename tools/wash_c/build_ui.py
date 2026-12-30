"""Build just web/wash-c and stage it with the selected engine. No activation."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release as rel


def build_ui():
    root = rel.ROOT
    rel.require(root.drive.upper() == 'D:' and os.environ.get('CAR_PROJECT_ROOT') == str(root),
                r'Run . .\tools\Use-CarPaths.ps1 from the project root first.')
    rel.require(not (rel.CACHE / 'building.lock').exists(), 'Wait for the native build to finish')
    base = rel.read()[0]
    source = root / 'web/wash-c'
    vite = rel.leaf(root / 'web/node_modules/vite/bin/vite.js')
    node = shutil.which('node.exe')
    rel.require(node, 'Install Node.js and run npm ci in web first')
    scratch = rel.fixed(rel.CACHE / 'site')
    scratch.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(prefix='ui-', dir=scratch) as work:
        site = rel.fixed(Path(work) / 'pv')
        subprocess.run([node, str(vite), 'build', '--configLoader', 'runner',
                        '--outDir', str(site)], cwd=source, check=True)
        inspected = rel.inspect(rel.BUILD / rel.EDITION / base['buildId'], site)
        meta = inspected[0]
        rel.require(meta['sha256'] == base['sha256'], 'Unexpected engine mismatch')
        result = rel.store_snapshot(meta, inspected)
        print('Staged WebGPU', result['buildId'], '| active selection unchanged.')


if __name__ == '__main__':
    build_ui()
