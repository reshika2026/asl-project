"""Word formation state machine and SymSpell suggestion engine (Section 10)."""

from dataclasses import dataclass
import importlib.resources
from symspellpy import SymSpell, Verbosity


@dataclass(frozen=True)
class WordSnapshot:
    raw_text: str
    current_word: str
    word_suggestions: tuple[str, ...]
    segmented_suggestion: str | None


class WordCorrector:
    """Offline SymSpell wrapper providing non-destructive spelling & segmentation suggestions."""

    def __init__(self, max_edit_distance: int = 2) -> None:
        self._sym = SymSpell(max_dictionary_edit_distance=max_edit_distance, prefix_length=7)
        pkg_files = importlib.resources.files("symspellpy")
        dict_path = pkg_files / "frequency_dictionary_en_82_765.txt"
        bigram_path = pkg_files / "frequency_bigramdictionary_en_243_342.txt"
        with importlib.resources.as_file(dict_path) as p:
            self._sym.load_dictionary(str(p), term_index=0, count_index=1)
        with importlib.resources.as_file(bigram_path) as p:
            self._sym.load_bigram_dictionary(str(p), term_index=0, count_index=2)

    def suggest_word(self, word: str, max_suggestions: int = 3) -> list[str]:
        cleaned = word.strip().lower()
        if not cleaned or not cleaned.isalpha():
            return []
        matches = self._sym.lookup(cleaned, Verbosity.CLOSEST, max_edit_distance=2, include_unknown=False)
        suggestions: list[str] = []
        for item in matches:
            term = item.term.upper() if word.isupper() else item.term
            if term not in suggestions:
                suggestions.append(term)
            if len(suggestions) >= max_suggestions:
                break
        return suggestions

    def segment_text(self, text: str) -> str | None:
        cleaned = text.strip().lower().replace(" ", "")
        if len(cleaned) < 2 or not cleaned.isalpha():
            return None
        seg = self._sym.word_segmentation(cleaned)
        result = seg.corrected_string.strip()
        return result.upper() if text.isupper() else result


class WordStateMachine:
    """Editable letter-to-word state machine preserving user text and offering suggestions."""

    def __init__(self, corrector: WordCorrector | None = None) -> None:
        self.corrector = corrector or WordCorrector()
        self._chars: list[str] = []

    @property
    def text(self) -> str:
        return "".join(self._chars)

    def add_letter(self, ch: str) -> WordSnapshot:
        token = ch.strip().upper()
        if len(token) == 1 and token.isalpha():
            self._chars.append(token)
        return self.snapshot()

    def add_space(self) -> WordSnapshot:
        if self._chars and self._chars[-1] != " ":
            self._chars.append(" ")
        return self.snapshot()

    def backspace(self) -> WordSnapshot:
        if self._chars:
            self._chars.pop()
        return self.snapshot()

    def set_text(self, text: str) -> WordSnapshot:
        self._chars = list(text.upper())
        return self.snapshot()

    def clear(self) -> WordSnapshot:
        self._chars.clear()
        return self.snapshot()

    def accept_word_suggestion(self, index: int = 0) -> WordSnapshot:
        snap = self.snapshot()
        if not snap.word_suggestions or index < 0 or index >= len(snap.word_suggestions):
            return snap
        replacement = snap.word_suggestions[index].upper()
        text = self.text
        if not snap.current_word:
            return snap
        prefix = text[: len(text) - len(snap.current_word)]
        self._chars = list(prefix + replacement)
        return self.snapshot()

    def accept_segmented_suggestion(self) -> WordSnapshot:
        snap = self.snapshot()
        if snap.segmented_suggestion:
            self._chars = list(snap.segmented_suggestion.upper())
        return self.snapshot()

    def snapshot(self) -> WordSnapshot:
        text = self.text
        trailing_space = text.endswith(" ")
        parts = text.strip().split(" ") if text.strip() else []
        current_word = "" if (not parts or trailing_space) else parts[-1]
        word_suggestions = tuple(self.corrector.suggest_word(current_word)) if current_word else ()
        segmented = self.corrector.segment_text(text) if (" " not in text.strip() and len(text.strip()) >= 4) else None
        if segmented and segmented == text.strip():
            segmented = None
        return WordSnapshot(
            raw_text=text,
            current_word=current_word,
            word_suggestions=word_suggestions,
            segmented_suggestion=segmented,
        )
