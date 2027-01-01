import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import app


class LocalAPI(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root_patch = patch.object(app, 'ROOT', Path(self.temp.name))
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)
        Path(self.temp.name, 'setup.sql').write_bytes(Path(__file__).with_name('setup.sql').read_bytes())
        Path(self.temp.name, 'index.html').write_bytes(Path(__file__).with_name('index.html').read_bytes())
        self.server = app.HTTPServer(('127.0.0.1', 0), app.Handler)
        self.addCleanup(self.server.server_close)
        self.origin = 'http://127.0.0.1:' + str(self.server.server_port)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)

    def request(self, method='GET', path='/api?date=2026-12-22', body=None, **headers):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=4)
        conn.request(method, path, body, headers)
        response = conn.getresponse()
        payload = response.read()
        conn.close()
        return response.status, payload

    def api(self, method='GET', date='2026-07-15', body=None, origin=None):
        headers = {}
        raw = None
        if body is not None:
            headers = {
                'Origin': origin or self.origin,
                'Content-Type': 'application/json',
            }
            raw = json.dumps(body)
        status, payload = self.request(method, '/api?date=' + date, raw, **headers)
        return status, json.loads(payload)

    def test_local_contract(self):
        with patch.object(app, 'url', self.origin, create=True):
            self.assertEqual(self.request()[0], 200)
            self.assertEqual(self.request(Host='unrelated.example')[0], 403)
            self.assertEqual(self.request('POST', body='{}')[0], 403)
            headers = {'Origin': self.origin, 'Content-Type': 'application/json'}
            self.assertEqual(self.request('POST', body=' ' * 2050, **headers)[0], 413)
            self.assertEqual(self.request('POST', body='{}', **headers)[0], 409)

    def test_localhost_host_and_page(self):
        host = 'localhost:' + str(self.server.server_port)
        status, payload = self.request(path='/', Host=host)
        self.assertEqual(status, 200)
        self.assertIn(b'KapSync', payload)
        status, payload = self.request(path='/index.html')
        self.assertEqual(status, 200)
        self.assertIn(b'id="calendar"', payload)

    def test_json_errors_and_validation(self):
        status, payload = self.request('POST', body='{}')
        self.assertEqual(status, 403)
        self.assertEqual(json.loads(payload)['error'], 'This demo only accepts local JSON writes.')
        status, data = self.api('POST', date='2026-12-22', body={'action': 'create', 'cid': 109, 'value': 12})
        self.assertEqual(status, 409)
        self.assertIn('error', data)
        status, data = self.api(date='2026-13-40')
        self.assertEqual(status, 409)

    def test_assign_matches_task_case_and_release_requires_owner(self):
        status, snap = self.api()
        self.assertEqual(status, 200)
        mess = next(job for job in snap['jobs'] if job['task'] == 'Mess register')
        self.assertEqual(mess['cid'], 101)
        status, snap = self.api('POST', body={'action': 'assign', 'cid': 109, 'value': 'mess register'})
        self.assertEqual(status, 200)
        mess = next(job for job in snap['jobs'] if job['task'] == 'Mess register')
        self.assertEqual(mess['cid'], 109)
        status, _ = self.api('POST', date='2026-12-22', body={'action': 'status', 'cid': 109, 'value': 'Present'})
        self.assertEqual(status, 200)
        status, snap = self.api('POST', date='2026-12-22', body={'action': 'create', 'cid': 109, 'value': 'Gate'})
        self.assertEqual(status, 200)
        status, _ = self.api('POST', date='2026-12-22', body={'action': 'release', 'cid': 101, 'value': 'Gate'})
        self.assertEqual(status, 409)
        status, snap = self.api(date='2026-12-22')
        self.assertEqual(snap['jobs'], [{'task': 'Gate', 'cid': 109}])

    def test_planner_add_and_complete(self):
        status, snap = self.api(
            'POST',
            date='2026-12-22',
            body={'action': 'add', 'cid': 101, 'category': 'Prep', 'day': '2026-12-22',
                  'value': 'Revise maps', 'minutes': '25'},
        )
        self.assertEqual(status, 200)
        entry = next(row for row in snap['entries'] if row['details'] == 'Revise maps')
        self.assertEqual(entry['minutes'], 25)
        self.assertEqual(entry['done'], 0)
        status, snap = self.api('POST', date='2026-12-22', body={'action': 'finish', 'cid': 101, 'value': entry['entry_id']})
        self.assertEqual(status, 200)
        entry = next(row for row in snap['entries'] if row['details'] == 'Revise maps')
        self.assertEqual(entry['done'], 1)


if __name__ == '__main__':
    unittest.main()
