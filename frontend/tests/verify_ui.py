"""Exercise the rendered Windows QML application using isolated local data."""
from datetime import datetime
import json
import tempfile
from pathlib import Path
from string import ascii_lowercase
import sys
from time import monotonic, sleep

from PySide6.QtCore import QPoint, Qt, qInstallMessageHandler
from PySide6.QtGui import QColor, QGuiApplication, QImage
from PySide6.QtTest import QTest
from shiboken6 import delete

from frontend.__main__ import make_engine
from frontend.controller import Controller

ROOT = Path(__file__).resolve().parents[1]


def run(screenshots=ROOT / "screenshots"):
    messages = []
    qInstallMessageHandler(lambda _, context, message: messages.append(message))
    app = QGuiApplication([])
    with tempfile.TemporaryDirectory() as temp:
        temporary = Path(temp)
        controller = Controller(temporary / "profile")
        engine = make_engine(controller)
        assert len(engine.rootObjects()) == 1, messages
        window = engine.rootObjects()[0]
        window.requestActivate()

        def wait(milliseconds=220):
            end = monotonic() + milliseconds / 1000
            while monotonic() < end:
                app.processEvents()
                sleep(0.01)

        def item(name, *, required=True):
            def walk(node):
                if node.objectName() == name and node.isVisible():
                    return node
                for child in node.childItems():
                    result = walk(child)
                    if result is not None:
                        return result
                return None

            result = walk(window.contentItem())
            assert result is not None or not required, (name, messages)
            return result

        def click(name):
            target = item(name)
            center = target.mapToScene(target.boundingRect().center())
            QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                             QPoint(round(center.x()), round(center.y())))
            wait()

        def key(code, modifier=Qt.KeyboardModifier.NoModifier):
            QTest.keyClick(window, code, modifier)
            wait()

        def capture(name):
            image = window.grabWindow()
            assert not image.isNull()
            assert image.save(str(screenshots / f"{name}.png"))

        def credentials(password, email="learner@example.test"):
            item("accountEmail").setProperty("text", email)
            item("accountPassword").setProperty("text", password)

        try:
            wait(600)
            assert window.property("route") == "welcome"
            assert "SignaLingua" in window.title()
            assert item("getStarted").height() >= 60
            capture("00-signalingua-welcome")
            assert item("getStarted").hasActiveFocus()
            key(Qt.Key.Key_2, Qt.KeyboardModifier.ControlModifier)
            assert window.property("route") == "welcome"
            key(Qt.Key.Key_Space)
            assert window.property("route") == "account"
            key(Qt.Key.Key_1, Qt.KeyboardModifier.ControlModifier)
            assert window.property("route") == "account"
            click("chooseSignUp")
            key(Qt.Key.Key_Tab)
            assert item("chooseSignIn").hasActiveFocus()
            key(Qt.Key.Key_Tab)
            assert item("accountName").hasActiveFocus()
            item("accountName").setProperty("text", "Local Learner")
            credentials("a-long-password")
            item("accountConfirmation").setProperty("text", "does not match")
            click("submitAccount")
            assert item("accountError").property("message") == "The passwords do not match."
            assert item("accountPassword").property("text") == "a-long-password"
            item("accountConfirmation").setProperty("text", "a-long-password")
            click("rememberMe")
            click("submitAccount")
            assert window.property("route") == "learn"
            assert item("pageHeading").hasActiveFocus()
            hour = datetime.now().hour
            period = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
            assert item("pageHeading").property("text") == f"Good {period}, Local Learner."
            for section in ("Pathways", "Alphabet"):
                assert sum(child.objectName().startswith("lesson-")
                           for child in item(f"featured-{section}").childItems()) == 6
            assert item("lesson-please").property("caption") == "Coming soon"
            assert item("lesson-letter-a").property("monogram")
            assert item("library-Revision", required=False) is None
            QTest.mouseMove(window, QPoint(8, 8))
            wait()
            capture("09-signalingua-discover-refined")
            click("libraryStartHello")
            assert window.property("route") == "lesson"
            assert window.property("lessonId") == "hello"
            key(Qt.Key.Key_Escape)
            click("libraryViewAll-Pathways")
            assert window.property("libraryTab") == "Pathways"
            assert item("lesson-goodbye")
            click("libraryTopic-Politeness")
            assert item("lesson-please")
            assert item("lesson-goodbye", required=False) is None
            click("lesson-please")
            assert window.property("lessonId") == "please"
            assert item("playerStatus").isVisible()
            assert not controller.lesson("please")["asset"]
            key(Qt.Key.Key_Escape)
            click("library-Alphabet")
            assert item("lesson-letter-z")
            click("library-Discover")
            item("libraryViewAll-Alphabet").forceActiveFocus()
            key(Qt.Key.Key_Space)
            assert window.property("libraryTab") == "Alphabet"
            click("library-Discover")
            window.resize(800, 830)
            QTest.mouseMove(window, QPoint(8, 8))
            wait()
            capture("10-signalingua-discover-compact")
            window.resize(800, 690)
            wait()
            assert item("featured-Pathways").property("columns") == 3
            assert item("lesson-please").property("caption") == "Coming soon"
            item("lesson-letter-f").forceActiveFocus()
            wait()
            assert item("lesson-letter-f").mapToScene(item("lesson-letter-f").boundingRect().bottomRight()).y() <= window.height()
            key(Qt.Key.Key_Space)
            assert window.property("lessonId") == "letter-f"
            assert item("playerPlay").isEnabled()
            key(Qt.Key.Key_Escape)
            window.resize(1320, 870)
            wait()
            key(Qt.Key.Key_F6)
            assert item("nav-learn").hasActiveFocus()
            click("librarySearch")
            QTest.keyClick(window, Qt.Key.Key_Z)
            wait()
            assert item("lesson-letter-z")
            key(Qt.Key.Key_Tab)
            assert item("libraryClear").hasActiveFocus()
            key(Qt.Key.Key_Space)
            assert item("librarySearch").hasActiveFocus()
            assert not window.property("search")
            QTest.keyClick(window, Qt.Key.Key_Z)
            key(Qt.Key.Key_Escape)
            click("lesson-hello")
            assert window.property("route") == "lesson"
            assert item("prototypeReviewStatus").property("warning")
            lesson_ids = [f"letter-{letter}" for letter in ascii_lowercase]
            lesson_ids += ["hello", "thank-you", "sorry", "yes", "no"]
            for lesson_id in lesson_ids:
                asset = controller.lesson(lesson_id)["asset"]
                assert asset["unreviewedPrototype"] and asset["frames"], lesson_id
            capture("02-lesson")
            click("saveLesson")
            assert controller.isSaved("hello")
            key(Qt.Key.Key_Escape)
            click("library-Saved")
            assert item("lesson-hello")
            click("library-History")
            assert item("lesson-hello")
            assert controller.library("Revision", "") == []
            click("library-Saved")
            click("lesson-hello")
            click("openPractice")
            assert window.property("route") == "practice"
            capture("03-practice")

            key(Qt.Key.Key_2, Qt.KeyboardModifier.ControlModifier)
            click("expressionInput")
            item("expressionInput").setProperty("text", "Thank you")
            window.setProperty("prompt", "Thank you")
            key(Qt.Key.Key_Return)
            capture("04-show-a-sign")
            assert controller.lookup("THANK YOU!")["id"] == "thank-you"
            assert item("prototypeReviewStatus").property("warning")
            assert controller.lookup("Thank you")["asset"]["unreviewedPrototype"]
            assert not controller.lookup("Goodbye")["asset"]
            assert controller.lookup("Uncatalogued expression") == {}
            assert controller.fingerspell("Hello").get("error")
            click("nav-letters")
            capture("05-letter-recognition")
            if item("cameraToggle").isEnabled():
                click("cameraToggle")
                for _ in range(40):
                    wait(250)
                    if (controller.cameraStatus in ("No hand detected", "Hold one letter steady", "Stable candidate")
                            or controller.cameraStatus.startswith("Analysis unavailable")
                            or item("cameraToggle").property("text") == "Start camera"):
                        break
                print("Camera status:", controller.cameraStatus)
                if item("cameraToggle").property("text") == "Stop camera":
                    click("cameraToggle")
            else:
                print("Camera unavailable on test host.")

            click("nav-words")
            assert item("messageEditor").isVisible()
            capture("06-word-mode")
            click("messageEditor")
            QTest.keyClick(window, Qt.Key.Key_H)
            QTest.keyClick(window, Qt.Key.Key_I)
            wait()
            assert item("messageEditor").property("text") == "hi"
            if item("speakMessage").isEnabled():
                click("speakMessage")
                wait(500)
                assert not controller.speechError, controller.speechError
                print("Offline speech accepted the message.")
            click("nav-settings")
            capture("07-settings")
            click("motionSetting")
            assert controller.reducedMotion
            click("nav-words")
            assert item("messageEditor").property("text") == "hi"
            window.resize(800, 690)
            wait()
            capture("08-word-mode-narrow")
        finally:
            delete(engine)
            controller.close()

        verify_media(temporary, wait)

        reopened = Controller(temporary / "profile")
        engine = make_engine(reopened)
        window = engine.rootObjects()[0]

        def restart():
            nonlocal reopened, engine, window
            delete(engine)
            reopened.close()
            reopened = Controller(temporary / "profile")
            engine = make_engine(reopened)
            window = engine.rootObjects()[0]
            wait()

        try:
            assert reopened.reducedMotion and reopened.isSaved("hello")
            assert reopened.library("History", "")[0]["id"] == "hello"
            wait()
            assert window.property("route") == "learn"
            assert reopened.accountName == "Local Learner"
            click("nav-settings")
            click("signOut")
            assert window.property("route") == "welcome" and not reopened.accountName
            restart()
            assert window.property("route") == "welcome" and not reopened.accountName
            click("getStarted")
            click("chooseSignIn")
            credentials("incorrect-password")
            click("submitAccount")
            assert item("accountError").property("message") == "The email or password is incorrect."
            assert item("accountEmail").property("text") == "learner@example.test"
            assert item("accountPassword").property("text") == "incorrect-password"
            credentials("a-long-password")
            click("submitAccount")
            assert window.property("route") == "learn"
            assert reopened.isSaved("hello")
            restart()
            assert window.property("route") == "welcome" and not reopened.accountName
            click("getStarted")
            item("accountName").setProperty("text", "Second Learner")
            credentials("second-password", "second@example.test")
            item("accountConfirmation").setProperty("text", "second-password")
            click("submitAccount")
            assert window.property("route") == "learn"
            assert not reopened.isSaved("hello") and not reopened.reducedMotion
            assert reopened.library("History", "") == []
            reopened.visit("thank-you")
            reopened.toggleSave("thank-you")
            restart()
            assert window.property("route") == "welcome"
            click("getStarted")
            click("chooseSignIn")
            credentials("second-password", "second@example.test")
            click("rememberMe")
            click("submitAccount")
            restart()
            assert window.property("route") == "learn" and reopened.accountName == "Second Learner"
            assert reopened.isSaved("thank-you") and not reopened.isSaved("hello")
            click("nav-settings")
            click("signOut")
            click("getStarted")
            click("chooseSignIn")
            credentials("a-long-password")
            click("submitAccount")
            assert reopened.isSaved("hello") and not reopened.isSaved("thank-you")
            assert reopened.reducedMotion
        finally:
            delete(engine)
            reopened.close()
    warnings = [line for line in messages if "qml:" in line or ".qml:" in line
                or "Traceback" in line]
    assert not warnings, warnings
    print("Rendered UI and local-state checks passed.")


def verify_media(temporary, wait):
    assets = temporary / "assets"
    frames = assets / "sample"
    frames.mkdir(parents=True)
    (assets / "catalog.json").write_text((ROOT / "assets" / "catalog.json").read_text(), encoding="utf-8")
    manifest = {}
    for index in range(24):
        frame = QImage(200, 160, QImage.Format.Format_ARGB32)
        frame.fill(QColor.fromHsv(index * 11, 120, 200, 130))
        assert frame.save(str(frames / f"frame_{index:04}.png"))
    manifest["hello"] = {"reviewed": True, "asset": {"type": "frames", "path": "sample", "fps": 8}}
    (assets / "broken.avi").write_bytes(b"Not a video fixture")
    manifest["sorry"] = {"reviewed": True, "asset": {"type": "video", "path": "broken.avi"}}
    try:
        import cv2
        import numpy as np
    except ImportError:
        print("Video fixture skipped because OpenCV is unavailable.")
    else:
        path = assets / "sample.avi"
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 12, (200, 160))
        assert writer.isOpened()
        for index in range(42):
            writer.write(np.full((160, 200, 3), index * 5, dtype=np.uint8))
        writer.release()
        manifest["thank-you"] = {"reviewed": True, "asset": {"type": "video", "path": path.name}}
    (assets / "teaching.json").write_text(json.dumps(manifest), encoding="utf-8")
    controller = Controller(temporary / "media-profile", assets=assets)
    engine = make_engine(controller)
    window = engine.rootObjects()[0]

    def descendants(node):
        yield node
        for child in node.childItems():
            yield from descendants(child)

    def get(name):
        return next(node for node in descendants(window.contentItem()) if node.objectName() == name)

    def activate(name):
        button = get(name)
        button.clicked.emit()
        wait()

    def player():
        return get("playerPlay").parentItem().parentItem()

    try:
        assert not controller.signUp("Media tester", "media@example.test", "test-password", "test-password")
        activate("getStarted")
        assert window.property("route") == "learn"
        window.setProperty("lessonId", "hello")
        window.setProperty("route", "lesson")
        wait(650)
        assert player().property("ready")
        activate("playerPlay")
        assert player().property("playing") and player().property("position") > 0
        activate("playerPlay")
        position = player().property("position")
        wait(150)
        assert player().property("position") == position
        speed = get("playerSpeed")
        speed.setProperty("currentIndex", 0)
        speed.activated.emit(0)
        assert player().property("rate") == 0.5
        timeline = get("playerTimeline")
        timeline.setProperty("value", 1400)
        timeline.moved.emit()
        assert abs(player().property("position") - 1400) < 1
        activate("playerReplay")
        assert player().property("position") < 400

        if "thank-you" in manifest:
            window.setProperty("lessonId", "thank-you")
            wait(850)
            activate("playerPlay")
            assert player().property("playing"), player().property("failed")
            assert player().property("duration") > 0
            assert player().property("seekable")
            activate("playerPlay")
            assert not player().property("playing")

        window.setProperty("lessonId", "sorry")
        for _ in range(12):
            wait(100)
            if player().property("failed"):
                break
        assert player().property("failed")
        assert get("playerStatus").property("text") == "Clip could not play"

        # The second screen using Player stacks on narrower windows. Its
        # transport must remain reachable by keyboard in the shared viewport.
        window.resize(800, 620)
        window.setProperty("route", "show")
        window.setProperty("prompt", "Hello")
        wait(250)
        activate("findExpression")
        assert player().property("ready")
        get("playerPlay").forceActiveFocus()
        wait(220)
        play_button = get("playerPlay")
        assert play_button.hasActiveFocus()
        assert play_button.mapToScene(play_button.boundingRect().bottomRight()).y() <= window.height()
        activate("playerPlay")
        assert player().property("playing")
    finally:
        delete(engine)
        controller.close()


if __name__ == "__main__":
    screenshots = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "screenshots"
    screenshots.mkdir(parents=True, exist_ok=True)
    run(screenshots)
