import { TextAttributes } from "@opentui/core"
import { useTerminalDimensions } from "@opentui/solid"
import { createMemo, createResource, createSignal, For, Show } from "solid-js"
import { communityCommand, pairingLinks } from "@opencode/util/pairing"
import { renderUnicodeCompact } from "@opencode/util/qr"
import { useClient } from "../context/client"
import { useTheme } from "../context/theme"
import { DialogHeader, DialogLayout, useDialog } from "../ui/dialog"
import { Link } from "../ui/link"
import { errorMessage } from "../util/error"

export function DialogPair() {
  const client = useClient()
  const dialog = useDialog()
  const dimensions = useTerminalDimensions()
  const theme = useTheme().surface("dialog")
  const [loadError, setLoadError] = createSignal<unknown>()
  const windows = process.platform === "win32"
  const command = communityCommand(windows)

  dialog.setSize("large")
  dialog.setCentered(true)

  const [info] = createResource(() =>
    Promise.all([client.api.server.info(), client.api.server.pair()])
      .then(([server, pairing]) => ({
        ...pairingLinks(server.urls, pairing.code),
        minutes: Math.round(pairing.expires_in / 60),
      }))
      .catch((error) => {
        setLoadError(error)
        return undefined
      }),
  )
  const qr = createMemo(() => {
    const phone = info()?.phone
    if (!phone) return
    const text = renderUnicodeCompact(phone, { border: 2 })
    const rows = text.split("\n")
    return { text, width: rows[0].length, height: rows.length }
  })
  const horizontal = createMemo(() => dimensions().width >= 90 && (qr()?.width ?? 0) <= 48)
  const fits = createMemo(() => {
    const code = qr()
    return code && code.width <= Math.min(dimensions().width - 8, 82) && code.height <= dimensions().height - 5
  })
  const content = () => {
    const value = info()
    if (!value) return
    return (
      <box flexDirection={horizontal() ? "row" : "column"} alignItems={horizontal() ? "flex-start" : "center"} gap={2}>
        <Show when={fits() && qr()}>
          {(code) => (
            <box alignItems="center" flexShrink={0}>
              <text fg="#ffffff" bg="#000000" wrapMode="none">
                {code().text}
              </text>
            </box>
          )}
        </Show>
        <box width={horizontal() && fits() ? 32 : "100%"} flexShrink={0} gap={1}>
          <Show
            when={value.phone}
            fallback={
              <box gap={1}>
                <text fg={theme.text.base} wrapMode="word">
                  To pair a phone, finish any active task first. Enabling the HTTPS tunnel restarts the service.
                </text>
                <text fg={theme.text.muted} wrapMode="word">
                  {windows
                    ? "Open PowerShell in the folder containing larpcode-community.exe and run"
                    : "Open another terminal on this computer and run"}
                </text>
                <text fg={theme.text.base} wrapMode="word">
                  {command} pair --remote
                </text>
                <text fg={theme.text.muted} wrapMode="word">
                  Review the prompt. On Android, open Nightfall Cortex and tap Scan pairing QR.
                </text>
              </box>
            }
          >
            <text fg={theme.text.base} wrapMode="word">
              {fits()
                ? "Open Nightfall Cortex on Android and tap Scan pairing QR. For browser access instead, use your camera."
                : "Enlarge this terminal to see the full QR code."}
            </text>
          </Show>
          <text fg={theme.text.muted} wrapMode="word">
            Keep links private. One device can pair within {value.minutes} minutes.
          </text>
          <Show when={value.local}>
            {(url) => (
              <Link href={url()} fg={theme.text.base}>
                {url()}
              </Link>
            )}
          </Show>
          <For each={value.links}>
            {(url) => (
              <Link href={url} fg={theme.text.base}>
                {url}
              </Link>
            )}
          </For>
          <Show when={value.phone}>
            <text fg={theme.text.muted} wrapMode="word">
              Turn off the tunnel from a terminal with
            </text>
            <text fg={theme.text.base} wrapMode="word">
              {command} service unset remote
            </text>
          </Show>
        </box>
      </box>
    )
  }

  return (
    <DialogLayout header={<DialogHeader title="Pair a phone or browser" />}>
      <Show
        when={loadError()}
        fallback={
          <Show when={info()} fallback={<text fg={theme.text.muted}>Loading server information…</text>}>
            <Show
              when={dimensions().height >= (horizontal() ? 36 : 55)}
              fallback={
                <scrollbox
                  height={Math.max(8, dimensions().height - 5)}
                  scrollbarOptions={{ visible: false }}
                >
                  {content()}
                </scrollbox>
              }
            >
              {content()}
            </Show>
          </Show>
        }
      >
        {(error) => (
          <box>
            <text fg={theme.text.feedback.error.base} attributes={TextAttributes.BOLD}>
              Could not load server information
            </text>
            <text fg={theme.text.muted}>{errorMessage(error())}</text>
            <text fg={theme.text.muted}>Close and reopen Pair to try again.</text>
          </box>
        )}
      </Show>
    </DialogLayout>
  )
}
