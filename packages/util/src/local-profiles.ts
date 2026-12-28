import { readFileSync } from "node:fs"
import path from "node:path"
import { roots } from "#global-roots"

export type LocalProfile = { id: string; name: string; port: number; origin: string }
export function localProfiles(input: unknown): LocalProfile[] {
  const source = Array.isArray(input) ? input.slice(0, 2) : []
  const profiles: LocalProfile[] = []
  for (const [index, item] of source.entries()) {
    if (
      !item ||
      !Number.isInteger(item.port) ||
      item.port < 1024 ||
      item.port > 65535 ||
      profiles.some((p) => p.port === item.port)
    )
      continue
    const label =
      typeof item.name === "string" && /^[\w .-]{1,28}$/.test(item.name) ? item.name : "Ollama " + (index + 1)
    profiles.push({
      id: index === 0 ? "ollama" : "ollama-side",
      name: label,
      port: item.port,
      origin: "http://127.0.0.1:" + item.port,
    })
  }
  return profiles[0]?.id === "ollama"
    ? profiles
    : [{ id: "ollama", name: "Ollama", port: 11434, origin: "http://127.0.0.1:11434" }]
}

function read() {
  try {
    return JSON.parse(readFileSync(path.join(roots("opencode").config, "local-engines.json"), "utf8"))
  } catch {
    return undefined
  }
}

export const engines = localProfiles(read())
export function localID(id?: string) {
  return id === "ollama" || id === "ollama-side"
}

// A manual profile can use a custom provider. Retain that choice through
// outages without treating the endpoint as verified in the local picker.
export function stickyLocalChoice(id?: string) {
  return localID(id) || id === "local-auto" || id === "local-one"
}
