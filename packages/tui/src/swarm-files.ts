import fs from "node:fs"
import { randomUUID } from "node:crypto"
import path from "node:path"

export type Source = { path: string; text: string }

const max = 24 * 1024
const sensitive =
  /(^|[./_ -])(node_modules|vendor|venv|credentials?|secrets?|passwords?|tokens?|private|keys?|apikey|api_key|id_rsa|env)([./_ -]|$)/i
function paths(names: string[]) {
  if (names.length !== 2 || names[0] === names[1]) throw Error("Select two distinct files")
  for (const name of names) {
    if (
      name.length > 400 ||
      sensitive.test(name) ||
      !/\.(js|ts|mjs|py)$/.test(name) ||
      name.split("/").some((part) => !/^[a-zA-Z0-9_][a-zA-Z0-9_. +_-]*$/.test(part) || /[ .]$/.test(part))
    )
      throw Error("Choose ordinary project-relative source paths without hidden or sensitive files")
  }
  if (names[0].endsWith(".py") !== names[1].endsWith(".py")) throw Error("Both files must use the same runtime")
}

function validate(text: string) {
  if (
    !text.trim() ||
    Buffer.byteLength(text) > max ||
    text.split("\n").length > 3000 ||
    /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ufeff]|\r(?!\n)/.test(text) ||
    Buffer.from(text).toString() !== text
  )
    throw Error("Choose plain UTF-8 source up to 24 KiB and 3,000 lines")
}

// Keep the selected directories open so replacement symlinks cannot redirect writes.
function withFiles<T>(root: string, names: string[], fn: (files: string[]) => T) {
  paths(names)
  if (process.platform !== "linux" || !path.isAbsolute(root) || fs.realpathSync.native(root) !== path.resolve(root))
    throw Error("Open a local Linux project without symlinks")
  const dirs: number[] = []
  function pin(name: string) {
    const fd = fs.openSync(name, fs.constants.O_DIRECTORY | fs.constants.O_NOFOLLOW | fs.constants.O_RDONLY)
    dirs.push(fd)
    return "/proc/self/fd/" + fd
  }
  try {
    const base = pin(root)
    return fn(
      names.map((name) => {
        const parts = name.split("/")
        const leaf = parts.pop()!
        const dir = parts.reduce((dir, part) => pin(dir + "/" + part), base)
        if (fs.realpathSync.native(dir) !== path.dirname(path.join(root, name))) throw Error("Folder changed")
        return dir + "/" + leaf
      }),
    )
  } finally {
    for (const fd of dirs) fs.closeSync(fd)
  }
}

function read(file: string) {
  if (!fs.lstatSync(file).isFile()) throw Error("Select regular files only")
  const fd = fs.openSync(file, fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW | fs.constants.O_NONBLOCK)
  try {
    const stat = fs.fstatSync(fd)
    if (!stat.isFile() || stat.nlink !== 1 || stat.size > max || stat.mode & 0o7000)
      throw Error("Unsafe or oversized source")
    const buf = Buffer.alloc(max + 1)
    const size = fs.readSync(fd, buf, 0, buf.length, 0)
    if (size !== stat.size) throw Error("File changed during read")
    const text = new TextDecoder("utf8", { fatal: true, ignoreBOM: true }).decode(buf.subarray(0, size))
    validate(text)
    return { text, stat }
  } finally {
    fs.closeSync(fd)
  }
}

export function loadPair(root: string, sourcePath: string, testPath: string): Source[] {
  const names = [sourcePath, testPath]
  return withFiles(root, names, (files) => files.map((file, i) => ({ path: names[i], text: read(file).text })))
}

function check(before: Source[], after: Source[]) {
  paths(before.map((file) => file.path))
  if (after.length !== 2) throw Error("Expected two edits")
  for (const [i, file] of before.entries()) {
    if (file.path !== after[i].path || file.text === after[i].text)
      throw Error("Expected changes to both selected files")
    validate(file.text)
    validate(after[i].text)
  }
}

// Small bounded LCS. Render each changed region with three lines of context.
function diff(file: Source, next: Source) {
  const a = file.text.match(/[^\n]*\n|[^\n]+$/g)!
  const b = next.text.match(/[^\n]*\n|[^\n]+$/g)!
  const stride = b.length + 1
  const lcs = new Uint16Array((a.length + 1) * stride)
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--) {
      const k = i * stride + j
      lcs[k] = a[i] === b[j] ? 1 + lcs[k + stride + 1] : Math.max(lcs[k + 1], lcs[k + stride])
    }
  const rows: { i: number; j: number; kind: string; text: string }[] = []
  let i = 0,
    j = 0
  while (i < a.length || j < b.length) {
    const kind =
      a[i] === b[j]
        ? " "
        : j === b.length || (i < a.length && lcs[(i + 1) * stride + j] >= lcs[i * stride + j + 1])
          ? "-"
          : "+"
    rows.push({ i, j, kind, text: kind === "+" ? b[j] : a[i] })
    if (kind !== "+") i++
    if (kind !== "-") j++
  }
  const out = ["--- a/" + file.path, "+++ b/" + file.path]
  const ranges: { start: number; end: number }[] = []
  rows.forEach(({ kind }, index) => {
    if (kind === " ") return
    const start = Math.max(0, index - 3),
      end = Math.min(rows.length, index + 4),
      last = ranges.at(-1)
    if (last && last.end >= start) last.end = end
    else ranges.push({ start, end })
  })
  for (const { start, end } of ranges) {
    const first = rows[start],
      last = rows[end] ?? { i, j }
    out.push(`@@ -${first.i + 1},${last.i - first.i} +${first.j + 1},${last.j - first.j} @@`)
    for (const row of rows.slice(start, end)) {
      out.push(row.kind + row.text.replace(/\n$/, "").replace(/\r$/, "␍"))
      if (!row.text.endsWith("\n")) out.push("\\ No newline at end of file")
    }
  }
  return out.join("\n")
}

export function previewPair(before: Source[], after: Source[]): string {
  check(before, after)
  return before.map((file, i) => diff(file, after[i])).join("\n")
}

export function applyPair(root: string, before: Source[], after: Source[]): void {
  check(before, after)
  withFiles(
    root,
    before.map((f) => f.path),
    (files) => {
      const entries = files.map((file, i) => {
        const { text, stat } = read(file)
        if (text !== before[i].text) throw Error("File changed since review. Run Swarm again.")
        const temp = path.join(path.dirname(file), ".swarm-" + randomUUID())
        return { file, i, stat, temp, backup: temp + ".old", staged: false, moved: false, installed: false }
      })
      try {
        for (const entry of entries) {
          const fd = fs.openSync(entry.temp, "wx", 0o600)
          entry.staged = true
          try {
            fs.writeFileSync(fd, after[entry.i].text)
            fs.fchmodSync(fd, entry.stat.mode & 0o777)
            fs.fsyncSync(fd)
          } finally {
            fs.closeSync(fd)
          }
        }
        for (const entry of entries) {
          fs.renameSync(entry.file, entry.backup)
          entry.moved = true
          const { text, stat } = read(entry.backup)
          if (stat.ino !== entry.stat.ino || stat.mode !== entry.stat.mode || text !== before[entry.i].text)
            throw Error("File changed during apply")
          fs.linkSync(entry.temp, entry.file)
          entry.installed = true
        }
      } catch (error) {
        const conflicts: string[] = []
        for (const entry of entries.reverse()) {
          if (!entry.moved) continue
          try {
            if (
              entry.installed &&
              fs.lstatSync(entry.file).ino === fs.lstatSync(entry.temp).ino &&
              fs.readFileSync(entry.file, "utf8") === after[entry.i].text
            )
              fs.unlinkSync(entry.file)
            fs.linkSync(entry.backup, entry.file)
            fs.unlinkSync(entry.backup)
          } catch {
            conflicts.push(path.join(path.dirname(before[entry.i].path), path.basename(entry.backup)))
          }
        }
        if (conflicts.length) throw Error("Concurrent edits preserved. Check backups in " + conflicts.join(", "))
        throw error
      } finally {
        for (const entry of entries) if (entry.staged) fs.unlinkSync(entry.temp)
      }
      for (const entry of entries) fs.unlinkSync(entry.backup)
    },
  )
}
