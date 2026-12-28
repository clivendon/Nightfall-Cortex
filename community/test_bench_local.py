"""Offline benchmark tests with synthetic replies."""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("bench", Path(__file__).with_name("bench_local.py"))
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)
TAG = "fixture:small"


def answer(content="", **kwargs):
    return {"model": TAG, "done": True, "message": {"role": "assistant", "content": content, **kwargs}}


def replies():
    return [
        {"models": [{"name": TAG, "model": TAG, "size": 100000, "digest": "a" * 64}]},
        {"model_info": {"general.architecture": "fixture"}},
        answer(tool_calls=[{"function": {"name": "lookup_bin", "arguments": {"aisle": "K", "bin": 23}}}]),
        answer('{"available":12,"sku":"VN-802"}'),
        answer('{"actual":2,"fixed":3,"line":2}'),
    ]


class Checks(unittest.TestCase):
    def test_independent_synthetic_probes(self):
        api = Mock(side_effect=replies())
        self.assertEqual(bench.run(TAG, api)["passed"], 3)
        self.assertEqual([c.args[0] for c in api.call_args_list], ["tags", "show", "chat", "chat", "chat"])
        body = api.call_args_list[3].args[1]
        self.assertEqual(body["messages"][-1]["role"], "tool")
        self.assertEqual(json.loads(body["messages"][-1]["content"])["reserved"], 5)
        self.assertNotIn("tools", api.call_args_list[4].args[1])

    def test_guidance_matches_fork(self):
        path = Path(__file__).resolve().parents[1] / "packages/core/src/session/model-request.ts"
        if not path.exists():
            self.skipTest("Requires the source checkout")
        self.assertIn(json.dumps(bench.TOOL_GUIDANCE), path.read_text(encoding="utf-8"))

    def test_modes_preserve_raw_messages(self):
        for guided, think in ((True, True), (False, True), (True, False), (False, False)):
            api = Mock(side_effect=replies())
            summary = bench.run(TAG, api, guided=guided, think=think)
            self.assertEqual(summary["passed"], 3)
            for call, name in zip(api.call_args_list[2:], bench.CASES):
                data = call.args[1]
                self.assertIs(data["think"], think)
                self.assertEqual(data["options"]["num_predict"], 1024 if think else 256)
                messages = data["messages"]
                if guided and name != "code_review":
                    self.assertEqual(messages[0], {"role": "system", "content": bench.TOOL_GUIDANCE})
                    messages = messages[1:]
                self.assertEqual(messages[0]["role"], "user")
                self.assertEqual(messages, bench.CASES[name][0])

    def test_reasoning_private_and_strict_output(self):
        for extra in ([], ["--json"]):
            data = replies()
            for reply in data[2:]:
                reply["message"]["thinking"] = "private fixture"
            data[4]["message"]["content"] = "private fixture " + data[4]["message"]["content"]
            buf = io.StringIO()
            argv = ["bench", TAG, "--guided", "--think", *extra]
            with patch.object(bench, "request", side_effect=data) as api, patch.object(bench.sys, "argv", argv), \
                    contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                self.assertEqual(bench.main(), 1)
            self.assertTrue(api.call_args_list[-1].args[-1]["think"])
            self.assertNotIn("private fixture", buf.getvalue())
            if extra:
                summary = json.loads(buf.getvalue())
                self.assertTrue(summary["guided"] and summary["think"])
                self.assertEqual(summary["passed"], 2)

    def test_wrong_arguments(self):
        for bad in ({"aisle": "K"}, {"aisle": "K", "bin": "23"}, {"aisle": "K", "bin": 23.0},
                    {"aisle": "K", "bin": 23, "extra": True}, None):
            data = replies()
            data[2]["message"]["tool_calls"][0]["function"]["arguments"] = bad
            self.assertEqual(bench.run(TAG, Mock(side_effect=data))["passed"], 2)

    def test_repeated_call_is_not_a_result(self):
        data = replies()
        data[3]["message"]["tool_calls"] = data[2]["message"]["tool_calls"]
        data[2]["message"]["tool_calls"] *= 2
        self.assertEqual(bench.run(TAG, Mock(side_effect=data))["passed"], 1)

    def test_strict_data_only(self):
        for invalid in ('{"available":12,"sku":"VN-802","sku":"VN-802"}',
                        '{"available":17,"sku":"VN-802"}', '{"available":12.0,"sku":"VN-802"}',
                        'raise Exception("Never execute this")', 'Look at this JSON {}'):
            data = replies()
            data[3] = answer(invalid)
            data[4] = answer('{"actual":2,"fixed":4,"line":2}')
            self.assertEqual(bench.run(TAG, Mock(side_effect=data))["passed"], 1)

    def test_invalid_tags_never_contact_service(self):
        api = Mock()
        for name in ("fixture", "fixture:cloud", "REMOTE:latest", "fixture:a-cloud", "https://elsewhere:x"):
            with self.assertRaises(bench.Refused):
                bench.run(name, api)
        api.assert_not_called()

    def test_denies_aliases_and_remote_metadata(self):
        for index, edit in [(0, {"remote_model": "abc"}), (0, {"name": "elsewhere"}),
                            (0, {"size": 0}), (1, {"remote_host": "example.invalid"}),
                            (1, {"model_info": {}}), (1, {"modelfile": "FROM another:cloud"})]:
            data = replies()
            (data[0]["models"][0] if index == 0 else data[1]).update(edit)
            api = Mock(side_effect=data)
            with self.assertRaises(bench.Refused):
                bench.run(TAG, api)
            self.assertLessEqual(api.call_count, 2)

    def test_loopback_redirect_rejected(self):
        with patch.object(bench.http.client, "HTTPConnection") as http:
            conn = http.return_value
            conn.getresponse.return_value.status = 302
            with self.assertRaises(bench.Refused):
                bench.request(11435, 9, "tags")
            http.assert_called_once_with("127.0.0.1", 11435, timeout=9)
            conn.request.assert_called_once()
            conn.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
