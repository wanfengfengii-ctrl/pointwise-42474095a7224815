from dataclasses import asdict

from app.contracts import Problem, label
from app.dispatch.checklists import read_checklist
from app.dispatch.closeout import record_closeout
from app.display.history import create_history_schema, find_handover_by_operation, get_handover, index_handover
from app.display.manifest import build_manifest, create_manifest_schema, store_manifest
from app.display.readiness import check_readiness


def initialize_handover(db):
    create_manifest_schema(db)
    create_history_schema(db)


def sign_handover(db, payload):
    checklist_id = label(payload.get('checklist_id'), 'checklist_id')
    operation_id = label(payload.get('operation_id'), 'operation_id')
    entry = find_handover_by_operation(db, operation_id)
    if entry is not None:
        previous = get_handover(db, entry.handover_id)
        if previous.checklist_id != checklist_id:
            raise Problem(409, 'handover_request_changed', operation_id=operation_id)
        return asdict(previous)
    checklist = read_checklist(db, checklist_id)
    if checklist is None:
        raise Problem(404, 'unknown_checklist', checklist_id=checklist_id)
    readiness = check_readiness(db, checklist)
    if readiness.missing_pieces:
        raise Problem(409, 'missing_mounts', missing_pieces=readiness.missing_pieces)
    manifest = build_manifest(db, operation_id, checklist, readiness)
    store_manifest(db, manifest)
    index_handover(db, manifest)
    record_closeout(db, checklist_id, manifest.handover_id)
    return asdict(manifest)
