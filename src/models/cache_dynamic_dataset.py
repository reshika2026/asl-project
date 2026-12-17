"""Extract and cache 30-frame dynamic ASL sequences from ASL_dynamic frame/video folders."""

import argparse
from pathlib import Path
import cv2
import numpy as np

from src.cv.hand_tracker import HandTracker
from src.features.dynamic_features import extract_dynamic_sequence
from src.models.collect_dynamic import append_sequences

IMAGE_EXTS = {".jpg", ".jpeg", ".png"}
VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv"}
SINGLE_LETTERS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ")


def resample_indices(total: int, target_len: int = 30) -> list[int]:
    """Uniformly sample or pad frame indices to exact target_len."""
    if total <= 0:
        return []
    return np.linspace(0, total - 1, num=target_len, dtype=int).tolist()


def extract_sequence_from_frames(
    frame_paths: list[Path],
    tracker: HandTracker,
    seq_len: int = 30,
    flip_horizontal: bool = True,
) -> np.ndarray | None:
    indices = resample_indices(len(frame_paths), seq_len)
    if not indices:
        return None
    lms, hands, ts = [], [], []
    valid_count = 0
    for i, idx in enumerate(indices):
        img = cv2.imread(str(frame_paths[idx]))
        det = tracker.process_bgr(img, flip_horizontal=flip_horizontal)
        if det is not None:
            valid_count += 1
            lms.append(det.landmarks)
            hands.append(det.handedness)
        else:
            lms.append(None)
            hands.append(None)
        ts.append(i / 30.0)
    if valid_count < max(5, seq_len // 4):
        return None
    return extract_dynamic_sequence(lms, hands, ts)


def extract_sequence_from_video(
    video_path: Path,
    tracker: HandTracker,
    seq_len: int = 30,
    flip_horizontal: bool = True,
) -> np.ndarray | None:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return None
    frames = []
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frames.append(frame)
    finally:
        cap.release()

    indices = resample_indices(len(frames), seq_len)
    if not indices:
        return None
    lms, hands, ts = [], [], []
    valid_count = 0
    for i, idx in enumerate(indices):
        det = tracker.process_bgr(frames[idx], flip_horizontal=flip_horizontal)
        if det is not None:
            valid_count += 1
            lms.append(det.landmarks)
            hands.append(det.handedness)
        else:
            lms.append(None)
            hands.append(None)
        ts.append(i / 30.0)
    if valid_count < max(5, seq_len // 4):
        return None
    return extract_dynamic_sequence(lms, hands, ts)


def resolve_dynamic_root(root_dir: str | Path) -> Path:
    root = Path(root_dir)
    if not root.exists():
        raise FileNotFoundError(f"Dynamic dataset root does not exist: {root}")
    subdirs = [p for p in root.iterdir() if p.is_dir()]
    if len(subdirs) == 1 and subdirs[0].name.upper() not in SINGLE_LETTERS:
        inner = [p for p in subdirs[0].iterdir() if p.is_dir()]
        if inner:
            return subdirs[0]
    return root


def extract_dynamic_folder(
    root_dir: str | Path,
    out_path: str | Path = "data/processed/dynamic_sequences.npz",
    seq_len: int = 30,
    words_only: bool = True,
    flip_horizontal: bool = True,
) -> tuple[int, dict[str, int]]:
    root = resolve_dynamic_root(root_dir)
    X_list: list[np.ndarray] = []
    y_list: list[str] = []

    with HandTracker(static_image_mode=False, min_detection_confidence=0.5, min_tracking_confidence=0.5) as tracker:
        for class_dir in sorted(p for p in root.iterdir() if p.is_dir()):
            label = class_dir.name.strip().upper().replace("_", " ")
            if words_only and label in SINGLE_LETTERS:
                continue

            # Look for clip subfolders containing frames, or video files directly
            clip_dirs = sorted(p for p in class_dir.iterdir() if p.is_dir())
            videos = sorted(p for p in class_dir.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO_EXTS)

            extracted = 0
            if clip_dirs:
                for clip in clip_dirs:
                    imgs = sorted(p for p in clip.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
                    if not imgs:
                        continue
                    seq = extract_sequence_from_frames(imgs, tracker, seq_len=seq_len, flip_horizontal=flip_horizontal)
                    if seq is not None:
                        X_list.append(seq)
                        y_list.append(label)
                        extracted += 1
            elif videos:
                for vid in videos:
                    seq = extract_sequence_from_video(vid, tracker, seq_len=seq_len, flip_horizontal=flip_horizontal)
                    if seq is not None:
                        X_list.append(seq)
                        y_list.append(label)
                        extracted += 1
            print(f"[{root.name}] {label}: {extracted} sequences")

    if not X_list:
        raise SystemExit(f"No valid dynamic sequences found under {root}")

    return append_sequences(out_path, np.stack(X_list), np.asarray(y_list, dtype=str))


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract 30-frame word sequences from ASL_dynamic folder")
    parser.add_argument("--root", default="data/ASL_dynamic", help="Path to extracted ASL_dynamic folder")
    parser.add_argument("--out", default="data/processed/dynamic_sequences.npz")
    parser.add_argument("--seq-len", type=int, default=30)
    parser.add_argument("--include-letters", action="store_true", help="Include A-Z dynamic clips too")
    parser.add_argument("--no-flip", action="store_true")
    args = parser.parse_args()

    total, counts = extract_dynamic_folder(
        root_dir=args.root,
        out_path=args.out,
        seq_len=args.seq_len,
        words_only=not args.include_letters,
        flip_horizontal=not args.no_flip,
    )
    print(f"Saved dynamic cache -> {args.out} (total={total}, counts={counts})")


if __name__ == "__main__":
    main()
