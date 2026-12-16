"""Recognition reliability state machine (Section 9)."""

from collections import deque
from dataclasses import dataclass
from enum import Enum


class RecognitionState(str, Enum):
    NO_HAND = "NO_HAND"
    IDLE = "IDLE"
    COLLECTING = "COLLECTING"
    CONFIRMED = "CONFIRMED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class StabilizerConfig:
    buffer_size: int = 8
    min_agreement: int = 7
    min_confidence: float = 0.90
    min_tracking_score: float = 0.50
    unknown_reset_frames: int = 3
    idle_label: str = "IDLE"


@dataclass(frozen=True)
class StabilizedOutput:
    state: RecognitionState
    candidate: str | None
    committed: str | None
    confidence: float


class RecognitionStabilizer:
    """Stabilizes frame-level predictions with unknown rejection and duplicate suppression."""

    def __init__(self, config: StabilizerConfig | None = None) -> None:
        self.config = config or StabilizerConfig()
        self._buffer: deque[str] = deque(maxlen=self.config.buffer_size)
        self._last_committed: str | None = None
        self._released: bool = True
        self._unknown_streak: int = 0

    def reset(self) -> None:
        self._buffer.clear()
        self._last_committed = None
        self._released = True
        self._unknown_streak = 0

    def update(
        self,
        label: str | None,
        confidence: float,
        tracking_valid: bool = True,
        tracking_score: float = 1.0,
    ) -> StabilizedOutput:
        """Ingest one frame's prediction and return stabilized state and newly committed token."""
        if not tracking_valid or tracking_score < self.config.min_tracking_score or label is None:
            self._buffer.clear()
            self._released = True
            self._unknown_streak = 0
            return StabilizedOutput(RecognitionState.NO_HAND, None, None, 0.0)

        if confidence < self.config.min_confidence:
            self._unknown_streak += 1
            if self._unknown_streak >= self.config.unknown_reset_frames:
                self._buffer.clear()
            return StabilizedOutput(RecognitionState.UNKNOWN, label, None, confidence)

        self._unknown_streak = 0

        if label == self.config.idle_label:
            self._buffer.clear()
            self._released = True
            return StabilizedOutput(RecognitionState.IDLE, self.config.idle_label, None, confidence)

        self._buffer.append(label)
        if len(self._buffer) < self.config.buffer_size:
            return StabilizedOutput(RecognitionState.COLLECTING, label, None, confidence)

        most_common = max(set(self._buffer), key=self._buffer.count)
        if self._buffer.count(most_common) < self.config.min_agreement:
            return StabilizedOutput(RecognitionState.COLLECTING, most_common, None, confidence)

        committed = None
        if self._released or most_common != self._last_committed:
            committed = most_common
            self._last_committed = most_common
            self._released = False

        return StabilizedOutput(RecognitionState.CONFIRMED, most_common, committed, confidence)
