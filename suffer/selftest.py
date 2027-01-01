"""`"Suffer Launcher.exe" --self-test report.json [launch]` looks for the things that go missing when a program is packed into an exe.

The window opens outside the screen, every page is shown once, and the result is written as JSON with a picture next to it. With `launch` the
selected instance is started as well. tools/build_exe.py does this with an empty user folder; it is not meant for a real one."""
from __future__ import annotations
import json
import ssl
import sys
import time
import traceback
from pathlib import Path

import requests
from PySide6.QtCore import Qt, QTimer

from . import __version__
from .core import gamepack, ingame
from .paths import BLACKHOLE_VIDEO_DIR, ROOT


def run(app, win, args: list[str]) -> int:
    report, start = Path(args[0]), time.monotonic()
    out: dict = {"version": __version__, "frozen": bool(getattr(sys, "frozen", False)), "folder": str(ROOT), "problems": []}

    def wait(seconds: float, until=lambda: False) -> bool:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            if until():
                return True
            time.sleep(.005)
        return until()

    def check(name: str, ok) -> None:
        if not ok:
            out["problems"].append(name)

    try:
        win.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        win.move(-6000, 100)
        win.show()
        check("no videos", list(BLACKHOLE_VIDEO_DIR.glob("*.mp4")))
        check("the video does not play", wait(20, lambda: win.bg.status().state == "video"))
        out["surface"], out["ready_after_s"] = win.bg.surface.kind, round(time.monotonic() - start, 1)
        if win.bg.surface.kind == "gpu":
            check("the shader is missing", win.bg.surface.root.property("curve"))
        for i in range(len(win.pages)):
            win.go(i)
            check(f"page {i} does not appear", wait(5, lambda: win.stack.currentWidget().isVisible()))          # hidden while the pages slide
        win.go(0)
        wait(1)
        win.grab().save(str(report.with_suffix(".png")))
        ssl.create_default_context(cafile=requests.certs.where())
        check("Requests is incomplete", requests.compat.chardet and requests.compat.chardet.detect("ığş çöü".encode())["encoding"])
        out["ingame"] = ingame.versions()
        check("the menu for Minecraft is missing", len(out["ingame"]) >= 2)
        check("the resource pack is missing", gamepack.SOURCE.is_file() and len(gamepack.build(win.ctx.settings.theme)) > 1_000_000)
        win.ctx.secret_store.set("self-test", "x")
        check("secrets cannot be stored", win.ctx.secret_store.get("self-test") == "x")
        win.ctx.secret_store.delete("self-test")
        if "launch" in args[1:]:
            done, dialogs = [], []

            def close_dialog() -> None:                                 # nobody is there to close "Minecraft crashed"
                w = app.activeModalWidget()
                if w is not None:
                    dialogs.append(w.windowTitle())
                    w.close()

            closer = QTimer(win)
            closer.timeout.connect(close_dialog)
            closer.start(500)
            win.ctx.launchDone.connect(lambda _id, ok, message: done.append((ok, message)))
            win.ctx.launch_selected()
            check("the game did not finish", wait(100, lambda: bool(done)))
            closer.stop()
            out["launch"], out["dialogs"], out["log"] = done, dialogs, list(win.ctx.logs)[-15:]
            check("the game was not started", done and done[0][0])
    except Exception:  # noqa: BLE001
        out["problems"].append(traceback.format_exc())
    report.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    win.close()
    return 1 if out["problems"] else 0
