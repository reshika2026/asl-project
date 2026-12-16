import numpy as np
import torch

from src.features.dynamic_features import DYNAMIC_FEATURE_DIM
from src.models.collect_dynamic import append_sequences
from src.models.tcn_dynamic import DynamicSignTCN, load_dynamic_tcn, save_dynamic_tcn


def test_tcn_forward_and_save_roundtrip(tmp_path):
    classes = ["IDLE", "J", "Z"]
    model = DynamicSignTCN(num_classes=len(classes), input_dim=DYNAMIC_FEATURE_DIM)
    x = torch.randn(4, 30, DYNAMIC_FEATURE_DIM)
    probs = model.predict_probs(x)
    assert probs.shape == (4, 3)
    assert torch.allclose(probs.sum(dim=-1), torch.ones(4), atol=1e-5)

    ckpt_path = tmp_path / "model_b.pt"
    save_dynamic_tcn(ckpt_path, model, classes=classes, seq_len=30)
    loaded, meta = load_dynamic_tcn(ckpt_path)

    assert meta["classes"] == classes
    assert meta["seq_len"] == 30
    assert torch.allclose(model.predict_probs(x), loaded.predict_probs(x), atol=1e-6)


def test_append_sequences_accumulates_cleanly(tmp_path):
    out = tmp_path / "dyn.npz"
    x1 = np.zeros((2, 30, DYNAMIC_FEATURE_DIM), dtype=np.float32)
    y1 = np.array(["J", "J"])
    total1, counts1 = append_sequences(out, x1, y1)
    assert total1 == 2
    assert counts1 == {"J": 2}

    x2 = np.ones((3, 30, DYNAMIC_FEATURE_DIM), dtype=np.float32)
    y2 = np.array(["Z", "Z", "IDLE"])
    total2, counts2 = append_sequences(out, x2, y2)
    assert total2 == 5
    assert counts2 == {"IDLE": 1, "J": 2, "Z": 2}
