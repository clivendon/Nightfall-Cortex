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

describe("Sable Relay wordmark geometry", () => {
  test("exports ten letters at the shared centres with Sable and Relay fills", () => {
    expect(MARK).toEqual({ width: 234, height: 42, letterWidth: 18, letterHeight: 30, gap: 6 })
    expect(LETTERS.map((letter) => letter.letter)).toEqual(["S", "A", "B", "L", "E", "R", "E", "L", "A", "Y"])
    expect(LETTERS.map((letter) => letter.cx)).toEqual([9, 33, 57, 81, 105, 129, 153, 177, 201, 225])
    expect(LETTERS.map((letter) => letter.fill)).toEqual([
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

  test("static components render the ten-letter wordmark and the block S mark", () => {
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
      expect(mark.host.querySelector("svg")?.getAttribute("viewBox")).toBe("0 0 16 20")
      expect(mark.host.querySelector('[data-slot="logo-mark-s"]')?.getAttribute("d")).toBe(
        "M0 0H16V4H4V8H16V20H0V16H12V12H0Z",
      )
      expect(mark.host.innerHTML).toMatchSnapshot()
    } finally {
      mark.dispose()
    }

    const splash = mount(() => <Splash />)
    try {
      expect(splash.host.querySelector("svg")?.getAttribute("viewBox")).toBe("0 0 80 100")
      expect(splash.host.querySelector('[data-slot="logo-splash-s"]')?.getAttribute("d")).toBe(
        "M0 0H80V20H20V40H80V100H0V80H60V60H0Z",
      )
      expect(splash.host.innerHTML).toMatchSnapshot()
    } finally {
      splash.dispose()
    }
  })

  test("the animated lodger starts in the R counter (index 5, centre 129) with its notch and grip geometry", () => {
    expect(LODGER_GEOMETRY.letterIndex).toBe(5)
    expect(LETTERS[LODGER_GEOMETRY.letterIndex]).toMatchObject({ letter: "R", cx: LODGER_GEOMETRY.hole.x })
    expect(LODGER_GEOMETRY.hole).toEqual({ x: 129, y: 15 })
    expect(LODGER_GEOMETRY.rest).toEqual({ x: 129, y: 21 })
    expect(LODGER_GEOMETRY.grip).toEqual({ x: 120, y: 8, w: 18, h: 14 })
    expect(LODGER_GEOMETRY.notch.x).toBe(131.6)
    expect(LODGER_GEOMETRY.notch.x + LODGER_GEOMETRY.notch.size).toBeLessThanOrEqual(
      LODGER_GEOMETRY.rest.x + 12,
    )
    expect(LODGER_GEOMETRY.notch.x).toBeGreaterThanOrEqual(LODGER_GEOMETRY.rest.x - 12)
  })
})
