from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from vroom.bridge.controller import AppController
from vroom.bridge.theme_bridge import ThemeBridge
from vroom.config import AppConfig


def _qml_root() -> Path:
    return Path(__file__).resolve().parent / "qml"


def main() -> int:
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

    app = QGuiApplication(sys.argv)
    app.setApplicationName("vroom")
    app.setOrganizationName("vroom")

    config = AppConfig.load()
    theme = ThemeBridge(seed_color=config.seed_color, dark_mode=config.dark_mode)
    controller = AppController(config=config, theme=theme)
    app.aboutToQuit.connect(controller.shutdown)

    engine = QQmlApplicationEngine()
    engine.addImportPath(str(_qml_root()))
    engine.rootContext().setContextProperty("theme", theme)
    engine.rootContext().setContextProperty("appController", controller)

    main_qml = _qml_root() / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(main_qml)))

    if not engine.rootObjects():
        controller.shutdown()
        return 1

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
