"""Pose diagnostics. Flag high-confidence geometry problems for manual review."""
from itertools import combinations

import numpy as np
from scipy.spatial.distance import cdist

from .rig import DIGITS, FINGER_WIDTHS, hand_basis, hand_joints, pose_joints, unit

# Include the segment interiors so a crossing can be detected between joints.
T = np.linspace(0, 1, 7)[None, :, None]
PAIRS = tuple(combinations(range(5), 2))


def digit_samples(arm, side, wrist):
    joints = np.array(hand_joints(arm, side, wrist))
    centers = joints[:, :-1, None] * (1-T) + joints[:, 1:, None]*T
    widths = np.asarray(FINGER_WIDTHS)
    radii = widths[:, :-1, None]*(1-T[..., 0]) + widths[:, 1:, None]*T[..., 0]
    return centers.reshape(5, -1, 3), radii.reshape(5, -1)


def intersections(arm, side, wrist):
    points, widths = digit_samples(arm, side, wrist)
    for a, b in PAIRS:
        distance = cdist(points[a], points[b])
        # The bones at the webs are naturally close. Flag deep penetration
        # farther along a digit; allow ordinary surface contact.
        intrusion = (widths[a, :, None] + widths[b, None, :]) * .70 - distance
        intrusion[:4, :4] = 0
        if np.max(intrusion) > 2.:
            yield DIGITS[a], DIGITS[b]


def pose_issues(pose):
    hands = []
    for side, arm in pose.arms.items():
        _, _, wrist = pose_joints(pose, side)
        for a, b in intersections(arm, side, wrist):
            yield f"{side} {a}/{b}: possible finger penetration"
        if np.dot(unit(arm.upper), unit(arm.lower)) < np.cos(np.radians(153.5)):
            yield f"{side} elbow: flexion reaches the rig limit"
        palm_forward = hand_basis(arm, side)[:, 1]
        if np.dot(unit(arm.lower), palm_forward) < np.cos(np.radians(96)):
            yield f"{side} wrist: extreme flexion or ambiguous orientation"
        centers, widths = digit_samples(arm, side, wrist)
        hands.append((side, centers, widths))
    if len(hands) == 2:
        (side_a, a, aw), (side_b, b, bw) = hands
        distance = cdist(a.reshape(-1, 3), b.reshape(-1, 3))
        radii = aw.reshape(-1, 1) + bw.ravel()
        # Look for centerlines that pass unusually close in raw rig space.
        # The optional layer offsets change drawing order, not physical clearance.
        clearance = distance - .35*radii
        if clearance.min() < -2:
            i, j = np.unravel_index(np.argmin(clearance), clearance.shape)
            first, second = DIGITS[i//a.shape[1]], DIGITS[j//b.shape[1]]
            yield f"Both hands: possible digit intersection ({side_a} {first} / {side_b} {second})"
        elif np.any(distance < radii * .65):
            yield "Both hands: possible contact or ambiguous relative depth"
