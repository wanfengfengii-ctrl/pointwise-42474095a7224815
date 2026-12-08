from dataclasses import asdict

from app.contracts import Problem, object_body
from app.materials.frames import create_frame_schema, insert_frame, parse_frame, read_frame
from app.materials.pieces import create_piece_schema, insert_piece, parse_piece, read_piece


def _parse_material(payload):
    payload = object_body(payload)
    kind = payload.get('kind')
    if kind == 'piece':
        return kind, parse_piece(payload)
    if kind == 'frame':
        return kind, parse_frame(payload)
    raise Problem(400, 'invalid_material_kind')


def register_material(db, payload):
    kind, spec = _parse_material(payload)
    if kind == 'piece':
        if read_piece(db, spec.piece_id) is not None:
            raise Problem(409, 'material_exists', kind=kind, id=spec.piece_id)
        insert_piece(db, spec)
    else:
        if read_frame(db, spec.frame_id) is not None:
            raise Problem(409, 'material_exists', kind=kind, id=spec.frame_id)
        insert_frame(db, spec)
    return {'kind': kind, **asdict(spec)}


def initialize_inventory(db):
    create_piece_schema(db)
    create_frame_schema(db)


def load_sample_inventory(db, entries):
    if not isinstance(entries, list):
        raise Problem(400, 'invalid_sample_inventory')
    materials = [_parse_material(entry) for entry in entries]
    seen = set()
    for kind, spec in materials:
        material_id = spec.piece_id if kind == 'piece' else spec.frame_id
        key = (kind, material_id)
        if key in seen:
            raise Problem(400, 'duplicate_sample_id', kind=kind, id=material_id)
        seen.add(key)
    for kind, spec in materials:
        if kind == 'piece':
            insert_piece(db, spec, if_missing=True)
        else:
            insert_frame(db, spec, if_missing=True)
