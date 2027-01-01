"""Dedicated 127.0.0.1:5204 simulator for the single-tower film and console."""
import argparse
from pathlib import Path
import re
from urllib.parse import urlencode

from flask import abort, jsonify, redirect, request, send_from_directory

if __package__:
    from . import rs
else:
    import rs

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'build/web-cinema/pv'
GPU = ROOT / 'build/cinema'
PORT = 5204


def create_app(replay_path=None, ingest_token=None, loop_replay=True):
    # Every rs.create_app constructs its own Fleet. Only replace our Flask
    # instance's filesystem routes, never the RS globals or the RS process.
    if replay_path and ingest_token:
        raise ValueError('Replay and token-authenticated input are mutually exclusive.')
    if replay_path and str(replay_path).replace('/', '\\').startswith('\\\\'):
        raise ValueError('Use a local replay file.')
    app = rs.create_app(replay_path, ingest_token, loop_replay)
    fleet = app.extensions['car_fleet']
    replay = app.extensions['car_replay']
    if replay is not None or ingest_token:
        # Both adapters update values without stamping provenance. Set it
        # once for all three cars, including before the first external sample.
        for car in fleet.cars.values():
            car['source'] = 'replay' if replay is not None else 'device'

    def adapter():
        return jsonify(
            mode='ingest' if ingest_token else 'replay' if replay is not None else 'sim',
            replay=replay.status() if replay is not None else None,
            ingestAuth='loopback-token' if ingest_token else 'disabled',
        ), {'Cache-Control': 'no-store'}

    app.view_functions['adapter'] = adapter

    @app.before_request
    def isolated():
        if request.remote_addr != '127.0.0.1':
            abort(403)
        if request.endpoint == 'unity':
            # The legacy route serves an unrelated WebGL player on disk.
            abort(404)
        if request.endpoint == 'ingest':
            try:
                valid = rs._has_valid_token(ingest_token)
            except (TypeError, UnicodeError):
                valid = False
            if not valid:
                return jsonify(error='未启用遥测输入或令牌无效'), 403
        if request.endpoint == 'command' and (replay is not None or ingest_token):
            return jsonify(error='外部数据及回放模式不可写入'), 403

    @app.after_request
    def local_only(response):
        response.headers['Cross-Origin-Resource-Policy'] = 'same-origin'
        response.headers['Content-Security-Policy'] = (
            "connect-src 'self' blob: data:; object-src 'none'; base-uri 'self'; frame-ancestors 'self'"
        )
        return response

    def console(asset=''):
        if asset in ('', 'index.html', 'pv', 'pv/'):
            query = urlencode(list(request.args.items(multi=True)))
            return redirect('/pv/index.html' + ('?' + query if query else ''))
        if not asset.startswith('pv/'):
            abort(404)
        response = send_from_directory(DIST, asset[3:])
        response.headers['Cache-Control'] = 'no-cache'
        return response

    def manifest():
        response = send_from_directory(DIST, 'manifest.json', mimetype='application/json')
        response.headers['Cache-Control'] = 'no-store'
        return response

    def files(version, asset):
        if not re.fullmatch('[0-9a-f]{16}', version):
            abort(404)
        types = {'.wasm': 'application/wasm', '.data': 'application/octet-stream',
                 '.js': 'application/javascript'}
        response = send_from_directory(GPU / version, asset, mimetype=types.get(Path(asset).suffix))
        response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
        return response

    app.view_functions.update(web=console, manifest=manifest, files=files)
    app.add_url_rule('/pv/manifest.json', 'pv_manifest', manifest)
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=PORT, choices=[PORT])
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--replay', type=Path, help='Optional local timeline file')
    source.add_argument('--ingest-token', help='Opt in to token-authenticated loopback input')
    parser.add_argument('--no-loop', action='store_true')
    args = parser.parse_args()
    if args.replay and (args.replay.drive.startswith('\\\\') or str(args.replay).startswith('\\\\')):
        parser.error('Use a local replay file.')
    app = create_app(args.replay, args.ingest_token, not args.no_loop)
    replay = app.extensions['car_replay']
    if replay:
        replay.start()
    try:
        app.run(host='127.0.0.1', port=args.port, threaded=True, use_reloader=False)
    finally:
        if replay:
            replay.stop()


if __name__ == '__main__':
    main()
