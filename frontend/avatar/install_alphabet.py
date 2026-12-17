"""Install hand-only alphabet exports in the normal Signroom lesson catalog."""
import argparse
from hashlib import sha256
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from PySide6.QtCore import QLockFile
from PySide6.QtGui import QImage

from .alphabet_batch import STATIC_LETTERS, completed, digest, read, write

ASSETS = Path(__file__).resolve().parents[1] / "assets"
DYNAMIC_LETTERS = {"J", "Z"}
ALPHABET_LETTERS = STATIC_LETTERS | DYNAMIC_LETTERS


def frame_check(frame, meta):
    image = QImage(str(frame))
    if ((image.width(), image.height()) != (meta["width"], meta["height"])
            or not image.hasAlphaChannel() or image.pixelColor(0, 0).alpha()):
        raise ValueError(f"{frame.name} needs a transparent PNG matching its export dimensions.")


def dynamic_export(folder, meta, frames):
    count = meta["frameCount"]
    if (meta["reviewed"] is not False or meta["reviewStatus"] != "pending-human-review"
            or count < 2 or frames != [folder/f"frame_{i:04d}.png" for i in range(1, count+1)]):
        raise ValueError("Expected a complete, unreviewed dynamic export.")
    motion = folder/"hand-motion.json"
    poses = read(motion)["frames"]
    fps = meta["fps"]
    if (fps < 8 or (meta["width"], meta["height"]) != (768, 768) or len(poses) != count
            or abs(meta["durationSeconds"]-count/fps) > .001
            or any(abs(pose["timeSeconds"]-i/fps) > .001 for i, pose in enumerate(poses))):
        raise ValueError("Dynamic poses must match the rendered frame timing.")
    hashes = {frame.name: digest(frame) for frame in frames}
    if read(folder/"draft.json")["frameSha256s"] != hashes:
        raise ValueError("Dynamic frames do not match the export record.")
    for frame in frames:
        frame_check(frame, meta)
    combined = sha256("".join(hashes.values()).encode()).hexdigest()
    return motion, {"framesSha256": combined}


def selected_exports(source, letters=None):
    if (source / "animation.json").is_file():
        if letters:
            raise ValueError("Use --letters with a batch report directory.")
        letter = read(source / "animation.json")["id"].removeprefix("letter-").upper()
        if letter not in ALPHABET_LETTERS:
            raise ValueError("Expected one alphabet export.")
        correction = source / "correction.json"
        return [(letter, source, read(correction)["disposition"] if correction.is_file() else None)]

    report = read(source / "report.json")["letters"]
    selected = set(letters.upper()) if letters else set(report)
    if not selected or not selected <= ALPHABET_LETTERS or not selected <= report.keys():
        raise ValueError("Select alphabet letters present in the batch report.")
    outputs = []
    for letter in sorted(selected):
        item = report[letter]
        folder = (source.parent / item["directory"]).resolve()
        if not folder.is_relative_to(source.parent) or folder.name != f"letter-{letter.lower()}":
            raise ValueError(f"Invalid export location for {letter}.")
        outputs.append((letter, folder, item["disposition"]))
    return outputs


def prepare(letter, folder, disposition, previous, approval):
    meta = read(folder / "animation.json")
    lesson = f"letter-{letter.lower()}"
    provenance = meta["provenance"]
    fps = meta["fps"]
    dynamic = letter in DYNAMIC_LETTERS
    mode = "isolated-dynamic-hand" if dynamic else "isolated-static-hand"
    if (meta["id"] != lesson or meta.get("mode") != mode
            or meta["asset"]["type"] != "frames" or not 1 <= fps <= 120
            or meta.get("transparentGapFrames")
            or not all(provenance.get(key) for key in ("source", "credit", "license", "sha256"))):
        raise ValueError(f"{letter} needs a complete attributed export in its alphabet mode.")

    frames = sorted(folder.glob("frame_*.png"))
    if dynamic:
        pose, approval_frames = dynamic_export(folder, meta, frames)
    else:
        approval_frames = {"frameSha256": completed(folder)["frameSha256"]}
        frame_check(frames[0], meta)
        pose = folder/"hand-pose.json"
    files = [*frames, pose]
    correction = folder / "correction.json"
    if correction.is_file():
        files.append(correction)
        if read(correction).get("disposition") == "hold":
            disposition = "hold"
    revision = sha256("".join(f"{file.name} {digest(file)}\n" for file in files).encode()).hexdigest()
    asset = {"type": "frames", "path": f"alphabet/{lesson}", "revision": revision, "fps": fps}
    hold = disposition == "hold" or (disposition in (None, "preserved") and previous.get("qcDisposition") == "hold")
    entry = {**meta, "asset": asset, "prototype": True, "qcDisposition": "hold" if hold else "pending-review"}
    if approval:
        checks = {"lessonId": lesson, "sourceSha256": provenance["sha256"],
                  "poseSha256": digest(pose), **approval_frames}
        if (hold or approval.get("approved") is not True
                or not all(approval.get(key) == value for key, value in checks.items())
                or not all(isinstance(approval.get(key), str) and approval[key].strip()
                           for key in ("reviewer", "recordId"))):
            raise ValueError("Approval must match the exact export and its QC hold must be resolved.")
        entry.update(reviewed=True, reviewStatus="approved", prototype=False, qcDisposition="approved",
                     reviewRecord=approval["recordId"], approval={**checks, "approved": True,
                     "reviewer": approval["reviewer"], "recordId": approval["recordId"]})
    elif previous.get("reviewed") is True:
        raise ValueError(f"{letter} is approved. Replacement requires approval for the new export.")
    return entry, files


def install_revisions(assets, prepare_entries):
    """Stage immutable content, then switch the catalog in a single operation."""
    manifest = assets / "teaching.json"
    lock = QLockFile(str(assets / ".alphabet-install.lock"))
    if not lock.tryLock(0):
        raise ValueError("Another alphabet installation owns the catalog.")
    try:
        teaching = read(manifest) if manifest.exists() else {}
        if not isinstance(teaching, dict) or not all(isinstance(entry, dict) for entry in teaching.values()):
            raise ValueError("Expected teaching.json to be a map of lesson IDs.")
        prepared = prepare_entries(teaching)
        with TemporaryDirectory(prefix=".alphabet-install-", dir=assets) as temporary:
            stage = Path(temporary)
            for entry, files in prepared:
                asset = entry["asset"]
                destination = assets / asset["path"] / asset["revision"]
                if destination.exists():
                    if ({file.name for file in destination.iterdir()} != {file.name for file in files}
                            or any(digest(destination / file.name) != digest(file) for file in files)):
                        raise ValueError(f"Existing revision has been altered for {entry['id']}.")
                else:
                    staged = stage / entry["id"]
                    staged.mkdir()
                    for file in files:
                        shutil.copyfile(file, staged / file.name)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    staged.rename(destination)
                teaching[entry["id"]] = entry
            write(stage / manifest.name, teaching)
            (stage / manifest.name).replace(manifest)
    finally:
        lock.unlock()
    return [entry["id"] for entry, _ in prepared]


def install(source, assets=ASSETS, *, letters=None, approval=None):
    exports = selected_exports(source.resolve(), letters)
    if approval is not None and (not isinstance(approval, dict) or not approval or len(exports) != 1):
        raise ValueError("Provide an approval record for one export at a time.")

    def prepare_entries(teaching):
        return [prepare(letter, folder, disposition, teaching.get(f"letter-{letter.lower()}", {}), approval)
                for letter, folder, disposition in exports]

    return install_revisions(assets, prepare_entries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Batch report directory or single alphabet export folder")
    parser.add_argument("--letters", help="Letters to take from a batch report, e.g. MN")
    parser.add_argument("--approval", type=Path, help="Qualified review record for one exact alphabet export")
    args = parser.parse_args()
    try:
        installed = install(args.source, letters=args.letters, approval=read(args.approval) if args.approval else None)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"Alphabet installation: {error}\n")
    print(f"Installed {', '.join(installed)}")


if __name__ == "__main__":
    main()
