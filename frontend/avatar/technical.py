"""Authored mechanical poses. These fixtures do not encode ASL."""
from copy import deepcopy

from scipy.spatial.transform import Rotation

from .rig import digit_angles, neutral, orientation

HAND_TESTS = {
    "open": "Open palm", "back": "Back of hand", "side": "Side-facing hand",
    "fist": "Closed fist", "extension": "Independent index",
    "opposition": "Thumb opposition", "cross": "Overlapping fingers",
}

def hand_test(kind):
    hand = neutral().arms["right"]
    hand.palm = orientation([-1, 0, 0], [0, -1, 0])
    hand.fingers = [digit_angles(i, s, (3, 4, 3)) for i, s in enumerate((-5, -12, -3, 5, 13))]
    if kind in ("back", "side"):
        rotation = Rotation.from_euler("y", 167 if kind == "back" else 77, degrees=True)
        hand.palm = (rotation * Rotation.from_quat(hand.palm)).as_quat().tolist()
    if kind in ("fist", "extension", "opposition", "cross"):
        for i in range(1, 5):
            flex = (65+i*4, 93, 45) if kind in ("fist", "extension") else (9, 15, 12)
            hand.fingers[i] = digit_angles(i, (i-2.5)*3, flex)
        hand.fingers[0] = digit_angles(0, 21, (27, 28, 36))
    if kind == "extension":
        hand.fingers[1] = digit_angles(1, -7)
    if kind in ("fist", "extension", "opposition"):
        hand.palm = (Rotation.from_euler("xy", [-18, 28], degrees=True) *
                     Rotation.from_quat(hand.palm)).as_quat().tolist()
    if kind == "opposition":
        hand.fingers[0] = digit_angles(0, 44, (25, 26, 35))
        hand.fingers[1] = digit_angles(1, -21, (61, 66, 23))
    if kind == "cross":
        hand.fingers[1] = digit_angles(1, 24, (-14, 8, 8))
        hand.fingers[2] = digit_angles(2, -17, (29, 9, 5))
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
    timeline = [(0., neutral()), (.24, neutral())]
    for index, kind in enumerate(HAND_TESTS):
        time = .93+index*.84
        pose = articulation(kind)
        if kind == "fist":
            stage = deepcopy(pose)
            stage.arms["right"].fingers[0] = hand_test("open").fingers[0]
            timeline.append((time-.27, stage))
        if kind == "cross":
            stage = articulation("open")
            stage.arms["right"].fingers[2] = digit_angles(2, -10, (32, 12, 4))
            timeline.append((time-.40, stage))
        timeline.extend(((time, pose), (time+.26, pose)))
    two_hands = overlap()
    enter = deepcopy(two_hands)
    enter.arms["left"].fingers[0] = hand_test("open").fingers[0]
    timeline.extend(((6.85, enter), (7.15, two_hands), (7.50, two_hands), (7.75, enter),
                     (8.45, neutral()), (8.65, neutral())))
    return timeline


def articulation(kind):
    pose = bent()
    sample = hand_test(kind)
    arm = pose.arms["right"]
    rotation = Rotation.from_euler("z", 13, degrees=True)
    arm.palm = (rotation * Rotation.from_quat(sample.palm)).as_quat().tolist()
    arm.fingers = sample.fingers
    return pose
