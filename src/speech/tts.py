"""Offline background Text-to-Speech (Windows SAPI5 + pyttsx3) for Section 12."""

import queue
import threading
import pyttsx3


class SpeechSynthesizer:
    """Non-blocking background TTS worker using pyttsx3."""

    def __init__(self, rate: int = 175, enabled: bool = True) -> None:
        self.enabled = enabled
        self.rate = rate
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._thread: threading.Thread | None = None
        if self.enabled:
            self._thread = threading.Thread(target=self._worker, daemon=True)
            self._thread.start()

    def _worker(self) -> None:
        while True:
            text = self._queue.get()
            if text is None:
                self._queue.task_done()
                break
            try:
                engine = pyttsx3.init()
                engine.setProperty("rate", self.rate)
                engine.say(text)
                engine.runAndWait()
                engine.stop()
            except Exception:
                # Never crash the camera or UI thread if audio device is unavailable
                pass
            finally:
                self._queue.task_done()

    def speak(self, text: str) -> None:
        """Queue text to be spoken asynchronously."""
        cleaned = text.strip()
        if not self.enabled or not cleaned:
            return
        self._queue.put(cleaned)

    def close(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            self._queue.put(None)
            self._thread.join(timeout=2.0)
