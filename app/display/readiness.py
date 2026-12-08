from dataclasses import dataclass

from app.dispatch.checklists import Checklist
from app.mount.evidence import read_current_installations
from app.mount.install import Installation


@dataclass(frozen=True)
class ReadinessResult:
    verified: tuple[Installation, ...]
    missing_pieces: tuple[str, ...]


def check_readiness(db, checklist: Checklist):
    current = {item.clamp_id: item for item in read_current_installations(db, checklist.frame_id)}
    verified = []
    missing = []
    for line in checklist.lines:
        item = current.get(line.clamp_id)
        expected = (checklist.checklist_id, checklist.frame_id, line.clamp_id,
                    line.piece_id, line.target_face)
        if item is not None:
            actual = (item.checklist_id, item.frame_id, item.clamp_id,
                      item.piece_id, item.actual_face)
            if actual == expected:
                verified.append(item)
                continue
        missing.append(line.piece_id)
    return ReadinessResult(tuple(verified), tuple(missing))
