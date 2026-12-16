"""Static hand landmark feature extraction for Model A."""

from itertools import combinations
import numpy as np

NUM_LANDMARKS = 21
FINGERTIP_INDICES = (4, 8, 12, 16, 20)
PALM_CENTER_INDEX = 9  # Middle finger MCP

# 15 joint triplets (a, b, c) for angle at vertex b across all 5 fingers
JOINT_ANGLE_TRIPLETS = (
    # Thumb
    (0, 1, 2), (1, 2, 3), (2, 3, 4),
    # Index
    (0, 5, 6), (5, 6, 7), (6, 7, 8),
    # Middle
    (0, 9, 10), (9, 10, 11), (10, 11, 12),
    # Ring
    (0, 13, 14), (13, 14, 15), (14, 15, 16),
    # Pinky
    (0, 17, 18), (17, 18, 19), (18, 19, 20),
)

FINGERTIP_PAIRS = tuple(combinations(FINGERTIP_INDICES, 2))  # 10 pairs
PALM_TIP_INDICES = (8, 12, 16, 20)  # 4 non-thumb fingertips to palm center

STATIC_GEOM_DIM = 63 + len(JOINT_ANGLE_TRIPLETS) + len(FINGERTIP_PAIRS) + len(PALM_TIP_INDICES)  # 92
STATIC_FEATURE_DIM = STATIC_GEOM_DIM + 2  # 94 (+ handedness, validity)


def landmarks_to_array(hand_landmarks) -> np.ndarray:
    """Convert MediaPipe hand landmarks or an array-like (21, 3) into float32 ndarray."""
    if hasattr(hand_landmarks, "landmark"):
        pts = np.array([[p.x, p.y, p.z] for p in hand_landmarks.landmark], dtype=np.float32)
    else:
        pts = np.asarray(hand_landmarks, dtype=np.float32)
    if pts.shape != (NUM_LANDMARKS, 3):
        raise ValueError(f"Expected landmarks shape ({NUM_LANDMARKS}, 3), got {pts.shape}")
    return pts


def _encode_handedness(handedness: str | float | int | None) -> float:
    if handedness is None:
        return 0.0
    if isinstance(handedness, (int, float)):
        return float(np.clip(handedness, -1.0, 1.0))
    label = str(handedness).strip().lower()
    if label == "right":
        return 1.0
    if label == "left":
        return -1.0
    return 0.0


def _compute_joint_angles(pts: np.ndarray) -> np.ndarray:
    """Compute 15 normalized finger joint curl angles in [0, 1] (angle / pi)."""
    angles = np.empty(len(JOINT_ANGLE_TRIPLETS), dtype=np.float32)
    for i, (a, b, c) in enumerate(JOINT_ANGLE_TRIPLETS):
        v1 = pts[a] - pts[b]
        v2 = pts[c] - pts[b]
        n1 = np.linalg.norm(v1)
        n2 = np.linalg.norm(v2)
        if n1 <= 1e-8 or n2 <= 1e-8:
            angles[i] = 0.0
            continue
        cos_theta = np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0)
        angles[i] = np.arccos(cos_theta) / np.pi
    return angles


def _compute_tip_distances(pts: np.ndarray) -> np.ndarray:
    """Compute 14 normalized distances (10 fingertip pairs + 4 fingertips to palm center)."""
    pair_dists = [np.linalg.norm(pts[i] - pts[j]) for i, j in FINGERTIP_PAIRS]
    palm_dists = [np.linalg.norm(pts[i] - pts[PALM_CENTER_INDEX]) for i in PALM_TIP_INDICES]
    return np.asarray(pair_dists + palm_dists, dtype=np.float32)


def extract_static_features(
    hand_landmarks,
    handedness: str | float | int | None = None,
) -> np.ndarray:
    """Extract the 94-D static feature vector from 21 3D hand landmarks.

    Layout:
        [0:63]   Wrist-relative, scale-normalized (x, y, z) coordinates
        [63:78]  15 finger joint curl angles (normalized to [0, 1])
        [78:92]  14 normalized fingertip distances (10 pairs + 4 to palm center)
        [92]     Handedness encoding (-1.0 Left, 0.0 Unknown, 1.0 Right)
        [93]     Landmark validity mask (1.0 valid, 0.0 invalid/missing)
    """
    if hand_landmarks is None:
        return np.zeros(STATIC_FEATURE_DIM, dtype=np.float32)

    pts = landmarks_to_array(hand_landmarks).copy()
    if not np.all(np.isfinite(pts)):
        return np.zeros(STATIC_FEATURE_DIM, dtype=np.float32)

    pts -= pts[0]
    scale = float(np.max(np.linalg.norm(pts, axis=1)))
    if scale <= 1e-8:
        return np.zeros(STATIC_FEATURE_DIM, dtype=np.float32)

    pts /= scale
    coords = pts.flatten()
    angles = _compute_joint_angles(pts)
    dists = _compute_tip_distances(pts)
    hand_val = np.array([_encode_handedness(handedness), 1.0], dtype=np.float32)

    return np.concatenate([coords, angles, dists, hand_val]).astype(np.float32)
