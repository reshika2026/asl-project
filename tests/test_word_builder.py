from src.fingerspelling.word_builder import WordCorrector, WordStateMachine


def test_word_corrector_suggests_without_mutating_proper_names():
    corrector = WordCorrector()
    suggestions = corrector.suggest_word("HELO")
    assert "HELLO" in suggestions

    segmented = corrector.segment_text("HELLOWORLD")
    assert segmented == "HELLO WORLD"


def test_word_state_machine_preserves_text_and_applies_user_accepted_suggestions():
    sm = WordStateMachine()
    for ch in "HELO":
        sm.add_letter(ch)

    snap = sm.snapshot()
    assert snap.raw_text == "HELO"
    assert snap.current_word == "HELO"
    assert "HELLO" in snap.word_suggestions

    # User explicitly accepts suggestion
    idx = snap.word_suggestions.index("HELLO")
    accepted = sm.accept_word_suggestion(idx)
    assert accepted.raw_text == "HELLO"

    # Space + custom proper name remains untouched until user chooses otherwise
    sm.add_space()
    for ch in "DHEEREN":
        sm.add_letter(ch)
    assert sm.text == "HELLO DHEEREN"

    sm.backspace()
    assert sm.text == "HELLO DHEERE"
