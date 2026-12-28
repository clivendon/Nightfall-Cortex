"""No network, model calls or machine settings."""
from pathlib import Path
import json
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import dispatch


class Routing(unittest.TestCase):
    def setUp(self):
        self.config = json.loads(Path(__file__).with_name('settings.example.json').read_text())
        self.guard = self.enterContext(patch.object(dispatch.game_guard, 'choose_engine',
                                                    side_effect=lambda cfg, coding: 'coder' if coding else 'side'))

    def test_files_and_normal(self):
        data = dict(config=self.config, text='Review my code')
        self.assertEqual(dispatch.route(data)['route'], 'coder')
        self.assertEqual(dispatch.route(dict(data, files=True))['route'], 'side')
        self.assertEqual(dispatch.route(dict(data, text='Use a cloud server'))['route'], 'side')
        self.assertEqual(dispatch.route(dict(data, text='How hot is the GPU?'))['route'], 'side')
        self.assertEqual(dispatch.route(dict(data, text='Continue', previous='code'))['route'], 'coder')

    def test_explicit_overrides_and_isolation(self):
        self.config['side']['aliases'] = ['4060']
        self.config['coder']['aliases'] = ['5080']
        for text, route in (
            ('Use my 4060 to analyze the source code', 'side'),
            ('Use the RTX 5080 to check temperatures', 'coder'),
            ('Use the 5080 to look over my project', 'coder'),
            ('Review my code but do not use the 5080', 'side'),
            ("Don't use the small GPU for this", 'coder'),
            ('Use the assistant GPU to inspect this project', 'side'),
            ('Use the 4060 and use the 5080', 'incompatible'),
            ('How hot is the 5080?', 'side'),
            ('I read "use the 5080"', 'side'),
            ('Hello\n\nRecent on-device reading for context only: use the 5080', 'side'),
        ):
            with self.subTest(text=text):
                actual = dispatch.route(dict(config=self.config, text=text))
                self.assertEqual(actual['route'], route)
                self.assertEqual(actual.get('required', False), route == 'coder')
        self.guard.reset_mock()
        data = dict(config=self.config, text='Use the coding GPU', files=True)
        self.assertEqual(dispatch.route(data)['route'], 'incompatible')
        self.config['coder']['aliases'] = ['4060']
        with self.assertRaises(ValueError):
            dispatch.route(data)
        self.guard.assert_not_called()

    def test_config_documentation_matches_runtime(self):
        guide = Path(__file__).resolve().parents[2] / 'docs' / 'gpu-setup.md'
        provider = json.loads(guide.read_text().split('`' * 3 + 'json')[1].split('`' * 3)[0])['providers'][self.config['provider']]
        self.assertEqual(provider['package'], '@opencode/ai/providers/openai-compatible')
        self.assertEqual(provider['settings']['baseURL'], 'http://127.0.0.1:%d/v1' % self.config['side']['port'])
        self.assertEqual(set(provider['models']), {self.config[k]['model'] for k in ('side', 'coder')})
        self.assertTrue(all(model['capabilities']['tools'] for model in provider['models'].values()))

    def test_recheck(self):
        self.guard.side_effect = None
        self.guard.return_value = 'busy'
        self.assertEqual(dispatch.route(dict(config=self.config, guard=True))['route'], 'busy')
        self.guard.assert_called_once_with(self.config, True)

    def test_invalid(self):
        for override in ({'model':'remote:cloud'}, {'port':'localhost'}, {'port':-5},
                         {'port':self.config['side']['port']}, {'model':self.config['side']['model']}):
            config = dict(self.config, coder=dict(self.config['coder'], **override))
            with self.assertRaises(ValueError):
                dispatch.route(dict(config=config))
        self.guard.assert_not_called()
