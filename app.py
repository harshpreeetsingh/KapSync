"""KapSync - local, single-user classroom demo."""
import datetime
import json
import os
import sqlite3
import sys
import threading
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
MYSQL = '--mysql' in sys.argv
MAX_BODY = 2048
MIN_DAY = '1000-01-01'


def connect():
    if MYSQL:
        import mysql.connector
        return mysql.connector.connect(**config)
    db = sqlite3.connect(ROOT / 'demo.sqlite', timeout=5)
    db.execute('PRAGMA foreign_keys=ON')
    if not db.execute("SELECT name FROM sqlite_master WHERE name='cadet'").fetchone():
        schema = (ROOT / 'setup.sql').read_text().split('USE cadetday_xii;')[1]
        db.executescript('BEGIN;' + schema + 'COMMIT;')
    return db


def run(db, sql, args=()):
    cur = db.cursor()
    cur.execute(sql.replace('?', '%s') if MYSQL else sql, args)
    if cur.description:
        keys = [col[0] for col in cur.description]
        result = [dict(zip(keys, row)) for row in cur.fetchall()]
    else:
        result = []
    cur.close()
    return result


def snapshot(db, date):
    people = run(db, '''SELECT c.cid,first_name,grade,title,COALESCE(m.status,'Unmarked') AS status,
        (SELECT COUNT(*) FROM duty d WHERE d.cid=c.cid AND d.duty_day<?) AS turns
        FROM cadet c JOIN house USING(hid) LEFT JOIN muster m ON c.cid=m.cid
        AND m.duty_day=? ORDER BY c.cid''', (date, date))
    jobs = run(db, 'SELECT task,cid FROM duty WHERE duty_day=? ORDER BY task', (date,))
    awards = run(db, '''SELECT title,award,honour.division,report_id FROM honour
        JOIN house USING(hid) ORDER BY report_id,award,honour.division''')
    entries = run(db, 'SELECT * FROM planner ORDER BY due_day,details,entry_id')
    for row in entries:
        row['due_day'] = str(row['due_day'])
    return {'date': date, 'entries': entries, 'people': people, 'jobs': jobs,
            'awards': awards, 'engine': 'MySQL' if MYSQL else 'SQLite'}


def as_int(value):
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError()
    if isinstance(value, str):
        value = value.strip()
        if not value.isdigit():
            raise ValueError()
    return int(value)


def as_text(value):
    if not isinstance(value, str):
        raise ValueError()
    return value.strip()


def as_day(value):
    if not isinstance(value, str):
        raise ValueError()
    day = datetime.date.fromisoformat(value).isoformat()
    if day != value or day < MIN_DAY:
        raise ValueError()
    return day


def change(db, data, date):
    cid = as_int(data['cid'])
    action = data.get('action')
    if action == 'add':
        category = data['category']
        day = as_day(data['day'])
        title = as_text(data['value'])
        minutes = 0 if category == 'Kit' else as_int(data['minutes'])
        if category not in ('Prep', 'Training', 'Kit') or not 1 <= len(title) <= 80:
            raise ValueError()
        if category != 'Kit' and not 1 <= minutes <= 600:
            raise ValueError()
        if not run(db, 'SELECT cid FROM cadet WHERE cid=?', (cid,)):
            raise ValueError()
        run(db, 'INSERT INTO planner VALUES (?,?,?,?,?,?,0)',
            (uuid.uuid4().hex, cid, day, category, title, minutes))
    elif action in ('finish', 'reopen', 'remove'):
        entry_id = as_text(data['value'])
        args = (cid, entry_id)
        if not run(db, 'SELECT cid FROM planner WHERE cid=? AND entry_id=?', args):
            raise ValueError()
        if action == 'remove':
            run(db, 'DELETE FROM planner WHERE cid=? AND entry_id=?', args)
        else:
            run(db, 'UPDATE planner SET done=? WHERE cid=? AND entry_id=?',
                (int(action == 'finish'),) + args)
    elif action == 'status' and data.get('value') in ('Present', 'Away', 'Event', 'Unmarked'):
        if not run(db, 'SELECT cid FROM cadet WHERE cid=?', (cid,)):
            raise ValueError()
        if run(db, 'SELECT cid FROM muster WHERE duty_day=? AND cid=?', (date, cid)):
            if data['value'] == 'Unmarked':
                if run(db, 'SELECT cid FROM duty WHERE duty_day=? AND cid=?', (date, cid)):
                    raise ValueError()
                run(db, 'DELETE FROM muster WHERE duty_day=? AND cid=?', (date, cid))
            else:
                run(db, 'UPDATE muster SET status=? WHERE duty_day=? AND cid=?',
                    (data['value'], date, cid))
        elif data['value'] != 'Unmarked':
            run(db, 'INSERT INTO muster VALUES (?,?,?)', (date, cid, data['value']))
    elif action == 'release':
        task = as_text(data['value'])
        if not run(db, 'SELECT cid FROM duty WHERE duty_day=? AND task=? AND cid=?',
                   (date, task, cid)):
            raise ValueError()
        run(db, 'DELETE FROM duty WHERE duty_day=? AND task=? AND cid=?', (date, task, cid))
    elif action in ('assign', 'create'):
        eligible = run(db, """SELECT cid FROM muster WHERE duty_day=? AND status='Present'
            AND cid=? AND cid NOT IN (SELECT cid FROM duty WHERE duty_day=?)""",
                       (date, cid, date))
        task = as_text(data['value'])
        existing = run(db, 'SELECT task FROM duty WHERE duty_day=? AND LOWER(task)=LOWER(?)',
                       (date, task))
        if not eligible or not 1 <= len(task) <= 35:
            raise ValueError()
        if action == 'create' and not existing:
            run(db, 'INSERT INTO duty VALUES (?,?,?)', (date, task, cid))
        elif action == 'assign' and existing:
            run(db, 'UPDATE duty SET cid=? WHERE duty_day=? AND task=?',
                (cid, date, existing[0]['task']))
        else:
            raise ValueError()
    else:
        raise ValueError()


def db_error_types():
    errors = [sqlite3.Error, OSError]
    if MYSQL:
        import mysql.connector
        errors.append(mysql.connector.Error)
    return tuple(errors)


def local_hosts(port):
    return {f'127.0.0.1:{port}', f'localhost:{port}'}


def local_origins(port):
    return {f'http://127.0.0.1:{port}', f'http://localhost:{port}'}


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def parse_request(self):
        if not super().parse_request():
            return False
        if self.headers.get('Host') not in local_hosts(self.server.server_port):
            self.fail(403, 'This demo only accepts local requests.')
            return False
        return True

    def reply(self, body, mime='application/json', code=200):
        self.send_response(code)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.end_headers()
        self.wfile.write(body)

    def fail(self, code, message):
        self.reply(json.dumps({'error': message}).encode(), code=code)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ('/', '/index.html'):
            return self.reply((ROOT / 'index.html').read_bytes(), 'text/html')
        if path == '/favicon.ico':
            return self.reply(b'', 'image/x-icon', 204)
        if path != '/api':
            return self.fail(404, 'Not found.')
        self.api(None)

    def do_POST(self):
        path = urlsplit(self.path).path
        origin = self.headers.get('Origin')
        content_type = self.headers.get('Content-Type', '').split(';')[0].strip().lower()
        if path != '/api' or origin not in local_origins(self.server.server_port) or content_type != 'application/json':
            return self.fail(403, 'This demo only accepts local JSON writes.')
        try:
            length = int(self.headers['Content-Length'])
            if not 0 < length <= MAX_BODY or self.headers.get('Transfer-Encoding'):
                return self.fail(413, 'Request body is too large.')
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError()
        except (ValueError, TypeError, json.JSONDecodeError):
            return self.fail(400, 'Send a JSON object.')
        self.api(data)

    def api(self, data):
        db = None
        try:
            db = connect()
            raw = parse_qs(urlsplit(self.path).query)['date'][0]
            date = as_day(raw)
            if data is not None:
                change(db, data, date)
            body = json.dumps(snapshot(db, date)).encode()
            db.commit()
            self.reply(body)
        except (ValueError, KeyError, TypeError, OverflowError):
            if db is not None:
                db.rollback()
            self.fail(409, 'Check the date, task name and availability. Release an assigned duty before clearing attendance.')
        except db_error_types():
            if db is not None:
                db.rollback()
            self.fail(500, 'The register could not be updated.')
        finally:
            if db is not None:
                db.close()


if __name__ == '__main__':
    if MYSQL:
        from getpass import getpass
        config = {'user': input('MySQL username: '), 'password': getpass('Password: '),
                  'database': 'cadetday_xii', 'host': 'localhost'}
        if os.getenv('MYSQL_UNIX_PORT'):
            config['unix_socket'] = os.environ['MYSQL_UNIX_PORT']
    db = connect()
    snapshot(db, datetime.date.today().isoformat())
    db.close()
    server = HTTPServer(('127.0.0.1', 0), Handler)
    url = 'http://127.0.0.1:' + str(server.server_port)
    print('KapSync', url, ' | Ctrl+C to stop', flush=True)
    if '--no-browser' not in sys.argv:
        threading.Timer(.4, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
