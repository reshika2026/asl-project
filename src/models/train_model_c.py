"""Train and evaluate Model C (Continuous Fingerspelling TCN + CTC Loss)."""

import argparse
import json
from pathlib import Path
from typing import Sequence
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset

from src.models.tcn_ctc import (
    ContinuousFingerspellingTCN,
    DEFAULT_CTC_VOCAB,
    character_error_rate,
    ctc_greedy_decode,
    save_model_c,
    word_error_rate,
)


class CTCSignDataset(Dataset):
    """Variable-length landmark sequence dataset for CTC training."""

    def __init__(
        self,
        sequences: Sequence[np.ndarray],
        transcripts: Sequence[str],
        vocab: Sequence[str] = DEFAULT_CTC_VOCAB,
        mean: np.ndarray | None = None,
        std: np.ndarray | None = None,
    ) -> None:
        self.sequences = [np.asarray(s, dtype=np.float32) for s in sequences]
        self.transcripts = [t.upper() for t in transcripts]
        self.char_to_id = {ch: idx for idx, ch in enumerate(vocab) if idx > 0}
        self.mean = mean
        self.std = std

    def __len__(self) -> int:
        return len(self.sequences)

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor, str]:
        seq = self.sequences[idx]
        if self.mean is not None and self.std is not None:
            seq = (seq - self.mean) / self.std
        text = self.transcripts[idx]
        target_ids = [self.char_to_id[c] for c in text if c in self.char_to_id]
        return torch.from_numpy(seq), torch.tensor(target_ids, dtype=torch.long), text


def ctc_collate_fn(batch: list[tuple[torch.Tensor, torch.Tensor, str]]):
    seqs, targets, texts = zip(*batch)
    seq_lengths = torch.tensor([len(s) for s in seqs], dtype=torch.long)
    target_lengths = torch.tensor([len(t) for t in targets], dtype=torch.long)
    max_t = int(seq_lengths.max())
    feat_dim = seqs[0].shape[1]

    padded = torch.zeros((len(seqs), max_t, feat_dim), dtype=torch.float32)
    for i, seq in enumerate(seqs):
        padded[i, : len(seq)] = seq

    concat_targets = torch.cat(targets, dim=0) if target_lengths.sum() > 0 else torch.empty(0, dtype=torch.long)
    return padded, seq_lengths, concat_targets, target_lengths, list(texts)


def compute_sequence_stats(sequences: Sequence[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    stacked = np.concatenate(sequences, axis=0).astype(np.float32)
    mean = stacked.mean(axis=0)
    std = stacked.std(axis=0)
    std = np.where(std < 1e-6, 1.0, std)
    return mean, std


def train_ctc_model(
    train_sequences: Sequence[np.ndarray],
    train_texts: Sequence[str],
    val_sequences: Sequence[np.ndarray],
    val_texts: Sequence[str],
    out_model: str | Path = "models/model_c.pt",
    out_metrics: str | Path = "models/model_c_metrics.json",
    epochs: int = 30,
    batch_size: int = 16,
    lr: float = 1e-3,
    seed: int = 42,
) -> dict:
    torch.manual_seed(seed)
    np.random.seed(seed)

    mean, std = compute_sequence_stats(train_sequences)
    train_ds = CTCSignDataset(train_sequences, train_texts, mean=mean, std=std)
    val_ds = CTCSignDataset(val_sequences, val_texts, mean=mean, std=std)

    train_loader = DataLoader(train_ds, batch_size=min(batch_size, len(train_ds)), shuffle=True, collate_fn=ctc_collate_fn)
    val_loader = DataLoader(val_ds, batch_size=min(batch_size, len(val_ds)), shuffle=False, collate_fn=ctc_collate_fn)

    input_dim = train_sequences[0].shape[1]
    model = ContinuousFingerspellingTCN(vocab=DEFAULT_CTC_VOCAB, input_dim=input_dim)
    ctc_loss = nn.CTCLoss(blank=0, zero_infinity=True)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)

    best_cer = float("inf")
    best_state = None
    final_cer = 1.0
    final_wer = 1.0

    for _ in range(1, epochs + 1):
        model.train()
        for padded, seq_lens, targets, target_lens, _ in train_loader:
            optimizer.zero_grad()
            log_probs = torch.log_softmax(model(padded), dim=-1).transpose(0, 1)  # (T, B, V)
            loss = ctc_loss(log_probs, targets, seq_lens, target_lens)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            optimizer.step()

        model.eval()
        preds_all: list[str] = []
        refs_all: list[str] = []
        with torch.inference_mode():
            for padded, seq_lens, _, _, texts in val_loader:
                logits = model(padded)
                preds_all.extend(ctc_greedy_decode(logits, model.vocab, seq_lengths=seq_lens.tolist()))
                refs_all.extend(texts)

        final_cer = character_error_rate(preds_all, refs_all)
        final_wer = word_error_rate(preds_all, refs_all)
        if final_cer <= best_cer:
            best_cer = final_cer
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}

    if best_state is not None:
        model.load_state_dict(best_state)

    save_model_c(out_model, model, feature_mean=mean.tolist(), feature_std=std.tolist())
    metrics = {
        "train_sequences": len(train_sequences),
        "val_sequences": len(val_sequences),
        "best_val_cer": float(best_cer),
        "final_val_cer": float(final_cer),
        "final_val_wer": float(final_wer),
    }
    Path(out_metrics).parent.mkdir(parents=True, exist_ok=True)
    Path(out_metrics).write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


def load_fingerspelling_npz(npz_path: str | Path) -> tuple[list[np.ndarray], list[str], np.ndarray | None]:
    """Load ragged or fixed sequences from .npz (expects 'sequences'/'X' and 'texts'/'y')."""
    data = np.load(npz_path, allow_pickle=True)
    seq_key = "sequences" if "sequences" in data else "X"
    txt_key = "texts" if "texts" in data else "y"
    sequences = [np.asarray(s, dtype=np.float32) for s in data[seq_key]]
    texts = [str(t) for t in data[txt_key]]
    signers = data["signers"] if "signers" in data else None
    return sequences, texts, signers


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Model C (TCN + CTC Loss)")
    parser.add_argument("--npz", required=True, help="Path to cached fingerspelling .npz")
    parser.add_argument("--out-model", default="models/model_c.pt")
    parser.add_argument("--out-metrics", default="models/model_c_metrics.json")
    parser.add_argument("--epochs", type=int, default=30)
    args = parser.parse_args()

    sequences, texts, signers = load_fingerspelling_npz(args.npz)
    if len(sequences) < 2:
        raise SystemExit("Need at least 2 sequences for train/val split.")

    if signers is not None and len(set(signers.tolist())) > 1:
        unique_signers = sorted(set(signers.tolist()))
        val_signers = set(unique_signers[max(1, int(0.8 * len(unique_signers))):])
        train_idx = [i for i, s in enumerate(signers) if s not in val_signers]
        val_idx = [i for i, s in enumerate(signers) if s in val_signers]
    else:
        split = max(1, int(0.8 * len(sequences)))
        train_idx = list(range(split))
        val_idx = list(range(split, len(sequences)))

    metrics = train_ctc_model(
        [sequences[i] for i in train_idx],
        [texts[i] for i in train_idx],
        [sequences[i] for i in val_idx],
        [texts[i] for i in val_idx],
        out_model=args.out_model,
        out_metrics=args.out_metrics,
        epochs=args.epochs,
    )
    print("Model C Metrics:", json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
