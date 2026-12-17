"""A bounded local cache for the most recently rendered motion preview."""
import hashlib
import os
from pathlib import Path

from PySide6.QtCore import QLockFile, QStandardPaths

FRAME_SIZE = 576
FRAME_RATE = 24
MAX_CACHE_BYTES = 96 * 1024 * 1024
PIPELINE = ("appearance.py", "export.py", "motion.py", "quality.py", "render.py", "rig.py", "surface.py")


def cache_directory():
    override = os.environ.get("SIGNROOM_AVATAR_CACHE_DIR")
    location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericCacheLocation)
    return Path(override) if override else Path(location) / "Signroom" / "avatar-preview" if location else None


def fingerprint(source, check_cancel):
    # Include the source contents and actual renderer/retargeter inputs so
    # reopening an edited pose or changing the renderer cannot reuse stale frames.
    digest = hashlib.sha256(f"signroom-preview-v1 {FRAME_SIZE} {FRAME_RATE} {source.suffix.lower()}".encode())
    for name in PIPELINE:
        digest.update(Path(__file__).with_name(name).read_bytes())
    with source.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            check_cancel()
            digest.update(block)
    return digest.hexdigest()


class PreviewCache:
    """Hold the slot lock for the lifetime of a preview using cached files."""

    def __init__(self, directory):
        self.entry = None
        self.lock = None
        if directory is None:
            return
        try:
            directory.mkdir(parents=True, exist_ok=True)
            directory = directory.resolve()
            lock = QLockFile(str(directory / "preview.lock"))
            lock.setStaleLockTime(0)
            if lock.tryLock(0):
                candidate = directory / "frames"
                if candidate.resolve() == candidate:
                    self.entry, self.lock = candidate, lock
                else:
                    lock.unlock()
        except OSError:
            # An unavailable cache must not prevent a local preview.
            pass

    def find(self, key):
        if self.entry is not None:
            try:
                if (self.entry / ".preview-key").read_text(encoding="ascii") == key:
                    return self.entry
            except (OSError, ValueError):
                pass
        return None

    def keep(self, folder, key, check_cancel):
        if self.entry is None:
            return folder
        try:
            size = 0
            for file in folder.iterdir():
                check_cancel()
                size += file.stat().st_size
            if size > MAX_CACHE_BYTES:
                return folder
            (folder / ".preview-key").write_text(key, encoding="ascii")
            # Move the old slot into our own scratch directory. The old data
            # remains available for rollback until the replacement succeeds.
            previous = folder.parent / "retired-cache"
            if self.entry.exists():
                self.entry.rename(previous)
            try:
                folder.rename(self.entry)
            except OSError:
                if previous.exists():
                    previous.rename(self.entry)
                raise
            return self.entry
        except OSError:
            # Cache and scratch directories can reside on different volumes.
            return folder

    def close(self):
        if self.lock is not None:
            self.lock.unlock()
            self.lock = None
