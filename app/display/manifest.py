import json
from dataclasses import asdict, dataclass

from app.display.readiness import ReadinessResult


@dataclass(frozen=True)
class ManifestLine:
    piece_id: str
    clamp_id: str
    actual_face: str
    mount_id: str
    mount_request_id: str
    start_mm: int
    end_mm: int


@dataclass(frozen=True)
class HandoverManifest:
    handover_id: str
    operation_id: str
    checklist_id: str
    release_id: str
    frame_id: str
    claimant: str
    lines: tuple[ManifestLine, ...]


def create_manifest_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS handover_manifests (
        handover_id TEXT PRIMARY KEY,
        checklist_id TEXT NOT NULL REFERENCES checklists(checklist_id),
        snapshot TEXT NOT NULL
    )''')


def build_manifest(db, operation_id, checklist, readiness: ReadinessResult):
    lines = tuple(
        ManifestLine(actual.piece_id, actual.clamp_id, actual.actual_face, actual.mount_id,
                     actual.request_id, planned.start_mm, planned.end_mm)
        for planned, actual in zip(checklist.lines, readiness.verified, strict=True)
    )
    serial = db.execute('SELECT COALESCE(MAX(rowid), 0) + 1 FROM handover_manifests').fetchone()[0]
    return HandoverManifest(f'H-{serial}', operation_id, checklist.checklist_id,
                            checklist.release_id, checklist.frame_id, checklist.claimant, lines)


def store_manifest(db, manifest):
    db.execute('INSERT INTO handover_manifests VALUES (?, ?, ?)',
               (manifest.handover_id, manifest.checklist_id, json.dumps(asdict(manifest), ensure_ascii=False)))


def read_manifest(db, handover_id):
    row = db.execute('SELECT snapshot FROM handover_manifests WHERE handover_id = ?', (handover_id,)).fetchone()
    if row is None:
        return None
    snapshot = json.loads(row['snapshot'])
    snapshot['lines'] = tuple(ManifestLine(**line) for line in snapshot['lines'])
    return HandoverManifest(**snapshot)
