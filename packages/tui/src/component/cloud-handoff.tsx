import { createEffect, onCleanup } from "solid-js"
import type { SessionInfo } from "@opencode/client"
import { stickyLocalChoice } from "@opencode/util/local-profiles"
import type { Choice } from "../community-flow"
import { useClient } from "../context/client"
import { useData } from "../context/data"
import { useLocal } from "../context/local"
import { useLocation } from "../context/location"
import { useRoute } from "../context/route"
import { useDialog } from "../ui/dialog"
import { DialogConfirm } from "../ui/dialog-confirm"
import { useToast } from "../ui/toast"

type Selection = Choice & { variant?: string }
const changed = "The chat or model changed. Check your selection and try again."
const busy = "Finish the turn, queued work and any approvals before switching to cloud."

function matches(info: SessionInfo | undefined, target: Selection) {
  return (
    info?.model?.providerID === target.providerID &&
    info.model.id === target.modelID &&
    (info.model.variant ?? "default") === (target.variant ?? "default")
  )
}

function source(info?: SessionInfo) {
  return JSON.stringify([
    info?.id,
    info?.agent,
    info?.model?.providerID,
    info?.model?.id,
    info?.model?.variant ?? "default",
    info?.location.directory,
  ])
}

// Only the actual switch consumes consent. Never remember it on the draft:
// /models, favorites and individual agents can all replace that draft.
export function useCloudHandoff() {
  const client = useClient()
  const data = useData()
  const local = useLocal()
  const route = useRoute()
  const location = useLocation()
  const dialog = useDialog()
  const toast = useToast()
  let revision = 0
  createEffect(() => {
    const selection = local.model.selection()
    if (route.data.type === "session") void route.data.sessionID
    void location.ref?.directory
    void location.ref?.workspaceID
    void local.agent.current()?.id
    void selection?.providerID
    void selection?.modelID
    void selection?.variant
    revision++
  })
  onCleanup(() => revision++)

  function family(id: string) {
    // The live family index usually contains the current session as well.
    return [...new Set([id, ...data.session.family(id)])]
  }

  function idle(id: string) {
    return family(id).every(
      (member) =>
        data.session.status(member) === "idle" &&
        !data.session.permission.list(member)?.length &&
        !data.session.form.list(member)?.length &&
        !data.session.pending.list(member).some((item) => item.type !== "synthetic"),
    )
  }

  function required(id: string, selection: Choice) {
    if (stickyLocalChoice(selection.providerID)) return false
    const previous = data.session.get(id)?.model
    return !previous || stickyLocalChoice(previous.providerID)
  }

  // The event stream can lag another terminal. A normal cloud commit must
  // never overwrite an unexpected local selection, even after waiting in a queue.
  async function verify(id: string, selection: Selection, exact = false) {
    if (stickyLocalChoice(selection.providerID)) return
    const info = await client.api.session.get({ sessionID: id }, { signal: AbortSignal.timeout(5000) })
    if (
      info.id !== id ||
      !info.model ||
      stickyLocalChoice(info.model.providerID) ||
      (exact && !matches(info, selection))
    )
      throw Error(changed)
  }

  async function confirm(id: string, selection: Selection, commit: () => Promise<unknown>, voice = false) {
    const warn = (message: string) => {
      toast.show({ variant: "warning", message })
      return false
    }
    const api = client.api
    const view = revision
    const saved = source(data.session.get(id))
    const members = family(id)
    const expected = new Set(members)
    const unchanged = () => {
      const latest = family(id)
      return latest.length === expected.size && latest.every((member) => expected.has(member))
    }
    const current = () =>
      revision === view &&
      unchanged() &&
      client.api === api &&
      route.data.type === "session" &&
      route.data.sessionID === id &&
      saved === source(data.session.get(id)) &&
      local.model.available(selection)
    if (!current()) return warn(changed)
    if (!idle(id)) return warn(busy)
    const accepted = await new Promise<boolean>((resolve) => {
      dialog.replace(
        () => (
          <DialogConfirm
            title="Continue this chat in the cloud?"
            message={
              selection.providerID +
              "/" +
              selection.modelID +
              " can receive chat history, attachments and tool results." +
              (voice ? " Voice will follow this chat." : "")
            }
            label={{ confirm: "Switch", cancel: "Stay" }}
            onConfirm={() => resolve(true)}
          />
        ),
        () => resolve(false),
      )
    })
    if (!accepted) return false
    if (!current()) return warn(changed)
    if (!idle(id)) return warn(busy)
    const options = { signal: AbortSignal.timeout(5000) }
    // Active work is reported globally. Pending work is scoped to one session,
    // and a child can be waiting on a form before its event reaches the TUI.
    async function pending(sessionID: string) {
      const input = { sessionID }
      const [inbox, permissions, forms] = await Promise.all([
        api.session.inbox.list(input, options),
        api.permission.list(input, options),
        api.session.form.list(input, options),
      ])
      return inbox.some((item) => item.type !== "synthetic") || permissions.length > 0 || forms.length > 0
    }
    // Check at most four sessions at once. Keep the parent and the global
    // activity snapshot in the final batch so slow children cannot age them.
    const batch = 4
    let end = members.length
    while (end > batch) {
      const queued = await Promise.all(members.slice(end - batch, end).map(pending))
      if (!current()) return warn(changed)
      if (options.signal.aborted || !idle(id) || queued.some(Boolean)) return warn(busy)
      end -= batch
    }
    const [info, active, queued] = await Promise.all([
      api.session.get({ sessionID: id }, options),
      api.session.active(options),
      Promise.all(members.slice(0, end).map(pending)),
    ])
    if (!current() || info.id !== id || saved !== source(info)) return warn(changed)
    if (options.signal.aborted || !idle(id) || members.some((member) => active[member]) || queued.some(Boolean))
      return warn(busy)
    await commit()
    // The switch response can beat its event. Reconcile before the next
    // Enter so the same handoff never asks twice or trusts an old approval.
    if (!matches(data.session.get(id), selection)) {
      data.session.invalidate(id)
      await data.session.sync(id)
    }
    if (
      !matches(data.session.get(id), selection) ||
      client.api !== api ||
      route.data.type !== "session" ||
      route.data.sessionID !== id
    )
      return warn(changed)
    return true
  }

  return { idle, required, verify, confirm }
}
