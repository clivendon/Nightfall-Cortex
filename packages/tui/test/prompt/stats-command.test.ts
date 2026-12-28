import { expect, test } from "bun:test"
import { statsCommand } from "../../src/prompt/stats-command"

const standard = { id: "stats.open", run() {} }
const personal = { id: "sable.speeds", run() {} }

test("stats and speeds open the personal panel first even when usage stats registered first", () => {
  for (const input of ["/stats", "/speeds", " /STATS\n", " /Speeds "]) {
    expect(statsCommand(input, [standard, personal])?.command).toBe(personal)
    expect(statsCommand(input, [personal, standard])?.command).toBe(personal)
  }
})

test("missing plugins cannot turn stats into a model request", () => {
  expect(statsCommand("/stats", [standard])?.command).toBe(standard)
  expect(statsCommand("/speeds", [standard])).toEqual({ command: undefined })
  for (const input of ["/stats", "/speeds"]) {
    expect(statsCommand(input, [])).toEqual({ command: undefined })
    expect(statsCommand(input, [{ id: "other", slash: { name: input.slice(1) }, run() {} }])).toEqual({ command: undefined })
  }
})

test("normal messages and other commands keep their original routing", () => {
  for (const input of ["show /stats", "/stats today", "/status", "/speeds-test", "stats", "/stats\nhello"]) {
    expect(statsCommand(input, [personal, standard])).toBeUndefined()
  }
})
