import json
from dataclasses import dataclass

from app.contracts import Problem, label
from app.dispatch.checklists import read_checklist
from app.display.readiness import check_readiness
from app.mount.install import read_installation


@dataclass(frozen=True)
class SeamScan:
    scan_id: str
    checklist_id: str
    frame_id: str
    mount_ids: tuple[str, ...]
    status: str
    sample_id: str | None
    ended: bool


@dataclass(frozen=True)
class ScanReceipt:
    action: str
    request_id: str
    parameters: dict
    scan_id: str


def create_scan_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS seam_scans (
        scan_id TEXT PRIMARY KEY,
        checklist_id TEXT NOT NULL REFERENCES checklists(checklist_id),
        frame_id TEXT NOT NULL,
        mount_ids TEXT NOT NULL,
        status TEXT NOT NULL,
        sample_id TEXT,
        ended INTEGER NOT NULL DEFAULT 0
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS scan_receipts (
        action TEXT NOT NULL,
        request_id TEXT NOT NULL,
        parameters TEXT NOT NULL,
        scan_id TEXT NOT NULL REFERENCES seam_scans(scan_id),
        PRIMARY KEY (action, request_id)
    )''')
    db.execute('''CREATE INDEX IF NOT EXISTS active_scans_by_frame
        ON seam_scans(frame_id, ended)''')


def read_scan(db, scan_id):
    row = db.execute('SELECT * FROM seam_scans WHERE scan_id = ?', (scan_id,)).fetchone()
    if row is None:
        return None
    return SeamScan(row['scan_id'], row['checklist_id'], row['frame_id'],
                    tuple(json.loads(row['mount_ids'])), row['status'], row['sample_id'],
                    bool(row['ended']))


def read_scan_receipt(db, action, request_id):
    row = db.execute('SELECT * FROM scan_receipts WHERE action = ? AND request_id = ?',
                     (action, request_id)).fetchone()
    if row is None:
        return None
    return ScanReceipt(row['action'], row['request_id'], json.loads(row['parameters']),
                       row['scan_id'])


def store_scan_receipt(db, receipt):
    db.execute('INSERT INTO scan_receipts VALUES (?, ?, ?, ?)',
               (receipt.action, receipt.request_id, json.dumps(receipt.parameters, ensure_ascii=False),
                receipt.scan_id))


def open_response(scan):
    return {'scan_id': scan.scan_id, 'checklist_id': scan.checklist_id,
            'mount_ids': list(scan.mount_ids)}


def scan_response(scan):
    result = {**open_response(scan), 'status': scan.status}
    if scan.ended:
        result['sample_id'] = scan.sample_id
    return result


def end_response(scan):
    return {**open_response(scan), 'sample_id': scan.sample_id, 'status': scan.status}


def open_scan(db, payload):
    request_id = label(payload.get('request_id'), 'request_id')
    checklist_id = label(payload.get('checklist_id'), 'checklist_id')
    parameters = {'checklist_id': checklist_id}
    receipt = read_scan_receipt(db, 'open', request_id)
    if receipt is not None:
        if receipt.parameters != parameters:
            raise Problem(409, 'scan_request_changed', request_id=request_id)
        return open_response(read_scan(db, receipt.scan_id))
    checklist = read_checklist(db, checklist_id)
    if checklist is None:
        raise Problem(404, 'unknown_checklist', checklist_id=checklist_id)
    if len(checklist.lines) != 2:
        raise Problem(409, 'scan_requires_two_pieces', checklist_id=checklist_id)
    readiness = check_readiness(db, checklist)
    if readiness.missing_pieces:
        raise Problem(409, 'scan_pieces_not_mounted', checklist_id=checklist_id,
                      missing_pieces=readiness.missing_pieces)
    active = db.execute('SELECT scan_id FROM seam_scans WHERE frame_id = ? AND ended = 0 LIMIT 1',
                        (checklist.frame_id,)).fetchone()
    if active is not None:
        raise Problem(409, 'scan_in_progress', frame_id=checklist.frame_id,
                      scan_id=active['scan_id'])
    serial = db.execute('SELECT COALESCE(MAX(rowid), 0) + 1 FROM seam_scans').fetchone()[0]
    scan = SeamScan(f'S-{serial}', checklist_id, checklist.frame_id,
                    tuple(item.mount_id for item in readiness.verified), 'scanning', None, False)
    db.execute('INSERT INTO seam_scans VALUES (?, ?, ?, ?, ?, ?, ?)',
               (scan.scan_id, scan.checklist_id, scan.frame_id, json.dumps(list(scan.mount_ids)),
                scan.status, scan.sample_id, int(scan.ended)))
    receipt = ScanReceipt('open', request_id, parameters, scan.scan_id)
    store_scan_receipt(db, receipt)
    return open_response(scan)


def end_scan(db, scan_id, payload):
    request_id = label(payload.get('request_id'), 'request_id')
    sample_id = label(payload.get('sample_id'), 'sample_id')
    parameters = {'scan_id': scan_id, 'sample_id': sample_id}
    receipt = read_scan_receipt(db, 'end', request_id)
    if receipt is not None:
        if receipt.parameters != parameters:
            raise Problem(409, 'scan_end_request_changed', request_id=request_id)
        return end_response(read_scan(db, receipt.scan_id))
    scan = read_scan(db, scan_id)
    if scan is None:
        raise Problem(404, 'unknown_scan', scan_id=scan_id)
    if scan.ended:
        raise Problem(409, 'scan_already_ended', scan_id=scan_id)
    status = 'interrupted' if scan.status == 'interrupted' else 'valid'
    db.execute('UPDATE seam_scans SET status = ?, sample_id = ?, ended = 1 WHERE scan_id = ?',
               (status, sample_id, scan_id))
    receipt = ScanReceipt('end', request_id, parameters, scan_id)
    store_scan_receipt(db, receipt)
    return end_response(read_scan(db, scan_id))


def interrupt_scans_for_mount(db, mount_id):
    rows = db.execute('''SELECT scan_id, mount_ids FROM seam_scans
                         WHERE ended = 0 AND status = 'scanning' ''')
    for row in rows:
        if mount_id in json.loads(row['mount_ids']):
            db.execute("UPDATE seam_scans SET status = 'interrupted' WHERE scan_id = ?",
                       (row['scan_id'],))


def scan_installations(db, checklist, scan):
    if scan.checklist_id != checklist.checklist_id:
        raise Problem(409, 'scan_checklist_mismatch', scan_id=scan.scan_id,
                      checklist_id=checklist.checklist_id)
    if len(scan.mount_ids) != len(checklist.lines):
        raise Problem(409, 'scan_evidence_mismatch', scan_id=scan.scan_id)
    verified = []
    for line, mount_id in zip(checklist.lines, scan.mount_ids, strict=True):
        installation = read_installation(db, mount_id)
        actual = (installation.checklist_id, installation.frame_id, installation.clamp_id,
                  installation.piece_id, installation.actual_face) if installation else None
        expected = (checklist.checklist_id, checklist.frame_id, line.clamp_id,
                    line.piece_id, line.target_face)
        if actual != expected:
            raise Problem(409, 'scan_evidence_mismatch', scan_id=scan.scan_id)
        verified.append(installation)
    return tuple(verified)
