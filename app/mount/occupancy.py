from dataclasses import astuple, dataclass


@dataclass(frozen=True)
class ClampOccupancy:
    frame_id: str
    clamp_id: str
    mount_id: str


def create_occupancy_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS clamp_occupancy (
        frame_id TEXT NOT NULL,
        clamp_id TEXT NOT NULL,
        mount_id TEXT NOT NULL UNIQUE REFERENCES installations(mount_id),
        PRIMARY KEY (frame_id, clamp_id)
    )''')


def read_occupancy(db, frame_id, clamp_id):
    row = db.execute('SELECT * FROM clamp_occupancy WHERE frame_id = ? AND clamp_id = ?',
                     (frame_id, clamp_id)).fetchone()
    return ClampOccupancy(**dict(row)) if row else None


def list_frame_occupancy(db, frame_id):
    rows = db.execute('SELECT * FROM clamp_occupancy WHERE frame_id = ? ORDER BY clamp_id', (frame_id,))
    return tuple(ClampOccupancy(**dict(row)) for row in rows)


def occupy_clamp(db, occupancy):
    db.execute('INSERT INTO clamp_occupancy VALUES (?, ?, ?)', astuple(occupancy))


def release_current_mount(db, frame_id, clamp_id, mount_id):
    cursor = db.execute('''DELETE FROM clamp_occupancy
                           WHERE frame_id = ? AND clamp_id = ? AND mount_id = ?''',
                        (frame_id, clamp_id, mount_id))
    return cursor.rowcount == 1
