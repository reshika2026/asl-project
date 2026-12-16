"""Train Model B (J/Z/IDLE) or Model D (isolated words) using DynamicSignTCN."""

import argparse
import json
from pathlib import Path
import numpy as np
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import train_test_split
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

from src.models.tcn_dynamic import DynamicSignTCN, save_dynamic_tcn


def train_dynamic_model(
    npz_path: str | Path = "data/processed/dynamic_sequences.npz",
    out_model: str | Path = "models/model_b.pt",
    out_metrics: str | Path = "models/model_b_metrics.json",
    include_classes: set[str] | None = None,
    epochs: int = 50,
    batch_size: int = 16,
    lr: float = 1e-3,
    seed: int = 42,
) -> dict:
    torch.manual_seed(seed)
    np.random.seed(seed)

    data = np.load(npz_path, allow_pickle=False)
    X = data["X"].astype(np.float32)  # (N, T, D)
    y_raw = data["y"]

    if include_classes is not None:
        mask = np.isin(y_raw, list(include_classes))
        X = X[mask]
        y_raw = y_raw[mask]

    if len(X) == 0:
        raise ValueError(f"No sequences found in {npz_path} matching filter.")

    classes = sorted(set(y_raw.tolist()))
    cls_to_idx = {c: i for i, c in enumerate(classes)}
    y = np.array([cls_to_idx[label] for label in y_raw], dtype=np.int64)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=seed, stratify=y
    )

    mean = X_train.mean(axis=(0, 1))
    std = X_train.std(axis=(0, 1))
    std = np.where(std < 1e-6, 1.0, std)

    X_train_n = (X_train - mean) / std
    X_test_n = (X_test - mean) / std

    train_loader = DataLoader(
        TensorDataset(torch.from_numpy(X_train_n), torch.from_numpy(y_train)),
        batch_size=min(batch_size, len(X_train_n)),
        shuffle=True,
        drop_last=len(X_train_n) > batch_size and (len(X_train_n) % batch_size == 1),
    )

    model = DynamicSignTCN(num_classes=len(classes), input_dim=X.shape[2])
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)

    best_f1 = -1.0
    best_state = None
    X_test_t = torch.from_numpy(X_test_n)

    for _ in range(1, epochs + 1):
        model.train()
        for xb, yb in train_loader:
            optimizer.zero_grad()
            loss = criterion(model(xb), yb)
            loss.backward()
            optimizer.step()
        scheduler.step()

        model.eval()
        with torch.inference_mode():
            preds = model(X_test_t).argmax(dim=-1).numpy()
        val_f1 = float(f1_score(y_test, preds, average="macro"))
        if val_f1 > best_f1:
            best_f1 = val_f1
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}

    if best_state is not None:
        model.load_state_dict(best_state)

    model.eval()
    with torch.inference_mode():
        probs = model.predict_probs(X_test_t)
        preds = probs.argmax(dim=-1).numpy()

    acc = float(accuracy_score(y_test, preds))
    macro_f1 = float(f1_score(y_test, preds, average="macro"))
    print(f"Dynamic TCN -> Accuracy: {acc:.4f} | Macro-F1: {macro_f1:.4f}")
    print(classification_report(y_test, preds, target_names=classes, digits=4))

    save_dynamic_tcn(
        out_model,
        model,
        classes=classes,
        seq_len=X.shape[1],
        feature_mean=mean.tolist(),
        feature_std=std.tolist(),
    )

    metrics = {
        "num_sequences": int(len(X)),
        "seq_len": int(X.shape[1]),
        "feature_dim": int(X.shape[2]),
        "classes": classes,
        "accuracy": acc,
        "macro_f1": macro_f1,
    }
    Path(out_metrics).parent.mkdir(parents=True, exist_ok=True)
    Path(out_metrics).write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Dynamic TCN (Model B or Model D)")
    parser.add_argument("--npz", default="data/processed/dynamic_sequences.npz")
    parser.add_argument("--out-model", default="models/model_b.pt")
    parser.add_argument("--out-metrics", default="models/model_b_metrics.json")
    parser.add_argument("--classes", nargs="*", default=None, help="Optional subset of class labels")
    parser.add_argument("--epochs", type=int, default=50)
    args = parser.parse_args()

    train_dynamic_model(
        npz_path=args.npz,
        out_model=args.out_model,
        out_metrics=args.out_metrics,
        include_classes=set(args.classes) if args.classes else None,
        epochs=args.epochs,
    )


if __name__ == "__main__":
    main()
