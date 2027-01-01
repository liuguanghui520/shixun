"""Loopback-only GT3 RS console. Fleet state and versioned assets are isolated."""
import argparse
import hmac
from pathlib import Path
import re

from flask import Response, abort, jsonify, request, send_from_directory
from werkzeug.exceptions import BadRequest

if __package__:
    from .app import Fleet, create_app as simulator
    from .telemetry_adapter import TimelineReplay, ingest_telemetry
else:
    from app import Fleet, create_app as simulator
    from telemetry_adapter import TimelineReplay, ingest_telemetry

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'build/web-rs'
GPU = ROOT / 'build/rs'
LOOPBACK_ADDRS = frozenset({'127.0.0.1', '::1', None})


def _has_valid_token(expected):
    if not expected:
        return False
    supplied = request.headers.get('X-Telemetry-Token', '')
    if not supplied:
        auth = request.headers.get('Authorization', '')
        if auth.startswith('Bearer '):
            supplied = auth[7:].strip()
    return bool(supplied) and hmac.compare_digest(supplied, expected)


def create_app(replay_path=None, ingest_token=None, loop_replay=True):
    app = simulator()
    fleet = Fleet()
    replay = TimelineReplay(fleet, replay_path, loop=loop_replay) if replay_path else None
    app.extensions['car_fleet'] = fleet
    app.extensions['car_replay'] = replay

    def check_id(value):
        if not isinstance(value, str) or value not in fleet.cars:
            raise BadRequest('未知模拟车辆')
        return value

    def state():
        vehicle = check_id(request.args.get('vehicleId', 'CAR_001'))
        with fleet.changed:
            data = fleet.cars[vehicle].copy()
        return jsonify(data), {'Cache-Control': 'no-store'}

    def events():
        vehicle = check_id(request.args.get('vehicleId', 'CAR_001'))
        return Response(fleet.events(vehicle), mimetype='text/event-stream',
                        headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

    def command():
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get('field'), str):
            raise BadRequest('请提交 JSON 控制指令')
        vehicle = check_id(data.get('vehicleId'))
        return jsonify(fleet.apply(vehicle, data['field'], data.get('value')))

    def console(asset='index.html'):
        resp = send_from_directory(DIST, asset)
        resp.headers['Cache-Control'] = 'no-cache'
        return resp

    app.view_functions['state'] = state
    app.view_functions['events'] = events
    app.view_functions['command'] = command
    app.view_functions['web'] = console

    @app.post('/api/ingest')
    def ingest():
        if request.remote_addr not in LOOPBACK_ADDRS and not _has_valid_token(ingest_token):
            return jsonify(error='仅允许本机回环或携带有效令牌上报遥测'), 403
        data = request.get_json(silent=True)
        snapshot = ingest_telemetry(fleet, data)
        return jsonify(snapshot), {'Cache-Control': 'no-store'}

    @app.get('/api/adapter')
    def adapter():
        info = {
            'mode': 'replay' if replay is not None else 'sim',
            'replay': replay.status() if replay is not None else None,
            'ingestAuth': 'loopback-or-token' if ingest_token else 'loopback-only',
        }
        return jsonify(info), {'Cache-Control': 'no-store'}

    @app.get('/unity-webgpu/manifest.json')
    def manifest():
        resp = send_from_directory(GPU, 'manifest.json', mimetype='application/json')
        resp.headers['Cache-Control'] = 'no-store'
        return resp

    @app.get('/unity-webgpu/<version>/<path:asset>')
    def files(version, asset):
        if not re.fullmatch('[0-9a-f]{16}', version):
            abort(404)
        types = {'.wasm':'application/wasm', '.data':'application/octet-stream', '.js':'application/javascript'}
        resp = send_from_directory(GPU/version, asset, mimetype=types.get(Path(asset).suffix))
        resp.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
        return resp

    return app


def main():
    parser = argparse.ArgumentParser(description='Run the dedicated GT3 RS console server.')
    parser.add_argument('--port', type=int, default=5190, help='Loopback port to listen on (default: 5190)')
    parser.add_argument('--replay', type=Path, default=None, help='Optional JSON timeline replay file')
    parser.add_argument('--no-loop', action='store_true', help='Stop replay after one pass')
    parser.add_argument('--ingest-token', default=None, help='Optional token allowing non-loopback /api/ingest')
    args = parser.parse_args()
    if args.port in (5188, 5189) or not (1 <= args.port <= 65535):
        parser.error('Port must be in 1..65535 and must not reuse legacy ports 5188/5189')
    app = create_app(replay_path=args.replay, ingest_token=args.ingest_token, loop_replay=not args.no_loop)
    replay = app.extensions.get('car_replay')
    if replay is not None:
        replay.start()
    try:
        app.run(host='127.0.0.1', port=args.port, threaded=True, use_reloader=False)
    finally:
        if replay is not None:
            replay.stop()


if __name__ == '__main__':
    main()
