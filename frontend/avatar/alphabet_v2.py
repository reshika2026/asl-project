"""Rerender and install the alphabet from the saved lesson poses."""
import argparse
from pathlib import Path
import shutil
from string import ascii_uppercase
from time import perf_counter

import numpy as np
from PySide6.QtGui import QGuiApplication, QImage

from .alphabet_batch import digest, read, write
from .anatomical_hand import hand_surfaces, surface_contact_checks
from .hand_pilots import image_metrics, proof, read_png, source_clip
from .inspection import board, trim
from .install_alphabet import ASSETS, install, prepare
from .static_hand import ALPHABET_STYLE, load_static_arm

CORRECTIONS = Path(__file__).with_name("alphabet_v2_poses.json")


def export(letter, meta, target, edit):
    source, pose_file, side, camera, poses = source_clip(letter, meta)
    target.mkdir()
    correction_file = source / "correction.json"
    correction = read(correction_file) if correction_file.exists() else {}
    if edit:
        changes = edit["pose"]
        already_applied = all(poses[0].get(field) == value for field, value in changes.items())
        if not already_applied and digest(pose_file) != edit["baselinePoseSha256"]:
            raise ValueError("The pose correction requires its original saved pose.")
        poses[0].update(changes)
        write(target / pose_file.name, poses[0])
        correction["v2PoseCorrection"] = edit["finding"]
    else:
        shutil.copyfile(pose_file, target / pose_file.name)
    dynamic = len(poses) > 1
    geometry = dict(meta["geometryReviewFrames"])
    hashes, cache, minimum_margin = {}, {}, meta["width"]
    for index in range(meta["frameCount"]):
        pose = poses[index] if dynamic else poses[0]
        wrist = np.asarray(pose.get("wrist", [0., 0., 0.]))
        key = (*wrist, *pose["palm"], *np.asarray(pose["fingers"]).ravel(), pose.get("thumbScale", 1.))
        name = f"frame_{index+1:04d}.png"
        if key not in cache:
            arm = load_static_arm(pose)
            pixels, image = proof(arm, side, wrist, camera, meta["width"], style=ALPHABET_STYLE)
            previous = read_png(source / name)
            measures = image_metrics(pixels, previous)
            margin = measures["marginPixels"]
            if (np.any(pixels[..., 3][[0, -1], :]) or np.any(pixels[..., 3][:, [0, -1]])
                    or margin < 8 or measures["largestDetachedComponentPixels"] > 16
                    or not measures["hasAntialiasing"]
                    or not .75 <= measures["silhouetteAreaRatio"] <= 1.35):
                raise ValueError(f"{name} failed silhouette or clipping checks: {measures}")
            flags, _ = surface_contact_checks(hand_surfaces(arm, side, wrist, v2=True)[2])
            warnings = [f"Possible V2 {pair} overlap ({depth:g} rig units)" for pair, depth in flags.items()]
            if not image.save(str(target / name)):
                raise OSError(f"Could not write {name}.")
            cache[key] = name, warnings, margin
            hashes[name] = digest(target / name)
        else:
            first, _, _ = cache[key]
            shutil.copyfile(target / first, target / name)
            hashes[name] = hashes[first]
        _, warnings, margin = cache[key]
        minimum_margin = min(minimum_margin, margin)
        if warnings:
            frame = str(index+1)
            geometry[frame] = list(dict.fromkeys(geometry.get(frame, []) + warnings))

    hold = bool(geometry) or meta["qcDisposition"] == "hold"
    correction.update(surfaceStyle=ALPHABET_STYLE, baselineRevision=meta["asset"]["revision"],
                      reviewStatus="pending-human-review", disposition="hold" if hold else "candidate")
    write(target / "correction.json", correction)
    write(target / "animation.json", {**meta, "surfaceStyle": ALPHABET_STYLE,
                                     "geometryReviewFrames": geometry,
                                     "asset": {"type": "frames", "path": target.name, "fps": meta["fps"]}})
    write(target / "draft.json", {"frameSha256s": hashes} if dynamic else
          {"frameSha256": hashes["frame_0001.png"]})
    return correction["disposition"], minimum_margin


def rollout(root):
    started = perf_counter()
    root.mkdir()
    manifest = ASSETS / "teaching.json"
    previous = read(manifest)
    write(root / "previous-teaching.json", previous)
    edits = read(CORRECTIONS)
    results, failures = {}, {}
    for letter in ascii_uppercase:
        lesson = f"letter-{letter.lower()}"
        target = root / lesson
        try:
            disposition, margin = export(letter, previous[lesson], target, edits.get(letter))
            prepare(letter, target, disposition, previous[lesson], None)
        except (OSError, ValueError, RuntimeError) as error:
            failures[letter] = str(error)
            print(f"{letter}: keeping previous revision ({error})", flush=True)
            continue
        results[letter] = {"directory": target.relative_to(root.parent).as_posix(),
                           "disposition": disposition, "minimumMarginPixels": margin}
        print(f"{letter}: staged, {margin}px minimum edge clearance", flush=True)

    write(root / "report.json", {"letters": results, "fallbacks": failures})
    if results:
        install(root)
    active = read(manifest)
    tiles = []
    for letter in ascii_uppercase:
        meta = active[f"letter-{letter.lower()}"]
        asset = meta["asset"]
        folder = ASSETS / asset["path"] / asset["revision"]
        index = {"J": 49, "Z": 21}.get(letter, 1)
        image = QImage(str(folder / f"frame_{index:04d}.png"))
        label = letter + (" / QC hold" if meta["qcDisposition"] == "hold" else "")
        tiles.append((label, trim(image, 12)))
    sheet = board("Signroom alphabet", "Anatomical Hand V2 • Unreviewed lesson prototypes",
                  tiles, 6, width=1660, height=1510)
    if not sheet.save(str(root / "alphabet-contact-sheet.png")):
        raise OSError("Could not save the alphabet contact sheet.")
    elapsed = perf_counter()-started
    print(f"Installed {len(results)}/26 letters in {elapsed:.1f}s.", flush=True)
    return bool(failures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for exports and the rollback catalog")
    args = parser.parse_args()
    app = QGuiApplication([])
    raise SystemExit(rollout(args.output.resolve()))
