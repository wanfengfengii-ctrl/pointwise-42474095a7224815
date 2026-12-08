from dataclasses import asdict

from app.contracts import Problem, label
from app.dispatch.checklists import build_checklist, create_checklist_schema, read_checklist, store_checklist
from app.dispatch.claims import (
    IssueReceipt, create_claim_schema, matches_issue_request, read_issue_receipt, store_issue_receipt,
)
from app.dispatch.closeout import create_closeout_schema
from app.layout.drafts import read_draft
from app.layout.releases import read_release


def initialize_dispatch(db):
    create_checklist_schema(db)
    create_claim_schema(db)
    create_closeout_schema(db)


def issue_checklist(db, payload):
    issue_id = label(payload.get('issue_id'), 'issue_id')
    release_id = label(payload.get('release_id'), 'release_id')
    claimant = label(payload.get('claimant'), 'claimant')
    receipt = read_issue_receipt(db, issue_id)
    if receipt is not None:
        if not matches_issue_request(receipt, release_id, claimant):
            raise Problem(409, 'issue_request_changed', issue_id=issue_id)
        checklist = read_checklist(db, receipt.checklist_id)
        return {'checklist': asdict(checklist), 'receipt': asdict(receipt)}
    release = read_release(db, release_id)
    if release is None:
        if read_draft(db, release_id) is not None:
            raise Problem(409, 'layout_not_frozen', layout_id=release_id)
        raise Problem(404, 'unknown_layout', layout_id=release_id)
    checklist = build_checklist(db, release, claimant)
    receipt = IssueReceipt(issue_id, release_id, claimant, checklist.checklist_id)
    store_checklist(db, checklist)
    store_issue_receipt(db, receipt)
    return {'checklist': asdict(checklist), 'receipt': asdict(receipt)}
