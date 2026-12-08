import json
from dataclasses import asdict, dataclass

from app.layout.releases import LayoutRelease


@dataclass(frozen=True)
class ChecklistLine:
    piece_id: str
    clamp_id: str
    target_face: str
    start_mm: int
    end_mm: int


@dataclass(frozen=True)
class Checklist:
    checklist_id: str
    release_id: str
    claimant: str
    frame_id: str
    lines: tuple[ChecklistLine, ...]


def create_checklist_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS checklists (
        checklist_id TEXT PRIMARY KEY,
        release_id TEXT NOT NULL REFERENCES layout_releases(layout_id),
        claimant TEXT NOT NULL,
        frame_id TEXT NOT NULL,
        lines TEXT NOT NULL
    )''')


def build_checklist(db, release: LayoutRelease, claimant):
    snapshot = release.snapshot
    frame = snapshot['frame']
    placements = snapshot['lines']
    assigned = frame['clamps'][:len(placements)]
    lines = tuple(
        ChecklistLine(line['piece_id'], clamp_id, line['target_face'], line['start_mm'], line['end_mm'])
        for line, clamp_id in zip(placements, assigned, strict=True)
    )
    serial = db.execute('SELECT COALESCE(MAX(rowid), 0) + 1 FROM checklists').fetchone()[0]
    return Checklist(f'C-{serial}', release.layout_id, claimant, frame['frame_id'], lines)


def store_checklist(db, checklist):
    lines = json.dumps([asdict(line) for line in checklist.lines], ensure_ascii=False)
    db.execute('INSERT INTO checklists VALUES (?, ?, ?, ?, ?)',
               (checklist.checklist_id, checklist.release_id, checklist.claimant,
                checklist.frame_id, lines))


def read_checklist(db, checklist_id):
    row = db.execute('SELECT * FROM checklists WHERE checklist_id = ?', (checklist_id,)).fetchone()
    if row is None:
        return None
    lines = tuple(ChecklistLine(**line) for line in json.loads(row['lines']))
    return Checklist(row['checklist_id'], row['release_id'], row['claimant'], row['frame_id'], lines)


def find_checklist_line(checklist, piece_id):
    return next((line for line in checklist.lines if line.piece_id == piece_id), None)
