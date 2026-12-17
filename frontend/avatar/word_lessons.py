"""Build and install source-guided prototypes for the five one-handed lessons."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np
from PySide6.QtGui import QGuiApplication

from .alphabet_batch import digest, read, write
from .export import export
from .hand_correction import thumb_chain
from .install_alphabet import ASSETS, frame_check, install_revisions
from .motion import Motion, coordinates, retarget
from .rig import FOREARM, UPPER, ORIGIN, blend_direction, body_basis, digit_angles, hand_joints, mix, pose_joints, unit

SOURCES = {
    "hello": ("HELLO_clip4", 30, 57),
    "yes": ("YES_clip3", 65, 105),
    "thank-you": ("THANKYOU_clip9", 33, 51),
    "sorry": ("SORRY_clip3", 30, 59),
    "no": ("NO_clip5", 68, 96),
}
FPS = 30
LEAD, TAIL = 9, 12
QC_WARNINGS = {
    "hello": "Temple spacing and palm orientation await qualified review.",
    "yes": "The fist orientation and wrist rhythm await qualified review.",
    "thank-you": "The near-chin position and forward depth were reconstructed and await qualified review.",
    "sorry": "The fist path was fitted to the chest plane. Contact depth awaits qualified review.",
    "no": "The finger-to-thumb closures were reconstructed and await qualified review.",
}


def alphabet_fingers(letter):
    asset = read(ASSETS / "teaching.json")[f"letter-{letter}"]["asset"]
    return read(ASSETS / asset["path"] / asset["revision"] / "hand-pose.json")["fingers"]


def place_wrist(pose, target, elbow_hint):
    """Fit the visible elbow plane to the existing fixed-length arm."""
    shoulder = pose_joints(pose, "right")[0]
    length = np.linalg.norm(target-shoulder)
    axis = unit(target-shoulder)
    distance = np.clip(length, 68., UPPER+FOREARM-3.)
    along = (UPPER**2-FOREARM**2+distance**2)/(2*distance)
    hint = elbow_hint-shoulder
    bend = unit(hint-axis*np.dot(hint, axis))
    elbow = shoulder+axis*along+bend*np.sqrt(UPPER**2-along**2)
    wrist = shoulder+axis*distance
    arm = pose.arms["right"]
    arm.upper = unit(elbow-shoulder).tolist()
    arm.lower = unit(wrist-elbow).tolist()


def xy_tracks(path, count):
    with np.load(path, allow_pickle=False) as data:
        meta = json.loads(str(data["metadata"]))
        wh = meta["width"], meta["height"]
        body = np.array([coordinates(frame, *wh) for frame in data["pose"][3:3+count]])
        hand = np.array([coordinates(frame, *wh) for frame in data["right"][3:3+count]])
    center = body[:, [11, 12], :2].mean(axis=1)
    scale = 216 / np.median(np.linalg.norm(body[:, 11, :2]-body[:, 12, :2], axis=1))
    return (hand[:, 0, :2]-center)*scale, (body[:, 14, :2]-center)*scale, hand


def smooth(values):
    return np.vstack((values[0], .2*values[:-2]+.6*values[1:-1]+.2*values[2:], values[-1]))


def chest_clearance(pose, wrist, depth):
    """Move the signing hand forward when its pads would enter the shirt plane."""
    torso = body_basis(pose)
    digits = np.vstack(hand_joints(pose.arms["right"], "right", [*wrist, depth])) @ torso
    over_shirt = (np.abs(digits[:, 0]) < 135) & (digits[:, 1] > 0)
    if not np.any(over_shirt):
        return depth
    return depth + max(0., 37-digits[over_shirt, 2].min())/torso[2, 2]


def word_poses(lesson, motion, capture):
    frames = deepcopy(motion.frames)
    wrists, elbows, landmarks = xy_tracks(capture, len(frames))
    raw = list(frames)
    for index in range(1, len(frames)-1):
        frames[index] = mix(raw[index], mix(raw[index-1], raw[index+1], .5), .24)
        frames[index].face = raw[index].face
    fist = alphabet_fingers("s" if lesson == "yes" else "a")
    if lesson == "yes":
        # Keep the established S fold and clear the thumb pad at standard rig length.
        fist[0] = thumb_chain(np.array([-24.91, 45.932, 32.933, 43.878, 81.212, 18.02])).tolist()
    flat = [digit_angles(0, 13, (23, 18, 6)), *[digit_angles(d, s, (5, 5, 3))
                                                for d, s in enumerate((-3, 0, 2, 4), 1)]]
    if lesson == "no":
        open_hand = [digit_angles(0, 1, (20, 15, 10)), digit_angles(1, 0, (4, 6, 2)),
                     digit_angles(2, 0, (4, 6, 2)), *fist[3:]]
        closed_hand = [thumb_chain(np.array([-20.469, 38.112, 24.981, 53.53, 63.954, 29.347])).tolist(),
                       digit_angles(1, -9.592, (54.104, 76.414, 29.975)),
                       digit_angles(2, 3.309, (57.202, 80.164, 32.011)), *fist[3:]]
        # Thumb-to-fingertip gap controls the two observed closures.
        gap = np.linalg.norm((landmarks[:, 8, :2]+landmarks[:, 12, :2])/2-landmarks[:, 4, :2], axis=1)
        span = np.linalg.norm(landmarks[:, 5, :2]-landmarks[:, 17, :2], axis=1)
        phase = np.clip((1.95-gap/span)/1.40, 0., 1.)
    for index, (pose, wrist, elbow) in enumerate(zip(frames, smooth(wrists), smooth(elbows))):
        arm = pose.arms["right"]
        center = np.asarray(ORIGIN)+pose.shift
        elbow_depth = 25
        if lesson == "hello":
            arm.fingers = flat
            wrist = wrist + [-14, -29]
            depth = 87
        elif lesson == "yes":
            arm.fingers = fist
            depth = 130
        elif lesson == "thank-you":
            arm.fingers = flat
            # At source frames 33–39 the fingertips are near the chin.
            # The extension reaches its forward hold at approximately frame 46.
            release = np.interp(index, [0, 6, 9, 13, 18], [0, 0, .28, 1, 1])
            middle_tip = hand_joints(arm, "right", np.zeros(3))[2][-1]
            chin = body_basis(pose) @ [0, -52, 72]
            start = chin-middle_tip
            wrist = (1-release)*start[:2]+release*(wrist+[-4, 0])
            depth = (1-release)*max(45, start[2])+release*138
            depth = chest_clearance(pose, wrist, depth)
            elbow_depth = 52
        elif lesson == "sorry":
            arm.fingers = fist
            torso = body_basis(pose)
            digits = np.vstack(hand_joints(arm, "right", np.zeros(3)))
            rear = (digits @ torso[:, 2]).min()
            # The held fist moves in the chest plane with space for the pads.
            depth = (37-rear-np.dot(wrist, torso[:2, 2]))/torso[2, 2]
            elbow_depth = 65
        elif lesson == "no":
            arm.fingers = [[blend_direction(a, b, phase[index]).tolist() for a, b in zip(start, end)]
                           for start, end in zip(open_hand, closed_hand)]
            depth = 132
        place_wrist(pose, center + [*wrist, depth], center + [*elbow, elbow_depth])
    return frames


def install_word(folder, meta):
    frames = [folder / f"frame_{index:04}.png" for index in range(1, meta["frameCount"]+1)]
    for frame in frames:
        frame_check(frame, meta)
        alpha = cv2.imread(str(frame), cv2.IMREAD_UNCHANGED)[..., 3]
        if not np.any(alpha) or np.any(alpha[[0, -1]]) or np.any(alpha[:, [0, -1]]):
            raise ValueError(f"Empty or clipped frame: {frame.name}")
    files = [*frames, folder / "poses.json", folder / "source-poses.json"]
    revision = sha256("".join(f"{file.name} {digest(file)}\n" for file in files).encode()).hexdigest()
    lesson = meta["id"]
    entry = {**meta, "asset": {"type": "frames", "path": f"words/{lesson}", "revision": revision, "fps": FPS}}

    def prepare(teaching):
        if teaching.get(lesson, {}).get("reviewed"):
            raise ValueError(f"{lesson} already has a qualified review record.")
        return [(entry, files)]

    install_revisions(ASSETS, prepare)
    return ASSETS / entry["asset"]["path"] / revision


def generate(archive, cache, root, lesson):
    stem, first, last = SOURCES[lesson]
    member = f"ASL_dynamic/{stem.split('_')[0]}/{stem}.avi"
    with ZipFile(archive) as files:
        checksum = sha256(files.read(member)).hexdigest()
    capture = cache / f"{stem}-window.npz"
    source = retarget(capture, active_side="right", frame_range=(3, last-first+3))
    if any(pose is None for pose in source.frames):
        raise ValueError(f"{lesson} has an unreliable signing limb or face in the source span.")
    source.provenance.update(archive=archive.name, member=member, sha256=checksum,
                             landmarkCacheSha256=digest(capture), sourceFrameRange=[first, last], sourceFps=FPS,
                             source="SignAlphaSet V3, DOI 10.17632/8fmvr9m98w.3",
                             credit="Bindu Garg, Manisha Kasar, Achyut Kashyap, Amber Vats, Gunjan Sharma and Aditya Hange",
                             license="CC BY 4.0, https://creativecommons.org/licenses/by/4.0/")
    if lesson == "sorry":
        source.provenance["sourceRotationDegreesClockwise"] = 90
    frames = word_poses(lesson, source, capture)
    held = [frames[0]]*LEAD + frames + [frames[-1]]*TAIL
    # Duplicate endpoint objects at exact output times so the exporter can reuse hold images.
    motion = Motion([index/FPS for index in range(len(held))], held,
                    {**source.provenance, "startHoldFrames": LEAD, "endHoldFrames": TAIL}, {})
    folder = root / lesson
    meta = export(motion, folder, lesson, fps=FPS, size=512)
    source.save(folder / "source-poses.json")
    meta.update(mode="upper-body-word", prototype=True, qcDisposition="hold",
                qcWarning=QC_WARNINGS[lesson])
    write(folder / "animation.json", meta)
    path = install_word(folder, meta)
    print(f"{lesson} installed ({meta['durationSeconds']:.2f}s): {path}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("lessons", nargs="*", metavar="LESSON")
    args = parser.parse_args()
    if set(args.lessons)-SOURCES.keys():
        parser.error(f"Choose from {', '.join(SOURCES)}.")
    app = QGuiApplication([])
    failed = False
    for lesson in args.lessons or SOURCES:
        try:
            generate(args.archive, args.cache, args.output, lesson)
        except (KeyError, OSError, RuntimeError, ValueError) as error:
            print(f"{lesson}: {error}", flush=True)
            failed = True
    raise SystemExit(failed)
