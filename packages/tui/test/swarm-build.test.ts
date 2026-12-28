import { afterEach, expect, test } from "bun:test"
import { buildSwarm } from "../src/swarm-build"
import type { Worker, Update } from "../src/swarm"

const local: Worker = { name: "primary", kind: "local", model: "qwen:7b", url: "http://127.0.0.1:11434" }
const side: Worker = { ...local, name: "side", url: "http://127.0.0.1:11435" }
const cloud: Worker = {
  name: "cloud",
  kind: "cloud",
  model: "deepseek-v4.1-flash-free",
  url: "https://opencode.ai/zen/v1/chat/completions",
}
const files = [
  { path: "src/div.py", text: "def divide(a,b):\r\n    return a*b\r\n" },
  { path: "test/test_div.py", text: "from src.div import divide\r\n" },
]
const fix = { before: "return a*b", after: "return a/b" }
const regression = { append: "def test_divide():\n    assert divide(10,2)==5" }
const original = globalThis.fetch
afterEach(() => {
  globalThis.fetch = original
})
function mock(reply: (role: string) => unknown) {
  const calls: string[] = []
  globalThis.fetch = (async (url, init) => {
    const body = JSON.parse(String(init?.body))
    calls.push(String(init?.body))
    const object = await reply(body.messages[0].content)
    const message = { content: JSON.stringify(object) }
    return Response.json(
      url === cloud.url
        ? { choices: [{ message, finish_reason: "stop" }] }
        : { message, done: true, eval_count: 20, eval_duration: 500000000 },
    )
  }) as typeof fetch
  return calls
}
function start(workers: Worker[] = [local], input = files, signal = new AbortController().signal) {
  const rows: Update[] = []
  const result = buildSwarm("Fix divide", input, workers, signal, (row) => rows.push(row))
  return { result, rows }
}
test("parallel edit and append respect CRLF, preserve test prefix and never execute output", async () => {
  const gate = Promise.withResolvers<void>()
  const calls = mock(async (role) => {
    await gate.promise
    return role.includes("implementation only") ? fix : regression
  })
  const { result, rows } = start([local, side])
  expect(calls).toHaveLength(2)
  gate.resolve()
  const edits = await result
  expect(edits[0]).toEqual({ ...files[0], text: files[0].text.replace("a*b", "a/b") })
  expect(edits[1].text).toBe(files[1].text + regression.append.replace("\n", "\r\n") + "\r\n")
  expect(rows.filter((r) => r.state === "done" && r.tps === 40)).toHaveLength(2)
})
test("one worker can cover both roles and retry a malformed edit", async () => {
  let retries = 0
  const calls = mock((role) =>
    role.includes("implementation only") ? (retries++ ? fix : { before: "a", after: "A" }) : regression,
  )
  expect(await start().result).toHaveLength(2)
  expect(calls).toHaveLength(3)
})
test("reject an invalid edit pair without returning a partial patch", async () => {
  for (const bad of [
    { ...fix, path: "other.py" },
    { before: "b", after: "B" },
    { ...fix, before: "absent" },
    { ...fix, after: fix.before },
  ]) {
    mock((role) => (role.includes("implementation only") ? bad : regression))
    await expect(start().result).rejects.toThrow("Implementation")
  }
  for (const bad of [{ append: "" }, { append: files[1].text }, { ...regression, path: "other.py" }]) {
    mock((role) => (role.includes("implementation only") ? fix : bad))
    await expect(start().result).rejects.toThrow("Regression test")
  }
})
test("no local proposal sent to cloud during diagnosis", async () => {
  const calls = mock((role) =>
    role.includes("implementation only")
      ? fix
      : role.includes("new regression test")
        ? regression
        : "Possible arithmetic error",
  )
  const { rows, result } = start([local, side, cloud])
  await result
  expect(calls.length).toBe(3)
  expect(calls[2]).not.toContain(fix.after)
  expect(calls[2]).not.toContain("test_divide")
  expect(rows.some((r) => r.name === "Diagnosis" && r.state === "done")).toBe(true)
})
test("unsafe paths and invalid destinations fail before requests", async () => {
  const calls = mock(() => fix)
  for (const path of ["../secret", "relative/../secret", "/var/tmp", "C:\\s", "a\nb", files[1].path]) {
    await expect(start([local], [{ ...files[0], path }, files[1]]).result).rejects.toThrow()
  }
  await expect(start([local, { ...cloud, url: "http://localhost" }]).result).rejects.toThrow()
  expect(calls).toHaveLength(0)
})
test("cancellation discards edits in flight", async () => {
  const control = new AbortController()
  mock((role) => (role.includes("implementation only") ? fix : regression))
  const { result } = start([local], files, control.signal)
  control.abort()
  await expect(result).rejects.toThrow()
})

test("flattened regression test restores structural line breaks and preserves string escapes", async () => {
  const append = String.raw`test("example", () => {\n  expect("a\nb").toContain("b")\n})\n`
  mock((role) => (role.includes("implementation only") ? fix : { append }))
  const result = await start().result
  expect(result[1].text).toBe(files[1].text + 'test("example", () => {\r\n  expect("a\\nb").toContain("b")\r\n})\r\n')
})

test("ambiguous double escapes request a refined retry instead of changing a regex", async () => {
  let attempt = 0
  const calls = mock((role) =>
    role.includes("implementation only")
      ? fix
      : attempt++
        ? regression
        : { append: String.raw`test('x',()=>{\n  expect(/\n/).toBeDefined()\n})` },
  )
  await start().result
  expect(calls[2]).toContain("double-escaped newlines")
})
