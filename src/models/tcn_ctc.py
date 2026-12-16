"""Model C: Custom PyTorch TCN + CTC Loss for continuous ASL fingerspelling (Section 4)."""

from pathlib import Path
from typing import Sequence
import torch
import torch.nn as nn

from src.features.dynamic_features import DYNAMIC_FEATURE_DIM
from src.models.tcn_dynamic import TemporalBlock

CTC_BLANK = "<BLANK>"
DEFAULT_CTC_CHARS = tuple("ABCDEFGHIJKLMNOPQRSTUVWXYZ ")
DEFAULT_CTC_VOCAB = (CTC_BLANK,) + DEFAULT_CTC_CHARS


class ContinuousFingerspellingTCN(nn.Module):
    """Frame-synchronous TCN outputting per-timestep CTC logits of shape (B, T, V)."""

    def __init__(
        self,
        vocab: Sequence[str] = DEFAULT_CTC_VOCAB,
        input_dim: int = DYNAMIC_FEATURE_DIM,
        channels: Sequence[int] = (128, 128, 256),
        kernel_size: int = 3,
        dropout: float = 0.25,
    ) -> None:
        super().__init__()
        self.vocab = tuple(vocab)
        self.input_dim = input_dim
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
        self.classifier = nn.Linear(in_ch, len(self.vocab))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: (B, T, D) -> TCN expects (B, D, T) -> back to (B, T, V)
        h = self.tcn(x.transpose(1, 2)).transpose(1, 2)
        return self.classifier(h)

    @torch.inference_mode()
    def predict_log_probs(self, x: torch.Tensor) -> torch.Tensor:
        self.eval()
        return torch.log_softmax(self.forward(x), dim=-1)


def ctc_greedy_decode(
    logits: torch.Tensor,
    vocab: Sequence[str] = DEFAULT_CTC_VOCAB,
    seq_lengths: Sequence[int] | None = None,
    blank_idx: int = 0,
) -> list[str]:
    """Collapse repeated frame predictions and strip CTC blank tokens."""
    best_ids = logits.argmax(dim=-1).cpu().tolist()
    results: list[str] = []
    for b_idx, row in enumerate(best_ids):
        limit = seq_lengths[b_idx] if seq_lengths is not None else len(row)
        chars: list[str] = []
        prev = None
        for idx in row[:limit]:
            if idx != blank_idx and idx != prev:
                chars.append(vocab[idx])
            prev = idx
        results.append("".join(chars))
    return results


def _levenshtein(seq_a: Sequence, seq_b: Sequence) -> int:
    if len(seq_a) < len(seq_b):
        seq_a, seq_b = seq_b, seq_a
    prev_row = list(range(len(seq_b) + 1))
    for i, item_a in enumerate(seq_a, start=1):
        curr_row = [i]
        for j, item_b in enumerate(seq_b, start=1):
            cost = 0 if item_a == item_b else 1
            curr_row.append(min(curr_row[-1] + 1, prev_row[j] + 1, prev_row[j - 1] + cost))
        prev_row = curr_row
    return prev_row[-1]


def character_error_rate(predictions: Sequence[str], references: Sequence[str]) -> float:
    """Compute corpus-level Character Error Rate (CER)."""
    total_edits = 0
    total_chars = 0
    for pred, ref in zip(predictions, references):
        total_edits += _levenshtein(list(pred), list(ref))
        total_chars += len(ref)
    return float(total_edits / max(1, total_chars))


def word_error_rate(predictions: Sequence[str], references: Sequence[str]) -> float:
    """Compute corpus-level Word Error Rate (WER)."""
    total_edits = 0
    total_words = 0
    for pred, ref in zip(predictions, references):
        pred_words = pred.split()
        ref_words = ref.split()
        total_edits += _levenshtein(pred_words, ref_words)
        total_words += len(ref_words)
    return float(total_edits / max(1, total_words))


def save_model_c(
    path: str | Path,
    model: ContinuousFingerspellingTCN,
    feature_mean: list[float] | None = None,
    feature_std: list[float] | None = None,
) -> None:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "state_dict": model.state_dict(),
            "vocab": list(model.vocab),
            "input_dim": model.input_dim,
            "channels": model.channels,
            "kernel_size": model.kernel_size,
            "dropout": model.dropout_rate,
            "feature_mean": feature_mean,
            "feature_std": feature_std,
        },
        out_path,
    )


def load_model_c(path: str | Path, map_location: str = "cpu") -> tuple[ContinuousFingerspellingTCN, dict]:
    ckpt = torch.load(path, map_location=map_location, weights_only=True)
    model = ContinuousFingerspellingTCN(
        vocab=ckpt["vocab"],
        input_dim=ckpt["input_dim"],
        channels=ckpt["channels"],
        kernel_size=ckpt["kernel_size"],
        dropout=ckpt["dropout"],
    )
    model.load_state_dict(ckpt["state_dict"])
    model.eval()
    return model, ckpt
