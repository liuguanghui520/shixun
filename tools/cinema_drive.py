"""Interactive loopback simulator for the verified, isolated cinema player.

Each drive() owns one temporary server and an in-memory Fleet. No configured
application, ingest route, device adapter, persistent command log or upstream.
"""
from __future__ import annotations

import json
import re
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler

from werkzeug.exceptions import BadRequest

if __package__:
    from . import cinema_preview as preview
else:
    import cinema_preview as preview

COMMAND = '/api/command'
JSON_TYPE = re.compile(r'application/json(?:\s*;\s*charset=utf-8)?', re.IGNORECASE)
MAX_COMMAND = 512
HEARTBEAT = 10


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('Duplicate JSON field')
    return result


def _apply(fleet, body):
    """Keep the existing simulator's typed field/range checks and sequence."""
    data = json.loads(body.decode('utf-8'), object_pairs_hook=_unique)
    if not isinstance(data, dict) or data.keys() != {'vehicleId', 'field', 'value'}:
        raise ValueError('Invalid command')
    vehicle, field, value = data['vehicleId'], data['field'], data['value']
    if not isinstance(vehicle, str) or vehicle not in fleet.cars or not isinstance(field, str):
        raise ValueError('Unknown simulated vehicle or control')
    # Fleet.changed is a Condition with an RLock. Check the door interlock
    # and perform the update atomically, including commands from another tab.
    with fleet.changed:
        state = fleet.cars[vehicle]
        if state['source'] != 'sim' or not state['online']:
            raise BadRequest('仅支持在线模拟车辆')
        if field == 'speed' and type(value) is int and value > 0 and (
                state['leftDoor'] or state['rightDoor']):
            raise BadRequest('请先关闭模拟车门')
        if field in ('leftDoor', 'rightDoor'):
            if vehicle == 'CAR_003':
                raise BadRequest('无人巡检车没有车门')
            if value is True and state['speed']:
                raise BadRequest('请先将目标车速调至 0 km/h')
        return fleet.apply(vehicle, field, value)


class _DriveHandler(preview._Handler):
    def _head(self, status, mime, length):
        if self.server.audit is not None:
            method = self.command if self.command in ('GET', 'HEAD', 'POST') else 'OTHER'
            self.server.audit.append({'method': method, 'path': self.path_key, 'status': status})
        super()._head(status, mime, length)

    def send_header(self, keyword, value):
        # For same-origin fetch POST, no-referrer may turn Origin into null.
        # Keep cross-origin referrers suppressed and require the actual Origin.
        if keyword.lower() == 'referrer-policy':
            value = 'same-origin'
        super().send_header(keyword, value)

    def send_error(self, code, *args, **kwargs):
        self._bytes(b'{"error":"Local simulator: request denied"}', status=code)

    def parse_request(self):
        if not self.raw_requestline.startswith(b'POST '):
            return super().parse_request()
        if not BaseHTTPRequestHandler.parse_request(self):
            return False
        if (self.command != 'POST' or self.request_version not in ('HTTP/1.0', 'HTTP/1.1')
                or self.requestline.split()[1] != COMMAND or self.path != COMMAND):
            self.send_error(405)
            return False
        self.path_key = COMMAND
        h = self.headers
        if (self.client_address[0] != preview.HOST
                or h.get_all('Host') != [self.server.authority]
                or h.get_all('Origin') != [self.server.origin]
                or h.get_all('Sec-Fetch-Site', ['same-origin']) != ['same-origin']):
            self.send_error(403)
            return False
        if any(key in h for key in ('Transfer-Encoding', 'Expect', 'Content-Encoding', 'Upgrade')):
            self.send_error(400)
            return False
        types = h.get_all('Content-Type', [])
        if len(types) != 1 or JSON_TYPE.fullmatch(types[0]) is None:
            self.send_error(415)
            return False
        sizes = h.get_all('Content-Length', [])
        if len(sizes) != 1 or not re.fullmatch('[1-9][0-9]{0,8}', sizes[0]):
            self.send_error(400)
            return False
        self.size = int(sizes[0])
        if self.size > MAX_COMMAND:
            self.send_error(413)
            return False
        return True

    def do_POST(self):
        body = self.rfile.read(self.size)
        if len(body) != self.size:
            return self.send_error(400)
        try:
            snapshot = _apply(self.server.fleet, body)
        except BadRequest as exc:
            return self._bytes(json.dumps({'error': exc.description}).encode(), status=400)
        except ValueError:
            return self.send_error(400)
        self._bytes(json.dumps(snapshot).encode())

    def do_GET(self):
        path, _, query = self.path.partition('?')
        if path != '/api/events':
            return super().do_GET()
        self.path_key = path
        server = self.server
        fleet = server.fleet
        vehicle = next((v for v in fleet.cars if query == 'vehicleId=' + v), None) if query else 'CAR_001'
        if not vehicle:
            return self.send_error(400)
        self._head(200, 'text/event-stream', None)
        seq = -1
        # Each subscriber owns its cursor. A read, tab switch or reconnect
        # never sends a command. Include shutdown in the wait predicate.
        while True:
            with fleet.changed:
                fresh = fleet.changed.wait_for(
                    lambda: server.stopping.is_set() or fleet.cars[vehicle]['seq'] != seq,
                    timeout=HEARTBEAT)
                if server.stopping.is_set():
                    return
                if fresh:
                    snapshot = fleet.cars[vehicle].copy()
                    seq = snapshot['seq']
            payload = f'id: {seq}\ndata: {json.dumps(snapshot)}\n\n' if fresh else ': heartbeat\n\n'
            self.wfile.write(payload.encode())


class _DriveServer(preview._Server):
    def __init__(self, web, engine, fleet, log):
        super().__init__(web, engine, fleet, None)
        self.audit = log
        self.RequestHandlerClass = _DriveHandler

    def disconnect(self):
        super().disconnect()
        with self.fleet.changed:
            self.fleet.changed.notify_all()


@contextmanager
def drive(*, log=None):
    """Yield a verified temporary http://127.0.0.1:<port> for one local session."""
    web, engine = preview.verified_assets()
    with _DriveServer(web, engine, preview._fleet(), log) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), name='cinema-drive')
        thread.start()
        try:
            yield server.origin
        finally:
            server.shutdown()
            server.disconnect()
            thread.join()
