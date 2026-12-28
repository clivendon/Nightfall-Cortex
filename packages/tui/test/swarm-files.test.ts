import { afterEach, beforeEach, test, expect, spyOn } from "bun:test"
import fs from "node:fs"
import os from "node:os"
import path from "node:path"
import { loadPair, applyPair, previewPair } from "../src/swarm-files"

const linux = test.skipIf(process.platform !== "linux")
let root: string
beforeEach(() => {
  root = fs.mkdtempSync(path.join(os.tmpdir(), "swarm-fixture-"))
  fs.mkdirSync(root + "/src")
  fs.writeFileSync(root + "/src/a.ts", "const a=0\n", { mode: 0o700 })
  fs.writeFileSync(root + "/test.ts", "test('a')\n")
})
afterEach(() => fs.rmSync(root, { recursive: true, force: true }))
const load = () => loadPair(root, "src/a.ts", "test.ts")
function pair() {
  const before = load()
  const after = before.map((file) => ({ ...file, text: file.text + "// added\n" }))
  return { before, after }
}
linux("writes both files exactly and preserves permissions", () => {
  const { before, after } = pair()
  applyPair(root, before, after)
  expect(load()).toEqual(after)
  expect(fs.statSync(root + "/src/a.ts").mode & 0o777).toBe(0o700)
  expect(fs.readdirSync(root).sort()).toEqual(["src", "test.ts"])
})
linux("rejects unsafe inputs and aliases", () => {
  for (const bad of [
    "/src/a.ts",
    "a/../src/a.ts",
    ".git/x.ts",
    "src/.env.ts",
    "keys.ts",
    "test.ts",
    "node_modules/a.ts",
    "test.py",
    "test.ts\n",
  ]) {
    expect(() => loadPair(root, bad, "test.ts")).toThrow()
  }
  fs.linkSync(root + "/src/a.ts", root + "/hard.ts")
  expect(load).toThrow()
  fs.unlinkSync(root + "/hard.ts")
  fs.symlinkSync("src", root + "/alias")
  fs.symlinkSync("src/a.ts", root + "/soft.ts")
  for (const name of ["alias/a.ts", "soft.ts"]) expect(() => loadPair(root, name, "test.ts")).toThrow()
})
linux("rejects malformed or binary content", () => {
  for (const bad of ["a\0", "a\x1b[2J", "a".repeat(24577), Buffer.from([0xff, 0xfe, 0x01])]) {
    fs.writeFileSync(root + "/src/a.ts", bad)
    expect(load).toThrow()
  }
})
linux("does not overwrite edits or accept retargeted files", () => {
  const { before, after } = pair()
  expect(() => applyPair(root, before, after.slice().reverse())).toThrow()
  fs.writeFileSync(root + "/test.ts", "// my edit")
  expect(() => applyPair(root, before, after)).toThrow()
  expect(load()[0]).toEqual(before[0])
  expect(load()[1].text).toBe("// my edit")
})
linux("rolls back first file if second installation fails", () => {
  const { before, after } = pair()
  const link = fs.linkSync
  const spy = spyOn(fs, "linkSync").mockImplementation((old, next) => {
    if (String(next).endsWith("/test.ts") && !String(old).endsWith(".old")) throw Error("simulated failure")
    return link(old, next)
  })
  try {
    expect(() => applyPair(root, before, after)).toThrow("simulated failure")
  } finally {
    spy.mockRestore()
  }
  expect(load()).toEqual(before)
  expect(fs.readdirSync(root + "/src")).toEqual(["a.ts"])
})
linux("shows disjoint edits with surrounding lines and missing newline", () => {
  const { before, after } = pair()
  before[0].text = Array.from({ length: 35 }, (_, i) => "line " + i + "\n").join("")
  after[0].text = before[0].text.replace("line 0", "first").replace("line 34\n", "last")
  const preview = previewPair(before, after)
  expect(preview).toContain("-line 0\n+first")
  expect(preview).toContain("-line 34\n+last")
  expect(preview).not.toContain("line 17")
  expect(preview).toContain("No newline")
  expect(preview.match(/^@@/gm)).toHaveLength(3)
})
