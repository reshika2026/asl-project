import numpy as np

from src.features.static_features import STATIC_FEATURE_DIM
from src.models.infer_static import StaticRecognitionPipeline
from src.models.mlp_static import StaticSignMLP, save_model_a
from src.reliability.stabilizer import RecognitionState, StabilizerConfig


def test_pipeline_end_to_end_with_mock_checkpoint(tmp_path):
    classes = ["A", "B", "IDLE"]
    model = StaticSignMLP(num_classes=len(classes), input_dim=STATIC_FEATURE_DIM)
    # Bias output logits strongly toward class "A" (index 0)
    with np.errstate(all="ignore"):
        last_layer = model.net[-1]
        last_layer.weight.data.zero_()
        last_layer.bias.data.copy_(last_layer.bias.data.new_tensor([10.0, -5.0, -5.0]))

    ckpt_path = tmp_path / "model_a.pt"
    save_model_a(ckpt_path, model, classes=classes)

    pipeline = StaticRecognitionPipeline(
        model_path=ckpt_path,
        stabilizer_config=StabilizerConfig(buffer_size=3, min_agreement=3, min_confidence=0.90),
    )

    pts = np.random.default_rng(7).uniform(0.1, 0.9, size=(21, 3)).astype(np.float32)
    out1 = pipeline.process_detection(pts, handedness="Right", score=0.95)
    out2 = pipeline.process_detection(pts, handedness="Right", score=0.95)
    out3 = pipeline.process_detection(pts, handedness="Right", score=0.95)

    assert out1.state == RecognitionState.COLLECTING
    assert out2.state == RecognitionState.COLLECTING
    assert out3.state == RecognitionState.CONFIRMED
    assert out3.committed == "A"

    # Missing hand resets tracking cleanly
    no_hand = pipeline.process_detection(None)
    assert no_hand.state == RecognitionState.NO_HAND
    assert no_hand.committed is None
