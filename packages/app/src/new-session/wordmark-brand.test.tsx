import { describe, expect, test } from "bun:test"
import { render } from "solid-js/web"
import { Logo, Mark, Splash } from "@opencode/ui/logo"
import { Wordmark } from "@opencode/ui/wordmark"
import { LETTERS, MARK } from "@opencode/ui/wordmark/letters"
import { LODGER_GEOMETRY } from "./wordmark"

function mount(element: () => ReturnType<typeof Wordmark>) {
  const host = document.createElement("div")
  document.body.append(host)
  const dispose = render(element, host)
  return {
    host,
    dispose: () => {
      dispose()
      host.remove()
    },
  }
}

describe("Nightfall Cortex wordmark geometry", () => {
  test("exports fourteen letters at the shared centres with Nightfall and Relay fills", () => {
    expect(MARK).toEqual({ width: 330, height: 42, letterWidth: 18, letterHeight: 30, gap: 6 })
    expect(LETTERS.map((letter) => letter.letter)).toEqual(["N", "I", "G", "H", "T", "F", "A", "L", "L", "R", "E", "L", "A", "Y"])
    expect(LETTERS.map((letter) => letter.cx)).toEqual([9, 33, 57, 81, 105, 129, 153, 177, 201, 225, 249, 273, 297, 321])
    expect(LETTERS.map((letter) => letter.fill)).toEqual([
      "var(--icon-base)",
      "var(--icon-base)",
      "var(--icon-base)",
      "var(--icon-base)",
      "var(--icon-base)",
      "var(--icon-base)",
      "var(--icon-base)",
      "var(--icon-base)",
      "var(--icon-base)",
      "var(--icon-strong-base)",
      "var(--icon-strong-base)",
      "var(--icon-strong-base)",
      "var(--icon-strong-base)",
      "var(--icon-strong-base)",
    ])
    expect(LETTERS.every((letter) => letter.weak.length > 0 && letter.stem.length > 0)).toBe(true)
  })

  test("static components render the fourteen-letter wordmark and the crescent mark", () => {
    const wordmark = mount(() => <Wordmark muted={false} fade={false} />)
    try {
      const paths = [...wordmark.host.querySelectorAll("path[data-letter]")]
      expect(paths.map((path) => path.getAttribute("data-letter"))).toEqual(
        LETTERS.map((letter) => letter.letter),
      )
      expect(wordmark.host.querySelectorAll("svg").length).toBe(1)
      expect(wordmark.host.innerHTML).toMatchSnapshot()
    } finally {
      wordmark.dispose()
    }

    const logo = mount(() => <Logo />)
    try {
      expect([...logo.host.querySelectorAll("g[data-letter]")].map((group) => group.getAttribute("data-letter"))).toEqual(
        LETTERS.map((letter) => letter.letter),
      )
      expect(logo.host.innerHTML).toMatchSnapshot()
    } finally {
      logo.dispose()
    }

    const mark = mount(() => <Mark />)
    try {
      expect(mark.host.querySelector("svg")?.getAttribute("viewBox")).toBe("0 0 100 100")
      expect(mark.host.querySelector('[data-slot="logo-mark-s"]')?.getAttribute("d")).toBe(
        "M51 15C29 13 11 33 17 56L33 47Q32 27 51 15Z M23 70C40 94 78 88 85 57Q65 75 42 58Z",
      )
      expect(mark.host.innerHTML).toMatchSnapshot()
    } finally {
      mark.dispose()
    }

    const splash = mount(() => <Splash />)
    try {
      expect(splash.host.querySelector("svg")?.getAttribute("viewBox")).toBe("0 0 100 100")
      expect(splash.host.querySelector('[data-slot="logo-splash-s"]')?.getAttribute("d")).toBe(
        "M51 15C29 13 11 33 17 56L33 47Q32 27 51 15Z M23 70C40 94 78 88 85 57Q65 75 42 58Z",
      )
      expect(splash.host.innerHTML).toMatchSnapshot()
    } finally {
      splash.dispose()
    }
  })

  test("the animated lodger starts in the R counter (index 9, centre 225) with its notch and grip geometry", () => {
    expect(LODGER_GEOMETRY.letterIndex).toBe(9)
    expect(LETTERS[LODGER_GEOMETRY.letterIndex]).toMatchObject({ letter: "R", cx: LODGER_GEOMETRY.hole.x })
    expect(LODGER_GEOMETRY.hole).toEqual({ x: 225, y: 15 })
    expect(LODGER_GEOMETRY.rest).toEqual({ x: 225, y: 21 })
    expect(LODGER_GEOMETRY.grip).toEqual({ x: 216, y: 8, w: 18, h: 14 })
    expect(LODGER_GEOMETRY.notch.x).toBe(227.6)
    expect(LODGER_GEOMETRY.notch.x + LODGER_GEOMETRY.notch.size).toBeLessThanOrEqual(
      LODGER_GEOMETRY.rest.x + 12,
    )
    expect(LODGER_GEOMETRY.notch.x).toBeGreaterThanOrEqual(LODGER_GEOMETRY.rest.x - 12)
  })
})
