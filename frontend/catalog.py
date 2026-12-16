"""Local catalog and reviewed asset resolution."""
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
        manifest = root / "teaching.json"
        self.reviewed = {}
        self.error = ""
        if manifest.exists():
            try:
                raw = json.loads(manifest.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    raise ValueError("Expected a map of lesson IDs.")
                self.reviewed = raw
            except (OSError, ValueError):
                self.error = "The teaching manifest could not be read."
        self.entries = {entry["id"]: entry for entry in entries}

    def asset(self, metadata):
        asset = metadata.get("asset", {})
        try:
            kind = asset["type"]
            path = (self.root / asset["path"]).resolve()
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
        lesson = dict(base, asset={}, instructions=[], reference="")
        review = self.reviewed.get(entry_id, {})
        if not isinstance(review, dict):
            return lesson
        technical = review.get("reviewStatus") == "technical-non-asl"
        if review.get("reviewed") is True and not technical and review.get("reviewStatus") != "pending-human-review":
            instructions = review.get("instructions", [])
            if isinstance(instructions, list):
                lesson["instructions"] = [line for line in instructions if isinstance(line, str)]
            lesson["reference"] = str(review.get("practiceReference") or "")
            lesson["asset"] = self.asset(review)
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
