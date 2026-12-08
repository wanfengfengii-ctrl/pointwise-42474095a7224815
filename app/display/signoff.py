from app.contracts import Problem, label
from app.dispatch.checklists import read_checklist
from app.dispatch.closeout import record_closeout
from app.display.history import create_history_schema, find_handover_by_operation, get_handover, index_handover
from app.display.manifest import build_manifest, create_manifest_schema, manifest_response, store_manifest
from app.display.readiness import ReadinessResult, check_readiness
from app.mount.scans import read_scan, scan_installations


def initialize_handover(db):
    create_manifest_schema(db)
    create_history_schema(db)


def _scan_id(payload):
    value = payload.get('scan_id')
    return None if value is None else label(value, 'scan_id')


def sign_handover(db, payload):
    checklist_id = label(payload.get('checklist_id'), 'checklist_id')
    operation_id = label(payload.get('operation_id'), 'operation_id')
    scan_id = _scan_id(payload)
    entry = find_handover_by_operation(db, operation_id)
    if entry is not None:
        previous = get_handover(db, entry.handover_id)
        if previous.checklist_id != checklist_id or previous.scan_id != scan_id:
            raise Problem(409, 'handover_request_changed', operation_id=operation_id)
        return manifest_response(previous)
    checklist = read_checklist(db, checklist_id)
    if checklist is None:
        raise Problem(404, 'unknown_checklist', checklist_id=checklist_id)
    if scan_id is not None:
        scan = read_scan(db, scan_id)
        if scan is None:
            raise Problem(404, 'unknown_scan', scan_id=scan_id)
        if scan.checklist_id != checklist_id:
            raise Problem(409, 'scan_checklist_mismatch', scan_id=scan_id,
                          checklist_id=checklist_id)
        if scan.status == 'interrupted':
            raise Problem(409, 'scan_interrupted', scan_id=scan_id)
        if not scan.ended:
            raise Problem(202, 'scan_not_finished', scan_id=scan_id, status=scan.status)
        readiness = ReadinessResult(scan_installations(db, checklist, scan), ())
        manifest = build_manifest(db, operation_id, checklist, readiness, scan=scan)
    else:
        readiness = check_readiness(db, checklist)
        if readiness.missing_pieces:
            raise Problem(409, 'missing_mounts', missing_pieces=readiness.missing_pieces)
        manifest = build_manifest(db, operation_id, checklist, readiness)
    store_manifest(db, manifest)
    index_handover(db, manifest)
    record_closeout(db, checklist_id, manifest.handover_id)
    return manifest_response(manifest)
