import http.client
import json
import queue
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path

from app.display.service import initialize_database, open_database


class LiveService:
    def __init__(self, database):
        self.database = database

    def __enter__(self):
        self.output = queue.Queue()
        self.process = subprocess.Popen(
            [sys.executable, '-B', '-m', 'app.display.service', 'serve', '--db', str(self.database), '--port', '0'],
            cwd=Path(__file__).resolve().parents[1], stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding='utf-8',
        )
        self.reader = threading.Thread(target=self._read_output, daemon=True)
        self.reader.start()
        try:
            first = self.output.get(timeout=15)
            if first is None:
                raise RuntimeError('exhibit service exited before publishing its port')
            try:
                ready = json.loads(first)
                self.port = ready['port']
            except (ValueError, TypeError, KeyError) as exc:
                raise RuntimeError(f'exhibit service did not start: {first.rstrip()}') from exc
        except BaseException:
            self.close()
            raise
        return self

    def _read_output(self):
        with self.process.stdout as stream:
            for line in stream:
                self.output.put(line)
        self.output.put(None)

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.reader.join(timeout=5)

    def __exit__(self, *_):
        self.close()


class ExhibitCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory(prefix='quilt-exhibit-'))
        self.database = Path(directory) / 'exhibit.sqlite3'
        initialize_database(self.database, samples=True)
        self.service = None
        self.restart()

    def restart(self):
        if self.service is not None:
            self.service.close()
        self.service = self.enterContext(LiveService(self.database))

    def request(self, method, path, payload=None, *, status=200):
        body = json.dumps(payload).encode('utf-8') if payload is not None else None
        headers = {'Content-Type': 'application/json'} if body is not None else {}
        with closing(http.client.HTTPConnection('127.0.0.1', self.service.port, timeout=5)) as connection:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            raw = response.read()
            self.assertEqual(response.status, status, (method, path, raw))
            self.assertEqual(response.headers.get_content_type(), 'application/json')
        return json.loads(raw)

    def post(self, path, *, status=200, **payload):
        return self.request('POST', path, payload, status=status)

    def get(self, path, *, status=200):
        return self.request('GET', path, status=status)

    def plan(self, frame_id='EXACT', piece_ids=('Z', 'A'), *, faces=None, gap_mm=10, freeze=True, status=200):
        if faces is None:
            faces = ('front',) * len(piece_ids)
        pieces = [{'piece_id': piece_id, 'target_face': target}
                  for piece_id, target in zip(piece_ids, faces, strict=True)]
        return self.post('/layouts', frame_id=frame_id, pieces=pieces, gap_mm=gap_mm,
                         freeze=freeze, status=status)

    def issue(self, release_id, issue_id='issue-1', claimant='Lin', *, status=200):
        return self.post('/checklists', release_id=release_id, issue_id=issue_id,
                         claimant=claimant, status=status)

    def new_checklist(self, *, issue_id='issue-1'):
        release = self.plan()
        return self.issue(release['layout_id'], issue_id)['checklist']

    def install(self, checklist, index, request_id, *, actual_face=None, clamp_id=None, status=200):
        line = checklist['lines'][index]
        return self.post('/mounts', checklist_id=checklist['checklist_id'], piece_id=line['piece_id'],
                         clamp_id=line['clamp_id'] if clamp_id is None else clamp_id,
                         actual_face=line['target_face'] if actual_face is None else actual_face,
                         request_id=request_id, status=status)

    def remove(self, mount_id, request_id, *, status=200):
        return self.post(f'/mounts/{mount_id}/remove', request_id=request_id, status=status)

    def handover(self, checklist, operation_id='sign-1', *, status=200):
        return self.post('/handovers', checklist_id=checklist['checklist_id'],
                         operation_id=operation_id, status=status)

    def count(self, table):
        with closing(open_database(self.database)) as db:
            return db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]

    def maintain_material(self, kind, material_id, **changes):
        table, id_field = {'piece': ('pieces', 'piece_id'), 'frame': ('frames', 'frame_id')}[kind]
        with closing(open_database(self.database)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute(f'SELECT spec FROM {table} WHERE {id_field} = ?', (material_id,)).fetchone()
            spec = json.loads(row['spec'])
            spec.update(changes)
            db.execute(f'UPDATE {table} SET spec = ? WHERE {id_field} = ?', (json.dumps(spec), material_id))
