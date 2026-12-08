import json
from dataclasses import asdict, dataclass

from app.contracts import Problem, face, label
from app.materials.edges import require_positive_mm


@dataclass(frozen=True)
class FrameSpec:
    frame_id: str
    inner_width_mm: int
    faces: tuple[str, ...]
    clamps: tuple[str, ...]


def parse_frame(payload):
    raw_faces = payload.get('faces')
    raw_clamps = payload.get('clamps')
    if not isinstance(raw_faces, list) or not raw_faces:
        raise Problem(400, 'invalid_faces')
    if not isinstance(raw_clamps, list):
        raise Problem(400, 'invalid_clamps')
    faces = tuple(face(item, 'faces[]') for item in raw_faces)
    clamps = tuple(label(item, 'clamps[]') for item in raw_clamps)
    if len(set(faces)) != len(faces):
        raise Problem(400, 'duplicate_face')
    if len(set(clamps)) != len(clamps):
        raise Problem(400, 'duplicate_clamp')
    return FrameSpec(
        label(payload.get('frame_id'), 'frame_id'),
        require_positive_mm(payload.get('inner_width_mm'), 'inner_width_mm'),
        faces,
        clamps,
    )


def create_frame_schema(db):
    db.execute('CREATE TABLE IF NOT EXISTS frames (frame_id TEXT PRIMARY KEY, spec TEXT NOT NULL)')


def insert_frame(db, frame, *, if_missing=False):
    sql = 'INSERT INTO frames (frame_id, spec) VALUES (?, ?)'
    if if_missing:
        sql += ' ON CONFLICT(frame_id) DO NOTHING'
    db.execute(sql, (frame.frame_id, json.dumps(asdict(frame), ensure_ascii=False)))


def read_frame(db, frame_id):
    row = db.execute('SELECT spec FROM frames WHERE frame_id = ?', (frame_id,)).fetchone()
    return parse_frame(json.loads(row['spec'])) if row else None
