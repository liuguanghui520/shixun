import json
import unittest
from app import create_app


class SimulatorTest(unittest.TestCase):
    def setUp(self):
        self.client = create_app().test_client()

    def send(self, field, value, vehicle='CAR_001'):
        return self.client.post('/api/command', json=dict(vehicleId=vehicle, field=field, value=value))

    def test_invalid_data(self):
        for args in [('speed', True), ('speed', -1), ('speed', 121), ('view', 'x'),
                     ('seq', 4), ('engine', 'false'), ('rightDoor', 1), ('speed', 2, 'unknown')]:
            r = self.send(*args)
            self.assertEqual(r.status_code, 400)
            self.assertIn('error', r.json)
        self.assertEqual(self.client.post('/api/command', json={}).status_code, 400)

    def test_speed_and_stop(self):
        self.assertEqual(self.send('speed', 120).json['speed'], 120)
        self.assertEqual(self.send('engine', False).json['speed'], 0)
        self.assertEqual(self.send('speed', 1).status_code, 400)

    def test_vehicle_isolation(self):
        prev = self.client.get('/api/state').json
        for field, value in [('leftDoor', True), ('night', True), ('headlight', False),
                             ('rightDoor', True), ('view', 'rear')]:
            actual = self.send(field, value).json
            self.assertEqual(actual[field], value)
            self.assertGreater(actual['seq'], prev['seq'])
            prev = actual
        for key in ('CAR_002', 'CAR_003'):
            other = self.client.get('/api/state?vehicleId=' + key).json
            self.assertFalse(other['leftDoor'])
            self.assertEqual(other['view'], 'orbit')
            self.assertEqual(other['source'], 'sim')

    def test_event_stream(self):
        stream = self.client.get('/api/events', buffered=False)
        self.addCleanup(stream.close)
        it = iter(stream.response)
        first = json.loads(next(it).split(b'data: ')[1])
        state = self.send('speed', 30).json
        self.assertGreater(state['seq'], first['seq'])
        self.assertEqual(json.loads(next(it).split(b'data: ')[1]), state)

    def test_stream_resumes_with_latest_state(self):
        self.send('speed', 15)
        self.send('speed', 60)
        stream = self.client.get('/api/events', buffered=False)
        self.addCleanup(stream.close)
        self.assertIn(b'"speed": 60', next(iter(stream.response)))

    def test_static_isolation(self):
        for url in ('/unity/../../server/app.py', '/../../server/app.py'):
            self.assertEqual(self.client.get(url).status_code, 404)
