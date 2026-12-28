"""Fully mocked D-Bus and process tree. No desktop interaction."""
import json
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import konsole as k


class Desktop(unittest.TestCase):
    def setUp(self):
        self.switches = []
        self.visible = True
        self.minimized = False
        self.maximized = self.fullscreen = False
        self.uid = k.os.getuid()
        self.owner = ':1.57'
        self.pid = 200
        self.foreground = 330
        self.count = 1
        self.xml = '<node><node name="4"/></node>'
        self.exe = '/fake/terminal-app'
        self.tty = '/dev/pts/123'
        self.terminal = Mock(pid=200)
        self.child = Mock(pid=330)
        for p in [self.child, self.terminal]:
            p.uids.return_value = SimpleNamespace(real=self.uid,effective=self.uid)
            p.is_running.return_value = True
        self.child.parents.return_value = [self.terminal]
        self.child.exe.return_value = self.exe
        self.child.terminal.return_value = self.tty
        self.terminal.exe.return_value = '/usr/bin/konsole'
        self.enterContext(patch.object(k.Path, 'resolve', return_value=self.exe))
        self.enterContext(patch.object(k.psutil,'Process',return_value=self.child))
        self.link = self.enterContext(patch.object(k.os,'readlink',return_value=self.tty))
        self.run = self.enterContext(patch.object(k.subprocess,'run',side_effect=self.bus))

    def bus(self, args, **kwargs):
        self.assertEqual(args[0], '/usr/bin/busctl')
        self.assertIn('--auto-start=no',args)
        self.assertIn('--allow-interactive-authorization=no',args)
        self.assertNotIn('shell',kwargs)
        kind, owner, path, interface, name, *extra = args[args.index('--json=short')+1:]
        if owner == 'org.freedesktop.DBus':
            self.assertEqual(extra,['s', 'org.kde.konsole-200' if name=='GetNameOwner' else self.owner])
            value = {'GetNameOwner':self.owner,'GetConnectionUnixProcessID':self.pid,
                     'GetConnectionUnixUser':self.uid}[name]
        else:
            self.assertEqual(owner,':1.57')
            if path=='/Windows':
                self.assertEqual(name,'Introspect')
                value=self.xml
            elif path=='/Windows/4':
                value={'sessionCount':self.count,'currentSession':7}[name]
            elif path=='/Sessions/7':
                self.assertEqual(name,'foregroundProcessId')
                value=self.foreground
            else:
                self.assertEqual(path,'/konsole/MainWindow_4')
                self.assertEqual(interface,'org.qtproject.Qt.QWidget')
                if kind=='get-property':
                    value={'visible':self.visible,'minimized':self.minimized,
                           'maximized':self.maximized,'fullScreen':self.fullscreen}[name]
                else:
                    self.assertIn(name,('show','showNormal','showMaximized','showFullScreen','raise'))
                    self.switches.append(name)
                    if name != 'raise':
                        self.visible=True
                        self.minimized=False
                    return SimpleNamespace(stdout=b'' if name == 'raise' else b'{"type":"","data":[]}')
        return SimpleNamespace(stdout=json.dumps({'data':value if kind=='get-property' else [value]}).encode())

    def restore(self):
        return k.restore(self.child.pid, self.exe)

    def test_visible_raise_only(self):
        self.assertTrue(self.restore())
        self.assertEqual(self.switches,['raise'])

    def test_new_pty_after_first_scan(self):
        self.child.terminal.return_value = None
        fixture = b'330 (name with) spaces) S 1 2 3 1234 5'
        device = SimpleNamespace(st_mode=k.stat.S_IFCHR, st_rdev=1234)
        with patch.object(k.Path, 'read_bytes', return_value=fixture), patch.object(k.Path, 'stat', return_value=device):
            self.assertTrue(self.restore())
            device.st_rdev = 4321
            self.assertFalse(self.restore())
            self.assertEqual(self.switches, ['raise'])

    def test_minimized_or_hidden(self):
        for attr, expected in [('minimized','showNormal'),('maximized','showMaximized'),('fullscreen','showFullScreen'),('hidden','show')]:
            with self.subTest(attr=attr):
                self.switches.clear()
                self.visible = attr!='hidden'
                self.minimized = self.visible
                self.maximized = attr=='maximized'
                self.fullscreen = attr=='fullscreen'
                self.assertTrue(self.restore())
                self.assertEqual(self.switches,[expected,'raise'])

    def test_foreground_changes_before_show(self):
        self.minimized=True
        def changing(*args, **kwargs):
            result = self.bus(*args, **kwargs)
            if args[0][-1]=='minimized':
                self.foreground=888
            return result
        self.run.side_effect = changing
        self.assertFalse(self.restore())
        self.assertEqual(self.switches,[])

    def test_wrong_owner_tabs_or_process(self):
        for field,value in [('owner','well.known.name'),('uid',self.uid+1),('pid',999),
                            ('count',2),('foreground',777),('xml','<node><node name="1"/><node name="4"/></node>')]:
            with self.subTest(field=field),patch.object(self,field,value):
                self.assertFalse(self.restore())
                self.assertEqual(self.switches,[])

    def test_server_pipe_wrong_binary_and_reused_pid(self):
        self.enterContext(patch.object(k.Path, 'read_bytes', return_value=b'330 (server) S 1 2 3 0 5'))
        for method,value in [(self.child.terminal,None),(self.child.terminal,'/dev/tty1'),
                             (self.child.parents,[]),(self.child.exe,'/other/app'),
                             (self.child.is_running,False),(self.terminal.exe,'/other/konsole'),
                             (self.link,'pipe:[100]')]:
            original=method.return_value
            try:
                method.return_value=value
                with self.subTest(method=method):
                    self.assertFalse(self.restore())
                    self.assertEqual(self.switches,[])
            finally:
                method.return_value=original

    def test_invalid_arguments(self):
        for pid,path in [(0,self.exe),(True,self.exe),(-1,self.exe),(330,'relative')]:
            self.assertFalse(k.restore(pid,path))
        self.run.assert_not_called()

    def test_timeout_and_malformed_response(self):
        for err in [subprocess.TimeoutExpired('busctl',1),FileNotFoundError(),OSError()]:
            self.run.side_effect=err
            self.assertFalse(self.restore())
        self.run.side_effect=None
        self.run.return_value=SimpleNamespace(stdout=b'{"data":[]}')
        self.assertFalse(self.restore())
        self.assertFalse(self.switches)
