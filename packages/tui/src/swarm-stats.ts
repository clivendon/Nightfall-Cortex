import type { Update } from "./swarm"

// Only simultaneous estimates belong in the live rate. Completed totals use one wall clock.
export function swarmRate(rows: Update[], seconds: number, running: boolean) {
  const unknown = running ? "Total · measuring…" : "Total · unavailable"
  if (!Number.isFinite(seconds) || seconds <= 0) return unknown
  const workers = running ? rows.filter((r) => r.state === "running") : rows
  const measured = workers.filter(
    (r) =>
      r.tokens !== undefined &&
      Number.isSafeInteger(r.tokens) &&
      r.tokens > 0 &&
      (running ? Number.isFinite(r.seconds) && r.seconds > 0 : r.state === "done"),
  )
  if (!measured.length) return unknown
  const tps = running
    ? measured.reduce((n, r) => n + r.tokens! / r.seconds, 0)
    : measured.reduce((n, r) => n + r.tokens!, 0) / seconds
  if (!Number.isFinite(tps)) return unknown
  const missing = measured.length < workers.length
  return "Total " + (running ? "≈" : "") + tps.toFixed(1) + " tok/s" + (missing ? " · partial" : "")
}
