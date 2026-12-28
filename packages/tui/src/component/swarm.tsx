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
import { discover, runSwarm, type Worker, type Update } from "../swarm"
import { swarmRate } from "../swarm-stats"

import { swarmBadge as badge, setBadge } from "../swarm-badge"
const cloud = (name: string): Worker => ({
  name,
  kind: "cloud",
  model: "kilo-auto/free",
  url: "https://api.kilo.ai/api/gateway/chat/completions",
})

export function useSwarm() {
  const dialog = useDialog(),
    toast = useToast(),
    clip = useClipboard()
  const [rows, setRows] = createSignal<Update[]>([])
  const [status, setStatus] = createSignal("")
  let controller: AbortController | undefined,
    disposed = false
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
      if (e.name === "c" && !e.ctrl) {
        const answer = rows()
          .filter((r) => r.state === "done")
          .map((r) => r.name + "\n" + r.text)
          .join("\n\n")
        if (answer)
          void clip
            .write(answer)
            .then(() => toast.show({ message: "Reviews copied", variant: "info" }))
            .catch(toast.error)
      }
      if (e.name === "s" && controller) controller.abort()
    })
    return (
      <DialogLayout header={<DialogHeader title="Sable Swarm" />}>
        <text fg="#71D9BD">
          {status()} · {badge()}
        </text>
        <text fg={theme.text.muted}>Esc hides · /swarm reopens · S stops · C copies · ↑↓ scroll</text>
        <scrollbox
          ref={(el) => {
            scroll = el
          }}
          maxHeight={Math.max(5, Math.floor(size().height * 0.56))}
        >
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
  function start(text: string, workers: Worker[]) {
    if (controller || disposed) return
    const ctrl = new AbortController()
    controller = ctrl
    const start = performance.now()
    labels = workers.map((w) => w.model)
    setRows([])
    setStatus("Reviewing")
    setBadge("Total · measuring…")
    show()
    void runSwarm(text, workers, ctrl.signal, (row) => {
      if (disposed) return
      setRows((old) =>
        old.some((x) => x.name === row.name) ? old.map((x) => (x.name === row.name ? row : x)) : [...old, row],
      )
      setBadge(swarmRate(rows(), (performance.now() - start) / 1000, true))
      if (row.name === "Synthesis") setStatus("Combining")
    })
      .catch(() => {
        setStatus("Could not start")
      })
      .finally(() => {
        controller = undefined
        if (disposed) return
        const seconds = (performance.now() - start) / 1000
        setStatus(
          ctrl.signal.aborted
            ? "Stopped"
            : !rows().some((x) => x.state === "done")
              ? "Failed"
              : rows().some((x) => x.state === "failed")
                ? "Partial"
                : "Finished",
        )
        setBadge(swarmRate(rows(), seconds, false))
      })
  }
  function write(workers: Worker[], value = "") {
    const online = workers.some((w) => w.kind === "cloud")
    dialog.replace(() => (
      <DialogPrompt
        title={online ? "Swarm · sends your task to Kilo" : "Swarm · local only"}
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
              title="Send this task to Kilo’s free cloud service?"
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
      () => <DialogAlert title="Sable Swarm" message="Checking loaded local models…" />,
      () => ctrl.abort(),
    )
    void discover(
      engines.map((e) => e.port),
      ctrl.signal,
    ).then((local) => {
      if (ctrl.signal.aborted || disposed) return
      const actions = [
        ...(rows().length ? [{ title: "Last review", description: status() + " · " + badge(), run: show }] : []),
        ...(local.length
          ? [
              { title: "Local only", description: local.map((w) => w.model).join(" + "), run: () => write(local) },
              {
                title: "Local + cloud",
                description: "Add a Kilo reviewer",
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
          description: "Two reviewers on Kilo Free",
          run: () => write([cloud("Cloud 1"), cloud("Cloud 2")]),
        },
      ]
      dialog.replace(() => (
        <DialogSelect
          title="Sable Swarm · parallel review"
          options={actions.map((a, value) => ({ ...a, value, onSelect: a.run }))}
        />
      ))
    })
  }
  return open
}
