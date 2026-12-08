from app.contracts import Problem
from app.dispatch.checklists import find_checklist_line


def inspect_mount_request(checklist, piece_id, clamp_id, actual_face):
    line = find_checklist_line(checklist, piece_id)
    if line is None:
        raise Problem(409, 'piece_off_checklist', piece_id=piece_id)
    if line.clamp_id != clamp_id:
        raise Problem(409, 'wrong_clamp', piece_id=piece_id, expected_clamp_id=line.clamp_id)
    if line.target_face != actual_face:
        raise Problem(409, 'wrong_face', piece_id=piece_id, expected_face=line.target_face)
    return checklist.frame_id, line.clamp_id
