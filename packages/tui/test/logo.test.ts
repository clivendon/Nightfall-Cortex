import { expect, test } from "bun:test"
import { go, logo } from "../src/logo"

const art = /^[█ ]+$/

test("the startup wordmark is foreground-only block art spelling NIGHTFALL RELAY", () => {
  expect(logo.left).toEqual(["█  █ ███ ███ █ █ ███ ███ ███ █   █  ", "██ █  █  █   █ █  █  █   █ █ █   █  ", "████  █  █ █ ███  █  ██  ███ █   █  ", "█ ██  █  █ █ █ █  █  █   █ █ █   █  ", "█  █ ███ ███ █ █  █  █   █ █ ███ ███"])
  expect(logo.right).toEqual([
    "██  ███ █    █  █ █",
    "█ █ █   █   █ █ █ █",
    "██  ███ █   ███  █ ",
    "█ █ █   █   █ █  █ ",
    "█ █ ███ ███ █ █  █ ",
  ])
})

test("every banner row is fixed columns of blocks and spaces only", () => {
  for (const row of [...logo.left, ...logo.right]) {
    expect(row.length).toBe(logo.left.includes(row) ? 36 : 19)
    expect(row).toMatch(art)
  }
})

test("the compact mark spells N", () => {
  expect(go.right).toEqual(["█  █", "██ █", "████", "█ ██", "█  █"])
})
