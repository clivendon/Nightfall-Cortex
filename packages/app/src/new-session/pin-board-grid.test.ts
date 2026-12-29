import { describe, expect, test } from "bun:test"
import {
  PIN_BOARD_COLS,
  PIN_BOARD_GRID,
  PIN_BOARD_LETTERS,
  PIN_BOARD_R_SLOT,
  PIN_BOARD_ROWS,
  PIN_BOARD_STARTER,
} from "./pin-board-grid"

describe("NIGHTFALL RELAY pin board grid", () => {
  test("is a 110x14 board with fourteen 6-column letter slots separated by 2-column gaps", () => {
    expect(PIN_BOARD_COLS).toBe(110)
    expect(PIN_BOARD_ROWS).toBe(14)
    expect(PIN_BOARD_GRID.length).toBe(PIN_BOARD_ROWS)
    expect(PIN_BOARD_GRID.every((row) => row.length === PIN_BOARD_COLS)).toBe(true)
    expect(PIN_BOARD_LETTERS.length).toBe(14)

    for (let row = 0; row < PIN_BOARD_ROWS; row++) {
      const line = PIN_BOARD_GRID[row]!
      if (row < 2 || row >= 12) expect(line).toMatch(/^\.+$/)
      else expect(line).toMatch(/^[123.]+$/)

      for (let index = 0; index < PIN_BOARD_LETTERS.length; index++) {
        const start = index * 8
        expect(start + 6).toBeLessThanOrEqual(PIN_BOARD_COLS)
        if (index < PIN_BOARD_LETTERS.length - 1) expect(line.slice(start + 6, start + 8)).toBe("..")
      }
    }
    expect(PIN_BOARD_GRID.slice(2, 12).some((row) => row.includes("2") || row.includes("3"))).toBe(true)
  })

  test("starts the radial wave from a pin inside the R slot", () => {
    expect(PIN_BOARD_STARTER).toEqual({ column: 76, row: 3 })
    expect(PIN_BOARD_STARTER.column).toBeGreaterThanOrEqual(PIN_BOARD_R_SLOT.start)
    expect(PIN_BOARD_STARTER.column).toBeLessThanOrEqual(PIN_BOARD_R_SLOT.end)
    expect(PIN_BOARD_R_SLOT).toEqual({ start: 72, end: 77 })
    expect(PIN_BOARD_GRID[PIN_BOARD_STARTER.row]![PIN_BOARD_STARTER.column]).toBe("3")
  })
})
