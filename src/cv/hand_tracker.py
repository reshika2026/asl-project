"""MediaPipe hand landmark and handedness extraction wrapper."""

from dataclasses import dataclass
import cv2
import mediapipe as mp
import numpy as np


@dataclass(frozen=True)
class HandDetection:
    """Single-frame hand detection result."""

    landmarks: np.ndarray  # shape (21, 3)
    handedness: str        # "Left", "Right", or "Unknown"
    score: float           # handedness confidence score in [0, 1]
    raw_landmarks: object  # original MediaPipe NormalizedLandmarkList


class HandTracker:
    """Thin wrapper around MediaPipe Hands for consistent static/live extraction."""

    def __init__(
        self,
        static_image_mode: bool = False,
        max_num_hands: int = 1,
        min_detection_confidence: float = 0.7,
        min_tracking_confidence: float = 0.7,
    ) -> None:
        self._mp_hands = mp.solutions.hands
        self._hands = self._mp_hands.Hands(
            static_image_mode=static_image_mode,
            max_num_hands=max_num_hands,
            min_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )

    def process_rgb(self, rgb_frame: np.ndarray, flip_horizontal: bool = False) -> HandDetection | None:
        """Process an RGB uint8 image and return the primary hand detection, if found."""
        if rgb_frame is None:
            return None
        frame = cv2.flip(rgb_frame, 1) if flip_horizontal else rgb_frame
        res = self._hands.process(frame)
        if not res.multi_hand_landmarks:
            return None

        raw_lm = res.multi_hand_landmarks[0]
        pts = np.array([[p.x, p.y, p.z] for p in raw_lm.landmark], dtype=np.float32)

        handedness = "Unknown"
        score = 1.0
        if res.multi_handedness:
            cls = res.multi_handedness[0].classification[0]
            handedness = cls.label.strip()
            score = float(cls.score)

        return HandDetection(
            landmarks=pts,
            handedness=handedness,
            score=score,
            raw_landmarks=raw_lm,
        )

    def process_bgr(self, bgr_frame: np.ndarray, flip_horizontal: bool = True) -> HandDetection | None:
        """Process a BGR image and return the primary hand detection, if found."""
        if bgr_frame is None:
            return None
        rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        return self.process_rgb(rgb, flip_horizontal=flip_horizontal)

    def close(self) -> None:
        self._hands.close()

    def __enter__(self) -> "HandTracker":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
