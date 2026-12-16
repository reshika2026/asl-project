"""Mode 2: Unified Text / Offline-Speech-to-ASL backend service."""

from pathlib import Path

from src.speech.stt import OfflineSpeechRecognizer
from src.storage.asl_db import ASLPhraseDatabase
from src.translation.english_to_asl import ASLTranslation, EnglishToASLEngine


class Mode2TranslatorService:
    """Backend service for Mode 2 (Text/Speech-to-ASL) and Mode 1 phrase search."""

    def __init__(
        self,
        db_path: str | Path = "data/asl_phrases.db",
        vosk_model_path: str | Path = "models/vosk-model-small-en-us-0.15",
        fuzzy_threshold: float = 78.0,
    ) -> None:
        self.db = ASLPhraseDatabase(db_path)
        self.db.seed_defaults()
        self.engine = EnglishToASLEngine(self.db, fuzzy_threshold=fuzzy_threshold)
        self.vosk_model_path = Path(vosk_model_path)
        self._stt: OfflineSpeechRecognizer | None = None

    def translate_text(self, english_text: str) -> ASLTranslation:
        return self.engine.translate(english_text)

    def search_phrases(self, query: str, limit: int = 10):
        return self.db.search_fts(query, limit=limit)

    def translate_spoken_pcm(self, pcm16_bytes: bytes) -> ASLTranslation:
        if self._stt is None:
            self._stt = OfflineSpeechRecognizer(self.vosk_model_path)
        transcript = self._stt.transcribe_pcm(pcm16_bytes)
        return self.translate_text(transcript)

    def translate_from_mic(self, duration_seconds: float = 4.0) -> ASLTranslation:
        if self._stt is None:
            self._stt = OfflineSpeechRecognizer(self.vosk_model_path)
        transcript = self._stt.listen_once(duration_seconds=duration_seconds)
        return self.translate_text(transcript)

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> "Mode2TranslatorService":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()


if __name__ == "__main__":
    with Mode2TranslatorService() as svc:
        print("Mode 2 Text-to-ASL ready. Type an English phrase (or 'quit'):")
        while True:
            txt = input("> ").strip()
            if txt.lower() in {"quit", "exit"}:
                break
            res = svc.translate_text(txt)
            print(f"  [{res.match_type} {res.score:.0f}%] Gloss={res.gloss} NMM={res.non_manual} Assets={[s.motion_asset for s in res.steps]}")
