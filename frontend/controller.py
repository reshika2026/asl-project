"""Qt bridge for local learning records, media, and optional services."""
import importlib.util
import json
import sqlite3
from pathlib import Path
from string import ascii_uppercase

from PySide6.QtCore import QObject, Property, QMetaObject, QThread, Qt, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtMultimedia import QVideoFrame
from PySide6.QtTextToSpeech import QTextToSpeech

from .accounts import Accounts
from .catalog import Catalog, normalize
from .learning_storage import initialize_learning
from .services import FrameWorker, StaticLetters


class Controller(QObject):
    libraryChanged = Signal()
    settingsChanged = Signal()
    speechChanged = Signal()
    cameraChanged = Signal()
    feedbackChanged = Signal()
    transcript = Signal(str)
    wordResult = Signal("QVariantMap")
    noticeChanged = Signal()
    accountChanged = Signal()
    _start = Signal(int, str, str)
    _frame = Signal(int, QVideoFrame)
    _stop = Signal(int, bool)

    def __init__(self, data, *, assets=None, frame_factories=None, speech_input=None,
                 scheduler=None, development_previews=False):
        super().__init__()
        here = Path(__file__).resolve().parent
        self.catalog = Catalog(assets or here / "assets", development_previews=development_previews)
        self._notice = self.catalog.error
        self._db = None
        self._accounts = None
        self._account_id = None
        self._account_name = ""
        self._preferences = {}
        try:
            data.mkdir(parents=True, exist_ok=True)
            self._db = sqlite3.connect(data / "learning.sqlite3")
            self._db.executescript("""
                CREATE TABLE IF NOT EXISTS saved (lesson TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS history (
                    lesson TEXT PRIMARY KEY, opened TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS preference (key TEXT PRIMARY KEY, value INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS attempts (
                    id INTEGER PRIMARY KEY, lesson TEXT NOT NULL, feedback TEXT NOT NULL,
                    assessed TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            """)
        except (OSError, sqlite3.Error):
            if self._db is not None:
                self._db.close()
                self._db = None
            self._notice = "Learning storage could not be opened."
        self._scheduler_service = scheduler
        self.scheduler = None
        if self._db is not None:
            try:
                accounts = Accounts(self._db)
                initialize_learning(self._db)
                self._accounts = accounts
                self._load_account()
            except sqlite3.Error:
                self._notice = "Local account storage could not be opened."
        self.speech = QTextToSpeech("sapi" if "sapi" in QTextToSpeech.availableEngines() else "", self)
        self.speech.stateChanged.connect(self.speechChanged)
        self.speech.errorOccurred.connect(lambda *_: self.speechChanged.emit())
        self.mic = speech_input
        if self.mic is not None:
            self.mic.changed.connect(self.speechChanged)
            self.mic.transcript.connect(self.transcript)
        factories = dict(frame_factories or {})
        model = here.parent / "models" / "static.pkl"
        if model.is_file() and all(importlib.util.find_spec(name) for name in
                                   ("joblib", "mediapipe", "sklearn", "numpy")):
            factories.setdefault("letters", lambda _: StaticLetters(model))
        self._modes = set(factories)
        self._thread = QThread(self)
        self._worker = FrameWorker(factories)
        self._worker.moveToThread(self._thread)
        self._thread.finished.connect(self._worker.deleteLater)
        self._start.connect(self._worker.start)
        self._frame.connect(self._worker.frame)
        self._stop.connect(self._worker.stop)
        self._worker.opened.connect(self._opened)
        self._worker.result.connect(self._result)
        self._worker.finished.connect(self._finished)
        self._worker.released.connect(self._released)
        self._sink = None
        self._epoch = 0
        self._pending = False
        self._ready = False
        self._mode = ""
        self._target = ""
        self._practice_lesson = ""
        self._last_spoken = ""
        self._letter = ""
        self._camera_status = ""
        self._feedback = {}
        self._word_corrector = None
        self._thread.start()

    def _set_notice(self, value):
        self._notice = value
        self.noticeChanged.emit()

    def _execute(self, sql, parameters=()):
        if self._db is None or self._account_id is None:
            return []
        try:
            with self._db:
                return self._db.execute(sql, (self._account_id, *parameters)).fetchall()
        except sqlite3.Error:
            self._set_notice("Learning storage is unavailable. Check that the app can write locally.")
            return None

    @Property(str, notify=noticeChanged)
    def notice(self):
        return self._notice

    @Property(str, notify=accountChanged)
    def accountName(self):
        return self._account_name

    def _load_account(self):
        self._account_id, self._account_name = self._accounts.active or (None, "")
        rows = self._execute("SELECT key, value FROM account_preference WHERE account_id = ?")
        self._preferences = dict(rows or [])
        self.scheduler = None
        if self._account_id is not None and hasattr(self._scheduler_service, "for_account"):
            try:
                self.scheduler = self._scheduler_service.for_account(self._account_id)
            except Exception:
                self._set_notice("The revision service could not open this account.")

    def _account_action(self, method, *fields):
        if self._accounts is None:
            return "Local account storage is unavailable."
        try:
            error = getattr(self._accounts, method)(*fields)
            if error:
                return error
        except (sqlite3.Error, ValueError, OSError):
            return "Could not update the local account. Please try again."
        self.endFrames(False)
        self._feedback = {}
        self.feedbackChanged.emit()
        self._load_account()
        self.accountChanged.emit()
        self.settingsChanged.emit()
        self.libraryChanged.emit()
        return ""

    @Slot(str, str, str, str, bool, result=str)
    def signUp(self, name, email, password, confirmation, remember=False):
        return self._account_action("sign_up", name, email, password, confirmation, remember)

    @Slot(str, str, bool, result=str)
    def signIn(self, email, password, remember=False):
        return self._account_action("sign_in", email, password, remember)

    @Slot(result=str)
    def signOut(self):
        return self._account_action("sign_out")

    @Property(bool, constant=True)
    def storageAvailable(self):
        return self._db is not None

    @Property(bool, notify=accountChanged)
    def revisionAvailable(self):
        return self.scheduler is not None

    @Property(bool, constant=True)
    def wordAvailable(self):
        return "words" in self._modes

    @Property(bool, constant=True)
    def wordTranslatorAvailable(self):
        return "word_translator" in self._modes

    @Property(bool, constant=True)
    def letterAvailable(self):
        return "letters" in self._modes

    @Property(bool, constant=True)
    def practiceAvailable(self):
        return "practice" in self._modes

    @Property(bool, constant=True)
    def micAvailable(self):
        return self.mic is not None

    @Property(bool, notify=speechChanged)
    def listening(self):
        return bool(self.mic and self.mic.active)

    @Property(str, notify=speechChanged)
    def micError(self):
        return self.mic.error if self.mic else ""

    @Property(bool, notify=speechChanged)
    def voiceAvailable(self):
        return self.speech.state() != QTextToSpeech.State.Error and bool(self.speech.availableVoices())

    @Property(bool, notify=speechChanged)
    def speaking(self):
        return self.speech.state() in (QTextToSpeech.State.Speaking, QTextToSpeech.State.Paused)

    @Property(str, notify=speechChanged)
    def speechError(self):
        return self.speech.errorString() if self.speech.state() == QTextToSpeech.State.Error else ""

    @Property(bool, notify=settingsChanged)
    def reducedMotion(self):
        return bool(self._preferences.get("reducedMotion"))

    @Property(bool, notify=settingsChanged)
    def autoSpeak(self):
        return bool(self._preferences.get("autoSpeak"))

    @Slot(str, bool)
    def setPreference(self, key, value):
        if self._account_id is not None and key in ("reducedMotion", "autoSpeak"):
            self._preferences[key] = value
            self._execute("INSERT OR REPLACE INTO account_preference VALUES (?, ?, ?)", (key, value))
            self.settingsChanged.emit()

    @Slot(str, str, result="QVariantList")
    def library(self, page, query):
        entries = self.catalog.search(query, alphabet={
            "Discover": None if query.strip() else False, "Alphabet": True, "Pathways": False
        }.get(page))
        if page == "Saved":
            ids = self._execute("SELECT lesson FROM account_saved WHERE account_id = ? ORDER BY rowid DESC") or []
        elif page == "History":
            ids = self._execute("SELECT lesson FROM account_history WHERE account_id = ? ORDER BY opened DESC, rowid DESC") or []
        elif page == "Revision":
            try:
                ids = [(entry_id,) for entry_id in self.scheduler.due()] if self.scheduler else []
            except Exception:
                ids = []
                self._set_notice("The revision service could not load due lessons.")
        else:
            return entries
        matches = {entry["id"]: entry for entry in entries}
        return [matches[row[0]] for row in ids if row[0] in matches]

    @Slot(str, result="QVariantMap")
    def lesson(self, entry_id):
        lesson = self.catalog.lesson(entry_id)
        if not lesson:
            return lesson
        rows = self._execute(
            "SELECT feedback, assessed FROM account_attempt WHERE account_id = ? AND lesson = ? ORDER BY id DESC LIMIT 1",
            (entry_id,)
        )
        if rows:
            payload, assessed = rows[0]
            lesson["lastAttempt"] = dict(json.loads(payload), assessed=assessed)
        return lesson

    @Slot(str)
    def visit(self, entry_id):
        self._execute("INSERT OR REPLACE INTO account_history VALUES (?, ?, CURRENT_TIMESTAMP)", (entry_id,))
        self.libraryChanged.emit()

    @Slot(str, result=bool)
    def isSaved(self, entry_id):
        return bool(self._execute("SELECT 1 FROM account_saved WHERE account_id = ? AND lesson = ?", (entry_id,)))

    @Slot(str)
    def toggleSave(self, entry_id):
        if self.isSaved(entry_id):
            self._execute("DELETE FROM account_saved WHERE account_id = ? AND lesson = ?", (entry_id,))
        else:
            self._execute("INSERT OR IGNORE INTO account_saved VALUES (?, ?)", (entry_id,))
        self.libraryChanged.emit()

    @Slot(str, result="QVariantMap")
    def lookup(self, text):
        normalized = normalize(text)
        for entry in self.catalog.entries.values():
            if entry["kind"] != "Letter" and normalize(entry["title"]) == normalized:
                return self.catalog.lesson(entry["id"])
        return {}

    @Slot(str, result="QVariantList")
    def suggestions(self, text):
        matches = self.catalog.search(text, alphabet=False)
        return (matches or self.catalog.search("", alphabet=False))[:4]

    @Slot(str, result="QVariantMap")
    def fingerspell(self, text):
        text = text.strip()
        letters = text.upper()
        if not text or len(text) > 40 or not text.isascii() or not text.isalpha():
            return {"error": "Enter a single name or word using A–Z (up to 40 letters)."}
        clips = []
        for letter in letters:
            if letter not in ascii_uppercase:
                return {"error": "Only A–Z letters can be fingerspelled here."}
            clip = self.catalog.lesson(f"letter-{letter.lower()}")["asset"]
            if not clip or clip.get("unreviewedPrototype"):
                return {"error": f"This sequence needs a reviewed clip for {letter}."}
            clips.append(clip)
        return {"clips": clips}

    @Slot(str)
    def speak(self, text):
        if text.strip() and self.voiceAvailable:
            self.speech.stop()
            self.speech.say(text.strip())

    @Slot()
    def stopSpeech(self):
        self.speech.stop()

    @Slot()
    def toggleMic(self):
        if self.mic:
            self.mic.stop() if self.mic.active else self.mic.start()

    @Slot()
    def stopMic(self):
        if self.mic and self.mic.active:
            self.mic.stop()

    @Slot(str)
    def copy(self, text):
        QGuiApplication.clipboard().setText(text)

    @Slot(str, result="QVariantList")
    def suggestWords(self, text):
        stripped = text.rstrip()
        if not stripped or text.endswith(" "):
            return []
        last_word = stripped.split()[-1]
        if not last_word.isalpha():
            return []
        try:
            if self._word_corrector is None:
                from src.fingerspelling.word_builder import WordCorrector
                self._word_corrector = WordCorrector()
            return self._word_corrector.suggest_word(last_word, max_suggestions=3)
        except Exception:
            return []

    @Property(str, notify=cameraChanged)
    def cameraStatus(self):
        return self._camera_status

    @Property(str, notify=cameraChanged)
    def letter(self):
        return self._letter

    @Property(bool, notify=cameraChanged)
    def analysisReady(self):
        return self._ready

    @Property("QVariantMap", notify=feedbackChanged)
    def feedback(self):
        return self._feedback

    @Slot(QObject, str, str, str)
    def beginFrames(self, sink, mode, target, lesson_id):
        self.endFrames(False)
        self._feedback = {}
        self.feedbackChanged.emit()
        if mode not in self._modes or (mode == "practice" and lesson_id
                                      and self.catalog.lesson(lesson_id).get("asset", {}).get("unreviewedPrototype")):
            self._camera_status = "Preview only"
            self.cameraChanged.emit()
            return
        self._sink, self._mode, self._target = sink, mode, target
        self._practice_lesson = lesson_id
        self._camera_status = "Starting analysis…"
        self.cameraChanged.emit()
        sink.videoFrameChanged.connect(self._submit)
        self._start.emit(self._epoch, mode, target)

    @Slot(bool)
    def endFrames(self, assess):
        if self._sink is not None:
            self._sink.videoFrameChanged.disconnect(self._submit)
            self._sink = None
            self._stop.emit(self._epoch, assess)
        if not assess:
            self._epoch += 1
        self._ready = False
        self._letter = ""
        self._last_spoken = ""
        self._camera_status = "Checking attempt…" if assess else ""
        self.cameraChanged.emit()

    @Slot(QVideoFrame)
    def _submit(self, frame):
        if self._ready and not self._pending and frame.isValid():
            self._pending = True
            self._frame.emit(self._epoch, frame)

    @Slot(int)
    def _released(self, epoch):
        self._pending = False

    @Slot(int, str)
    def _opened(self, epoch, error):
        if epoch == self._epoch and self._sink is not None:
            self._ready = not error
            self._camera_status = f"Analysis unavailable. {error}" if error else "Waiting for a hand…"
            self.cameraChanged.emit()

    @Slot(int, dict)
    def _result(self, epoch, result):
        if epoch != self._epoch or self._sink is None:
            return
        self._camera_status = result.get("error") or result.get("state", "Analyzing")
        self._letter = result.get("letter", "")
        self.cameraChanged.emit()
        if result.get("error"):
            self._ready = False
            self.cameraChanged.emit()
        elif self._mode == "words":
            self.wordResult.emit(result)
        elif self._mode in ("letters", "word_translator") and self.autoSpeak:
            if self._letter and self._letter != self._last_spoken:
                self.speak(self._letter)
                self._last_spoken = self._letter
            elif self._camera_status == "No hand detected":
                self._last_spoken = ""

    @Slot(int, dict)
    def _finished(self, epoch, feedback):
        if epoch != self._epoch:
            return
        self._camera_status = ""
        self.cameraChanged.emit()
        self._feedback = feedback or {"summary": "No assessment was returned."}
        if self._practice_lesson and feedback and not feedback.get("error") and feedback.get("valid"):
            self._execute("INSERT INTO account_attempt (account_id, lesson, feedback) VALUES (?, ?, ?)",
                          (self._practice_lesson, json.dumps(feedback)))
            if self.scheduler and "rating" in feedback:
                try:
                    self.scheduler.record(self._practice_lesson, feedback)
                except Exception:
                    self._set_notice("The attempt was recorded, but the revision schedule could not be updated.")
            self.libraryChanged.emit()
        self.feedbackChanged.emit()

    @Slot()
    def close(self):
        self.stopMic()
        self.stopSpeech()
        self.endFrames(False)
        if self._thread.isRunning():
            QMetaObject.invokeMethod(self._worker, "shutdown", Qt.ConnectionType.BlockingQueuedConnection)
            self._thread.quit()
            self._thread.wait()
        if self._db is not None:
            self._db.close()
            self._db = None
