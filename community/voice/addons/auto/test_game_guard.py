"""Mock all device, server and process checks."""
from pathlib import Path
import json
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import game_guard as g


def process(name, pid=99, exe=''):
    return SimpleNamespace(info=dict(pid=pid, name=name, exe=exe, status='running'))


class Decisions(unittest.TestCase):
    def setUp(self):
        self.config = json.loads(Path(__file__).with_name('settings.example.json').read_text())
        self.proc = Mock()
        self.proc.children.return_value = []
        self.side = Mock()
        self.side.children.return_value = []
        self.engines = {'side': ('small', self.side), 'coder': ('large', self.proc)}
        self.cards = {'small': (0, 6500, 0), 'large': (1, 14000, 0)}
        self.loaded = {key: [] for key in ('side', 'coder')}
        for name, result in [('_devices', self.cards), ('_engines', self.engines),
                             ('_clients', ({}, set())), ('_allocations', []), ('_installed', True)]:
            setattr(self, name, self.enterContext(patch.object(g, name, return_value=result)))
        def resident(port, endpoint):
            self.assertEqual(endpoint, 'ps')
            return self.loaded['side' if port == self.config['side']['port'] else 'coder']
        self.enterContext(patch.object(g, '_models', side_effect=resident))
        self.procs = self.enterContext(patch.object(g.psutil, 'process_iter', return_value=[]))

    def result(self):
        return g.choose_engine(self.config, True)

    def test_cold_and_warm(self):
        self.assertEqual(self.result(), 'coder')
        self.cards['large'] = (1, 5000, 99)
        self.assertEqual(self.result(), 'busy')
        child = Mock(pid=42)
        child.name.return_value = 'llama-server'
        self.proc.children.return_value = [child]
        self._clients.return_value = ({42:(99, 8700)}, {42})
        self._allocations.return_value = [('large', 42, 8700)]
        self.loaded['coder'] = [dict(name=self.config['coder']['model'], size_vram=8000000000)]
        self.assertEqual(self.result(), 'coder')
        self._clients.return_value[0][22] = (5, 1200)
        self.assertEqual(self.result(), 'busy')
        self.loaded['coder'][0]['name'] = 'unrelated'
        self.assertEqual(self.result(), 'busy')

    def test_game_detection(self):
        self.procs.return_value = [process('steam'), process('steamwebhelper')]
        self.assertEqual(self.result(), 'coder')
        self.config['game_processes'] = ['ExampleApp']
        self.procs.return_value.append(process('exampleapp'))
        self.assertEqual(self.result(), 'busy')
        proc = process('game.exe', exe='/s/steamapps/common/Proton 11/files/bin/wine')
        proc.cwd = lambda: '/library/steamapps/common/Example/bin'
        self.procs.return_value = [proc]
        self.assertEqual(self.result(), 'busy')
        proc.info['name'] = 'services.exe'
        self.assertEqual(self.result(), 'coder')

    def test_fail_closed(self):
        self.engines['coder'] = self.engines['side']
        self.assertEqual(self.result(), 'unverified')
        del self.engines['coder']
        self.assertEqual(self.result(), 'unverified')
        self._engines.side_effect = ValueError('sensitive detail')
        self.assertEqual(self.result(), 'blocked')
        self.assertEqual(g.choose_engine(self.config, False), 'blocked')

    def test_uncertain_gpu(self):
        del self.cards['large']
        self.assertEqual(self.result(), 'unverified')
        self.assertEqual(g.choose_engine(self.config, False), 'side')
        self._devices.side_effect = ValueError('sensitive detail')
        self.assertEqual(self.result(), 'blocked')
        self.assertEqual(g.choose_engine(self.config, False), 'blocked')

    def test_cold_assistant_requires_physical_card_and_live_server(self):
        self.assertEqual(g.choose_engine(self.config, False), 'side')
        self._allocations.assert_not_called()
        self._clients.assert_not_called()
        for name in ('missing', 'smal', 'GPU-'):
            self.engines['side'] = (name, self.side)
            for coding in (True, False):
                self.assertEqual(g.choose_engine(self.config, coding), 'blocked')
        self.engines['side'] = ('small', self.side)
        self.side.is_running.return_value = False
        self.assertEqual(self.result(), 'blocked')

    def test_warm_assistant_needs_matching_worker_and_vram(self):
        child = Mock(pid=33)
        child.name.return_value = 'ollama'
        self.side.children.return_value = [child]
        row = dict(name=self.config['side']['model'], size_vram=4200000000)
        self.loaded['side'] = [row]
        for wrong in ([], [('small', 99, 4100)], [('large', 33, 4100)], [('small', 33, 0)],
                      [('small', 33, 4100), ('large', 33, 120)]):
            with self.subTest(placement=wrong):
                self._allocations.return_value = wrong
                self.assertEqual(g.choose_engine(self.config, False), 'blocked')
                self.assertEqual(self.result(), 'blocked')
        self._allocations.return_value = [('small', 33, 4100)]
        for invalid in (0, -1, None, True, 'unknown'):
            self.loaded['side'] = [dict(row, size_vram=invalid)]
            self.assertEqual(self.result(), 'blocked')
        self.loaded['side'] = [dict(row, name='different')]
        self.assertEqual(self.result(), 'blocked')
        self.loaded['side'] = [row]
        self.assertEqual(g.choose_engine(self.config, False), 'side')
        self._allocations.reset_mock()
        self.assertEqual(self.result(), 'coder')
        self._allocations.assert_called_once_with()


class Detection(unittest.TestCase):
    def test_physical_card(self):
        # Generate fictional UUIDs, never embed machine identifiers in the preview.
        other, target = ['GPU-' + '-'.join(x*n for n in (8,4,4,4,12)) for x in 'ab']
        rows = f'0, {other}, 7500, 95\n1, {target}, 13999, 3'
        with patch.object(g, '_run', return_value=rows):
            self.assertEqual(g._devices()[target], (1, '13999', '3'))
        for bad in (rows.replace(target, other), rows.replace('1, ','0, '), rows.replace(target, 'GPU-test')):
            with patch.object(g, '_run', return_value=bad), self.assertRaises(ValueError):
                g._devices()

    def test_clients(self):
        monitor = '0 12 C 100 95 - - - - 6023 0 mock\n1 15 C 80 98 - - - - 8200 0 mock'
        compute = 'card, 15, 8200\nother, 12, 6023'
        with patch.object(g, '_run', side_effect=[compute, monitor]):
            self.assertEqual(g._clients(1, 'card', g._allocations()), ({15:(80, 8200)}, {15}))
        with patch.object(g, '_run', return_value='No monitor data'):
            with self.assertRaises(ValueError):
                g._clients(1, 'card', [])

    def test_driver_memory_column_follows_header(self):
        for extra in ('', 'jpg ofa ', 'jpg ofa another '):
            labels = '# gpu pid type sm mem enc dec ' + extra + 'fb bar1 command'
            cells = '1 15 G 2 3 - - ' + '- ' * len(extra.split()) + '2100 0 game'
            with patch.object(g, '_run', return_value=labels + '\n' + cells):
                readings, _ = g._clients(1, 'card', [])
                self.assertEqual(readings[15], (2, 2100))
                with patch.object(g.psutil, 'process_iter', return_value=[]):
                    self.assertTrue(g._busy(readings, set(), 1, set()))

    def test_local_tag_must_be_unique_and_installed(self):
        service = {'port': 11434, 'model': 'test:latest'}
        tag = {'name': service['model'], 'model': service['model'], 'size': 123}
        for rows in ([], [tag, tag], [dict(tag, size=0)], [dict(tag, model='alias:cloud')],
                     [dict(tag, remote_host='remote.invalid')], [dict(tag, remote_model='other')]):
            with patch.object(g, '_models', return_value=rows), patch.object(g, '_query') as lookup:
                self.assertFalse(g._installed(service))
                lookup.assert_not_called()
        info = {'capabilities': ['completion', 'tools']}
        with patch.object(g, '_models', return_value=[tag]), patch.object(g, '_query', return_value=info) as meta:
            self.assertTrue(g._installed(service))
            meta.assert_called_once_with(11434, 'show', {'model': 'test:latest'})
            for invalid in (dict(info, remote_model='other'), dict(info, remote_host='remote.invalid'),
                            dict(info, error='unavailable'), {'capabilities': ['completion']}):
                meta.return_value = invalid
                self.assertFalse(g._installed(service))

    def test_metadata_never_follows_redirect(self):
        with patch.object(g.http.client, 'HTTPConnection') as connect:
            client = connect.return_value
            client.getresponse.return_value.status = 307
            with self.assertRaises(ValueError):
                g._query(11435, 'tags')
            connect.assert_called_once_with('127.0.0.1', 11435, timeout=1)
            self.assertEqual(client.request.call_count, 1)
            client.close.assert_called_once()

    def test_local_listener(self):
        proc = Mock(info={'name':'ollama'})
        proc.uids.return_value.real = g.os.getuid()
        proc.exe.return_value = '/bin/ollama'
        proc.net_connections.return_value = [SimpleNamespace(status='LISTEN', laddr=('127.0.0.1', 11434))]
        proc.environ.return_value = {'CUDA_VISIBLE_DEVICES':'GPU-test','OLLAMA_NO_CLOUD':'1'}
        config = dict(side=dict(port=11434), coder=dict(port=11435))
        with patch.object(g.psutil, 'process_iter', return_value=[proc]):
            self.assertEqual(g._engines(config)['side'][0], 'GPU-test')
            proc.environ.return_value.pop('OLLAMA_NO_CLOUD')
            with self.assertRaises(ValueError):
                g._engines(config)
