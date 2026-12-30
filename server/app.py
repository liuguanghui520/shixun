"""Car's loopback-only simulator. No device, MQTT or cloud credentials are used."""
import json
from pathlib import Path
from threading import Condition
from time import time_ns

from flask import Flask, Response, jsonify, request, send_from_directory
from werkzeug.exceptions import BadRequest

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'web' / 'dist'
WEBGL = ROOT / 'build' / 'webgl'
BOOL_FIELDS = {'headlight', 'leftDoor', 'rightDoor', 'engine', 'night'}
VIEWS = ('orbit', 'front', 'side', 'rear')


class Fleet:
    def __init__(self):
        self.changed = Condition()
        self.seq = time_ns() // 1_000_000
        self.cars = {}
        for i, battery in enumerate((86, 72, 94), 1):
            key = f'CAR_{i:03d}'
            self.cars[key] = dict(vehicleId=key, speed=0, battery=battery,
                                  temperature=23 + i, headlight=True, leftDoor=False,
                                  rightDoor=False, engine=True, view='orbit', night=False,
                                  online=True, source='sim', seq=self.seq)

    def apply(self, vehicle, field, value):
        valid = ((field in BOOL_FIELDS and type(value) is bool)
                 or (field == 'speed' and type(value) is int and 0 <= value <= 120)
                 or (field == 'view' and value in VIEWS))
        if not valid:
            raise BadRequest('无效字段或取值')
        with self.changed:
            car = self.cars[vehicle]
            if field == 'speed' and value > 0 and not car['engine']:
                raise BadRequest('请先启动模拟车辆')
            if field == 'engine' and not value:
                car['speed'] = 0
            self.seq += 1
            car.update({field: value, 'seq': self.seq})
            result = car.copy()
            self.changed.notify_all()
            return result

    def events(self, vehicle):
        seq = -1
        while True:
            with self.changed:
                fresh = self.changed.wait_for(
                    lambda: self.cars[vehicle]['seq'] != seq, timeout=10)
                data = self.cars[vehicle].copy()
            # Never hold the lock while the browser receives or renders a frame.
            if fresh:
                seq = data['seq']
                yield f"id: {seq}\ndata: {json.dumps(data)}\n\n"
            else:
                yield ': heartbeat\n\n'


def create_app():
    app = Flask(__name__, static_folder=None)
    app.config['MAX_CONTENT_LENGTH'] = 4096
    fleet = Fleet()

    def check_id(value):
        if not isinstance(value, str) or value not in fleet.cars:
            raise BadRequest('未知模拟车辆')
        return value

    @app.errorhandler(BadRequest)
    def bad_request(exc):
        return jsonify(error=exc.description), 400

    @app.get('/api/state')
    def state():
        vehicle = check_id(request.args.get('vehicleId', 'CAR_001'))
        with fleet.changed:
            data = fleet.cars[vehicle].copy()
        return jsonify(data), {'Cache-Control': 'no-store'}

    @app.get('/api/events')
    def events():
        vehicle = check_id(request.args.get('vehicleId', 'CAR_001'))
        return Response(fleet.events(vehicle), mimetype='text/event-stream',
                        headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

    @app.post('/api/command')
    def command():
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get('field'), str):
            raise BadRequest('请提交 JSON 控制指令')
        vehicle = check_id(data.get('vehicleId'))
        return jsonify(fleet.apply(vehicle, data['field'], data.get('value')))

    @app.get('/unity/<path:asset>')
    def unity(asset):
        types = {'.wasm': 'application/wasm', '.data': 'application/octet-stream',
                 '.js': 'application/javascript'}
        response = send_from_directory(WEBGL, asset, mimetype=types.get(Path(asset).suffix))
        response.headers['Cache-Control'] = 'no-cache'
        return response

    @app.get('/')
    @app.get('/<path:asset>')
    def web(asset='index.html'):
        return send_from_directory(DIST, asset)

    return app


if __name__ == '__main__':
    create_app().run(host='127.0.0.1', port=5188, threaded=True, use_reloader=False)
