"""Model A: Custom PyTorch MLP for static ASL alphabet & control gesture recognition."""

from pathlib import Path
from typing import Sequence
import torch
import torch.nn as nn

from src.features.static_features import STATIC_FEATURE_DIM


class StaticSignMLP(nn.Module):
    """Lightweight MLP classifier over normalized static hand landmark features."""

    def __init__(
        self,
        num_classes: int,
        input_dim: int = STATIC_FEATURE_DIM,
        hidden_dims: Sequence[int] = (256, 128, 64),
        dropout: float = 0.25,
    ) -> None:
        super().__init__()
        self.input_dim = input_dim
        self.num_classes = num_classes
        self.hidden_dims = list(hidden_dims)
        self.dropout_rate = dropout

        layers: list[nn.Module] = []
        in_dim = input_dim
        for h_dim in hidden_dims:
            layers.extend([
                nn.Linear(in_dim, h_dim),
                nn.BatchNorm1d(h_dim),
                nn.ReLU(inplace=True),
                nn.Dropout(dropout),
            ])
            in_dim = h_dim
        layers.append(nn.Linear(in_dim, num_classes))
        self.net = nn.Sequential(*layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)

    @torch.inference_mode()
    def predict_probs(self, x: torch.Tensor) -> torch.Tensor:
        self.eval()
        logits = self.forward(x)
        return torch.softmax(logits, dim=-1)


def save_model_a(
    path: str | Path,
    model: StaticSignMLP,
    classes: Sequence[str],
    feature_mean: list[float] | None = None,
    feature_std: list[float] | None = None,
    temperature: float = 1.0,
) -> None:
    """Save Model A weights alongside architecture config and class labels."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "state_dict": model.state_dict(),
            "input_dim": model.input_dim,
            "num_classes": model.num_classes,
            "hidden_dims": model.hidden_dims,
            "dropout": model.dropout_rate,
            "classes": list(classes),
            "feature_mean": feature_mean,
            "feature_std": feature_std,
            "temperature": float(temperature),
        },
        out_path,
    )


def load_model_a(path: str | Path, map_location: str = "cpu") -> tuple[StaticSignMLP, dict]:
    """Load Model A checkpoint and metadata."""
    ckpt = torch.load(path, map_location=map_location, weights_only=True)
    model = StaticSignMLP(
        num_classes=ckpt["num_classes"],
        input_dim=ckpt["input_dim"],
        hidden_dims=ckpt["hidden_dims"],
        dropout=ckpt["dropout"],
    )
    model.load_state_dict(ckpt["state_dict"])
    model.eval()
    return model, ckpt
