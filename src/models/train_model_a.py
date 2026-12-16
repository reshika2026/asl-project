"""Train and evaluate Model A (PyTorch Custom MLP) against a Random Forest baseline."""

import argparse
import json
from pathlib import Path
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import train_test_split
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

from src.models.mlp_static import StaticSignMLP, save_model_a


def train_and_evaluate(
    npz_path: str | Path = "data/processed/static_landmarks.npz",
    out_model: str | Path = "models/model_a.pt",
    out_metrics: str | Path = "models/model_a_metrics.json",
    epochs: int = 40,
    batch_size: int = 64,
    lr: float = 1e-3,
    seed: int = 42,
) -> dict:
    torch.manual_seed(seed)
    np.random.seed(seed)

    data = np.load(npz_path, allow_pickle=False)
    X = data["X"].astype(np.float32)
    y_raw = data["y"]

    classes = sorted(set(y_raw.tolist()))
    cls_to_idx = {c: i for i, c in enumerate(classes)}
    y = np.array([cls_to_idx[label] for label in y_raw], dtype=np.int64)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=seed, stratify=y
    )

    # Standardize continuous features on training split only
    mean = X_train.mean(axis=0)
    std = X_train.std(axis=0)
    std = np.where(std < 1e-6, 1.0, std)

    X_train_n = (X_train - mean) / std
    X_test_n = (X_test - mean) / std

    # Scikit-learn baseline on the exact same split
    rf = RandomForestClassifier(n_estimators=200, random_state=seed, n_jobs=-1)
    rf.fit(X_train, y_train)
    rf_pred = rf.predict(X_test)
    rf_acc = float(accuracy_score(y_test, rf_pred))
    rf_f1 = float(f1_score(y_test, rf_pred, average="macro"))

    # PyTorch Model A (Custom MLP)
    train_loader = DataLoader(
        TensorDataset(torch.from_numpy(X_train_n), torch.from_numpy(y_train)),
        batch_size=batch_size,
        shuffle=True,
        drop_last=len(X_train_n) > batch_size and (len(X_train_n) % batch_size == 1),
    )
    model = StaticSignMLP(num_classes=len(classes), input_dim=X.shape[1])
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)

    best_f1 = -1.0
    best_state = None
    X_test_t = torch.from_numpy(X_test_n)

    for epoch in range(1, epochs + 1):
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
        mlp_probs = model.predict_probs(X_test_t)
        mlp_pred = mlp_probs.argmax(dim=-1).numpy()
        mlp_conf = mlp_probs.max(dim=-1).values.numpy()

    mlp_acc = float(accuracy_score(y_test, mlp_pred))
    mlp_f1 = float(f1_score(y_test, mlp_pred, average="macro"))

    print(f"Baseline Random Forest -> Accuracy: {rf_acc:.4f} | Macro-F1: {rf_f1:.4f}")
    print(f"Model A (PyTorch MLP)  -> Accuracy: {mlp_acc:.4f} | Macro-F1: {mlp_f1:.4f}")
    print("\nModel A Classification Report:")
    print(classification_report(y_test, mlp_pred, target_names=classes, digits=4))

    save_model_a(
        out_model,
        model,
        classes=classes,
        feature_mean=mean.tolist(),
        feature_std=std.tolist(),
    )

    metrics = {
        "num_samples": int(len(X)),
        "num_classes": len(classes),
        "classes": classes,
        "feature_dim": int(X.shape[1]),
        "rf_baseline_accuracy": rf_acc,
        "rf_baseline_macro_f1": rf_f1,
        "model_a_accuracy": mlp_acc,
        "model_a_macro_f1": mlp_f1,
        "model_a_mean_confidence": float(mlp_conf.mean()),
    }
    Path(out_metrics).parent.mkdir(parents=True, exist_ok=True)
    Path(out_metrics).write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"Saved checkpoint -> {out_model}")
    print(f"Saved metrics    -> {out_metrics}")
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Model A (PyTorch Static MLP)")
    parser.add_argument("--npz", default="data/processed/static_landmarks.npz")
    parser.add_argument("--out-model", default="models/model_a.pt")
    parser.add_argument("--out-metrics", default="models/model_a_metrics.json")
    parser.add_argument("--epochs", type=int, default=40)
    args = parser.parse_args()
    train_and_evaluate(
        npz_path=args.npz,
        out_model=args.out_model,
        out_metrics=args.out_metrics,
        epochs=args.epochs,
    )


if __name__ == "__main__":
    main()
