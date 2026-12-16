"""SQLite + FTS5 local storage for curated ASL phrases, glosses, and motion assets (Section 13)."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import sqlite3
from typing import Sequence


def normalize_english_text(text: str) -> str:
    """Lowercase, expand common contractions lightly, and strip punctuation."""
    s = text.strip().lower()
    s = re.sub(r"[^\w\s\{\}]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


@dataclass(frozen=True)
class PhraseEntry:
    id: int
    english: str
    display_english: str
    asl_gloss: tuple[str, ...]
    non_manual: str
    category: str
    motion_assets: tuple[str, ...]
    is_template: bool = False


DEFAULT_CURATED_PHRASES: tuple[dict, ...] = (
    {"display": "Hello", "gloss": ["HELLO"], "nmm": "neutral", "category": "greetings"},
    {"display": "Good morning", "gloss": ["GOOD", "MORNING"], "nmm": "neutral", "category": "greetings"},
    {"display": "How are you?", "gloss": ["HOW", "YOU"], "nmm": "wh-brow-furrow", "category": "greetings"},
    {"display": "Nice to meet you", "gloss": ["NICE", "MEET", "YOU"], "nmm": "neutral", "category": "greetings"},
    {"display": "Goodbye", "gloss": ["GOODBYE"], "nmm": "neutral", "category": "greetings"},
    {"display": "Thank you", "gloss": ["THANK-YOU"], "nmm": "neutral", "category": "courtesy"},
    {"display": "Thanks", "gloss": ["THANK-YOU"], "nmm": "neutral", "category": "courtesy"},
    {"display": "Please", "gloss": ["PLEASE"], "nmm": "neutral", "category": "courtesy"},
    {"display": "Sorry", "gloss": ["SORRY"], "nmm": "neutral", "category": "courtesy"},
    {"display": "Excuse me", "gloss": ["EXCUSE"], "nmm": "neutral", "category": "courtesy"},
    {"display": "You are welcome", "gloss": ["WELCOME"], "nmm": "neutral", "category": "courtesy"},
    {"display": "Yes", "gloss": ["YES"], "nmm": "head-nod", "category": "responses"},
    {"display": "No", "gloss": ["NO"], "nmm": "head-shake", "category": "responses"},
    {"display": "I understand", "gloss": ["UNDERSTAND"], "nmm": "head-nod", "category": "responses"},
    {"display": "I do not understand", "gloss": ["NOT-UNDERSTAND"], "nmm": "head-shake", "category": "responses"},
    {"display": "Help", "gloss": ["HELP"], "nmm": "neutral", "category": "emergency"},
    {"display": "I need help", "gloss": ["NEED", "HELP"], "nmm": "neutral", "category": "emergency"},
    {"display": "Please help me", "gloss": ["PLEASE", "HELP-ME"], "nmm": "neutral", "category": "emergency"},
    {"display": "Please wait", "gloss": ["WAIT", "PLEASE"], "nmm": "neutral", "category": "everyday"},
    {"display": "Again please", "gloss": ["AGAIN", "PLEASE"], "nmm": "neutral", "category": "everyday"},
    {"display": "Water please", "gloss": ["WATER", "PLEASE"], "nmm": "neutral", "category": "everyday"},
    {"display": "Where is the bathroom?", "gloss": ["BATHROOM", "WHERE"], "nmm": "wh-brow-furrow", "category": "everyday"},
    {"display": "What is your name?", "gloss": ["YOUR", "NAME", "WHAT"], "nmm": "wh-brow-furrow", "category": "questions"},
    {"display": "My name is {NAME}", "gloss": ["MY", "NAME", "{NAME}"], "nmm": "neutral", "category": "templates", "is_template": True},
    {"display": "I am {NAME}", "gloss": ["ME", "{NAME}"], "nmm": "neutral", "category": "templates", "is_template": True},
    {"display": "Call {NAME}", "gloss": ["CALL", "{NAME}"], "nmm": "neutral", "category": "templates", "is_template": True},
)


class ASLPhraseDatabase:
    """Local SQLite + FTS5 catalog of validated ASL phrases, glosses, and motion assets."""

    def __init__(self, db_path: str | Path = "data/asl_phrases.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS phrases (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    english TEXT UNIQUE NOT NULL,
                    display_english TEXT NOT NULL,
                    asl_gloss TEXT NOT NULL,
                    non_manual TEXT NOT NULL DEFAULT 'neutral',
                    category TEXT NOT NULL DEFAULT 'general',
                    motion_assets TEXT NOT NULL,
                    is_template INTEGER NOT NULL DEFAULT 0
                );

                CREATE VIRTUAL TABLE IF NOT EXISTS phrases_fts USING fts5(
                    english,
                    display_english,
                    asl_gloss,
                    category,
                    content='phrases',
                    content_rowid='id',
                    tokenize='porter unicode61'
                );

                CREATE TRIGGER IF NOT EXISTS phrases_ai AFTER INSERT ON phrases BEGIN
                    INSERT INTO phrases_fts(rowid, english, display_english, asl_gloss, category)
                    VALUES (new.id, new.english, new.display_english, new.asl_gloss, new.category);
                END;

                CREATE TRIGGER IF NOT EXISTS phrases_ad AFTER DELETE ON phrases BEGIN
                    INSERT INTO phrases_fts(phrases_fts, rowid, english, display_english, asl_gloss, category)
                    VALUES ('delete', old.id, old.english, old.display_english, old.asl_gloss, old.category);
                END;

                CREATE TRIGGER IF NOT EXISTS phrases_au AFTER UPDATE ON phrases BEGIN
                    INSERT INTO phrases_fts(phrases_fts, rowid, english, display_english, asl_gloss, category)
                    VALUES ('delete', old.id, old.english, old.display_english, old.asl_gloss, old.category);
                    INSERT INTO phrases_fts(rowid, english, display_english, asl_gloss, category)
                    VALUES (new.id, new.english, new.display_english, new.asl_gloss, new.category);
                END;
                """
            )

    def _row_to_entry(self, row: sqlite3.Row) -> PhraseEntry:
        return PhraseEntry(
            id=int(row["id"]),
            english=str(row["english"]),
            display_english=str(row["display_english"]),
            asl_gloss=tuple(json.loads(row["asl_gloss"])),
            non_manual=str(row["non_manual"]),
            category=str(row["category"]),
            motion_assets=tuple(json.loads(row["motion_assets"])),
            is_template=bool(row["is_template"]),
        )

    def upsert_phrase(
        self,
        display_english: str,
        asl_gloss: Sequence[str],
        non_manual: str = "neutral",
        category: str = "general",
        motion_assets: Sequence[str] | None = None,
        is_template: bool = False,
    ) -> int:
        norm = normalize_english_text(display_english)
        assets = list(motion_assets) if motion_assets is not None else [
            (f"fingerspell:{g}" if g.startswith("{") and g.endswith("}") else f"signs/{g}.npz")
            for g in asl_gloss
        ]
        with self._conn:
            cur = self._conn.execute(
                """
                INSERT INTO phrases (english, display_english, asl_gloss, non_manual, category, motion_assets, is_template)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(english) DO UPDATE SET
                    display_english = excluded.display_english,
                    asl_gloss = excluded.asl_gloss,
                    non_manual = excluded.non_manual,
                    category = excluded.category,
                    motion_assets = excluded.motion_assets,
                    is_template = excluded.is_template
                """,
                (
                    norm,
                    display_english,
                    json.dumps(list(asl_gloss)),
                    non_manual,
                    category,
                    json.dumps(assets),
                    int(is_template),
                ),
            )
            return int(cur.lastrowid)

    def seed_defaults(self) -> int:
        """Populate default curated ASL phrases if not already present."""
        count = 0
        for item in DEFAULT_CURATED_PHRASES:
            self.upsert_phrase(
                display_english=item["display"],
                asl_gloss=item["gloss"],
                non_manual=item["nmm"],
                category=item["category"],
                is_template=bool(item.get("is_template", False)),
            )
            count += 1
        return count

    def get_exact(self, english_text: str) -> PhraseEntry | None:
        norm = normalize_english_text(english_text)
        row = self._conn.execute("SELECT * FROM phrases WHERE english = ?", (norm,)).fetchone()
        return self._row_to_entry(row) if row else None

    def list_phrases(self, category: str | None = None, include_templates: bool = True) -> list[PhraseEntry]:
        clauses: list[str] = []
        params: list[object] = []
        if category is not None:
            clauses.append("category = ?")
            params.append(category)
        if not include_templates:
            clauses.append("is_template = 0")
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self._conn.execute(f"SELECT * FROM phrases {where} ORDER BY id ASC", params).fetchall()
        return [self._row_to_entry(r) for r in rows]

    def search_fts(self, query: str, limit: int = 10) -> list[PhraseEntry]:
        tokens = [t for t in normalize_english_text(query).split() if t.isalnum()]
        if not tokens:
            return []
        fts_query = " OR ".join(f"{t}*" for t in tokens)
        rows = self._conn.execute(
            """
            SELECT p.* FROM phrases p
            JOIN phrases_fts f ON p.id = f.rowid
            WHERE phrases_fts MATCH ?
            ORDER BY bm25(phrases_fts)
            LIMIT ?
            """,
            (fts_query, int(limit)),
        ).fetchall()
        return [self._row_to_entry(r) for r in rows]

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "ASLPhraseDatabase":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
