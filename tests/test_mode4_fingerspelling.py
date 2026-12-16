import numpy as np

from src.features.dynamic_features import DYNAMIC_FEATURE_DIM
from src.features.static_features import STATIC_FEATURE_DIM
from src.models.mlp_static import StaticSignMLP, save_model_a
from src.models.mode4_fingerspelling import Mode4Fingerspeller
from src.models.tcn_ctc import ContinuousFingerspellingTCN, DEFAULT_CTC_VOCAB, save_model_c
from src.reliability.stabilizer import StabilizerConfig


def test_mode4_event_fallback_builds_words_when_model_c_absent(tmp_path):
    classes = ["H", "IDLE"]
    model_a = StaticSignMLP(num_classes=len(classes), input_dim=STATIC_FEATURE_DIM)
    model_a.net[-1].weight.data.zero_()
    model_a.net[-1].bias.data.copy_(model_a.net[-1].bias.data.new_tensor([10.0, -5.0]))
    a_path = tmp_path / "model_a.pt"
    save_model_a(a_path, model_a, classes=classes)

    fs = Mode4Fingerspeller(
        model_a_path=a_path,
        model_b_path=None,
        model_c_path=tmp_path / "nonexistent_model_c.pt",
        stabilizer_config=StabilizerConfig(buffer_size=3, min_agreement=3, min_confidence=0.85),
    )
    assert fs.backend_name == "event_fallback"

    pts = np.random.default_rng(11).uniform(0.2, 0.7, size=(21, 3)).astype(np.float32)
    outputs = [fs.process_frame(pts, handedness="Right", score=0.95, timestamp=t * 0.033) for t in range(3)]
    assert outputs[-1].last_committed == "H"
    assert outputs[-1].snapshot.raw_text == "H"


def test_mode4_ctc_decodes_and_updates_word_state(tmp_path):
    classes = ["A", "IDLE"]
    model_a = StaticSignMLP(num_classes=len(classes), input_dim=STATIC_FEATURE_DIM)
    model_a.net[-1].weight.data.zero_()
    model_a.net[-1].bias.data.copy_(model_a.net[-1].bias.data.new_tensor([10.0, -5.0]))
    a_path = tmp_path / "model_a.pt"
    save_model_a(a_path, model_a, classes=classes)

    # Mock Model C biased strongly toward "H" (index 8 in DEFAULT_CTC_VOCAB)
    model_c = ContinuousFingerspellingTCN(vocab=DEFAULT_CTC_VOCAB, input_dim=DYNAMIC_FEATURE_DIM)
    h_idx = DEFAULT_CTC_VOCAB.index("H")
    model_c.classifier.weight.data.zero_()
    model_c.classifier.bias.data.fill_(-5.0)
    model_c.classifier.bias.data[h_idx] = 10.0
    c_path = tmp_path / "model_c.pt"
    save_model_c(c_path, model_c)

    fs = Mode4Fingerspeller(
        model_a_path=a_path,
        model_b_path=None,
        model_c_path=c_path,
        stabilizer_config=StabilizerConfig(buffer_size=3, min_agreement=3, min_confidence=0.85),
    )
    assert fs.backend_name == "ctc"

    pts = np.random.default_rng(12).uniform(0.2, 0.7, size=(21, 3)).astype(np.float32)
    for t in range(5):
        fs.process_frame(pts, handedness="Right", score=0.95, timestamp=t * 0.033)

    # 10 empty frames trigger CTC segment flush cleanly once
    flush_outputs = [fs.process_frame(None, timestamp=t * 0.033) for t in range(5, 16)]
    assert [o.last_committed for o in flush_outputs if o.last_committed] == ["H"]
    assert flush_outputs[-1].snapshot.raw_text == "H"
