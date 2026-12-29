import { createSignal, For, onCleanup, Show } from "solid-js"
import { useKeyboard, useTerminalDimensions } from "@opentui/solid"
import type { ScrollBoxRenderable } from "@opentui/core"
import { engines } from "@opencode/util/local-profiles"
import { useDialog, DialogLayout, DialogHeader } from "../ui/dialog"
import { DialogSelect } from "../ui/dialog-select"
import { DialogPrompt } from "../ui/dialog-prompt"
import { DialogAlert } from "../ui/dialog-alert"
import { useTheme } from "../context/theme"
import { useClipboard } from "../context/clipboard"
import { useToast } from "../ui/toast"
import { discover, runSwarm, zenWorker as cloud, zenCooldown, type Worker, type Update } from "../swarm"
import { useCodingJob } from "./swarm-job"
import { runJob, type Job, type Patch } from "../swarm-job"
import { applyPair } from "../swarm-files"
import { swarmRate } from "../swarm-stats"

import { swarmBadge as badge, setBadge } from "../swarm-badge"

export function useSwarm() {
  const dialog = useDialog(),
    toast = useToast(),
    clip = useClipboard()
  const [rows, setRows] = createSignal<Update[]>([])
  const [status, setStatus] = createSignal("")
  let controller: AbortController | undefined,
    disposed = false
  const [patch, setPatch] = createSignal<Patch>()
  const [applied, setApplied] = createSignal(false)
  const coding = useCodingJob((job, workers) => start(job.task, workers, job))
  let lastBuild = false
  function confirmApply() {
    const proposed = patch()
    if (controller || !proposed?.verified || applied()) return
    dialog.replace(() => (
      <DialogSelect
        title="Apply both changes to the selected project?"
        options={[
          { title: "Back to diff", description: proposed.root, value: 0, onSelect: show },
          {
            title: "Apply tested edits",
            description: proposed.before.map((f) => f.path).join(" + "),
            value: 1,
            onSelect: () => {
              if (controller || proposed !== patch() || applied()) return
              try {
                applyPair(proposed.root, proposed.before, proposed.after)
                setApplied(true)
                setStatus("Applied")
              } catch (e) {
                toast.show({ variant: "warning", message: e instanceof Error ? e.message : "Apply failed" })
              }
              show()
            },
          },
        ]}
      />
    ))
  }
  let labels: string[] = []
  onCleanup(() => {
    disposed = true
    controller?.abort()
    setBadge("")
  })
  function report() {
    const theme = useTheme().surface("dialog")
    const size = useTerminalDimensions()
    let scroll: ScrollBoxRenderable | undefined
    useKeyboard((e) => {
      if (e.name === "up" || e.name === "down") scroll?.scrollBy(e.name === "up" ? -2 : 2)
      if (e.name === "a" && !e.ctrl) confirmApply()
      if (e.name === "c" && !e.ctrl) {
        const answer =
          patch()?.diff ||
          rows()
            .filter((r) => r.state === "done")
            .map((r) => r.name + "\n" + r.text)
            .join("\n\n")
        if (answer)
          void clip
            .write(answer)
            .then(() => toast.show({ message: "Copied", variant: "info" }))
            .catch(toast.error)
      }
      if (e.name === "s" && controller) controller.abort()
    })
    return (
      <DialogLayout header={<DialogHeader title="Nightfall Swarm" />}>
        <text fg="#71D9BD">
          {status()} · {badge()}
        </text>
        <text fg={theme.text.muted}>Esc hides · /swarm reopens · S stops · C copies · ↑↓ scroll</text>
        <Show when={patch()?.verified && !applied()}>
          <text fg="#71D9BD" onMouseUp={confirmApply}>
            A · Review and apply both edits
          </text>
        </Show>
        <scrollbox
          ref={(el) => {
            scroll = el
          }}
          maxHeight={Math.max(5, Math.floor(size().height * 0.56))}
        >
          <Show when={patch()}>
            {(p) => (
              <box>
                <text fg={theme.text.muted}>{p().root}</text>
                <text fg={theme.text.base}>{p().diff}</text>
              </box>
            )}
          </Show>
          <For each={rows()}>
            {(row, i) => (
              <box paddingTop={1}>
                <text fg={row.state === "failed" ? "#F6BD73" : "#71D9BD"}>
                  {row.name} · {row.state} · {row.seconds.toFixed(1)}s{row.tps ? " · " + row.tps + " tok/s" : ""}
                </text>
                <text fg={theme.text.muted}>{labels[i()] ?? "Combined review"}</text>
                <Show when={row.text}>
                  <text fg={theme.text.base}>{row.text}</text>
                </Show>
              </box>
            )}
          </For>
        </scrollbox>
      </DialogLayout>
    )
  }
  function show() {
    dialog.replace(report)
    dialog.setSize("large")
  }
  function start(text: string, workers: Worker[], job?: Job) {
    if (controller || disposed) return
    const ctrl = new AbortController()
    controller = ctrl
    const start = performance.now()
    lastBuild = !!job
    setApplied(false)
    setPatch(undefined)
    labels = workers.map((w) => w.model)
    if (job && labels.length === 1) labels.push(labels[0])
    if (job) labels.push("Offline sandbox")
    setRows([])
    setStatus("Reviewing")
    setBadge("Total · measuring…")
    show()
    const online = workers.some((w) => w.kind === "cloud")
    const update = (row: Update) => {
      if (disposed) return
      setRows((old) =>
        old.some((x) => x.name === row.name) ? old.map((x) => (x.name === row.name ? row : x)) : [...old, row],
      )
      setBadge(
        swarmRate(
          rows().filter((r) => r.name !== "Isolated tests"),
          (performance.now() - start) / 1000,
          true,
        ),
      )
      if (row.name === "Synthesis") setStatus("Combining")
    }
    void (
      job
        ? runJob(job, workers, ctrl.signal, update, (v) => {
            if (!disposed) setStatus(v)
          }).then((p) => {
            if (!disposed && !ctrl.signal.aborted) setPatch(p)
          })
        : runSwarm(text, workers, ctrl.signal, update)
    )
      .catch((e) => {
        update({
          name: "Stopped",
          state: "failed",
          seconds: 0,
          text: e instanceof Error ? e.message : "Could not start",
        })
      })
      .finally(() => {
        controller = undefined
        if (disposed) return
        const limit = online && zenCooldown()
        if (limit && !ctrl.signal.aborted && !rows().some((r) => r.text?.startsWith("OpenCode Zen rate limit")))
          update({ name: "OpenCode Zen", state: "failed", seconds: 0, text: limit })
        const seconds = (performance.now() - start) / 1000
        setStatus(
          ctrl.signal.aborted
            ? "Stopped"
            : job
              ? patch()?.verified
                ? "Tests passed"
                : "No edits applied"
              : !rows().some((x) => x.state === "done")
                ? "Failed"
                : rows().some((x) => x.state === "failed")
                  ? "Partial"
                  : "Finished",
        )
        setBadge(
          swarmRate(
            rows().filter((r) => r.name !== "Isolated tests"),
            seconds,
            false,
          ),
        )
      })
  }
  function write(workers: Worker[], value = "") {
    const online = workers.some((w) => w.kind === "cloud")
    dialog.replace(() => (
      <DialogPrompt
        title={online ? "Swarm · sends your task to OpenCode Zen" : "Swarm · local only"}
        value={value}
        description={() => (
          <text>
            {workers.map((w) => w.model).join(" + ")}
            {"\n"}Only the text below is shared. No chat, files or tools.
          </text>
        )}
        placeholder="Question or code to review · up to 6,000 characters"
        onConfirm={(v) => {
          if (!v.trim() || v.length > 6000) {
            toast.show({ variant: "warning", message: "Enter 1 to 6,000 characters" })
            return
          }
          if (!online) return start(v, workers)
          dialog.replace(() => (
            <DialogSelect
              title="Send this task to OpenCode Zen’s free cloud service?"
              options={[
                { title: "Back to draft", value: 0, onSelect: () => write(workers, v) },
                {
                  title: "Send this task once",
                  description: "Cloud provider can read it",
                  value: 1,
                  onSelect: () => start(v, workers),
                },
              ]}
            />
          ))
        }}
      />
    ))
  }
  function open() {
    if (controller) return show()
    const ctrl = new AbortController()
    dialog.replace(
      () => <DialogAlert title="Nightfall Swarm" message="Checking loaded local models…" />,
      () => ctrl.abort(),
    )
    void discover(
      engines.map((e) => e.port),
      ctrl.signal,
    ).then((local) => {
      if (ctrl.signal.aborted || disposed) return
      const actions = [
        ...(rows().length
          ? [
              {
                title: lastBuild ? "Last coding job" : "Last review",
                description: status() + " · " + badge(),
                run: show,
              },
            ]
          : []),
        ...(local.length
          ? [
              { title: "Local only", description: local.map((w) => w.model).join(" + "), run: () => write(local) },
              {
                title: "Local + cloud",
                description: "Add DeepSeek Flash via OpenCode Zen",
                run: () => write([...local, cloud("Cloud")]),
              },
            ]
          : [
              {
                title: "No local model loaded",
                description: "How to start one",
                run: () =>
                  dialog.replace(() => (
                    <DialogAlert
                      title="Start a local reviewer"
                      message="Use /local to choose an Ollama model. Send it a message to load it, then reopen /swarm."
                    />
                  )),
              },
            ]),
        {
          title: "Cloud only",
          description: zenCooldown() ?? "One DeepSeek review and test plan via OpenCode Zen",
          run: () => write([cloud("Cloud")]),
        },
        ...(process.platform === "linux"
          ? [
              {
                title: "Code + fix bugs",
                description: "Write code and tests together",
                run: () => {
                  const groups = [
                    ...(local.length
                      ? [
                          { title: "Local only", team: local },
                          { title: "Local + cloud", team: [...local, cloud("Cloud")] },
                        ]
                      : []),
                    { title: "Cloud only", team: [cloud("Cloud 1"), cloud("Cloud 2")] },
                  ]
                  dialog.replace(() => (
                    <DialogSelect
                      title="Coding team · Linux"
                      options={groups.map((g, value) => ({
                        title: g.title,
                        description: g.team.map((w) => w.model).join(" + "),
                        value,
                        onSelect: () => coding(g.team),
                      }))}
                    />
                  ))
                },
              },
            ]
          : []),
      ]
      dialog.replace(() => (
        <DialogSelect
          title="Nightfall Swarm · parallel review"
          options={actions.map((a, value) => ({ ...a, value, onSelect: a.run }))}
        />
      ))
    })
  }
  return open
}
