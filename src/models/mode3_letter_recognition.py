"""Mode 3: Unified Static (Model A) + Dynamic J/Z (Model B) Letter Recognition + TTS."""

from collections import deque
from dataclasses import dataclass
from pathlib import Path
import time
import cv2
import mediapipe as mp
import numpy as np
import torch

from src.cv.hand_tracker import HandTracker
from src.features.dynamic_features import extract_dynamic_sequence
from src.features.static_features import extract_static_features
from src.models.infer_static import StaticPrediction, StaticSignPredictor
from src.models.tcn_dynamic import load_dynamic_tcn
from src.reliability.stabilizer import (
    RecognitionStabilizer,
    RecognitionState,
    StabilizedOutput,
    StabilizerConfig,
)
from src.speech.tts import SpeechSynthesizer


class DynamicLetterPredictor:
    """Predictor wrapper around Model B (DynamicSignTCN for J, Z, IDLE)."""

    def __init__(self, model_path: str | Path) -> None:
        self.model, meta = load_dynamic_tcn(model_path, map_location="cpu")
        self.classes: list[str] = meta["classes"]
        self.seq_len: int = int(meta.get("seq_len", 30))
        mean = meta.get("feature_mean")
        std = meta.get("feature_std")
        self._mean = np.asarray(mean, dtype=np.float32) if mean is not None else None
        self._std = np.asarray(std, dtype=np.float32) if std is not None else None

    def predict_sequence(self, seq_feats: np.ndarray) -> StaticPrediction:
        x = seq_feats.astype(np.float32, copy=False)
        if self._mean is not None and self._std is not None:
            x = (x - self._mean) / self._std
        tensor = torch.from_numpy(x).unsqueeze(0)
        probs = self.model.predict_probs(tensor).squeeze(0)
        conf, idx = torch.max(probs, dim=0)
        return StaticPrediction(label=self.classes[int(idx)], confidence=float(conf))


@dataclass(frozen=True)
class Mode3Config:
    motion_threshold: float = 0.25
    dynamic_confidence_floor: float = 0.75
    dynamic_streak_frames: int = 2
    dynamic_cooldown_frames: int = 15
    dynamic_labels: tuple[str, ...] = ("J", "Z")


class Mode3LetterRecognizer:
    """Combines Model A (static) + optional Model B (J/Z dynamic) behind RecognitionStabilizer."""

    def __init__(
        self,
        model_a_path: str | Path = "models/model_a.pt",
        model_b_path: str | Path | None = "models/model_b.pt",
        stabilizer_config: StabilizerConfig | None = None,
        mode3_config: Mode3Config | None = None,
    ) -> None:
        self.static_predictor = StaticSignPredictor(model_a_path)
        self.dynamic_predictor: DynamicLetterPredictor | None = (
            DynamicLetterPredictor(model_b_path)
            if model_b_path is not None and Path(model_b_path).exists()
            else None
        )
        self.stabilizer = RecognitionStabilizer(stabilizer_config)
        self.config = mode3_config or Mode3Config()

        seq_len = self.dynamic_predictor.seq_len if self.dynamic_predictor else 30
        self._lm_buf: deque[np.ndarray | None] = deque(maxlen=seq_len)
        self._hand_buf: deque[str | None] = deque(maxlen=seq_len)
        self._ts_buf: deque[float] = deque(maxlen=seq_len)
        self._dyn_streak_label: str | None = None
        self._dyn_streak_count: int = 0
        self._dyn_cooldown: int = 0

    def reset(self) -> None:
        self.stabilizer.reset()
        self._lm_buf.clear()
        self._hand_buf.clear()
        self._ts_buf.clear()
        self._dyn_streak_label = None
        self._dyn_streak_count = 0
        self._dyn_cooldown = 0

    def process_frame(
        self,
        landmarks: np.ndarray | None,
        handedness: str = "Unknown",
        score: float = 1.0,
        timestamp: float | None = None,
    ) -> StabilizedOutput:
        ts = time.perf_counter() if timestamp is None else float(timestamp)
        self._lm_buf.append(landmarks)
        self._hand_buf.append(handedness if landmarks is not None else None)
        self._ts_buf.append(ts)

        if self._dyn_cooldown > 0:
            self._dyn_cooldown -= 1

        if landmarks is None:
            self._dyn_streak_label = None
            self._dyn_streak_count = 0
            return self.stabilizer.update(None, 0.0, tracking_valid=False, tracking_score=0.0)

        static_feat = extract_static_features(landmarks, handedness=handedness)
        if static_feat[-1] != 1.0:
            self._dyn_streak_label = None
            self._dyn_streak_count = 0
            return self.stabilizer.update(None, 0.0, tracking_valid=False, tracking_score=0.0)

        # Check Model B first when the 30-frame window has meaningful hand motion
        if self.dynamic_predictor is not None and len(self._lm_buf) == self._lm_buf.maxlen:
            seq_feats = extract_dynamic_sequence(self._lm_buf, self._hand_buf, self._ts_buf)
            max_span = float(np.max(np.linalg.norm(seq_feats[:, 160:169] - seq_feats[:1, 160:169], axis=1)))
            if max_span >= self.config.motion_threshold:
                dyn_pred = self.dynamic_predictor.predict_sequence(seq_feats)
                if (
                    dyn_pred.label in self.config.dynamic_labels
                    and dyn_pred.confidence >= self.config.dynamic_confidence_floor
                ):
                    if dyn_pred.label == self._dyn_streak_label:
                        self._dyn_streak_count += 1
                    else:
                        self._dyn_streak_label = dyn_pred.label
                        self._dyn_streak_count = 1

                    if self._dyn_streak_count >= self.config.dynamic_streak_frames:
                        self.stabilizer.reset()
                        committed = dyn_pred.label if self._dyn_cooldown == 0 else None
                        if committed is not None:
                            self._dyn_cooldown = self.config.dynamic_cooldown_frames
                        return StabilizedOutput(
                            state=RecognitionState.CONFIRMED,
                            candidate=dyn_pred.label,
                            committed=committed,
                            confidence=dyn_pred.confidence,
                        )
                else:
                    self._dyn_streak_label = None
                    self._dyn_streak_count = 0
            else:
                self._dyn_streak_label = None
                self._dyn_streak_count = 0

        # Avoid leaking static guesses (e.g., I or D) right after a dynamic J/Z commit
        if self._dyn_cooldown > 0:
            return StabilizedOutput(RecognitionState.COLLECTING, self._dyn_streak_label, None, 0.0)

        static_pred = self.static_predictor.predict_features(static_feat)
        return self.stabilizer.update(
            static_pred.label,
            static_pred.confidence,
            tracking_valid=True,
            tracking_score=score,
        )


def run_mode3_webcam(
    model_a_path: str | Path = "models/model_a.pt",
    model_b_path: str | Path = "models/model_b.pt",
    speak_letters: bool = False,
) -> None:
    recognizer = Mode3LetterRecognizer(
        model_a_path=model_a_path,
        model_b_path=model_b_path,
        stabilizer_config=StabilizerConfig(buffer_size=8, min_agreement=6, min_confidence=0.80),
    )
    tts = SpeechSynthesizer(enabled=True)
    draw = mp.solutions.drawing_utils
    connections = mp.solutions.hands.HAND_CONNECTIONS

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Could not open webcam (index 0).")

    text_buf: list[str] = []
    try:
        with HandTracker(min_detection_confidence=0.7, min_tracking_confidence=0.7) as tracker:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break

                det = tracker.process_bgr(frame, flip_horizontal=True)
                display = cv2.flip(frame, 1)

                if det is not None:
                    draw.draw_landmarks(display, det.raw_landmarks, connections)
                    out = recognizer.process_frame(det.landmarks, handedness=det.handedness, score=det.score)
                else:
                    out = recognizer.process_frame(None)

                if out.committed:
                    text_buf.append(out.committed)
                    if speak_letters:
                        tts.speak(out.committed)

                h, w, _ = display.shape
                cv2.rectangle(display, (0, 0), (w, 100), (0, 0, 0), -1)
                dyn_tag = "A+B" if recognizer.dynamic_predictor else "A-only"
                status = f"[{dyn_tag}] {out.state.value}"
                if out.candidate and out.state != RecognitionState.IDLE:
                    status += f": {out.candidate} ({out.confidence * 100:.0f}%)"
                cv2.putText(display, status, (15, 38), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
                cv2.putText(
                    display,
                    "Text (SPACE/BKSP/ENTER=Speak): " + "".join(text_buf[-24:]),
                    (15, 80),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.75,
                    (255, 255, 255),
                    2,
                )

                cv2.imshow("Mode 3 - ASL Letter Recognition", display)
                key = cv2.waitKey(1) & 0xFF
                if key == 27:
                    break
                if key == 8 and text_buf:
                    text_buf.pop()
                elif key == ord(" "):
                    text_buf.append(" ")
                elif key in (10, 13):  # Enter speaks current text
                    tts.speak("".join(text_buf))
    finally:
        cap.release()
        cv2.destroyAllWindows()
        tts.close()


if __name__ == "__main__":
    run_mode3_webcam()
