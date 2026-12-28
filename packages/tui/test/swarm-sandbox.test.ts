import { test, expect } from "bun:test"
import { sandbox } from "../src/swarm-sandbox"
const check = test.skipIf(process.platform !== "linux")
const files = [
  { path: "src/value.ts", text: "export const value=5" },
  {
    path: "test/value.test.ts",
    text: `import {value} from '../src/value'
import {test,expect} from 'bun:test'
test('fixture',()=>{expect(value).toBe(5); expect(process.env.HOME).toBe('/tmp/home')})`,
  },
]
const signal = new AbortController().signal
check("Bun runs only the isolated test pair", async () => {
  const result = await sandbox(files, signal)
  expect(result.log).toContain("1 pass")
  expect(result.ok).toBe(true)
  expect((await sandbox([{ ...files[0], text: "export const value=6" }, files[1]], signal)).ok).toBe(false)
})
check("Python tests run offline with no home files", async () => {
  const result = await sandbox(
    [
      { path: "lib/value.py", text: "value=5" },
      {
        path: "cases/test_value.py",
        text: `import unittest,os,socket
from lib.value import value
class Tests(unittest.TestCase):
 def test_value(self):
  self.assertEqual(value,5)
  self.assertFalse(os.path.exists('/home'))
  with self.assertRaises(OSError):
   socket.create_connection(("192.0.2.1",443),timeout=.2)`,
      },
    ],
    signal,
  )
  expect(result.log).toContain("Ran 1 test")
  expect(result.ok).toBe(true)
})
check("reject paths, empty tests and cancelled work", async () => {
  for (const path of ["../x.ts", "/a.ts", "src/../a.ts", "x.py", "src/.env"]) {
    expect((await sandbox([{ ...files[0], path }, files[1]], signal)).ok).toBe(false)
  }
  expect((await sandbox([files[0], { ...files[1], text: "" }], signal)).ok).toBe(false)
  const ctrl = new AbortController()
  const result = sandbox([files[0], { ...files[1], text: "while(true){}" }], ctrl.signal)
  setTimeout(() => ctrl.abort(), 250)
  expect(await result).toEqual({ ok: false, log: "Cancelled" })
})
