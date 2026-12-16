from src.translation.mode2_translator import Mode2TranslatorService


def test_english_to_asl_exact_template_fuzzy_and_fingerspell(tmp_path):
    with Mode2TranslatorService(db_path=tmp_path / "asl.db") as svc:
        exact = svc.translate_text("What is your name?")
        assert exact.match_type == "exact"
        assert exact.gloss == ("YOUR", "NAME", "WHAT")
        assert exact.non_manual == "wh-brow-furrow"

        tmpl = svc.translate_text("My name is Dheeren")
        assert tmpl.match_type == "template"
        assert tmpl.gloss == ("MY", "NAME", "FS:DHEEREN")
        assert [s.motion_asset for s in tmpl.steps[:2]] == ["signs/MY.npz", "signs/NAME.npz"]
        assert [s.token for s in tmpl.steps[2:]] == ["FS:D", "FS:H", "FS:E", "FS:E", "FS:R", "FS:E", "FS:N"]

        fuzzy = svc.translate_text("Where is bathroom")
        assert fuzzy.match_type == "fuzzy"
        assert fuzzy.gloss == ("BATHROOM", "WHERE")

        fs = svc.translate_text("Reshika")
        assert fs.match_type == "fingerspell"
        assert len(fs.steps) == 7

        unsupported = svc.translate_text("Quantum entanglement requires Hilbert space")
        assert unsupported.match_type == "unsupported"
        assert unsupported.gloss == ()
