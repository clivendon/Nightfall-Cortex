import { engines, localID, stickyLocalChoice } from "@opencode/util/local-profiles"
import type { ModelInfo, ProviderInfo } from "@opencode/client"

export type Choice = { providerID: string; modelID: string }
type CatalogItem = Pick<ModelInfo, "id" | "providerID" | "status" | "capabilities" | "cost">
const primary = engines[0]!.origin

export function cloudChoices<T extends CatalogItem>(models: readonly T[]) {
  return models
    .filter((m) => {
      if (
        m.status === "deprecated" ||
        !m.capabilities?.tools ||
        !m.capabilities.output?.includes("text") ||
        !Array.isArray(m.cost)
      )
        return false
      const zero = m.cost.every((c) => c.input === 0 && c.output === 0 && !c.cache?.read && !c.cache?.write)
      if (m.providerID === "larpcode") return m.id === "free" && zero
      return m.providerID === "opencode" && m.cost.length > 0 && zero
    })
    .sort((a, b) => Number(b.providerID === "larpcode") - Number(a.providerID === "larpcode"))
}

export function localName(tag: unknown): tag is string {
  return (
    typeof tag === "string" &&
    tag.length <= 160 &&
    /^(?:hf\.co\/)?(?:[A-Za-z0-9][A-Za-z0-9_.-]*\/)?[A-Za-z0-9][A-Za-z0-9_.-]*(?::[A-Za-z0-9][A-Za-z0-9_.-]*)?$/.test(
      tag,
    ) &&
    !/(?:^|[:/._-])cloud(?:$|[-:._/])/i.test(tag) &&
    !tag.includes("..")
  )
}

export function localEndpoint(provider?: Pick<ProviderInfo, "id" | "settings">, origin = primary) {
  return (
    localID(provider?.id) &&
    typeof provider?.settings?.baseURL === "string" &&
    provider.settings.baseURL.replace(/\/+$/, "") === origin + "/v1"
  )
}

export function sameChoice(a?: Choice, b?: Choice) {
  return a?.providerID === b?.providerID && a?.modelID === b?.modelID
}

export function chooseDefault(models: readonly CatalogItem[], recent: readonly Choice[]): Choice | undefined {
  // Never silently repoint a local user's next prompt after a cold start or outage.
  for (const item of recent) {
    if (
      stickyLocalChoice(item.providerID) ||
      models.some((m) => m.providerID === item.providerID && m.id === item.modelID)
    )
      return item
  }
  const cloud = cloudChoices(models)[0]
  if (cloud) return { providerID: cloud.providerID, modelID: cloud.id }
}

export type Tag = { model: string; size: number; remote_model?: string; remote_host?: string }
export function localTags(value: unknown): Tag[] {
  if (!value || typeof value !== "object" || !("models" in value) || !Array.isArray(value.models))
    throw Error("Invalid Ollama response")
  return value.models.filter(
    (m): m is Tag =>
      !!m && localName(m.model) && !m.remote_host && !m.remote_model && Number.isFinite(m.size) && m.size > 0,
  )
}

async function request(origin: string, path: string, signal: AbortSignal, body?: object) {
  const result = await fetch(origin + "/api/" + path, {
    redirect: "error",
    signal,
    ...(body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}),
  })
  if (!result.ok) throw Error("Ollama returned HTTP " + result.status)
  return result
}

function timeout(ms: number, signal?: AbortSignal) {
  const deadline = AbortSignal.timeout(ms)
  return signal ? AbortSignal.any([deadline, signal]) : deadline
}

export async function inventory(origin = primary, signal?: AbortSignal) {
  return localTags(await (await request(origin, "tags", timeout(2000, signal))).json())
}

export async function checkTag(tag: string, origin = primary, signal?: AbortSignal) {
  if (!localName(tag) || !(await inventory(origin, signal)).some((m) => m.model === tag)) throw Error("No local copy")
  const meta = (await (await request(origin, "show", timeout(4000, signal), { model: tag })).json()) as {
    remote_model?: string
    remote_host?: string
    capabilities?: string[]
  }
  if (meta.remote_model || meta.remote_host || !meta.capabilities?.includes("completion"))
    throw Error("Not a local chat model")
  return meta.capabilities.includes("tools")
}

export async function pull(tag: string, signal: AbortSignal, update: (label: string) => void, origin = primary) {
  if (!localName(tag)) throw Error("Invalid tag")
  const res = await request(origin, "pull", signal, { model: tag, stream: true })
  if (!res.body) throw Error("Missing progress stream")
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let partial = ""
  try {
    for (;;) {
      const { value, done } = await reader.read()
      const lines = (partial + (value ?? "") + (done ? "\n" : "")).split("\n")
      partial = lines.pop()!
      if (partial.length > 65536) throw Error("Invalid download response")
      for (const line of lines) {
        if (!line.trim()) continue
        const row = JSON.parse(line)
        if (row.error) throw Error("Pull failed")
        if (row.status === "success") return
        if (row.total > 0 && Number.isFinite(row.completed))
          update(Math.floor((row.completed / row.total) * 100) + "% of current layer")
        else update("Preparing model…")
      }
      if (done) throw Error("Incomplete pull")
    }
  } finally {
    await reader.cancel().catch(() => undefined)
  }
}
