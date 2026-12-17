"""Sequential standalone tracking and camera-aligned isolated hand fitting."""
from dataclasses import dataclass, replace

import cv2
import mediapipe as mp
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

from .extract import timing
from .hand_correction import correct_hand, correction_checks
from .rig import DIGITS, blend_direction, hand_basis, hand_joints
from .static_hand import FOLDED_MAX, FOLDED_MIN, fit_hand, fit_palm, hand_observation, isolated_bounds


@dataclass
class Track:
    images: list
    times: np.ndarray
    fps: float
    clock: str
    video: dict
    still: dict


def track_video(path, side, mirrored, start, end):
    """Process the source in order and independently check the selected burst."""
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    fps = cap.get(cv2.CAP_PROP_FPS)
    frames, times, video, still = [], [], {}, {}
    try:
        with mp.solutions.hands.Hands(max_num_hands=2, min_detection_confidence=.6) as stream, \
                mp.solutions.hands.Hands(static_image_mode=True, max_num_hands=2,
                                         min_detection_confidence=.6) as independent:
            for i in range(end+4):
                ok, frame = cap.read()
                if not ok:
                    break
                if mirrored:
                    frame = cv2.flip(frame, 1)
                frames.append(frame)
                times.append(cap.get(cv2.CAP_PROP_POS_MSEC))
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                result = stream.process(rgb)
                if i >= start-3:
                    video[i] = hand_observation(result, i, frame, side)
                    still[i] = hand_observation(independent.process(rgb), i, frame, side)
    finally:
        cap.release()
    if not (0 <= start < end < len(frames)):
        raise ValueError("The selected dynamic range is outside the decoded video.")
    seconds, clock = timing(times, fps, False)
    expected = seconds[start] + np.arange(end-start+1)/fps
    if not np.allclose(seconds[start:end+1], expected, atol=.001, rtol=0):
        raise ValueError("The frame player requires a constant-rate source window.")
    return Track(frames, seconds, fps, clock, video, still)


def observations(track, start, end, use_still=()):
    chosen = []
    for i in range(start, end+1):
        obs = None if i in use_still else track.video[i]
        method = "video"
        if obs is None:
            obs, method = track.still[i], "independent"
        if obs is None:
            raise ValueError(f"Frame {i} has no reliable same-hand sighting in either pass.")
        chosen.append((obs, method))
    return chosen


def align_tip(arm, side, observed, digit):
    """Allow a small palm adjustment for the drawing finger and visible MCPs."""
    initial = Rotation.from_quat(arm.palm)
    joints = np.array(hand_joints(arm, side, np.zeros(3)))
    local = joints @ hand_basis(arm, side)
    target_tip = observed[1+4*digit+3]
    target_mcp = observed[[5, 9, 13, 17]]

    def loss(delta):
        transform = (Rotation.from_rotvec(delta) * initial).as_matrix()
        if side == "left":
            transform[:, 2] *= -1
        screen = local @ transform.T
        return np.r_[1.4*(screen[digit, -1, :2]-target_tip),
                     (.65*(screen[1:, 0, :2]-target_mcp)).ravel(), delta*36.]

    delta = least_squares(loss, np.zeros(3), bounds=(-.19, .19), max_nfev=15).x
    palm = (Rotation.from_rotvec(delta)*initial).as_quat().tolist()
    return replace(arm, palm=palm), float(np.degrees(np.linalg.norm(delta)))


def reconstruct(chosen, digit, protected):
    scale = float(np.median([fit_palm(obs)[-1] for obs, _ in chosen]))
    folded = [d for d in range(1, len(DIGITS)) if d != digit]
    fits = []
    for obs, _ in chosen:
        arm, _, _ = fit_hand(obs, fixed_scale=scale, extended_digit=digit, folded_digits=folded)
        fits.append(arm)
    estimates = []
    for index, ((obs, method), arm) in enumerate(zip(chosen, fits)):
        # Only damp the non-drawing fingers. The observed wrist and lead
        # finger are left at their source timestamps, including the corners.
        smooth = 0 < index < len(fits)-1 and obs.frame not in protected
        if smooth:
            before, after = fits[index-1].fingers, fits[index+1].fingers
            fingers = [
                chain if d == digit else
                [blend_direction(current, blend_direction(a, b, .5), .14).tolist()
                 for current, a, b in zip(chain, before[d], after[d])]
                for d, chain in enumerate(arm.fingers)
            ]
            arm = replace(arm, fingers=fingers)
        target = (obs.landmarks[:, :2]-obs.landmarks[0, :2])/scale
        arm, turn = align_tip(arm, obs.side, target, digit)
        geom = correction_checks(arm, obs.side, {})
        fixes = []
        if geom["possiblePenetrationRigUnits"]:
            involved = {name for pair in geom["possiblePenetrationRigUnits"] for name in pair.split("/")}
            guide = {"digits": {DIGITS[d]: {"imageWeight": .65, "angleBounds": (FOLDED_MIN, FOLDED_MAX)}
                                for d in folded if DIGITS[d] in involved}}
            if "thumb" in involved:
                guide["digits"]["thumb"] = {"imageWeight": .65}
            if DIGITS[digit] in involved:
                guide["digits"][DIGITS[digit]] = {
                    "imageWeight": 1.45, "angleBounds": ((-28, -22, -8, -8), (28, 38, 28, 24)),
                }
            revised = correct_hand(arm, obs.side, obs.landmarks, scale, guide)
            new_geom = correction_checks(revised, obs.side, guide)
            if sum(new_geom["possiblePenetrationRigUnits"].values()) < sum(geom["possiblePenetrationRigUnits"].values()):
                arm, geom = revised, new_geom
                fixes = list(guide["digits"])
        estimates.append((arm, geom, {"detectionPass": method, "smoothedNonDrawingFingers": smooth,
                                     "palmRefinementDegrees": turn, "clearanceAdjustedDigits": fixes}))
    wrists = np.array([obs.landmarks[0, :2] for obs, _ in chosen])/scale
    wrists = np.column_stack((wrists, np.zeros(len(wrists))))
    bounds = np.array([isolated_bounds(arm, obs.side, wrist)
                       for (obs, _), (arm, _, _), wrist in zip(chosen, estimates, wrists)])
    low, high = bounds[:, 0].min(axis=0), bounds[:, 1].max(axis=0)
    extent = float(max(246., max(high-low)+54.))
    origin = (low+high-extent)/2
    return estimates, wrists, scale, origin, extent
