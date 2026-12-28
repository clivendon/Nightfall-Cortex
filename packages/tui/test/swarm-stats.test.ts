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
