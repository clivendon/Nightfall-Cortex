import { expect, test } from "bun:test"
import { InputRenderable, TextareaRenderable } from "@opentui/core"
import { createAppFixture } from "./fixture/app"
import { agent, model, session } from "./fixture/local"
import { tmpdir } from "./fixture/fixture"
import { directory, json } from "./fixture/tui-client"

const desktop = { providerID: "ollama", id: "desktop" }
const other = { providerID: "ollama-side", id: "other" }
const free = { providerID: "opencode", id: "free" }
const question = "Continue this chat in the cloud?"

async function fixture(next = free, root?: string, related?: "peer" | "child") {
  const info = session("ses_" + crypto.randomUUID(), desktop)
  const second = session("ses_" + crypto.randomUUID(), other)
  if (related === "child") second.parentID = info.id
  let verification: (() => Promise<Response>) | undefined
  const location = { directory, project: { id: "project", directory, canonical: directory } }
  const writes: string[] = []
  const state = { busy: false, pending: "", info }
  const setup = await createAppFixture({
    state: root,
    args: { sessionID: info.id },
    config: {
      animations: false,
      // Event-driven session changes do not need background tab-layout writes.
      tabs: { mode: related ? "off" : "auto" },
      keybinds: { "agent.cycle": "f6", "model.list": "f7", "session.compact": "f8", "model.cycle_favorite": "f4" },
    },
    fetch: async (url, request) => {
      const path = url.pathname
      if (path === "/api/location") return json(location)
      if (path === "/api/agent") return json({ location, data: [agent("build", desktop), agent("plan", next)] })
      if (path === "/api/provider")
        return json({ location, data: [desktop, other, free].map(({ providerID: id }) => ({ id, name: id })) })
      if (path === "/api/model")
        return json({
          location,
          data: [desktop, other, free].map((ref) => ({
            ...model(ref.id),
            ...ref,
            cost: ref === free ? [{ input: 0, output: 0 }] : [],
          })),
        })
      if (path === "/api/session/active") {
        if (verification) return verification()
        return json({ data: state.busy ? { [info.id]: { type: "running" } } : {} })
      }
      if (second.parentID && path === "/api/session" && url.searchParams.get("parentID") === info.id)
        return json({ data: [second], cursor: {} })
      if (!path.startsWith("/api/session/")) return
      const [, , , id, action] = path.split("/")
      const target = [info, second].find((item) => item.id === id)
      if (!target) return
      if (!action) return json({ data: target })
      if (request.method === "GET" && ["message", "permission", "form", "inbox"].includes(action))
        return json({ data: action === state.pending ? [{ id: "pending", type: "user" }] : [], cursor: {} })
      if (request.method !== "POST") return
      writes.push(action)
      const body = await request.json()
      if (action === "model") target.model = body.model
      if (action === "agent") target.agent = body.agent
      if (action === "prompt") return json({ data: { id: body.id } })
      return new Response(null, { status: 204 })
    },
  })
  return {
    ...setup,
    writes,
    state,
    second,
    async confirmAndHold() {
      const reply = Promise.withResolvers<Response>()
      verification = () => {
        verification = undefined
        return reply.promise
      }
      setup.mockInput.pressEnter()
      await setup.waitFor(() => !verification)
      return (busy?: string) => reply.resolve(json({ data: busy ? { [busy]: { type: "running" } } : {} }))
    },
    async expectRestored(warning: string) {
      await setup.waitForFrame((frame) => frame.includes(warning) && frame.includes("keep my draft"))
      const input = setup.renderer.currentFocusedRenderable
      expect(input instanceof TextareaRenderable && input.plainText).toBe("keep my draft")
      expect(writes).toEqual([])
    },
    async start() {
      await setup.ready
      await setup.waitForFrame((frame) => frame.includes("Build · desktop"))
    },
    async plan() {
      setup.mockInput.pressKey("F6")
      await setup.waitForFrame((frame) => frame.includes("Plan · " + next.id))
    },
    async ask() {
      await setup.mockInput.typeText("keep my draft")
      setup.mockInput.pressEnter()
      await setup.waitForFrame((frame) => frame.includes(question) && frame.includes(free.providerID + "/" + free.id))
      expect(writes).toEqual([])
    },
  }
}

test("a cloud agent asks before mutating the session, restores the draft on Escape and switches once on consent", async () => {
  await using setup = await fixture()
  await setup.start()
  await setup.plan()
  await setup.ask()
  setup.mockInput.pressEscape()
  await setup.waitForFrame(
    (frame) => frame.includes("keep my draft") && setup.renderer.currentFocusedRenderable instanceof TextareaRenderable,
  )
  expect(setup.writes).toEqual([])
  setup.mockInput.pressEnter()
  await setup.waitForFrame((frame) => frame.includes(question))
  setup.mockInput.pressEnter()
  await setup.waitFor(() => setup.writes.includes("prompt"))
  expect(setup.writes).toEqual(["model", "agent", "prompt"])
  expect(setup.state.info.model).toEqual(free)
})

test("visiting another chat and returning during cloud verification keeps the original draft", async () => {
  await using setup = await fixture(free, undefined, "peer")
  await setup.start()
  await setup.plan()
  await setup.ask()
  const release = await setup.confirmAndHold()
  function select(sessionID: string) {
    setup.events.emit({
      id: "evt_select_" + sessionID,
      created: Date.now(),
      type: "tui.session.select",
      location: { directory },
      data: { sessionID },
    })
  }
  try {
    select(setup.second.id)
    const away = await setup.waitForFrame((frame) => frame.includes("Build · other"))
    expect(away).not.toContain("keep my draft")
    select(setup.state.info.id)
    await setup.waitForFrame((frame) => frame.includes("Plan · free") || frame.includes("Build · desktop"))
    expect(setup.writes).toEqual([])
  } finally {
    release()
  }
  await setup.expectRestored("chat or model changed")
})

test("a child starting work during cloud verification blocks the switch and restores the draft", async () => {
  await using setup = await fixture(free, undefined, "child")
  await setup.start()
  await setup.plan()
  await setup.ask()
  const release = await setup.confirmAndHold()
  release(setup.second.id)
  await setup.expectRestored("queued work")
})

test("local to local agent switch stays on the same chat without a cloud dialog", async () => {
  await using setup = await fixture(other)
  await setup.start()
  await setup.plan()
  await setup.mockInput.typeText("local request")
  setup.mockInput.pressEnter()
  await setup.waitFor(() => setup.writes.includes("prompt"))
  expect(setup.state.info.model).toEqual(other)
})

for (const race of ["running", "inbox", "permission", "form", "model"]) {
  test("cloud approval cannot override new " + race + " state", async () => {
    await using setup = await fixture()
    await setup.start()
    await setup.plan()
    await setup.ask()
    if (race === "running") setup.state.busy = true
    else if (race === "model") setup.state.info.model = other
    else setup.state.pending = race
    setup.mockInput.pressEnter()
    await setup.waitForFrame((frame) => frame.includes(race === "model" ? "chat or model changed" : "queued work"))
    expect(setup.writes).toEqual([])
  })
}

test("a /models draft cannot compact a local transcript without consent", async () => {
  await using setup = await fixture()
  await setup.start()
  setup.mockInput.pressKey("F7")
  await setup.waitForFrame(
    (frame) => frame.includes("Select model") && setup.renderer.currentFocusedRenderable instanceof InputRenderable,
  )
  await setup.mockInput.typeText("free")
  await setup.renderOnce()
  setup.mockInput.pressEnter()
  await setup.waitForFrame((frame) => frame.includes("Build · free"))
  setup.mockInput.pressKey("F8")
  await setup.waitForFrame((frame) => frame.includes(question))
  setup.mockInput.pressEscape()
  await setup.waitForFrame((frame) => !frame.includes(question))
  expect(setup.writes).toEqual([])
})

test("favorite cycle plus blank Enter asks before committing a cloud draft", async () => {
  await using state = await tmpdir()
  await Bun.write(
    state.path + "/model.json",
    JSON.stringify({ favorite: [{ providerID: free.providerID, modelID: free.id }] }),
  )
  await using setup = await fixture(free, state.path)
  await setup.start()
  setup.mockInput.pressKey("F4")
  await setup.waitForFrame((frame) => frame.includes("Build · free"))
  setup.mockInput.pressEnter()
  await setup.waitForFrame((frame) => frame.includes(question))
  setup.mockInput.pressEscape()
  await setup.waitForFrame((frame) => !frame.includes(question))
  expect(setup.writes).toEqual([])
})

test("/cloud confirms once even when the switch event lags the next prompt", async () => {
  await using setup = await fixture()
  await setup.start()
  await setup.mockInput.typeText("/cloud")
  setup.mockInput.pressEnter()
  await setup.waitForFrame((frame) => frame.includes("choose for this chat"))
  setup.mockInput.pressEnter()
  await setup.waitForFrame((frame) => frame.includes(question))
  expect(setup.writes).toEqual([])
  setup.mockInput.pressEnter()
  await setup.waitForFrame(
    (frame) => frame.includes("Build · free") && setup.renderer.currentFocusedRenderable instanceof TextareaRenderable,
  )
  expect(setup.writes).toEqual(["model"])
  await setup.mockInput.typeText("after consent")
  setup.mockInput.pressEnter()
  await setup.waitFor(() => setup.writes.includes("prompt"))
  expect(setup.state.info.model).toEqual(free)
})

test("a delayed local selection on the server stops a stale cloud submission", async () => {
  await using setup = await fixture()
  await setup.start()
  await setup.mockInput.typeText("/cloud")
  setup.mockInput.pressEnter()
  await setup.waitForFrame((frame) => frame.includes("choose for this chat"))
  setup.mockInput.pressEnter()
  await setup.waitForFrame((frame) => frame.includes(question))
  setup.mockInput.pressEnter()
  await setup.waitForFrame(
    (frame) => frame.includes("Build · free") && setup.renderer.currentFocusedRenderable instanceof TextareaRenderable,
  )
  setup.state.info.model = other
  await setup.mockInput.typeText("keep this local")
  setup.mockInput.pressEnter()
  await setup.waitForFrame((frame) => frame.includes("chat or model changed"))
  expect(setup.writes).toEqual(["model"])
})
