import os
import time
from unittest.mock import patch, MagicMock
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import tray
from PyQt6.QtWidgets import QStyle

def test():
    app = tray.QApplication([])
    def wait():
        end = time.monotonic() + 3
        while panel.working:
            app.processEvents()
            assert time.monotonic() < end
            time.sleep(.005)
    hooks = tray.Hooks()
    hooks.launch = MagicMock()
    hooks.icon = app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
    s = MagicMock()
    s.get.return_value = {}
    with patch.object(tray.control,'discover',return_value=s) as get, patch.object(tray.control,'command') as cmd, \
            patch.object(tray.control,'terminals',return_value=[]), patch.object(tray.control,'change') as change:
        panel = tray.Tray(hooks)
        wait()
        assert panel.stop.isEnabled() and not panel.start.isEnabled()
        panel.open.trigger()
        wait()
        hooks.launch.assert_called_once()
        tray.QTimer.singleShot(10,lambda: app.activeModalWidget().reject())
        panel.stop.trigger()
        change.assert_not_called()
        tray.QTimer.singleShot(10,lambda: next(b for b in app.activeModalWidget().buttons()
                                                  if b.text() == "Stop server").click())
        panel.menu.aboutToShow.emit()
        assert panel.working and panel.reading
        panel.stop.trigger()
        wait()
        change.assert_called_once_with("stop", expected=s.identity)
        get.return_value = None
        panel.refresh()
        wait()
        assert not panel.stop.isEnabled() and panel.start.isEnabled()
        buttons = tray.QMessageBox.StandardButton
        with patch.object(tray.QMessageBox, "question", return_value=buttons.No) as ask:
            panel.start.trigger()
            assert change.call_count == 1
            ask.return_value = buttons.Yes
            panel.menu.aboutToShow.emit()
            assert panel.working and panel.reading
            panel.start.trigger()
            wait()
        assert change.call_count == 2 and change.call_args[0][0] == 'start'
        panel.quit.trigger()
        cmd.assert_not_called()
        assert change.call_count == 2
        panel.icon.hide()
        panel.pool.shutdown()
        print('Menu states, open, cancel, confirm stop, start and quit passed.')

if __name__ == '__main__':
    test()
