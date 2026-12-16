"""Write self-contained numbered transparent frames and development metadata."""
import json
import math
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from .render import Renderer


def export(motion, output: Path, sign_id, *, size=768, fps=24, allow_gaps=False):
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
    invalid = [index for index in range(frame_count) if motion.sample(index / fps) is None]
    if invalid and not allow_gaps:
        raise ValueError(f"{len(invalid)} output frames lack reliable tracking. Correct the pose file or inspect an --allow-gaps preview.")
    meta = {
        "id": sign_id, "fps": fps, "frameCount": frame_count, "durationSeconds": frame_count / fps,
        "width": size, "height": size, "provenance": motion.provenance, "reviewed": False,
        "reviewStatus": "technical-non-asl" if motion.technical else "pending-human-review",
        "motionQualityWarnings": motion.warnings, "transparentGapFrames": [index + 1 for index in invalid],
        "asset": {"type": "frames", "path": output.name, "fps": fps},
    }
    renderer = Renderer()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".render-") as temporary:
        staging = Path(temporary) / "frames"
        staging.mkdir()
        for index in range(frame_count):
            image = renderer.image(motion.sample(index / fps), size)
            if not image.save(str(staging / f"frame_{index+1:04}.png")):
                raise OSError(f"Could not write animation frame {index+1}")
        (staging / "animation.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        staging.rename(output)
    return meta
