// Ten letters on the same three-pixel grid as the animated pin board.
export type WordmarkLetter = {
  readonly letter: string
  readonly cx: number
  readonly weak: string
  readonly stem: string
  readonly fill: string
}

export const MARK = { width: 234, height: 42, letterWidth: 18, letterHeight: 30, gap: 6 } as const

export const LETTERS: readonly WordmarkLetter[] = [
  {
    letter: "S",
    cx: 9,
    weak: "M6 27H12V30H6Z",
    stem: "M0 6H18V12H0ZM0 12H6V18H0ZM0 18H18V24H0ZM12 24H18V30H12ZM0 30H18V36H0Z",
    fill: "var(--icon-base)",
  },
  {
    letter: "A",
    cx: 33,
    weak: "M30 15H36V18H30Z",
    stem: "M24 6H42V12H24ZM24 12H30V18H24ZM36 12H42V18H36ZM24 18H42V24H24ZM24 24H30V30H24ZM36 24H42V30H36ZM24 30H30V36H24ZM36 30H42V36H36Z",
    fill: "var(--icon-base)",
  },
  {
    letter: "B",
    cx: 57,
    weak: "M54 15H60V18H54Z",
    stem: "M48 6H63V12H48ZM48 12H54V18H48ZM60 12H66V18H60ZM48 18H63V24H48ZM48 24H54V30H48ZM60 24H66V30H60ZM48 30H63V36H48Z",
    fill: "var(--icon-base)",
  },
  {
    letter: "L",
    cx: 81,
    weak: "M78 27H84V30H78Z",
    stem: "M72 6H78V12H72ZM72 12H78V18H72ZM72 18H78V24H72ZM72 24H78V30H72ZM72 30H90V36H72Z",
    fill: "var(--icon-base)",
  },
  {
    letter: "E",
    cx: 105,
    weak: "M102 15H108V18H102Z",
    stem: "M96 6H114V12H96ZM96 12H102V18H96ZM96 18H111V24H96ZM96 24H102V30H96ZM96 30H114V36H96Z",
    fill: "var(--icon-base)",
  },
  {
    letter: "R",
    cx: 129,
    weak: "M126 15H132V18H126Z",
    stem: "M120 6H138V12H120ZM120 12H126V18H120ZM132 12H138V18H132ZM120 18H138V24H120ZM120 24H132V30H120ZM120 30H126V36H120ZM132 30H138V36H132Z",
    fill: "var(--icon-strong-base)",
  },
  {
    letter: "E",
    cx: 153,
    weak: "M150 15H156V18H150Z",
    stem: "M144 6H162V12H144ZM144 12H150V18H144ZM144 18H159V24H144ZM144 24H150V30H144ZM144 30H162V36H144Z",
    fill: "var(--icon-strong-base)",
  },
  {
    letter: "L",
    cx: 177,
    weak: "M174 27H180V30H174Z",
    stem: "M168 6H174V12H168ZM168 12H174V18H168ZM168 18H174V24H168ZM168 24H174V30H168ZM168 30H186V36H168Z",
    fill: "var(--icon-strong-base)",
  },
  {
    letter: "A",
    cx: 201,
    weak: "M198 15H204V18H198Z",
    stem: "M192 6H210V12H192ZM192 12H198V18H192ZM204 12H210V18H204ZM192 18H210V24H192ZM192 24H198V30H192ZM204 24H210V30H204ZM192 30H198V36H192ZM204 30H210V36H204Z",
    fill: "var(--icon-strong-base)",
  },
  {
    letter: "Y",
    cx: 225,
    weak: "M222 15H228V18H222Z",
    stem: "M216 6H222V12H216ZM228 6H234V12H228ZM216 12H222V18H216ZM228 12H234V18H228ZM219 18H231V24H219ZM222 24H228V30H222ZM222 30H228V36H222Z",
    fill: "var(--icon-strong-base)",
  },
]
