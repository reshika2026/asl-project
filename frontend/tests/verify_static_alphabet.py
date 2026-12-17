"""Exercise the installed static alphabet in the normal Signroom lesson player."""
import argparse
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication, QImage
from shiboken6 import delete

from frontend.__main__ import make_engine
from frontend.avatar.alphabet_batch import STATIC_LETTERS, completed, digest, read
from frontend.avatar.install_alphabet import ASSETS, install
from frontend.avatar.rig import LENGTHS, hand_joints
from frontend.avatar.static_hand import load_static_arm
from frontend.catalog import Catalog
from frontend.controller import Controller
from frontend.tests.verify_avatar import wait_for


def check_assets(revision):
    report = read(revision / "report.json")
    assert STATIC_LETTERS <= report["letters"].keys()
    manifest = read(ASSETS / "teaching.json")
    catalog = Catalog(ASSETS)
    for letter in sorted(STATIC_LETTERS):
        item = report["letters"][letter]
        source = revision.parent / item["directory"]
        info = completed(source)
        meta = manifest[source.name]
        assert meta["fps"] == 1 and meta["durationSeconds"] == 2
        assert meta["reviewed"] is False and meta["reviewStatus"] == "pending-human-review"
        assert meta["provenance"] == read(source / "animation.json")["provenance"]
        pose = read(source / "hand-pose.json")
        arm = load_static_arm(pose)
        lengths = np.array(LENGTHS, dtype=float)
        lengths[0] *= arm.thumb_scale
        joints = hand_joints(arm, pose["side"], np.zeros(3))
        assert np.allclose(np.linalg.norm(np.diff(joints, axis=1), axis=2), lengths)
        if (source / "correction.json").exists():
            correction = read(source / "correction.json")
            assert correction["reviewStatus"] == "pending-human-review"
            assert correction["disposition"] == item["disposition"]
            if meta.get("surfaceStyle") == "anatomical-v2":
                assert correction["surfaceStyle"] == meta["surfaceStyle"]
                baseline = ASSETS / meta["asset"]["path"] / correction["baselineRevision"]
                original = read(baseline / "hand-pose.json")
                for field in (original.keys() | pose.keys()) - {"palm", "fingers", "thumbScale"}:
                    assert pose[field] == original[field]
                if not correction.get("v2PoseCorrection"):
                    assert pose == original
            else:
                original = read(source / "automatic-hand-pose.json")
                detections = read(source / "detected-landmarks.json")
                assert detections["landmarksXYZ"] == pose["sourceLandmarksXYZ"] == original["sourceLandmarksXYZ"]
                assert detections["worldLandmarksXYZ"] == pose["sourceWorldLandmarksXYZ"] == original["sourceWorldLandmarksXYZ"]
                assert info["signature"]["sha256"] == meta["provenance"]["sha256"] == detections["sourceSha256"]
        asset = catalog.lesson(source.name)["asset"]
        assert asset["unreviewedPrototype"] and asset["qcHold"] == (letter in "MN")
        for url in asset["frames"]:
            frame = Path(QUrl(url).toLocalFile())
            assert digest(frame) == info["frameSha256"]
            assert read(frame.parent / "hand-pose.json") == pose
            if (source / "correction.json").is_file():
                assert read(frame.parent / "correction.json") == correction
            image = QImage(str(frame)).convertToFormat(QImage.Format.Format_RGBA8888)
            assert (image.width(), image.height()) == (768, 768)
            assert image.hasAlphaChannel() and not image.pixelColor(0, 0).alpha()
            pixels = np.frombuffer(image.constBits(), np.uint8).reshape(768, 768, 4)
            y, x = np.nonzero(pixels[:, :, 3])
            assert min(x.min(), y.min(), 767-x.max(), 767-y.max()) > 65
            assert abs(x.mean()-384) < 100 and abs(y.mean()-384) < 100
            assert .40 < max(np.ptp(x), np.ptp(y))/768 < .78


def verify(app, directory, *, assets=None, replacement=None):
    controller = Controller(directory / "profile", assets=assets)
    assert not controller.signUp("Avatar tester", "avatar@example.test", "test-password", "test-password")
    engine = make_engine(controller)
    window = engine.rootObjects()[0]
    window.requestActivate()

    def controls(item, name):
        if item.objectName() == name:
            yield item
        for child in item.childItems():
            yield from controls(child, name)

    results = {}

    def control(name):
        return next(controls(window.contentItem(), name))

    def open_lesson(lesson):
        window.openLesson(lesson)
        wait_for(app, lambda: next(controls(window.contentItem(), "playerPlay"), None) is not None)
        return control("playerPlay").parentItem().parentItem()

    try:
        if replacement:
            player = open_lesson("letter-d")
            wait_for(app, lambda: player.property("ready"))
            before = player.property("clip").toVariant()["frames"][0]
            assert install(replacement, assets) == ["letter-d"]
            window.back()
            player = open_lesson("letter-d")
            wait_for(app, lambda: player.property("ready") and player.property("clip").toVariant()["frames"][0] != before)
            after = player.property("clip").toVariant()["frames"][0]
            assert digest(Path(QUrl(after).toLocalFile())) == digest(replacement / "frame_0001.png")
            assert Path(QUrl(after).toLocalFile()).parent.parent == Path(QUrl(before).toLocalFile()).parent.parent
            print("Updated D loaded on reopening the lesson.", flush=True)
            return
        assert "reviewed clip" in controller.fingerspell("A")["error"]
        for letter in sorted(STATIC_LETTERS):
            lesson = f"letter-{letter.lower()}"
            player = open_lesson(lesson)
            url = controller.lesson(lesson)["asset"]["frames"][0]
            wait_for(app, lambda: player.property("ready") and
                     player.property("clip").toVariant()["frames"][0] == url)
            status = control("prototypeReviewStatus")
            assert status.property("visible") and status.property("warning") == (letter in "MN")
            assert "Unreviewed prototype" in status.property("title")
            stage = control("playerStage")
            frame = next(child for child in stage.childItems() if child.metaObject().indexOfProperty("paintedWidth") >= 0)
            assert frame.property("paintedWidth") > 180
            assert frame.property("paintedHeight") <= stage.height()
            assert abs(frame.x() + frame.width()/2 - stage.width()/2) < 1
            assert abs(frame.y() + frame.height()/2 - stage.height()/2) < 1
            assert player.property("duration") == 2000 and player.property("currentFrame") == 0
            timeline = control("playerTimeline")
            timeline.setProperty("value", 1150)
            timeline.moved.emit()
            wait_for(app, lambda: player.property("currentFrame") == 1 and player.property("ready"))
            timeline.setProperty("value", 0)
            timeline.moved.emit()
            wait_for(app, lambda: player.property("currentFrame") == 0 and player.property("ready"))
            control("playerPlay").clicked.emit()
            wait_for(app, lambda: player.property("playing"))
            wait_for(app, lambda: player.property("currentFrame") == 1, timeout=3)
            wait_for(app, lambda: not player.property("playing"), timeout=3)
            assert player.property("position") == 2000 and not player.property("failed")
            control("playerReplay").clicked.emit()
            wait_for(app, lambda: player.property("playing") and player.property("position") < 1000)
            control("playerPlay").clicked.emit()
            assert not player.property("playing")
            results[letter] = "passed"
            print(f"{lesson} passed", flush=True)
    finally:
        delete(engine)
        controller.close()
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", type=Path)
    parser.add_argument("--replacement", type=Path, help="Earlier D export for the offline replacement check")
    args = parser.parse_args()
    revision = args.revision.resolve()
    app = QGuiApplication([])
    started = perf_counter()
    check_assets(revision)
    with TemporaryDirectory(prefix="signroom-static-") as temp:
        root = Path(temp)
        results = verify(app, root / "normal")
        assets = root / "assets"
        assets.mkdir()
        shutil.copyfile(ASSETS / "catalog.json", assets / "catalog.json")
        assert install(revision, assets, letters="D") == ["letter-d"]
        verify(app, root / "replacement", assets=assets,
               replacement=args.replacement or revision.parent / "review/letter-d")
    print(f"{len(results)} normal alphabet lessons passed in {perf_counter()-started:.1f}s.")
