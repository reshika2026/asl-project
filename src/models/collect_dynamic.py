"""Collect 30-frame dynamic sign sequences from webcam or video/frame folders."""

import argparse
from pathlib import Path
import time
import cv2
import mediapipe as mp
import numpy as np

from src.cv.hand_tracker import HandTracker
from src.features.dynamic_features import DYNAMIC_FEATURE_DIM, extract_dynamic_sequence


def append_sequences(out_path: str | Path, new_X: np.ndarray, new_y: np.ndarray) -> tuple[int, dict[str, int]]:
    """Append sequences to an existing .npz archive (or create one) and return counts."""
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        old = np.load(path, allow_pickle=False)
        X = np.concatenate([old["X"], new_X], axis=0)
        y = np.concatenate([old["y"], new_y], axis=0)
    else:
        X = new_X
        y = new_y
    np.savez_compressed(path, X=X.astype(np.float32), y=y.astype(str))
    counts: dict[str, int] = {}
    for label in y.tolist():
        counts[label] = counts.get(label, 0) + 1
    return len(X), dict(sorted(counts.items()))


def collect_webcam_sequences(
    label: str,
    num_sequences: int = 20,
    seq_len: int = 30,
    out_path: str | Path = "data/processed/dynamic_sequences.npz",
) -> None:
    """Interactive webcam recorder: press SPACE to record a 30-frame clip, ESC to quit."""
    label = label.strip().upper()
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Could not open webcam (index 0).")

    draw = mp.solutions.drawing_utils
    connections = mp.solutions.hands.HAND_CONNECTIONS

    recorded_X: list[np.ndarray] = []
    recording = False
    frames_lm: list[np.ndarray | None] = []
    frames_hand: list[str | None] = []
    frames_ts: list[float] = []

    with HandTracker(min_detection_confidence=0.7, min_tracking_confidence=0.7) as tracker:
        while len(recorded_X) < num_sequences:
            ok, frame = cap.read()
            if not ok:
                break

            det = tracker.process_bgr(frame, flip_horizontal=True)
            display = cv2.flip(frame, 1)

            if det is not None:
                draw.draw_landmarks(display, det.raw_landmarks, connections)

            if recording:
                frames_lm.append(det.landmarks if det is not None else None)
                frames_hand.append(det.handedness if det is not None else None)
                frames_ts.append(time.perf_counter())
                if len(frames_lm) == seq_len:
                    seq_feats = extract_dynamic_sequence(frames_lm, frames_hand, frames_ts)
                    recorded_X.append(seq_feats)
                    recording = False
                    frames_lm.clear()
                    frames_hand.clear()
                    frames_ts.clear()

            h, w, _ = display.shape
            cv2.rectangle(display, (0, 0), (w, 85), (0, 0, 0), -1)
            msg = (
                f"RECORDING {label} ({len(frames_lm)}/{seq_len})"
                if recording
                else f"Label: {label} [{len(recorded_X)}/{num_sequences}] - Press SPACE to record, ESC to quit"
            )
            color = (0, 0, 255) if recording else (0, 255, 0)
            cv2.putText(display, msg, (15, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
            cv2.imshow("Collect Dynamic Sign", display)

            key = cv2.waitKey(1) & 0xFF
            if key == 27:
                break
            if key == ord(" ") and not recording:
                recording = True
                frames_lm.clear()
                frames_hand.clear()
                frames_ts.clear()

    cap.release()
    cv2.destroyAllWindows()

    if recorded_X:
        X_new = np.stack(recorded_X).astype(np.float32)
        y_new = np.array([label] * len(recorded_X), dtype=str)
        total, counts = append_sequences(out_path, X_new, y_new)
        print(f"Saved {len(recorded_X)} sequences for '{label}'. Total={total}, Counts={counts}")
    else:
        print("No sequences recorded.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Record 30-frame dynamic ASL sequences")
    parser.add_argument("--label", required=True, help="Target label (e.g. J, Z, HELLO, THANKS, YES, NO, HELP)")
    parser.add_argument("--count", type=int, default=20, help="Number of sequences to record")
    parser.add_argument("--seq-len", type=int, default=30, help="Frames per sequence")
    parser.add_argument("--out", default="data/processed/dynamic_sequences.npz")
    args = parser.parse_args()

    collect_webcam_sequences(
        label=args.label,
        num_sequences=args.count,
        seq_len=args.seq_len,
        out_path=args.out,
    )


if __name__ == "__main__":
    main()
