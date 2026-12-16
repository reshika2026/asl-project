"""Offline English Speech-to-Text using Vosk (Section 12)."""

import json
from pathlib import Path
import queue
import sounddevice as sd
from vosk import KaldiRecognizer, Model, SetLogLevel


class OfflineSpeechRecognizer:
    """Offline Vosk STT engine supporting buffered PCM transcription and mic capture."""

    def __init__(
        self,
        model_path: str | Path = "models/vosk-model-small-en-us-0.15",
        sample_rate: int = 16000,
    ) -> None:
        self.model_path = Path(model_path)
        self.sample_rate = sample_rate
        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Vosk model directory not found at '{self.model_path}'. "
                "Download 'vosk-model-small-en-us-0.15' and extract it there for offline STT."
            )
        SetLogLevel(-1)
        self._model = Model(str(self.model_path))

    def transcribe_pcm(self, pcm16_bytes: bytes) -> str:
        """Transcribe raw mono 16-bit PCM audio bytes offline."""
        rec = KaldiRecognizer(self._model, self.sample_rate)
        rec.AcceptWaveform(pcm16_bytes)
        result = json.loads(rec.FinalResult())
        return str(result.get("text", "")).strip()

    def listen_once(self, duration_seconds: float = 4.0) -> str:
        """Record audio from default microphone for duration_seconds and transcribe offline."""
        audio_q: queue.Queue[bytes] = queue.Queue()
        rec = KaldiRecognizer(self._model, self.sample_rate)

        def callback(indata, frames, time_info, status):
            audio_q.put(bytes(indata))

        with sd.RawInputStream(
            samplerate=self.sample_rate,
            blocksize=4000,
            dtype="int16",
            channels=1,
            callback=callback,
        ):
            chunks_needed = max(1, int(duration_seconds * self.sample_rate / 4000))
            for _ in range(chunks_needed):
                data = audio_q.get()
                rec.AcceptWaveform(data)

        result = json.loads(rec.FinalResult())
        return str(result.get("text", "")).strip()
