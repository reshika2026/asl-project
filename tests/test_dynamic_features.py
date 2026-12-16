import numpy as np
import pytest

from src.features.dynamic_features import DYNAMIC_FEATURE_DIM, extract_dynamic_sequence


def _make_hand(offset=(0.0, 0.0, 0.0)) -> np.ndarray:
    rng = np.random.default_rng(123)
    pts = rng.uniform(0.2, 0.6, size=(21, 3)).astype(np.float32)
    pts[0] = np.array([0.4, 0.6, 0.0], dtype=np.float32)
    pts += np.asarray(offset, dtype=np.float32)
    return pts


def test_dynamic_sequence_shape_and_global_motion_preserved():
    base = _make_hand()
    seq = [base.copy() for _ in range(10)]
    # Simulate a pure translation gesture (like tracing J or Z)
    for t in range(10):
        seq[t] = base + np.array([0.02 * t, 0.01 * t, 0.0], dtype=np.float32)

    feats = extract_dynamic_sequence(seq, handedness_seq="Right")
    assert feats.shape == (10, DYNAMIC_FEATURE_DIM)
    assert feats.dtype == np.float32
    assert np.all(np.isfinite(feats))

    # Local coordinates don't change under rigid shift, so local velocity is ~0
    np.testing.assert_allclose(feats[1:, 94:157], 0.0, atol=1e-5)
    # Global wrist/index/pinky trajectory and global wrist velocity MUST be non-zero
    assert np.linalg.norm(feats[-1, 160:169]) > 0.1
    assert np.linalg.norm(feats[1, 169:172]) > 0.01


def test_dynamic_sequence_handles_missing_frames_and_timestamps():
    base = _make_hand()
    seq = [base, None, base + np.array([0.05, 0.0, 0.0], dtype=np.float32)]
    timestamps = [0.0, 0.033, 0.066]

    feats = extract_dynamic_sequence(seq, timestamps=timestamps)
    assert feats.shape == (3, DYNAMIC_FEATURE_DIM)
    assert feats[1, 93] == 0.0  # validity mask 0 on missing frame
    assert feats[2, 93] == 1.0
    assert feats[2, 172] == pytest.approx(0.033, abs=1e-5)
