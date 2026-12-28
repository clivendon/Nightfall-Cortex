"""Community setup with private fixtures only. No desktop, network or real model calls."""
from contextlib import redirect_stdout
import importlib.util
from io import StringIO
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


class LinuxSetup(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, {
            'HOME': str(home), 'XDG_CONFIG_HOME': str(home / 'new config')
        }))
        spec = importlib.util.spec_from_file_location('voice_setup', ROOT / 'scripts/install.py')
        m = self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertEqual(m.HOME, home)
        self.assertTrue(m.UNIT.is_relative_to(home))
        self.assertTrue(m.TARGET.is_relative_to(home))
        self.assertTrue(m.BINARY.is_relative_to(home))
        self.executable(m.BINARY)
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')))
        self.enterContext(patch.object(socket, 'socket', side_effect=AssertionError('unexpected connection')))
        self.enterContext(patch.object(m.os, 'geteuid', return_value=1000))
        self.enterContext(patch.object(m.shutil, 'which', return_value='/fake'))
        self.enterContext(patch.object(subprocess, 'check_output', side_effect=self.listing))
        self.enterContext(patch.object(subprocess, 'run', side_effect=self.run_command))
        self.commands = []
        self.units = b'example.service enabled enabled\n'
        self.reload_error = False

    def executable(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(mode=0o700)

    def listing(self, args, **kw):
        self.assertIn('timeout', kw)
        if args[0] == 'systemctl':
            self.assertEqual(args[1:3], ['--user', 'list-unit-files'])
            return self.units
        self.assertEqual(args[:-1], ['pactl', '-f', 'json', 'list'])
        return json.dumps([{'name': 'null'}, {'name': 'alsa_input.fake.monitor'},
                           {'name': 'alsa_output.headphones'}, {'name': 'alsa_input.mic'}]).encode()

    def run_command(self, raw, **kw):
        args = list(map(str, raw))
        self.commands.append(args)
        target = self.m.TARGET
        if 'venv' in args:
            self.executable(target / '.venv/bin/python')
            self.executable(target / '.venv/lib/python3.13/site-packages/onnxruntime/capi/libonnxruntime.so.1.22.2')
        if str(ROOT / 'scripts/prepare-audio.py') in args and '--check' not in args:
            for key in ('LIBRARY_PATH', 'LD_RUN_PATH'):
                self.assertEqual(kw['env'][key].split(':')[0], str(target / 'lib'))
            work = Path(args[args.index('--target') + 1])
            self.assertTrue(work.is_relative_to(target))
            for name in ('wake/worker', 'wake/worker-computer', 'vad/detect', 'stt/transcribe', 'kokoro/speak'):
                self.executable(work / name)
        if args[0] == 'systemctl':
            self.assertEqual(args, ['systemctl', '--user', 'daemon-reload'])
            if self.reload_error:
                raise subprocess.CalledProcessError(1, args)

    def install(self, tag=''):
        with patch('builtins.input', side_effect=['yes', '1', 'alsa_output.headphones', tag]):
            self.m.setup(self.m.TARGET)

    def test_fresh_install(self):
        m = self.m
        self.install()
        cfg = json.loads((m.TARGET / 'settings.json').read_text())
        self.assertEqual(cfg['microphone'], 'alsa_input.mic')
        self.assertEqual(cfg['headphones'], 'alsa_output.headphones')
        self.assertEqual(cfg['larpcode_binary'], str(m.BINARY))
        self.assertEqual(cfg['service_config'], str(m.HOME / 'new config/larpcode-community/service-community.json'))
        self.assertEqual(cfg['local_provider'], 'ollama')
        self.assertEqual(cfg['local_model'], '')
        self.assertEqual(cfg['ollama_model'], '')
        self.assertEqual(cfg['ollama_port'], 11434)
        self.assertFalse(cfg['quick_diagnostics'])
        self.assertTrue(Path(cfg['workspace']).is_dir())
        self.assertTrue((m.TARGET / 'lib/libonnxruntime.so.1').is_file())
        self.assertEqual(m.UNIT.read_bytes(), (ROOT / 'plugin/larpcode-voice.service').read_bytes())
        self.assertFalse((m.CONFIG / 'opencode').exists())
        self.assertFalse((m.CONFIG / 'larpcode-community').exists())
        self.assertEqual(self.commands[-1], ['systemctl', '--user', 'daemon-reload'])
        self.assertTrue(any('--check' in a for a in self.commands))
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.install()
        self.assertEqual(json.loads((m.TARGET / 'settings.json').read_text()), cfg)

    def test_optional_local_model(self):
        m = self.m
        tag = 'qwen3:4b'
        with patch.object(m.http.client, 'HTTPConnection') as connection:
            response = connection.return_value.getresponse.return_value
            response.status = 200
            response.read.side_effect = [b'{"models":[{"model":"qwen3:4b"}]}', b'{"capabilities":["completion"]}']
            self.install(tag)
            self.assertEqual(connection.call_count, 2)
            for call in connection.call_args_list:
                self.assertEqual(call.args, ('127.0.0.1', 11434))
                self.assertEqual(call.kwargs['timeout'], 4)
            requests = connection.return_value.request.call_args_list
            self.assertEqual(requests[0].args[:3], ('GET', '/api/tags', None))
            self.assertEqual(requests[1].args[:2], ('POST', '/api/show'))
            self.assertEqual(json.loads(requests[1].args[2]), {'model': tag})
        cfg = json.loads((m.TARGET / 'settings.json').read_text())
        self.assertEqual((cfg['local_model'], cfg['ollama_model']), (tag, tag))

    def test_reject_cloud_unavailable_and_nonchat(self):
        m = self.m
        for tag in ('remote:cloud', 'abc\nxyz', 'abc?key=1'):
            self.assertFalse(m.local_model(tag))
        for rows, show in [([], {}), ([{'model':'a', 'remote_host':'example'}], {}),
                           ([{'model':'a'}], {'capabilities':['embedding']}),
                           ([{'model':'a'}], {'capabilities':['completion'], 'remote_model':'b'})]:
            with patch.object(m, 'model_info', side_effect=[{'models': rows}, show]):
                self.assertFalse(m.local_model('a'))

    def test_cancel_and_avoid_conflicts(self):
        m = self.m
        with patch('builtins.input', side_effect=['n']), self.assertRaises(SystemExit):
            m.setup(m.TARGET)
        self.units += b'larpvoice.service disabled disabled\n'
        with self.assertRaisesRegex(ValueError, 'existing user voice'):
            self.install()
        self.units = b''
        old = m.HOME / '.config/opencode/plugins/larpcode-voice'
        old.mkdir(parents=True)
        (old / 'test').write_text('untouched')
        with self.assertRaisesRegex(ValueError, 'existing voice installation'):
            self.install()
        self.assertEqual((old / 'test').read_text(), 'untouched')
        self.assertFalse(m.TARGET.exists())
        self.assertFalse(m.UNIT.exists())
        self.assertFalse(self.commands)

    def test_rollback(self):
        m = self.m
        self.reload_error = True
        with self.assertRaises(subprocess.CalledProcessError):
            self.install()
        self.assertFalse(m.TARGET.exists())
        self.assertFalse(m.UNIT.exists())
        self.reload_error = False
        self.install()
        self.assertTrue(m.UNIT.is_file())

    def test_stage_preserves_template(self):
        m = self.m
        runtime = m.HOME / 'fixture'
        m.stage(runtime)
        self.assertEqual((runtime / 'settings.json').read_bytes(), (ROOT / 'settings.example.json').read_bytes())
        self.assertEqual((runtime / 'engine.py').read_bytes(), (ROOT / 'src/engine.py').read_bytes())
        self.assertFalse(self.commands)


if __name__ == '__main__':
    unittest.main()
