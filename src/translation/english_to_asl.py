"""English-to-ASL translation engine with RapidFuzz, templates, and fingerspelling (Section 8)."""

from dataclasses import dataclass
import re
from rapidfuzz import fuzz, process

from src.storage.asl_db import ASLPhraseDatabase, PhraseEntry, normalize_english_text


@dataclass(frozen=True)
class TranslationStep:
    token: str
    kind: str         # "sign" or "fingerspell"
    motion_asset: str
    letters: tuple[str, ...] = ()


@dataclass(frozen=True)
class ASLTranslation:
    input_text: str
    normalized_text: str
    matched_phrase: str | None
    match_type: str   # "exact", "template", "fuzzy", "fingerspell", "unsupported"
    score: float
    non_manual: str
    gloss: tuple[str, ...]
    steps: tuple[TranslationStep, ...]


def fingerspell_word(word: str) -> tuple[TranslationStep, ...]:
    letters = tuple(ch.upper() for ch in word if ch.isalpha())
    if not letters:
        return ()
    return tuple(
        TranslationStep(
            token=f"FS:{ch}",
            kind="fingerspell",
            motion_asset=f"letters/{ch}.npz",
            letters=(ch,),
        )
        for ch in letters
    )


class EnglishToASLEngine:
    """Translates English phrases using curated SQLite mappings, templates, RapidFuzz, and fingerspelling."""

    def __init__(self, db: ASLPhraseDatabase, fuzzy_threshold: float = 78.0) -> None:
        self.db = db
        self.fuzzy_threshold = fuzzy_threshold

    def _entry_to_steps(self, entry: PhraseEntry, slot_values: dict[str, str] | None = None) -> tuple[tuple[str, ...], tuple[TranslationStep, ...]]:
        gloss_out: list[str] = []
        steps: list[TranslationStep] = []
        for idx, token in enumerate(entry.asl_gloss):
            if token.startswith("{") and token.endswith("}") and slot_values and token in slot_values:
                val = slot_values[token].strip()
                fs_steps = fingerspell_word(val)
                if fs_steps:
                    gloss_out.append(f"FS:{val.upper()}")
                    steps.extend(fs_steps)
            else:
                asset = entry.motion_assets[idx] if idx < len(entry.motion_assets) else f"signs/{token}.npz"
                gloss_out.append(token)
                steps.append(TranslationStep(token=token, kind="sign", motion_asset=asset))
        return tuple(gloss_out), tuple(steps)

    def _match_template(self, norm_text: str) -> tuple[PhraseEntry, dict[str, str]] | None:
        templates = [p for p in self.db.list_phrases(include_templates=True) if p.is_template]
        for entry in templates:
            # Convert e.g. "my name is {NAME}" -> regex "^my name is (?P<NAME>[a-z]+)$"
            pattern = re.escape(entry.english)
            slots = re.findall(r"\{([A-Z0-9_]+)\}", entry.english.upper())
            for slot in slots:
                placeholder = re.escape("{" + slot.lower() + "}")
                pattern = pattern.replace(placeholder, rf"(?P<{slot}>[a-z]+)")
            m = re.match(f"^{pattern}$", norm_text)
            if m:
                slot_dict = {f"{{{k}}}": v for k, v in m.groupdict().items()}
                return entry, slot_dict
        return None

    def translate(self, english_text: str, allow_single_word_fingerspell: bool = True) -> ASLTranslation:
        norm = normalize_english_text(english_text)
        if not norm:
            return ASLTranslation(english_text, norm, None, "unsupported", 0.0, "neutral", (), ())

        # 1. Exact curated phrase match
        exact = self.db.get_exact(norm)
        if exact is not None and not exact.is_template:
            gloss, steps = self._entry_to_steps(exact)
            return ASLTranslation(
                input_text=english_text,
                normalized_text=norm,
                matched_phrase=exact.display_english,
                match_type="exact",
                score=100.0,
                non_manual=exact.non_manual,
                gloss=gloss,
                steps=steps,
            )

        # 2. Validated template match (e.g., "My name is Dheeren")
        tmpl = self._match_template(norm)
        if tmpl is not None:
            entry, slots = tmpl
            gloss, steps = self._entry_to_steps(entry, slots)
            return ASLTranslation(
                input_text=english_text,
                normalized_text=norm,
                matched_phrase=entry.display_english,
                match_type="template",
                score=100.0,
                non_manual=entry.non_manual,
                gloss=gloss,
                steps=steps,
            )

        # 3. RapidFuzz fuzzy matching against curated phrases
        candidates = self.db.list_phrases(include_templates=False)
        if candidates:
            choices = [c.english for c in candidates]
            best = process.extractOne(norm, choices, scorer=fuzz.WRatio)
            if best is not None and float(best[1]) >= self.fuzzy_threshold:
                matched_entry = candidates[best[2]]
                gloss, steps = self._entry_to_steps(matched_entry)
                return ASLTranslation(
                    input_text=english_text,
                    normalized_text=norm,
                    matched_phrase=matched_entry.display_english,
                    match_type="fuzzy",
                    score=float(best[1]),
                    non_manual=matched_entry.non_manual,
                    gloss=gloss,
                    steps=steps,
                )

        # 4. Fingerspelling fallback only for single words / proper names (no naive word-by-word ASL)
        words = norm.split()
        if allow_single_word_fingerspell and len(words) == 1 and words[0].isalpha():
            fs_steps = fingerspell_word(words[0])
            return ASLTranslation(
                input_text=english_text,
                normalized_text=norm,
                matched_phrase=None,
                match_type="fingerspell",
                score=100.0,
                non_manual="neutral",
                gloss=(f"FS:{words[0].upper()}",),
                steps=fs_steps,
            )

        return ASLTranslation(
            input_text=english_text,
            normalized_text=norm,
            matched_phrase=None,
            match_type="unsupported",
            score=0.0,
            non_manual="neutral",
            gloss=(),
            steps=(),
        )
