"""Adapters connecting Phase 1-4 backend services to Signroom's Qt Controller ports."""

from pathlib import Path
import threading
import numpy as np
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage

from src.cv.hand_tracker import HandTracker
from src.models.mode3_letter_recognition import Mode3LetterRecognizer
from src.models.mode4_fingerspelling import Mode4Fingerspeller
from src.reliability.stabilizer import RecognitionState, StabilizerConfig


def qimage_to_mirrored_rgb(image: QImage) -> np.ndarray:
    """Convert a QImage into a horizontally mirrored RGB uint8 NumPy array."""
    mirrored = image.mirrored(True, False).convertToFormat(QImage.Format.Format_RGB888)
    rows = np.frombuffer(mirrored.constBits(), dtype=np.uint8).reshape(
        mirrored.height(), mirrored.bytesPerLine()
    )
    return rows[:, : mirrored.width() * 3].reshape(mirrored.height(), mirrored.width(), 3).copy()


def _format_state(state: RecognitionState, candidate: str | None, confidence: float) -> str:
    pct = f" ({confidence * 100:.0f}%)" if confidence > 0 else ""
    if state == RecognitionState.NO_HAND:
        return "No hand detected"
    if state == RecognitionState.IDLE:
        return "Idle / neutral hand"
    if state == RecognitionState.CONFIRMED:
        return f"Stable candidate{pct}"
    if state == RecognitionState.UNKNOWN:
        if candidate and candidate != "IDLE":
            return f"Low confidence: {candidate}{pct}"
        return "Low confidence — adjust sign"
    if state == RecognitionState.COLLECTING:
        if candidate and candidate != "IDLE":
            return f"Hold steady: {candidate}{pct}"
        return "Hold one letter steady"
    return state.value


DEFAULT_LIVE_STABILIZER = StabilizerConfig(
    buffer_size=8,
    min_agreement=5,
    min_confidence=0.60,
    unknown_reset_frames=3,
)


class Mode3LetterSession:
    """FrameSession adapter for Signroom Letter Recognition using Model A + Model B."""

    def __init__(
        self,
        model_a_path: str | Path = "models/model_a.pt",
        model_b_path: str | Path | None = "models/model_b.pt",
        stabilizer_config: StabilizerConfig | None = None,
    ) -> None:
        self.tracker = HandTracker(min_detection_confidence=0.7, min_tracking_confidence=0.7)
        self.recognizer = Mode3LetterRecognizer(
            model_a_path=model_a_path,
            model_b_path=model_b_path,
            stabilizer_config=stabilizer_config or DEFAULT_LIVE_STABILIZER,
        )

    def process(self, image: QImage, timestamp_us: int) -> dict:
        rgb = qimage_to_mirrored_rgb(image)
        det = self.tracker.process_rgb(rgb, flip_horizontal=False)
        ts_sec = float(timestamp_us) / 1_000_000.0
        if det is None:
            out = self.recognizer.process_frame(None, timestamp=ts_sec)
        else:
            out = self.recognizer.process_frame(
                det.landmarks,
                handedness=det.handedness,
                score=det.score,
                timestamp=ts_sec,
            )

        letter = out.candidate if (out.state == RecognitionState.CONFIRMED and out.candidate) else ""
        return {
            "state": _format_state(out.state, out.candidate, out.confidence),
            "letter": letter,
        }

    def finish(self) -> dict:
        return {}

    def close(self) -> None:
        self.tracker.close()


class Mode4WordSession:
    """FrameSession adapter for Signroom Word Mode using Mode 4 + SymSpell."""

    def __init__(
        self,
        model_a_path: str | Path = "models/model_a.pt",
        model_b_path: str | Path | None = "models/model_b.pt",
        model_c_path: str | Path | None = "models/model_c.pt",
        stabilizer_config: StabilizerConfig | None = None,
    ) -> None:
        self.tracker = HandTracker(min_detection_confidence=0.7, min_tracking_confidence=0.7)
        self.feller = Mode4Fingerspeller(
            model_a_path=model_a_path,
            model_b_path=model_b_path,
            model_c_path=model_c_path,
            stabilizer_config=stabilizer_config or DEFAULT_LIVE_STABILIZER,
        )

    def process(self, image: QImage, timestamp_us: int) -> dict:
        rgb = qimage_to_mirrored_rgb(image)
        det = self.tracker.process_rgb(rgb, flip_horizontal=False)
        ts_sec = float(timestamp_us) / 1_000_000.0
        if det is None:
            res = self.feller.process_frame(None, timestamp=ts_sec)
        else:
            res = self.feller.process_frame(
                det.landmarks,
                handedness=det.handedness,
                score=det.score,
                timestamp=ts_sec,
            )

        buf = self.feller.event_recognizer.stabilizer._buffer
        partial = buf[-1] if (res.state == RecognitionState.COLLECTING and buf) else ""
        return {
            "state": _format_state(res.state, partial or None, 0.0),
            "committed": res.snapshot.raw_text,
            "partial": partial,
            "suggestions": list(res.snapshot.word_suggestions),
        }

    def finish(self) -> dict:
        return {}

    def close(self) -> None:
        self.tracker.close()


class VoskSpeechInput(QObject):
    """Non-blocking offline microphone STT adapter matching Controller's speech_input port."""

    changed = Signal()
    transcript = Signal(str)

    def __init__(self, model_path: str | Path, duration_seconds: float = 4.0) -> None:
        super().__init__()
        self.model_path = Path(model_path)
        self.duration_seconds = duration_seconds
        self.active = False
        self.error = ""
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self.active:
            return
        self.active = True
        self.error = ""
        self.changed.emit()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            from src.speech.stt import OfflineSpeechRecognizer

            stt = OfflineSpeechRecognizer(self.model_path)
            text = stt.listen_once(duration_seconds=self.duration_seconds)
            if text:
                self.transcript.emit(text)
        except Exception as exc:
            self.error = str(exc)
        finally:
            self.active = False
            self.changed.emit()

    def stop(self) -> None:
        if self.active:
            self.active = False
            self.changed.emit()


def build_backend_ports(repo_root: str | Path = ".") -> dict:
    """Discover trained backend models under repo_root and return Controller kwargs."""
    root = Path(repo_root)
    model_a = root / "models" / "model_a.pt"
    model_b = root / "models" / "model_b.pt"
    model_c = root / "models" / "model_c.pt"
    vosk_dir = root / "models" / "vosk-model-small-en-us-0.15"

    frame_factories: dict = {}
    if model_a.is_file():
        b_arg = model_b if model_b.is_file() else None
        c_arg = model_c if model_c.is_file() else None
        frame_factories["letters"] = lambda _target: Mode3LetterSession(model_a, b_arg)
        frame_factories["words"] = lambda _target: Mode4WordSession(model_a, b_arg, c_arg)

    speech_input = VoskSpeechInput(vosk_dir) if vosk_dir.is_dir() else None
    return {
        "frame_factories": frame_factories,
        "speech_input": speech_input,
    }
