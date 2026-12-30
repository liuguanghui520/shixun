"""Wash C toolchain. Check/Verify/Inspect are offline read-only operations."""
from __future__ import annotations

import argparse
import os
from datetime import datetime
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import release as rel
from release import BUILD, CACHE, ROOT, fixed, leaf, require

SDK = '2022.3.62t20'
EDITOR = Path(os.environ.get('CAR_TUANJIE_EDITOR', f'D:/TuanJie/{SDK}/Editor/Tuanjie.exe'))
WEBGL = EDITOR.parent / 'Data/PlaybackEngines/WebGLSupport'
EM = WEBGL / 'BuildTools/Emscripten/emscripten/cache'
PROJECT = ROOT / 'engine/CarTwinWashC'
SITE = ROOT / 'web/wash-c'
VITE = ROOT / 'web/node_modules/vite/bin/vite.js'
OUTPUTS = (BUILD / 'staging/wash-c/webgpu', BUILD / 'web-wash-c/pv')
RECORD = CACHE / 'completed.json'


def text(path):
    return leaf(path).read_text(encoding='utf-8-sig')


def build_log(path):
    # Windows editor discovery can embed local-codepage bytes in a UTF-8 log.
    # Preserve each byte, including line endings. Source inputs remain strict.
    return leaf(path).read_bytes().decode('utf-8', errors='surrogateescape')


def check_contract(cs, vite, index):
    code = re.sub(r'\s+', '', cs)
    require(re.findall(r'"([^"]*build/staging/[^"]*)"', code) ==
            ['../../../build/staging/wash-c/webgpu'], 'Unexpected engine staging target')
    for token in ('publicstaticvoidBuildPV()', 'Directory.GetParent(Application.dataPath).Name!="CarTwinWashC"',
                  'locationPathName=target', 'GraphicsDeviceType.WebGPU', 'WebGLCompressionFormat.Disabled',
                  'WebGL.nameFilesAsHashes=false', 'WriteAllText(Path.Combine(target,"wash-c.id"),"CarTwinWashC")'):
        require(token in code, f'Missing engine isolation contract: {token}')
    require(re.search(r'PlayerSettings\.productName="[^"]*WashC[^"]*"', code)
            and 'CarTwinCinema' not in code, 'Unexpected product or project')
    vite = re.sub(r'\s+', '', vite).replace('"', "'")
    for key, value in {'outDir': "'../../build/web-wash-c/pv'", 'base': "'/pv/'",
                       'emptyOutDir': 'false'}.items():
        require(re.findall(r'\b' + key + r':([^,}]+)', vite) == [value], f'Unexpected Vite {key}')
    require(not re.search(r'proxy:|:(?:5190|52\d\d)\b|web-cinema', vite), 'Legacy web target or proxy')
    rel.Index(index)


def check_shader(material, shader_meta):
    guid = re.search(r'(?m)^guid:\s*([a-f0-9]{32})\s*$', shader_meta)
    require(guid and re.search(r'm_Shader:\s*\{[^}]*guid:\s*' + guid[1] + r'\b', material),
            'Material shader reference mismatch')


def preflight():
    """Only inspect files. Do not run Node, the editor or a browser."""
    env = rel.cache_env()
    for p in (*OUTPUTS, BUILD / rel.EDITION, RECORD, CACHE / 'logs', CACHE / 'previous',
              PROJECT / 'Library', PROJECT / 'Temp', PROJECT / 'Logs', PROJECT / 'UserSettings',
              SITE / '.test-run', SITE / 'public'):
        fixed(p)
    require(not (PROJECT / 'Temp/UnityLockfile').exists(), 'Wash C project already in use')
    assets = PROJECT / 'Assets'
    check_contract(text(assets / 'Editor/CarBuild.cs'), text(SITE / 'vite.config.js'),
                   leaf(SITE / 'index.html').read_bytes())
    require('m_EditorVersion: ' + SDK in text(PROJECT / 'ProjectSettings/ProjectVersion.txt'),
            'Editor version mismatch')
    node = shutil.which('node.exe')
    require(node, 'Missing local node.exe')
    for path in (Path(node), VITE, EDITOR, WEBGL / 'UnityEditor.WebGL.Extensions.dll',
                 EM / 'sysroot_install.stamp', PROJECT / 'Packages/packages-lock.json'):
        leaf(path)
    urp = 'com.unity.render-pipelines.universal'
    installed = EDITOR.parent / 'Data/Resources/PackageManager/BuiltInPackages' / urp / 'package.json'
    require(json.loads(text(installed))['version'] ==
            json.loads(text(PROJECT / 'Packages/manifest.json'))['dependencies'][urp], 'URP mismatch')
    upm = CACHE / 'upm' if (CACHE / 'upm').exists() else ROOT / '.cache/upm'
    lock = json.loads(text(PROJECT / 'Packages/packages-lock.json'))['dependencies']
    for name, entry in lock.items():
        if entry.get('source') == 'registry':
            require(entry['url'] == 'https://packages.tuanjie.cn', 'Unexpected package registry')
            package = name + '@' + entry['version']
            local = upm / 'packages/packages.tuanjie.cn' / package / 'package.json'
            require(json.loads(text(local))['version'] == entry['version'], 'Cache version: ' + package)
    require(fixed(upm / 'npm/packages.tuanjie.cn').is_dir(), 'Missing local npm cache')
    if (CACHE / 'em').exists():
        leaf(CACHE / 'em/sysroot_install.stamp')
    for path, tokens in (
        (assets / 'Plugins/WebGL/WashC.jslib', ('CarWashC', 'car-washc')),
        (assets / 'Plugins/WebGL/CinemaDirector.jslib', ('car-cinema',)),
        (assets / 'CarRuntime/WashCControlBridge.cs', ('SetWashC', 'CarWashC')),
        (SITE / 'src/App.vue', ('wash-start',)),
        (SITE / 'src/useScene.js', ('SetWashC', 'car-washc')),
        (SITE / 'src/station.js', ('CAR_001', 'initialVehicle', "'work'")),
        (SITE / 'src/renderers.js', ('/pv/manifest.json',)),
    ):
        source = text(path)
        require(all(t in source for t in tokens), 'Unexpected source contract: ' + path.name)
    resources = ['PV/' + k + '.prefab' for k in ('Pickup02', 'Cleaner10', 'Observer07')]
    resources += ['PV/WashMotion.bytes', 'WashCPile.mat', 'WashCSpray.mat',
                  'WashC/Mechanism/GuideCoat.mat']
    resources += ['WashC/Mechanism/Guide' + k + '.bytes' for k in ('Mesh', 'Normal', 'Surface', 'Color')]
    missing = [k for k in resources if not fixed(assets / 'Resources' / k).is_file()]
    require(not missing, 'Missing Wash C resources: ' + ', '.join(missing))
    for name in resources:
        leaf(assets / 'Resources' / name)
    for name in ('WashCPile', 'WashCSpray'):
        shader = leaf(assets / 'Shaders' / (name + '.shader'))
        material = leaf(assets / 'Resources' / (name + '.mat'))
        leaf(material.with_suffix('.mat.meta'))
        check_shader(text(material), text(shader.with_suffix('.shader.meta')))
    for name in ('Mechanism', 'Effects', 'Control', 'Camera'):
        leaf(assets / 'CarRuntime' / ('WashC' + name + '.cs'))
    return node, env


def commands(node, log):
    return ([str(EDITOR), '-batchmode', '-nographics', '-job-worker-count', '1', '-quit',
             '-projectPath', str(PROJECT), '-buildTarget', 'WebGL',
             '-executeMethod', 'CarBuild.BuildPV', '-logFile', str(log)],
            [node, str(VITE), 'build', '--configLoader', 'runner'])


def check_log(content):
    require('[Car] Graphics API: WebGPU' in content and 'Car build Succeeded:' in content
            and not re.search(r'Shader error in|Car build Failed:|error CS\d{4}', content),
            'Missing successful WebGPU build or compilation error, see log')


def prepare(env, tag):
    """Only for an explicit Build. Archive old scratch outputs, never touch a release."""
    for src, name in ((EM, 'em'), (ROOT / '.cache/upm', 'upm')):
        dest = fixed(CACHE / name)
        if not dest.exists():
            working = fixed(CACHE / f'{name}-{tag}')
            shutil.copytree(fixed(src), working)
            working.rename(dest)
    for var in ('TMP', 'BEE_CACHE_DIRECTORY', 'DOTNET_CLI_HOME', 'npm_config_cache'):
        fixed(Path(env[var])).mkdir(parents=True, exist_ok=True)
    for p in (*OUTPUTS, RECORD):
        if p.exists():
            require(p.is_relative_to(ROOT) and fixed(p) == p, 'Unexpected prior output path')
            dst = fixed(CACHE / 'previous' / tag / p.relative_to(ROOT))
            dst.parent.mkdir(parents=True, exist_ok=True)
            p.rename(dst)


def build():
    node, env = preflight()
    env.update(DOTNET_PROCESSOR_COUNT='1', EMCC_CORES='1', BINARYEN_CORES='1')
    tag = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    log = fixed(CACHE / 'logs' / f'webgpu-{tag}.log')
    log.parent.mkdir(parents=True, exist_ok=True)
    # Create-once lock prevents a second build from mixing the two working directories.
    lock = fixed(CACHE / 'building.lock')
    with lock.open('x', encoding='ascii') as out:
        out.write(tag)
    try:
        prepare(env, tag)
        editor, web = commands(node, log)
        print('Wash C build log:', log, flush=True)
        opts = dict(check=True, env=env, creationflags=subprocess.CREATE_NO_WINDOW)
        subprocess.run(editor, cwd=PROJECT, **opts)
        check_log(build_log(log))
        subprocess.run(web, cwd=SITE, **opts)
        meta = rel.candidate()[0]
        with RECORD.open('xb') as stream:
            stream.write(rel.encode(meta))
        return meta
    finally:
        lock.unlink()


def verify():
    require(not fixed(CACHE / 'building.lock').exists(), 'Wash C build in progress')
    meta = rel.candidate()[0]
    require(leaf(RECORD).read_bytes() == rel.encode(meta), 'Web and engine differ from completed build')
    return meta


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('action', nargs='?', default='check', type=str.lower,
                        choices=('check', 'build', 'verify', 'stage', 'select', 'inspect'))
    parser.add_argument('--version')
    args = parser.parse_args(argv)
    action = args.action
    if args.version is not None and action not in ('select', 'inspect'):
        parser.error('--version applies only to select/inspect')
    if action == 'check':
        preflight()
        print('Wash C | source paths, local dependencies and WebGPU interfaces OK | no build executed')
        return
    if action == 'build':
        meta = build()
    elif action == 'verify':
        meta = verify()
    elif action == 'stage':
        meta = rel.stage(verify())
    elif action == 'select':
        meta = rel.select(args.version)
    else:
        meta = rel.read(version=args.version)[0]
    print('Wash C |', action, '|', meta['buildId'], '| WebGPU', len(meta['sha256']),
          '| UI', len(meta['webSha256']))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(f'Wash C stopped: {exc}')
