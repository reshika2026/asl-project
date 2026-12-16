import pytest

from src.speech.stt import OfflineSpeechRecognizer


def test_offline_stt_raises_clear_error_when_model_missing(tmp_path):
    with pytest.raises(FileNotFoundError, match="Vosk model directory not found"):
        OfflineSpeechRecognizer(model_path=tmp_path / "missing-vosk-model")
