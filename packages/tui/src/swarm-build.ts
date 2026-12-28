import { generateSwarmReply, snapshotWorkers, type Worker, type Update } from "./swarm"

type Source = { path: string; text: string }
const jobs = [
  {
    name: "Implementation",
    role: "Fix the implementation only. Return exactly one JSON object with string fields before (unique original code) and after (corrected replacement code). Use a small, contiguous replacement. Include enough surrounding text for a unique match. Preserve existing APIs and indentation. Trace every condition for the failing input, including early returns and filters. Change the condition causing the failure.",
  },
  {
    name: "Regression test",
    role: "Write a new regression test for this bug. Return exactly one JSON object with a string field named append containing a complete runnable additional test. Only supply the additional code to append at the end of the test file. Match the test framework and use existing imports. Assert expected behavior. The test should fail before the fix and pass after.",
  },
  { name: "Diagnosis", role: "Independently identify likely causes, risks and checks. Under 100 words." },
]

// Some JSON-constrained models double-escape every line break. Repair only
// flattened tests with an unmistakable block opening. Keep escapes inside
// strings intact and request a fresh version for ambiguous regexes/comments.
function testLines(value: string, eol: string) {
  if (value.trim().includes("\n") || !/[{:](?:\\r)?\\n/.test(value)) return value
  let quote = ""
  let out = ""
  for (let i = 0; i < value.length; i++) {
    const c = value[i]
    if (quote) {
      out += c
      if (c === "\\") out += value[++i] ?? ""
      else if (c === quote) quote = ""
      continue
    }
    if (c === "/" || c === "#") throw Error("Ambiguous escape")
    if (c === "\\") {
      const match = /^\\(?:r\\)?n/.exec(value.slice(i))
      if (!match) throw Error("Ambiguous escape")
      out += eol
      i += match[0].length - 1
      continue
    }
    if (c === "'" || c === '"' || c === "`") quote = c
    out += c
  }
  if (quote) throw Error("Ambiguous escape")
  return out
}

function parse(raw: string, file: Source, index: number) {
  const json = raw.match(/^```(?:json)?\s*\n([\s\S]*?)\n```$/i)?.[1] ?? raw
  const obj = JSON.parse(json)
  const eol = file.text.includes("\r\n") ? "\r\n" : "\n"
  function code(value: unknown) {
    if (typeof value !== "string" || /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]|\r(?!\n)/.test(value))
      throw Error("Invalid code")
    return value.replace(/\r?\n/g, eol)
  }
  if (index === 1) {
    const add = testLines(code(obj.append), eol)
    if (Object.keys(obj).length !== 1 || !add.trim() || file.text.includes(add.trim())) throw Error("Invalid test")
    return file.text + (file.text.endsWith("\n") ? "" : eol) + add + (add.endsWith("\n") ? "" : eol)
  }
  let old = code(obj.before)
  let replacement = code(obj.after)
  if (!file.text.includes(old) && old.trim() && file.text.includes(old.trim())) {
    old = old.trim()
    replacement = replacement.trim()
  }
  const pos = file.text.indexOf(old)
  if (
    Object.keys(obj).length !== 2 ||
    !old.trim() ||
    old === replacement ||
    pos < 0 ||
    pos !== file.text.lastIndexOf(old)
  )
    throw Error("Not a unique edit")
  const next = file.text.slice(0, pos) + replacement + file.text.slice(pos + old.length)
  if (!next.trim()) throw Error("Empty implementation")
  return next
}

/** Return only complete proposals against the caller's snapshots. No file access or command execution. */
export async function buildSwarm(
  task: string,
  files: Source[],
  workers: Worker[],
  signal: AbortSignal,
  update: (row: Update) => void,
): Promise<Source[]> {
  signal.throwIfAborted()
  const team = snapshotWorkers(workers)
  if (!task.trim() || task.length > 6000) throw Error("Enter a task of 1–6000 characters")
  const sources = files.map(({ path, text }) => ({ path, text }))
  if (
    sources.length !== 2 ||
    sources[0].path.toLowerCase() === sources[1].path.toLowerCase() ||
    sources.some(
      (f) =>
        /[\\:\x00-\x1f\x7f]/.test(f.path) ||
        f.path.split("/").some((part) => !part.trim() || part === "." || part === "..") ||
        f.text.includes("\0") ||
        Buffer.byteLength(f.text) > 65536 ||
        !f.text.trim(),
    )
  )
    throw Error("Select two distinct relative source and test files up to 64 KiB each")
  const prompt =
    "Task: " +
    task +
    "\nImplementation file: " +
    sources[0].path +
    "\n" +
    sources[0].text +
    "\nTest file: " +
    sources[1].path +
    "\n" +
    sources[1].text +
    "\nEnd files. Implement this requirement: " +
    task +
    "\n"
  const drafts = await Promise.all(
    jobs.slice(0, Math.max(2, team.length)).map(async ({ name, role }, i) => {
      const worker = team[i % team.length]
      const start = performance.now()
      const elapsed = () => (performance.now() - start) / 1000
      const timeout = AbortSignal.any([signal, AbortSignal.timeout(90000)])
      update({ name, state: "running", seconds: 0 })
      try {
        let text = ""
        let feedback = ""
        for (let attempt = 0; attempt < 2; attempt++) {
          const output = await generateSwarmReply(
            worker,
            prompt + role + feedback,
            role +
              (i < 2
                ? " No Markdown, comments outside JSON or explanation. Encode each source newline once as \\n in JSON."
                : "") +
              (attempt ? " Previous edit rejected. Recheck the exact text and the requested JSON keys." : ""),
            timeout,
            (chars) => {
              if (!timeout.aborted) update({ name, state: "running", seconds: elapsed(), tokens: Math.ceil(chars / 4) })
            },
            true,
            i === 0 ? ["before", "after"] : i === 1 ? ["append"] : undefined,
          )
          timeout.throwIfAborted()
          if (i < 2) {
            try {
              text = parse(output.text, sources[i], i)
            } catch (error) {
              feedback =
                error instanceof Error && error.message === "Ambiguous escape"
                  ? " Your last answer contained double-escaped newlines. Encode line breaks using exactly one backslash then n."
                  : i === 0
                    ? " Edit rejected. Copy a unique, nonempty substring verbatim from the implementation into before. Supply different code in after."
                    : " Test rejected. Provide one new complete test in the append string, without repeating the existing file."
              continue
            }
          }
          update({
            name,
            state: "done",
            seconds: elapsed(),
            tokens: output.tokens,
            tps: output.tps,
            text: i === 2 ? output.text : "Proposed edit for " + sources[i].path,
          })
          return text
        }
        throw Error("Invalid edit")
      } catch {
        const text = signal.aborted
          ? "Cancelled"
          : timeout.aborted
            ? "Worker timed out"
            : "Worker unavailable or edit rejected. Try a narrower task."
        update({ name, state: "failed", seconds: elapsed(), text })
      }
    }),
  )
  signal.throwIfAborted()
  return sources.map(({ path }, i) => {
    const text = drafts[i]
    if (!text) throw Error(jobs[i].name + " did not produce a valid edit. No changes applied.")
    return { path, text }
  })
}
