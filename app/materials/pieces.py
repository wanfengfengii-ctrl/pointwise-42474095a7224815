import json
from dataclasses import asdict, dataclass

from app.contracts import label
from app.materials.edges import EdgeSpec, find_edge, parse_edges, require_positive_mm


@dataclass(frozen=True)
class PieceSpec:
    piece_id: str
    color: str
    height_mm: int
    width_edge: str
    edges: tuple[EdgeSpec, ...]

    @property
    def width_mm(self):
        return find_edge(self.edges, self.width_edge).length_mm


def parse_piece(payload):
    piece = PieceSpec(
        label(payload.get('piece_id'), 'piece_id'),
        label(payload.get('color'), 'color'),
        require_positive_mm(payload.get('height_mm'), 'height_mm'),
        label(payload.get('width_edge'), 'width_edge'),
        parse_edges(payload.get('edges')),
    )
    find_edge(piece.edges, piece.width_edge)
    return piece


def create_piece_schema(db):
    db.execute('CREATE TABLE IF NOT EXISTS pieces (piece_id TEXT PRIMARY KEY, spec TEXT NOT NULL)')


def insert_piece(db, piece, *, if_missing=False):
    sql = 'INSERT INTO pieces (piece_id, spec) VALUES (?, ?)'
    if if_missing:
        sql += ' ON CONFLICT(piece_id) DO NOTHING'
    db.execute(sql, (piece.piece_id, json.dumps(asdict(piece), ensure_ascii=False)))


def read_piece(db, piece_id):
    row = db.execute('SELECT spec FROM pieces WHERE piece_id = ?', (piece_id,)).fetchone()
    return parse_piece(json.loads(row['spec'])) if row else None
