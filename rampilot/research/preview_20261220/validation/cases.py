"""Additional cases selected by contiguous validity and yaw, blind to controller outputs."""

import closed

if __name__ == "__main__":
    groups = [
        ("46b", range(96, 99), [(56905.63, 56915.63, 1)]),
        ("462", range(38, 41), [(55158.58, 55168.58, 1)]),
        ("462", range(35, 38), [(15842, 0, 0)]),
        ("46b", range(109, 112), [(91087, 0, 0)]),
    ]
    for g in groups:
        closed.prep(g)
