import numpy as np

from src.features.dynamic_features import DYNAMIC_FEATURE_DIM
from src.features.static_features import STATIC_FEATURE_DIM
from src.models.mlp_static import StaticSignMLP, save_model_a
from src.models.mode3_letter_recognition import Mode3Config, Mode3LetterRecognizer
from src.models.tcn_dynamic import DynamicSignTCN, save_dynamic_tcn
from src.reliability.stabilizer import RecognitionState, StabilizerConfig
from src.speech.tts import SpeechSynthesizer


def test_mode3_combines_static_and_dynamic_models(tmp_path):
    # Mock Model A predicting "I"
    a_classes = ["I", "IDLE"]
    model_a = StaticSignMLP(num_classes=len(a_classes), input_dim=STATIC_FEATURE_DIM)
    model_a.net[-1].weight.data.zero_()
    model_a.net[-1].bias.data.copy_(model_a.net[-1].bias.data.new_tensor([10.0, -5.0]))
    a_path = tmp_path / "model_a.pt"
    save_model_a(a_path, model_a, classes=a_classes)

    # Mock Model B predicting "J"
    b_classes = ["IDLE", "J", "Z"]
    model_b = DynamicSignTCN(num_classes=len(b_classes), input_dim=DYNAMIC_FEATURE_DIM)
    model_b.head[-1].weight.data.zero_()
    model_b.head[-1].bias.data.copy_(model_b.head[-1].bias.data.new_tensor([-5.0, 10.0, -5.0]))
    b_path = tmp_path / "model_b.pt"
    save_dynamic_tcn(b_path, model_b, classes=b_classes, seq_len=5)

    recognizer = Mode3LetterRecognizer(
        model_a_path=a_path,
        model_b_path=b_path,
        stabilizer_config=StabilizerConfig(buffer_size=3, min_agreement=3, min_confidence=0.85),
        mode3_config=Mode3Config(
            motion_threshold=0.1,
            dynamic_confidence_floor=0.80,
            dynamic_streak_frames=2,
            dynamic_cooldown_frames=10,
        ),
    )

    base = np.random.default_rng(1).uniform(0.2, 0.7, size=(21, 3)).astype(np.float32)
    # First 4 stationary frames use Model A ("I") -> commits once on 3rd frame, suppresses 4th
    static_outputs = [
        recognizer.process_frame(base, handedness="Right", score=0.95, timestamp=t * 0.033)
        for t in range(4)
    ]
    assert static_outputs[-1].state == RecognitionState.CONFIRMED
    assert [o.committed for o in static_outputs] == [None, None, "I", None]

    # Motion frames fill seq_len=5 and trigger Model B ("J") exactly once during cooldown
    outputs = []
    for t in range(4, 10):
        moved = base + np.array([0.08 * (t - 3), -0.05 * (t - 3), 0.0], dtype=np.float32)
        outputs.append(recognizer.process_frame(moved, handedness="Right", score=0.95, timestamp=t * 0.033))

    j_commits = [o.committed for o in outputs if o.committed == "J"]
    assert j_commits == ["J"]


def test_speech_synthesizer_disabled_does_not_spawn_or_block():
    tts = SpeechSynthesizer(enabled=False)
    tts.speak("Hello world")
    tts.close()
