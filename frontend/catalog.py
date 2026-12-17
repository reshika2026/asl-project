"""Local catalog and teaching asset resolution."""
import json
import re
from pathlib import Path
from string import ascii_uppercase

from PySide6.QtCore import QUrl


def normalize(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


class Catalog:
    def __init__(self, root: Path, *, development_previews=False):
        self.root = root
        self.development_previews = development_previews
        entries = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
        entries.extend(
            {"id": f"letter-{letter.lower()}", "title": letter, "category": "Alphabet",
             "kind": "Letter", "meaning": f"Fingerspell the letter {letter}."}
            for letter in ascii_uppercase
        )
        self.manifest = root / "teaching.json"
        self._manifest_stamp = ()
        self.reviewed = {}
        self.error = ""
        self.entries = {entry["id"]: entry for entry in entries}
        self._reload_teaching()

    def _reload_teaching(self):
        try:
            stat = self.manifest.stat()
            stamp = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
            if stamp != self._manifest_stamp:
                raw = json.loads(self.manifest.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    raise ValueError("Expected a map of lesson IDs.")
                self.reviewed = raw
                self._manifest_stamp = stamp
                self.error = ""
        except FileNotFoundError:
            self.reviewed = {}
            self._manifest_stamp = ()
            self.error = ""
        except (OSError, ValueError):
            self.reviewed = {}
            self._manifest_stamp = ()
            self.error = "The teaching manifest could not be read."

    def asset(self, metadata):
        asset = metadata.get("asset", {})
        try:
            kind = asset["type"]
            path = self.root / asset["path"]
            if "revision" in asset:
                revision = asset["revision"]
                if kind != "frames" or not re.fullmatch(r"[0-9a-f]{64}", revision):
                    return {}
                path /= revision
            path = path.resolve()
            if not path.is_relative_to(self.root.resolve()):
                return {}
            if kind == "video" and path.is_file():
                return {"kind": "video", "url": QUrl.fromLocalFile(str(path)).toString()}
            if kind == "frames" and path.is_dir():
                fps = float(asset["fps"])
                paths = sorted(path.glob("frame_*.png"))
                if paths and 1 <= fps <= 120:
                    return {"kind": "frames", "fps": fps,
                            "frames": [QUrl.fromLocalFile(str(p)).toString() for p in paths]}
        except (KeyError, OSError, TypeError, ValueError):
            pass
        return {}

    def lesson(self, entry_id):
        base = self.entries.get(entry_id)
        if not base:
            return {}
        self._reload_teaching()
        lesson = dict(base, asset={}, instructions=[], reference="")
        review = self.reviewed.get(entry_id, {})
        if not isinstance(review, dict):
            return lesson
        technical = review.get("reviewStatus") == "technical-non-asl"
        prototype_mode = ("isolated-dynamic-hand" if entry_id in ("letter-j", "letter-z")
                          else "isolated-static-hand") if base["kind"] == "Letter" else "upper-body-word"
        if review.get("reviewed") is True and not technical and review.get("reviewStatus") != "pending-human-review":
            instructions = review.get("instructions", [])
            if isinstance(instructions, list):
                lesson["instructions"] = [line for line in instructions if isinstance(line, str)]
            lesson["reference"] = str(review.get("practiceReference") or "")
            lesson["asset"] = self.asset(review)
        elif (review.get("id") == entry_id and review.get("mode") == prototype_mode
              and review.get("reviewed") is False and review.get("reviewStatus") == "pending-human-review"
              and review.get("prototype") is True):
            asset = self.asset(review)
            if asset.get("kind") == "frames":
                lesson["asset"] = dict(asset, unreviewedPrototype=True,
                                       qcHold=review.get("qcDisposition") == "hold")
                if isinstance(review.get("qcWarning"), str):
                    lesson["asset"]["qcWarning"] = review["qcWarning"]
        elif self.development_previews:
            asset = self.asset(review)
            if asset:
                lesson["asset"] = dict(asset, developmentPreview=True, technical=technical)
        return lesson

    def search(self, query, alphabet=None):
        key = normalize(query)
        if query.strip() and not key:
            return []
        entries = self.entries.values()
        if alphabet is not None:
            entries = [entry for entry in entries if (entry["kind"] == "Letter") == alphabet]
        matches = [entry for entry in entries if not key or key in normalize(
            " ".join((entry["title"], entry["category"], entry["meaning"]))
        )]
        return sorted(matches, key=lambda entry: bool(key and normalize(entry["title"]) != key))
