"""Provisional service ports and the adapter for the repository's static baseline."""
from collections import Counter, deque
from pathlib import Path
from typing import Protocol

from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QVideoFrame
from PySide6.QtCore import QObject, Signal, Slot


class FrameSession(Protocol):
    def process(self, image: QImage, timestamp_us: int) -> dict: ...
    def finish(self) -> dict: ...
    def close(self) -> None: ...


class StaticLetters:
    """Use the same features, mirroring and consensus as the standalone prototype."""

    def __init__(self, model_path: Path):
        import joblib
        import mediapipe as mp

        self.model = joblib.load(model_path)
        self.hands = mp.solutions.hands.Hands(
            max_num_hands=1, min_detection_confidence=0.7, min_tracking_confidence=0.7
        )
        self.history = deque(maxlen=10)

    def process(self, image, timestamp_us):
        import numpy as np
        from features import extract_features

        image = image.mirrored(True, False).convertToFormat(QImage.Format.Format_RGB888)
        rows = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
            image.height(), image.bytesPerLine()
        )
        rgb = rows[:, :image.width() * 3].reshape(image.height(), image.width(), 3).copy()
        result = self.hands.process(rgb)
        if not result.multi_hand_landmarks:
            self.history.clear()
            return {"state": "No hand detected", "letter": ""}
        features = extract_features(result.multi_hand_landmarks[0]).reshape(1, -1)
        self.history.append(str(self.model.predict(features)[0]))
        letter, count = Counter(self.history).most_common(1)[0]
        if len(self.history) == 10 and count >= 8 and letter != "IDLE":
            return {"state": "Stable candidate", "letter": letter}
        return {"state": "Hold one letter steady", "letter": ""}

    def finish(self):
        return {}

    def close(self):
        self.hands.close()


class FrameWorker(QObject):
    opened = Signal(int, str)
    result = Signal(int, dict)
    finished = Signal(int, dict)
    released = Signal(int)

    def __init__(self, factories):
        super().__init__()
        self.factories = factories
        self.session = None
        self.session_id = -1

    @Slot(int, str, str)
    def start(self, session_id, mode, target):
        self._close()
        try:
            self.session = self.factories[mode](target)
            self.session_id = session_id
            self.opened.emit(session_id, "")
        except Exception as error:
            self.opened.emit(session_id, str(error))

    @Slot(int, QVideoFrame)
    def frame(self, session_id, frame):
        try:
            if self.session is None or self.session_id != session_id:
                return
            image = frame.toImage()
            if not image.isNull():
                self.result.emit(session_id, self.session.process(image, frame.startTime()))
        except Exception as error:
            self.result.emit(session_id, {"error": str(error)})
            self._close()
        finally:
            self.released.emit(session_id)

    @Slot(int, bool)
    def stop(self, session_id, finish):
        if self.session_id != session_id:
            return
        try:
            if finish:
                self.finished.emit(session_id, self.session.finish())
        except Exception as error:
            self.finished.emit(session_id, {"error": str(error)})
        finally:
            self._close()

    @Slot()
    def shutdown(self):
        self._close()

    def _close(self):
        if self.session is not None:
            try:
                self.session.close()
            finally:
                self.session = None
                self.session_id = -1
