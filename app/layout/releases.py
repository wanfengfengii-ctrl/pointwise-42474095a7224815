import json
from dataclasses import asdict, dataclass
from typing import ClassVar

from app.layout.dimensions import RowDimensions, require_release_capacity
from app.layout.placement import RowPlacement
from app.layout.snapshots import LayoutInputs


@dataclass(frozen=True)
class LayoutRelease:
    layout_id: str
    snapshot: dict
    status: ClassVar[str] = 'frozen'


def layout_snapshot(inputs: LayoutInputs, dimensions: RowDimensions, placement: RowPlacement):
    lines = []
    for line, piece in zip(placement.lines, inputs.pieces, strict=True):
        lines.append({**asdict(line), 'piece': asdict(piece.spec)})
    return {
        'frame': asdict(inputs.frame),
        'lines': lines,
        'gap_mm': dimensions.gap_mm,
        'total_width_mm': placement.total_width_mm,
    }


def layout_response(layout):
    return {'layout_id': layout.layout_id, 'status': layout.status, **layout.snapshot}


def create_release_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS layout_releases (
        layout_id TEXT PRIMARY KEY, snapshot TEXT NOT NULL
    )''')


def freeze_layout(db, inputs, dimensions, placement):
    require_release_capacity(inputs)
    serial = db.execute('SELECT COALESCE(MAX(rowid), 0) + 1 FROM layout_releases').fetchone()[0]
    layout_id = f'R-{serial}'
    snapshot = layout_snapshot(inputs, dimensions, placement)
    db.execute('INSERT INTO layout_releases VALUES (?, ?)',
               (layout_id, json.dumps(snapshot, ensure_ascii=False)))
    return LayoutRelease(layout_id, snapshot)


def read_release(db, layout_id):
    row = db.execute('SELECT snapshot FROM layout_releases WHERE layout_id = ?', (layout_id,)).fetchone()
    return LayoutRelease(layout_id, json.loads(row['snapshot'])) if row else None
