"""Generate unreviewed static alphabet hand demonstrations from selected videos."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
from string import ascii_uppercase
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import BadZipFile, ZipFile

import cv2
import numpy as np
from PySide6.QtCore import QLockFile
from PySide6.QtGui import QGuiApplication, QImage

from .inspection import board
from .static_hand import ALPHABET_STYLE, EXTENT, fit_hand, isolated_image, sample_video

PILOTS = "ABC"
STATIC_LETTERS = set(ascii_uppercase) - {"J", "Z"}
PARAMETERS = {"size": 768, "fps": 1, "frameCount": 2}
PIPELINE = ("alphabet_batch", "static_hand", "rig", "render", "appearance", "surface",
            "anatomical_hand", "quality", "inspection")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, indent=2)+"\n", encoding="utf-8")


def save_report(root, report):
    staged = root / ".report.tmp"
    write(staged, report)
    staged.replace(root / "report.json")


def completed(folder):
    meta = read(folder / "animation.json")
    info = read(folder / "draft.json")
    names = ["frame_0001.png", "frame_0002.png"]
    if (meta.get("mode") != "isolated-static-hand" or meta["reviewed"] is not False or
            meta["reviewStatus"] != "pending-human-review" or meta["frameCount"] != 2 or
            names != sorted(p.name for p in folder.glob("frame_*.png")) or
            any(digest(folder / name) != info["frameSha256"] for name in names) or
            not (folder / "hand-pose.json").is_file()):
        raise ValueError(f"Incomplete or altered static draft at {folder}")
    return info


def verify_pilot_review(root, receipt):
    data = read(receipt)
    if not isinstance(data["reviewer"], str) or not data["reviewer"].strip():
        raise ValueError("Record who manually inspected the three pilot previews.")
    for letter in PILOTS:
        folder = root / f"letter-{letter.lower()}"
        info = completed(folder)
        if data["inspected"][letter].lower() != info["frameSha256"]:
            raise ValueError(f"Pilot {letter} inspection must match the current rendered frame.")


def local_video(reference, manifest, letter, stage):
    path = (manifest.parent / reference["path"]).resolve()
    member = reference.get("member")
    if member is not None:
        name = PurePosixPath(member)
        if (path.suffix.lower() != ".zip" or name.parent.name.upper() != letter or
                name.suffix.lower() not in (".avi", ".mp4", ".mov", ".mkv", ".webm") or
                name.is_absolute() or ".." in name.parts):
            raise ValueError("Use an original video member from the matching letter's ZIP folder.")
        with ZipFile(path) as archive:
            info = archive.getinfo(member)
            if info.file_size > 32*1024*1024:
                raise ValueError("Choose a short source clip under 32 MiB.")
            video = stage / ("reference" + name.suffix)
            with archive.open(info) as stream, video.open("wb") as output:
                shutil.copyfileobj(stream, output)
        return video, {"archive": path.name, "member": member}
    if path.suffix.lower() not in (".avi", ".mp4", ".mov", ".mkv", ".webm"):
        raise ValueError("Static reconstruction needs an original video for checking the held shape.")
    return path, {"file": path.name}


def comparison(obs, hand, origin, scale, letter, filename):
    # Use the same wrist anchor, viewing angle and scale for the source close-up.
    x, y = obs.landmarks[0,:2] + origin*scale
    factor = 512/(EXTENT*scale)
    transform = np.array([[factor, 0, -x*factor], [0, factor, -y*factor]])
    rgba = cv2.cvtColor(obs.image, cv2.COLOR_BGR2RGBA)
    xy = obs.landmarks[:, :2]
    palm = xy[[5, 9, 13, 17]].mean(axis=0)-xy[0]
    wrist_end = xy[0]-palm*.30
    bounds = np.vstack((xy, wrist_end))
    lo = np.maximum(np.floor(bounds.min(axis=0)-12).astype(int), 0)
    hi = np.minimum(np.ceil(bounds.max(axis=0)+12).astype(int), [rgba.shape[1], rgba.shape[0]])
    rgba[:, :, 3] = 0
    rgba[lo[1]:hi[1], lo[0]:hi[0], 3] = 255
    crop = cv2.warpAffine(rgba, transform, (512, 512))
    source = QImage(crop.data, 512, 512, crop.strides[0], QImage.Format.Format_RGBA8888).copy()
    return board(f"{letter}  /  Static handshape",
                 f"{filename} · source frame {obs.frame} (zero-based) · unreviewed",
                 [("Source close-up", source), ("Articulated hand", hand)], 2, width=1240, height=800)


def write_static_export(target, letter, obs, arm, scale, signature, flags, *, hand=None, origin=None):
    """Write the shared two-frame static lesson export and pose sidecar."""
    if hand is None:
        hand, origin = isolated_image(arm, obs.side, PARAMETERS["size"], style=ALPHABET_STYLE)
    if not hand.save(str(target / "frame_0001.png")):
        raise OSError("Could not write isolated hand PNG.")
    shutil.copyfile(target / "frame_0001.png", target / "frame_0002.png")
    filename = PurePosixPath(signature.get("member", signature.get("file", ""))).name
    if not comparison(obs, hand, origin, scale, letter, filename).save(str(target / "comparison.png")):
        raise OSError("Could not write source comparison.")
    pose = {
        "side": obs.side, "sourceFrame": obs.frame, "palm": arm.palm, "fingers": arm.fingers,
        "sourceFrameWasMirrored": signature["mirrored"], "detectorLabel": obs.raw_label,
        "sourceLandmarksXYZ": obs.landmarks.tolist(), "sourceWorldLandmarksXYZ": obs.world.tolist(),
        "origin": origin.tolist(), "scalePixelsPerRigUnit": float(scale), "extent": EXTENT,
    }
    if arm.thumb_scale != 1.:
        pose["thumbScale"] = arm.thumb_scale
    write(target / "hand-pose.json", pose)
    provenance = {field: signature[field] for field in
                  ("archive", "member", "file", "source", "license", "credit", "sha256") if field in signature}
    meta = {"id": target.name, "mode": "isolated-static-hand", "surfaceStyle": ALPHABET_STYLE,
            "fps": PARAMETERS["fps"],
            "frameCount": PARAMETERS["frameCount"], "durationSeconds": 2,
            "width": PARAMETERS["size"], "height": PARAMETERS["size"],
            "provenance": {**provenance, "sourceFrame": obs.frame,
                           "adaptation": ("Reference-guided pose rendered as a two-second hold."
                                          if "correction" in signature else
                                          "Single camera-view frame fitted to rig and rendered as a two-second hold.")},
            "reviewed": False, "reviewStatus": "pending-human-review", "transparentGapFrames": [],
            "geometryReviewFrames": {str(i): flags for i in (1, 2)} if flags else {},
            "asset": {"type": "frames", "path": target.name, "fps": PARAMETERS["fps"]}}
    write(target / "animation.json", meta)


def process(reference, manifest, root, letter, used, pipeline):
    fields = ("path", "source", "license", "credit")
    if not isinstance(reference, dict) or not all(
            isinstance(reference.get(k), str) and reference[k].strip() for k in fields):
        raise ValueError("Each candidate needs path, source, license, and credit.")
    mirrored, side, frame = reference.get("mirrored"), reference.get("side"), reference.get("frame")
    if type(mirrored) is not bool or side not in ("right", "left"):
        raise ValueError("Record the visually checked anatomical side and the file's mirroring as a boolean.")
    if frame is not None and type(frame) is not int:
        raise ValueError("frame must be a zero-based integer.")
    folder = root / f"letter-{letter.lower()}"
    with TemporaryDirectory(prefix=".draft-", dir=root) as work:
        stage = Path(work)
        video, record = local_video(reference, manifest, letter, stage)
        signature = {k: reference[k] for k in fields[1:]}
        signature.update(record, sha256=digest(video), side=side, mirrored=mirrored,
                         requestedFrame=frame, pipeline=pipeline, **PARAMETERS)
        owner = used.get(signature["sha256"])
        if owner is not None and owner != letter:
            raise ValueError(f"Source bytes have already been used for letter {owner}.")
        if folder.exists():
            info = completed(folder)
            if info["signature"] != signature:
                raise ValueError("A different draft exists. Preserve it and use a fresh output folder.")
            return "cached", info

        obs, sampling = sample_video(video, side, mirrored, frame)
        started = perf_counter()
        arm, scale, geometry = fit_hand(obs)
        fitting = perf_counter()-started
        target = stage / folder.name
        target.mkdir()
        started = perf_counter()
        write_static_export(target, letter, obs, arm, scale, signature, geometry["flags"])
        rendering = perf_counter()-started
        info = {"status": "pending-human-review", "signature": signature, "sampling": sampling,
                "fit": geometry, "frameSha256": digest(target / "frame_0001.png"),
                "seconds": {"sample": sampling["seconds"], "fit": fitting, "renderAndWrite": rendering}}
        write(target / "draft.json", info)
        target.rename(folder)
    return "generated", info


def batch(manifest, root, letters, receipt=None):
    if not letters or set(letters)-STATIC_LETTERS:
        raise ValueError("Request only static letters A–Z, excluding J and Z.")
    root = root.resolve()
    assets = Path(__file__).resolve().parents[1] / "assets"
    if root.is_relative_to(assets) or assets.is_relative_to(root):
        raise ValueError("Choose a dedicated review directory outside the teaching assets.")
    root.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(root / ".batch.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        raise ValueError("Another batch owns this output folder.")
    try:
        if set(letters)-set(PILOTS):
            if receipt is None:
                raise ValueError("Manually inspect A, B and C before generating other static letters.")
            verify_pilot_review(root, receipt)
        references = read(manifest)
        if not isinstance(references, dict):
            raise ValueError("Expected a map of letters to ordered candidate lists.")
        pipeline = {name: digest(Path(__file__).with_name(name+".py")) for name in PIPELINE}
        used = {completed(folder)["signature"]["sha256"]: folder.name[-1].upper()
                for folder in root.glob("letter-[a-z]") if folder.is_dir()}
        report_path = root / "report.json"
        report = read(report_path) if report_path.exists() else {}
        for letter in letters:
            row = {"status": "failed", "attempts": []}
            candidates = references.get(letter, [])
            if not isinstance(candidates, list) or len(candidates) > 3:
                raise ValueError(f"Use at most three ordered candidates for {letter}.")
            for reference in candidates:
                name = reference.get("member", reference.get("path")) if isinstance(reference, dict) else None
                started = perf_counter()
                try:
                    status, info = process(reference, manifest, root, letter, used, pipeline)
                except (OSError, ValueError, KeyError, TypeError, RuntimeError, BadZipFile) as error:
                    row["attempts"].append({"path": name, "error": str(error),
                                            "seconds": perf_counter()-started})
                    continue
                row.update(status=status, draft=info)
                used[info["signature"]["sha256"]] = letter
                break
            if not candidates:
                row["reason"] = "No curated source reference supplied."
            report[letter] = row
            save_report(root, report)
            print(f"{letter}: {row['status']}", flush=True)
        return all(report[letter]["status"] != "failed" for letter in letters)
    finally:
        lock.unlock()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--letters", default=PILOTS)
    parser.add_argument("--pilot-review", type=Path)
    args = parser.parse_args()
    letters = list(dict.fromkeys(args.letters.upper()))
    if not letters or set(letters)-STATIC_LETTERS:
        parser.error("--letters must contain only static letters (no J or Z), without separators.")
    app = QGuiApplication([])
    try:
        return 0 if batch(args.manifest.resolve(), args.output, letters, args.pilot_review) else 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"Alphabet batch: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
