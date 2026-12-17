"""Fit a single observed hand to the articulated rig and render a wrist cutout."""
from dataclasses import dataclass
from time import perf_counter

import cv2
import mediapipe as mp
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.distance import cdist
from scipy.spatial.transform import Rotation

from . import appearance as skin
from .motion import CHAINS
from .quality import digit_samples, intersections
from .render import Renderer, WRIST
from .rig import Arm, BASES, DIGITS, LENGTHS, StaticArm, basis, constrained_direction, digit_angles, hand_basis, hand_joints, unit
from .surface import Canvas, raster_size, surface

EXTENT = 246.0
ALPHABET_STYLE = "anatomical-v2"
MCP = [5, 9, 13, 17]
CONFIDENCE = .85
STABILITY_LIMIT = .14
FOLDED_MIN = (-18, 34, 74, 0)
FOLDED_MAX = (18, 94, 115, 85)


@dataclass
class Observation:
    frame: int
    image: np.ndarray
    landmarks: np.ndarray
    world: np.ndarray
    side: str
    raw_label: str
    score: float


def hand_observation(result, index, image, side):
    """Normalize one MediaPipe detection to the rig's camera coordinates."""
    if not result.multi_hand_landmarks or len(result.multi_hand_landmarks) != 1:
        return None
    label = result.multi_handedness[0].classification[0]
    # MediaPipe labels assume selfie mirroring. Input here is camera-oriented.
    if {"Left": "right", "Right": "left"}[label.label] != side or label.score < CONFIDENCE:
        return None
    points = np.array([(p.x, p.y, p.z) for p in result.multi_hand_landmarks[0].landmark])
    world = np.array([(p.x, p.y, -p.z) for p in result.multi_hand_world_landmarks[0].landmark])
    if not (np.isfinite(points).all() and np.isfinite(world).all() and
            np.all((points[:, :2] > .02) & (points[:, :2] < .98))):
        return None
    height, width = image.shape[:2]
    return Observation(index, image, points*[width, height, -width], world, side, label.label, label.score)


def sample_video(path, side, mirrored, frame=None):
    """Read only small still bursts. A frame override documents a curated hold."""
    started = perf_counter()
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    try:
        count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not cap.isOpened() or count < 5 or fps <= 0:
            raise ValueError("Reference has no readable video frame range.")
        centers = list(dict.fromkeys(round(f*(count-1)) for f in (.38, .55, .70))) if frame is None else [frame]
        offsets = (-max(1, round(.10*fps)), 0, max(1, round(.10*fps)))
        if any(not 0 <= c+delta < count for c in centers for delta in offsets):
            raise ValueError("Selected zero-based frame needs neighbors on both sides.")
        measured = {}
        with mp.solutions.hands.Hands(static_image_mode=True, max_num_hands=2,
                                      min_detection_confidence=.6) as detector:
            for index in sorted({c+d for c in centers for d in offsets}):
                cap.set(cv2.CAP_PROP_POS_FRAMES, index)
                ok, image = cap.read()
                if not ok or int(cap.get(cv2.CAP_PROP_POS_FRAMES)) != index+1:
                    continue
                if mirrored:
                    image = cv2.flip(image, 1)
                result = detector.process(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
                obs = hand_observation(result, index, image, side)
                if obs is not None:
                    measured[index] = obs
        holds = []
        for center in centers:
            if not all(center+d in measured for d in offsets):
                continue
            frames = [measured[center+d] for d in offsets]
            shapes = [o.landmarks[:, :2]-o.landmarks[0, :2] for o in frames]
            palm = np.linalg.norm(shapes[1][MCP].mean(axis=0))
            if palm < 20:
                continue
            # Wrist-relative XY changes include orientation and shape changes.
            drift = max(np.linalg.norm(neighbor-shapes[1], axis=1).mean()
                        for neighbor in (shapes[0], shapes[2])) / palm
            travel = max(np.linalg.norm(o.landmarks[0, :2]-frames[1].landmarks[0, :2])
                         for o in (frames[0], frames[2])) / palm
            if drift <= STABILITY_LIMIT and travel <= .22:
                holds.append((drift+.25*travel, drift, travel, frames))
        if not holds:
            raise ValueError(f"No stable, in-frame {side} hand burst; {len(measured)} sample frames passed detection checks.")
        _, drift, travel, frames = min(holds, key=lambda hold: hold[0])
        obs = frames[1]
        return obs, {"frame": obs.frame, "timeSeconds": obs.frame/fps, "sourceFPS": fps,
                     "sourceFrameCount": count, "testedFrames": len({c+d for c in centers for d in offsets}),
                     "stableCenters": len(holds), "burstFrames": [o.frame for o in frames],
                     "handednessScores": [o.score for o in frames], "shapeDriftPalmLengths": drift,
                     "wristTravelPalmLengths": travel, "seconds": perf_counter()-started}
    finally:
        cap.release()


def palm_basis(points):
    return basis(points[17]-points[5], points[MCP].mean(axis=0)-points[0])


def refine_contact(arm, side, observed):
    """Resolve deep crossings through small spread changes, preserving finger curl."""
    collisions = list(intersections(arm, side, np.zeros(3)))
    pairs = [(DIGITS.index(a), DIGITS.index(b)) for a, b in collisions if a != "thumb"]
    if not pairs:
        return arm
    digits = sorted({digit for pair in pairs for digit in pair})
    wrist = np.zeros(3)

    def candidate(angles):
        fingers = arm.fingers.copy()
        for digit, angle in zip(digits, angles):
            fingers[digit] = Rotation.from_euler("z", angle, degrees=True).apply(fingers[digit]).tolist()
        return Arm(arm.upper, arm.lower, arm.palm, fingers)

    def residual(angles):
        adjusted = candidate(angles)
        joints = np.vstack(hand_joints(adjusted, side, wrist))
        centers, widths = digit_samples(adjusted, side, wrist)
        contact = []
        for a, b in pairs:
            intrusion = .70*(widths[a,:,None]+widths[b,None,:])-cdist(centers[a], centers[b])-1.5
            intrusion[:4,:4] = 0
            contact.extend(np.maximum(0, intrusion).ravel())
        return np.r_[(joints[:, :2]-observed[1:, :2]).ravel(), angles*.7, np.array(contact)*4]

    angles = least_squares(residual, np.zeros(len(digits)), bounds=(-8, 8), max_nfev=28).x
    adjusted = candidate(angles)
    if len(list(intersections(adjusted, side, wrist))) >= len(collisions):
        return arm
    return adjusted


def fit_palm(obs, fixed_scale=None):
    """Fit fixed-proportion digit chains to image-plane joints with a depth prior."""
    image = obs.landmarks-obs.landmarks[0]
    world = obs.world-obs.world[0]
    initial = palm_basis(world)
    image_basis = palm_basis(image)
    roots = np.array(BASES[1:])
    expected = roots @ initial.T
    # Use observed MCP layout to refine world-landmark orientation/scale.
    scale0 = np.linalg.norm(image[MCP, :2]) / np.linalg.norm(expected[:, :2])

    def palm_loss(values):
        rot = Rotation.from_rotvec(values[:3]).as_matrix() @ initial
        scale = fixed_scale if fixed_scale is not None else scale0*np.exp(values[3])
        error = ((roots @ rot.T)[:, :2]*scale-image[MCP, :2])/scale0
        return np.r_[error.ravel(), values[:3]*14, values[3:]*18]

    limit = [.44]*3 + ([] if fixed_scale is not None else [.32])
    fit = least_squares(palm_loss, np.zeros(len(limit)), bounds=(-np.asarray(limit), limit))
    rotation = Rotation.from_rotvec(fit.x[:3]).as_matrix() @ initial
    scale = fixed_scale if fixed_scale is not None else scale0*np.exp(fit.x[3])
    return initial, image_basis, rotation, scale


def fit_hand(obs, *, fixed_scale=None, extended_digit=None, folded_digits=()):
    """Fit fixed-proportion digit chains to image-plane joints with a depth prior."""
    image = obs.landmarks-obs.landmarks[0]
    world = obs.world-obs.world[0]
    roots = np.array(BASES[1:])
    initial, image_basis, rotation, scale = fit_palm(obs, fixed_scale)
    local = rotation.copy()
    world_basis = initial.copy()
    if obs.side == "left":
        local[:, 2] *= -1
        world_basis[:, 2] *= -1
    observed = image / scale
    # World landmark depth anchors a solution where projected fingers overlap.
    world_scale = np.linalg.norm(roots) / np.linalg.norm(world[MCP])
    estimated_depth = (world @ world_basis @ local.T)[:, 2] * world_scale
    targets = observed.copy()
    targets[:, 2] = .55*estimated_depth + .45*observed[:, 2]
    fingers = []
    for index, chain in enumerate(CHAINS):
        directions = np.array([unit(d) for d in np.diff(world[list(chain)] @ world_basis, axis=0)])
        base, lengths = np.array(BASES[index]), np.array(LENGTHS[index])

        def loss(chain_dirs):
            # Retain the same angular limits used by the actual renderer rig.
            previous = digit_angles(index)[0]
            bounded = []
            for direction, limit in zip(chain_dirs, (110, 118, 90)):
                previous = constrained_direction(previous, direction, limit)
                bounded.append(previous)
            joints = (base + np.cumsum(np.array(bounded)*lengths[:, None], axis=0)) @ local.T
            diff = (joints-targets[list(chain)[1:]])*[1, 1, .27]
            if index == extended_digit:
                diff[-1, :2] *= 1.6
            return np.r_[diff.ravel(), ((bounded-directions)*6).ravel()]

        if index:
            # A shared bend plane keeps the distal segments anatomically aligned.
            yaw = np.clip(np.degrees(np.arctan2(*directions[0, :2])), -27.9, 27.9)
            yaw_rad = np.radians(yaw)
            longitudinal = np.array([np.sin(yaw_rad), np.cos(yaw_rad)])
            angles = np.degrees(np.unwrap(np.arctan2(directions[:, 2], directions[:, :2] @ longitudinal)))
            ranges = np.array([[-28, -22, -8, -8], [28, 94, 115, 85]])
            if index == extended_digit:
                ranges[1, 1:] = (38, 28, 24)
            if index in folded_digits:
                ranges = np.array([FOLDED_MIN, FOLDED_MAX])
            initial_angles = np.clip(np.r_[yaw, np.diff(np.r_[0, angles])], ranges[0]+.01, ranges[1]-.01)
            result = least_squares(lambda v: loss(digit_angles(index, v[0], v[1:])),
                                   initial_angles, bounds=ranges, max_nfev=65)
            fingers.append(digit_angles(index, result.x[0], result.x[1:]))
        else:
            # The opposable thumb requires a separate three-dimensional bend.
            def thumb(delta):
                return np.array([unit(d+off) for d, off in zip(directions, delta.reshape(3, 3))])

            result = least_squares(lambda v: np.r_[loss(thumb(v)), v*2],
                                   np.zeros(9), bounds=(-.85, .85), max_nfev=75)
            fingers.append(thumb(result.x).tolist())

    arm = Arm(local[:, 1].tolist(), local[:, 1].tolist(), Rotation.from_matrix(rotation).as_quat().tolist(), fingers)
    arm = refine_contact(arm, obs.side, observed)
    agreement = float(image_basis[:, 2] @ initial[:, 2])
    review = fit_diagnostics(arm, obs, scale, agreement)
    if fixed_scale is None and review["meanJointErrorPalmLengths"] > .20:
        raise ValueError("Projected rig joints disagree with the source by over 20% of palm length.")
    return arm, scale, review


def fit_diagnostics(arm, obs, scale, agreement):
    """Measure projection error independently of the choice of fit."""
    image = obs.landmarks-obs.landmarks[0]
    predicted = np.vstack(hand_joints(arm, obs.side, np.zeros(3)))
    errors = np.linalg.norm(predicted[:, :2]*scale-image[1:, :2], axis=1)
    flags = [f"Possible digit contact: {a}/{b}" for a,b in intersections(arm, obs.side, np.zeros(3))]
    if agreement < .70:
        flags.append("Image and world landmark models disagree on palm orientation.")
    palm_length = np.linalg.norm(image[MCP, :2].mean(axis=0))
    return {"meanJointErrorPixels": float(errors.mean()), "maxJointErrorPixels": float(errors.max()),
            "meanJointErrorPalmLengths": float(errors.mean()/palm_length),
            "palmNormalTowardCamera": float(hand_basis(arm, obs.side)[2, 2]),
            "imageWorldPalmNormalAgreement": agreement, "flags": flags}


def load_static_arm(data):
    """Read both original and corrected static pose sidecars."""
    forward = Rotation.from_quat(data["palm"]).as_matrix()[:, 1].tolist()
    return StaticArm(forward, forward, data["palm"], data["fingers"],
                     thumb_scale=data.get("thumbScale", 1.))


def isolated_bounds(arm, side, wrist):
    across, forward, _ = hand_basis(arm, side).T
    points = wrist + np.array([-25., -24., -19., 0.])[:, None]*forward
    chains = np.vstack(hand_joints(arm, side, wrist))
    frame = np.vstack((chains, points, wrist+41*across+45*forward, wrist-41*across+45*forward))
    return frame[:, :2].min(axis=0), frame[:, :2].max(axis=0)


def isolated_canvas(arm, side, size, *, wrist=None, origin=None, extent=EXTENT, style="classic"):
    """Rasterize the same palm/digit surfaces with a short beveled wrist cut."""
    wrist = np.zeros(3) if wrist is None else np.asarray(wrist)
    across, forward, normal = hand_basis(arm, side).T
    points = wrist + np.array([-25., -24., -19., 0.])[:, None]*forward
    if origin is None:
        lo, hi = isolated_bounds(arm, side, wrist)
        if max(hi-lo) > extent-34:
            raise ValueError("Static hand would exceed the fixed preview framing.")
        origin = (lo+hi-extent)/2
    if style in ("anatomical", "anatomical-v1", ALPHABET_STYLE):
        from .anatomical_hand import anatomical_canvas
        canvas = anatomical_canvas(arm, side, size, origin=origin, extent=extent, wrist=wrist,
                                   v2=style != "anatomical-v1")
        return canvas, origin
    if style != "classic":
        raise ValueError(f"Unknown isolated hand style: {style}")
    canvas = Canvas(raster_size(size), extent, origin)
    vertices, normals = surface(points, np.tile(across, (4, 1)), np.tile(normal, (4, 1)),
                                [0.15, 13.4, 14.1, WRIST[0]], [0.15, 8.5, 9.2, WRIST[1]])
    canvas.rings(vertices, normals, skin.SKIN, skin_part=1+(side == "left"))
    Renderer.draw_hand(canvas, arm, side, wrist)
    return canvas, origin


def isolated_image(arm, side, size, **camera):
    canvas, origin = isolated_canvas(arm, side, size, **camera)
    return canvas.image(size), origin
