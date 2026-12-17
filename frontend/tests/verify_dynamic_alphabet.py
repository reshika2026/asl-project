"""Verify installed J and Z exports and playback in the normal lesson player."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import cv2
import numpy as np
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from shiboken6 import delete

from frontend.__main__ import make_engine
from frontend.avatar.alphabet_batch import digest, read
from frontend.avatar.install_alphabet import ASSETS
from frontend.avatar.rig import LENGTHS, hand_joints
from frontend.avatar.static_hand import load_static_arm
from frontend.controller import Controller
from frontend.tests.verify_avatar import wait_for


def check_export(root, letter, asset, teaching_j=None, v2=None):
    original = root/f"letter-{letter.lower()}"
    paced = letter == "J" and teaching_j is not None
    export = teaching_j if paced else original
    report = read(export/"motion-quality.json")
    motion = read(export/"hand-motion.json")
    meta = read(ASSETS/"teaching.json")[f"letter-{letter.lower()}"]
    paths = [Path(QUrl(url).toLocalFile()) for url in asset["frames"]]
    assert meta["provenance"] == motion["source"] == report["source"]
    assert not meta["reviewed"] and meta["reviewStatus"] == "pending-human-review"
    assert len(paths) == report["frameCount"] == len(motion["frames"])
    rendition = v2 / f"letter-{letter.lower()}" if v2 is not None else export
    disposition = read(rendition/"correction.json")["disposition"]
    assert asset["unreviewedPrototype"] and asset["qcHold"] == (disposition == "hold")
    assert report["minimumAlphaMarginPixels"] >= 8
    assert asset["fps"] == report["fps"] == 30
    assert digest(paths[0].parent/"hand-motion.json") == digest(export/"hand-motion.json")
    hashes = read(rendition/"draft.json")["frameSha256s"]
    capture = cv2.VideoCapture(str(export/("old-vs-new.mp4" if paced else "comparison.mp4")))
    try:
        assert capture.get(cv2.CAP_PROP_FPS) == asset["fps"]
        for index, (path, pose) in enumerate(zip(paths, motion["frames"])):
            assert digest(path) == hashes[path.name]
            pixels = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
            assert pixels.shape == (768, 768, 4)
            assert not any(np.any(edge) for edge in (pixels[0,:,3], pixels[-1,:,3], pixels[:,0,3], pixels[:,-1,3]))
            assert abs(pose["timeSeconds"]-index/30) < .001
            arm = load_static_arm(pose)
            joints = hand_joints(arm, motion["side"], pose["wrist"])
            assert np.allclose(np.linalg.norm(np.diff(joints, axis=1), axis=2), LENGTHS)
            ok, image = capture.read()
            assert ok and image.shape[:2] == (468, 840)
        assert not capture.read()[0]
    finally:
        capture.release()
    if paced:
        check_teaching_j(original, export, report, motion, list(hashes.values()))
    else:
        assert len(set(hashes.values())) == len(paths)
        assert report["motionChecks"]["directionsPreserved"]
        assert report["medianTipErrorPixels"] < 5 and report["maxTipErrorPixels"] < 18
    if letter == "Z":
        assert report["independentlyRecoveredFrames"] == [56]
        previous, recovered, following = [s for s in report["frames"] if 55 <= s["sourceFrame"] <= 57]
        assert recovered["detectionPass"] == "independent"
        midpoint = (np.array(previous["detectedTipPixels"])+following["detectedTipPixels"])*.5
        assert np.linalg.norm(midpoint-recovered["detectedTipPixels"]) < 8


def check_teaching_j(original, export, report, motion, hashes):
    source = read(original/"hand-motion.json")
    frames = motion["frames"]
    assert read(export/"correction.json")["sourceMotionSha256"] == digest(original/"hand-motion.json")
    assert len(frames) == 83 and abs(report["durationSeconds"]-2.75) < 1/30
    phases = [frame["phase"] for frame in frames]
    assert phases == ["start"]*23+["movement"]*37+["end"]*23
    assert len(set(hashes[:23])) == len(set(hashes[60:])) == 1
    assert len(set(hashes[23:60])) == 37
    for pose, source_frame in [(frames[0], 17), (frames[-1], 24)]:
        anchor = next(f for f in source["frames"] if f["sourceFrame"] == source_frame)
        assert np.allclose(pose["wrist"], anchor["wrist"])
        assert np.allclose(pose["fingers"], anchor["fingers"])
        assert abs(np.dot(pose["palm"], anchor["palm"])) > .999999
    assert not report["geometryReviewFrames"]
    assert report["peakPathDifferenceSourcePixels"] < 6 and report["peakPalmStepDegrees"] < 16
    times = [f["sourceMotionTimeSeconds"] for f in frames]
    tip = np.array([f["littleTip"] for f in report["frames"]])
    anchors = [next(f["timeSeconds"] for f in source["frames"] if f["sourceFrame"] == n) for n in (17, 21, 22, 24)]
    nearest = [int(np.argmin(np.abs(np.array(times)-t))) for t in anchors]
    down, hook, finish = np.diff(tip[nearest, :2], axis=0)
    assert down[1] > 0 and hook[0] > 0 and finish[1] < 0


def verify(app, root, directory, teaching_j, v2=None):
    controller = Controller(directory)
    assert not controller.signUp("Motion tester", "motion@example.test", "test-password", "test-password")
    engine = make_engine(controller)
    window = engine.rootObjects()[0]

    def descendants(item):
        yield item
        for child in item.childItems():
            yield from descendants(child)

    def get(name):
        return next((item for item in descendants(window.contentItem()) if item.objectName() == name), None)

    try:
        for letter in "JZ":
            lesson = f"letter-{letter.lower()}"
            asset = controller.lesson(lesson)["asset"]
            check_export(root, letter, asset, teaching_j, v2)
            window.openLesson(lesson)
            wait_for(app, lambda: get("playerPlay") is not None)
            player = get("playerPlay").parentItem().parentItem()
            wait_for(app, lambda: player.property("ready") and
                     player.property("clip").toVariant()["frames"][0] == asset["frames"][0])
            status = get("prototypeReviewStatus")
            assert status.property("visible") and status.property("warning") == asset["qcHold"]
            duration = 1000*len(asset["frames"])/asset["fps"]
            assert abs(player.property("duration")-duration) < .01
            speed = get("playerSpeed")
            speed.setProperty("currentIndex", 2)
            speed.activated.emit(2)
            assert player.property("rate") == 1
            timeline = get("playerTimeline")
            timeline.setProperty("value", .55*duration)
            timeline.moved.emit()
            wait_for(app, lambda: player.property("currentFrame") > 0 and player.property("ready"))
            timeline.setProperty("value", 0)
            timeline.moved.emit()
            wait_for(app, lambda: player.property("currentFrame") == 0 and player.property("ready"))
            get("playerPlay").clicked.emit()
            wait_for(app, lambda: player.property("playing"))
            wait_for(app, lambda: not player.property("playing"), timeout=2+duration/1000)
            assert abs(player.property("position")-duration) < .01
            speed.setProperty("currentIndex", 0)
            speed.activated.emit(0)
            assert player.property("rate") == .5
            get("playerReplay").clicked.emit()
            wait_for(app, lambda: player.property("playing") and player.property("position") < duration/2)
            started = perf_counter()
            wait_for(app, lambda: not player.property("playing"), timeout=2+2*duration/1000)
            assert perf_counter()-started > 1.45*duration/1000
            assert abs(player.property("position")-duration) < .01 and not player.property("failed")
            assert "reviewed clip" in controller.fingerspell(letter)["error"]
            print(f"{letter}: normal playback, seeking, replay and half speed passed.", flush=True)
    finally:
        delete(engine)
        controller.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", type=Path)
    parser.add_argument("--teaching-j", type=Path, help="Replacement J export with teaching holds")
    parser.add_argument("--v2", type=Path, help="V2 frame exports rendered from the same saved motion")
    args = parser.parse_args()
    app = QGuiApplication([])
    with TemporaryDirectory(prefix="signroom-dynamic-") as temp:
        verify(app, args.revision, Path(temp), args.teaching_j, args.v2)
