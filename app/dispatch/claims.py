from dataclasses import astuple, dataclass


@dataclass(frozen=True)
class IssueReceipt:
    issue_id: str
    release_id: str
    claimant: str
    checklist_id: str


def create_claim_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS issue_receipts (
        issue_id TEXT PRIMARY KEY,
        release_id TEXT NOT NULL REFERENCES layout_releases(layout_id),
        claimant TEXT NOT NULL,
        checklist_id TEXT NOT NULL UNIQUE REFERENCES checklists(checklist_id)
    )''')


def read_issue_receipt(db, issue_id):
    row = db.execute('SELECT * FROM issue_receipts WHERE issue_id = ?', (issue_id,)).fetchone()
    return IssueReceipt(**dict(row)) if row else None


def matches_issue_request(receipt, release_id, claimant):
    return (receipt.release_id, receipt.claimant) == (release_id, claimant)


def store_issue_receipt(db, receipt):
    db.execute('INSERT INTO issue_receipts VALUES (?, ?, ?, ?)', astuple(receipt))
