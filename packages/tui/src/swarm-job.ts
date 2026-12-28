import { buildSwarm } from "./swarm-build"
import { sandbox } from "./swarm-sandbox"
import { previewPair, type Source } from "./swarm-files"
import type { Worker, Update } from "./swarm"

export type Job = { root: string; task: string; before: Source[] }
export type Patch = Job & { after: Source[]; diff: string; verified: boolean }

// A combined green run alone cannot prove that the new test detects a bug.
export async function runJob(
  job: Job,
  workers: Worker[],
  signal: AbortSignal,
  update: (r: Update) => void,
  stage: (label: string) => void,
): Promise<Patch> {
  const { before, task } = job
  stage("Coding + testing")
  const after = await buildSwarm(task, before, workers, signal, update)
  const diff = previewPair(before, after)
  signal.throwIfAborted()
  stage("Testing both versions")
  const began = performance.now()
  const [red, green] = await Promise.all([sandbox([before[0], after[1]], signal), sandbox(after, signal)])
  signal.throwIfAborted()
  const regression =
    !red.ok && (/^\s*[1-9]\d* fail$/m.test(red.log) || /^FAILED \(.*(?:failures|errors)=[1-9]/m.test(red.log))
  const verified = green.ok && regression
  const reason = !green.ok
    ? "Changed version failed or could not be tested"
    : !regression
      ? "New test did not demonstrate a failure on the original"
      : "Original failed · changed version passed"
  update({
    name: "Isolated tests",
    state: verified ? "done" : "failed",
    seconds: (performance.now() - began) / 1000,
    text: reason + "\nOriginal\n" + red.log.slice(-800) + "\nChanged\n" + green.log.slice(-800),
  })
  return { ...job, after, diff, verified }
}
