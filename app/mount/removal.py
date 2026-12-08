from dataclasses import asdict, astuple, dataclass

from app.contracts import Problem, label
from app.mount.install import read_installation
from app.mount.occupancy import release_current_mount
from app.mount.receipts import (
    MountOperationReceipt, matches_mount_request, read_mount_receipt, store_mount_receipt,
)
from app.mount.scans import interrupt_scans_for_mount


@dataclass(frozen=True)
class RemovalRecord:
    mount_id: str
    frame_id: str
    clamp_id: str
    request_id: str


def create_removal_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS removals (
        mount_id TEXT PRIMARY KEY REFERENCES installations(mount_id),
        frame_id TEXT NOT NULL,
        clamp_id TEXT NOT NULL,
        request_id TEXT NOT NULL UNIQUE
    )''')


def read_removal(db, mount_id):
    row = db.execute('SELECT * FROM removals WHERE mount_id = ?', (mount_id,)).fetchone()
    return RemovalRecord(**dict(row)) if row else None


def remove_mount(db, mount_id, payload):
    request_id = label(payload.get('request_id'), 'request_id')
    parameters = {'mount_id': mount_id}
    receipt = read_mount_receipt(db, 'remove', request_id)
    if receipt is not None:
        if not matches_mount_request(receipt, parameters):
            raise Problem(409, 'remove_request_changed', request_id=request_id)
        return {'receipt': asdict(receipt), 'removal': asdict(read_removal(db, receipt.result_id))}
    installation = read_installation(db, mount_id)
    if installation is None:
        raise Problem(404, 'unknown_mount', mount_id=mount_id)
    frame_id, clamp_id = installation.frame_id, installation.clamp_id
    if not release_current_mount(db, frame_id, clamp_id, mount_id):
        raise Problem(409, 'mount_no_longer_current', mount_id=mount_id)
    interrupt_scans_for_mount(db, mount_id)
    removal = RemovalRecord(mount_id, frame_id, clamp_id, request_id)
    receipt = MountOperationReceipt('remove', request_id, parameters, mount_id)
    db.execute('INSERT INTO removals VALUES (?, ?, ?, ?)', astuple(removal))
    store_mount_receipt(db, receipt)
    return {'receipt': asdict(receipt), 'removal': asdict(removal)}
