"""Windows avatar and QML integration checks with isolated technical fixtures."""
from copy import deepcopy
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QTimer
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtTest import QTest
from shiboken6 import delete

from frontend.__main__ import make_engine
from frontend.avatar.export import export, framing
from frontend.avatar.extract import extract, timing
from frontend.avatar.motion import Motion, limit_digit_twist, retarget, stabilize
from frontend.avatar import preview as preview_module
from frontend.avatar.preview import load_preview
from frontend.avatar.quality import intersections, pose_issues
from frontend.avatar.render import Renderer
from frontend.avatar.rig import FOREARM, LENGTHS, UPPER, body_basis, hand_joints, mix, neutral, pose_joints
from frontend.avatar.surface import Canvas
from frontend.avatar.technical import HAND_TESTS, bent, hand_test, overlap, sequence
from frontend.avatar.tracking_review import inspect_capture
from frontend.catalog import Catalog
from frontend.controller import Controller


def wait_for(app, predicate, timeout=10):
    deadline = monotonic()+timeout
    while monotonic() < deadline:
        app.processEvents()
        if predicate():
            return
        sleep(.01)
    assert predicate(), "Timed out waiting for the avatar preview"


def preview_startup_checks(app, root):
    source = root / "short.json"
    Motion([0., .12], [neutral(), bent()], {}, {}, True).save(source)
    cache = root / "cache"
    began, release = Event(), Event()

    def blocked_export(*args, progress, **kwargs):
        began.set()
        while not release.wait(.03):
            progress("Rendering preview", 0, 4)
        return export(*args, **kwargs, progress=progress)

    with patch.object(preview_module, "export", side_effect=blocked_export):
        engine, state = load_preview(app, source, root / "cold", cache_root=cache)
        try:
            window = engine.rootObjects()[0]
            assert window.isVisible() and state.busy and not state.tests
            heartbeat = Event()
            QTimer.singleShot(20, heartbeat.set)
            wait_for(app, lambda: began.is_set() and heartbeat.is_set()
                     and state.phase == "Rendering preview")
            assert state.busy and state.total == 4
            release.set()
            wait_for(app, lambda: not state.busy)
            assert not state.error and len(state.tests[0]["clip"]["frames"]) == 4
            assert (cache / "frames" / "animation.json").is_file()
        finally:
            release.set()
            delete(engine)

    with patch.object(preview_module, "export", side_effect=AssertionError("cache hit rerendered frames")):
        engine, state = load_preview(app, source, root / "warm", cache_root=cache)
        try:
            wait_for(app, lambda: not state.busy)
            assert state.tests and not state.error
        finally:
            delete(engine)

    # A source edit must miss the cache. Closing in-flight work leaves the
    # previous valid slot available and does not publish a partial export.
    source.write_text(source.read_text(encoding="utf-8") + " ", encoding="utf-8")
    entered, cancelled = Event(), Event()

    def cancellable_export(*args, progress, **kwargs):
        entered.set()
        try:
            while True:
                sleep(.02)
                progress("Rendering preview", 0, 4)
        finally:
            cancelled.set()

    with patch.object(preview_module, "export", side_effect=cancellable_export):
        engine, state = load_preview(app, source, root / "cancel", cache_root=cache)
        try:
            wait_for(app, entered.is_set)
            assert state.busy
        finally:
            delete(engine)
        assert cancelled.is_set()
    assert (cache / "frames" / "animation.json").is_file()

    bad = root / "invalid.json"
    bad.write_text("invalid JSON", encoding="utf-8")
    engine, state = load_preview(app, bad, root / "bad", cache_root=cache)
    try:
        wait_for(app, lambda: not state.busy)
        assert state.error and engine.rootObjects()[0].isVisible()
    finally:
        delete(engine)


def rig_checks():
    before = neutral()
    for target in (bent(), overlap()):
        for step in np.linspace(0, 1, 8):
            pose = mix(before, target, step)
            for side, arm in pose.arms.items():
                shoulder, elbow, wrist = pose_joints(pose, side)
                assert np.allclose([np.linalg.norm(elbow-shoulder), np.linalg.norm(wrist-elbow)], (UPPER, FOREARM))
                hands = hand_joints(arm, side, wrist)
                assert np.allclose([np.linalg.norm(np.diff(digit, axis=0), axis=1) for digit in hands], LENGTHS)
    assert np.allclose(pose_joints(before, "left"), pose_joints(bent(), "left"))
    assert not np.allclose(pose_joints(before, "right"), pose_joints(bent(), "right"))
    assert Renderer().image(bent()).pixelColor(0, 0).alpha() == 0
    # Crossing the angle wrap must keep the face and body near their arc.
    target = deepcopy(before)
    before.body[0], target.body[0] = 179, -179
    before.face["yaw"], target.face["yaw"] = 179, -179
    middle = mix(before, target, .5)
    assert body_basis(middle)[0, 0] < -.99 and abs(middle.face["yaw"] - 180) < .01
    # Projection overlap can be clean in 3D, while coincident digit chains
    # should be flagged by the pose diagnostic.
    for key in HAND_TESTS:
        assert not list(intersections(hand_test(key), "right", [0, 0, 0])), key
    synthetic = hand_test("open")
    synthetic.fingers[1] = hand_test("cross").fingers[1]
    synthetic.fingers[2] = hand_test("open").fingers[1]
    assert ("index", "middle") in list(intersections(synthetic, "right", [0, 0, 0]))
    shifted = neutral()
    shifted.shift[0] = 420
    origin, extent = framing([neutral(), shifted])
    renderer = Renderer()
    for pose in (neutral(), shifted):
        image = renderer.image(pose, 768, origin=origin, extent=extent)
        rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
        alpha = np.frombuffer(rgba.constBits(), np.uint8).reshape(768, 768, 4)[..., 3]
        assert not alpha[[0, -1], :].any() and not alpha[:, [0, -1]].any()


def stabilization_checks():
    base = neutral()
    wobble = deepcopy(base)
    wobble.shift = [4, -1, 0]
    wobble.arms["right"].upper = [-.33, 1, 0]
    wobble.face["blink_right"] = .8
    result = stabilize([base, wobble, base], [0, .04, .08])
    assert np.allclose(result[1].shift, [2, -.5, 0])
    assert not np.allclose(result[1].arms["right"].upper, wobble.arms["right"].upper)
    assert result[1].face["blink_right"] == .8
    assert result[0] is base and result[2] is base
    assert stabilize([base, wobble, None], [0, .04, .08])[1] is wobble
    wobble.shift = [20, 8, 0]
    assert stabilize([base, wobble, base], [0, .04, .08])[1].shift == wobble.shift
    flexed = np.array([[0., 1., 0.], [1., 0., 0.], [0., 0., 1.]])
    limited, changed = limit_digit_twist(flexed)
    assert changed and np.allclose(np.linalg.norm(limited, axis=1), 1.)
    assert np.isclose(limited[1][0], .5) and np.allclose(limited[2], flexed[2])


def refinement_checks():
    canvas = Canvas(64, 32)
    vertices = np.array([[3., 3., 5.], [27., 6., 5.], [3., 26., 5.]]) * [2, 2, 1]
    color = np.array([181, 177, 174])
    quad = np.array([[8., 8.], [16., 8.], [16., 16.], [8., 16.]])
    canvas.occlude(quad, lambda x, y: 10)
    canvas.triangle(*vertices, color, color, color, False, 1)
    assert canvas.image(32).pixelColor(10, 10).alpha() == 0
    canvas.triangle(*(vertices+[0, 0, 10]), color, color, color, False, 1)
    image = canvas.image(32).convertToFormat(QImage.Format.Format_RGBA8888)
    pixels = np.frombuffer(image.constBits(), np.uint8).reshape(32, 32, 4)
    assert np.array_equal(pixels[10, 10], [181, 177, 174, 255])
    fringe = pixels[(pixels[..., 3] > 32) & (pixels[..., 3] < 240)]
    assert len(fringe) and (fringe[:, :3] >= 169).all()

    renderer = Renderer()
    image = renderer.image(neutral(), 768).convertToFormat(QImage.Format.Format_RGBA8888)
    alpha = np.frombuffer(image.constBits(), np.uint8).reshape(768, 768, 4)[..., 3]
    # The two neutral thumb tips used to show as isolated dots below the hem.
    assert not alpha[655:666, 300:335].any() and not alpha[655:666, 433:469].any()
    assert alpha[665:716, 211:267].any() and alpha[665:716, 501:557].any()

    two_hands = overlap()
    flags = list(pose_issues(two_hands))
    assert flags == ["Both hands: possible digit intersection (right middle / left index)"]
    two_hands.arms["left"].layer = -60
    assert list(pose_issues(two_hands)) == flags
    assert not list(pose_issues(neutral()))


def synthetic_motion(directory):
    # Blank owned video exercises the decode and real installed Holistic graph.
    video = directory / "blank.avi"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 24, (640, 480))
    assert writer.isOpened()
    for _ in range(6):
        writer.write(np.zeros((480, 640, 3), dtype=np.uint8))
    writer.release()
    capture = directory / "blank.npz"
    assert extract(video, capture, "Test-owned blank video", "Generated by this test", fallback=True) == 6
    with np.load(capture, allow_pickle=False) as result:
        assert not result["pose_valid"].any()
        assert not result["left_valid"].any() and not result["right_valid"].any()
        assert np.all(np.diff(result["times"]) > 0)
    report = directory / "landmarks"
    assert inspect_capture(capture, report, video=video, frames=[2, 6]) == 6
    assert sorted(path.name for path in report.glob("*.png")) == ["source_000002.png", "source_000006.png"]
    assert cv2.imread(str(report / "source_000002.png")).shape == (480, 640, 3)
    with (report / "landmarks.csv").open(newline="", encoding="utf-8") as stream:
        coverage = list(csv.DictReader(stream))
    assert len(coverage) == 6 and all(row["left_points"] == "0" for row in coverage)
    mismatch = directory / "different.avi"
    mismatch.write_bytes(b"Different reference bytes")
    try:
        inspect_capture(capture, directory / "mismatch", video=mismatch)
    except ValueError as error:
        assert "SHA-256" in str(error)
    else:
        raise AssertionError("Landmark overlays must use the exact decoded source.")
    try:
        retarget(capture)
    except ValueError as error:
        assert "shoulder" in str(error)
    else:
        raise AssertionError("Empty tracking cannot be retargeted.")
    times, label = timing([0, 0, 0], 24, True)
    assert label == "declared_cfr_fallback" and np.allclose(times, np.arange(3) / 24)


def tracked_motion(directory):
    """An authored landmark fixture exercises transforms and missing-track gates."""
    meta = {"version": 1, "width": 768, "height": 768, "source": "Synthetic landmark fixture"}
    pose = np.full((3, 33, 4), np.nan)
    face = np.full((3, 468, 4), np.nan)
    hands = {side: np.full((3, 21, 4), np.nan) for side in ("left", "right")}
    authored = neutral()
    sign = [768, 768, -768]
    for side, indices in (("right", (12, 14, 16)), ("left", (11, 13, 15))):
        joints = np.array(pose_joints(authored, side))
        pose[:, list(indices), :3] = joints / sign
        pose[:, list(indices), 3] = .96
        hands[side][:, 0, :3] = joints[-1] / sign
        hands[side][:, 1:, :3] = np.vstack(hand_joints(authored.arms[side], side, joints[-1])) / sign
    for index, value in {
        1: (384, 153, -1), 13: (384, 182, 0), 14: (384, 185, 0),
        33: (351, 128, 0), 133: (371, 128, 0), 362: (399, 128, 0), 263: (420, 128, 0),
        159: (360, 124, 0), 145: (360, 132, 0), 386: (411, 124, 0), 374: (411, 132, 0),
        105: (361, 113, 0), 334: (411, 113, 0), 61: (369, 182, 0), 291: (402, 182, 0)
    }.items():
        face[:, index, :3] = np.array(value) / sign
    hands["right"][1] = np.nan
    path = directory / "tracked.npz"
    np.savez_compressed(path, metadata=json.dumps(meta), times=[0., .05, .10], pose=pose, face=face, **hands)
    report = directory / "authored-landmarks"
    inspect_capture(path, report)
    with (report / "landmarks.csv").open(newline="", encoding="utf-8") as stream:
        coverage = list(csv.DictReader(stream))
    assert [row["right_points"] for row in coverage] == ["21", "0", "21"]
    motion = retarget(path)
    assert motion.frames[0] is not None and motion.frames[2] is not None
    assert motion.frames[1] is None and motion.sample(.025) is None
    assert any("right hand missing" in issue for issue in motion.warnings["1"])
    try:
        export(motion, directory / "refused", "invalid")
    except ValueError as error:
        assert "lack reliable tracking" in str(error)
    else:
        raise AssertionError("Gaps must fail strict export.")
    gap_folder = directory / "gap"
    manifest = export(motion, gap_folder, "gap", size=256, fps=20, allow_gaps=True)
    assert manifest["transparentGapFrames"] == [2]
    image = QImage(str(gap_folder / "frame_0002.png"))
    assert image.pixelColor(128, 128).alpha() == 0
    # A complete tracked interval should use the same strict-export and
    # pending-review path as the first reference, with numbered PNGs.
    complete = Motion([0., .10], [motion.frames[0], motion.frames[2]], motion.provenance, {})
    strict_folder = directory / "strict"
    manifest = export(complete, strict_folder, "fixture", size=256, fps=20)
    assert manifest["reviewStatus"] == "pending-human-review" and not manifest["reviewed"]
    assert not manifest["transparentGapFrames"] and manifest["frameCount"] == 3
    image = QImage(str(strict_folder / "frame_0002.png"))
    assert image.hasAlphaChannel() and image.pixelColor(0, 0).alpha() == 0
    assert image.pixelColor(128, 122).alpha() == 255


def playback(directory, screenshot):
    assets = directory / "assets"
    assets.mkdir()
    (assets / "catalog.json").write_text(json.dumps([{
        "id": "articulation-preview", "title": "Avatar articulation",
        "kind": "Phrase", "category": "Development", "meaning": "Technical test · Non-ASL",
    }]), encoding="utf-8")
    times, poses = zip(*sequence())
    motion = Motion(list(times), list(poses), {"source": "Authored technical test"}, {}, True)
    source = directory / "technical.json"
    motion.save(source)
    clip = assets / "articulation-preview"
    manifest = export(Motion.load(source), clip, clip.name)
    assert not manifest["reviewed"] and manifest["frameCount"] == len(list(clip.glob("frame_*.png")))
    review = [issue for frame in manifest["geometryReviewFrames"].values() for issue in frame]
    assert any(issue.startswith("Both hands:") for issue in review)
    assert not any("finger penetration" in issue for issue in review)
    assert (clip / manifest["inspectionMotion"]).is_file()
    for path in (clip / "frame_0001.png", clip / f"frame_{manifest['frameCount']:04}.png"):
        image = QImage(str(path))
        assert image.hasAlphaChannel() and image.pixelColor(0, 0).alpha() == 0
        assert image.pixelColor(384, 360).alpha() > 0
    (assets / "teaching.json").write_text(json.dumps({clip.name: manifest}), encoding="utf-8")
    assert not Catalog(assets).lesson(clip.name)["asset"]
    controller = Controller(directory / "profile", assets=assets, development_previews=True)
    assert not controller.signUp("Avatar tester", "avatar@example.test", "test-password", "test-password")
    engine = make_engine(controller)
    try:
        window = engine.rootObjects()[0]
        window.requestActivate()
        window.setProperty("lessonId", clip.name)
        window.setProperty("route", "lesson")
        QTest.qWait(600)

        def children(item):
            yield item
            for child in item.childItems():
                yield from children(child)

        def control(name):
            return next(node for node in children(window.contentItem()) if node.objectName() == name)

        player = control("playerPlay").parentItem().parentItem()
        assert player.property("ready")
        assert player.property("duration") > 3000
        assert controller.lesson(clip.name)["asset"]["developmentPreview"]
        slider = control("playerTimeline")
        slider.setProperty("value", 740)
        slider.moved.emit()
        QTest.qWait(400)
        if screenshot:
            assert window.grabWindow().save(str(screenshot))
        control("playerPlay").clicked.emit()
        QTest.qWait(240)
        assert player.property("playing") and player.property("position") > 780
        control("playerPlay").clicked.emit()
        speed = control("playerSpeed")
        speed.setProperty("currentIndex", 0)
        speed.activated.emit(0)
        assert player.property("rate") == .5
        control("playerReplay").clicked.emit()
        QTest.qWait(250)
        assert player.property("playing") and 0 < player.property("position") < 350
    finally:
        delete(engine)
        controller.close()
    preview_checks(QGuiApplication.instance(), clip)


def preview_checks(app, clip, screenshot=None, compact=None, hand=None):
    engine, settings = load_preview(app, clip, clip.parent)
    try:
        window = engine.rootObjects()[0]

        def descendants(item):
            yield item
            for child in item.childItems():
                yield from descendants(child)

        def control(name):
            return next(item for item in descendants(window.contentItem()) if item.objectName() == name)

        def wait_until(predicate):
            wait_for(app, predicate, timeout=3)

        def in_window(item):
            point = item.mapToScene(QPointF(0, 0))
            return point.y() >= 0 and point.y() + item.height() <= window.height()+1

        player = control("avatarInspector")
        stage = control("playerStage")
        buttons = ["playerPlay", "playerReplay", "playerSpeed", "playerPreviousFrame", "playerNextFrame", "avatarNeutral"]
        wait_until(lambda: player.property("ready"))
        large = stage.height()
        slider = control("playerTimeline")
        fps = player.property("clip").toVariant()["fps"]
        slider.setProperty("value", round(1.1 * fps) * 1000 / fps)
        slider.moved.emit()
        QTest.qWait(180)
        wait_until(lambda: player.property("ready"))
        assert all(in_window(control(name)) for name in buttons)
        assert control("playerPlay").isEnabled()
        if screenshot:
            assert window.grabWindow().save(str(screenshot))
        current = player.property("currentFrame")
        control("playerNextFrame").clicked.emit()
        wait_until(lambda: player.property("ready"))
        assert player.property("currentFrame") == current + 1
        control("playerPreviousFrame").clicked.emit()
        wait_until(lambda: player.property("ready"))
        assert player.property("currentFrame") == current
        assert f"Frame {current+1} /" in control("playerTime").property("text")

        window.resize(640, 510)
        QTest.qWait(250)
        assert 135 <= stage.height() < large
        assert all(in_window(control(name)) for name in buttons)
        if compact:
            assert window.grabWindow().save(str(compact))
        selector = control("avatarView")
        selector.setProperty("currentIndex", 1)
        wait_until(lambda: player.property("ready"))
        QTest.qWait(220)
        assert player.property("inspectionView") == "left" and not player.property("failed")
        selector.setProperty("currentIndex", 2)
        wait_until(lambda: player.property("ready"))
        QTest.qWait(240)
        assert player.property("inspectionView") == "right" and not player.property("failed")
        if hand:
            assert window.grabWindow().save(str(hand))
        speed = control("playerSpeed")
        speed.setProperty("currentIndex", 0)
        speed.activated.emit(0)
        assert player.property("rate") == .5
        control("playerPlay").clicked.emit()
        wait_until(lambda: player.property("playing") and player.property("currentFrame") > current)
        control("playerPlay").clicked.emit()
        control("avatarNeutral").clicked.emit()
        wait_until(lambda: player.property("ready"))
        assert player.property("clip").toVariant()["key"] == "neutral" and player.property("inspectionView") == "full"
        test = control("avatarTest")
        test.setProperty("currentIndex", 6)
        wait_until(lambda: player.property("ready"))
        assert player.property("clip").toVariant()["key"] == "opposition"

        window.resize(440, 370)
        QTest.qWait(250)
        viewport = control("avatarScroll")
        assert viewport.property("contentWidth") <= window.width()
        assert viewport.property("contentHeight") > window.height()
        test.setProperty("currentIndex", 0)
        wait_until(lambda: player.property("ready"))
        control("playerNextFrame").forceActiveFocus()
        wait_until(lambda: in_window(control("playerNextFrame")))
        assert not player.property("failed")
    finally:
        delete(engine)


if __name__ == "__main__":
    import sys

    app = QGuiApplication([])
    if "--startup" in sys.argv:
        with TemporaryDirectory() as temp:
            preview_startup_checks(app, Path(temp))
        print("Window startup, background progress, cache reuse, source invalidation, cancellation, and errors passed.")
        sys.exit(0)
    if len(sys.argv) == 6 and sys.argv[1] == "--preview":
        preview_checks(app, Path(sys.argv[2]).resolve(), *map(Path, sys.argv[3:]))
        print("Responsive preview, both hand views, frame steps, and neutral reset passed.")
        sys.exit(0)
    refinements = "--refinements" in sys.argv
    screenshot = Path(sys.argv[1]) if len(sys.argv) > 1 and not refinements else None
    rig_checks()
    stabilization_checks()
    refinement_checks()
    with TemporaryDirectory() as temp:
        directory = Path(temp)
        synthetic_motion(directory)
        tracked_motion(directory)
        if not refinements:
            playback(directory, screenshot)
    if refinements:
        print("Avatar surfaces, contact diagnostics, Holistic decode, landmark inspection, retargeting and export passed.")
        sys.exit(0)
    print("Avatar rig, pose diagnostics, stabilization, Holistic decode, tracking gaps, export, and both players passed.")
