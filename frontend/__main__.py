import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths, QUrl
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from shiboken6 import delete

from .controller import Controller


def make_engine(controller):
    QQuickStyle.setStyle("Basic")
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("studio", controller)
    engine.load(QUrl.fromLocalFile(str(Path(__file__).parent / "qml" / "Main.qml")))
    return engine


def _backend_ports():
    try:
        from src.integration.signroom_adapters import build_backend_ports

        repo_root = Path(__file__).resolve().parent.parent
        return build_backend_ports(repo_root)
    except Exception:
        return {}


def main():
    app = QGuiApplication(sys.argv)
    app.setOrganizationName("ASL Project")
    # Keep the existing profile path for accounts and remembered sessions.
    app.setApplicationName("Signroom")
    app.setApplicationDisplayName("SignaLingua")
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "qml" / "art" / "signal.svg")))
    data = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    controller = Controller(data, **_backend_ports())
    engine = make_engine(controller)
    if not engine.rootObjects():
        controller.close()
        return 1
    try:
        return app.exec()
    finally:
        delete(engine)
        controller.close()


if __name__ == "__main__":
    sys.exit(main())
