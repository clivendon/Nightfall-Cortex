import type { KeymapCommand } from "@opencode/plugin/tui/context"

// These names are reserved even while a plugin is loading. Returning an object
// with no command means "unavailable", never "fall through to the model".
export function statsCommand(input: string, commands: readonly KeymapCommand[]) {
  const name = input.trim().toLowerCase()
  if (name !== "/stats" && name !== "/speeds") return
  const speeds = commands.find((command) => command.id === "sable.speeds")
  return { command: speeds ?? (name === "/stats" ? commands.find((command) => command.id === "stats.open") : undefined) }
}
