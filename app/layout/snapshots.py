from dataclasses import dataclass

from app.contracts import Problem, face, label, object_body
from app.materials.frames import read_frame
from app.materials.pieces import PieceSpec, read_piece


@dataclass(frozen=True)
class PieceSnapshot:
    spec: PieceSpec
    target_face: str


@dataclass(frozen=True)
class FrameSnapshot:
    frame_id: str
    inner_width_mm: int
    faces: tuple[str, ...]
    clamps: tuple[str, ...]


@dataclass(frozen=True)
class LayoutInputs:
    frame: FrameSnapshot
    pieces: tuple[PieceSnapshot, ...]


def capture_layout_inputs(db, payload):
    frame_id = label(payload.get('frame_id'), 'frame_id')
    raw_pieces = payload.get('pieces')
    if not isinstance(raw_pieces, list) or not raw_pieces:
        raise Problem(400, 'invalid_layout_pieces')
    ordered_intent = []
    seen = set()
    for raw in raw_pieces:
        item = object_body(raw, 'pieces[]')
        piece_id = label(item.get('piece_id'), 'pieces[].piece_id')
        if piece_id in seen:
            raise Problem(400, 'duplicate_layout_piece', piece_id=piece_id)
        seen.add(piece_id)
        ordered_intent.append((piece_id, face(item.get('target_face'), 'pieces[].target_face')))
    frame = read_frame(db, frame_id)
    if frame is None:
        raise Problem(404, 'unknown_frame', frame_id=frame_id)
    pieces = []
    for piece_id, target_face in ordered_intent:
        piece = read_piece(db, piece_id)
        if piece is None:
            raise Problem(404, 'unknown_piece', piece_id=piece_id)
        pieces.append(PieceSnapshot(piece, target_face))
    copied_frame = FrameSnapshot(frame.frame_id, frame.inner_width_mm, frame.faces, frame.clamps)
    return LayoutInputs(copied_frame, tuple(pieces))
