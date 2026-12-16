"""Convert tracked image landmarks into editable, fixed-proportion avatar poses."""
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from .rig import Arm, DIGITS, Pose, basis, mix, neutral, pose_joints, hand_joints, unit

POSE_POINTS = {"right": (12, 14, 16), "left": (11, 13, 15)}
CHAINS = ((1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12),
          (13, 14, 15, 16), (17, 18, 19, 20))


@dataclass
class Motion:
    times: list
    frames: list
    provenance: dict
    warnings: dict
    technical: bool = False

    def sample(self, seconds):
        index = int(np.searchsorted(self.times, seconds, side="right") - 1)
        index = max(0, index)
        frame = self.frames[index]
        if frame is None or index + 1 == len(self.frames) or seconds <= self.times[index] + 1e-7:
            return frame
        next_frame = self.frames[index + 1]
        interval = self.times[index + 1] - self.times[index]
        # A dropped timestamp or absent pose defines a gap. Do not hold or invent a pose.
        if next_frame is None or (not self.technical and interval > .15):
            return None
        return mix(frame, next_frame, (seconds - self.times[index]) / interval)

    def save(self, path):
        with path.open("x", encoding="utf-8") as stream:
            json.dump({"version": 1, **asdict(self)}, stream, indent=2)

    @classmethod
    def load(cls, path):
        raw = json.loads(path.read_text(encoding="utf-8"))
        if raw["version"] != 1:
            raise ValueError("Unsupported pose format.")
        times = raw["times"]
        if not times or len(times) != len(raw["frames"]) or times[0] != 0 or not (
                np.isfinite(times).all() and np.all(np.diff(times) > 0)):
            raise ValueError("Pose timestamps must increase strictly from zero.")
        frames = []
        for pose in raw["frames"]:
            if pose is None:
                frames.append(None)
                continue
            arms = {side: Arm(**arm) for side, arm in pose["arms"].items()}
            frames.append(Pose(arms, pose["shift"], pose["body"], pose["face"]))
        return cls(times, frames, raw["provenance"], raw["warnings"], raw.get("technical", False))


def coordinates(landmarks, width, height):
    # MediaPipe image x/z use the image-width scale, y uses image height.
    # Flip MediaPipe z (smaller is closer) for the painter's near-is-positive order.
    return landmarks[:, :3] * [width, height, -width]


def facial_motion(face):
    f = neutral().face
    needed = [1, 13, 14, 33, 133, 362, 263, 159, 145, 386, 374, 105, 334, 61, 291]
    if not np.isfinite(face[needed]).all():
        raise ValueError("facial tracking absent")
    right, left = (face[33]+face[133])/2, (face[362]+face[263])/2
    d = np.linalg.norm((left-right)[:2])
    if d < 5:
        raise ValueError("facial landmarks collapsed")
    mid = (left+right)/2
    eye_line = left - right
    f["roll"] = float(np.clip(np.degrees(np.arctan2(eye_line[1], eye_line[0])), -45, 45))
    f["yaw"] = float(np.clip((face[1, 0]-mid[0])/d * 120, -55, 55))
    f["pitch"] = float(np.clip(((face[1, 1]-mid[1])/d - .55) * 62, -25, 25))
    f["brow"] = float(np.clip(((mid[1] - np.mean(face[[105, 334], 1]))/d - .23) * 4, -1, 1))
    f["mouth"] = float(np.clip(abs(face[14, 1] - face[13, 1])/d * 3, 0, 1))
    f["smile"] = float(np.clip((face[13, 1] - np.mean(face[[61, 291], 1]))/d * 5, -1, 1))
    for side, pair in (("right", (159, 145)), ("left", (386, 374))):
        f[f"blink_{side}"] = float(np.clip(1 - abs(face[pair[0], 1]-face[pair[1], 1])/d * 10, 0, 1))
    return f


def arm_from_track(body, hand, side, scale, warnings):
    shoulder, elbow, wrist = body[list(POSE_POINTS[side])]
    if not np.isfinite(hand).all():
        raise ValueError(f"{side} hand missing or non-finite")
    if np.linalg.norm(hand[0, :2] - wrist[:2]) > .45 * scale:
        raise ValueError(f"{side} hand does not align with the body wrist track")
    forward = hand[[5, 9, 13, 17]].mean(axis=0) - hand[0]
    across = hand[17] - hand[5]
    if np.linalg.norm(forward) < .055 * scale or np.linalg.norm(across) < .04 * scale:
        raise ValueError(f"{side} palm landmarks collapsed")
    palm_basis = basis(across, forward)
    local = palm_basis.copy()
    if side == "left":
        local[:, 2] *= -1
    if abs(local[2, 2]) < .27:
        warnings.append(f"{side} palm edge-on; orientation and digit overlap require review.")
    fingers = []
    for digit, chain in zip(DIGITS, CHAINS):
        directions = np.diff(hand[list(chain)], axis=0)
        if np.min(np.linalg.norm(directions, axis=1)) < .009 * scale:
            raise ValueError(f"{side} {digit} joint chain collapsed")
        local_directions = [local.T @ unit(direction) for direction in directions]
        if any(np.dot(a, b) < -.48 for a, b in zip(local_directions, local_directions[1:])):
            warnings.append(f"{side} {digit} has an extreme bend; verify tracking and contact.")
        fingers.append([direction.tolist() for direction in local_directions])
    # Wrist x/y from detailed hand tracking, wrist depth from the body tracker.
    wrist[:2] = hand[0, :2]
    return Arm(unit(elbow-shoulder).tolist(), unit(wrist-elbow).tolist(),
               Rotation.from_matrix(palm_basis).as_quat().tolist(), fingers)


def retarget(path: Path):
    with np.load(path, allow_pickle=False) as data:
        meta = json.loads(str(data["metadata"]))
        times = data["times"].tolist()
        width, height = meta["width"], meta["height"]
        groups = {name: data[name].copy() for name in ("pose", "right", "left", "face")}
    required = [point for chain in POSE_POINTS.values() for point in chain]
    examples = groups["pose"][:, [12, 11], :]
    visible = np.isfinite(examples).all(axis=(1, 2)) & np.all(examples[:, :, 3] >= .55, axis=1)
    shoulder_tracks = examples[visible, :, :2] * [width, height]
    widths = np.linalg.norm(shoulder_tracks[:, 1] - shoulder_tracks[:, 0], axis=1)
    usable = widths > 12
    if not usable.any():
        raise ValueError("No reliable shoulder reference exists in this motion capture.")
    scale = float(np.percentile(widths[usable], 70))
    center = np.median(shoulder_tracks[usable].mean(axis=1), axis=0)
    frames, audit = [], {}
    for index, _ in enumerate(times):
        raw = groups["pose"][index]
        warnings = []
        try:
            if not np.isfinite(raw[required]).all() or min(raw[required, 3]) < .55:
                raise ValueError("unreliable shoulder, elbow, or wrist tracking")
            body = coordinates(raw, width, height)
            axes = body[11] - body[12]
            hip = body[[23, 24]].mean(axis=0)
            shoulder = body[[11, 12]].mean(axis=0)
            forward_tilt = 0.
            if np.isfinite(raw[[23, 24]]).all() and min(raw[[23, 24], 3]) >= .55:
                axis = hip - shoulder
                forward_tilt = float(np.clip(np.degrees(np.arctan2(axis[2], axis[1])), -22, 22))
            else:
                warnings.append("Hip tracking unreliable; torso pitch unavailable.")
            yaw = float(np.degrees(np.arctan2(-axes[2], axes[0])))
            roll = float(np.clip(np.degrees(np.arctan2(axes[1], axes[0])), -50, 50))
            if abs(yaw) > 60 or axes[0] < .25 * scale:
                raise ValueError("shoulder projection outside supported front-facing capture")
            move = (shoulder[:2] - center) * 216 / scale
            if np.max(np.abs(move)) > 130:
                warnings.append("Large torso translation may leave the canvas.")
            arms = {side: arm_from_track(body, coordinates(groups[side][index], width, height),
                                         side, scale, warnings) for side in POSE_POINTS}
            pose = Pose(arms, [*move.tolist(), 0.], [yaw, forward_tilt, roll],
                        facial_motion(coordinates(groups["face"][index], width, height)))
            contacts = [np.vstack(hand_joints(arms[side], side, pose_joints(pose, side)[-1]))
                        for side in POSE_POINTS]
            offsets = contacts[0][:, None] - contacts[1][None, :]
            if np.any((np.linalg.norm(offsets[:, :, :2], axis=2) < 21) & (abs(offsets[:, :, 2]) < 31)):
                warnings.append("Hands overlap at ambiguous relative depth; inspect contact and ordering.")
        except ValueError as error:
            pose = None
            warnings.append(str(error))
        frames.append(pose)
        if warnings:
            audit[str(index)] = warnings
    audit["global"] = [
        "Monocular z is estimated. Review contact, palm rotation, facial expression and occlusion.",
        "Fixed limb and finger lengths can change exact source contact. Correct the editable pose before approval.",
    ]
    return Motion(times, frames, meta, audit)
