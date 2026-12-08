from dataclasses import dataclass

from app.contracts import Problem
from app.layout.dimensions import RowDimensions
from app.layout.snapshots import LayoutInputs


@dataclass(frozen=True)
class PiecePlacement:
    piece_id: str
    target_face: str
    start_mm: int
    end_mm: int


@dataclass(frozen=True)
class RowPlacement:
    lines: tuple[PiecePlacement, ...]
    total_width_mm: int


def place_in_order(inputs: LayoutInputs, dimensions: RowDimensions):
    lines = []
    right = 0
    for piece, width in zip(inputs.pieces, dimensions.widths_mm, strict=True):
        start = right + dimensions.gap_mm if lines else 0
        right = start + width
        lines.append(PiecePlacement(piece.spec.piece_id, piece.target_face, start, right))
    if right > inputs.frame.inner_width_mm:
        raise Problem(409, 'layout_too_wide', total_width_mm=right,
                      inner_width_mm=inputs.frame.inner_width_mm)
    return RowPlacement(tuple(lines), right)
