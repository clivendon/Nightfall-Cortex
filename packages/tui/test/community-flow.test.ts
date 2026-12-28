import { expect, spyOn, test } from "bun:test"
import type { ModelInfo } from "@opencode/client"
import { localProfiles } from "@opencode/util/local-profiles"
import { chooseDefault, cloudChoices, localEndpoint, localName, localTags, pull, sameChoice } from "../src/community-flow"

const sample = (providerID: string, id: string, input = 0, output = 0) =>
  ({
    providerID,
    id,
    status: "active",
    capabilities: { tools: true, input: ["text"], output: ["text"] },
    cost: [{ input, output, cache: { read: 0, write: 0 } }],
  }) as Pick<ModelInfo, "providerID" | "id" | "status" | "capabilities" | "cost">
const free = sample("opencode", "deepseek-v4.1-flash-free")
test("first start offers OpenCode Free and does not infer a paid fallback", () => {
  const paid = [
    sample("opencode", "paid", 0, 2),
    sample("random", "unknown"),
    { ...sample("opencode", "missing"), cost: [] },
  ]
  expect(chooseDefault(paid, [])).toBeUndefined()
  expect(cloudChoices([...paid, free])).toEqual([free])
  expect(chooseDefault([sample("larpcode", "free"), free], [])).toEqual({
    providerID: "opencode",
    modelID: "deepseek-v4.1-flash-free",
  })
})
test("unavailable local chat stays local across a cold start", () => {
  for (const providerID of ["ollama", "ollama-side", "local-auto", "local-one"]) {
    const local = { providerID, modelID: "qwen3:4b" }
    expect(chooseDefault([free], [local, { providerID: "larpcode", modelID: "free" }])).toEqual(local)
    expect(sameChoice(local, { ...local, providerID: "other" })).toBe(false)
  }
})
test("accounts, remote tags and redirect-like strings do not enter the local list", () => {
  const sample = { model: "qwen3:4b", size: 42 }
  expect(
    localTags({
      models: [
        sample,
        { ...sample, remote_host: "elsewhere" },
        { ...sample, remote_model: "other" },
        { model: "test:cloud", size: 11 },
      ],
    }),
  ).toEqual([sample])
  for (const v of ["../foo", "foo\n", "-name", ":cloud", "test-cloud", "a/../b", "http://host", "a:b:4", "x:4b-cloud"])
    expect(localName(v)).toBe(false)
  expect(localName("owner/model:Q4_K_M")).toBe(true)
})
test("only local ports and labels, with distinct slots for two cards", () => {
  const [a, b] = localProfiles([
    { port: 12001, name: "Main" },
    { port: 12002, name: "Side" },
  ])
  expect(a.origin).toBe("http://127.0.0.1:12001")
  expect(b.id).toBe("ollama-side")
  expect(localProfiles([{ port: 1234 }, { port: 1234 }])).toHaveLength(1)
  expect(localProfiles([{ port: 0 }, { port: "../" }])[0].port).toBe(11434)
  expect(localEndpoint({ id: b.id, settings: { baseURL: b.origin + "/v1" } }, b.origin)).toBe(true)
  for (const baseURL of ["http://localhost:12002/v1", b.origin + "@example.com/v1", a.origin + "/v1"]) {
    expect(localEndpoint({ id: b.id, settings: { baseURL } }, b.origin)).toBe(false)
  }
})

async function pullLabels(...chunks: string[]) {
  const labels: string[] = []
  const body = new ReadableStream({
    start(controller) {
      const encoder = new TextEncoder()
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
      controller.close()
    },
  })
  const request = spyOn(globalThis, "fetch").mockResolvedValue(new Response(body))
  try {
    await pull("demo", new AbortController().signal, (label) => labels.push(label))
    return labels
  } finally {
    request.mockRestore()
  }
}

const success = '{"status":"success"}'
test("pull accepts a split 65536-character line and success without a trailing newline", async () => {
  const line = '{"total":3,"completed":1}'.padEnd(65536)
  expect(await pullLabels(line.slice(0, 8), line.slice(8), '\n{"total":3,"completed":3}\n' + success)).toEqual([
    "33% of current layer",
    "100% of current layer",
  ])
})
test("pull rejects oversized lines regardless of where the stream splits", async () => {
  const line = success.padEnd(65537)
  await expect(pullLabels(line, "\n")).rejects.toThrow("Invalid download response")
  await expect(pullLabels(line + "\n")).rejects.toThrow("Invalid download response")
  await expect(pullLabels(line.slice(0, 8), line.slice(8) + "\n")).rejects.toThrow("Invalid download response")
})
test("pull uses the preparation label for invalid progress numbers", async () => {
  const invalid = [
    '{"total":4,"completed":-1}',
    '{"total":4,"completed":5}',
    '{"total":"4","completed":2}',
    '{"total":1e999,"completed":2}',
    '{"total":0,"completed":0}',
  ]
  expect(await pullLabels([...invalid, success].join("\n"))).toEqual(invalid.map(() => "Preparing model…"))
})
