import json
from dataclasses import dataclass
from typing import ClassVar

from app.contracts import Problem
from app.layout.dimensions import measure_row
from app.layout.placement import place_in_order
from app.layout.releases import create_release_schema, freeze_layout, layout_response, layout_snapshot
from app.layout.snapshots import capture_layout_inputs


@dataclass(frozen=True)
class LayoutDraft:
    layout_id: str
    snapshot: dict
    status: ClassVar[str] = 'draft'


def initialize_layout(db):
    db.execute('''CREATE TABLE IF NOT EXISTS layout_drafts (
        layout_id TEXT PRIMARY KEY, snapshot TEXT NOT NULL
    )''')
    create_release_schema(db)


def plan_layout(db, payload):
    freeze = payload.get('freeze')
    if type(freeze) is not bool:
        raise Problem(400, 'invalid_freeze_flag')
    gap_mm = payload.get('gap_mm')
    if type(gap_mm) is not int or gap_mm < 0:
        raise Problem(400, 'invalid_gap_mm')
    inputs = capture_layout_inputs(db, payload)
    dimensions = measure_row(inputs, gap_mm)
    placement = place_in_order(inputs, dimensions)
    if freeze:
        return layout_response(freeze_layout(db, inputs, dimensions, placement))
    snapshot = layout_snapshot(inputs, dimensions, placement)
    serial = db.execute('SELECT COALESCE(MAX(rowid), 0) + 1 FROM layout_drafts').fetchone()[0]
    layout_id = f'D-{serial}'
    db.execute('INSERT INTO layout_drafts VALUES (?, ?)',
               (layout_id, json.dumps(snapshot, ensure_ascii=False)))
    return layout_response(LayoutDraft(layout_id, snapshot))


def read_draft(db, layout_id):
    row = db.execute('SELECT snapshot FROM layout_drafts WHERE layout_id = ?', (layout_id,)).fetchone()
    return LayoutDraft(layout_id, json.loads(row['snapshot'])) if row else None
