"""Offline MediaPipe Holistic extraction from a caller-authorized recording."""
import hashlib
import json
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np

SHAPES = {"pose": 33, "world": 33, "right": 21, "left": 21, "face": 468}


def landmarks(packet, length, confidence=False):
    result = np.full((length, 4), np.nan, dtype=np.float32)
    if packet and len(packet.landmark) == length:
        for i, lm in enumerate(packet.landmark):
            reliability = lm.visibility if confidence and lm.HasField("visibility") else np.nan
            result[i] = lm.x, lm.y, lm.z, reliability
    return result


def timing(positions, fps, fallback):
    time = np.asarray(positions, dtype=float) / 1000
    if np.all(np.isfinite(time)) and time[0] >= 0 and np.all(np.diff(time) > 0):
        return time - time[0], "opencv_pos_msec"
    if not fallback or not np.isfinite(fps) or not 1 <= fps <= 240:
        raise ValueError("Decoder timestamps are unavailable. For a known constant-rate source, use --allow-cfr-fallback.")
    return np.arange(len(time)) / fps, "declared_cfr_fallback"


def extract(video: Path, output: Path, source, permission, *, mirrored=False, fallback=False):
    if not str(source).strip() or not str(permission).strip():
        raise ValueError("Supply a provenance label and an authorization record.")
    if output.exists() or output.suffix.lower() != ".npz":
        raise ValueError("Choose a new .npz output path.")
    if not video.is_file():
        raise ValueError("Reference video does not exist.")
    holistic = getattr(getattr(mp, "solutions", None), "holistic", None)
    if holistic is None:
        raise ValueError("This MediaPipe installation lacks the Holistic Solutions API. Use the project's compatible environment.")
    capture = cv2.VideoCapture(str(video), cv2.CAP_FFMPEG)
    arrays = {group: [] for group in SHAPES}
    positions = []
    size = None
    try:
        if not capture.isOpened():
            raise ValueError("OpenCV could not open this local recording.")
        fps = capture.get(cv2.CAP_PROP_FPS)
        with holistic.Holistic(model_complexity=1, smooth_landmarks=False) as tracker:
            while True:
                ok, frame = capture.read()
                if not ok:
                    break
                current_size = (frame.shape[1], frame.shape[0])
                if size is not None and current_size != size:
                    raise ValueError("Frame dimensions changed within the recording.")
                size = current_size
                positions.append(capture.get(cv2.CAP_PROP_POS_MSEC))
                if mirrored:
                    frame = cv2.flip(frame, 1)
                result = tracker.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                for group, packet in (("pose", result.pose_landmarks), ("world", result.pose_world_landmarks),
                                      ("right", result.right_hand_landmarks), ("left", result.left_hand_landmarks),
                                      ("face", result.face_landmarks)):
                    arrays[group].append(landmarks(packet, SHAPES[group], group in ("pose", "world")))
    finally:
        capture.release()
    if not positions:
        raise ValueError("The reference contains no readable video frames.")
    times, clock = timing(positions, fps, fallback)
    with video.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    meta = {"version": 1, "source": source, "permission": permission,
            "sourceFile": video.name, "sha256": digest, "mirroredInput": mirrored,
            "width": size[0], "height": size[1], "timing": clock,
            "detector": f"MediaPipe Holistic {mp.__version__}"}
    groups = {name: np.stack(values) for name, values in arrays.items()}
    valid = {f"{key}_valid": np.isfinite(value[:, :, :3]).all(axis=2)
             for key, value in groups.items()}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as file:
        np.savez_compressed(file, times=times, metadata=json.dumps(meta), **groups, **valid)
    return len(times)
