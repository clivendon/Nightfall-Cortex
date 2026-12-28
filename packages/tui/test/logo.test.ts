import { expect, test } from "bun:test"
import { go, logo } from "../src/logo"

const art = /^[█ ]+$/

test("the startup wordmark is foreground-only block art spelling SABLE RELAY", () => {
  expect(logo.left).toEqual([
    "███  █  ██  █   ███",
    "█   █ █ █ █ █   █  ",
    "███ ███ ██  █   ███",
    "  █ █ █ █ █ █   █  ",
    "███ █ █ ██  ███ ███",
  ])
  expect(logo.right).toEqual([
    "██  ███ █    █  █ █",
    "█ █ █   █   █ █ █ █",
    "██  ███ █   ███  █ ",
    "█ █ █   █   █ █  █ ",
    "█ █ ███ ███ █ █  █ ",
  ])
})

test("every banner row is 19 columns of blocks and spaces only", () => {
  for (const row of [...logo.left, ...logo.right]) {
    expect(row.length).toBe(19)
    expect(row).toMatch(art)
  }
})

test("the compact mark spells S", () => {
  expect(go.right).toEqual(["███", "█  ", "███", "  █", "███"])
})
