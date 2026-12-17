"""Render a paced J lesson from the existing source-speed hand motion."""
import argparse
import csv
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from time import perf_counter

import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.spatial.transform import Rotation, RotationSpline

from .alphabet_batch import digest, read, write
from .alphabet_motion import SIZE, checked_write, overlay_text, rgba
from .hand_correction import correct_hand, correction_checks
from .rig import hand_joints
from .static_hand import ALPHABET_STYLE, isolated_image, load_static_arm

FPS = 30
START_HOLD = .75
MOVEMENT = 1.25
END_HOLD = .75
SOURCE_RANGE = (17, 24)


def little_tip(arm, wrist):
    return hand_joints(arm, "right", wrist)[4][-1]


def refine_interpolated_pose(pose, goal):
    """Keep the pinky near the projected path and allow light thumb contact."""
    arm = load_static_arm(pose)
    wrist = np.asarray(pose["wrist"])
    target = np.vstack((np.zeros(3), np.vstack(hand_joints(arm, "right", np.zeros(3)))))
    target[20, :2] = goal[:2]-wrist[:2]
    guide = {"digits": {"thumb": {"imageWeight": .85},
                        "little": {"imageWeight": .85, "tipWeight": 3.,
                                   "angleBounds": ((-28, -22, -8, -8), (28, 38, 28, 24))}}}
    revised = correct_hand(arm, "right", target, 1., guide)
    # Ease the correction to zero at the holds so these poses match the
    # reviewed source-speed endpoints exactly.
    amount = min(1., (pose["timeSeconds"]-START_HOLD)*FPS/2,
                 (START_HOLD+MOVEMENT-pose["timeSeconds"])*FPS/2)
    fingers = (1-amount)*np.asarray(arm.fingers)+amount*np.asarray(revised.fingers)
    fingers /= np.linalg.norm(fingers, axis=2, keepdims=True)
    pose["fingers"] = fingers.tolist()


def samples(motion):
    """Keep the motion anchors in order and ease into and out of the holds."""
    frames = [pose for pose in motion["frames"] if SOURCE_RANGE[0] <= pose["sourceFrame"] <= SOURCE_RANGE[1]]
    if [p["sourceFrame"] for p in frames] != list(range(SOURCE_RANGE[0], SOURCE_RANGE[1]+1)):
        raise ValueError("Expected the complete fitted J sweep and hook.")
    wrists = np.array([frame["wrist"] for frame in frames])
    arms = [load_static_arm(frame) for frame in frames]
    original = np.array([little_tip(arm, wrist) for arm, wrist in zip(arms, wrists)])
    length = np.r_[0., np.cumsum(np.linalg.norm(np.diff(original[:, :2], axis=0), axis=1))]
    elapsed = np.array([frame["timeSeconds"] for frame in frames])
    time = (elapsed-elapsed[0])/(elapsed[-1]-elapsed[0])
    # Blend source timing and traveled distance so the short, fast part of
    # the hook gets enough display frames without becoming constant-speed.
    knots = .45*time + .55*length/length[-1]
    translations = PchipInterpolator(knots, wrists)
    directions = PchipInterpolator(knots, [a.fingers for a in arms], axis=0)
    rotations = Rotation.from_quat([a.palm for a in arms])
    # The obscured frame 23 has a brief fitted roll away from its neighbors.
    # Keep the source turn and reduce only this short-lived excursion.
    index = next(i for i, pose in enumerate(frames) if pose["sourceFrame"] == 23)
    left, middle, right = rotations[index-1:index+2]
    fraction = (knots[index]-knots[index-1])/(knots[index+1]-knots[index-1])
    neighbor = left * Rotation.from_rotvec((left.inv()*right).as_rotvec()*fraction)
    rotations[index] = middle * Rotation.from_rotvec((middle.inv()*neighbor).as_rotvec()*.27)
    palms = RotationSpline(knots, rotations)
    source_time = PchipInterpolator(knots, elapsed)
    reference_path = PchipInterpolator(knots, original, axis=0)
    thumb_scales = {arm.thumb_scale for arm in arms}
    if motion["side"] != "right" or len(thumb_scales) != 1:
        raise ValueError("Expected one right hand with fixed proportions.")
    thumb_scale = thumb_scales.pop()
    # Round the clip to a whole frame. Start and end phase boundaries
    # retain their requested times even when they fall between frames.
    count = int(FPS*(START_HOLD+MOVEMENT+END_HOLD)+.5)
    for i in range(count):
        t = i/FPS
        s = np.clip((t-START_HOLD)/MOVEMENT, 0., 1.)
        u = float(s*s*(3-2*s))
        pose_fingers = directions(u)
        pose_fingers /= np.linalg.norm(pose_fingers, axis=2, keepdims=True)
        pose = {"timeSeconds": t, "sourceMotionTimeSeconds": float(source_time(u)),
                "phase": "start" if s == 0. else "end" if s == 1. else "movement",
                "wrist": translations(u).tolist(), "palm": palms(u).as_quat().tolist(),
                "fingers": pose_fingers.tolist(), "thumbScale": thumb_scale}
        goal = reference_path(u)
        if pose["phase"] == "movement":
            refine_interpolated_pose(pose, goal)
        yield pose, goal


def preview_panel(pixels):
    alpha = pixels[..., 3:]/255.
    composite = (pixels[..., :3][..., ::-1]*alpha + 239*(1-alpha)).astype(np.uint8)
    return cv2.resize(composite, (420, 420), interpolation=cv2.INTER_AREA)


def load_previous(path):
    image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if image is None or image.shape != (SIZE, SIZE, 4):
        raise ValueError(f"Invalid source-speed render {path.name}.")
    return preview_panel(cv2.cvtColor(image, cv2.COLOR_BGRA2RGBA))


def comparison(old, new, pose, previous_finished):
    header = np.full((48, 840, 3), 247, np.uint8)
    overlay_text(header, "Previous J  /  Final pose held" if previous_finished
                 else "Previous J  /  Original source speed", 29)
    overlay_text(header[:, 420:], f"Teaching J  /  {pose['phase'].title()}  /  {pose['timeSeconds']:.2f} s", 29)
    return np.vstack((header, np.hstack((old, new))))


def render(source, target, motion, poses):
    old = [load_previous(path) for path in sorted(source.glob("frame_*.png"))]
    projection = motion["projection"]
    origin, extent = np.array(projection["origin"]), projection["extent"]
    video = cv2.VideoWriter(str(target/"old-vs-new.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (840, 468))
    if not video.isOpened():
        raise OSError("Could not create the comparison video.")
    report, sheets, last = [], [], {}
    added = {"start": False, "end": False}
    try:
        for i, (pose, desired_tip) in enumerate(poses):
            arm = load_static_arm(pose)
            wrist = pose["wrist"]
            name = target/f"frame_{i+1:04d}.png"
            if pose["phase"] not in last:
                frame, _ = isolated_image(arm, motion["side"], SIZE, wrist=wrist, origin=origin,
                                          extent=extent, style=ALPHABET_STYLE)
                pixels = rgba(frame)
                y, x = np.nonzero(pixels[..., 3])
                margin = int(min(x.min(), y.min(), SIZE-1-x.max(), SIZE-1-y.max()))
                if margin < 8 or not frame.save(str(name)):
                    raise ValueError(f"Frame {i+1} failed transparent framing.")
                panel = preview_panel(pixels)
                if pose["phase"] != "movement":
                    last[pose["phase"]] = (name, margin, panel)
            else:
                first, margin, panel = last[pose["phase"]]
                shutil.copyfile(first, name)
            geometry = correction_checks(arm, motion["side"], {})
            tip = little_tip(arm, wrist)
            report.append({"frame": i+1, "timeSeconds": pose["timeSeconds"], "phase": pose["phase"],
                           "littleTip": tip.tolist(), "referenceTip": desired_tip.tolist(), "wrist": wrist,
                           "alphaMarginPixels": margin, **geometry})
            compared = comparison(old[min(i, len(old)-1)], panel, pose, i >= len(old))
            video.write(compared)
            if (pose["phase"] != "movement" and not added[pose["phase"]]) or i in (30, 39, 47, 54):
                sheets.append(cv2.resize(compared, (560, 312), interpolation=cv2.INTER_AREA))
                if pose["phase"] in added:
                    added[pose["phase"]] = True
    finally:
        video.release()
    checked_write(target/"keyframes.png", np.vstack([np.hstack(sheets[i:i+2]) for i in range(0, len(sheets), 2)]))
    return report


def generate(source, output):
    started = perf_counter()
    meta = read(source/"animation.json")
    if meta["id"] != "letter-j" or meta["reviewStatus"] != "pending-human-review" or meta["fps"] != FPS:
        raise ValueError("Expected the original unreviewed 30 FPS J export.")
    frame_hashes = read(source/"draft.json")["frameSha256s"]
    if frame_hashes != {path.name: digest(path) for path in sorted(source.glob("frame_*.png"))}:
        raise ValueError("Original source-speed PNGs differ from the authoring record.")
    motion = read(source/"hand-motion.json")
    poses = list(samples(motion))
    provenance = {**meta["provenance"], "adaptation": "Beginner pacing with interpolated source-fitted poses.",
                  "teachingSourceFrameRange": list(SOURCE_RANGE)}
    if output.exists():
        raise ValueError("Choose a fresh J teaching revision folder.")
    with TemporaryDirectory(prefix=".teaching-j-", dir=output.parent) as stage:
        target = Path(stage)/output.name
        target.mkdir()
        rendered = render(source, target, motion, poses)
        flags = {str(p["frame"]): [f"Possible penetration: {pair}" for pair in p["possiblePenetrationRigUnits"]]
                 for p in rendered if p["possiblePenetrationRigUnits"]}
        positions = np.array([p["littleTip"][:2] for p in rendered])
        expected = np.array([p["referenceTip"][:2] for p in rendered])
        delta = np.linalg.norm(positions-expected, axis=1)*motion["projection"]["pixelsPerRigUnit"]
        rotations = Rotation.from_quat([p["palm"] for p, _ in poses])
        angular_step = np.degrees((rotations[:-1].inv()*rotations[1:]).magnitude())
        with (target/"trajectories.csv").open("w", newline="", encoding="utf-8") as file:
            table = csv.writer(file)
            table.writerow(["frame", "time_seconds", "phase", "wrist_x", "wrist_y",
                            "little_tip_x", "little_tip_y", "source_fit_tip_x", "source_fit_tip_y"])
            table.writerows([p["frame"], p["timeSeconds"], p["phase"], *p["wrist"][:2], *actual, *normal]
                            for p, actual, normal in zip(rendered, positions, expected))
        hashes = {path.name: digest(path) for path in sorted(target.glob("frame_*.png"))}
        write(target/"draft.json", {"frameSha256s": hashes})
        meta.update(frameCount=len(rendered), durationSeconds=len(rendered)/FPS,
                    provenance=provenance, geometryReviewFrames=flags)
        write(target/"animation.json", meta)
        write(target/"hand-motion.json", {**motion, "source": provenance, "frames": [p for p, _ in poses]})
        write(target/"correction.json", {
            "disposition": "hold" if flags else "candidate", "sourceMotionSha256": digest(source/"hand-motion.json"),
            "phaseSeconds": {"start": START_HOLD, "movement": MOVEMENT, "end": END_HOLD},
            "notes": ("Frame 17 captures the raised little finger just before the sweep. "
                      "Frame 24 ends the hook before the next repetition. "
                      "Frame 23's fitted roll was damped to reduce an isolated depth excursion. "
                      "Intermediate joints are interpolated estimates from the source-speed fit, "
                      "with projected little-finger and thumb-clearance constraints."),
        })
        write(target/"motion-quality.json", {
            "durationSeconds": len(rendered)/FPS, "frameCount": len(rendered), "fps": FPS,
            "source": provenance, "geometryReviewFrames": flags,
            "minimumAlphaMarginPixels": min(p["alphaMarginPixels"] for p in rendered),
            "peakPalmStepDegrees": float(angular_step.max()),
            "medianPathDifferenceSourcePixels": float(np.median(delta)),
            "peakPathDifferenceSourcePixels": float(delta.max()),
            "processingSeconds": perf_counter()-started, "frames": rendered,
        })
        target.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    assets = Path(__file__).resolve().parents[1]/"assets"
    if output.is_relative_to(assets):
        parser.error("Render to an authoring directory before installing the lesson.")
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        generate(args.source.resolve(), output)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"J lesson: {error}\n")


if __name__ == "__main__":
    main()
