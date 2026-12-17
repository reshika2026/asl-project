"""Write self-contained numbered transparent frames and development metadata."""
import json
import math
import re
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import numpy as np

from .quality import pose_issues
from .render import Renderer
from .rig import ORIGIN, body_basis, hand_joints, pose_joints


def framing(poses):
    """Use one camera for the entire clip, including large arm gestures."""
    lower = np.array([0., 0.])
    upper = np.array([768., 768.])
    body_outline = np.array([[-145, -34, 0], [145, -34, 0], [-110, 362, 0], [110, 362, 0]])
    for pose in poses:
        if pose is None:
            continue
        basis = body_basis(pose)
        center = np.asarray(ORIGIN)+pose.shift
        head = (center + basis @ [0, -151, 24])[:2]
        lower = np.minimum(lower, head-[93, 129])
        upper = np.maximum(upper, head+[93, 104])
        body = (center + body_outline @ basis.T)[:, :2]
        lower = np.minimum(lower, body.min(axis=0)-12)
        upper = np.maximum(upper, body.max(axis=0)+12)
        for side, arm in pose.arms.items():
            arm_points = np.array(pose_joints(pose, side))
            fingers = np.vstack(hand_joints(arm, side, arm_points[-1]))
            lower = np.minimum(lower, np.minimum(arm_points[:, :2].min(axis=0)-42,
                                                 fingers[:, :2].min(axis=0)-24))
            upper = np.maximum(upper, np.maximum(arm_points[:, :2].max(axis=0)+42,
                                                 fingers[:, :2].max(axis=0)+24))
    # Preserve the original camera for poses within the canvas. Thresholds
    # above include the surface radius plus an antialiasing margin.
    extent = float(max(upper-lower))
    return (lower+upper-extent)/2, extent


def export(motion, output: Path, sign_id, *, size=768, fps=24, allow_gaps=False, progress=None):
    """Report stages and completed frames to an optional preview observer."""
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", sign_id):
        raise ValueError("Use a lowercase catalog ID such as letter-a or thank-you.")
    if not (8 <= fps <= 60 and 256 <= size <= 2048):
        raise ValueError("Select 8–60 FPS and a 256–2048 pixel square canvas.")
    if output.exists():
        raise ValueError("Choose a new output directory to avoid mixing old and new frames.")
    if not any(frame is not None for frame in motion.frames):
        raise ValueError("There are no complete poses to export.")
    frame_count = math.ceil(motion.times[-1] * fps - 1e-8) + 1
    if frame_count >= 10000:
        raise ValueError("Split this clip into segments shorter than 10,000 output frames.")
    if progress:
        progress("Preparing poses", 0, frame_count)
    poses = []
    for index in range(frame_count):
        poses.append(motion.sample(index / fps))
        if progress:
            progress("Preparing poses", index+1, frame_count)
    invalid = [index for index, pose in enumerate(poses) if pose is None]
    if invalid and not allow_gaps:
        raise ValueError(f"{len(invalid)} output frames lack reliable tracking. Correct the pose file or inspect an --allow-gaps preview.")
    origin, extent = framing(poses)
    geometry = {}
    for index, pose in enumerate(poses):
        if pose is not None and (issues := list(pose_issues(pose))):
            geometry[str(index+1)] = issues
        if progress:
            progress("Checking pose geometry", index+1, frame_count)
    meta = {
        "id": sign_id, "fps": fps, "frameCount": frame_count, "durationSeconds": frame_count / fps,
        "width": size, "height": size, "provenance": motion.provenance, "reviewed": False,
        "reviewStatus": "technical-non-asl" if motion.technical else "pending-human-review",
        "motionQualityWarnings": motion.warnings, "transparentGapFrames": [index + 1 for index in invalid],
        "geometryReviewFrames": geometry,
        "inspectionMotion": "poses.json",
        "camera": {"origin": origin.tolist(), "extent": extent},
        "asset": {"type": "frames", "path": output.name, "fps": fps},
    }
    renderer = Renderer()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".render-") as temporary:
        staging = Path(temporary) / "frames"
        staging.mkdir()
        if progress:
            progress("Rendering preview", 0, frame_count)
        previous = None
        for index, pose in enumerate(poses):
            path = staging / f"frame_{index+1:04}.png"
            if index and pose is poses[index-1]:
                copyfile(previous, path)
            else:
                image = renderer.image(pose, size, origin=origin, extent=extent)
                if not image.save(str(path)):
                    raise OSError(f"Could not write animation frame {index+1}")
            previous = path
            if progress:
                progress("Rendering preview", index+1, frame_count, path if index == 0 else None)
        motion.save(staging / "poses.json")
        (staging / "animation.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        staging.rename(output)
    return meta
