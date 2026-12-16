import torch

from src.features.static_features import STATIC_FEATURE_DIM
from src.models.mlp_static import StaticSignMLP, load_model_a, save_model_a


def test_mlp_forward_and_probabilities():
    model = StaticSignMLP(num_classes=25, input_dim=STATIC_FEATURE_DIM)
    x = torch.randn(4, STATIC_FEATURE_DIM)
    probs = model.predict_probs(x)
    assert probs.shape == (4, 25)
    assert torch.allclose(probs.sum(dim=-1), torch.ones(4), atol=1e-5)


def test_mlp_save_and_load_roundtrip(tmp_path):
    classes = ["A", "B", "IDLE"]
    model = StaticSignMLP(num_classes=len(classes), input_dim=STATIC_FEATURE_DIM)
    ckpt_path = tmp_path / "model_a.pt"

    save_model_a(ckpt_path, model, classes=classes, temperature=1.1)
    loaded, meta = load_model_a(ckpt_path)

    x = torch.randn(2, STATIC_FEATURE_DIM)
    assert meta["classes"] == classes
    assert torch.allclose(model.predict_probs(x), loaded.predict_probs(x), atol=1e-6)
