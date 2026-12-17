"""ONNX export and ONNX Runtime CPU inference wrappers for Models A and B (Section 14)."""

import json
from pathlib import Path
import numpy as np
import onnxruntime as ort
import torch

from src.models.mlp_static import load_model_a
from src.models.tcn_dynamic import load_dynamic_tcn


def export_model_a_to_onnx(
    ckpt_path: str | Path = "models/model_a.pt",
    onnx_path: str | Path = "models/model_a.onnx",
) -> Path:
    """Export Model A (StaticSignMLP) and its standardization metadata to ONNX."""
    model, meta = load_model_a(ckpt_path, map_location="cpu")
    model.eval()
    dummy = torch.zeros(1, int(meta["input_dim"]), dtype=torch.float32)

    out_path = Path(onnx_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    torch.onnx.export(
        model,
        dummy,
        str(out_path),
        input_names=["features"],
        output_names=["logits"],
        dynamic_axes={"features": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=17,
        dynamo=False,
    )
    meta_out = out_path.with_suffix(".json")
    meta_out.write_text(
        json.dumps(
            {
                "classes": meta["classes"],
                "input_dim": meta["input_dim"],
                "feature_mean": meta.get("feature_mean"),
                "feature_std": meta.get("feature_std"),
                "temperature": meta.get("temperature", 1.0),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return out_path


def export_model_b_to_onnx(
    ckpt_path: str | Path = "models/model_b.pt",
    onnx_path: str | Path = "models/model_b.onnx",
) -> Path:
    """Export Model B (DynamicSignTCN) and its metadata to ONNX."""
    model, meta = load_dynamic_tcn(ckpt_path, map_location="cpu")
    model.eval()
    seq_len = int(meta.get("seq_len", 30))
    input_dim = int(meta["input_dim"])
    dummy = torch.zeros(1, seq_len, input_dim, dtype=torch.float32)

    out_path = Path(onnx_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    torch.onnx.export(
        model,
        dummy,
        str(out_path),
        input_names=["sequence"],
        output_names=["logits"],
        dynamic_axes={"sequence": {0: "batch", 1: "seq_len"}, "logits": {0: "batch"}},
        opset_version=17,
        dynamo=False,
    )
    meta_out = out_path.with_suffix(".json")
    meta_out.write_text(
        json.dumps(
            {
                "classes": meta["classes"],
                "seq_len": seq_len,
                "input_dim": input_dim,
                "feature_mean": meta.get("feature_mean"),
                "feature_std": meta.get("feature_std"),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return out_path


class ONNXClassifierSession:
    """Portable ONNX Runtime CPU inference session matching PyTorch checkpoint normalization."""

    def __init__(self, onnx_path: str | Path) -> None:
        path = Path(onnx_path)
        meta_path = path.with_suffix(".json")
        self.meta = json.loads(meta_path.read_text(encoding="utf-8"))
        self.classes: list[str] = self.meta["classes"]
        mean = self.meta.get("feature_mean")
        std = self.meta.get("feature_std")
        self._mean = np.asarray(mean, dtype=np.float32) if mean is not None else None
        self._std = np.asarray(std, dtype=np.float32) if std is not None else None
        self._temperature = float(self.meta.get("temperature", 1.0))

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        self._session = ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])
        self._input_name = self._session.get_inputs()[0].name

    def predict_probs(self, x: np.ndarray) -> np.ndarray:
        arr = np.asarray(x, dtype=np.float32)
        if self._mean is not None and self._std is not None:
            arr = (arr - self._mean) / self._std
        logits = self._session.run(None, {self._input_name: arr})[0] / max(self._temperature, 1e-3)
        shifted = logits - np.max(logits, axis=-1, keepdims=True)
        exps = np.exp(shifted)
        return exps / np.sum(exps, axis=-1, keepdims=True)

    def predict_one(self, x: np.ndarray) -> tuple[str, float]:
        probs = self.predict_probs(x[None, ...])[0]
        idx = int(np.argmax(probs))
        return self.classes[idx], float(probs[idx])


def main() -> None:
    if Path("models/model_a.pt").exists():
        p = export_model_a_to_onnx()
        print(f"Exported Model A -> {p}")
    if Path("models/model_b.pt").exists():
        p = export_model_b_to_onnx()
        print(f"Exported Model B -> {p}")


if __name__ == "__main__":
    main()
