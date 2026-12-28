import { test, expect } from "bun:test"
import { runJob } from "../src/swarm-job"
import type { Worker } from "../src/swarm"

const model: Worker = { name: "test", model: "sample", kind: "local", url: "http://127.0.0.1:11434" }
const job = {
  root: "/unused",
  task: "fix sum",
  before: [
    { path: "calc.ts", text: "export function add(a,b){return a-b}\n" },
    {
      path: "calc.test.ts",
      text: 'import { test, expect } from "bun:test"\nimport { add } from "./calc"\ntest("zero",()=>expect(add(1,0)).toBe(1))\n',
    },
  ],
}
test.skipIf(process.platform !== "linux")(
  "coding job requires failed original and passing change",
  async () => {
    const old = globalThis.fetch
    try {
      for (const [edit, assertion, expected] of [
        ["a+b", "add(1,2)).toBe(3)", true],
        ["a*b", "add(1,2)).toBe(3)", false],
        ["a+b", "add(2,0)).toBe(2)", false],
      ] as const) {
        globalThis.fetch = (async (_url, init) => {
          const fix = JSON.parse(String(init?.body)).messages[0].content.includes("implementation only")
          const response = fix ? { before: "a-b", after: edit } : { append: 'test("new",()=>expect(' + assertion + ")" }
          return Response.json({ done: true, message: { content: JSON.stringify(response) } })
        }) as typeof fetch
        const result = await runJob(
          job,
          [model],
          new AbortController().signal,
          () => {},
          () => {},
        )
        expect(result.verified).toBe(expected)
        expect(result.diff).toContain(edit)
        expect(job.before[0].text).toContain("a-b")
      }
    } finally {
      globalThis.fetch = old
    }
  },
  20000,
)
