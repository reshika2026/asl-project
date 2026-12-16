"""Mode 4: Continuous Fingerspelling (Model C CTC + Event-Based Fallback + SymSpell)."""

from dataclasses import dataclass
from pathlib import Path
import time
import cv2
import mediapipe as mp
import numpy as np
import torch

from src.cv.hand_tracker import HandTracker
from src.features.dynamic_features import extract_dynamic_sequence
from src.fingerspelling.word_builder import WordCorrector, WordSnapshot, WordStateMachine
from src.models.mode3_letter_recognition import Mode3LetterRecognizer
from src.models.tcn_ctc import ctc_greedy_decode, load_model_c
from src.reliability.stabilizer import RecognitionState, StabilizerConfig
from src.speech.tts import SpeechSynthesizer


class ContinuousCTCPredictor:
    """Predictor wrapper around Model C (ContinuousFingerspellingTCN)."""

    def __init__(self, model_path: str | Path) -> None:
        self.model, meta = load_model_c(model_path, map_location="cpu")
        self.vocab: tuple[str, ...] = tuple(meta["vocab"])
        mean = meta.get("feature_mean")
        std = meta.get("feature_std")
        self._mean = np.asarray(mean, dtype=np.float32) if mean is not None else None
        self._std = np.asarray(std, dtype=np.float32) if std is not None else None

    def decode_sequence(self, seq_feats: np.ndarray) -> str:
        if len(seq_feats) == 0:
            return ""
        x = seq_feats.astype(np.float32, copy=False)
        if self._mean is not None and self._std is not None:
            x = (x - self._mean) / self._std
        tensor = torch.from_numpy(x).unsqueeze(0)
        with torch.inference_mode():
            logits = self.model(tensor)
        return ctc_greedy_decode(logits, self.vocab)[0]


@dataclass(frozen=True)
class Mode4Output:
    backend: str  # "ctc" or "event_fallback"
    state: RecognitionState
    snapshot: WordSnapshot
    last_committed: str | None


class Mode4Fingerspeller:
    """Backend for Mode 4 supporting CTC decoding when Model C exists and event fallback otherwise."""

    def __init__(
        self,
        model_a_path: str | Path = "models/model_a.pt",
        model_b_path: str | Path | None = "models/model_b.pt",
        model_c_path: str | Path | None = "models/model_c.pt",
        stabilizer_config: StabilizerConfig | None = None,
    ) -> None:
        self.ctc_predictor: ContinuousCTCPredictor | None = (
            ContinuousCTCPredictor(model_c_path)
            if model_c_path is not None and Path(model_c_path).exists()
            else None
        )
        self.event_recognizer = Mode3LetterRecognizer(
            model_a_path=model_a_path,
            model_b_path=model_b_path,
            stabilizer_config=stabilizer_config or StabilizerConfig(buffer_size=8, min_agreement=6, min_confidence=0.80),
        )
        self.word_machine = WordStateMachine(WordCorrector())
        self._clip_landmarks: list[np.ndarray | None] = []
        self._clip_handedness: list[str | None] = []
        self._clip_timestamps: list[float] = []
        self._ctc_idle_streak: int = 0

    @property
    def backend_name(self) -> str:
        return "ctc" if self.ctc_predictor is not None else "event_fallback"

    def process_frame(
        self,
        landmarks: np.ndarray | None,
        handedness: str = "Unknown",
        score: float = 1.0,
        timestamp: float | None = None,
    ) -> Mode4Output:
        ts = time.perf_counter() if timestamp is None else float(timestamp)
        out = self.event_recognizer.process_frame(
            landmarks,
            handedness=handedness,
            score=score,
            timestamp=ts,
        )

        # Always collect sequence frames if Model C is available
        if self.ctc_predictor is not None:
            if landmarks is not None and out.state != RecognitionState.IDLE:
                self._clip_landmarks.append(landmarks)
                self._clip_handedness.append(handedness)
                self._clip_timestamps.append(ts)
                self._ctc_idle_streak = 0
                return Mode4Output("ctc", out.state, self.word_machine.snapshot(), None)

            self._ctc_idle_streak += 1
            if self._clip_landmarks and self._ctc_idle_streak >= 10:
                seq_feats = extract_dynamic_sequence(
                    self._clip_landmarks,
                    self._clip_handedness,
                    self._clip_timestamps,
                )
                decoded = self.ctc_predictor.decode_sequence(seq_feats).strip()
                self._clip_landmarks.clear()
                self._clip_handedness.clear()
                self._clip_timestamps.clear()
                if decoded:
                    base = self.word_machine.text
                    sep = " " if (base and not base.endswith(" ")) else ""
                    snap = self.word_machine.set_text(base + sep + decoded)
                    return Mode4Output("ctc", RecognitionState.CONFIRMED, snap, decoded)
            return Mode4Output("ctc", out.state, self.word_machine.snapshot(), None)

        # Event-based fallback decoder (Section 4)
        if out.committed and out.committed != "IDLE":
            snap = self.word_machine.add_letter(out.committed)
            return Mode4Output("event_fallback", out.state, snap, out.committed)

        return Mode4Output("event_fallback", out.state, self.word_machine.snapshot(), None)


def run_mode4_webcam(
    model_a_path: str | Path = "models/model_a.pt",
    model_b_path: str | Path = "models/model_b.pt",
    model_c_path: str | Path = "models/model_c.pt",
) -> None:
    app = Mode4Fingerspeller(
        model_a_path=model_a_path,
        model_b_path=model_b_path,
        model_c_path=model_c_path,
    )
    tts = SpeechSynthesizer(enabled=True)
    draw = mp.solutions.drawing_utils
    connections = mp.solutions.hands.HAND_CONNECTIONS

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Could not open webcam (index 0).")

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
                    res = app.process_frame(det.landmarks, handedness=det.handedness, score=det.score)
                else:
                    res = app.process_frame(None)

                snap = res.snapshot
                h, w, _ = display.shape
                cv2.rectangle(display, (0, 0), (w, 130), (0, 0, 0), -1)
                cv2.putText(
                    display,
                    f"Mode 4 [{res.backend}] {res.state.value}",
                    (15, 32),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.75,
                    (0, 255, 0),
                    2,
                )
                cv2.putText(
                    display,
                    f"Message: {snap.raw_text[-32:]}",
                    (15, 72),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (255, 255, 255),
                    2,
                )
                sugg_items = [f"{i+1}:{s}" for i, s in enumerate(snap.word_suggestions)]
                if snap.segmented_suggestion:
                    sugg_items.append(f"TAB:{snap.segmented_suggestion}")
                cv2.putText(
                    display,
                    "Suggestions: " + (" | ".join(sugg_items) if sugg_items else "-"),
                    (15, 112),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    (0, 220, 255),
                    2,
                )

                cv2.imshow("Mode 4 - Continuous Fingerspelling", display)
                key = cv2.waitKey(1) & 0xFF
                if key == 27:
                    break
                if key == 8:
                    app.word_machine.backspace()
                elif key == ord(" "):
                    app.word_machine.add_space()
                elif key in (ord("1"), ord("2"), ord("3")):
                    app.word_machine.accept_word_suggestion(key - ord("1"))
                elif key == 9:  # Tab accepts word segmentation
                    app.word_machine.accept_segmented_suggestion()
                elif key in (10, 13):  # Enter speaks approved message
                    tts.speak(app.word_machine.text)
    finally:
        cap.release()
        cv2.destroyAllWindows()
        tts.close()


if __name__ == "__main__":
    run_mode4_webcam()
