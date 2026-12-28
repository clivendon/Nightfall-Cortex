import { createEffect, createSignal, onCleanup, untrack } from "solid-js"
import { existsSync, readFileSync } from "node:fs"
import path from "node:path"
import { engines, localID, stickyLocalChoice, type LocalProfile } from "@opencode/util/local-profiles"
import { useStorage } from "../context/storage"
import { useArgs } from "../context/args"
import { useClient } from "../context/client"
import { useData } from "../context/data"
import { useRoute } from "../context/route"
import { useLocal } from "../context/local"
import { useLocation } from "../context/location"
import { usePromptRef } from "../context/prompt"
import { Keymap } from "../context/keymap"
import { useTuiApp, useTuiPaths, useTuiTerminalEnvironment } from "../context/runtime"
import { useDialog } from "../ui/dialog"
import { useToast } from "../ui/toast"
import { DialogAlert } from "../ui/dialog-alert"
import { DialogSelect } from "../ui/dialog-select"
import { DialogConfirm } from "../ui/dialog-confirm"
import { DialogPrompt } from "../ui/dialog-prompt"
import {
  checkTag,
  cloudChoices,
  inventory,
  localEndpoint,
  localName,
  pull,
  sameChoice,
  type Choice,
} from "../community-flow"

type Action = { title: string; description?: string; run: () => void }

export function useCommunity(ready: () => boolean) {
  const args = useArgs(),
    app = useTuiApp(),
    paths = useTuiPaths(),
    terminal = useTuiTerminalEnvironment()
  const dialog = useDialog(),
    toast = useToast(),
    keys = Keymap.use(),
    client = useClient()
  const local = useLocal(),
    route = useRoute(),
    data = useData(),
    location = useLocation(),
    prompt = usePromptRef()
  const [prefs, save] = useStorage().store<{ seen?: boolean }>("community-setup", { initial: {} })
  const models = () => data.location.model.list(location.ref) ?? []
  const session = () => (route.data.type === "session" ? route.data.sessionID : undefined)
  const link = path.join(paths.home, ".local/share/larpcode-voice/linked-session.json")
  const linked = (id: string) => {
    if (process.platform !== "linux" || !existsSync(link)) return false
    try {
      return JSON.parse(readFileSync(link, "utf8")).id === id
    } catch {
      return false
    }
  }
  const idle = (id?: string) =>
    !id ||
    [id, ...data.session.family(id)].every(
      (member) =>
        data.session.status(member) === "idle" &&
        !data.session.permission.list(member)?.length &&
        !data.session.form.list(member)?.length &&
        !data.session.pending.list(member).some((p) => p.type !== "synthetic"),
    )
  const say = (message: string) => toast.show({ variant: "info", message, duration: 5200 })
  const alert = (title: string, message: string) =>
    dialog.replace(() => <DialogAlert title={title} message={message} />)
  function menu(title: string, items: Action[]) {
    dialog.replace(() => (
      <DialogSelect
        title={title}
        options={items.map(({ title, description, run }, value) => ({ title, description, value, onSelect: run }))}
      />
    ))
  }
  const dispatch = (id: string) => {
    dialog.clear()
    keys.dispatch(id)
  }
  let changing = false,
    disposed = false
  let navigation = 0
  let cancelTask: (() => void) | undefined
  createEffect(() => {
    const activeRoute = route.data
    // Subscribe to both the tab and its location, including a switch away and back.
    if (activeRoute.type === "session") void activeRoute.sessionID
    void location.ref?.directory
    void location.ref?.workspaceID
    navigation++
    untrack(() => cancelTask?.())
  })
  onCleanup(() => {
    cancelTask?.()
    disposed = true
  })
  function select(choice: Choice, label: string) {
    const view = navigation
    const id = session(),
      previous = local.model.current(),
      voice = !!id && linked(id)
    const engine = engines.find((e) => e.id === choice.providerID)
    const cloud = !engine
    if (localID(choice.providerID) && !engine) return say("That local engine is off.")
    const blocked = () =>
      disposed || view !== navigation || id !== session() || !sameChoice(previous, local.model.current()) || !idle(id)
    const change = async () => {
      if (changing) return
      if (blocked()) return say("Finish the turn and any approvals in the same chat first.")
      changing = true
      try {
        if (engine) {
          const p = (
            await client.api.provider.get(
              { providerID: engine.id, location: location.ref },
              { signal: AbortSignal.timeout(4000) },
            )
          ).data
          const m = models().find((m) => m.providerID === engine.id && m.id === choice.modelID)
          if (
            p.id !== engine.id ||
            p.activation !== "enabled" ||
            !m?.enabled ||
            (m.package ?? p.package) !== "@opencode/ai/providers/openai-compatible" ||
            !localEndpoint(p, engine.origin) ||
            m?.modelID !== choice.modelID ||
            (m.settings?.baseURL && m.settings.baseURL !== p.settings?.baseURL) ||
            m.body?.model ||
            p.body?.model ||
            p.package !== "@opencode/ai/providers/openai-compatible"
          )
            return say("Cannot verify a local Ollama connection. Check /local.")
          if (!(await checkTag(choice.modelID, engine.origin)))
            return say("Choose a local model with tool support for this workspace.")
        }
        if (blocked() || !local.model.available(choice))
          return say("The chat or available models changed. Open /setup to try again.")
        if (id)
          await client.api.session.switchModel({
            sessionID: id,
            model: { providerID: choice.providerID, id: choice.modelID },
          })
        if (disposed || view !== navigation || session() !== id) return
        local.model.set(choice, { recent: true })
        say((cloud ? "Cloud · " : "Local · ") + label + (id ? " · same chat" : ""))
        // A fresh link invalidates old voice approval tokens. A different chat is never retargeted.
        if (id && voice && linked(id)) keys.dispatch("larpvoice.link")
      } catch {
        say(cloud ? "Could not switch models. Check your connection." : "Local switch failed. Check Ollama and /local.")
      } finally {
        changing = false
      }
    }
    if (!idle(id)) {
      dialog.clear()
      say("Finish this turn and any approvals first. Your chat stays here.")
      return
    }
    if (
      id &&
      cloud &&
      (voice || stickyLocalChoice(previous?.providerID) || stickyLocalChoice(data.session.get(id)?.model?.providerID))
    ) {
      dialog.replace(() => (
        <DialogConfirm
          title={"Continue with " + label + "?"}
          message={
            "Future requests can send chat history and tool results to this cloud provider." +
            (voice ? " Voice will follow this chat." : "")
          }
          label={{ confirm: "Switch", cancel: "Stay" }}
          onConfirm={() => void change()}
        />
      ))
      return
    }
    dialog.clear()
    void change()
  }
  function cloud() {
    const choices = cloudChoices(models())
    if (!choices.length)
      return alert(
        "No free cloud model available",
        "Keep this chat and check /models or /connect. No paid provider was selected.",
      )
    menu(
      "Cloud · choose for this chat",
      choices.map((m) => ({
        title: m.name,
        description: m.providerID === "larpcode" ? "Kilo · no account" : "OpenCode · free",
        run: () => select({ modelID: m.id, providerID: m.providerID }, m.name),
      })),
    )
  }
  // A modal owns one cancellable operation. Returning to the prompt, changing
  // tabs or closing a dialog must never commit a stale selection.
  function task<T>(
    title: string,
    work: (signal: AbortSignal, update: (s: string) => void) => Promise<T>,
    done: (v: T) => void,
    failed: () => void,
  ) {
    const [text, set] = createSignal("Checking…  Esc to cancel")
    const id = session(),
      controller = new AbortController()
    const expire = setTimeout(
      () => {
        if (!controller.signal.aborted) {
          controller.abort()
          failed()
        }
      },
      30 * 60 * 1000,
    )
    const cancel = () => {
      controller.abort()
      dialog.clear()
    }
    dialog.replace(
      () => <DialogAlert title={title} message={text() + "   Enter to cancel"} />,
      () => {
        if (cancelTask === cancel) cancelTask = undefined
        clearTimeout(expire)
        controller.abort()
      },
    )
    cancelTask = cancel
    const active = () => !disposed && !controller.signal.aborted && id === session()
    work(controller.signal, set).then(
      (v) => {
        if (active()) done(v)
      },
      () => {
        if (active()) failed()
      },
    )
  }
  function download(input: string, engine: LocalProfile) {
    const tag = input.trim()
    if (!localName(tag))
      return alert(
        "Invalid local model",
        "Enter an Ollama name and tag, for example qwen3:4b. Cloud tags and URLs are excluded.",
      )
    dialog.replace(() => (
      <DialogConfirm
        title={"Download " + tag + "?"}
        message="Ollama will fetch model weights over the internet. This can use several GB. Check disk space and the model license before continuing."
        label={{ confirm: "Download" }}
        onConfirm={() =>
          queueMicrotask(() =>
            task(
              "Downloading " + tag,
              (s, u) => pull(tag, s, u, engine.origin),
              () => browse(engine),
              () =>
                alert("Download interrupted", "Check the tag, free space and network. Retry from /local to resume."),
            ),
          )
        }
      />
    ))
  }
  function localMenu() {
    if (!terminal.localServer || location.ref?.workspaceID)
      return alert("Local setup", "Open a terminal on the PC running Ollama to set up local models.")
    if (engines.length === 1) return browse(engines[0])
    menu(
      "Local · choose a device",
      engines.map((engine) => ({
        title: engine.name,
        description: "127.0.0.1 · " + engine.port,
        run: () => browse(engine),
      })),
    )
  }
  function browse(engine: LocalProfile) {
    task(
      "Local models",
      (signal) => inventory(engine.origin, signal),
      (tags) => {
        menu("Local · " + engine.name, [
          ...tags.map((t) => ({
            title: t.model,
            description: (t.size / 1e9).toFixed(1) + " GB",
            run: () => {
              task(
                "Connecting to " + t.model,
                async (signal) => {
                  if (!(await checkTag(t.model, engine.origin, signal))) return false
                  for (let n = 0; n < 22 && !signal.aborted; n++) {
                    if (models().some((m) => m.providerID === engine.id && m.id === t.model)) return true
                    await new Promise((r) => setTimeout(r, 450))
                  }
                  throw Error("No match")
                },
                (available) =>
                  available
                    ? select({ providerID: engine.id, modelID: t.model }, t.model)
                    : alert("Chat only", "That model lacks tools. Choose a tool-capable model for coding and actions."),
                () =>
                  alert(
                    "Model unavailable",
                    "Check that the model is installed locally, then retry /local. Your current model stays selected.",
                  ),
              )
            },
          })),
          {
            title: "Download a local model",
            description: "Choose a tag",
            run: () =>
              menu("Download with Ollama", [
                { title: "Qwen 3 · 4B", description: "Lightweight", run: () => download("qwen3:4b", engine) },
                { title: "Qwen 3 · 8B", description: "Larger", run: () => download("qwen3:8b", engine) },
                {
                  title: "Enter another model tag",
                  run: () =>
                    dialog.replace(() => (
                      <DialogPrompt
                        title="Ollama model"
                        placeholder="name:tag"
                        onConfirm={(v) => download(v, engine)}
                      />
                    )),
                },
              ]),
          },
          { title: "Refresh installed models", run: () => browse(engine) },
          { title: "Back to setup", run: open },
        ])
      },
      () =>
        menu("Ollama isn’t running on this PC", [
          {
            title: "Install or start Ollama",
            description: "ollama.com/download",
            run: () =>
              alert(
                "Local setup",
                "Install Ollama from https://ollama.com/download, start the app or run ollama serve, then type /local. Your current chat will stay here.",
              ),
          },
          { title: "Try again", run: localMenu },
          { title: "Back to setup", run: open },
        ]),
    )
  }
  const favorite = () => local.model.favorite().find((f) => localID(f.providerID))
  function quick() {
    const f = favorite()
    if (!f)
      return alert(
        "Favorite local model",
        "Favorite an installed Ollama model in /models. Then /quick selects the first local favorite for your current chat.",
      )
    if (!terminal.localServer || location.ref?.workspaceID)
      return alert("Local setup", "Open a terminal on the PC running Ollama.")
    select(f, f.modelID)
  }
  function open() {
    const current = local.model.current()
    const name = local.model.parsed().model
    menu("LarpCode Echo · " + (localID(current?.providerID) ? "Local · " : "") + name, [
      {
        title: "Continue with " + name,
        description: localID(current?.providerID)
          ? "Local"
          : current?.providerID === "larpcode"
            ? "Cloud · no account"
            : "Current model",
        run: () => dialog.clear(),
      },
      ...(favorite() ? [{ title: "Use " + favorite()!.modelID, description: "/quick", run: quick }] : []),
      { title: "Set up local models", description: "/local", run: localMenu },
      { title: "Choose a free cloud model", description: "/cloud", run: cloud },
      {
        title: "Voice and dictation",
        description: "F9",
        run: () => dispatch(process.platform === "win32" ? "voice.windows.menu" : "larpvoice.settings"),
      },
      { title: "Phone access", description: "/phone", run: () => dispatch("server.pair") },
      {
        title: "Email, calendar and tools",
        description: "/mcps",
        run: () =>
          menu("Connected tools", [
            { title: "Manage connections", description: "/mcps", run: () => dispatch("mcp.list") },
            {
              title: "Set up Gmail, Calendar or Drive",
              description: "Read only",
              run: () =>
                alert(
                  "Google Workspace",
                  "Open LarpCode Echo Connect from your apps menu. Set up the apps you want, then open /mcps to connect. Never paste account secrets into a chat.",
                ),
            },
          ]),
      },
    ])
  }
  let shown = false
  createEffect(() => {
    if (
      shown ||
      prefs.seen ||
      app.channel !== "community" ||
      args.prompt ||
      args.continue ||
      args.sessionID ||
      args.newSessionID ||
      args.model ||
      process.env.OPENCODE_STORY
    )
      return
    if (
      !ready() ||
      !local.model.ready ||
      !local.model.catalogReady ||
      !local.agent.current() ||
      client.connection.status() !== "connected"
    )
      return
    if (route.data.type !== "home" || dialog.stack.length || prompt.current?.current.text) return
    shown = true
    void save((d) => {
      d.seen = true
    }).catch(toast.error)
    untrack(open)
  })
  return { open, cloud, local: localMenu, quick }
}
