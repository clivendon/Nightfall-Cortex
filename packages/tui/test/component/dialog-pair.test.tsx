/** @jsxImportSource @opentui/solid */
import { renderUnicodeCompact } from "@opencode/util/qr"
import { testRender } from "@opentui/solid"
import { expect, test } from "bun:test"
import { onMount } from "solid-js"
import { DialogPair } from "../../src/component/dialog-pair"
import { ConfigProvider } from "../../src/config"
import { ClientProvider } from "../../src/context/client"
import { Keymap } from "../../src/context/keymap"
import { ThemeProvider } from "../../src/context/theme"
import { DialogProvider, useDialog } from "../../src/ui/dialog"
import { ToastProvider } from "../../src/ui/toast"
import { emptyThemeSource, tmpdir } from "../fixture/fixture"
import { createApi, createEventStream, createFetch, json } from "../fixture/tui-client"
import { TestTuiContexts } from "../fixture/tui-environment"
import { createTuiResolvedConfig } from "../fixture/tui-runtime"

function OpenDialog() {
  const dialog = useDialog()
  onMount(() => dialog.replace(() => <DialogPair />))
  return null
}

const tunnel = "https://1111222233334444.tunnel.example.test"
const code = "sample_code_1234567890"
for (const remote of [true, false]) {
  test(remote ? "phone QR uses the browser URL" : "loopback only shows setup instructions", async () => {
    await using temporary = await tmpdir()
    const urls = ["http://127.0.0.1:4096", ...(remote ? [tunnel] : [])]
    const api = createApi(
      createFetch((url) => {
        if (url.pathname === "/api/info") return json({ urls })
        if (url.pathname === "/api/pair") return json({ code, expires_in: 300 })
        return undefined
      }, createEventStream()).fetch,
    )
    const app = await testRender(
      () => (
        <TestTuiContexts directory={temporary.path} paths={{ state: temporary.path }}>
          <ConfigProvider config={createTuiResolvedConfig()}>
            <ClientProvider api={api}>
              <ThemeProvider mode="dark" source={emptyThemeSource}>
                <Keymap.Provider>
                  <ToastProvider>
                    <DialogProvider>
                      <OpenDialog />
                    </DialogProvider>
                  </ToastProvider>
                </Keymap.Provider>
              </ThemeProvider>
            </ClientProvider>
          </ConfigProvider>
        </TestTuiContexts>
      ),
      { width: 102, height: 38, kittyKeyboard: true },
    )
    try {
      app.renderer.start()
      await app.waitForFrame((frame) => frame.includes("5 minutes"))
      const frame = app.captureCharFrame()
      expect(frame).not.toContain("0.0.0.0")
      if (!remote) {
        expect(frame).toContain("pair --remote")
        expect(frame).not.toContain("████")
        return
      }
      expect(frame).not.toContain("pair --remote")
      const qr = renderUnicodeCompact(`${tunnel}/auth/connect/${code}`, { border: 2 })
      for (const row of qr.split("\n")) expect(frame).toContain(row)
      app.resize(64, 20)
      await app.waitForFrame((frame) => frame.includes("Enlarge this terminal"))
      expect(app.captureCharFrame()).not.toContain("████")
      app.resize(80, 30)
      await app.waitForFrame((frame) => frame.includes("████"))
      const narrow = app.captureCharFrame()
      for (const row of qr.split("\n")) expect(narrow).toContain(row)
    } finally {
      app.renderer.destroy()
    }
  })
}
