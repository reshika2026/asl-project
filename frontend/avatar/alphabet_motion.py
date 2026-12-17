"""Generate source-timed, unreviewed J and Z hand-only lesson drafts."""
import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import cv2
import numpy as np
from PySide6.QtCore import QLockFile
from PySide6.QtGui import QImage
from scipy.spatial.transform import Rotation

from .alphabet_batch import digest, local_video, read, save_report, write
from .dynamic_hand import observations, reconstruct, track_video
from .rig import hand_joints
from .static_hand import ALPHABET_STYLE, isolated_image

SIZE = 768
MODE = "isolated-dynamic-hand"
REFERENCES = [
    "https://www.lifeprint.com/asl101/topics/signingnotes.htm",
    "https://www.handspeak.com/topic/408/",
    "https://www.cdc.gov/hearing-loss-children-guide/media/pdfs/fingerspelling.pdf",
]
PROFILES = {
    "J": {"clip": 3, "start": 14, "end": 24, "digit": 4, "landmark": 20, "name": "Little fingertip",
          "alternate": "ASL_dynamic/J/J_clip5.avi", "checkpoints": [14, 17, 19, 21, 22, 24],
          "protected": [19, 20, 21, 22, 23], "useIndependent": [],
          "selection": "Clip 3 resolves the hook across more visible positions and a smaller per-frame palm turn. "
                       "Frame 24 still shows the hook. Frame 25 begins the next repetition."},
    "Z": {"clip": 2, "start": 41, "end": 85, "digit": 1, "landmark": 8, "name": "Index fingertip",
          "alternate": "ASL_dynamic/Z/Z_clip8.avi", "checkpoints": [41, 51, 55, 56, 57, 66, 76, 85],
          "protected": [50, 51, 52, 55, 56, 57, 65, 66, 67], "useIndependent": [],
          "selection": "Frame 41 follows the previous pass. Frame 85 ends the bottom stroke before the next return. "
                       "Clip 2 shows the three strokes more clearly than the alternate."},
}


def rgba(image):
    pixels = image.convertToFormat(QImage.Format.Format_RGBA8888)
    return np.frombuffer(pixels.constBits(), np.uint8).reshape(pixels.height(), pixels.width(), 4).copy()


def overlay_text(image, value, y=23, color=(70, 48, 66)):
    cv2.putText(image, value, (12, y), cv2.FONT_HERSHEY_SIMPLEX, .55, color, 1, cv2.LINE_AA)


def checked_write(path, image):
    if not cv2.imwrite(str(path), image):
        raise OSError(f"Could not write {path.name}.")


def comparison_frame(source, render, source_origin, source_extent, index, elapsed):
    resolution = 420
    factor = resolution/source_extent
    transform = np.column_stack((np.eye(2)*factor, -source_origin*factor))
    crop = cv2.warpAffine(source, transform, (resolution, resolution), borderValue=(236, 231, 239))
    alpha = render[..., 3:]/255.
    composite = (render[..., :3][..., ::-1]*alpha + 239*(1-alpha)).astype(np.uint8)
    composite = cv2.resize(composite, (resolution, resolution), interpolation=cv2.INTER_AREA)
    labels = np.full((48, resolution*2, 3), 247, np.uint8)
    overlay_text(labels, f"Source   /   Frame {index}   /   {elapsed:.3f} s", 29)
    cv2.putText(labels, "Articulated hand   /   Pending ASL review", (resolution+12, 29),
                cv2.FONT_HERSHEY_SIMPLEX, .55, (70, 48, 66), 1, cv2.LINE_AA)
    return np.vstack((labels, np.hstack((crop, composite))))


def trajectories(target, profile, samples, source_origin, source_extent, final):
    values = np.array([[s["wristPixels"], s["detectedTipPixels"], s["renderedTipPixels"]] for s in samples])
    with (target / "trajectories.csv").open("w", newline="", encoding="utf-8") as file:
        table = csv.writer(file)
        table.writerow(["frame", "source_seconds", "wrist_x", "wrist_y", "detected_tip_x",
                        "detected_tip_y", "rig_tip_x", "rig_tip_y", "detection_pass"])
        for sample, items in zip(samples, values):
            table.writerow([sample["sourceFrame"], sample["sourceSeconds"],
                            *items.ravel(), sample["detectionPass"]])
    image = final.copy()
    width = image.shape[1]//2
    colors = ((29, 172, 255), (60, 222, 80), (210, 62, 144))
    points = np.rint((values-source_origin)*width/source_extent).astype(np.int32)
    for panel, channels in enumerate(((0, 1), (0, 2))):
        for channel in channels:
            coords = points[:, channel]+[panel*width, 48]
            cv2.polylines(image, [coords], False, colors[channel], 2, cv2.LINE_AA)
            for i, s in enumerate(samples):
                if s["sourceFrame"] in profile["checkpoints"]:
                    c = tuple(coords[i])
                    cv2.circle(image, c, 4, colors[channel], -1, cv2.LINE_AA)
                    if channel:
                        cv2.putText(image, str(s["sourceFrame"]), (c[0]+5, c[1]-5),
                                    0, .45, colors[channel], 1, cv2.LINE_AA)
    footer = np.full((38, image.shape[1], 3), 247, np.uint8)
    overlay_text(footer, f"Orange: shared wrist     Green: detected {profile['name'].lower()}     Purple: rig joint")
    checked_write(target / "trajectories.png", np.vstack((image, footer)))


def render_sequence(target, profile, track, chosen, fits, wrists, scale, origin, extent):
    video = cv2.VideoWriter(str(target / "comparison.mp4"), cv2.VideoWriter_fourcc(*"mp4v"),
                            track.fps, (840, 468))
    if not video.isOpened():
        raise OSError("Could not open the local comparison-video encoder.")
    samples, keys, motion = [], [], []
    base_time = track.times[chosen[0][0].frame]
    try:
        for i, ((obs, _), (arm, geometry, methods), wrist) in enumerate(zip(chosen, fits, wrists), 1):
            frame, _ = isolated_image(arm, obs.side, SIZE, wrist=wrist, origin=origin, extent=extent,
                                      style=ALPHABET_STYLE)
            pixels = rgba(frame)
            y, x = np.nonzero(pixels[..., 3])
            margin = int(min(x.min(), y.min(), SIZE-1-x.max(), SIZE-1-y.max()))
            if margin < 8 or not frame.save(str(target / f"frame_{i:04d}.png")):
                raise ValueError(f"Frame {obs.frame} failed transparent framing or PNG export.")
            elapsed = float(track.times[obs.frame]-base_time)
            joints = np.array(hand_joints(arm, obs.side, wrist))
            tip = joints[profile["digit"], -1, :2]*scale
            detected = obs.landmarks[profile["landmark"], :2]
            samples.append({"sourceFrame": obs.frame, "sourceSeconds": float(track.times[obs.frame]),
                            "timeSeconds": elapsed, **methods, "wristPixels": obs.landmarks[0, :2].tolist(),
                            "detectedTipPixels": detected.tolist(), "renderedTipPixels": tip.tolist(),
                            "tipErrorPixels": float(np.linalg.norm(detected-tip)),
                            "alphaMarginPixels": margin, **geometry})
            motion.append({"sourceFrame": obs.frame, "timeSeconds": elapsed,
                           "wrist": wrist.tolist(), "palm": arm.palm, "fingers": arm.fingers,
                           "thumbScale": arm.thumb_scale})
            comparison = comparison_frame(obs.image, pixels, origin*scale, extent*scale, obs.frame, elapsed)
            video.write(comparison)
            if obs.frame in profile["checkpoints"]:
                keys.append(cv2.resize(comparison, (560, 312), interpolation=cv2.INTER_AREA))
    finally:
        video.release()
    if len(keys) % 2:
        keys.append(np.full_like(keys[0], 247))
    checked_write(target / "keyframes.png", np.vstack([np.hstack(keys[i:i+2]) for i in range(0, len(keys), 2)]))
    trajectories(target, profile, samples, origin*scale, extent*scale, comparison)
    return samples, motion


def observation_json(obs):
    if obs is None:
        return None
    return {"imageLandmarksXYZ": obs.landmarks.tolist(), "worldLandmarksXYZ": obs.world.tolist(),
            "detectorLabel": obs.raw_label, "handednessScore": obs.score}


def motion_checks(letter, samples):
    by_frame = {s["sourceFrame"]: s for s in samples}
    if letter == "J":
        anchors = [17, 21, 22, 24]
        expected = [(-1, 1), (1, 0), (0, -1)]
    else:
        anchors = [41, 51, 66, 85]
        expected = [(-1, 0), (1, 1), (-1, 0)]
    source = np.array([by_frame[n]["detectedTipPixels"] for n in anchors])
    fitted = np.array([by_frame[n]["renderedTipPixels"] for n in anchors])
    displacement = np.diff(fitted, axis=0)
    direction = all(np.dot(delta, signs) > 0 and all(value*sign > 0 for value, sign in zip(delta, signs) if sign)
                    for delta, signs in zip(displacement, expected))
    return {"anchorSourceFrames": anchors, "sourceStrokePixelsXY": np.diff(source, axis=0).tolist(),
            "renderedStrokePixelsXY": displacement.tolist(), "directionsPreserved": direction}


def generate(archive, root, letter):
    started = perf_counter()
    profile = PROFILES[letter]
    lesson = f"letter-{letter.lower()}"
    output = root / lesson
    member = f"ASL_dynamic/{letter}/{letter}_clip{profile['clip']}.avi"
    with TemporaryDirectory(prefix=".motion-", dir=root) as temp:
        stage = Path(temp)
        video, source = local_video({"path": str(archive), "member": member}, root/"report.json", letter, stage)
        provenance = {**source, "source": "SignAlphaSet V3, DOI 10.17632/8fmvr9m98w.3",
                      "license": "CC BY 4.0, https://creativecommons.org/licenses/by/4.0/",
                      "credit": ("Bindu Garg, Manisha Kasar, Achyut Kashyap, Amber Vats, "
                                 "Gunjan Sharma and Aditya Hange, SignAlphaSet V3 (2025), Mendeley Data"),
                      "sha256": digest(video), "sourceFrameRange": [profile["start"], profile["end"]],
                      "adaptation": "Camera-aligned articulated hand reconstruction at source speed."}
        modules = ("alphabet_motion", "dynamic_hand", "static_hand", "extract", "hand_correction",
                   "rig", "quality", "render", "surface", "appearance")
        signature = {"profile": profile, "provenance": provenance,
                     "pipeline": {name: digest(Path(__file__).with_name(name+".py")) for name in modules}}
        if output.exists():
            draft = read(output/"draft.json")
            if draft.get("signature") != signature:
                raise ValueError(f"{letter} already has a different export. Choose a fresh revision folder.")
            hashes = draft["frameSha256s"]
            if (set(hashes) != {name.name for name in output.glob("frame_*.png")}
                    or any(digest(output/name) != value for name, value in hashes.items())):
                raise ValueError(f"{letter} cached frame bytes differ from their recorded hashes.")
            evidence = ("comparison.mp4", "keyframes.png", "trajectories.csv", "trajectories.png",
                        "hand-motion.json", "detected-landmarks.json", "correction.json", "animation.json")
            if not all((output/name).is_file() for name in evidence):
                raise ValueError(f"{letter} cached export is missing an evidence file.")
            return read(output / "motion-quality.json")
        target = stage / lesson
        target.mkdir()
        track = track_video(video, "right", False, profile["start"], profile["end"])
        chosen = observations(track, profile["start"], profile["end"], profile["useIndependent"])
        tracked = perf_counter()
        fits, wrists, scale, origin, extent = reconstruct(chosen, profile["digit"], profile["protected"])
        fitted = perf_counter()
        samples, motion = render_sequence(target, profile, track, chosen, fits, wrists, scale, origin, extent)
        rendered = perf_counter()
        contacts = {str(i): [f"Possible penetration: {pair}" for pair in s["possiblePenetrationRigUnits"]]
                    for i, s in enumerate(samples, 1) if s["possiblePenetrationRigUnits"]}
        tip_errors = [s["tipErrorPixels"] for s in samples]
        palms = Rotation.from_quat([m["palm"] for m in motion])
        turn = np.degrees((palms[:-1].inv()*palms[1:]).magnitude())
        checks = motion_checks(letter, samples)
        issues = []
        if contacts:
            issues.append("Possible digit penetration remains in the fitted sequence.")
        if not checks["directionsPreserved"] or max(tip_errors) > 18:
            issues.append("The drawing fingertip needs motion correction.")
        if turn.max() > 75:
            issues.append("A frame-to-frame palm turn needs further inspection.")
        disposition = "hold" if issues else "candidate"
        write(target/"animation.json", {
            "id": lesson, "mode": MODE, "fps": track.fps, "frameCount": len(samples),
            "durationSeconds": len(samples)/track.fps, "width": SIZE, "height": SIZE,
            "provenance": provenance, "reviewed": False, "reviewStatus": "pending-human-review",
            "asset": {"type": "frames", "path": lesson, "fps": track.fps},
            "transparentGapFrames": [], "geometryReviewFrames": contacts,
        })
        write(target/"hand-motion.json", {
            "version": 1, "side": "right", "mirroredSource": False, "source": provenance,
            "projection": {"origin": origin.tolist(), "extent": extent, "pixelsPerRigUnit": scale},
            "frames": motion,
        })
        write(target/"detected-landmarks.json", {
            str(i): {"sourceSeconds": float(track.times[i]), "video": observation_json(track.video[i]),
                     "independent": observation_json(track.still[i])} for i in track.video
        })
        write(target/"correction.json", {
            "disposition": disposition, "alternate": profile["alternate"], "issues": issues,
            "selection": profile["selection"], "checkpoints": profile["checkpoints"], "references": REFERENCES,
            "notes": ("Landmarks and handedness are model estimates in the source camera view. "
                      "Palm depth, occluded joints and contact are reconstructed. "
                      "The shared wrist path uses detector XY with no temporal interpolation."),
        })
        report = {
            "directory": f"{root.name}/{lesson}", "disposition": disposition, "source": provenance,
            "fps": track.fps, "timestampSource": track.clock,
            "frameCount": len(samples), "durationSeconds": len(samples)/track.fps,
            "streamAccepted": sum(s["detectionPass"] == "video" for s in samples),
            "independentlyRecoveredFrames": [s["sourceFrame"] for s in samples if s["detectionPass"] == "independent"],
            "medianTipErrorPixels": float(np.median(tip_errors)), "maxTipErrorPixels": float(max(tip_errors)),
            "palmRotationPathDegrees": float(turn.sum()), "maxPalmStepDegrees": float(turn.max()),
            "netPalmRotationDegrees": float(np.degrees((palms[0].inv()*palms[-1]).magnitude())),
            "minimumAlphaMarginPixels": min(s["alphaMarginPixels"] for s in samples),
            "geometryReviewFrames": contacts, "motionChecks": checks, "issues": issues,
            "seconds": {"tracking": tracked-started, "fit": fitted-tracked, "render": rendered-fitted},
            "frames": samples,
        }
        write(target/"motion-quality.json", report)
        write(target/"draft.json", {"signature": signature,
                                   "frameSha256s": {p.name: digest(p) for p in sorted(target.glob("frame_*.png"))}})
        target.rename(output)
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--letters", choices=("J", "Z", "JZ"), default="JZ")
    args = parser.parse_args()
    root = args.output.resolve()
    assets = Path(__file__).resolve().parents[1]/"assets"
    if root.is_relative_to(assets) or assets.is_relative_to(root):
        parser.error("Use a dedicated authoring directory outside the teaching assets.")
    root.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(root/".motion.lock"))
    if not lock.tryLock(0):
        parser.error("Another generation owns the output directory.")
    try:
        path = root/"report.json"
        batch = read(path) if path.exists() else {"version": 1, "letters": {}}
        for letter in args.letters:
            report = generate(args.archive.resolve(), root, letter)
            batch["letters"][letter] = {key: value for key, value in report.items() if key != "frames"}
            save_report(root, batch)
            print(f"{letter}: {report['frameCount']} frames", flush=True)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"Alphabet motion: {error}\n")
    finally:
        lock.unlock()


if __name__ == "__main__":
    main()
