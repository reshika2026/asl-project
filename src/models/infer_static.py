"""Inference wrapper and live webcam runner for Model A + RecognitionStabilizer."""

from dataclasses import dataclass
from pathlib import Path
import cv2
import mediapipe as mp
import numpy as np
import torch

from src.cv.hand_tracker import HandTracker
from src.features.static_features import extract_static_features
from src.models.mlp_static import load_model_a
from src.reliability.stabilizer import (
    RecognitionStabilizer,
    RecognitionState,
    StabilizedOutput,
    StabilizerConfig,
)


@dataclass(frozen=True)
class StaticPrediction:
    label: str
    confidence: float


class StaticSignPredictor:
    """Stateless per-frame Model A predictor with feature standardization."""

    def __init__(self, model_path: str | Path = "models/model_a.pt") -> None:
        self.model, meta = load_model_a(model_path, map_location="cpu")
        self.classes: list[str] = meta["classes"]
        mean = meta.get("feature_mean")
        std = meta.get("feature_std")
        self._mean = np.asarray(mean, dtype=np.float32) if mean is not None else None
        self._std = np.asarray(std, dtype=np.float32) if std is not None else None
        self._temperature = float(meta.get("temperature", 1.0))

    def predict_features(self, feat: np.ndarray) -> StaticPrediction:
        x = feat.astype(np.float32, copy=False)
        if self._mean is not None and self._std is not None:
            x = (x - self._mean) / self._std
        tensor = torch.from_numpy(x).unsqueeze(0)
        with torch.inference_mode():
            logits = self.model(tensor) / max(self._temperature, 1e-3)
            probs = torch.softmax(logits, dim=-1).squeeze(0)
            conf, idx = torch.max(probs, dim=0)
        return StaticPrediction(label=self.classes[int(idx)], confidence=float(conf))

    def predict_landmarks(self, landmarks: np.ndarray, handedness: str = "Unknown") -> StaticPrediction:
        feat = extract_static_features(landmarks, handedness=handedness)
        return self.predict_features(feat)


class StaticRecognitionPipeline:
    """End-to-end static recognition pipeline combining Model A and Section 9 stabilization."""

    def __init__(
        self,
        model_path: str | Path = "models/model_a.pt",
        stabilizer_config: StabilizerConfig | None = None,
    ) -> None:
        self.predictor = StaticSignPredictor(model_path)
        self.stabilizer = RecognitionStabilizer(stabilizer_config)

    def process_detection(self, landmarks: np.ndarray | None, handedness: str = "Unknown", score: float = 1.0) -> StabilizedOutput:
        if landmarks is None:
            return self.stabilizer.update(None, 0.0, tracking_valid=False, tracking_score=0.0)
        feat = extract_static_features(landmarks, handedness=handedness)
        valid = bool(feat[-1] == 1.0)
        if not valid:
            return self.stabilizer.update(None, 0.0, tracking_valid=False, tracking_score=0.0)
        pred = self.predictor.predict_features(feat)
        return self.stabilizer.update(
            pred.label,
            pred.confidence,
            tracking_valid=True,
            tracking_score=score,
        )


def run_webcam_demo(model_path: str | Path = "models/model_a.pt") -> None:
    pipeline = StaticRecognitionPipeline(model_path=model_path)
    draw = mp.solutions.drawing_utils
    connections = mp.solutions.hands.HAND_CONNECTIONS

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Could not open webcam (index 0).")

    assembled: list[str] = []
    with HandTracker(min_detection_confidence=0.7, min_tracking_confidence=0.7) as tracker:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            det = tracker.process_bgr(frame, flip_horizontal=True)
            display = cv2.flip(frame, 1)

            if det is not None:
                draw.draw_landmarks(display, det.raw_landmarks, connections)
                out = pipeline.process_detection(det.landmarks, handedness=det.handedness, score=det.score)
            else:
                out = pipeline.process_detection(None)

            if out.committed:
                assembled.append(out.committed)

            h, w, _ = display.shape
            cv2.rectangle(display, (0, 0), (w, 95), (0, 0, 0), -1)
            status = f"{out.state.value}"
            if out.candidate and out.state != RecognitionState.IDLE:
                status += f": {out.candidate} ({out.confidence * 100:.0f}%)"
            cv2.putText(display, status, (15, 38), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
            cv2.putText(display, "Text: " + "".join(assembled[-24:]), (15, 78), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (255, 255, 255), 2)

            cv2.imshow("Model A Static Recognition (Phase 1)", display)
            key = cv2.waitKey(1) & 0xFF
            if key == 27:
                break
            if key == 8 and assembled:  # Backspace
                assembled.pop()
            elif key == ord(" "):
                assembled.append(" ")

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    run_webcam_demo()
