"""Linux system tray menu for Nightfall Cortex. Closing the tray never stops the server."""
import fcntl
import os
import signal
import subprocess as sp
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PyQt6.QtCore import QTimer, QObject, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QMessageBox

sys.path.insert(0, str(Path(__file__).resolve().parent))
import control
import konsole


class Hooks:
    icon = control.CURRENT / "sable-relay.png"

    def launch(self):
        sp.run(["gio", "launch", str(control.HOME / ".local/share/applications/larpcode-community.desktop")],
               cwd=control.HOME, check=True, timeout=10, stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL)


class Tray(QObject):
    result = pyqtSignal(object)

    def __init__(self, hooks):
        super().__init__()
        self.hooks = hooks
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.icon = QSystemTrayIcon(QIcon(str(hooks.icon) if isinstance(hooks.icon, Path) else hooks.icon), self)
        if self.icon.icon().isNull():
            raise RuntimeError("Nightfall Cortex icon is missing")
        self.menu = QMenu()
        self.header = self.menu.addAction("Checking server…")
        self.header.setEnabled(False)
        self.menu.addSeparator()
        self.open = self.menu.addAction("Open Nightfall Cortex", lambda: self.submit("open"))
        self.menu.setDefaultAction(self.open)
        self.start = self.menu.addAction("Start server…", self.ask_start)
        self.stop = self.menu.addAction("Stop server…", self.ask_stop)
        self.start.setEnabled(False)
        self.stop.setEnabled(False)
        self.menu.addSeparator()
        self.quit = self.menu.addAction("Quit tray (leave server as is)", QApplication.quit)
        self.quit.setToolTip("Hide the tray icon and keep the server running")
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self.click)
        self.result.connect(self.finish)
        self.working = self.asking = False
        self.reading = False
        self.request = 0
        self.identity = None
        self.next_open = 0
        self.timer = QTimer(self)
        self.timer.setInterval(10000)
        self.timer.timeout.connect(self.refresh)
        self.menu.aboutToShow.connect(self.refresh)
        self.timer.start()
        self.icon.setToolTip("Nightfall Cortex")
        self.icon.show()
        self.refresh()

    def click(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.submit("open")

    def refresh(self):
        if not self.asking and not self.working:
            self.submit("read")

    def ask_start(self):
        if self.asking or (self.working and not self.reading):
            return
        self.asking = True
        try:
            reply = QMessageBox.question(
                None, "Nightfall Cortex",
                "Start the Nightfall server? If remote access is enabled, this can reconnect the internet tunnel.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.submit("start")
        finally:
            self.asking = False

    def ask_stop(self):
        if self.asking or (self.working and not self.reading) or not self.identity:
            return
        expected = self.identity
        self.asking = True
        try:
            box = QMessageBox(QMessageBox.Icon.Question, "Nightfall Cortex", "Stop the Nightfall server?")
            box.setInformativeText("Your phone will disconnect. Saved chats and pairing stay on this PC. "
                                   "Choose Start server to reconnect.")
            stop = box.addButton("Stop server", QMessageBox.ButtonRole.DestructiveRole)
            cancel = box.addButton(QMessageBox.StandardButton.Cancel)
            box.setDefaultButton(cancel)
            box.setEscapeButton(cancel)
            box.exec()
            if box.clickedButton() == stop:
                self.submit("stop", expected)
        finally:
            self.asking = False

    def submit(self, action, expected=None):
        # Opening the menu starts an asynchronous read. Accept a click while that
        # read is pending, then ignore its stale result. Never overlap mutations.
        if self.working and (not self.reading or action == "read"):
            return
        if action == "open":
            if time.monotonic() < self.next_open:
                return
            self.next_open = time.monotonic() + 3
        self.request += 1
        self.working = True
        self.reading = action == "read"
        if action != "read":
            for item in (self.start, self.stop, self.open, self.quit):
                item.setEnabled(False)
            self.header.setText({"start": "Starting server…", "stop": "Checking for active work…",
                                 "open": "Opening Nightfall…"}.get(action, "Updating…"))
        self.pool.submit(self.work, self.request, action, expected)

    def work(self, request, action, expected):
        message = None
        try:
            if action == "open":
                pids = control.terminals()
                if pids:
                    if len(pids) != 1 or not konsole.restore(pids[0], str(control.BINARY)):
                        raise control.Notice("Nightfall is already open. Select its window on the taskbar.")
                else:
                    self.hooks.launch()
            elif action in ("start", "stop"):
                control.change(action, expected=expected)
        except control.Notice as notice:
            message = str(notice)
        except Exception:
            message = "Nightfall could not complete that action. Check your chat and try again."
        identity = None
        label = "Server status unavailable"
        try:
            server = control.discover()
            if server:
                identity = server.identity
                label = "Server working" if server.get("session/active") else "Server running"
            else:
                label = "Server stopped"
        except Exception:
            identity = None
        self.result.emit((request, identity, label, message))

    def finish(self, state):
        request, identity, label, message = state
        if request != self.request:
            return
        self.working = self.reading = False
        self.identity = identity
        self.header.setText(label)
        self.icon.setToolTip("Nightfall Cortex · " + label)
        self.open.setEnabled(True)
        self.quit.setEnabled(True)
        self.start.setEnabled(label == "Server stopped")
        self.stop.setEnabled(self.identity is not None)
        if message:
            self.icon.showMessage("Nightfall Cortex", message, QSystemTrayIcon.MessageIcon.Information, 7000)


def main(hooks=None):
    os.umask(0o077)
    runtime = Path(os.getenv("XDG_RUNTIME_DIR", ""))
    if not runtime.is_absolute() or not (runtime / "systemd/private").is_socket():
        sys.exit("Open the tray in a desktop session with a systemd user manager.")
    if not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
        sys.exit("Open Nightfall Cortex Tray from your Linux desktop.")
    with (runtime / "sable-relay-tray.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        app = QApplication(["sable-relay"])
        app.setApplicationName("Nightfall Cortex")
        app.setDesktopFileName("larpcode-community-tray")
        if not QSystemTrayIcon.isSystemTrayAvailable():
            QMessageBox.information(None, "Nightfall Cortex", "This desktop does not provide a system tray.")
            return
        app.setQuitOnLastWindowClosed(False)
        tray = Tray(hooks or Hooks())
        signal.signal(signal.SIGTERM, lambda *_: app.quit())
        beat = QTimer()
        beat.timeout.connect(lambda: None)
        beat.start(750)
        app.exec()
        tray.icon.hide()
        tray.pool.shutdown()


if __name__ == "__main__":
    main()
