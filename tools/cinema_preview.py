"""Isolated local cinema preview. No connection to or changes on an installed site."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import shutil
import socket
import sys
import threading
import zipfile
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / 'modeling/SolarTower/Cinema/Release'
WEB = RELEASE / 'Web-CF1F/Prepared.zip'
BUILD_ID = '0a907e23a13d93d4'
MANIFEST = RELEASE / BUILD_ID / 'manifest.json'
ENGINE = ROOT / 'build/cinema' / BUILD_ID
HOST = '127.0.0.1'
FILM = '/pv/index.html?renderer=webgpu&scene=station&tour=0&view=film&quality=cinema&light=gold&present=1'
BASE = f'/unity-webgpu/{BUILD_ID}/'
MANIFEST_SHA256 = '38522a8117c00e394d1ac3d8ed52c7aaf8c302a842742b0a5768365d6bfc09ff'
ZIP_SHA256 = '72afaaffdff10d3c87853f4804aa1580fff5b73e33b6dfb8e9300f7d34b53a24'
WEB_SHA256 = {
    'index.html': 'cf1fbfb0e0ee4c3927583271436378dec0b219b6131e90f678ab3c130efc374d',
    'mark.svg': 'e505b4d61ded1a22e42f47ae000ce6bf132638900ca2d6511accc8c3f719614f',
    'assets/index-CVG2thoM.js': '1763e268409d98ea34cb104231f4a96cac01c004b58f883a1ca8fac828107faa',
    'assets/studio-C3O9iTIl.js': '3bbf83071fed32968bef11d5bf54a069f0461db1678ad93ad457cd85343d0230',
    'assets/index-32kp5sCB.css': '288eb2f6ad490722515ad7616b1f41e540221cf806efdc2c718a85136750f817',
}
ENGINE_SHA256 = {
    'Build/webgpu.loader.js': 'cfc2836909bfc6f6169e549f8217805b3e7b7a9b3d8df3eb142e38e75fdd9000',
    'Build/webgpu.data': '3de8e2daea678230158959704948668fd6820423156d1669c83d63e8eaa082f6',
    'Build/webgpu.framework.js': '10ff0783b928750372c8c29ae7a13a29edb3c6de82c9a61d4ff5da492bfd5e66',
    'Build/webgpu.wasm': '188fc0795964299819b0a20526e7489cea6498346efba70428ea9a76ec0c9fb8',
}
TYPES = {'.wasm': 'application/wasm', '.data': 'application/octet-stream',
         '.js': 'application/javascript', '.html': 'text/html; charset=utf-8',
         '.css': 'text/css', '.svg': 'image/svg+xml', '.json': 'application/json'}
ADAPTER = b'{"mode":"sim","replay":null,"ingestAuth":"disabled"}'
API = frozenset(('/api/adapter', '/api/state', '/api/events'))


def _stamp(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


def _check(condition, name):
    if not condition:
        raise ValueError('Isolated preview integrity check failed: ' + name)


def _fixed(path):
    # All callers supply literal paths, never a requested path.
    _check(path.resolve(strict=True) == path and path.is_file(), path.name)
    return path


def _verified(path, expected):
    content = _fixed(path).read_bytes()
    _check(hashlib.sha256(content).hexdigest() == expected, path.name)
    return content


def verified_assets():
    """Authenticate everything before allocating a port. No large copies or writes."""
    web = {}
    with zipfile.ZipFile(io.BytesIO(_verified(WEB, ZIP_SHA256))) as z:
        _check(sorted(z.namelist()) == sorted(WEB_SHA256), 'web member list')
        for name, digest in WEB_SHA256.items():
            data = z.read(name)
            _check(hashlib.sha256(data).hexdigest() == digest, name)
            web['/pv/' + name] = data
    raw = _verified(MANIFEST, MANIFEST_SHA256)
    meta = json.loads(raw)
    _check(meta.get('buildId') == BUILD_ID and meta.get('api') == 'WebGPU'
           and meta.get('sha256') == ENGINE_SHA256, 'build')
    for key, name in {'loaderUrl': 'loader.js', 'dataUrl': 'data',
                      'frameworkUrl': 'framework.js', 'codeUrl': 'wasm'}.items():
        _check(meta.get(key) == BASE + 'Build/webgpu.' + name, key)
    web['/pv/manifest.json'] = raw
    engine = {}
    for name, digest in ENGINE_SHA256.items():
        path = _fixed(ENGINE / name)
        with path.open('rb') as f:
            stamp = _stamp(os.fstat(f.fileno()))
            _check(hashlib.file_digest(f, 'sha256').hexdigest() == digest, name)
            _check(_stamp(os.fstat(f.fileno())) == stamp, name)
        engine[BASE + name] = path, stamp
    return web, engine


def _fleet():
    # Load only the local simulator class. No application or writable routes.
    spec = importlib.util.spec_from_file_location('_preview_fleet', _fixed(ROOT / 'server/app.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Fleet()


class _Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    timeout = 12
    path_key = None

    def log_message(self, *args):
        pass  # Never print user URLs, headers or data.

    def _head(self, status, mime, length):
        self.close_connection = True
        if self.server.records is not None:
            method = self.command if self.command in ('GET', 'HEAD') else 'OTHER'
            self.server.records.append({'method': method, 'path': self.path_key, 'status': status})
        self.send_response_only(status)
        self.send_header('Connection', 'close')
        self.send_header('Content-Type', mime)
        if length is not None:
            self.send_header('Content-Length', str(length))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy',
                         "default-src 'self' blob: data:; connect-src 'self' blob: data:; "
                         "script-src 'self' blob: 'unsafe-inline' 'unsafe-eval'; "
                         "style-src 'self' 'unsafe-inline'; object-src 'none'; "
                         "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()

    def _bytes(self, data, mime='application/json', status=200):
        self._head(status, mime, len(data))
        if self.command != 'HEAD':
            self.wfile.write(data)

    def send_error(self, code, *args, **kwargs):
        self._bytes(b'{"error":"Read-only preview: request denied"}', status=code)

    def handle_expect_100(self):
        self.send_error(417)
        return False

    def parse_request(self):
        if not super().parse_request():
            return False
        if self.command not in ('GET', 'HEAD'):
            self.send_error(405)
            return False
        if (self.request_version not in ('HTTP/1.0', 'HTTP/1.1')
                or self.requestline.split()[1] != self.path
                or not self.path.startswith('/') or self.path.startswith('//')
                or self.headers.get_all('Transfer-Encoding') or self.headers.get_all('Expect')
                or self.headers.get_all('Content-Length', ['0']) != ['0']):
            self.send_error(400)
            return False
        if (self.client_address[0] != HOST
                or self.headers.get_all('Host') != [self.server.authority]
                or self.headers.get_all('Origin', [self.server.origin]) != [self.server.origin]
                or self.headers.get('Sec-Fetch-Site', 'none') not in ('same-origin', 'none')):
            self.send_error(403)
            return False
        return True

    def do_GET(self):
        s = self.server
        key, _, query = self.path.partition('?')
        if key not in s.web and key not in s.engine and key not in API:
            return self.send_error(404)
        self.path_key = key
        if key in ('/api/state', '/api/events'):
            car = next((v for v in s.fleet.cars if query == 'vehicleId=' + v), None)
            if not query:
                car = 'CAR_001'
            if not car:
                return self.send_error(400)
            if key == '/api/state':
                with s.fleet.changed:
                    body = json.dumps(s.fleet.cars[car]).encode('utf8')
                return self._bytes(body)
            self._head(200, 'text/event-stream', None)
            if self.command == 'GET':
                # Fleet is read-only. Use its exact first event and interruptible
                # heartbeats so live EventSource clients cannot delay shutdown.
                self.wfile.write(next(s.fleet.events(car)).encode('utf8'))
                while not s.stopping.wait(10):
                    self.wfile.write(b': heartbeat\n\n')
            return
        if query and key != '/pv/index.html':
            return self.send_error(400)
        if key == '/api/adapter':
            return self._bytes(ADAPTER)
        mime = TYPES[Path(key).suffix]
        if key in s.web:
            return self._bytes(s.web[key], mime)
        path, stamp = s.engine[key]
        try:
            f = _fixed(path).open('rb')
        except (OSError, ValueError):
            return self.send_error(503)
        with f:
            if _stamp(os.fstat(f.fileno())) != stamp:
                return self.send_error(503)
            self._head(200, mime, stamp[2])
            if self.command == 'GET':
                shutil.copyfileobj(f, self.wfile, length=256 * 1024)

    do_HEAD = do_GET


class _Server(ThreadingHTTPServer):
    allow_reuse_address = False
    allow_reuse_port = False
    daemon_threads = False  # Join workers on server_close.
    request_queue_size = 16

    def __init__(self, web, engine, fleet, log):
        self.web, self.engine, self.fleet, self.records = web, engine, fleet, log
        self.stopping = threading.Event()
        self.lock, self.clients = threading.Lock(), set()
        super().__init__((HOST, 0), _Handler)
        self.authority = f'{HOST}:{self.server_port}'
        self.origin = 'http://' + self.authority

    def server_bind(self):
        # Avoid HTTPServer.server_bind's reverse name lookup.
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        self.socket.bind(self.server_address)
        self.server_address = self.socket.getsockname()
        self.server_name, self.server_port = self.server_address

    def process_request(self, request, address):
        with self.lock:
            self.clients.add(request)
        super().process_request(request, address)

    def shutdown_request(self, request):
        with self.lock:
            self.clients.discard(request)
        super().shutdown_request(request)

    def handle_error(self, request, address):
        if not isinstance(sys.exception(), OSError):
            print('[ISOLATED PREVIEW] Request failed.', file=sys.stderr)

    def disconnect(self):
        self.stopping.set()
        with self.lock:
            for client in self.clients:
                try:
                    client.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass


@contextmanager
def preview(*, log=None):
    """Yield the temporary loopback origin. The caller owns the process lifetime."""
    web, engine = verified_assets()
    fleet = _fleet()
    with _Server(web, engine, fleet, log) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), name='cinema-preview')
        thread.start()
        try:
            print('[ISOLATED PREVIEW] ' + server.origin +
                  ' | web=CF1FBFB0E0EE | engine=' + BUILD_ID +
                  ' | PreviewManifest=' + MANIFEST_SHA256[:12] + ' | local sim, GET/HEAD only', flush=True)
            yield server.origin
        finally:
            server.shutdown()
            server.disconnect()
            thread.join()


def main():
    if len(sys.argv) != 1:
        print('No configuration arguments accepted.', file=sys.stderr)
        return 2
    try:
        with preview() as origin:
            print('独立只读预览，原站点保持不变。请手动打开以下电影链接。')
            print(origin + FILM, flush=True)
            try:
                input('观看期间请保留此窗口。按回车或 Ctrl+C 关闭预览。')
            except (EOFError, KeyboardInterrupt):
                pass
        print('\n预览已关闭。')
        return 0
    except (OSError, ValueError, zipfile.BadZipFile):
        print('预览文件验证失败或临时端口不可用。未修改原站点。', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
