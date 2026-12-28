import type { Update } from "./swarm"

// Only simultaneous estimates belong in the live rate. Completed totals use one wall clock.
export function swarmRate(rows: Update[], seconds: number, running: boolean) {
  const measured = rows.filter(
    (r) => r.tokens !== undefined && (running ? r.state === "running" && r.seconds > 0 : r.state === "done"),
  )
  const missing = rows.some((r) =>
    running ? r.state === "running" && !r.tokens : r.state === "failed" || (r.state === "done" && !r.tokens),
  )
  if (!measured.length || seconds <= 0) return running ? "Total · measuring…" : "Total · unavailable"
  const tps = running
    ? measured.reduce((n, r) => n + r.tokens! / r.seconds, 0)
    : measured.reduce((n, r) => n + r.tokens!, 0) / seconds
  return "Total " + (running ? "≈" : "") + tps.toFixed(1) + " tok/s" + (missing ? " · partial" : "")
}
