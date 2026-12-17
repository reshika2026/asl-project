"""Local development preview using the same QML transport as the teaching player."""
from collections import OrderedDict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic

from PySide6.QtCore import QObject, Property, QRectF, QSize, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QImage, QPainter
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickImageProvider
from PySide6.QtQuickControls2 import QQuickStyle
from shiboken6 import delete

from .export import export, framing
from .motion import Motion, retarget
from .preview_cache import FRAME_RATE, FRAME_SIZE, PreviewCache, cache_directory, fingerprint
from .quality import pose_issues
from .render import Renderer
from .rig import hand_basis, neutral, pose_joints
from .technical import HAND_TESTS, articulation, overlap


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
        "geometry": metadata.get("geometryReviewFrames", {}),
        "camera": metadata.get("camera", {}),
    }


def hand_crop(image, pose, side, origin, extent, size=400):
    """Track the wrist in the rendered clip while retaining scene occlusion."""
    crop = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    crop.fill(Qt.GlobalColor.transparent)
    if pose is not None:
        wrist = pose_joints(pose, side)[-1]
        center = wrist + hand_basis(pose.arms[side], side)[:, 1] * 34
        p = QPainter(crop)
        try:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.translate(size/2, size/2)
            p.scale(size/336, size/336)
            p.translate(-center[0], -center[1])
            p.drawImage(QRectF(*origin, extent, extent), image)
        finally:
            p.end()
    return crop


class InspectionImages(QQuickImageProvider):
    MAX_BYTES = 24 * 1024 * 1024

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self.cache = OrderedDict()
        self.cache_bytes = 0

    def configure(self, poses, clip, motion, camera):
        self.poses = poses
        self.motion = motion
        self.fps = clip["fps"]
        self.frame_paths = [QUrl(url).toLocalFile() for url in clip["frames"]]
        self.camera = camera

    def requestImage(self, identifier, size, requested_size):
        key, view, frame = identifier.split("/")
        cache_key = (key, view, frame)
        if cache_key in self.cache:
            self.cache.move_to_end(cache_key)
            image = self.cache[cache_key]
        else:
            if key == "source":
                pose = self.motion.sample(int(frame) / self.fps)
                image = hand_crop(QImage(self.frame_paths[int(frame)]), pose, view, *self.camera)
            else:
                pose = self.poses[key]
                renderer = Renderer()
                if view == "full":
                    image = renderer.image(pose, 560)
                else:
                    _, elbow, wrist = pose_joints(pose, view)
                    image = renderer.hand_image(pose.arms[view], 400, side=view, incoming=wrist-elbow)
            self.cache[cache_key] = image
            self.cache_bytes += image.sizeInBytes()
            while self.cache_bytes > self.MAX_BYTES:
                _, removed = self.cache.popitem(last=False)
                self.cache_bytes -= removed.sizeInBytes()
        if isinstance(size, QSize):
            size.setWidth(image.width())
            size.setHeight(image.height())
        return image


def static_clip(key, pose):
    issues = list(pose_issues(pose))
    return {"kind": "frames", "fps": 1, "frames": [f"image://inspection/{key}/full/0"],
            "technical": True, "key": key, "geometry": {"1": issues} if issues else {}, "hasHandViews": True}


class PreviewCancelled(Exception):
    pass


class PreviewSettings(QObject):
    resultChanged = Signal()
    progressChanged = Signal()
    prepared = Signal(object)
    reported = Signal(str, int, int, QUrl)
    failed = Signal(str)

    reducedMotion = Property(bool, lambda _: False, constant=True)
    tests = Property(list, lambda self: self._tests, notify=resultChanged)
    busy = Property(bool, lambda self: self._busy, notify=resultChanged)
    error = Property(str, lambda self: self._error, notify=resultChanged)
    image = Property(QUrl, lambda self: self._image, constant=True)
    poster = Property(QUrl, lambda self: self._poster, notify=progressChanged)
    phase = Property(str, lambda self: self._phase, notify=progressChanged)
    completed = Property(int, lambda self: self._completed, notify=progressChanged)
    total = Property(int, lambda self: self._total, notify=progressChanged)

    def __init__(self, source, root, provider, cache_root):
        super().__init__()
        self._tests, self._error = [], ""
        self._busy = source.is_dir() or source.suffix.lower() in (".json", ".npz")
        self._image = QUrl() if self._busy else QUrl.fromLocalFile(str(source))
        self._phase, self._completed, self._total = "Opening preview", 0, 0
        self._poster = QUrl()
        self._provider = provider
        self._stop = Event()
        self._cache = None
        self._last_progress = ("", 0.)
        connection = Qt.ConnectionType.QueuedConnection
        self.reported.connect(self._progress, connection)
        self.prepared.connect(self._present, connection)
        self.failed.connect(self._failure, connection)
        self._worker = (Thread(target=self._prepare, args=(source, root, cache_root),
                               name="Signroom avatar preview") if self._busy else None)

    def start(self):
        if self._worker is not None:
            self._worker.start()

    def _check_cancel(self):
        if self._stop.is_set():
            raise PreviewCancelled()

    def _report(self, phase, completed=0, total=0, poster=None):
        self._check_cancel()
        previous_phase, previous_time = self._last_progress
        now = monotonic()
        if phase != previous_phase or poster or completed == total or now-previous_time >= .12:
            self._last_progress = (phase, now)
            url = QUrl.fromLocalFile(str(poster)) if poster else QUrl()
            self.reported.emit(phase, completed, total, url)

    def _motion_frames(self, source, root, cache_root):
        self._report("Checking preview cache")
        self._cache = PreviewCache(cache_root)
        key = fingerprint(source, self._check_cancel) if self._cache.entry is not None else None
        cached = self._cache.find(key)
        if cached is not None:
            try:
                return read_frames(cached), Motion.load(cached / "poses.json")
            except (OSError, ValueError, KeyError, TypeError):
                # An interrupted or manually altered cache can be rebuilt.
                pass
        self._report("Retargeting landmarks" if source.suffix.lower() == ".npz" else "Reading motion")
        motion = retarget(source) if source.suffix.lower() == ".npz" else Motion.load(source)
        rendered = root / "source"
        export(motion, rendered, "preview", size=FRAME_SIZE, fps=FRAME_RATE,
               allow_gaps=True, progress=self._report)
        if key is not None and key == fingerprint(source, self._check_cancel):
            rendered = self._cache.keep(rendered, key, self._check_cancel)
        if rendered != self._cache.entry:
            self._cache.close()
        return read_frames(rendered), motion

    def _prepare(self, source, root, cache_root):
        try:
            if source.is_dir():
                self._report("Reading rendered frames")
                clip = read_frames(source)
                recorded = source / "poses.json"
                motion = Motion.load(recorded) if recorded.is_file() else None
            else:
                clip, motion = self._motion_frames(source, root, cache_root)
            camera = clip.get("camera")
            if camera:
                framing_info = camera["origin"], camera["extent"]
            elif motion is not None:
                self._report("Preparing hand inspection")
                def poses():
                    for i in range(len(clip["frames"])):
                        self._check_cancel()
                        yield motion.sample(i / clip["fps"])
                framing_info = framing(poses())
            else:
                framing_info = (0, 0), 768
            self._check_cancel()
            self.prepared.emit((clip, motion, framing_info))
        except PreviewCancelled:
            pass
        except Exception as error:
            if self._cache is not None:
                self._cache.close()
            self.failed.emit(str(error) or type(error).__name__)

    @Slot(str, int, int, QUrl)
    def _progress(self, phase, completed, total, poster):
        if self._stop.is_set():
            return
        self._phase, self._completed, self._total = phase, completed, total
        if not poster.isEmpty():
            self._poster = poster
        self.progressChanged.emit()

    @Slot(object)
    def _present(self, result):
        if self._stop.is_set():
            return
        clip, motion, camera = result
        clip.update(key="source", hasHandViews=motion is not None)
        self._tests = [{"title": "Technical sequence" if clip["technical"] else "Loaded animation", "clip": clip}]
        static_tests = [(key, label, articulation(key)) for key, label in HAND_TESTS.items()]
        static_tests.extend((("twohands", "Two-handed overlap", overlap()), ("neutral", "Neutral pose", neutral())))
        poses = {}
        for key, title, pose in static_tests:
            poses[key] = pose
            self._tests.append({"title": title, "clip": static_clip(key, pose)})
        self._provider.configure(poses, clip, motion, camera)
        self._busy = False
        self._poster = QUrl()
        self.progressChanged.emit()
        self.resultChanged.emit()

    @Slot(str)
    def _failure(self, message):
        if self._stop.is_set():
            return
        self._error, self._busy = message, False
        self.resultChanged.emit()

    @Slot()
    def close(self):
        self._stop.set()
        if self._worker is not None and self._worker.ident is not None:
            self._worker.join()
        if self._cache is not None:
            self._cache.close()


def load_preview(app, source, root, *, cache_root=None):
    source = source.resolve()
    if not source.exists():
        raise ValueError("Preview needs an exported directory, edited motion JSON, or a rendered PNG.")
    QQuickStyle.setStyle("Basic")
    provider = InspectionImages()
    settings = PreviewSettings(source, root, provider, cache_root)
    engine = QQmlApplicationEngine()
    ctx = engine.rootContext()
    ctx.setContextProperty("studio", settings)
    engine.addImageProvider("inspection", provider)
    engine.load(QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1] / "qml" / "AvatarPreview.qml")))
    if not engine.rootObjects():
        delete(engine)
        raise RuntimeError("Avatar preview window did not load.")
    engine.destroyed.connect(settings.close)
    settings.start()
    return engine, settings


def preview(app, source):
    with TemporaryDirectory() as temp:
        engine, settings = load_preview(app, source, Path(temp), cache_root=cache_directory())
        try:
            code = app.exec()
            return code or (2 if settings.error else 0)
        finally:
            settings.close()
            delete(engine)
