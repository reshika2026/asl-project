"""Version static alphabet corrections from the original fitted drafts."""
import argparse
import csv
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from time import perf_counter

import cv2
import numpy as np
from PySide6.QtCore import QLockFile, QPointF
from PySide6.QtGui import QGuiApplication, QImage, QPainter

from .alphabet_batch import (PARAMETERS, STATIC_LETTERS, completed, digest, local_video,
                             read, write, write_static_export)
from .hand_correction import correct_hand, correction_checks
from .inspection import board
from .rig import hand_joints
from .static_hand import ALPHABET_STYLE, EXTENT, Observation, fit_diagnostics, isolated_canvas, load_static_arm

GUIDES = Path(__file__).with_name("static_alphabet_guides.json")


def read_source(archive, letter, signature, frame, stage):
    video, _ = local_video({"path": str(archive), "member": signature["member"]},
                           GUIDES, letter, stage)
    if digest(video) != signature["sha256"]:
        raise ValueError(f"{letter} source bytes differ from the original fit.")
    cap = cv2.VideoCapture(str(video), cv2.CAP_FFMPEG)
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame)
        ok, image = cap.read()
        if not ok or int(cap.get(cv2.CAP_PROP_POS_FRAMES)) != frame+1:
            raise ValueError(f"{letter} source frame {frame} could not be read.")
        return cv2.flip(image, 1) if signature["mirrored"] else image
    finally:
        cap.release()


def visibility(canvas, arm, side, origin):
    thumb = hand_joints(arm, side, np.zeros(3))[0][-1, :2]
    center = (thumb-origin)*canvas.scale
    radius = 7*canvas.scale
    x, y = np.meshgrid(np.arange(canvas.size), np.arange(canvas.size), sparse=True)
    distal = ((x-center[0])**2+(y-center[1])**2) < radius**2
    thumb_part = 3+5*(side == "left")
    thumb_area = np.count_nonzero(canvas.skin_parts[distal] == thumb_part)/canvas.scale**2
    mask = np.ascontiguousarray(canvas.pixels[:, :, 3])
    contours, hierarchy = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    holes = [cv2.contourArea(contour)/canvas.scale**2 for contour, info in zip(contours, hierarchy[0])
             if info[3] != -1] if hierarchy is not None else []
    return {"visibleThumbTipArea": round(thumb_area, 2),
            "largestEnclosedSilhouetteHoleArea": round(max(holes, default=0.), 2),
            "areaUnits": "square rig units"}


def before_after(baseline, old_origin, corrected, origin, letter):
    size = corrected.width()
    previous = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    previous.fill(0)
    painter = QPainter(previous)
    painter.drawImage(QPointF(*((np.asarray(old_origin)-origin)*size/EXTENT)),
                      QImage(str(baseline / "frame_0001.png")))
    painter.end()
    return board(f"{letter}  /  Static handshape correction", "Matched wrist anchor and rig scale · pending human review",
                 [("Automatic fit", previous), ("Reference-guided pose", corrected)], 2,
                 width=1240, height=800)


def revise(letter, entry, archive, root, baseline, references, pipeline):
    old = completed(baseline)
    source_pose = baseline / "hand-pose.json"
    pose = read(source_pose)
    signature = old["signature"]
    if entry["source"] != {"member": signature["member"], "frame": pose["sourceFrame"],
                            "side": pose["side"], "baselineFrameSha256": old["frameSha256"]}:
        raise ValueError(f"{letter} baseline differs from the authored guide.")
    guide = entry["guide"]
    signature = {**signature, "correction": {"guide": entry, "pipeline": pipeline,
                                            "automaticPoseSha256": digest(source_pose)}}
    output = root / baseline.name
    if output.exists():
        info = completed(output)
        if info["signature"] != signature:
            raise ValueError(f"{letter} already has a different revision. Choose a fresh output folder.")
        return info, read(output / "correction.json"), True

    started = perf_counter()
    with TemporaryDirectory(prefix=".revision-", dir=root) as work:
        stage = Path(work)
        frame = pose["sourceFrame"]
        image = read_source(archive, letter, signature, frame, stage)
        obs = Observation(frame, image, np.asarray(pose["sourceLandmarksXYZ"]),
                          np.asarray(pose["sourceWorldLandmarksXYZ"]), pose["side"],
                          pose["detectorLabel"], old["sampling"]["handednessScores"][1])
        automatic = load_static_arm(pose)
        scale = pose["scalePixelsPerRigUnit"]
        sampled = perf_counter()
        arm = correct_hand(automatic, obs.side, obs.landmarks, scale, guide)
        geometry = fit_diagnostics(arm, obs, scale, old["fit"]["imageWorldPalmNormalAgreement"])
        before_checks = correction_checks(automatic, obs.side, guide)
        checks = correction_checks(arm, obs.side, guide)
        fitting = perf_counter()

        target = stage / output.name
        target.mkdir()
        size = PARAMETERS["size"]
        canvas, origin = isolated_canvas(arm, obs.side, size, style=ALPHABET_STYLE)
        checks["projection"] = visibility(canvas, arm, obs.side, origin)
        # Evaluate visibility at the stored baseline pose, even when the old
        # PNG was produced by a previous pipeline version.
        original_canvas, old_origin = isolated_canvas(automatic, obs.side, size, style=ALPHABET_STYLE)
        before_checks["projection"] = visibility(original_canvas, automatic, obs.side, old_origin)
        flags = list(dict.fromkeys(geometry["flags"]+[
            f"Possible digit penetration: {pair}" for pair in checks["possiblePenetrationRigUnits"]
        ]))
        geometry["flags"] = flags
        hand = canvas.image(size)
        write_static_export(target, letter, obs, arm, scale, signature, flags, hand=hand, origin=origin)
        if not before_after(baseline, pose["origin"], hand, origin, letter).save(str(target / "before-after.png")):
            raise OSError(f"{letter} before-and-after board could not be saved.")
        shutil.copyfile(source_pose, target / "automatic-hand-pose.json")
        write(target / "detected-landmarks.json", {
            "archive": signature["archive"], "member": signature["member"], "sourceSha256": signature["sha256"],
            "frame": frame, "side": obs.side, "sourceFrameWasMirrored": signature["mirrored"],
            "detectorLabel": obs.raw_label, "landmarksXYZ": obs.landmarks.tolist(),
            "worldLandmarksXYZ": obs.world.tolist(),
        })
        correction = {
            **entry, "educationReferences": references, "reviewStatus": "pending-human-review",
            "interpretation": ("Palm-local targets, thumb proportions and hidden depths are reference-guided "
                               "estimates. Contacts and penetration checks use sampled elliptical pad proxies."),
            "originalFolder": "../" + baseline.relative_to(root.parent).as_posix(),
            "before": before_checks, "after": checks,
        }
        if checks["possiblePenetrationRigUnits"]:
            correction["disposition"] = "hold"
            correction["finding"] += " The digit clearance check still flags possible penetration."
        write(target / "correction.json", correction)
        info = {"status": "pending-human-review", "signature": signature, "sampling": old["sampling"],
                "fit": geometry, "frameSha256": digest(target / "frame_0001.png"),
                "seconds": {"readSource": sampled-started, "fit": fitting-sampled,
                            "renderAndWrite": perf_counter()-fitting}}
        write(target / "draft.json", info)
        target.rename(output)
    return info, correction, False


def generate(archive, baseline_root, root):
    if root.parent != baseline_root or root.name in ("review", "qc-hold"):
        raise ValueError("Use a new revision folder directly inside the static-alphabet workspace.")
    if root.is_relative_to(Path(__file__).resolve().parents[1] / "assets"):
        raise ValueError("Keep static drafts outside the teaching assets.")
    root.mkdir(exist_ok=True)
    lock = QLockFile(str(root / ".corrections.lock"))
    if not lock.tryLock(0):
        raise ValueError("Another process owns this revision folder.")
    started = perf_counter()
    try:
        catalog = read(GUIDES)
        pipeline = {module: digest(GUIDES.with_name(module+".py")) for module in
                    ("alphabet_batch", "alphabet_corrections", "hand_correction", "static_hand",
                     "rig", "render", "quality", "appearance", "surface", "anatomical_hand", "inspection")}
        with (baseline_root / "review/alphabet-quality.csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = sorted(csv.DictReader(stream), key=lambda row: row["letter"])
        if sorted(row["letter"] for row in rows) != sorted(STATIC_LETTERS):
            raise ValueError("The baseline report must contain all 24 static letters once.")
        results = {}
        for row in rows:
            letter = row["letter"]
            baseline = baseline_root / row["output_folder"]
            row.update(correction_status="preserved", root_cause="", alternate_source_frames="",
                       correction_metadata="", before_after="", geometry_possible_penetration="")
            entry = catalog["letters"].get(letter)
            if entry:
                row.update(root_cause=entry["cause"], qc_observation=entry["finding"],
                           alternate_source_frames=" | ".join(f'{alt["member"]}#{alt["frame"]}'
                                                              for alt in entry["alternates"]))
            if not entry or entry["disposition"] == "preserved":
                completed(baseline)
                results[letter] = {"directory": row["output_folder"], "disposition": "preserved"}
                continue
            info, correction, cached = revise(letter, entry, archive, root, baseline, catalog["references"], pipeline)
            folder = root / baseline.name
            relative = folder.relative_to(baseline_root).as_posix()
            result = info["fit"]
            hold = correction["disposition"] == "hold"
            row.update(qc_disposition="hold" if hold else "corrected draft",
                       qc_observation=correction["finding"],
                       correction_status="candidate on hold" if hold else "corrected candidate",
                       mean_2d_joint_fit_error_px=round(result["meanJointErrorPixels"], 2),
                       max_2d_joint_fit_error_px=round(result["maxJointErrorPixels"], 2),
                       mean_2d_joint_fit_error_palm_lengths=round(result["meanJointErrorPalmLengths"], 4),
                       palm_normal_toward_camera=round(result["palmNormalTowardCamera"], 4),
                       fit_flags=" | ".join(result["flags"]), sample_s=round(info["seconds"]["readSource"], 4),
                       fit_s=round(info["seconds"]["fit"], 4),
                       render_and_write_s=round(info["seconds"]["renderAndWrite"], 4),
                       export_bytes=sum(p.stat().st_size for p in folder.iterdir() if p.is_file()),
                       output_folder=relative, correction_metadata=f"{relative}/correction.json",
                       before_after=f"{relative}/before-after.png",
                       geometry_possible_penetration=" | ".join(correction["after"]["possiblePenetrationRigUnits"]))
            results[letter] = {"directory": relative, "disposition": correction["disposition"],
                               "cached": cached, "seconds": info["seconds"]}
            print(f'{letter} {row["correction_status"]}', flush=True)
        with (root / ".quality.tmp").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        (root / ".quality.tmp").replace(root / "alphabet-quality.csv")
        write(root / ".report.tmp", {"version": catalog["version"], "seconds": perf_counter()-started,
                                     "reviewStatus": "pending-human-review", "letters": results})
        (root / ".report.tmp").replace(root / "report.json")
    finally:
        lock.unlock()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    app = QGuiApplication([])
    try:
        generate(args.archive.resolve(), args.baseline.resolve(), args.output.resolve())
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"Alphabet corrections: {error}\n")


if __name__ == "__main__":
    main()
