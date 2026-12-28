import { spawn } from "node:child_process"
import { randomUUID } from "node:crypto"
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises"
import { dirname, join } from "node:path"

type Result = { ok: boolean; log: string }
const failed = (log: string): Result => ({ ok: false, log })
const extension = /\.(?:[cm]?[jt]sx?|py)$/
function allowed(path: string) {
  return (
    path.length <= 512 &&
    extension.test(path) &&
    path.split("/").every((part) => /^[a-zA-Z0-9_][a-zA-Z0-9._-]*$/.test(part))
  )
}

// The user manager applies limits to the entire process tree, including subprocesses.
// No interpreter fallback on machines without both layers of containment.
function run(dir: string, test: string, python: boolean, signal: AbortSignal): Promise<Result> {
  const unit = "sable-test-" + randomUUID() + ".service"
  const args = [
    "--user",
    "--quiet",
    "--collect",
    "--wait",
    "--pipe",
    "--unit=" + unit,
    "-p",
    "MemoryMax=512M",
    "-p",
    "MemorySwapMax=0",
    "-p",
    "TasksMax=64",
    "-p",
    "RuntimeMaxSec=10",
    "-p",
    "TimeoutStopSec=1",
    "-p",
    "CPUQuota=200%",
    "-p",
    "LimitCORE=0",
    "-p",
    "LimitNOFILE=256",
    "-p",
    "LimitFSIZE=8388608",
    "-p",
    "NoNewPrivileges=yes",
    "/usr/bin/bwrap",
    "--unshare-all",
    "--unshare-user",
    "--disable-userns",
    "--die-with-parent",
    "--new-session",
    "--cap-drop",
    "ALL",
    "--clearenv",
    "--ro-bind",
    "/usr",
    "/usr",
    "--symlink",
    "usr/bin",
    "/bin",
    "--symlink",
    "usr/lib",
    "/lib",
    "--symlink",
    "usr/lib64",
    "/lib64",
    "--proc",
    "/proc",
    "--dev",
    "/dev",
    "--size",
    "33554432",
    "--tmpfs",
    "/tmp",
    "--dir",
    "/tmp/home",
    "--ro-bind",
    dir,
    "/project",
    "--chdir",
    "/project",
    "--setenv",
    "HOME",
    "/tmp/home",
    "--setenv",
    "LANG",
    "C.UTF-8",
    "--setenv",
    "PATH",
    "/usr/bin",
    "--setenv",
    "NO_COLOR",
    "1",
    ...(python
      ? [
          "--",
          "/usr/bin/python3",
          "-IBS",
          "-c",
          "import sys, unittest; sys.path.insert(0, '/project'); unittest.main(module=None)",
          test,
        ]
      : ["--ro-bind", process.execPath, "/bun", "--setenv", "BUN_BE_BUN", "1", "--", "/bun", "test", "./" + test]),
  ]
  return new Promise((resolve) => {
    const child = spawn("/usr/bin/systemd-run", args, { stdio: ["ignore", "pipe", "pipe"] })
    let output = "",
      reason = ""
    const stop = (message: string) => {
      if (reason) return
      reason = message
      child.kill("SIGKILL")
      spawn("/usr/bin/systemctl", ["--user", "stop", "--no-block", unit], { stdio: "ignore" }).on("error", () => {})
    }
    const abort = () => stop("Cancelled")
    const timeout = setTimeout(() => stop("Sandbox timed out"), 14000)
    signal.addEventListener("abort", abort, { once: true })
    if (signal.aborted) abort()
    const collect = (text: string) => {
      if (reason) return
      output += text
      if (Buffer.byteLength(output) > 32768) stop("Test output exceeded 32 KiB")
    }
    child.stdout.setEncoding("utf8").on("data", collect)
    child.stderr.setEncoding("utf8").on("data", collect)
    child.on("error", () => {
      reason = "Cannot start isolated test runner"
    })
    child.on("close", (code) => {
      clearTimeout(timeout)
      signal.removeEventListener("abort", abort)
      if (reason) return resolve(failed(reason))
      const log = output
        .replaceAll(dir, "/project")
        .replace(/[\x00-\x09\x0b-\x1f\x7f-\x9f]/g, "")
        .trim()
      const ran = python
        ? /^Ran [1-9]\d* tests? in /m.test(log) && /^OK$/m.test(log)
        : /^\s*[1-9]\d* pass$/m.test(log) && !/^\s*[1-9]\d* (skip|todo|fail)/m.test(log)
      resolve({
        ok: code === 0 && ran,
        log: log.slice(-4000) || "No test result. Check Bubblewrap and the systemd user session.",
      })
    })
  })
}

export async function sandbox(files: { path: string; text: string }[], signal: AbortSignal): Promise<Result> {
  if (signal.aborted) return failed("Cancelled")
  if (process.platform !== "linux") return failed("Isolated test runs require Linux, Bubblewrap and user systemd.")
  files = files.map(({ path, text }) => ({ path, text }))
  if (
    files.length !== 2 ||
    files[0].path === files[1].path ||
    files.some((f) => !allowed(f.path) || f.text.length > 256000)
  )
    return failed("Choose two distinct project-relative Python or JS/TS files with simple filenames.")
  const python = files[1].path.endsWith(".py")
  if (python !== files[0].path.endsWith(".py")) return failed("Implementation and test must use the same runtime.")
  let dir: string | undefined
  try {
    dir = await mkdtemp("/tmp/sable-test-")
    for (const file of files) {
      const target = join(dir, file.path)
      await mkdir(dirname(target), { recursive: true, mode: 0o700 })
      await writeFile(target, file.text, { flag: "wx", mode: 0o600 })
    }
    return signal.aborted ? failed("Cancelled") : await run(dir, files[1].path, python, signal)
  } catch {
    return failed("Could not set up isolated tests.")
  } finally {
    if (dir) await rm(dir, { recursive: true, force: true })
  }
}
