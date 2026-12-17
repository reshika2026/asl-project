"""Inspect decoded tracking coverage and overlay selected frames of the exact source."""
import csv
import hashlib
import json

import cv2
import numpy as np

from .motion import CHAINS, POSE_POINTS

GROUPS = ("pose", "left", "right", "face")
REQUIRED_BODY = [i for chain in POSE_POINTS.values() for i in chain]
ARM_EDGES = ((11, 12), (11, 13), (13, 15), (12, 14), (14, 16))
HAND_EDGES = tuple((a, b) for chain in CHAINS for a, b in zip((0, *chain), chain))


def draw_points(frame, points, color, connections=(), radius=2):
    height, width = frame.shape[:2]
    valid = np.isfinite(points[:, :3]).all(axis=1) & np.all(
        (points[:, :2] >= -1) & (points[:, :2] <= 2), axis=1)
    xy = np.zeros((len(points), 2), dtype=int)
    xy[valid] = np.rint(points[valid, :2] * [width, height]).astype(int)
    for a, b in connections:
        if valid[a] and valid[b]:
            cv2.line(frame, tuple(xy[a]), tuple(xy[b]), color, 2, cv2.LINE_AA)
    for point in xy[valid]:
        cv2.circle(frame, tuple(point), radius, color, -1, cv2.LINE_AA)


def write_overlays(video, folder, selected, times, meta, tracks):
    capture = cv2.VideoCapture(str(video), cv2.CAP_FFMPEG)
    try:
        if not capture.isOpened():
            raise ValueError("OpenCV could not read the reference video.")
        for index in range(1, max(selected)+1):
            ok, frame = capture.read()
            if not ok:
                raise ValueError(f"Reference video ended before source frame {index}.")
            if index not in selected:
                continue
            if meta["mirroredInput"]:
                frame = cv2.flip(frame, 1)
            j = index-1
            pose = tracks["pose"][j].copy()
            pose[~np.isfinite(pose[:, 3]) | (pose[:, 3] < .55)] = np.nan
            draw_points(frame, pose, (95, 220, 115), ARM_EDGES)
            draw_points(frame, tracks["face"][j], (235, 230, 230), radius=1)
            draw_points(frame, tracks["left"][j], (90, 200, 255), HAND_EDGES)
            draw_points(frame, tracks["right"][j], (255, 180, 85), HAND_EDGES)
            font = cv2.FONT_HERSHEY_SIMPLEX
            labels = ((f"Source frame {index}  |  {times[j]:.3f} s", (246, 246, 246)),
                      ("Left hand", (90, 200, 255)), ("Right hand", (255, 180, 85)))
            cv2.rectangle(frame, (0, 0), (min(frame.shape[1], 385), 78), (30, 27, 32), -1)
            for row, (text, color) in enumerate(labels):
                cv2.putText(frame, text, (8, 18+24*row), font, .49, color, 1, cv2.LINE_AA)
            name = folder / f"source_{index:06}.png"
            ok, data = cv2.imencode(".png", frame)
            if not ok:
                raise OSError(f"Could not render landmark overlay for frame {index}.")
            name.write_bytes(data.tobytes())
    finally:
        capture.release()


def inspect_capture(path, output, *, video=None, frames=()):
    if frames and video is None:
        raise ValueError("Use --video with --frames to overlay landmarks on the source.")
    if output.exists():
        raise ValueError("Choose a new landmark inspection directory.")
    with np.load(path, allow_pickle=False) as data:
        meta = json.loads(str(data["metadata"]))
        times = data["times"]
        tracks = {name: data[name] for name in GROUPS}
    if meta["version"] != 1 or not len(times) or any(len(track) != len(times) for track in tracks.values()):
        raise ValueError("Invalid or unsupported landmark archive.")
    if video is not None:
        with video.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != meta["sha256"]:
            raise ValueError("The video does not match the source SHA-256 stored with the landmarks.")
    selected = set(frames) or {1, (len(times)+1)//2, len(times)}
    if min(selected) < 1 or max(selected) > len(times):
        raise ValueError(f"Source frame numbers must be between 1 and {len(times)}.")
    counts = {name: np.isfinite(track[:, :, :3]).all(axis=2).sum(axis=1) for name, track in tracks.items()}
    pose = tracks["pose"][:, REQUIRED_BODY]
    reliable = np.isfinite(pose).all(axis=(1, 2)) & (pose[:, :, 3] >= .55).all(axis=1)
    output.mkdir(parents=True)
    with (output / "landmarks.csv").open("x", encoding="utf-8", newline="") as stream:
        rows = csv.writer(stream)
        rows.writerow(["source_frame", "seconds", "body_arm_points_reliable", *(f"{name}_points" for name in GROUPS)])
        for i, time in enumerate(times):
            rows.writerow([i+1, f"{time:.6f}", int(reliable[i]), *(counts[name][i] for name in GROUPS)])
    if video is not None:
        write_overlays(video, output, selected, times, meta, tracks)
    return len(times)
