from src.storage.asl_db import ASLPhraseDatabase


def test_db_seed_exact_and_fts_search(tmp_path):
    db_file = tmp_path / "asl.db"
    with ASLPhraseDatabase(db_file) as db:
        inserted = db.seed_defaults()
        assert inserted >= 20

        exact = db.get_exact("Where is the bathroom?")
        assert exact is not None
        assert exact.asl_gloss == ("BATHROOM", "WHERE")
        assert exact.non_manual == "wh-brow-furrow"

        fts_hits = db.search_fts("bath")
        assert any(h.display_english == "Where is the bathroom?" for h in fts_hits)

        help_hits = db.search_fts("help")
        assert len(help_hits) >= 2
