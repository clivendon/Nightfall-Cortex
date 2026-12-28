import os
import unittest
from unittest.mock import patch, MagicMock
import control


class Control(unittest.TestCase):
    def setUp(self):
        self.server = MagicMock()
        self.server.identity = (42, 'localhost', 'test')
        self.rows = {'session/active': {}, 'permission/request': [], 'form': [],
                     'session?archived=false&limit=500': [{'id': 'ses_sable'}],
                     'session/ses_sable/permission': [], 'session/ses_sable/form': [],
                     'session/ses_sable/inbox': [{'type': 'synthetic'}]}
        self.server.get.side_effect = self.rows.__getitem__
        for name in ('terminals', 'discover', 'command'):
            mock = patch.object(control, name)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        self.terminals.return_value = []
        self.discover.return_value = self.server

    def stop(self):
        control.change("stop", expected=self.server.identity)

    def test_idle(self):
        self.discover.side_effect = [self.server, None]
        self.stop()
        self.command.assert_called_once_with('stop')

    def test_blocked(self):
        for path in list(self.rows):
            if '?' in path:
                continue
            with self.subTest(path=path):
                with patch.dict(self.rows, {path: {'active': True} if path == 'session/active'
                                           else [{'type': 'user'}]}):
                    with self.assertRaises(control.Notice):
                        self.stop()
                    self.command.assert_not_called()

    def test_voice(self):
        with self.assertRaises(control.Notice):
            control.change('stop', MagicMock(side_effect=control.Notice('busy')), self.server.identity)
        self.command.assert_not_called()

    def test_window(self):
        for answers in ([[123]], [[], [321]]):
            self.terminals.side_effect = answers
            with self.assertRaises(control.Notice):
                self.stop()
            self.command.assert_not_called()

    def test_changed(self):
        with self.assertRaises(control.Notice):
            control.change('stop', expected=('old',))
        self.command.assert_not_called()

    def test_late_task(self):
        active = iter([{}, {'busy': True}])
        self.server.get.side_effect = lambda key: next(active) if key == 'session/active' else self.rows[key]
        with self.assertRaises(control.Notice):
            self.stop()
        self.command.assert_not_called()

    def test_passive(self):
        control.change("start")
        self.discover.return_value = None
        self.stop()
        self.command.assert_not_called()

    def test_start(self):
        self.discover.side_effect = [None, self.server]
        control.change("start")
        self.command.assert_called_once_with("start")

    def test_invalid(self):
        self.rows['session?archived=false&limit=500'] = [{'id': '../x'}]
        with self.assertRaises(ValueError):
            self.stop()
        self.command.assert_not_called()

    def test_stale(self):
        self.server.verify.side_effect = ValueError
        with self.assertRaises(ValueError):
            self.stop()
        self.command.assert_not_called()

    def test_unsafe_address(self):
        for url in ('https://somewhere.invalid', 'http://localhost:8100', 'http://127.0.0.1:82',
                    'http://127.0.0.1:10000@somewhere.invalid'):
            with self.assertRaises(ValueError):
                control.Local({'pid':os.getpid(), 'url':url})
