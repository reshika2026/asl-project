"""Cache static ASL landmark features into compressed .npz archives (Section 6)."""

import argparse
import csv
from pathlib import Path
import random
import cv2
import numpy as np

from src.cv.hand_tracker import HandTracker
from src.features.static_features import extract_static_features

SKIP_LABELS = {"J", "Z", "DEL", "NOTHING", "SPACE"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png"}


def load_from_legacy_csv(csv_path: str | Path, labels_filter: set[str] | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Upgrade 63-D landmark rows from data/static.csv into 94-D static feature vectors."""
    features: list[np.ndarray] = []
    labels: list[str] = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.reader(f):
            if not row or len(row) != 64:
                continue
            label = row[0].strip()
            if labels_filter is not None and label not in labels_filter:
                continue
            pts = np.asarray(row[1:], dtype=np.float32).reshape(21, 3)
            vec = extract_static_features(pts, handedness=None)
            if vec[-1] == 1.0:
                features.append(vec)
                labels.append(label)
    if not features:
        return np.empty((0, 94), dtype=np.float32), np.empty((0,), dtype=str)
    return np.stack(features), np.asarray(labels)


def resolve_class_root(root_dir: str | Path) -> Path:
    """Resolve one level of nested dataset subfolder (e.g., SignAlphaSet/SignAlphaSet/A)."""
    root = Path(root_dir)
    if not root.exists():
        raise FileNotFoundError(f"Image root does not exist: {root}")
    subdirs = [p for p in root.iterdir() if p.is_dir()]
    if len(subdirs) == 1 and not any(p.name.upper() in {"A", "B", "C"} for p in subdirs):
        return subdirs[0]
    return root


def extract_from_image_dirs(
    root_dir: str | Path,
    limit_per_class: int = 300,
    seed: int = 42,
    flip_horizontal: bool = True,
) -> tuple[np.ndarray, np.ndarray]:
    """Extract and cache 94-D features directly from class-named image folders."""
    rng = random.Random(seed)
    root = resolve_class_root(root_dir)
    features: list[np.ndarray] = []
    labels: list[str] = []

    with HandTracker(static_image_mode=True, min_detection_confidence=0.5) as tracker:
        for class_dir in sorted(p for p in root.iterdir() if p.is_dir()):
            label = class_dir.name.upper()
            if label in SKIP_LABELS:
                continue
            files = sorted(
                p for p in class_dir.rglob("*")
                if p.is_file() and p.suffix.lower() in IMAGE_EXTS
            )
            if limit_per_class > 0 and len(files) > limit_per_class:
                files = rng.sample(files, limit_per_class)
            n_ok = 0
            for img_path in files:
                img = cv2.imread(str(img_path))
                det = tracker.process_bgr(img, flip_horizontal=flip_horizontal)
                if det is None:
                    continue
                vec = extract_static_features(det.landmarks, handedness=det.handedness)
                if vec[-1] == 1.0:
                    features.append(vec)
                    labels.append(label)
                    n_ok += 1
            print(f"[{root.name}] {label}: {n_ok}/{len(files)}")

    if not features:
        return np.empty((0, 94), dtype=np.float32), np.empty((0,), dtype=str)
    return np.stack(features), np.asarray(labels)


def save_static_cache(out_path: str | Path, X: np.ndarray, y: np.ndarray) -> None:
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, X=X.astype(np.float32), y=y.astype(str))
    print(f"Cached {len(X)} samples across {len(set(y.tolist()))} classes -> {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Cache static ASL features to .npz")
    parser.add_argument("--csv", default="data/static.csv", help="Existing CSV landmark file")
    parser.add_argument(
        "--image-root",
        action="append",
        default=[],
        help="Image folder root (repeatable, e.g. --image-root data/SignAlphaSet)",
    )
    parser.add_argument("--limit", type=int, default=300, help="Max images per class (0 = all)")
    parser.add_argument("--no-flip", action="store_true", help="Disable horizontal flip before detection")
    parser.add_argument("--out", default="data/processed/static_landmarks.npz", help="Output .npz path")
    args = parser.parse_args()

    X_parts, y_parts = [], []
    if args.csv and Path(args.csv).exists():
        X_csv, y_csv = load_from_legacy_csv(args.csv)
        if len(X_csv):
            X_parts.append(X_csv)
            y_parts.append(y_csv)
            print(f"Loaded {len(X_csv)} upgraded samples from {args.csv}")

    for img_root in args.image_root:
        if Path(img_root).exists():
            X_img, y_img = extract_from_image_dirs(
                img_root,
                limit_per_class=args.limit,
                flip_horizontal=not args.no_flip,
            )
            if len(X_img):
                X_parts.append(X_img)
                y_parts.append(y_img)
        else:
            print(f"Warning: image root not found, skipping: {img_root}")

    if not X_parts:
        raise SystemExit("No samples found to cache.")

    X = np.concatenate(X_parts, axis=0)
    y = np.concatenate(y_parts, axis=0)
    save_static_cache(args.out, X, y)


if __name__ == "__main__":
    main()
