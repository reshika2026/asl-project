from src.reliability.stabilizer import (
    RecognitionStabilizer,
    RecognitionState,
    StabilizerConfig,
)


def test_stabilizer_confirms_after_buffer_and_blocks_duplicates():
    stab = RecognitionStabilizer(StabilizerConfig(buffer_size=8, min_agreement=7, min_confidence=0.90))

    for _ in range(7):
        out = stab.update("A", 0.95)
        assert out.state == RecognitionState.COLLECTING
        assert out.committed is None

    # 8th frame commits "A"
    out = stab.update("A", 0.96)
    assert out.state == RecognitionState.CONFIRMED
    assert out.committed == "A"

    # Holding "A" does not emit duplicate commits
    out_hold = stab.update("A", 0.97)
    assert out_hold.state == RecognitionState.CONFIRMED
    assert out_hold.committed is None


def test_stabilizer_allows_repeat_after_idle_release():
    stab = RecognitionStabilizer(StabilizerConfig(buffer_size=4, min_agreement=4, min_confidence=0.90))

    for _ in range(4):
        last = stab.update("B", 0.95)
    assert last.committed == "B"

    idle_out = stab.update("IDLE", 0.99)
    assert idle_out.state == RecognitionState.IDLE

    for _ in range(4):
        last = stab.update("B", 0.95)
    assert last.committed == "B"


def test_stabilizer_rejects_low_confidence_and_poor_tracking():
    stab = RecognitionStabilizer(StabilizerConfig(buffer_size=4, min_agreement=4, min_confidence=0.90))

    low = stab.update("C", 0.55)
    assert low.state == RecognitionState.UNKNOWN
    assert low.committed is None

    no_hand = stab.update("C", 0.99, tracking_valid=False)
    assert no_hand.state == RecognitionState.NO_HAND
    assert no_hand.committed is None


def test_stabilizer_tolerates_brief_single_frame_dip():
    stab = RecognitionStabilizer(
        StabilizerConfig(buffer_size=4, min_agreement=4, min_confidence=0.80, unknown_reset_frames=3)
    )
    for _ in range(3):
        assert stab.update("A", 0.90).committed is None
    # One noisy low-confidence frame shouldn't wipe out the 3 good frames
    assert stab.update("A", 0.50).state == RecognitionState.UNKNOWN
    # 4th good frame still confirms
    out = stab.update("A", 0.90)
    assert out.state == RecognitionState.CONFIRMED
    assert out.committed == "A"
