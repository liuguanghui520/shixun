"""Tiny inert fixtures only. No compilation, staging, activation, sockets or external processes."""
from __future__ import annotations

import io
import json
from pathlib import Path
import stat
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch


def offline(event, args):
    if event in ('socket.__new__', 'socket.connect', 'socket.bind', 'socket.getaddrinfo',
                 'subprocess.Popen', 'os.system', 'os.startfile'):
        raise AssertionError('Not an offline operation: ' + event)


if __name__ == '__main__':
    sys.addaudithook(offline)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import delivery
import release as rel
import run

HOST = '127.0.0.1:48667'
ORIGIN = 'http://' + HOST
INDEX = (b'<meta name="car-edition" content="wash-c"><link rel="icon" href="/pv/mark.svg">'
         b'<script type="module" src="/pv/assets/main.js"></script>')
BRIDGE = b'car-cinema car-washc gpu["requestAdapter"](opts)'
JS = b'wash-start SetWashC car-washc /pv/manifest.json'


def put(folder, name, data):
    dst = folder / name
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)
    return dst


def fixture(base):
    """Synthetic disk map, not a runnable web build."""
    engine, web = base / 'staging/wash-c/webgpu', base / 'web-wash-c/pv'
    for key, blob in {'wash-c.id': b'CarTwinWashC', 'StreamingAssets/fixture.bytes': b'stream',
                      'Build/webgpu.wasm': b'\0asm\1\0\0\0', 'Build/webgpu.framework.js': BRIDGE,
                      'Build/webgpu.data': b'sample', 'Build/webgpu.loader.js': b'loader'}.items():
        put(engine, key, blob)
    for key, blob in {'index.html': INDEX, 'assets/main.js': JS,
                      'mark.svg': b'svg', 'layout.png': b'png'}.items():
        put(web, key, blob)
    return engine, web


def version_fixture(base, suffix=b''):
    # Construct an expected disk layout directly. Never call the stage or select operations.
    engine, web = fixture(base)
    put(web, 'assets/main.js', JS + suffix)
    meta, ui, disk, framework = rel.candidate(base)
    version = meta['buildId']
    target = base / 'wash-c' / version
    for key, (path, _) in disk.items():
        put(target, key, framework if key == rel.URLS['frameworkUrl'] else path.read_bytes())
    for key, data in ui.items():
        put(target / 'pv', key, data)
    put(target, 'wash-c.id', b'CarTwinWashC')
    put(target, 'manifest.json', rel.encode(meta))
    return version


class MockClient:
    """Exercise the real request parser using two BytesIO buffers, never a server socket."""
    def __init__(self, web, engine, fleet):
        self.s = SimpleNamespace(authority=HOST, origin=ORIGIN, audit=None, records=None,
                                 web=web, engine=engine, fleet=fleet, stopping=threading.Event())

    def request(self, path, method='GET', body=b'', origin=ORIGIN, host=HOST):
        stop = self.s.stopping
        stop.clear()

        class Sink(io.BytesIO):
            def write(self, data):
                if data.startswith(b'id:'):
                    stop.set()  # Read just the first live event, without waiting for a heartbeat.
                return super().write(data)

        headers = f'{method} {path} HTTP/1.1\r\nHost: {host}\r\nOrigin: {origin}\r\n'
        if body:
            headers += f'Content-Type: application/json\r\nContent-Length: {len(body)}\r\n'
        handler = object.__new__(run.Handler)
        handler.server = self.s
        handler.client_address = ('127.0.0.1', 10000)
        handler.rfile = io.BytesIO((headers + '\r\n').encode() + body)
        handler.wfile = Sink()
        handler.handle_one_request()
        head, payload = handler.wfile.getvalue().split(b'\r\n\r\n', 1)
        return int(head.split()[1]), payload, head

    def command(self, field, value, car='CAR_001', **kwargs):
        return self.request('/api/command', 'POST', rel.encode(dict(vehicleId=car, field=field, value=value)),
                            **kwargs)[0]


class Offline(unittest.TestCase):
    def setUp(self):
        scratch = rel.fixed(rel.ROOT / '.cache/driveD/03/tmp')
        scratch.mkdir(parents=True, exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=scratch, prefix='fixture-')
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        for owner, func in ((rel, 'stage'), (rel, 'select'), (delivery, 'build'),
                            (run.preview, 'verified_assets'), (run, '_DriveServer'), (run, 'launch')):
            guard = patch.object(owner, func, side_effect=AssertionError('Unexpected ' + func))
            guard.start()
            self.addCleanup(guard.stop)

    def test_source_guards(self):
        cs = delivery.text(delivery.PROJECT / 'Assets/Editor/CarBuild.cs')
        vite = delivery.text(delivery.SITE / 'vite.config.js')
        active = delivery.leaf(delivery.SITE / 'index.html').read_bytes()
        delivery.check_contract(cs, vite, active)
        for a, b, c in [(cs.replace('wash-c/webgpu', 'cinema/webgpu'), vite, active),
                        (cs.replace('CarTwinWashC', 'CarTwinCinema'), vite, active),
                        (cs, vite.replace('web-wash-c', 'web-cinema'), active),
                        (cs, vite + " proxy:'http://localhost:5204'", active),
                        (cs, vite, active.replace(b'wash-c', b'cinema'))]:
            with self.assertRaises(ValueError):
                delivery.check_contract(a, b, c)

    def test_shader_reference(self):
        guid = 'a' * 32
        mat = 'm_Shader: {fileID: 4800000, guid: ' + guid + ', type: 3}'
        delivery.check_shader(mat, 'guid: ' + guid)
        with self.assertRaises(ValueError):
            delivery.check_shader(mat, 'guid: ' + 'b' * 32)

    def test_plan_and_log(self):
        editor, web = delivery.commands('node.exe', self.base / 'sample.log')
        self.assertEqual(editor[editor.index('-projectPath') + 1], str(delivery.PROJECT))
        self.assertEqual(editor[editor.index('-executeMethod') + 1], 'CarBuild.BuildPV')
        self.assertEqual(web[1:3], [str(delivery.VITE), 'build'])
        env = rel.cache_env()
        for key in ('TMP', 'TEMP', 'TMPDIR', 'UPM_CACHE_ROOT', 'EM_CACHE', 'BEE_CACHE_DIRECTORY',
                    'DOTNET_CLI_HOME', 'npm_config_cache'):
            self.assertTrue(Path(env[key]).is_relative_to(rel.CACHE))
        good = '[Car] Graphics API: WebGPU\nCar build Succeeded: 1B'
        delivery.check_log(good)
        for bad in (good.replace('WebGPU', 'WebGL'), '', good + ' Shader error in X', good + ' error CS0001'):
            with self.assertRaises(ValueError):
                delivery.check_log(bad)

    def test_entry_and_gpu(self):
        args = run.edge_args('msedge.exe', self.base, ORIGIN)
        self.assertEqual(args[-1], '--app=' + ORIGIN +
                         '/pv/index.html?renderer=webgpu&scene=station&tour=0&view=drive&quality=cinema&light=gold')
        self.assertIn('--force-high-performance-gpu', args)
        self.assertIn('--use-webgpu-power-preference=default-high-performance', args)
        for blocked in ('http://localhost:1234', ORIGIN + '/', 'http://127.0.0.1:5190',
                        'http://127.0.0.1:5204', 'http://127.0.0.1:65536', 'https://example.invalid'):
            with self.assertRaises(ValueError):
                run.landing_url(blocked)
        engine, _ = fixture(self.base)
        before = (engine / rel.URLS['frameworkUrl']).read_bytes()
        patch_bytes = rel.candidate(self.base)[3]
        self.assertEqual(patch_bytes.count(b'powerPreference:"high-performance"'), 1)
        self.assertEqual(rel.prefer_discrete(patch_bytes), patch_bytes)
        self.assertEqual((engine / rel.URLS['frameworkUrl']).read_bytes(), before)

    def profile_fixture(self):
        cache = self.base / '.cache/washC/delivery'
        self.enterContext(patch.object(run, 'WORKSPACE', self.base))
        self.enterContext(patch.object(rel, 'ROOT', self.base))
        self.enterContext(patch.object(rel, 'CACHE', cache))
        return cache, self.base / 'output/DriveD/Downloads'

    def test_private_download_preferences(self):
        cache, downloads = self.profile_fixture()
        old = put(cache / 'edge', 'drive-old/Default/Preferences', b'old')
        saved = put(downloads, 'saved.png', b'saved')
        prefs = {key: {'default_directory': str(downloads)} for key in ('download', 'savefile')}
        with patch.object(Path, 'open', autospec=True, side_effect=Path.open) as files:
            first, second = run.new_profile(), run.new_profile()
        self.assertNotEqual(first, second)
        self.assertEqual([c.args for c in files.call_args_list],
                         [(p / 'Default/Preferences', 'x') for p in (first, second)])
        for profile in (first, second):
            self.assertEqual(profile.parent, cache / 'edge')
            args = run.edge_args('msedge.exe', profile, ORIGIN)
            self.assertIn(f'--user-data-dir={profile}', args)
            self.assertIn('--profile-directory=Default', args)
            self.assertIn(f'--disk-cache-dir={profile / "cache"}', args)
            path = profile / 'Default/Preferences'
            self.assertEqual(json.loads(path.read_bytes()), prefs)
            self.assertEqual(path.stat().st_nlink, 1)
        self.assertEqual(old.read_bytes(), b'old')
        self.assertEqual(saved.read_bytes(), b'saved')

    def test_refuse_reused_or_escaped_profile(self):
        cache, _ = self.profile_fixture()
        old = put(cache / 'edge', 'drive-old/Default/Preferences', b'old')
        for folder in (old.parent.parent, self.base / 'elsewhere'):
            with self.subTest(folder=folder), patch.object(tempfile, 'mkdtemp', return_value=str(folder)), \
                    self.assertRaises(ValueError):
                run.new_profile()
        self.assertEqual(old.read_bytes(), b'old')
        self.assertFalse((self.base / 'elsewhere').exists())
        for folder in (Path('E:/wrong'), self.base.parent / 'outside', self.base / 'output/../outside'):
            with self.subTest(folder=folder), self.assertRaises(ValueError):
                run.drive_dir(folder)

    def test_download_path_rejects_links_and_files(self):
        cache, downloads = self.profile_fixture()
        real = Path.lstat
        for folder in (cache, cache / 'edge', cache / 'tmp', self.base / 'output', downloads.parent, downloads):
            folder.mkdir(parents=True, exist_ok=True)

            def lstat(path):
                if path == folder:
                    return SimpleNamespace(st_mode=stat.S_IFDIR,
                                           st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
                return real(path)

            with self.subTest(folder=folder), patch.object(Path, 'lstat', lstat), self.assertRaises(ValueError):
                run.new_profile()
        downloads.rmdir()
        blocker = put(downloads.parent, downloads.name, b'keep')
        with self.assertRaises(ValueError):
            run.new_profile()
        self.assertEqual(blocker.read_bytes(), b'keep')
        self.assertFalse(any(cache.rglob('Preferences')))

    def test_reject_wrong_candidates(self):
        engine, web = fixture(self.base)
        for root, key, data in (
            (engine, 'wash-c.id', b'Cinema'), (engine, rel.URLS['codeUrl'], b'compressed'),
            (engine, rel.URLS['frameworkUrl'], BRIDGE.replace(b'car-washc', b'car-other')),
            (engine, rel.URLS['frameworkUrl'], BRIDGE * 2), (web, 'index.html', INDEX * 2),
            (web, 'index.html', INDEX.replace(b'/pv/', b'/wrong/')),
            (web, 'assets/main.js', JS + b' http://127.0.0.1:5204'),
            (web, 'assets/main.js', b'cinema'), (web, 'manifest.json', b'{}')):
            path = root / key
            old = path.read_bytes() if path.exists() else None
            put(root, key, data)
            with self.assertRaises(ValueError):
                rel.candidate(self.base)
            if old:
                path.write_bytes(old)
            else:
                path.unlink()
        (engine / rel.URLS['dataUrl']).unlink()
        with self.assertRaises(OSError):
            rel.candidate(self.base)

    def test_drive_shortcut_and_matching_bridge(self):
        shortcut = (rel.ROOT / 'Start-DriveE-RTX.cmd').read_text(encoding='ascii')
        self.assertIn('if not "%~1"=="" exit /b 2', shortcut)
        self.assertIn(r'tools\wash_c\drive_e_manual.py', shortcut)
        self.assertNotIn('%*', shortcut)
        self.assertIn('pythonw.exe', shortcut)
        version = version_fixture(self.base)
        meta, web, disk = rel.read(self.base, version)
        with self.assertRaises(ValueError):
            run.check_drive_release(meta, web, disk)
        web['/pv/assets/main.js'] += b' SetDriveD car-drive-d drive-console'
        with self.assertRaises(ValueError):
            run.check_drive_release(meta, web, disk)
        fw = put(self.base, 'bridge.js', b'car-drive-d')
        disk[meta['frameworkUrl']] = (fw, rel.stamp(fw))
        run.check_drive_release(meta, web, disk)

    def test_version_isolation(self):
        a = version_fixture(self.base)
        b = version_fixture(self.base, b' new-ui')
        self.assertNotEqual(a, b)
        home = self.base / 'wash-c'
        put(home, 'active.txt', a.encode())
        meta, web, engine = rel.read(self.base)
        self.assertEqual(meta['buildId'], a)
        self.assertTrue(all(k.startswith('/unity-webgpu/' + a + '/') for k in engine))
        self.assertEqual(json.loads(web['/pv/manifest.json']), meta)
        self.assertEqual(rel.read(self.base, b)[0]['buildId'], b)
        self.assertEqual((home / 'active.txt').read_text(), a)
        for bad in ('../cinema', '', '0123456789abcdef/path'):
            with self.assertRaises(ValueError):
                rel.read(self.base, bad)
        (home / a / 'pv/assets/main.js').write_bytes(JS + b' new-ui')
        with self.assertRaises(ValueError):
            rel.read(self.base)
        put(home / b, 'manifest.json', b'{}')
        with self.assertRaises(ValueError):
            rel.read(self.base, b)

    def test_build_receipt(self):
        fixture(self.base)
        receipt = put(self.base, 'completed.json', rel.encode(rel.candidate(self.base)[0]))
        with patch.object(delivery, 'RECORD', receipt), patch.object(delivery, 'CACHE', self.base), \
                patch.object(rel, 'candidate', wraps=lambda: rel.inspect(
                    self.base / 'staging/wash-c/webgpu', self.base / 'web-wash-c/pv', staged=True)):
            delivery.verify()
            put(self.base, 'web-wash-c/pv/assets/main.js', JS + b' replacement')
            with self.assertRaises(ValueError):
                delivery.verify()

    def test_verified_assets_only(self):
        version = version_fixture(self.base)
        meta, web, disk = rel.read(self.base, version)
        client = MockClient(web, disk, run.preview._fleet())
        self.assertEqual(client.request(run.LANDING)[1], INDEX)
        self.assertEqual(client.request('/pv/manifest.json')[1], rel.encode(meta))
        self.assertIn(b'application/wasm', client.request(meta['codeUrl'])[2])
        self.assertIn(b'image/png', client.request('/pv/layout.png')[2])
        self.assertEqual(client.request(meta['streamingAssetsUrl'] + '/fixture.bytes')[1], b'stream')
        self.assertEqual(client.request(meta['dataUrl'], 'HEAD')[:2], (200, b''))
        for path in ('/api/ingest', '/pv/../active.txt', '/unity-webgpu/old/Build/webgpu.data',
                     '/unity/Build/webgl.wasm', '/wash-c.id'):
            self.assertEqual(client.request(path)[0], 404)
        disk[meta['dataUrl']][0].write_bytes(b'altered data')
        self.assertEqual(client.request(meta['dataUrl'])[0], 503)

    def test_simulator_commands_and_sse(self):
        c = MockClient({}, {}, run.preview._fleet())
        state = '/api/state?vehicleId=CAR_001'
        self.assertEqual(json.loads(c.request('/api/adapter')[1])['mode'], 'sim')
        first = json.loads(c.request(state)[1])
        self.assertEqual((first['speed'], first['engine'], first['leftDoor'], first['rightDoor']),
                         (0, True, False, False))
        self.assertEqual(c.command('speed', 8), 200)
        self.assertEqual(c.command('leftDoor', True), 400)
        now = json.loads(c.request(state)[1])
        self.assertGreater(now['seq'], first['seq'])
        self.assertEqual(now['speed'], 8)
        for _ in range(2):
            event = c.request('/api/events?vehicleId=CAR_001')[1]
            self.assertEqual(json.loads(event.split(b'data: ')[1]), now)
        self.assertEqual(c.request('/api/events', 'HEAD')[:2], (200, b''))
        self.assertEqual(c.command('engine', False), 200)
        self.assertEqual(json.loads(c.request(state)[1])['speed'], 0)
        self.assertEqual(c.command('speed', 1), 400)
        self.assertEqual(c.command('engine', True), 200)
        self.assertEqual(c.command('rightDoor', True), 200)
        self.assertEqual(c.command('speed', 1), 400)

    def test_request_boundaries(self):
        c = MockClient({}, {}, run.preview._fleet())
        self.assertEqual(c.command('speed', 5, origin='null'), 403)
        self.assertEqual(c.command('speed', 5, host='127.0.0.1:5204'), 403)
        self.assertEqual(c.command('leftDoor', True, 'CAR_003'), 400)
        for key, value in [('speed', 121), ('speed', True), ('speed', -1),
                           ('start', True), ('wash', True), ('source', 'real')]:
            self.assertEqual(c.command(key, value), 400)
        self.assertEqual(c.request('/api/command', 'POST', b'{' * 513)[0], 413)
        self.assertEqual(c.request('/api/command', 'POST', b'{"field":"x","field":"y"}')[0], 400)
        self.assertEqual(c.request('/api/ingest', 'POST', b'{}')[0], 405)
        self.assertEqual(c.s.fleet.cars['CAR_001']['speed'], 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
