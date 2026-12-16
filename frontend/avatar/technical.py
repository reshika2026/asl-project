"""Authored mechanical poses. These fixtures do not encode ASL."""
from copy import deepcopy

from scipy.spatial.transform import Rotation

from .rig import digit_angles, neutral, orientation


def hand_test(kind):
    hand = neutral().arms["right"]
    hand.palm = orientation([-1, 0, 0], [0, -1, 0])
    hand.fingers = [digit_angles(i, s) for i, s in enumerate((-10, -12, -3, 5, 13))]
    if kind in ("back", "side"):
        rotation = Rotation.from_euler("y", 180 if kind == "back" else 83, degrees=True)
        hand.palm = (rotation * Rotation.from_quat(hand.palm)).as_quat().tolist()
    if kind in ("fist", "extension", "opposition", "cross"):
        for i in range(1, 5):
            flex = (73, 94, 58) if kind in ("fist", "extension") else (9, 15, 12)
            hand.fingers[i] = digit_angles(i, (i - 2.5) * 2, flex)
        hand.fingers[0] = digit_angles(0, 60, (34, 31, 19))
    if kind == "extension":
        hand.fingers[1] = digit_angles(1, -7)
    if kind == "opposition":
        hand.fingers[0] = digit_angles(0, 30, (31, 33, 42))
        hand.fingers[1] = digit_angles(1, -22, (83, 66, 12))
    if kind == "cross":
        hand.fingers[1] = digit_angles(1, 25, (1, 11, 6))
        hand.fingers[2] = digit_angles(2, -19, (23, 5, 7))
    return hand


def bent():
    pose = neutral()
    pose.arms["right"] = hand_test("back")
    arm = pose.arms["right"]
    arm.upper = [-.71, .67, .13]
    arm.lower = [.38, -.87, .36]
    arm.palm = orientation([.72, -.23, .7], [.26, -.95, .16])
    pose.face.update(roll=-8, yaw=9, brow=.35)
    return pose


def overlap():
    pose = bent()
    right = pose.arms["right"]
    right.upper = [-.48, .8, .05]
    right.lower = [.98, -.46, .46]
    right.palm = orientation([.16, .96, .05], [.97, -.29, .06])
    left = pose.arms["left"]
    left.upper = [.47, .83, .06]
    left.lower = [-.94, -.39, .61]
    left.palm = orientation([-.18, .95, .13], [-.96, -.27, .05])
    left.fingers = deepcopy(hand_test("fist").fingers)
    left.layer = 20
    pose.face.update(roll=4, yaw=-9, mouth=.23)
    return pose


def sequence():
    end = bent()
    end.arms["right"].palm = orientation([-.91, -.18, .38], [.24, -.97, .08])
    end.arms["right"].fingers = hand_test("extension").fingers
    return [(0., neutral()), (.75, bent()), (1.5, end), (2.25, overlap()), (3.1, neutral())]
