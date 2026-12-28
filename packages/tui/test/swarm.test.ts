import { afterEach, expect, test } from "bun:test"
import { discover, runSwarm, zenWorker, type Update, type Worker } from "../src/swarm"

const main: Worker = { name: "Main", kind: "local", model: "qwen3:4b", url: "http://127.0.0.1:11434" }
const side: Worker = { name: "Side", kind: "local", model: "gemma:4b", url: "http://127.0.0.1:11435" }
const cloud: Worker = {
  name: "Cloud",
  kind: "cloud",
  model: "deepseek-v4.1-flash-free",
  url: "https://opencode.ai/zen/v1/chat/completions",
}
test("Swarm cloud workers use only the free Zen endpoint and model", () => {
  expect(zenWorker("Cloud")).toEqual(cloud)
})

const task = "Check this synthetic example"
const original = globalThis.fetch
afterEach(() => {
  globalThis.fetch = original
})

type Call = { url: string; body: string; redirect?: RequestRedirect; signal?: AbortSignal | null }
function intercept(reply: (call: Call, index: number) => Response | Promise<Response>) {
  const calls: Call[] = []
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const call = {
      url: input instanceof Request ? input.url : String(input),
      body: String(init?.body ?? ""),
      redirect: init?.redirect,
      signal: init?.signal,
    }
    calls.push(call)
    return reply(call, calls.length - 1)
  }) as typeof fetch
  return calls
}

function local(content: string, done_reason = "stop") {
  return Response.json({
    message: { role: "assistant", content },
    done: true,
    done_reason,
    eval_count: 48,
    eval_duration: 2_000_000_000,
  })
}
function remote(content: string, finish_reason = "stop") {
  return Response.json({ choices: [{ message: { role: "assistant", content }, finish_reason }] })
}
function start(workers: Worker[], signal = new AbortController().signal) {
  const updates: Update[] = []
  const result = runSwarm(task, workers, signal, (row) => updates.push(row))
  return { updates, result }
}

test("discovery only checks resident local models, including when one engine is down", async () => {
  const calls = intercept(({ url }) => {
    if (url.startsWith(side.url)) throw new Error("offline")
    return Response.json({
      models: [
        { model: "remote:cloud", name: "remote:cloud", context_length: 4096 },
        { model: main.model, name: main.model, context_length: 4096 },
      ],
    })
  })
  const workers = await discover([11434, 11435], new AbortController().signal)
  expect(calls.map((c) => c.url).sort()).toEqual([main.url + "/api/ps", side.url + "/api/ps"])
  expect(workers).toHaveLength(1)
  expect(workers[0]).toMatchObject({ kind: "local", model: main.model, url: main.url })
})

test("discovery skips malformed rows and retains the valid resident model's context", async () => {
  const calls = intercept(({ url }) => {
    if (url.endsWith("/api/chat")) return local("answer")
    return Response.json({
      models: [
        null,
        "invalid",
        [],
        { name: side.model, remote_host: "remote" },
        { name: side.model, model: main.model },
        { name: side.model, error: "unavailable" },
        { name: main.model, model: main.model, context_length: 8192 },
      ],
    })
  })
  const workers = await discover([11434], new AbortController().signal)
  expect(workers).toEqual([{ ...main, name: "Local 1" }])
  await start(workers).result
  expect(calls.map((call) => call.url)).toEqual([main.url + "/api/ps", main.url + "/api/chat"])
  expect(JSON.parse(calls[1].body).options.num_ctx).toBe(8192)
})

test("discovery probes each port once and discards late results on cancellation", async () => {
  const controller = new AbortController()
  const gate = Promise.withResolvers<void>()
  const calls = intercept(async ({ url }) => {
    if (url.startsWith(side.url)) await gate.promise
    return Response.json({ models: [{ model: main.model }] })
  })
  const pending = discover([11434, 11434, 11435, 11435], controller.signal)
  await Bun.sleep(0)
  controller.abort()
  gate.resolve()
  expect(await pending).toEqual([])
  expect(calls.map((call) => call.url)).toEqual([main.url + "/api/ps", side.url + "/api/ps"])
  expect(calls[1].signal?.aborted).toBe(true)
})

test("reviewers start together and synthesis stays local even when cloud is first", async () => {
  const gate = Promise.withResolvers<void>()
  const calls = intercept(async ({ url }, index) => {
    await gate.promise
    if (url === cloud.url) return remote("cloud-answer")
    return local(index === 3 ? "final-answer" : url.startsWith(main.url) ? "private-main" : "private-side")
  })
  const { updates, result } = start([cloud, main, side])
  await Bun.sleep(0)
  const pending = calls.length
  gate.resolve()
  await result
  expect(pending).toBe(3)
  expect(calls).toHaveLength(4)
  expect(calls.every((call) => call.redirect === "error")).toBe(true)
  expect(calls[3].url).toBe(main.url + "/api/chat")
  for (const answer of ["cloud-answer", "private-main", "private-side"]) expect(calls[3].body).toContain(answer)
  expect(calls.filter((call) => call.url === cloud.url)).toHaveLength(1)
  expect(updates).toContainEqual(expect.objectContaining({ name: main.name, state: "done", tps: 24 }))
  expect(updates.at(-1)).toMatchObject({ name: "Synthesis", state: "done", text: "final-answer" })
})

test("a failed main worker does not send local results to the cloud", async () => {
  const calls = intercept(({ url }) => {
    if (url.startsWith(main.url)) return new Response("untrusted diagnostics", { status: 503 })
    if (url === cloud.url) return remote("cloud-answer")
    return local("private-side")
  })
  const { updates, result } = start([main, cloud, side])
  await result
  expect(updates).toContainEqual(expect.objectContaining({ name: main.name, state: "failed" }))
  expect(calls.at(-1)?.url).toBe(side.url + "/api/chat")
  expect(calls.at(-1)?.body).toContain("cloud-answer")
  expect(calls.filter((c) => c.url === cloud.url).some((c) => c.body.includes("private-side"))).toBe(false)
})

test("truncated work retries once, discards the partial answer and stops on a second cutoff", async () => {
  const calls = intercept(({ url }, index) => {
    if (url === cloud.url) return remote("partial-cloud", "length")
    return index === 0 ? local("partial-local", "length") : local("complete")
  })
  const { updates, result } = start([main, cloud])
  await result
  expect(calls).toHaveLength(4)
  expect(JSON.stringify(updates)).not.toContain("partial-")
  expect(updates).toContainEqual(
    expect.objectContaining({ name: main.name, state: "done", text: "complete", tokens: 96, tps: 24 }),
  )
  expect(updates).toContainEqual(expect.objectContaining({ name: cloud.name, state: "failed" }))
})

test("invalid destinations or model routes fail before any task is sent", async () => {
  const calls = intercept(() => local("unexpected"))
  for (const bad of [
    { ...main, url: "http://127.0.0.1:11434@example.org" },
    { ...main, model: "example:cloud" },
    { ...cloud, url: cloud.url + "/other" },
    { ...cloud, model: "paid" },
  ]) {
    await expect(runSwarm(task, [side, bad], new AbortController().signal, () => {})).rejects.toThrow()
  }
  expect(calls).toHaveLength(0)
})

test("cancellation reaches pending requests and prevents synthesis", async () => {
  const controller = new AbortController()
  const calls = intercept(
    ({ signal }) =>
      new Promise<Response>((_, reject) => {
        signal?.addEventListener("abort", () => reject(new Error("aborted")), { once: true })
      }),
  )
  const { result, updates } = start([main, side], controller.signal)
  await Bun.sleep(0)
  controller.abort()
  await result
  expect(calls).toHaveLength(2)
  expect(calls.every((c) => c.signal?.aborted)).toBe(true)
  expect(updates.some((row) => row.name === "Synthesis")).toBe(false)
})

test("the resident context survives discovery and workers cannot redirect synthesis mid-review", async () => {
  const calls = intercept(({ url }) => {
    if (url.endsWith("/api/ps"))
      return Response.json({ models: [{ name: main.model, model: main.model, context_length: 12288 }] })
    return url === cloud.url ? remote("cloud-only") : local("private")
  })
  const workers = await discover([11434], new AbortController().signal)
  const { result } = start([...workers, cloud])
  Object.assign(workers[0], cloud)
  await result
  expect(calls).toHaveLength(4)
  expect(calls[3].url).toBe(main.url + "/api/chat")
  expect(JSON.parse(calls[3].body).options.num_ctx).toBe(12288)
  expect(calls.filter((c) => c.url === cloud.url)).toHaveLength(1)
})

test("tool calls are not accepted as reviews and terminal escapes are stripped", async () => {
  const calls = intercept(({ url }) => {
    if (url === cloud.url) {
      return Response.json({
        choices: [{ message: { content: "fake success", tool_calls: [{}] }, finish_reason: "stop" }],
      })
    }
    return local("ok\u001b[31m")
  })
  const { result, updates } = start([main, cloud])
  await result
  expect(calls).toHaveLength(2)
  expect(updates).toContainEqual(expect.objectContaining({ name: cloud.name, state: "failed" }))
  expect(updates.find((row) => row.state === "done")?.text).toMatch(/^ok[^\u001b]*$/)
})

test("split NDJSON and SSE frames assemble complete multilingual reviews before synthesis", async () => {
  const calls = intercept(({ url }) => {
    const online = url === cloud.url
    const body = online
      ? 'data: {"choices":[{"delta":{"content":"cloud 🌿"},"finish_reason":null}]}\r\n\r\ndata: {"choices":[{"delta":{"content":" reply"},"finish_reason":"stop"}]}\r\n\r\ndata: [DONE]\r\n\r\n'
      : '{"message":{"role":"assistant","content":"local 🌙"},"done":false}\n{"message":{"role":"assistant","content":" reply"},"done":false}\n{"message":{"role":"assistant","content":""},"done":true,"done_reason":"stop","eval_count":12,"eval_duration":500000000}\n'
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        for (const byte of new TextEncoder().encode(body)) controller.enqueue(Uint8Array.of(byte))
        controller.close()
      },
    })
    return new Response(stream, { headers: { "Content-Type": online ? "text/event-stream" : "application/x-ndjson" } })
  })
  const { result, updates } = start([main, cloud])
  await result
  expect(calls).toHaveLength(3)
  expect(calls.every((c) => JSON.parse(c.body).stream)).toBe(true)
  expect(calls[2].body).toContain("local 🌙 reply")
  expect(calls[2].body).toContain("cloud 🌿 reply")
  expect(updates.at(-1)).toMatchObject({ name: "Synthesis", state: "done", tps: 24 })
})

test("a stream closing before its finish marker cannot be used for synthesis", async () => {
  const calls = intercept(({ url }) =>
    url === cloud.url
      ? new Response('data: {"choices":[{"delta":{"content":"partial"},"finish_reason":null}]}\n\n', {
          headers: { "Content-Type": "text/event-stream" },
        })
      : new Response('{"message":{"content":"partial"},"done":false}\n', {
          headers: { "Content-Type": "application/x-ndjson" },
        }),
  )
  const { result, updates } = start([main, cloud])
  await result
  expect(calls).toHaveLength(2)
  expect(updates.filter((row) => row.state === "failed")).toHaveLength(2)
})

function delta(content: string, finish_reason: string | null) {
  return "data: " + JSON.stringify({ choices: [{ delta: { content }, finish_reason }] }) + "\n\n"
}
const done = "data: [DONE]\n\n"
const stop = delta("answer", "stop")
const clipped = delta("cut off", "length")

for (const [label, body] of [
  ["a stop overriding a cutoff", clipped + stop + done],
  ["content after a stop", stop + delta("extra", null) + done],
  ["content after [DONE]", stop + done + delta("extra", null)],
  ["a finish after premature [DONE]", delta("partial", null) + done + stop],
]) {
  test("SSE rejects " + label + " before synthesis", async () => {
    const calls = intercept(({ url }) => (url === cloud.url ? new Response(body) : local("ready")))
    const { result, updates } = start([main, cloud])
    await result
    expect(updates).toContainEqual(expect.objectContaining({ name: cloud.name, state: "failed" }))
    expect(calls).toHaveLength(2)
  })
}

test("an Ollama terminal frame cannot override an earlier cutoff", async () => {
  const calls = intercept(
    () =>
      new Response(
        '{"message":{"content":"cut off"},"done":true,"done_reason":"length"}\n' +
          '{"message":{"content":"extra"},"done":true,"done_reason":"stop"}\n',
      ),
  )
  const { result, updates } = start([main])
  await result
  expect(updates.at(-1)).toMatchObject({ state: "failed" })
  expect(calls).toHaveLength(1)
})

test("SSE usage-only trailers count both attempts while the reply keeps only the successful text", async () => {
  const calls = intercept((_, index) => {
    const usage = { choices: [], usage: { completion_tokens: index ? 12 : 48 } }
    return new Response((index ? stop : clipped) + "data: " + JSON.stringify(usage) + "\n\n" + done)
  })
  const { result, updates } = start([cloud])
  await result
  expect(calls.map((call) => JSON.parse(call.body).max_tokens)).toEqual([4096, 6144])
  expect(updates.at(-1)).toMatchObject({ state: "done", text: "answer", tokens: 60 })
})

function meter(tokens: number) {
  return "data: " + JSON.stringify({ choices: [], usage: { completion_tokens: tokens } }) + "\n\n"
}

for (const [label, bodies] of [
  ["one reply", [stop + meter(12) + meter(89) + meter(12) + done]],
  ["a discarded draft", [clipped + meter(48) + meter(89) + done, stop + meter(12) + done]],
  ["a successful retry", [clipped + meter(48) + done, stop + meter(12) + meter(89) + done]],
] as const) {
  test("conflicting final SSE counts leave the total unknown for " + label, async () => {
    const calls = intercept((_, i) => new Response(bodies[i]))
    const { result, updates } = start([cloud])
    await result
    expect(calls).toHaveLength(bodies.length)
    expect(updates.at(-1)).toMatchObject({ state: "done", text: "answer" })
    expect(updates.at(-1)?.tokens).toBeUndefined()
  })
}

test("SSE accepts a repeated final count after an interim usage estimate", async () => {
  intercept(() => new Response(delta("first ", null) + meter(5) + stop + meter(12) + meter(12) + done))
  const { result, updates } = start([cloud])
  await result
  expect(updates.at(-1)).toMatchObject({ state: "done", text: "first answer", tokens: 12 })
})

const meteredStop =
  'data: {"choices":[{"delta":{"content":"answer"},"finish_reason":"stop"}],"usage":{"completion_tokens":12}}\n\n'

for (const [label, body, tokens] of [
  ["an interim estimate only", meter(5) + stop, undefined],
  ["a count on the final choice", meteredStop, 12],
  ["a matching trailer", meteredStop + meter(12), 12],
  ["a conflicting trailer", meteredStop + meter(89), undefined],
] as const) {
  test("SSE final accounting with " + label, async () => {
    intercept(() => new Response(delta("first ", null) + body + done))
    const { result, updates } = start([cloud])
    await result
    expect(updates.at(-1)).toMatchObject({ state: "done", text: "first answer" })
    expect(updates.at(-1)?.tokens).toBe(tokens)
  })
}

test("a retry with missing usage never reports the final attempt as the total", async () => {
  const usage = 'data: {"choices":[],"usage":{"completion_tokens":12}}\n\n'
  intercept((_, index) => new Response((index ? stop + usage : clipped) + done))
  const { result, updates } = start([cloud])
  await result
  expect(updates.at(-1)).toMatchObject({ state: "done", text: "answer" })
  expect(updates.at(-1)?.tokens).toBeUndefined()
})

import { swarmRate } from "../src/swarm-stats"

test("Swarm totals use concurrent agents live and one wall clock after completion", () => {
  const a: Update = { name: "a", state: "running", tokens: 100, seconds: 2 }
  const b: Update = { name: "b", state: "running", tokens: 240, seconds: 4 }
  const c: Update = { name: "c", state: "done", tokens: 360, seconds: 1 }
  expect(swarmRate([a, b, c], 4, true)).toBe("Total ≈110.0 tok/s")
  expect(swarmRate([{ ...a, state: "done" }, { ...b, state: "done" }, c], 5, false)).toBe("Total 140.0 tok/s")
  expect(swarmRate([c, { ...c, tokens: undefined }], 5, false)).toBe("Total 72.0 tok/s · partial")
  expect(swarmRate([c], 5, true)).toBe("Total · measuring…")
})

test("cloud reviews never spend a synthesis request", async () => {
  const calls = intercept(() => remote("answer"))
  await start([cloud, { ...cloud, name: "Second" }]).result
  expect(calls).toHaveLength(2)
})

test("Zen Retry-After protects subsequent jobs without blocking local workers", async () => {
  const real = Date.now
  let now = real() - 600_000
  Date.now = () => now
  try {
    for (const header of ["120", new Date(now + 270_000).toUTCString()]) {
      const calls = intercept(({ url }) =>
        url === cloud.url ? new Response("", { status: 429, headers: { "Retry-After": header } }) : local("answer"),
      )
      await start([cloud]).result
      now += 65_000
      const { updates, result } = start([main, cloud])
      await result
      expect(calls.filter((c) => c.url === cloud.url)).toHaveLength(1)
      expect(updates.some((u) => u.name === main.name && u.state === "done")).toBe(true)
      expect(updates.some((u) => u.text?.includes("Local only"))).toBe(true)
      now += 70_000
    }
    const calls = intercept(() => remote("ready"))
    await start([cloud]).result
    expect(calls).toHaveLength(1)
  } finally {
    Date.now = real
  }
})
