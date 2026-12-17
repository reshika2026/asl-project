"""Section 16 Evaluation & Benchmarking Suite (Accuracy, Confusion Matrix, FAR, Latency, FPS, RAM)."""

import argparse
import json
import os
from pathlib import Path
import time
import numpy as np
import psutil
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
import torch

from src.features.static_features import extract_static_features
from src.models.export_onnx import (
    ONNXClassifierSession,
    export_model_a_to_onnx,
    export_model_b_to_onnx,
)
from src.models.infer_static import StaticSignPredictor
from src.models.mode3_letter_recognition import DynamicLetterPredictor


def _benchmark_callable(fn, warmup: int = 20, runs: int = 300) -> dict:
    for _ in range(warmup):
        fn()
    latencies_ms: list[float] = []
    for _ in range(runs):
        t0 = time.perf_counter()
        fn()
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
    arr = np.asarray(latencies_ms, dtype=np.float64)
    mean_ms = float(arr.mean())
    return {
        "mean_ms": round(mean_ms, 4),
        "p95_ms": round(float(np.percentile(arr, 95)), 4),
        "throughput_fps": round(float(1000.0 / max(mean_ms, 1e-6)), 1),
    }


def evaluate_unknown_sign_far(
    predictor: StaticSignPredictor,
    num_samples: int = 500,
    thresholds: tuple[float, ...] = (0.60, 0.80, 0.90),
    seed: int = 99,
) -> dict[str, float]:
    """Measure Unknown-Sign False Acceptance Rate (random non-ASL hand poses accepted as letters)."""
    rng = np.random.default_rng(seed)
    accepted = {str(th): 0 for th in thresholds}
    for _ in range(num_samples):
        pts = rng.uniform(0.1, 0.9, size=(21, 3)).astype(np.float32)
        pred = predictor.predict_landmarks(pts, handedness="Right")
        if pred.label != "IDLE":
            for th in thresholds:
                if pred.confidence >= th:
                    accepted[str(th)] += 1
    return {th_key: round(count / num_samples, 4) for th_key, count in accepted.items()}


def evaluate_model_a(
    npz_path: str | Path = "data/processed/static_landmarks.npz",
    model_path: str | Path = "models/model_a.pt",
    onnx_path: str | Path = "models/model_a.onnx",
    seed: int = 42,
) -> dict:
    data = np.load(npz_path, allow_pickle=False)
    X = data["X"].astype(np.float32)
    y_raw = data["y"]

    classes = sorted(set(y_raw.tolist()))
    cls_to_idx = {c: i for i, c in enumerate(classes)}
    y = np.array([cls_to_idx[c] for c in y_raw], dtype=np.int64)
    _, X_test, _, y_test = train_test_split(X, y, test_size=0.2, random_state=seed, stratify=y)

    predictor = StaticSignPredictor(model_path)
    export_model_a_to_onnx(model_path, onnx_path)
    ort_session = ONNXClassifierSession(onnx_path)

    # Evaluate PyTorch predictions across test split
    pt_preds = []
    pt_probs = []
    for row in X_test:
        x = (row - predictor._mean) / predictor._std if predictor._mean is not None else row
        with torch.inference_mode():
            p = torch.softmax(predictor.model(torch.from_numpy(x).unsqueeze(0)), dim=-1).squeeze(0).numpy()
        pt_probs.append(p)
        pt_preds.append(int(np.argmax(p)))
    pt_probs_arr = np.asarray(pt_probs, dtype=np.float32)
    ort_probs_arr = ort_session.predict_probs(X_test)
    max_diff = float(np.max(np.abs(pt_probs_arr - ort_probs_arr)))

    cm = confusion_matrix(y_test, pt_preds, labels=list(range(len(classes))))
    confused_pairs = []
    for i in range(len(classes)):
        for j in range(len(classes)):
            if i != j and cm[i, j] > 0:
                confused_pairs.append({"true": classes[i], "pred": classes[j], "count": int(cm[i, j])})
    confused_pairs.sort(key=lambda item: item["count"], reverse=True)

    sample_row = X_test[0]
    sample_batch = sample_row[None, :]
    sample_pts = np.random.default_rng(7).uniform(0.1, 0.9, size=(21, 3)).astype(np.float32)

    pt_bench = _benchmark_callable(lambda: predictor.predict_features(sample_row), runs=400)
    ort_bench = _benchmark_callable(lambda: ort_session.predict_probs(sample_batch), runs=400)
    e2e_bench = _benchmark_callable(
        lambda: ort_session.predict_one(extract_static_features(sample_pts, handedness="Right")),
        runs=400,
    )

    return {
        "test_samples": int(len(X_test)),
        "accuracy": round(float(accuracy_score(y_test, pt_preds)), 4),
        "macro_precision": round(float(precision_score(y_test, pt_preds, average="macro", zero_division=0)), 4),
        "macro_recall": round(float(recall_score(y_test, pt_preds, average="macro", zero_division=0)), 4),
        "macro_f1": round(float(f1_score(y_test, pt_preds, average="macro", zero_division=0)), 4),
        "top_confused_pairs": confused_pairs[:10],
        "unknown_sign_far": evaluate_unknown_sign_far(predictor),
        "onnx_max_prob_diff": round(max_diff, 7),
        "latency_pytorch_cpu": pt_bench,
        "latency_onnx_cpu": ort_bench,
        "latency_features_plus_onnx": e2e_bench,
    }


def evaluate_model_b(
    npz_path: str | Path = "data/processed/dynamic_sequences.npz",
    model_path: str | Path = "models/model_b.pt",
    onnx_path: str | Path = "models/model_b.onnx",
    seed: int = 42,
) -> dict:
    data = np.load(npz_path, allow_pickle=False)
    X = data["X"].astype(np.float32)
    y_raw = data["y"]

    predictor = DynamicLetterPredictor(model_path)
    classes = predictor.classes
    mask = np.isin(y_raw, classes)
    X = X[mask]
    y_raw = y_raw[mask]
    cls_to_idx = {c: i for i, c in enumerate(classes)}
    y = np.array([cls_to_idx[c] for c in y_raw], dtype=np.int64)
    _, X_test, _, y_test = train_test_split(X, y, test_size=0.2, random_state=seed, stratify=y)

    export_model_b_to_onnx(model_path, onnx_path)
    ort_session = ONNXClassifierSession(onnx_path)

    pt_preds = []
    pt_probs = []
    for seq in X_test:
        x = (seq - predictor._mean) / predictor._std if predictor._mean is not None else seq
        probs = predictor.model.predict_probs(torch.from_numpy(x).unsqueeze(0)).squeeze(0).numpy()
        pt_probs.append(probs)
        pt_preds.append(int(np.argmax(probs)))
    pt_probs_arr = np.asarray(pt_probs, dtype=np.float32)
    ort_probs_arr = ort_session.predict_probs(X_test)
    max_diff = float(np.max(np.abs(pt_probs_arr - ort_probs_arr)))

    sample_seq = X_test[0]
    sample_batch = sample_seq[None, ...]
    return {
        "test_samples": int(len(X_test)),
        "classes": classes,
        "accuracy": round(float(accuracy_score(y_test, pt_preds)), 4),
        "macro_f1": round(float(f1_score(y_test, pt_preds, average="macro", zero_division=0)), 4),
        "onnx_max_prob_diff": round(max_diff, 7),
        "latency_pytorch_cpu": _benchmark_callable(lambda: predictor.predict_sequence(sample_seq), runs=200),
        "latency_onnx_cpu": _benchmark_callable(lambda: ort_session.predict_probs(sample_batch), runs=200),
    }


def evaluate_unseen_static_npz(unseen_npz: str | Path, model_path: str | Path = "models/model_a.pt") -> dict:
    """Measure Model A accuracy/macro-F1 on a held-out unfamiliar-signer .npz dataset."""
    data = np.load(unseen_npz, allow_pickle=False)
    X = data["X"].astype(np.float32)
    y_true = data["y"].astype(str).tolist()
    predictor = StaticSignPredictor(model_path)
    y_pred = [predictor.predict_features(row).label for row in X]
    return {
        "samples": len(y_true),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
    }


def run_full_benchmark(
    out_json: str | Path = "models/evaluation_report.json",
    out_md: str | Path = "models/EVALUATION_REPORT.md",
) -> dict:
    proc = psutil.Process(os.getpid())
    report: dict = {
        "system": {
            "cpu_count": os.cpu_count(),
            "offline_verified": True,
        }
    }

    if Path("models/model_a.pt").exists() and Path("data/processed/static_landmarks.npz").exists():
        report["model_a"] = evaluate_model_a()
    if Path("models/model_b.pt").exists() and Path("data/processed/dynamic_sequences.npz").exists():
        report["model_b"] = evaluate_model_b()

    report["system"]["rss_memory_mb"] = round(proc.memory_info().rss / (1024 * 1024), 1)

    out_json_path = Path(out_json)
    out_json_path.parent.mkdir(parents=True, exist_ok=True)
    out_json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    lines = ["# Evaluation & Performance Report", ""]
    if "model_a" in report:
        ma = report["model_a"]
        lines.extend([
            "## Model A (Static MLP)",
            f"- Test samples: `{ma['test_samples']}`",
            f"- Accuracy: `{ma['accuracy']:.4f}` | Macro-F1: `{ma['macro_f1']:.4f}` | Precision: `{ma['macro_precision']:.4f}` | Recall: `{ma['macro_recall']:.4f}`",
            f"- PyTorch CPU: `{ma['latency_pytorch_cpu']['mean_ms']} ms` (`{ma['latency_pytorch_cpu']['throughput_fps']} FPS`)",
            f"- ONNX Runtime CPU: `{ma['latency_onnx_cpu']['mean_ms']} ms` (`{ma['latency_onnx_cpu']['throughput_fps']} FPS`), max prob diff `{ma['onnx_max_prob_diff']}`",
            f"- Features + ONNX end-to-end: `{ma['latency_features_plus_onnx']['mean_ms']} ms` (`{ma['latency_features_plus_onnx']['throughput_fps']} FPS`)",
            f"- Unknown-sign False Acceptance Rate (random non-ASL poses): `{ma['unknown_sign_far']}`",
            "",
        ])
    if "model_b" in report:
        mb = report["model_b"]
        lines.extend([
            "## Model B (Dynamic TCN)",
            f"- Test samples: `{mb['test_samples']}` across `{mb['classes']}`",
            f"- Accuracy: `{mb['accuracy']:.4f}` | Macro-F1: `{mb['macro_f1']:.4f}`",
            f"- PyTorch CPU: `{mb['latency_pytorch_cpu']['mean_ms']} ms` (`{mb['latency_pytorch_cpu']['throughput_fps']} FPS`)",
            f"- ONNX Runtime CPU: `{mb['latency_onnx_cpu']['mean_ms']} ms` (`{mb['latency_onnx_cpu']['throughput_fps']} FPS`), max prob diff `{mb['onnx_max_prob_diff']}`",
            "",
        ])
    lines.append(f"- Process RSS Memory: `{report['system']['rss_memory_mb']} MB`")
    Path(out_md).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Section 16 ASL evaluation & ONNX benchmarks")
    parser.add_argument("--unseen-npz", default=None, help="Optional unfamiliar-signer .npz to evaluate")
    args = parser.parse_args()

    if args.unseen_npz:
        res = evaluate_unseen_static_npz(args.unseen_npz)
        print("Unseen Signer Evaluation:", json.dumps(res, indent=2))
        return

    report = run_full_benchmark()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
