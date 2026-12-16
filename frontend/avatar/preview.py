"""Local development preview using the same QML player as the teaching interface."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QObject, Property, QUrl
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from shiboken6 import delete

from .export import export
from .motion import Motion, retarget


class PreviewSettings(QObject):
    reducedMotion = Property(bool, lambda _: False, constant=True)


def read_frames(folder):
    metadata = json.loads((folder / "animation.json").read_text(encoding="utf-8"))
    expected = [folder / f"frame_{n:04}.png" for n in range(1, metadata["frameCount"] + 1)]
    if sorted(folder.glob("frame_*.png")) != expected or not expected:
        raise ValueError("Frame filenames or count do not match the export manifest.")
    return {
        "kind": "frames", "fps": metadata["fps"],
        "frames": [QUrl.fromLocalFile(str(path.resolve())).toString() for path in expected],
        "developmentPreview": True,
        "technical": metadata["reviewStatus"] == "technical-non-asl",
        "gapFrames": metadata.get("transparentGapFrames", []),
    }


def preview(app, source):
    with TemporaryDirectory() as temp:
        root = Path(temp)
        if source.is_dir():
            frames = read_frames(source)
        else:
            frames = {}
            if source.suffix.lower() in (".json", ".npz"):
                clip = root / "capture"
                motion = retarget(source) if source.suffix.lower() == ".npz" else Motion.load(source)
                export(motion, clip, "capture", allow_gaps=True)
                frames = read_frames(clip)
        if not frames and not source.is_file():
            raise ValueError("Preview needs an exported directory, edited motion JSON, or a rendered PNG.")
        QQuickStyle.setStyle("Basic")
        settings = PreviewSettings()
        engine = QQmlApplicationEngine()
        try:
            ctx = engine.rootContext()
            ctx.setContextProperty("studio", settings)
            ctx.setContextProperty("previewClip", frames)
            ctx.setContextProperty("previewImage", QUrl.fromLocalFile(str(source.resolve())) if not frames else QUrl())
            engine.load(QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1] / "qml" / "AvatarPreview.qml")))
            if not engine.rootObjects():
                raise RuntimeError("Avatar preview window did not load.")
            return app.exec()
        finally:
            delete(engine)
