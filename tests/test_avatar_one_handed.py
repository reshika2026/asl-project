import json

import numpy as np

from frontend.avatar.motion import retarget
from frontend.avatar.rig import hand_joints, neutral, pose_joints


def test_one_handed_retarget_only_relaxes_the_inactive_side(tmp_path):
    reference = neutral()
    shape = (3, 21, 4)
    tracks = {side: np.full(shape, np.nan) for side in reference.arms}
    body = np.full((3, 33, 4), np.nan)
    face = np.full((3, 468, 4), np.nan)
    scale = [768, 768, -768]
    for side, indexes in (("right", (12, 14, 16)), ("left", (11, 13, 15))):
        joints = np.array(pose_joints(reference, side))
        body[:, list(indexes), :3] = joints / scale
        body[:, list(indexes), 3] = .98
        tracks[side][:, 0, :3] = joints[-1] / scale
        tracks[side][:, 1:, :3] = np.vstack(hand_joints(reference.arms[side], side, joints[-1])) / scale
    for index, point in {
        1: (384, 153, -1), 13: (384, 182, 0), 14: (384, 185, 0),
        33: (351, 128, 0), 133: (371, 128, 0), 362: (397, 128, 0), 263: (417, 128, 0),
        159: (360, 124, 0), 145: (360, 132, 0), 386: (408, 124, 0), 374: (408, 132, 0),
        105: (361, 113, 0), 334: (407, 113, 0), 61: (370, 182, 0), 291: (398, 182, 0),
    }.items():
        face[:, index, :3] = np.array(point) / scale
    tracks["left"][1] = np.nan
    body[1, 13, 3] = .2
    tracks["right"][2] = np.nan
    capture = tmp_path / "tracking.npz"
    np.savez(capture, metadata=json.dumps({"width": 768, "height": 768}),
             times=[0, 1/30, 2/30], pose=body, face=face, **tracks)

    strict = retarget(capture, stabilize_tracking=False)
    one_handed = retarget(capture, active_side="right", stabilize_tracking=False)
    assert strict.frames[0] == one_handed.frames[0]
    assert strict.frames[1:] == [None, None]
    assert one_handed.frames[1].arms["right"] == strict.frames[0].arms["right"]
    assert one_handed.frames[1].face == strict.frames[0].face
    assert one_handed.frames[2] is None
    assert "left inactive arm held in a relaxed pose." in one_handed.warnings["1"]
