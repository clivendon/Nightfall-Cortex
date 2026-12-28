import { expect, test } from "bun:test"
import { createAppFixture } from "../fixture/app"

test("/swarm shows the cloud confirmation and preserves an unsent draft", async () => {
  const original = globalThis.fetch
  const calls: string[] = []
  globalThis.fetch = (async (url: RequestInfo | URL, init?: RequestInit) => {
    const target = new URL(url instanceof Request ? url.url : url)
    if (
      ["127.0.0.1", "localhost"].includes(target.hostname) &&
      target.pathname !== "/api/ps" &&
      target.pathname !== "/api/chat"
    )
      return original(url, init)
    calls.push(String(url))
    return Response.json({ models: [] })
  }) as typeof fetch
  try {
    await using setup = await createAppFixture({ width: 110, height: 36 })
    await setup.ready
    await setup.waitForFrame((frame) => frame.includes("commands"))
    await setup.mockInput.typeText("/swarm")
    await setup.waitForFrame((frame) => frame.includes("parallel review"))
    setup.mockInput.pressEnter()
    await setup.waitForFrame((frame) => frame.includes("No local model loaded"))
    setup.mockInput.pressArrow("down")
    setup.mockInput.pressEnter()
    await setup.waitForFrame((frame) => frame.includes("sends your task to OpenCode Zen"))
    await setup.mockInput.typeText("Review this example")
    setup.mockInput.pressEnter()
    await setup.waitForFrame((frame) => frame.includes("Back to draft"))
    setup.mockInput.pressEnter()
    await setup.waitForFrame((frame) => frame.includes("Review this example"))
    setup.mockInput.pressEscape()
    expect(calls.length).toBeGreaterThan(0)
    expect(calls.every((url) => url.endsWith("/api/ps"))).toBe(true)
  } finally {
    globalThis.fetch = original
  }
})

test("local review displays its total, hides and reopens without resending", async () => {
  const original = globalThis.fetch
  const calls: string[] = []
  globalThis.fetch = (async (url: RequestInfo | URL, init?: RequestInit) => {
    if (url instanceof Request || !String(url).match(/\/api\/(ps|chat)$/)) return original(url, init)
    calls.push(String(url))
    if (String(url).endsWith("/api/ps"))
      return Response.json({ models: calls.length === 1 ? [{ name: "fixture:7b" }] : [] })
    return Response.json({
      done: true,
      done_reason: "stop",
      message: { content: "Synthetic local answer" },
      eval_count: 40,
      eval_duration: 1000000000,
    })
  }) as typeof fetch
  try {
    await using setup = await createAppFixture({ width: 110, height: 36 })
    await setup.ready
    await setup.waitForFrame((frame) => frame.includes("commands"))
    await setup.mockInput.typeText("/swarm")
    await setup.waitForFrame((frame) => frame.includes("parallel review"))
    setup.mockInput.pressEnter()
    await setup.waitForFrame((frame) => frame.includes("Local only"))
    setup.mockInput.pressEnter()
    await setup.waitForFrame((frame) => frame.includes("local only"))
    await setup.mockInput.typeText("Test")
    setup.mockInput.pressEnter()
    await setup.waitForFrame(
      (frame) => frame.includes("Synthetic local answer") && frame.includes("Total ") && frame.includes("tok/s"),
    )
    setup.mockInput.pressEscape()
    await setup.waitForFrame((frame) => !frame.includes("Synthetic local answer"))
    await setup.mockInput.typeText("/swarm")
    await setup.waitForFrame((frame) => frame.includes("parallel review"))
    setup.mockInput.pressEnter()
    await setup.waitForFrame((frame) => frame.includes("Last review"))
    setup.mockInput.pressEnter()
    await setup.waitForFrame((frame) => frame.includes("Synthetic local answer"))
    expect(calls.filter((url) => url.endsWith("/api/chat"))).toHaveLength(1)
    expect(calls.every((url) => url.startsWith("http://127.0.0.1:"))).toBe(true)
  } finally {
    globalThis.fetch = original
  }
})
