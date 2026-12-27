import sys
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication
from suffer import __version__
from suffer.app_context import AppContext
from suffer.paths import LOG_DIR
from suffer.ui.liquid.icons import app_icon
from suffer.ui.liquid.theme import install, theme
from suffer.utils.logging_setup import setup_logging
from suffer.window import MainWindow


def main() -> int:
    if sys.platform == "win32":                          # own task-bar entry and icon instead of python.exe's
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SufferLauncher.Launcher")
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("Suffer Launcher")
    app.setApplicationVersion(__version__)
    ctx = AppContext()
    setup_logging(ctx.settings.log_level, LOG_DIR)
    theme.configure(ctx.settings.theme, ctx.settings.glass_intensity)
    install(app)
    app.setWindowIcon(app_icon())
    win = MainWindow(ctx)
    area = win.screen().availableGeometry()              # 1240 x 760, but never larger than the screen
    win.resize(min(1240, area.width()), min(760, area.height()))
    if "--self-test" in sys.argv:                        # used by tools/build_exe.py: does a finished exe contain everything?
        from suffer.selftest import run
        return run(app, win, sys.argv[sys.argv.index("--self-test") + 1:])
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
