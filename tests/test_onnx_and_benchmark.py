import numpy as np

from src.features.dynamic_features import DYNAMIC_FEATURE_DIM
from src.features.static_features import STATIC_FEATURE_DIM
from src.models.export_onnx import (
    ONNXClassifierSession,
    export_model_a_to_onnx,
    export_model_b_to_onnx,
)
from src.models.mlp_static import StaticSignMLP, save_model_a
from src.models.tcn_dynamic import DynamicSignTCN, save_dynamic_tcn


def test_onnx_export_matches_pytorch_for_model_a_and_b(tmp_path):
    # Model A roundtrip
    classes_a = ["A", "B", "IDLE"]
    model_a = StaticSignMLP(num_classes=len(classes_a), input_dim=STATIC_FEATURE_DIM)
    pt_a = tmp_path / "model_a.pt"
    onnx_a = tmp_path / "model_a.onnx"
    mean_a = np.zeros(STATIC_FEATURE_DIM, dtype=np.float32)
    std_a = np.ones(STATIC_FEATURE_DIM, dtype=np.float32)
    save_model_a(pt_a, model_a, classes=classes_a, feature_mean=mean_a.tolist(), feature_std=std_a.tolist())
    export_model_a_to_onnx(pt_a, onnx_a)

    ort_a = ONNXClassifierSession(onnx_a)
    x_a = np.random.default_rng(1).normal(size=(3, STATIC_FEATURE_DIM)).astype(np.float32)
    import torch
    pt_probs_a = model_a.predict_probs(torch.from_numpy(x_a)).numpy()
    ort_probs_a = ort_a.predict_probs(x_a)
    np.testing.assert_allclose(pt_probs_a, ort_probs_a, atol=1e-5)

    # Model B roundtrip
    classes_b = ["IDLE", "J", "Z"]
    model_b = DynamicSignTCN(num_classes=len(classes_b), input_dim=DYNAMIC_FEATURE_DIM)
    pt_b = tmp_path / "model_b.pt"
    onnx_b = tmp_path / "model_b.onnx"
    mean_b = np.zeros(DYNAMIC_FEATURE_DIM, dtype=np.float32)
    std_b = np.ones(DYNAMIC_FEATURE_DIM, dtype=np.float32)
    save_dynamic_tcn(pt_b, model_b, classes=classes_b, seq_len=10, feature_mean=mean_b.tolist(), feature_std=std_b.tolist())
    export_model_b_to_onnx(pt_b, onnx_b)

    ort_b = ONNXClassifierSession(onnx_b)
    x_b = np.random.default_rng(2).normal(size=(2, 10, DYNAMIC_FEATURE_DIM)).astype(np.float32)
    pt_probs_b = model_b.predict_probs(torch.from_numpy(x_b)).numpy()
    ort_probs_b = ort_b.predict_probs(x_b)
    np.testing.assert_allclose(pt_probs_b, ort_probs_b, atol=1e-5)
