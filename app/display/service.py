import argparse
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from app.contracts import Problem, object_body
from app.dispatch.checklists import read_checklist
from app.dispatch.closeout import read_closeouts
from app.dispatch.issues import initialize_dispatch, issue_checklist
from app.display.history import get_handover
from app.display.manifest import manifest_response
from app.display.signoff import initialize_handover, sign_handover
from app.layout.drafts import initialize_layout, plan_layout, read_draft
from app.layout.releases import layout_response, read_release
from app.materials.frames import read_frame
from app.materials.pieces import read_piece
from app.materials.registration import initialize_inventory, load_sample_inventory, register_material
from app.mount.evidence import read_current_installations
from app.mount.install import create_installation_schema, install_piece, read_installation
from app.mount.occupancy import create_occupancy_schema
from app.mount.receipts import create_mount_receipt_schema
from app.mount.removal import create_removal_schema, read_removal, remove_mount
from app.mount.scans import (
    create_scan_schema, end_scan, open_scan, read_scan, scan_response,
)


SAMPLE_PATH = Path(__file__).resolve().parents[2] / 'data' / 'inventory.json'
MAX_BODY_BYTES = 1024 * 1024


def open_database(path):
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


def initialize_database(path, *, samples=False):
    entries = json.loads(SAMPLE_PATH.read_text(encoding='utf-8')) if samples else None
    with closing(open_database(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        initialize_inventory(db)
        initialize_layout(db)
        initialize_dispatch(db)
        create_installation_schema(db)
        create_occupancy_schema(db)
        create_removal_schema(db)
        create_mount_receipt_schema(db)
        create_scan_schema(db)
        initialize_handover(db)
        if samples:
            load_sample_inventory(db, entries)


def _known(record, code, **details):
    if record is None:
        raise Problem(404, code, **details)
    return record


class ExhibitRequestHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        self._dispatch(write=True)

    def do_GET(self):
        self._dispatch(write=False)

    def _segments(self):
        raw_path = self.path.partition('?')[0].strip('/')
        try:
            return tuple(unquote(part, errors='strict') for part in raw_path.split('/'))
        except UnicodeDecodeError:
            raise Problem(400, 'invalid_path') from None

    def _body(self):
        try:
            size = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            raise Problem(400, 'invalid_content_length') from None
        if not 0 < size <= MAX_BODY_BYTES:
            raise Problem(400, 'invalid_content_length')
        raw = self.rfile.read(size)
        if len(raw) != size:
            raise Problem(400, 'incomplete_body')
        try:
            return object_body(json.loads(raw.decode('utf-8')))
        except (ValueError, RecursionError):
            raise Problem(400, 'invalid_json') from None

    def _dispatch(self, *, write):
        try:
            parts = self._segments()
            payload = self._body() if write else None
            with closing(open_database(self.server.database_path)) as db, db:
                db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
                result = self._post(db, parts, payload) if write else self._get(db, parts)
        except Problem as exc:
            self._respond(exc.status, exc.body)
        else:
            self._respond(200, result)

    def _respond(self, status, result):
        body = json.dumps(result, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _post(self, db, parts, payload):
        match parts:
            case ('materials',):
                return register_material(db, payload)
            case ('layouts',):
                return plan_layout(db, payload)
            case ('checklists',):
                return issue_checklist(db, payload)
            case ('mounts',):
                return install_piece(db, payload)
            case ('mounts', mount_id, 'remove'):
                return remove_mount(db, mount_id, payload)
            case ('seam-scans',):
                return open_scan(db, payload)
            case ('seam-scans', scan_id, 'end'):
                return end_scan(db, scan_id, payload)
            case ('handovers',):
                return sign_handover(db, payload)
            case _:
                raise Problem(404, 'unknown_route')

    def _get(self, db, parts):
        match parts:
            case ('materials', 'piece', piece_id):
                record = _known(read_piece(db, piece_id), 'unknown_piece', piece_id=piece_id)
                return {'kind': 'piece', **asdict(record)}
            case ('materials', 'frame', frame_id):
                record = _known(read_frame(db, frame_id), 'unknown_frame', frame_id=frame_id)
                return {'kind': 'frame', **asdict(record)}
            case ('layouts', layout_id):
                layout = read_release(db, layout_id) or read_draft(db, layout_id)
                return layout_response(_known(layout, 'unknown_layout', layout_id=layout_id))
            case ('checklists', checklist_id):
                return asdict(_known(read_checklist(db, checklist_id), 'unknown_checklist',
                                     checklist_id=checklist_id))
            case ('checklists', checklist_id, 'closeouts'):
                _known(read_checklist(db, checklist_id), 'unknown_checklist', checklist_id=checklist_id)
                return {'closeouts': [asdict(row) for row in read_closeouts(db, checklist_id)]}
            case ('frames', frame_id, 'mounts'):
                _known(read_frame(db, frame_id), 'unknown_frame', frame_id=frame_id)
                return {'mounts': [asdict(row) for row in read_current_installations(db, frame_id)]}
            case ('mounts', mount_id):
                return asdict(_known(read_installation(db, mount_id), 'unknown_mount', mount_id=mount_id))
            case ('mounts', mount_id, 'removal'):
                return asdict(_known(read_removal(db, mount_id), 'unknown_removal', mount_id=mount_id))
            case ('handovers', handover_id):
                return manifest_response(_known(get_handover(db, handover_id),
                                                'unknown_handover', handover_id=handover_id))
            case ('seam-scans', scan_id):
                return scan_response(_known(read_scan(db, scan_id), 'unknown_scan', scan_id=scan_id))
            case _:
                raise Problem(404, 'unknown_route')


def serve(path, port):
    initialize_database(path)
    with ThreadingHTTPServer(('127.0.0.1', port), ExhibitRequestHandler) as server:
        server.database_path = path
        print(json.dumps({'host': '127.0.0.1', 'port': server.server_port}), flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


def main(argv=None):
    parser = argparse.ArgumentParser(description='Serve the local quilt exhibit workflow')
    commands = parser.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init')
    init.add_argument('--db', required=True, type=Path)
    init.add_argument('--samples', action='store_true')
    service = commands.add_parser('serve')
    service.add_argument('--db', required=True, type=Path)
    service.add_argument('--port', type=int, default=8080)
    args = parser.parse_args(argv)
    if args.command == 'init':
        initialize_database(args.db, samples=args.samples)
    else:
        serve(args.db, args.port)


if __name__ == '__main__':
    main()
