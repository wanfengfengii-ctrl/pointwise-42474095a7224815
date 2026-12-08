from dataclasses import dataclass

from app.contracts import Problem
from app.layout.snapshots import LayoutInputs


@dataclass(frozen=True)
class RowDimensions:
    widths_mm: tuple[int, ...]
    gap_mm: int


def measure_row(inputs: LayoutInputs, gap_mm):
    if type(gap_mm) is not int or gap_mm < 0:
        raise Problem(400, 'invalid_gap_mm')
    widths = []
    for piece in inputs.pieces:
        if piece.target_face not in inputs.frame.faces:
            raise Problem(409, 'frame_face_conflict', piece_id=piece.spec.piece_id,
                          target_face=piece.target_face, frame_id=inputs.frame.frame_id)
        widths.append(piece.spec.width_mm)
    return RowDimensions(tuple(widths), gap_mm)


def require_release_capacity(inputs: LayoutInputs):
    required = len(inputs.pieces)
    available = len(inputs.frame.clamps)
    if available < required:
        raise Problem(409, 'insufficient_clamps', required=required, available=available)
