"""Models B & D: Custom PyTorch Temporal Convolutional Network (TCN) for dynamic signs."""

from pathlib import Path
from typing import Sequence
import torch
import torch.nn as nn

from src.features.dynamic_features import DYNAMIC_FEATURE_DIM


class TemporalBlock(nn.Module):
    """Residual dilated 1D convolution block for temporal sequence modeling."""

    def __init__(
        self,
        in_channels: int,
        out_channels: int,
        kernel_size: int = 3,
        dilation: int = 1,
        dropout: float = 0.2,
    ) -> None:
        super().__init__()
        padding = (kernel_size - 1) * dilation // 2
        self.conv1 = nn.Conv1d(in_channels, out_channels, kernel_size, padding=padding, dilation=dilation)
        self.bn1 = nn.BatchNorm1d(out_channels)
        self.conv2 = nn.Conv1d(out_channels, out_channels, kernel_size, padding=padding, dilation=dilation)
        self.bn2 = nn.BatchNorm1d(out_channels)
        self.act = nn.ReLU(inplace=True)
        self.drop = nn.Dropout(dropout)
        self.downsample = (
            nn.Conv1d(in_channels, out_channels, kernel_size=1)
            if in_channels != out_channels
            else nn.Identity()
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out = self.drop(self.act(self.bn1(self.conv1(x))))
        out = self.drop(self.act(self.bn2(self.conv2(out))))
        return self.act(out + self.downsample(x))


class DynamicSignTCN(nn.Module):
    """Compact TCN classifier over (batch, seq_len, feature_dim) sequences."""

    def __init__(
        self,
        num_classes: int,
        input_dim: int = DYNAMIC_FEATURE_DIM,
        channels: Sequence[int] = (64, 128, 128),
        kernel_size: int = 3,
        dropout: float = 0.2,
    ) -> None:
        super().__init__()
        self.input_dim = input_dim
        self.num_classes = num_classes
        self.channels = list(channels)
        self.kernel_size = kernel_size
        self.dropout_rate = dropout

        blocks: list[nn.Module] = []
        in_ch = input_dim
        for i, out_ch in enumerate(channels):
            blocks.append(
                TemporalBlock(
                    in_ch,
                    out_ch,
                    kernel_size=kernel_size,
                    dilation=2**i,
                    dropout=dropout,
                )
            )
            in_ch = out_ch
        self.tcn = nn.Sequential(*blocks)
        self.head = nn.Sequential(
            nn.Linear(in_ch * 2, 64),
            nn.ReLU(inplace=True),
            nn.Dropout(dropout),
            nn.Linear(64, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: (B, T, D) -> (B, D, T)
        h = self.tcn(x.transpose(1, 2))
        avg_pool = h.mean(dim=-1)
        max_pool = h.max(dim=-1).values
        return self.head(torch.cat([avg_pool, max_pool], dim=-1))

    @torch.inference_mode()
    def predict_probs(self, x: torch.Tensor) -> torch.Tensor:
        self.eval()
        return torch.softmax(self.forward(x), dim=-1)


def save_dynamic_tcn(
    path: str | Path,
    model: DynamicSignTCN,
    classes: Sequence[str],
    seq_len: int = 30,
    feature_mean: list[float] | None = None,
    feature_std: list[float] | None = None,
) -> None:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "state_dict": model.state_dict(),
            "input_dim": model.input_dim,
            "num_classes": model.num_classes,
            "channels": model.channels,
            "kernel_size": model.kernel_size,
            "dropout": model.dropout_rate,
            "classes": list(classes),
            "seq_len": int(seq_len),
            "feature_mean": feature_mean,
            "feature_std": feature_std,
        },
        out_path,
    )


def load_dynamic_tcn(path: str | Path, map_location: str = "cpu") -> tuple[DynamicSignTCN, dict]:
    ckpt = torch.load(path, map_location=map_location, weights_only=True)
    model = DynamicSignTCN(
        num_classes=ckpt["num_classes"],
        input_dim=ckpt["input_dim"],
        channels=ckpt["channels"],
        kernel_size=ckpt["kernel_size"],
        dropout=ckpt["dropout"],
    )
    model.load_state_dict(ckpt["state_dict"])
    model.eval()
    return model, ckpt
