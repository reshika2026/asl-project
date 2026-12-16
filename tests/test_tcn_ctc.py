import numpy as np
import pytest
import torch

from src.features.dynamic_features import DYNAMIC_FEATURE_DIM
from src.models.tcn_ctc import (
    ContinuousFingerspellingTCN,
    DEFAULT_CTC_VOCAB,
    character_error_rate,
    ctc_greedy_decode,
    load_model_c,
    save_model_c,
    word_error_rate,
)
from src.models.train_model_c import train_ctc_model


def test_ctc_greedy_decode_collapses_repeats_and_blanks():
    vocab = DEFAULT_CTC_VOCAB  # 0:<BLANK>, 1:A, 2:B, 3:C, ...
    logits = torch.full((1, 8, len(vocab)), -10.0)
    # Sequence: A, A, <BLANK>, A, B, B, <BLANK>, C -> "AABC"
    path = [1, 1, 0, 1, 2, 2, 0, 3]
    for t, idx in enumerate(path):
        logits[0, t, idx] = 10.0

    assert ctc_greedy_decode(logits, vocab) == ["AABC"]


def test_cer_and_wer_calculations():
    assert character_error_rate(["HELLO"], ["HELLO"]) == pytest.approx(0.0)
    assert character_error_rate(["HELO"], ["HELLO"]) == pytest.approx(1 / 5)
    assert word_error_rate(["HELLO WORLD"], ["HELLO THERE"]) == pytest.approx(1 / 2)


def test_model_c_save_load_and_tiny_training(tmp_path):
    rng = np.random.default_rng(42)
    seqs = [rng.normal(size=(16, DYNAMIC_FEATURE_DIM)).astype(np.float32) for _ in range(4)]
    texts = ["AB", "CD", "AB", "CD"]

    ckpt = tmp_path / "model_c.pt"
    metrics_path = tmp_path / "model_c_metrics.json"
    metrics = train_ctc_model(
        seqs[:3], texts[:3],
        seqs[3:], texts[3:],
        out_model=ckpt,
        out_metrics=metrics_path,
        epochs=2,
        batch_size=2,
    )
    assert ckpt.exists()
    assert metrics_path.exists()
    assert "best_val_cer" in metrics

    loaded, meta = load_model_c(ckpt)
    assert tuple(meta["vocab"]) == DEFAULT_CTC_VOCAB
    out = loaded.predict_log_probs(torch.randn(1, 16, DYNAMIC_FEATURE_DIM))
    assert out.shape == (1, 16, len(DEFAULT_CTC_VOCAB))
