from dataclasses import asdict, astuple, dataclass

from app.contracts import Problem, face, label
from app.dispatch.checklists import read_checklist
from app.mount.inspection import inspect_mount_request
from app.mount.occupancy import ClampOccupancy, occupy_clamp, read_occupancy
from app.mount.receipts import (
    MountOperationReceipt, matches_mount_request, read_mount_receipt, store_mount_receipt,
)


@dataclass(frozen=True)
class Installation:
    mount_id: str
    checklist_id: str
    frame_id: str
    clamp_id: str
    piece_id: str
    actual_face: str
    request_id: str


def create_installation_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS installations (
        mount_id TEXT PRIMARY KEY,
        checklist_id TEXT NOT NULL REFERENCES checklists(checklist_id),
        frame_id TEXT NOT NULL,
        clamp_id TEXT NOT NULL,
        piece_id TEXT NOT NULL,
        actual_face TEXT NOT NULL,
        request_id TEXT NOT NULL UNIQUE
    )''')


def read_installation(db, mount_id):
    row = db.execute('SELECT * FROM installations WHERE mount_id = ?', (mount_id,)).fetchone()
    return Installation(**dict(row)) if row else None


def _install_response(db, receipt, installation):
    occupant = read_occupancy(db, installation.frame_id, installation.clamp_id)
    current = read_installation(db, occupant.mount_id) if occupant else None
    return {'receipt': asdict(receipt), 'installation': asdict(installation),
            'current': asdict(current) if current else None}


def install_piece(db, payload):
    request_id = label(payload.get('request_id'), 'request_id')
    checklist_id = label(payload.get('checklist_id'), 'checklist_id')
    piece_id = label(payload.get('piece_id'), 'piece_id')
    clamp_id = label(payload.get('clamp_id'), 'clamp_id')
    actual_face = face(payload.get('actual_face'), 'actual_face')
    parameters = {'checklist_id': checklist_id, 'piece_id': piece_id,
                  'clamp_id': clamp_id, 'actual_face': actual_face}
    receipt = read_mount_receipt(db, 'install', request_id)
    if receipt is not None:
        if not matches_mount_request(receipt, parameters):
            raise Problem(409, 'mount_request_changed', request_id=request_id)
        return _install_response(db, receipt, read_installation(db, receipt.result_id))
    checklist = read_checklist(db, checklist_id)
    if checklist is None:
        raise Problem(404, 'unknown_checklist', checklist_id=checklist_id)
    frame_id, clamp_id = inspect_mount_request(checklist, piece_id, clamp_id, actual_face)
    occupant = read_occupancy(db, frame_id, clamp_id)
    if occupant is not None:
        raise Problem(409, 'clamp_occupied', frame_id=frame_id, clamp_id=clamp_id,
                      mount_id=occupant.mount_id)
    serial = db.execute('SELECT COALESCE(MAX(rowid), 0) + 1 FROM installations').fetchone()[0]
    mount_id = f'M-{serial}'
    installation = Installation(mount_id, checklist_id, frame_id, clamp_id, piece_id, actual_face, request_id)
    receipt = MountOperationReceipt('install', request_id, parameters, mount_id)
    db.execute('INSERT INTO installations VALUES (?, ?, ?, ?, ?, ?, ?)', astuple(installation))
    occupy_clamp(db, ClampOccupancy(frame_id, clamp_id, mount_id))
    store_mount_receipt(db, receipt)
    return _install_response(db, receipt, installation)
