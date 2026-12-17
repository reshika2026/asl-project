"""Refine a static fit with authored palm-local targets and 3D digit contacts."""
from itertools import combinations

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.distance import cdist
from scipy.spatial.transform import Rotation

from .quality import T, digit_samples
from .rig import Arm, BASES, DIGITS, LENGTHS, StaticArm, digit_angles, hand_basis, hand_joints

THUMB_START = np.array(digit_angles(0)[0])


def sample_chain(joints, station):
    """Read a fractional phalanx position, from 0 (root) to 3 (tip)."""
    segment = min(int(station), 2)
    weight = station - segment
    return (1 - weight)*joints[segment] + weight*joints[segment+1]


def angles_for_chain(chain, digit):
    if digit == 0:
        return np.degrees(np.column_stack((
            np.arctan2(chain[:, 0], chain[:, 1]), np.arcsin(chain[:, 2])
        ))).ravel()
    # Curl can pass vertical, so recover the bend plane from its lateral
    # orientation before reading incremental joint flexions.
    spread = np.arctan2(chain[0, 0], chain[0, 1])
    if abs(spread) > np.pi/2:
        spread -= np.copysign(np.pi, spread)
    axis = [np.sin(spread), np.cos(spread)]
    pitch = np.unwrap(np.arctan2(chain[:, 2], chain[:, :2] @ axis))
    return np.degrees(np.r_[spread, np.diff(np.r_[0, pitch])])


def thumb_chain(angles):
    yaw, pitch = np.radians(angles.reshape(3, 2)).T
    return np.column_stack((np.sin(yaw)*np.cos(pitch), np.cos(yaw)*np.cos(pitch), np.sin(pitch)))


def contacts(joints, specifications):
    for first, station_a, second, station_b, gap in specifications:
        a = sample_chain(joints[DIGITS.index(first)], station_a)
        b = sample_chain(joints[DIGITS.index(second)], station_b)
        yield float(np.linalg.norm(a-b)), gap


def clearance(centers, radii, first, second):
    # Approximate the renderer's elliptical cross-sections with the pad
    # depths. The shallow root web is part of the palm mesh.
    overlap = .81*(radii[first, :, None]+radii[second, None, :])-cdist(centers[first], centers[second])
    overlap[:4, :4] = 0
    return overlap


def correct_hand(arm, side, landmarks, scale, guide):
    """Keep the fit as a prior while resolving specified ambiguous geometry."""
    names = guide["digits"]
    digits = [DIGITS.index(name) for name in names]
    palm = (Rotation.from_quat(arm.palm) *
            Rotation.from_rotvec(guide.get("palmRotationDegrees", [0., 0., 0.]), degrees=True))
    rotation = Arm(arm.upper, arm.lower, palm.as_quat().tolist(), arm.fingers)
    transform = hand_basis(rotation, side)
    original = np.array(hand_joints(arm, side, np.zeros(3))) @ hand_basis(arm, side)
    directions = np.diff(original, axis=1) / np.asarray(LENGTHS)[..., None]
    observed = ((landmarks[1:, :2]-landmarks[0, :2])/scale).reshape(5, 4, 2)
    original_image = (original @ hand_basis(arm, side).T)[..., :2]
    original_image_error = np.linalg.norm(original_image-observed, axis=-1)
    # Large landmark outliers have weaker influence, as do explicitly
    # occluded chains. Authored targets constrain those chains in palm space.
    weights = np.clip(10./np.maximum(original_image_error, 1.e-3), .3, 1.)
    thumb_scale = guide.get("thumbScale", 1.)
    if not .9 <= thumb_scale <= 1.18:
        raise ValueError("Thumb proportion is outside the static rig's calibration range.")
    lengths = np.array(LENGTHS, dtype=float)
    lengths[0] *= thumb_scale
    slices, seed, low, high, priors = {}, [], [], [], []
    for digit, spec in zip(digits, names.values()):
        angles = angles_for_chain(directions[digit], digit)
        if "joints" in spec and digit == 0:
            thumb = np.diff(np.vstack((BASES[0], spec["joints"])), axis=0)
            angles = angles_for_chain(thumb / np.linalg.norm(thumb, axis=1)[:, None], 0)
        angles = spec.get("angles", angles)
        start = len(seed)
        seed.extend(angles)
        slices[digit] = slice(start, len(seed))
        priors.extend(([.035, .06]*3 if digit == 0 else [.13, .10, .08, .07]))
        if "angleBounds" in spec:
            lower, upper = spec["angleBounds"]
            low.extend(lower)
            high.extend(upper)
        elif digit == 0:
            low.extend([-115, -35]*3)
            high.extend([115, 85]*3)
        else:
            low.extend([-28, -22, -8, -8])
            high.extend([28, 94, 115, 85])
    seed = np.clip(seed, np.array(low)+1.e-5, np.array(high)-1.e-5)
    radii = digit_samples(arm, side, np.zeros(3))[1]
    pairs = [(a, b) for a, b in combinations(range(5), 2) if a in digits or b in digits]
    specifications = guide.get("contacts", [])
    crossing = guide.get("crossing")

    def chains(values):
        joints = original.copy()
        result = directions.copy()
        for digit in digits:
            angles = values[slices[digit]]
            result[digit] = thumb_chain(angles) if digit == 0 else digit_angles(digit, angles[0], angles[1:])
            joints[digit, 1:] = BASES[digit]+np.cumsum(
                result[digit]*lengths[digit, :, None], axis=0)
        return joints, result

    def residual(values):
        joints, result = chains(values)
        screen = joints @ transform.T
        errors = [(values-seed)*priors]
        for digit, spec in zip(digits, names.values()):
            factor = spec.get("imageWeight", .6)
            projection = (screen[digit, 1:, :2]-observed[digit, 1:])*weights[digit, 1:, None]*factor
            projection[-1] *= spec.get("tipWeight", 1.)
            errors.append(projection.ravel())
            if "joints" in spec:
                errors.append(((joints[digit, 1:]-spec["joints"])*spec.get("targetWeight", 1.)).ravel())
        if 0 in digits:
            thumb = result[0]
            cosines = np.vstack((THUMB_START, thumb[:-1]))*thumb
            bends = np.degrees(np.arccos(np.clip(cosines.sum(axis=1), -1., 1.)))
            errors.append(np.maximum(0, bends-[110, 92, 78])*4)
        centers = (joints[:, :-1, None]*(1-T)+joints[:, 1:, None]*T).reshape(5, -1, 3)
        for a, b in pairs:
            errors.append(np.maximum(0, clearance(centers, radii, a, b)-.35).ravel()*4.5)
        errors.append(np.array([distance-gap for distance, gap in contacts(joints, specifications)])*3)
        if crossing:
            # Measure the crossing in the source camera view. Local x
            # supplies the horizontal sign independently of handedness.
            axis = transform[:2, 0] / np.linalg.norm(transform[:2, 0])
            front = sample_chain(screen[1], crossing["indexStation"])
            back = sample_chain(screen[2], crossing["middleStation"])
            swapped = (screen[1, -1, :2]-screen[2, -1, :2]) @ axis
            errors.append(np.array([(front[:2]-back[:2]) @ axis,
                                    min(0., front[2]-back[2]-crossing["depth"]),
                                    min(0., swapped-crossing["tipSeparation"])])*2.8)
        return np.concatenate(errors)

    solution = least_squares(residual, seed, bounds=(low, high), max_nfev=100)
    _, fingers = chains(solution.x)
    # The isolated wrist follows the corrected palm frame.
    forward = transform[:, 1].tolist()
    return StaticArm(forward, forward, rotation.palm, fingers.tolist(), thumb_scale=thumb_scale)


def correction_checks(arm, side, guide):
    joints = np.array(hand_joints(arm, side, np.zeros(3)))
    centers, radii = digit_samples(arm, side, np.zeros(3))
    overlap = {}
    for a, b in combinations(range(5), 2):
        intrusion = float(clearance(centers, radii, a, b).max())
        if intrusion > 2.:
            overlap[f"{DIGITS[a]}/{DIGITS[b]}"] = round(intrusion, 2)
    rotation = hand_basis(arm, side)
    local = joints @ rotation
    segments = np.diff(local, axis=1)
    segments /= np.linalg.norm(segments, axis=2, keepdims=True)
    previous = np.concatenate((np.array([digit_angles(i)[0] for i in range(5)])[:, None],
                               segments[:, :-1]), axis=1)
    bends = np.degrees(np.arccos(np.clip((segments*previous).sum(axis=2), -1., 1.)))
    checks = {
        "possiblePenetrationRigUnits": overlap,
        "jointBendDegrees": dict(zip(DIGITS, bends.round(1).tolist())),
        "palmNormalXYZ": rotation[:, 2].round(4).tolist(),
        "contacts": [{"digits": [a, b], "stations": [station_a, station_b],
                      "measuredCenterDistance": round(distance, 2), "targetCenterDistance": target}
                     for (a, station_a, b, station_b, _), (distance, target) in
                     zip(guide.get("contacts", []), contacts(local, guide.get("contacts", [])))],
    }
    if crossing := guide.get("crossing"):
        axis = rotation[:2, 0] / np.linalg.norm(rotation[:2, 0])
        front = sample_chain(joints[1], crossing["indexStation"])
        back = sample_chain(joints[2], crossing["middleStation"])
        checks["crossing"] = {
            "baseOrder": float((joints[1, 0, :2]-joints[2, 0, :2]) @ axis),
            "tipOrder": float((joints[1, -1, :2]-joints[2, -1, :2]) @ axis),
            "indexInFrontAtCrossing": float(front[2]-back[2]),
        }
    return checks
