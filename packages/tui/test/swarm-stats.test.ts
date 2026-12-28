import { expect, test } from "bun:test"
import { swarmRate } from "../src/swarm-stats"

test("a finished reviewer contributes to wall-clock throughput", () => {
  expect(swarmRate([{ name: "Fix", state: "done", tokens: 120, seconds: 2 }], 4, false)).toBe("Total 30.0 tok/s")
})
test("a finished run with a failed worker is marked partial", () => {
  expect(
    swarmRate(
      [
        { name: "Fix", state: "done", tokens: 120, seconds: 2 },
        { name: "Review", state: "failed", tokens: undefined, seconds: 1 },
      ],
      4,
      false,
    ),
  ).toBe("Total 30.0 tok/s · partial")
})

test("unknown throughput remains explicit", () => {
  expect(swarmRate([], 4, false)).toBe("Total · unavailable")
})

test("synthesis is the only live rate after reviewers finish", () => {
  const rows = [
    { name: "Review", state: "done" as const, tokens: 150, seconds: 3 },
    { name: "Synthesis", state: "running" as const, tokens: 20, seconds: 1 },
  ]
  expect(swarmRate(rows, 4, true)).toBe("Total ≈20.0 tok/s")
})

test("a live peer without a duration leaves a partial rate", () => {
  const a = { name: "Review", state: "running" as const, tokens: 30, seconds: 2 }
  const b = { ...a, name: "Fix", seconds: 0 }
  expect(swarmRate([a, b], 2, true)).toBe("Total ≈15.0 tok/s · partial")
  expect(swarmRate([b], 2, true)).toBe("Total · measuring…")
})

test("bad measurements cannot poison totals or turn missing data into zero", () => {
  const row = { name: "Review", state: "done" as const, tokens: 30, seconds: 2 }
  for (const tokens of [NaN, Infinity, 0, -1]) {
    expect(swarmRate([{ ...row, tokens }], 2, false)).toBe("Total · unavailable")
    expect(swarmRate([row, { ...row, name: "Fix", tokens }], 2, false)).toBe("Total 15.0 tok/s · partial")
  }
  expect(swarmRate([row], NaN, false)).toBe("Total · unavailable")
})
