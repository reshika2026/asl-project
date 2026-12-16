"""Dynamic hand landmark sequence feature extraction for Models B, C, and D (Section 5)."""

from typing import Sequence
import numpy as np

from src.features.static_features import (
    STATIC_FEATURE_DIM,
    extract_static_features,
    landmarks_to_array,
)

# Palm normal (3) + global wrist/index/pinky trajectories (9) + global wrist delta (3) + dt (1)
PALM_ORIENTATION_DIM = 3
GLOBAL_TRAJ_DIM = 9
GLOBAL_WRIST_VEL_DIM = 3
TIMING_DIM = 1
VELOCITY_DIM = 63

DYNAMIC_FEATURE_DIM = (
    STATIC_FEATURE_DIM
    + VELOCITY_DIM
    + PALM_ORIENTATION_DIM
    + GLOBAL_TRAJ_DIM
    + GLOBAL_WRIST_VEL_DIM
    + TIMING_DIM
)  # 173


def compute_palm_orientation(pts: np.ndarray) -> np.ndarray:
    """Compute unit palm normal vector from wrist (0), index MCP (5), and pinky MCP (17)."""
    v1 = pts[5] - pts[0]
    v2 = pts[17] - pts[0]
    normal = np.cross(v1, v2)
    norm = float(np.linalg.norm(normal))
    if norm <= 1e-8 or not np.isfinite(norm):
        return np.zeros(3, dtype=np.float32)
    return (normal / norm).astype(np.float32)


def extract_dynamic_sequence(
    landmarks_seq: Sequence[np.ndarray | None],
    handedness_seq: Sequence[str | float | int | None] | str | None = None,
    timestamps: Sequence[float] | None = None,
) -> np.ndarray:
    """Extract a (T, DYNAMIC_FEATURE_DIM) temporal feature matrix from a sequence of frames.

    Preserves both local hand geometry (static features + local velocities) and global
    wrist/index/pinky trajectories required for motion letters like J and Z.
    """
    num_frames = len(landmarks_seq)
    if num_frames == 0:
        return np.empty((0, DYNAMIC_FEATURE_DIM), dtype=np.float32)

    if isinstance(handedness_seq, (str, int, float)) or handedness_seq is None:
        handed_list = [handedness_seq] * num_frames
    else:
        handed_list = list(handedness_seq)

    out = np.zeros((num_frames, DYNAMIC_FEATURE_DIM), dtype=np.float32)

    raw_pts_list: list[np.ndarray | None] = []
    valid_mask = np.zeros(num_frames, dtype=bool)
    ref_origin: np.ndarray | None = None
    ref_scale: float = 1.0

    for t in range(num_frames):
        lm = landmarks_seq[t]
        static_vec = extract_static_features(lm, handedness=handed_list[t])
        out[t, :STATIC_FEATURE_DIM] = static_vec

        if static_vec[-1] == 1.0 and lm is not None:
            pts = landmarks_to_array(lm)
            raw_pts_list.append(pts)
            valid_mask[t] = True
            if ref_origin is None:
                ref_origin = pts[0].copy()
                scale = float(np.max(np.linalg.norm(pts - pts[0], axis=1)))
                ref_scale = scale if scale > 1e-8 else 1.0
            out[t, 157:160] = compute_palm_orientation(pts)
        else:
            raw_pts_list.append(None)

    prev_valid_t: int | None = None
    for t in range(num_frames):
        dt = 0.0
        if t > 0:
            if timestamps is not None:
                dt = float(max(0.0, timestamps[t] - timestamps[t - 1]))
            else:
                dt = 1.0 / 30.0
        out[t, 172] = dt

        if not valid_mask[t] or ref_origin is None:
            continue

        pts = raw_pts_list[t]
        # Global trajectories of wrist (0), index tip (8), and pinky tip (20) relative to start wrist
        traj = np.concatenate([
            (pts[0] - ref_origin) / ref_scale,
            (pts[8] - ref_origin) / ref_scale,
            (pts[20] - ref_origin) / ref_scale,
        ]).astype(np.float32)
        out[t, 160:169] = traj

        if prev_valid_t is not None:
            # Local frame-to-frame landmark velocity (63-D)
            out[t, 94:157] = out[t, :63] - out[prev_valid_t, :63]
            # Global wrist velocity (3-D)
            prev_pts = raw_pts_list[prev_valid_t]
            out[t, 169:172] = ((pts[0] - prev_pts[0]) / ref_scale).astype(np.float32)

        prev_valid_t = t

    return out
