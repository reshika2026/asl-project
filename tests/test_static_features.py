import numpy as np
import pytest

from src.features.static_features import (
    STATIC_FEATURE_DIM,
    STATIC_GEOM_DIM,
    extract_static_features,
)


def _sample_hand() -> np.ndarray:
    rng = np.random.default_rng(42)
    pts = rng.uniform(0.1, 0.9, size=(21, 3)).astype(np.float32)
    pts[0] = np.array([0.5, 0.8, 0.0], dtype=np.float32)
    return pts


def test_output_shape_and_finiteness():
    pts = _sample_hand()
    vec = extract_static_features(pts, handedness="Right")
    assert vec.shape == (STATIC_FEATURE_DIM,)
    assert vec.dtype == np.float32
    assert np.all(np.isfinite(vec))
    assert vec[92] == pytest.approx(1.0)
    assert vec[93] == pytest.approx(1.0)


def test_translation_and_scale_invariance():
    pts = _sample_hand()
    base = extract_static_features(pts)

    shifted = pts + np.array([12.5, -4.2, 0.7], dtype=np.float32)
    scaled = pts * 3.75

    np.testing.assert_allclose(
        extract_static_features(shifted)[:STATIC_GEOM_DIM],
        base[:STATIC_GEOM_DIM],
        atol=1e-5,
    )
    np.testing.assert_allclose(
        extract_static_features(scaled)[:STATIC_GEOM_DIM],
        base[:STATIC_GEOM_DIM],
        atol=1e-5,
    )


def test_missing_or_degenerate_landmarks_return_invalid_mask():
    zero_vec = extract_static_features(None)
    assert zero_vec.shape == (STATIC_FEATURE_DIM,)
    assert zero_vec[93] == 0.0

    collapsed = np.ones((21, 3), dtype=np.float32)
    collapsed_vec = extract_static_features(collapsed)
    assert collapsed_vec[93] == 0.0
    assert np.all(collapsed_vec == 0.0)


def test_handedness_encoding():
    pts = _sample_hand()
    assert extract_static_features(pts, "Left")[92] == pytest.approx(-1.0)
    assert extract_static_features(pts, "Right")[92] == pytest.approx(1.0)
    assert extract_static_features(pts, None)[92] == pytest.approx(0.0)
