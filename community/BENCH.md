# Quick local Ollama check

Run this manually from a source checkout when you want to check an already
installed chat model. It uses Python 3.8+ and the standard library. Pick the
exact local name including the tag from your Ollama inventory. Replace
`YOUR_MODEL:TAG` in the command.

**Linux**

```sh
python3 -IB community/bench_local.py YOUR_MODEL:TAG
```

**Windows PowerShell**

```powershell
py -3 -IB community/bench_local.py YOUR_MODEL:TAG
```

Add `--port 11435` for a second local Ollama instance, `--timeout 120` for
a longer socket timeout or `--json` for structured results. The default is
port 11434 and a 90-second socket timeout. The server selects the GPU. Choose
an idle machine since loading the model can compete with a game or change
model residency. Each request asks Ollama to retain the model for 30 seconds.

## Compare prompting and reasoning

Use the same local name, port and hardware for each run. On Windows,
replace `python3` with `py -3`.

```sh
python3 -IB community/bench_local.py YOUR_MODEL:TAG
python3 -IB community/bench_local.py YOUR_MODEL:TAG --guided
python3 -IB community/bench_local.py YOUR_MODEL:TAG --think
python3 -IB community/bench_local.py YOUR_MODEL:TAG --think --guided
```

The first run is the raw baseline. Compare the first two runs to see whether
the Nightfall Cortex tool instruction helps. Compare the last two for the same
question with reasoning enabled. `--guided` prepends the exact local tool
instruction from [model-request.ts](../packages/core/src/session/model-request.ts)
to both tool checks. The code review has no tools and stays unchanged.

The default sets Ollama's `think` flag to false with a 256-token limit.
`--think` sets it to true and raises the limit to 1,024 tokens so there is
room to reason. That can take longer. Comparing across these two modes
changes both reasoning and the token budget. Some models reject reasoning.
The benchmark ignores separate reasoning fields and prints no model text.
If a model puts notes in its final JSON answer, strict grading still fails.
Use `--json` to include both flags, token budget and timings in each report.

## What a score means

| Check | Pass condition |
| --- | --- |
| tool_args | A single synthetic warehouse lookup with both correct arguments and types |
| tool_result | Exact JSON with the SKU and calculated stock from an invented tool reply |
| code_review | Exact JSON identifying a rounding bug and both old and corrected results |

Each prompt stands alone. No output is executed and no tool actually runs.
Extra fields, duplicate keys, text around JSON and wrong numeric types fail.
A fixed seed and zero temperature reduce variation. Times include model
loading, so compare warm runs on the same machine. Three passes are a basic
compatibility check. Larger coding tasks need separate testing.

Exit code 0 means all three passed. Code 1 means a check failed, including
an unsupported chat feature. Code 2 means an input, connection or preflight
problem. Any HTTP failure is shown without printing raw model responses.

The script only contacts `127.0.0.1`, ignores HTTP proxies, refuses redirects,
rejects cloud or remote tags and checks the local model metadata before
sending the three synthetic prompts. Use a trusted local Ollama service.
A client cannot prove how another process routes its requests. The script
doesn't pull models, read account files, inspect projects or save prompts.
Your Ollama server may log requests.

For isolated unit tests run `python3 -IB community/test_bench_local.py`
or `py -3 -IB community/test_bench_local.py`. These tests use mock data
only and require no running server.
