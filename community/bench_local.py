#!/usr/bin/env python3
"""Three synthetic checks for a locally installed Ollama model. No tools run."""

import argparse
import http.client
import json
import re
import sys
import time

MAX_BYTES = 4 * 1024 * 1024
# Match the local-model guard in packages/core/src/session/model-request.ts.
TOOL_GUIDANCE = (
    "Always include every required tool argument with its correct JSON type. "
    "Check required fields against the tool schema before calling. Never invent a missing value."
)
TOOL = {"type": "function", "function": {
    "name": "lookup_bin", "description": "Read a warehouse bin's stock counts.",
    "parameters": {"type": "object", "properties": {
        "aisle": {"type": "string"}, "bin": {"type": "integer"}},
        "required": ["aisle", "bin"], "additionalProperties": False}}}
ARGS = {"aisle": "K", "bin": 23}
QUERY = {"role": "user", "content": "Call lookup_bin once for aisle K, bin 23. Use the tool, not prose."}
CASES = {
    "tool_args": ([QUERY], None),
    "tool_result": ([
        {"role": "user", "content": "Look up aisle K bin 23. Return only JSON with keys sku (string) "
         "and available (integer, on_hand minus reserved)."},
        {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "lookup_bin", "arguments": ARGS}}]},
        {"role": "tool", "tool_name": "lookup_bin",
         "content": '{"sku":"VN-802","reserved":5,"on_hand":17}'}],
        {"sku": "VN-802", "available": 12}),
    "code_review": ([{"role": "user", "content":
        "Review this Python function. It should return the minimum number of 4-seat cars "
        "for n people. Line 1 is def cars(n): and line 2 is return n // 4. "
        "Return only a JSON object with three integer fields, line (buggy line number), "
        "actual (current result for 9 people), and fixed (correct result for 9 people)."}],
        {"line": 2, "actual": 2, "fixed": 3}),
}


class Refused(Exception):
    pass


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def request(port, timeout, route, body=None):
    # A direct connection ignores proxy variables and never follows redirects.
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request("GET" if body is None else "POST", "/api/" + route,
                     None if body is None else json.dumps(body), {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise Refused(f"{route} returned HTTP {response.status}")
        data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise Refused("oversized response")
        result = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
        if not isinstance(result, dict) or "error" in result:
            raise Refused("unexpected Ollama response")
        return result
    finally:
        conn.close()


def local(tag, api):
    if (not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._/-]*:[A-Za-z0-9_][A-Za-z0-9._-]*", tag)
            or any(mark in tag.lower() for mark in ("cloud", "remote", "..", "//", "/:"))):
        raise Refused("specify an installed local name:tag, without cloud or remote aliases")
    models = api("tags").get("models")
    if not isinstance(models, list):
        raise Refused("cannot verify local inventory")
    matches = [m for m in models if isinstance(m, dict) and m.get("name") == tag]
    if len(matches) != 1:
        raise Refused("exact name:tag missing or ambiguous in Ollama")
    info = matches[0]
    if (type(info.get("size")) is not int or info["size"] <= 0
            or not re.fullmatch(r"(?:sha256:)?[0-9a-fA-F]{64}", str(info.get("digest", "")))):
        raise Refused("missing local model size or digest")
    check_metadata(info, tag)
    shown = api("show", {"model": tag})
    check_metadata(shown, tag)
    if not isinstance(shown.get("model_info"), dict) or not shown["model_info"].get("general.architecture"):
        raise Refused("missing local model architecture")


def check_metadata(obj, tag):
    if obj.get("model", tag) != tag or obj.get("name", tag) != tag:
        raise Refused("unexpected model alias")
    for key, value in obj.items():
        if value and ("cloud" in key.lower() or "remote" in key.lower()
                      or key in ("modelfile", "details") and re.search(r"(?i)\b(?:cloud|remote)\b", str(value))):
            raise Refused("remote model metadata")


def exact(obj, expected):
    return (type(obj) is dict and obj.keys() == expected.keys()
            and all(type(obj[k]) is type(v) and obj[k] == v for k, v in expected.items()))


def passed(message, expected):
    if not isinstance(message, dict) or message.get("role") != "assistant":
        return False
    calls = message.get("tool_calls") or []
    if expected is None:
        if not isinstance(calls, list) or len(calls) != 1 or not isinstance(calls[0], dict):
            return False
        fn = calls[0].get("function")
        return (isinstance(fn, dict) and fn.get("name") == "lookup_bin" and exact(fn.get("arguments"), ARGS))
    if calls or not isinstance(message.get("content"), str):
        return False
    try:
        return exact(json.loads(message["content"], object_pairs_hook=unique), expected)
    except (ValueError, RecursionError):
        return False


def run(tag, api, *, guided=False, think=False):
    local(tag, api)
    results = {}
    budget = 1024 if think else 256
    for name, (messages, expected) in CASES.items():
        data = {"model": tag, "messages": messages, "stream": False, "think": think,
                "options": {"temperature": 0, "seed": 42, "num_predict": budget}, "keep_alive": "30s"}
        if name != "code_review":
            data["tools"] = [TOOL]
            if guided:
                data["messages"] = [{"role": "system", "content": TOOL_GUIDANCE}, *messages]
        start = time.monotonic()
        try:
            result = api("chat", data)
            if result.get("model") != tag:
                raise Refused("unexpected model in reply")
            ok = result.get("done") is True and passed(result.get("message"), expected)
            status = "pass" if ok else "fail"
        except Refused as exc:
            status = str(exc)
        results[name] = {"status": status, "seconds": round(time.monotonic() - start, 2)}
    return {"passed": sum(r["status"] == "pass" for r in results.values()),
            "total": len(CASES), "guided": guided, "think": think, "num_predict": budget,
            "checks": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", help="Exact installed Ollama name:tag")
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--timeout", type=int, default=90, help="Socket timeout in seconds")
    parser.add_argument("--guided", action="store_true", help="Apply Nightfall Relay's local tool instruction")
    parser.add_argument("--think", action="store_true", help="Enable Ollama reasoning with a 1024-token budget")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not (1024 <= args.port <= 65535 and 1 <= args.timeout <= 600):
        parser.error("Use port 1024-65535 and timeout 1-600.")
    try:
        summary = run(args.model, lambda *values: request(args.port, args.timeout, *values),
                      guided=args.guided, think=args.think)
    except Refused as exc:
        summary = {"error": str(exc)}
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        summary = {"error": "Local Ollama unavailable, timed out or returned invalid data."}
    if args.json:
        print(json.dumps(summary))
    elif "error" in summary:
        print(summary["error"], file=sys.stderr)
    else:
        mode = "guided" if args.guided else "raw"
        print(f"{summary['passed']}/{summary['total']} passed ({mode}, think {'on' if args.think else 'off'})")
        for name, check in summary["checks"].items():
            print(f"{name:12} {check['status']} ({check['seconds']}s)")
    if "error" in summary:
        return 2
    return 0 if summary["passed"] == summary["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
