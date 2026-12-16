import numpy as np
from PySide6.QtGui import QImage

from src.features.static_features import STATIC_FEATURE_DIM
from src.integration.signroom_adapters import (
    Mode3LetterSession,
    Mode4WordSession,
    build_backend_ports,
    qimage_to_mirrored_rgb,
)
from src.models.mlp_static import StaticSignMLP, save_model_a
from src.reliability.stabilizer import StabilizerConfig


def test_qimage_to_mirrored_rgb_preserves_shape_and_flips_horizontally():
    img = QImage(4, 2, QImage.Format.Format_RGB888)
    img.fill(0)
    img.setPixelColor(0, 0, 0xFF0000)  # red at x=0

    rgb = qimage_to_mirrored_rgb(img)
    assert rgb.shape == (2, 4, 3)
    assert rgb.dtype == np.uint8
    # Red pixel moved from x=0 to x=3 after horizontal mirror
    assert rgb[0, 3, 0] == 255
    assert rgb[0, 0, 0] == 0


def test_build_backend_ports_and_sessions_with_mock_model(tmp_path):
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    classes = ["A", "IDLE"]
    model_a = StaticSignMLP(num_classes=len(classes), input_dim=STATIC_FEATURE_DIM)
    save_model_a(models_dir / "model_a.pt", model_a, classes=classes)

    ports = build_backend_ports(tmp_path)
    assert set(ports["frame_factories"].keys()) == {"letters", "words"}
    assert ports["speech_input"] is None

    blank = QImage(32, 32, QImage.Format.Format_RGB888)
    blank.fill(0)

    letter_sess: Mode3LetterSession = ports["frame_factories"]["letters"]("")
    try:
        res_l = letter_sess.process(blank, 0)
        assert res_l == {"state": "No hand detected", "letter": ""}
    finally:
        letter_sess.close()

    word_sess: Mode4WordSession = ports["frame_factories"]["words"]("")
    try:
        res_w = word_sess.process(blank, 0)
        assert res_w["state"] == "No hand detected"
        assert res_w["committed"] == ""
        assert res_w["suggestions"] == []
    finally:
        word_sess.close()
