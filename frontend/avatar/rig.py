"""Anatomical pose model. No Qt or visual materials are used here."""
from dataclasses import dataclass, field

import numpy as np
from scipy.spatial.transform import Rotation

SIDES = ("right", "left")  # Signer's anatomical sides.
DIGITS = ("thumb", "index", "middle", "ring", "little")
UPPER, FOREARM = 157.0, 137.0
BASES = ((-25, 18, 1), (-24, 69, 0), (-6, 76, 0), (13, 72, 0), (30, 62, 0))
LENGTHS = ((28, 22, 18), (35, 21, 16), (39, 25, 17), (36, 23, 15), (29, 18, 13))
RADII = ((15, 12, 10, 8), (11, 9, 8, 6), (11, 9, 8, 6), (10, 9, 8, 6), (9, 8, 7, 5))
# Surface cross-sections are shared with the contact diagnostic.
FINGER_WIDTHS = ((13.6, 10.7, 8.9, 6.6), (9.5, 8.7, 7.5, 6.2),
                 (10, 9.1, 7.8, 6.6), (9.4, 8.4, 7.1, 6.0), (8.5, 7.5, 6.3, 5.3))
ORIGIN = (384, 299, 0)


def unit(vector):
    vector = np.asarray(vector, dtype=float)
    norm = np.linalg.norm(vector)
    if not np.isfinite(norm) or norm < 1e-7:
        raise ValueError("Degenerate joint direction")
    return vector / norm


def basis(across, forward):
    forward = unit(forward)
    normal = unit(np.cross(across, forward))
    return np.column_stack((np.cross(forward, normal), forward, normal))


def orientation(across, forward):
    return Rotation.from_matrix(basis(across, forward)).as_quat().tolist()


@dataclass
class Arm:
    upper: list
    lower: list
    palm: list                 # xyzw quaternion for the across/forward basis.
    fingers: list              # Five chains of three local unit directions.
    layer: float = 0.0         # Optional paint depth offset, in rig units.
    thumb_scale = 1.0


@dataclass
class StaticArm(Arm):
    """An isolated hand can retain a source-specific thumb proportion."""
    thumb_scale: float = 1.0


@dataclass
class Pose:
    arms: dict
    shift: list = field(default_factory=lambda: [0., 0., 0.])
    body: list = field(default_factory=lambda: [0., 0., 0.])  # yaw, pitch, roll in degrees
    face: dict = field(default_factory=lambda: {
        "roll": 0., "yaw": 0., "pitch": 0., "brow": 0., "blink_left": 0.,
        "blink_right": 0., "mouth": 0., "smile": 0.,
    })


def digit_angles(index, spread=0, flex=(0, 0, 0)):
    """Encode editable spread and three incremental joint flexions."""
    bend = np.cumsum(np.clip(flex, [-22, -8, -8], [94, 115, 85]))
    spread = np.clip(spread, -75 if index == 0 else -28, 60 if index == 0 else 28)
    if index == 0:
        spread -= 33
    yaw = np.radians(spread)
    return [[float(np.sin(yaw) * np.cos(pitch)), float(np.cos(yaw) * np.cos(pitch)),
             float(np.sin(pitch))] for pitch in np.radians(bend)]


def hand_basis(arm, side):
    table = Rotation.from_quat(arm.palm).as_matrix()
    if side == "left":
        table[:, 2] *= -1
    return table


def neutral():
    arms = {}
    for side, sign in zip(SIDES, (-1, 1)):
        fingers = [digit_angles(i, spread, (6, 12, 8) if i else (12, 12, 8))
                   for i, spread in enumerate((4, -6, -1, 3, 8))]
        arms[side] = Arm([sign * .28, 1, 0], [-sign * .12, 1, .06],
                         orientation([sign, 0, 0], [-sign * .13, 1, .13]), fingers)
    return Pose(arms)


def body_basis(pose):
    return Rotation.from_euler("YXZ", pose.body, degrees=True).as_matrix()


def pose_joints(pose, side):
    arm = pose.arms[side]
    sign = -1 if side == "right" else 1
    shoulder = np.asarray(ORIGIN) + pose.shift + body_basis(pose) @ [sign * 108, 0, 0]
    elbow = shoulder + unit(arm.upper) * UPPER
    wrist = elbow + constrained_direction(arm.upper, arm.lower, 154) * FOREARM
    return shoulder, elbow, wrist


def blend_direction(a, b, weight):
    a, b = unit(a), unit(b)
    dot = np.clip(np.dot(a, b), -1., 1.)
    if dot > .999:
        return unit((1 - weight) * a + weight * b)
    tangent = b - a * dot
    if np.linalg.norm(tangent) < 1e-7:
        tangent = np.cross(a, np.eye(3)[np.argmin(np.abs(a))])
    turn = np.arccos(dot) * weight
    return a * np.cos(turn) + unit(tangent) * np.sin(turn)


def constrained_direction(reference, requested, limit):
    a, b = unit(reference), unit(requested)
    degrees = np.degrees(np.arccos(np.clip(np.dot(a, b), -1., 1.)))
    return blend_direction(a, b, min(1., limit / degrees)) if degrees else b


def hand_joints(arm, side, wrist):
    transform = hand_basis(arm, side)
    chains = []
    for index, base in enumerate(BASES):
        points = [np.asarray(wrist) + transform @ base]
        previous = digit_angles(index)[0]
        scale = arm.thumb_scale if index == 0 else 1.
        for direction, length, limit in zip(arm.fingers[index], LENGTHS[index], (110, 118, 90)):
            previous = constrained_direction(previous, direction, limit)
            points.append(points[-1] + transform @ previous * (length*scale))
        chains.append(np.array(points))
    return chains


def mix(a, b, weight):
    def linear(x, y):
        return (1 - weight) * x + weight * y

    arms = {}
    if a.arms.keys() != b.arms.keys():
        raise ValueError("Cannot interpolate across missing arm tracking")
    for side in a.arms:
        x, y = a.arms[side], b.arms[side]
        start, end = Rotation.from_quat(x.palm), Rotation.from_quat(y.palm)
        palm = start * Rotation.from_rotvec((start.inv() * end).as_rotvec() * weight)
        fingers = [[blend_direction(u, v, weight).tolist() for u, v in zip(left, right)]
                   for left, right in zip(x.fingers, y.fingers)]
        arms[side] = Arm(blend_direction(x.upper, y.upper, weight).tolist(),
                         blend_direction(x.lower, y.lower, weight).tolist(),
                         palm.as_quat().tolist(), fingers,
                         linear(x.layer, y.layer))
    def angle(x, y):
        return x + weight * ((y-x+180) % 360-180)

    start = body_basis(a)
    turn = Rotation.from_matrix(start.T @ body_basis(b)).as_rotvec()
    body = (Rotation.from_matrix(start) * Rotation.from_rotvec(turn * weight)).as_euler("YXZ", degrees=True)
    face = {key: (angle(a.face[key], b.face[key]) if key in ("roll", "yaw", "pitch")
                  else linear(a.face[key], b.face[key])) for key in a.face}
    return Pose(arms, [linear(x, y) for x, y in zip(a.shift, b.shift)], body.tolist(), face)
