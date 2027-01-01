"""In-process 5204 route, adapter and launcher checks. No socket is opened."""
import json
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from server import cinema
from tools import open_cinema as launch

BUILD = 'bcde0123456789af'
STATE = '/api/state?vehicleId=CAR_002'
CMD = dict(vehicleId='CAR_002', field='speed', value=9)
SAMPLE = dict(vehicleId='CAR_002', source='sim', speed=13)


class Console(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        cache = ROOT/'.cache/cinema'
        cache.mkdir(exist_ok=True, parents=True)
        self.scratch = Path(self.stack.enter_context(tempfile.TemporaryDirectory(dir=cache)))
        self.ui = self.scratch/'build/web-cinema/pv'
        self.ui.mkdir(parents=True)
        (self.ui/'index.html').write_text('sample', encoding='utf8')
        self.engine = self.scratch/'build/cinema'
        self.stack.enter_context(patch.object(cinema, 'DIST', self.ui))
        self.stack.enter_context(patch.object(cinema, 'GPU', self.engine))
        self.stack.enter_context(patch.object(launch, 'ROOT', self.scratch))
        self.socket = self.stack.enter_context(patch.object(launch, 'HTTPConnection'))
        self.ready = self.stack.enter_context(patch.object(launch, 'ready'))
        self.proc = self.stack.enter_context(patch.object(launch.subprocess, 'Popen',
                                                        side_effect=AssertionError('Unexpected launch')))
        self.info = dict(buildId=BUILD, api='WebGPU')
        for k, suffix in [('loader','loader.js'),('framework','framework.js'),('data','data'),('code','wasm')]:
            rel = 'Build/webgpu.'+suffix
            self.info[k+'Url'] = '/unity-webgpu/'+BUILD+'/'+rel
            f = self.engine/BUILD/rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b'fixture')
        self.info['streamingAssetsUrl'] = '/unity-webgpu/'+BUILD+'/StreamingAssets'
        self.manifest = self.ui/'manifest.json'
        self.manifest.write_text(json.dumps(self.info),encoding='utf8')

    def test_readonly_assets(self):
        ui = cinema.create_app().test_client()
        self.assertEqual(ui.get('/?view=film&filmTime=7').location, '/pv/index.html?view=film&filmTime=7')
        with ui.get('/pv/index.html') as r:
            self.assertEqual(r.data,b'sample')
            self.assertEqual(r.headers['Cross-Origin-Resource-Policy'],'same-origin')
            self.assertIn("connect-src 'self'", r.headers['Content-Security-Policy'])
        for endpoint in ['/pv/manifest.json','/unity-webgpu/manifest.json']:
            with ui.get(endpoint) as r:
                self.assertEqual(r.json,self.info)
                self.assertEqual(r.headers['Cache-Control'],'no-store')
        with ui.get(self.info['codeUrl']) as r:
            self.assertEqual(r.data,b'fixture')
            self.assertEqual(r.mimetype,'application/wasm')
            self.assertIn('immutable',r.headers['Cache-Control'])
        for path in ['/unity/Build/webgl.wasm','/unity-webgpu/foo/Build/x.js','/pv/../index.html','/other']:
            self.assertEqual(ui.get(path).status_code,404)
        for path in [STATE,'/pv/manifest.json',self.info['loaderUrl']]:
            self.assertEqual(ui.get(path,environ_overrides={'REMOTE_ADDR':'192.0.2.6'}).status_code,403)

    def test_fleet_isolation_and_no_default_input(self):
        one,other=cinema.create_app().test_client(),cinema.create_app().test_client()
        self.assertEqual(one.get('/api/adapter').json,dict(mode='sim',replay=None,ingestAuth='disabled'))
        self.assertEqual(one.post('/api/ingest',json=SAMPLE).status_code,403)
        self.assertEqual(one.post('/api/command',json=CMD).json['speed'],9)
        self.assertEqual(one.get(STATE).json['source'],'sim')
        self.assertEqual(other.get(STATE).json['speed'],0)

    def test_opt_in_token_is_local_and_external_state_is_readonly(self):
        client=cinema.create_app(ingest_token='test-only').test_client()
        self.assertEqual(client.get('/api/adapter').json['mode'],'ingest')
        for i in range(1,4):
            self.assertEqual(client.get('/api/state?vehicleId=CAR_00'+str(i)).json['source'],'device')
        self.assertEqual(client.post('/api/command',json=CMD).status_code,403)
        for headers in [{}, {'X-Telemetry-Token':'bad'}, {'X-Telemetry-Token':'é'}]:
            self.assertEqual(client.post('/api/ingest',json=SAMPLE,headers=headers).status_code,403)
        for headers in [{'X-Telemetry-Token':'test-only'}, {'Authorization':'Bearer test-only'}]:
            self.assertEqual(client.post('/api/ingest',json=SAMPLE,headers=headers,
                                         environ_overrides={'REMOTE_ADDR':'192.0.2.6'}).status_code,403)
            with client.post('/api/ingest',json=SAMPLE,headers=headers) as r:
                self.assertEqual(r.json['source'],'device')
                self.assertEqual(r.json['speed'],13)
        self.assertEqual(client.post('/api/command',json=CMD).status_code,403)

    def test_passive_replay_and_no_mixing(self):
        path=self.scratch/'timeline.json'
        path.write_text(json.dumps([dict(at=0,**CMD)]),encoding='utf8')
        with self.assertRaises(ValueError):
            cinema.create_app(path,'token')
        with self.assertRaises(ValueError):
            cinema.create_app('//remote.invalid/share/timeline.json')
        app=cinema.create_app(path, None, False)
        client=app.test_client()
        self.assertEqual(client.get('/api/adapter').json['mode'],'replay')
        self.assertEqual(client.get(STATE).json['source'],'replay')
        self.assertEqual(client.post('/api/ingest',json=SAMPLE).status_code,403)
        self.assertEqual(client.post('/api/command',json=CMD).status_code,403)
        app.extensions['car_replay'].step_until(0)
        self.assertEqual(client.get(STATE).json['source'],'replay')
        self.assertEqual(client.get(STATE).json['speed'],9)

    def test_launcher_exact_entry_and_decimal_cues(self):
        self.assertEqual(launch.landing_url(),'http://127.0.0.1:5204/pv/index.html?renderer=webgpu&scene=station&tour=0&view=film&quality=cinema&light=gold&present=1')
        for t,out in [(0,'0'),(-0.,'0'),(40,'40'),(26.125,'26.125'),(.000001,'0.000001')]:
            self.assertEqual(launch.landing_url(t),launch.URL+'&filmTime='+out)
        for t in [float('nan'),float('inf'),-1,40.1]:
            with self.assertRaises(ValueError):
                launch.landing_url(t)

    def test_reuse_matching_simulator_only(self):
        self.ready.return_value=True
        reply=self.socket.return_value.getresponse.return_value.__enter__.return_value
        reply.status=200
        reply.read.return_value=b'{"mode":"sim","ingestAuth":"disabled"}'
        launch.ensure_server()
        self.ready.assert_called_once_with(5204,'/pv/manifest.json',BUILD)
        self.socket.assert_called_once_with('127.0.0.1',5204,timeout=4)
        self.socket.return_value.request.assert_called_once_with('GET','/api/adapter')
        self.socket.return_value.close.assert_called_once()
        for reply.read.return_value in [b'{"mode":"replay"}',b'{"mode":"ingest"}',b'{"mode":"sim"}',b'']:
            with self.assertRaises(SystemExit):
                launch.ensure_server()
        self.ready.side_effect=SystemExit('port occupied')
        with self.assertRaisesRegex(SystemExit,'occupied'):
            launch.ensure_server()
        self.proc.assert_not_called()

    def test_missing_or_foreign_package_is_never_started(self):
        for key,value in [('buildId','bad'),('api','WebGL'),('codeUrl','https://example.invalid/foreign.wasm'),
                          ('dataUrl','/unity-webgpu/'+BUILD+'/../x.data'),
                          ('loaderUrl','/unity-webgpu/'+BUILD+'/missing.js')]:
            self.manifest.write_text(json.dumps({**self.info,key:value}),encoding='utf8')
            with self.assertRaises(SystemExit):
                launch.ensure_server()
        self.ready.assert_not_called()
        self.socket.assert_not_called()
        self.proc.assert_not_called()


if __name__ == '__main__':
    unittest.main()
