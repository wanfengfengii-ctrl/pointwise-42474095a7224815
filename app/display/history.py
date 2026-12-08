from dataclasses import dataclass

from app.contracts import Problem
from app.display.manifest import read_manifest


@dataclass(frozen=True)
class HandoverIndexEntry:
    operation_id: str
    handover_id: str


def create_history_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS handover_index (
        operation_id TEXT PRIMARY KEY,
        handover_id TEXT NOT NULL UNIQUE REFERENCES handover_manifests(handover_id)
    )''')


def index_handover(db, manifest):
    entry = HandoverIndexEntry(manifest.operation_id, manifest.handover_id)
    db.execute('INSERT INTO handover_index VALUES (?, ?)', (entry.operation_id, entry.handover_id))
    return entry


def find_handover_by_operation(db, operation_id):
    row = db.execute('SELECT * FROM handover_index WHERE operation_id = ?', (operation_id,)).fetchone()
    return HandoverIndexEntry(**dict(row)) if row else None


def get_handover(db, handover_id):
    manifest = read_manifest(db, handover_id)
    if manifest is None:
        raise Problem(404, 'unknown_handover', handover_id=handover_id)
    return manifest
