from app.mount.install import read_installation
from app.mount.occupancy import list_frame_occupancy


def read_current_installations(db, frame_id):
    return tuple(
        read_installation(db, occupancy.mount_id)
        for occupancy in list_frame_occupancy(db, frame_id)
    )
