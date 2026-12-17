"""Author the B, S, O, R and J anatomical hand pilots without publishing them."""
import argparse
from dataclasses import replace
from pathlib import Path
import shutil
from string import ascii_lowercase
from time import perf_counter

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from .alphabet_batch import digest, read, write
from .alphabet_motion import checked_write, overlay_text, rgba
from .anatomical_hand import PALM_LOFT, PALM_V2_LOFT, hand_surfaces, surface_contact_checks
from .install_alphabet import ASSETS, prepare
from .quality import intersections
from .rig import LENGTHS, hand_joints, neutral
from .static_hand import isolated_bounds, isolated_image, load_static_arm

PILOTS = "BSORJ"


def composite(pixels, tone=239):
    colors, alpha = pixels[..., :3], pixels[..., 3:]/255.
    return (colors*alpha+tone*(1-alpha)).astype(np.uint8)


def read_png(path):
    image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if image is None or image.shape[2] != 4:
        raise ValueError(f"Expected a transparent hand frame at {path}.")
    return image


def to_pixels(image):
    return cv2.cvtColor(rgba(image), cv2.COLOR_RGBA2BGRA)


def bbox(alpha):
    box = cv2.boundingRect(np.ascontiguousarray(alpha))
    if box[2] == 0:
        raise ValueError("Empty silhouette.")
    return box


def image_metrics(pixels, original):
    alpha = pixels[..., 3]
    mask = (alpha > 32).astype(np.uint8)
    x, y, w, h = bbox(mask)
    n, _, boxes, _ = cv2.connectedComponentsWithStats(mask)
    sizes = sorted(boxes[1:n, cv2.CC_STAT_AREA], reverse=True)
    inverse = cv2.copyMakeBorder(1-mask, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=1)
    _, _, holes, _ = cv2.connectedComponentsWithStats(inverse)
    largest_hole = sorted(holes[1:, cv2.CC_STAT_AREA], reverse=True)[1:]
    return {"marginPixels": min(x, y, alpha.shape[1]-x-w, alpha.shape[0]-y-h),
            "largestDetachedComponentPixels": int(sizes[1]) if len(sizes) > 1 else 0,
            "largestEnclosedHolePixels": int(largest_hole[0]) if len(largest_hole) else 0,
            "silhouetteAreaRatio": float(mask.sum()/np.count_nonzero(original[..., 3] > 32)),
            "hasAntialiasing": bool(np.any((alpha > 0) & (alpha < 255)))}


def comparison(old, new, label, *, panel=400, tight=True, versions=("V1", "V2")):
    if tight:
        x, y, w, h = bbox(np.maximum(old[..., 3], new[..., 3]))
        pad = 16
        crop = np.s_[max(0, y-pad):y+h+pad, max(0, x-pad):x+w+pad]
        old, new = old[crop], new[crop]
    result = np.full((panel+52, panel*2, 3), 239, np.uint8)
    result[:52] = 248
    for index, (frame, version) in enumerate(zip((old, new), versions)):
        overlay_text(result[:, index*panel:(index+1)*panel], f"{label}  /  {version}", 32)
        height, width = frame.shape[:2]
        factor = panel/max(height, width)
        resized = cv2.resize(composite(frame), (round(width*factor), round(height*factor)), interpolation=cv2.INTER_AREA)
        height, width = resized.shape[:2]
        y, x = 52+(panel-height)//2, index*panel+(panel-width)//2
        result[y:y+height, x:x+width] = resized
    return result


def thumb_and_finger_quality(pose, side, wrist):
    arm = load_static_arm(pose)
    _, joints, digits = hand_surfaces(arm, side, wrist, v2=True)
    lengths = np.array(LENGTHS, dtype=float)
    lengths[0] *= arm.thumb_scale
    length_error = np.max(np.abs(np.linalg.norm(np.diff(joints, axis=1), axis=2)-lengths))
    if not np.isfinite(length_error) or length_error > 1.e-6:
        raise ValueError("Articulated centerlines changed length.")
    if not all(np.isfinite(digit.vertices).all() for digit in digits):
        raise ValueError("Non-finite anatomical vertices.")
    flags, close = surface_contact_checks(digits)
    previous, _ = surface_contact_checks(hand_surfaces(arm, side, wrist)[2])
    return {"boneLengthError": float(length_error), "classicRigFlags": list(intersections(arm, side, wrist)),
            "possibleSurfaceIntrusions": flags, "v1PossibleSurfaceIntrusions": previous, "nearContact": close}


def proof(arm, side, wrist, camera, size=768, style="anatomical"):
    image, _ = isolated_image(arm, side, size, wrist=wrist, extent=camera["extent"],
                              origin=np.asarray(camera["origin"]), style=style)
    return to_pixels(image), image


def connection_closeup(old, new, arm, side, wrist, camera, label):
    joints = np.asarray(hand_joints(arm, side, wrist))
    base = joints[4, 0]
    points = np.vstack((base, joints[3, 0], base+.30*(joints[4, 1]-base)))
    to_image = old.shape[0]/camera["extent"]
    xy = (points[:, :2]-np.asarray(camera["origin"]))*to_image
    padding = 12*to_image
    lo = np.maximum(np.floor(xy.min(axis=0)-padding).astype(int), 0)
    hi = np.minimum(np.ceil(xy.max(axis=0)+padding).astype(int), old.shape[1::-1])
    section = np.s_[lo[1]:hi[1], lo[0]:hi[0]]
    return comparison(old[section], new[section], label, panel=360, tight=False)


def portrait_views(root):
    sample = neutral().arms["right"]
    views, connections = [], []
    for name, tilt in (("palm", -12), ("dorsal", 155), ("side", 77)):
        orientation = Rotation.from_euler("y", tilt, degrees=True)*Rotation.from_euler("z", 180, degrees=True)
        arm = replace(sample, palm=orientation.as_quat().tolist())
        wrist = np.zeros(3)
        low, high = isolated_bounds(arm, "right", wrist)
        extent = max(max(high-low)+42., 205.)
        camera = {"extent": extent, "origin": (low+high-extent)/2}
        old, _ = proof(arm, "right", wrist, camera, size=1050, style="anatomical-v1")
        new, rendered = proof(arm, "right", wrist, camera, size=1050)
        if not rendered.save(str(root/f"anatomical-{name}.png")):
            raise OSError(f"Could not write {name} preview.")
        sheet = comparison(old, new, name.title(), panel=480)
        checked_write(root/f"{name}-comparison.png", sheet)
        views.append(sheet)
        if name in ("palm", "dorsal"):
            connections.append(connection_closeup(old, new, arm, "right", wrist, camera, name.title()))
    checked_write(root/"anatomical-views.png", np.vstack(views))
    return connections


def source_clip(letter, meta):
    asset = meta["asset"]
    folder = ASSETS/asset["path"]/asset["revision"]
    if letter in "JZ":
        pose_file = folder/"hand-motion.json"
        motion = read(pose_file)
        return folder, pose_file, motion["side"], motion["projection"], motion["frames"]
    pose_file = folder/"hand-pose.json"
    pose = read(pose_file)
    return folder, pose_file, pose["side"], pose, [pose]


def audit_letters(root, manifest):
    reports, frames, qc_comparisons = {}, [], []
    for letter in sorted(manifest):
        meta = manifest[letter]
        source, pose_file, side, camera, poses = source_clip(letter[-1].upper(), meta)
        # Sample the visible span. The geometry checks cover every saved
        # motion pose, including the frames between the visual checkpoints.
        indexes = {0} if len(poses) == 1 else {0, len(poses)//4, len(poses)//2, 3*len(poses)//4, len(poses)-1}
        geometry, checks, representative = [], [], None
        for i, pose in enumerate(poses):
            wrist = np.asarray(pose.get("wrist", [0., 0., 0.]))
            quality = thumb_and_finger_quality(pose, side, wrist)
            if quality["classicRigFlags"] or quality["v1PossibleSurfaceIntrusions"] or quality["possibleSurfaceIntrusions"]:
                geometry.append({"frame": i+1, **quality})
            if i in indexes:
                pixels, _ = proof(load_static_arm(pose), side, wrist, camera, 384)
                previous = read_png(source/f"frame_{i+1:04d}.png")
                previous = cv2.resize(previous, (384, 384), interpolation=cv2.INTER_AREA)
                metric = image_metrics(pixels, previous)
                checks.append({"frame": i+1, **metric, **quality})
                if i <= len(poses)//2:
                    representative = pixels
                if letter in ("letter-m", "letter-n"):
                    arm = load_static_arm(pose)
                    v1, _ = proof(arm, side, wrist, camera, 768, style="anatomical-v1")
                    v2, _ = proof(arm, side, wrist, camera, 768)
                    qc_comparisons.append(comparison(v1, v2, f"{letter[-1].upper()} (QC hold)"))
        tile = np.full((192, 192, 3), 242, np.uint8)
        tile[17:191, 9:183] = cv2.resize(composite(representative), (174, 174), interpolation=cv2.INTER_AREA)
        suffix = "  /  QC hold" if meta.get("qcDisposition") == "hold" else ""
        overlay_text(tile, letter[-1].upper()+suffix, 19)
        frames.append(tile)
        reports[letter] = {"asset": meta["asset"], "poseSha256": digest(pose_file), "geometryFrames": len(poses),
                           "checkedRenders": checks, "geometryReviewFrames": geometry}
        print(f"Checked {letter} ({len(poses)} poses)", flush=True)
    frames += [np.full_like(frames[0], 242)]*((-len(frames))%5)
    checked_write(root/"26-letter-compatibility.png", np.vstack([np.hstack(frames[i:i+5]) for i in range(0, len(frames), 5)]))
    checked_write(root/"M-N-QC-comparison.png", np.vstack(qc_comparisons))
    return reports


def pilot(root, letter, meta, baseline):
    started = perf_counter()
    source, pose_file, side, camera, poses = source_clip(letter, meta)
    stem = f"letter-{letter.lower()}"
    previous = baseline/"pilots"/stem
    old_animation = read(previous/"animation.json")
    if (digest(pose_file) != digest(previous/pose_file.name)
            or meta["frameCount"] != old_animation["frameCount"] or meta["fps"] != old_animation["fps"]):
        raise ValueError(f"{stem}: the V1 comparison must use the same pose data and playback clock.")
    target = root/"pilots"/stem
    target.mkdir(parents=True)
    shutil.copyfile(pose_file, target/pose_file.name)
    video = None
    if letter == "J":
        video = cv2.VideoWriter(str(target/"comparison.mp4"), cv2.VideoWriter_fourcc(*"mp4v"),
                                meta["fps"], (760, 432))
        if not video.isOpened():
            raise OSError("Could not create the J comparison video.")
    measures, comparison_sheet, lesson_sheet, detail, cache = [], None, None, None, {}
    try:
        for index in range(meta["frameCount"]):
            pose = poses[index] if len(poses) > 1 else poses[0]
            wrist = np.asarray(pose.get("wrist", [0., 0., 0.]))
            filename = f"frame_{index+1:04d}.png"
            old = read_png(previous/filename)
            # Clocks and source metadata can differ between two hold frames
            # while the rig pose and the view are identical.
            key = (*wrist, *pose["palm"], *np.asarray(pose["fingers"]).ravel(), pose.get("thumbScale", 1.))
            if key not in cache:
                start = perf_counter()
                pixels, image = proof(load_static_arm(pose), side, wrist, camera)
                elapsed = perf_counter()-start
                if not image.save(str(target/filename)):
                    raise OSError(f"Could not write {stem}/{filename}.")
                measures.append({"frame": index+1, "renderSeconds": elapsed,
                                 **image_metrics(pixels, old), **thumb_and_finger_quality(pose, side, wrist)})
                cache[key] = filename
            else:
                saved = target/cache[key]
                shutil.copyfile(saved, target/filename)
                pixels = read_png(saved)
            if index == (int(meta["fps"]*1.62) if letter == "J" else 0):
                comparison_sheet = comparison(old, pixels, letter)
                lesson_sheet = comparison(old, pixels, letter, panel=320, tight=False)
            if index == 0 and letter == "B":
                detail = connection_closeup(old, pixels, load_static_arm(pose), side, wrist, camera, "B")
            if video is not None:
                video.write(comparison(old, pixels, f"J {index/meta['fps']:.2f} s", panel=380, tight=False))
    finally:
        if video is not None:
            video.release()
    checked_write(root/f"{letter}-comparison.png", comparison_sheet)
    if any(p["marginPixels"] < 8 or p["largestDetachedComponentPixels"] > 16 for p in measures):
        raise ValueError(f"{stem} has a clipped or disconnected rendered surface.")
    metadata = {**meta, "reviewed": False, "reviewStatus": "pending-human-review",
                "asset": {"type": "frames", "path": stem, "fps": meta["fps"]}}
    write(target/"animation.json", metadata)
    hashes = {path.name: digest(path) for path in sorted(target.glob("frame_*.png"))}
    draft = {"frameSha256s": hashes} if letter == "J" else {"frameSha256": hashes["frame_0001.png"]}
    write(target/"draft.json", draft)
    correction = read(source/"correction.json") if (source/"correction.json").exists() else {}
    flags = any(row["possibleSurfaceIntrusions"] for row in measures)
    if flags or meta.get("qcDisposition") == "hold":
        correction["disposition"] = "hold"
    correction.setdefault("disposition", "candidate")
    correction.update(surfaceStyle="anatomical-v2", baselineRevision=meta["asset"]["revision"])
    write(target/"correction.json", correction)
    prepare(letter, target, correction["disposition"], {}, None)
    return comparison_sheet, lesson_sheet, detail, {
        "frameCount": meta["frameCount"], "durationSeconds": meta["durationSeconds"],
        "uniqueRenderedFrames": len(measures), "renderSeconds": sum(p["renderSeconds"] for p in measures),
        "totalSeconds": perf_counter()-started, "frames": measures,
        "disposition": correction["disposition"], "poseSha256": digest(pose_file),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--baseline", type=Path, default=Path("avatar-work/anatomical-hand"),
                        help="Original V1 pilot folder")
    args = parser.parse_args()
    root = args.output.resolve()
    if root.is_relative_to(ASSETS) or root.exists():
        parser.error("Choose a new pilot folder outside the installed teaching assets.")
    root.mkdir(parents=True)
    manifest_file = ASSETS/"teaching.json"
    manifest_hash = digest(manifest_file)
    manifest = {name: meta for name, meta in read(manifest_file).items() if name.startswith("letter-")}
    if set(manifest) != {f"letter-{letter}" for letter in ascii_lowercase}:
        parser.error("The compatibility pass requires the 26 installed alphabet entries.")
    started = perf_counter()
    connections = portrait_views(root)
    pilots, sheets, lesson_sheets = {}, [], []
    for letter in PILOTS:
        sheet, lesson, detail, pilots[letter] = pilot(root, letter, manifest[f"letter-{letter.lower()}"], args.baseline)
        sheets.append(sheet)
        lesson_sheets.append(lesson)
        if detail is not None:
            connections.append(detail)
        print(f"Rendered {letter} pilot", flush=True)
    checked_write(root/"pilot-contact-sheet.png", np.vstack(sheets))
    checked_write(root/"lesson-size-comparisons.png", np.vstack(lesson_sheets))
    checked_write(root/"finger-base-closeups.png", np.vstack(connections))
    compatibility = audit_letters(root, manifest)
    if digest(manifest_file) != manifest_hash:
        raise RuntimeError("The active teaching manifest changed during the checks.")
    ratios = PALM_V2_LOFT(51)[1:] / PALM_LOFT(51)[1:]
    write(root/"verification.json", {"seconds": perf_counter()-started, "pilots": pilots,
                                     "midPalmStationV2ToV1": dict(zip(("breadth", "palmarDepth", "dorsalDepth"), ratios.tolist())),
                                     "compatibility": compatibility, "catalogSha256": manifest_hash})


if __name__ == "__main__":
    main()
