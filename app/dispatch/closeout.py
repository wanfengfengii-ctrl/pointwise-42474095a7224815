from dataclasses import dataclass


@dataclass(frozen=True)
class ChecklistCloseout:
    checklist_id: str
    handover_id: str


def create_closeout_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS checklist_closeouts (
        checklist_id TEXT NOT NULL REFERENCES checklists(checklist_id),
        handover_id TEXT PRIMARY KEY REFERENCES handover_manifests(handover_id)
    )''')
    db.execute('''CREATE INDEX IF NOT EXISTS closeouts_by_checklist
        ON checklist_closeouts(checklist_id)''')


def record_closeout(db, checklist_id, handover_id):
    record = ChecklistCloseout(checklist_id, handover_id)
    db.execute('INSERT INTO checklist_closeouts VALUES (?, ?)', (record.checklist_id, record.handover_id))
    return record


def read_closeouts(db, checklist_id):
    rows = db.execute('''SELECT checklist_id, handover_id FROM checklist_closeouts
                         WHERE checklist_id = ? ORDER BY rowid''', (checklist_id,))
    return tuple(ChecklistCloseout(**dict(row)) for row in rows)
