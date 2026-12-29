// Fourteen letters on the same three-pixel grid as the animated pin board.
export type WordmarkLetter = {
  readonly letter: string
  readonly cx: number
  readonly weak: string
  readonly stem: string
  readonly fill: string
}

export const MARK = { width: 330, height: 42, letterWidth: 18, letterHeight: 30, gap: 6 } as const

export const LETTERS: readonly WordmarkLetter[] = [
  {
    "letter": "N",
    "cx": 9,
    "weak": "M6 24h3v3h-3Z",
    "stem": "M0 6h6v6h-6ZM12 6h6v6h-6ZM0 12h6v6h-6ZM6 12h6v6h-6ZM12 12h6v6h-6ZM0 18h6v6h-6ZM6 18h6v6h-6ZM12 18h6v6h-6ZM0 24h6v6h-6ZM12 24h6v6h-6ZM0 30h6v6h-6ZM12 30h6v6h-6Z",
    "fill": "var(--icon-base)"
  },
  {
    "letter": "I",
    "cx": 33,
    "weak": "M24 12h3v3h-3Z",
    "stem": "M24 6h6v6h-6ZM30 6h6v6h-6ZM36 6h6v6h-6ZM30 12h6v6h-6ZM30 18h6v6h-6ZM30 24h6v6h-6ZM24 30h6v6h-6ZM30 30h6v6h-6ZM36 30h6v6h-6Z",
    "fill": "var(--icon-base)"
  },
  {
    "letter": "G",
    "cx": 57,
    "weak": "M54 12h3v3h-3Z",
    "stem": "M48 6h6v6h-6ZM54 6h6v6h-6ZM60 6h6v6h-6ZM48 12h6v6h-6ZM48 18h6v6h-6ZM60 18h6v6h-6ZM48 24h6v6h-6ZM60 24h6v6h-6ZM48 30h6v6h-6ZM54 30h6v6h-6ZM60 30h6v6h-6Z",
    "fill": "var(--icon-base)"
  },
  {
    "letter": "H",
    "cx": 81,
    "weak": "M78 24h3v3h-3Z",
    "stem": "M72 6h6v6h-6ZM84 6h6v6h-6ZM72 12h6v6h-6ZM84 12h6v6h-6ZM72 18h6v6h-6ZM78 18h6v6h-6ZM84 18h6v6h-6ZM72 24h6v6h-6ZM84 24h6v6h-6ZM72 30h6v6h-6ZM84 30h6v6h-6Z",
    "fill": "var(--icon-base)"
  },
  {
    "letter": "T",
    "cx": 105,
    "weak": "M96 12h3v3h-3Z",
    "stem": "M96 6h6v6h-6ZM102 6h6v6h-6ZM108 6h6v6h-6ZM102 12h6v6h-6ZM102 18h6v6h-6ZM102 24h6v6h-6ZM102 30h6v6h-6Z",
    "fill": "var(--icon-base)"
  },
  {
    "letter": "F",
    "cx": 129,
    "weak": "M126 12h3v3h-3Z",
    "stem": "M120 6h6v6h-6ZM126 6h6v6h-6ZM132 6h6v6h-6ZM120 12h6v6h-6ZM120 18h6v6h-6ZM126 18h6v6h-6ZM120 24h6v6h-6ZM120 30h6v6h-6Z",
    "fill": "var(--icon-base)"
  },
  {
    "letter": "A",
    "cx": 153,
    "weak": "M150 12h3v3h-3Z",
    "stem": "M144 6h6v6h-6ZM150 6h6v6h-6ZM156 6h6v6h-6ZM144 12h6v6h-6ZM156 12h6v6h-6ZM144 18h6v6h-6ZM150 18h6v6h-6ZM156 18h6v6h-6ZM144 24h6v6h-6ZM156 24h6v6h-6ZM144 30h6v6h-6ZM156 30h6v6h-6Z",
    "fill": "var(--icon-base)"
  },
  {
    "letter": "L",
    "cx": 177,
    "weak": "M174 27h3v3h-3Z",
    "stem": "M168 6h6v6h-6ZM168 12h6v6h-6ZM168 18h6v6h-6ZM168 24h6v6h-6ZM168 30h6v6h-6ZM174 30h6v6h-6ZM180 30h6v6h-6Z",
    "fill": "var(--icon-base)"
  },
  {
    "letter": "L",
    "cx": 201,
    "weak": "M198 27h3v3h-3Z",
    "stem": "M192 6h6v6h-6ZM192 12h6v6h-6ZM192 18h6v6h-6ZM192 24h6v6h-6ZM192 30h6v6h-6ZM198 30h6v6h-6ZM204 30h6v6h-6Z",
    "fill": "var(--icon-base)"
  },
  {
    "letter": "R",
    "cx": 225,
    "weak": "M222 12h3v3h-3Z",
    "stem": "M216 6h6v6h-6ZM222 6h6v6h-6ZM228 6h6v6h-6ZM216 12h6v6h-6ZM228 12h6v6h-6ZM216 18h6v6h-6ZM222 18h6v6h-6ZM228 18h6v6h-6ZM216 24h6v6h-6ZM222 24h6v6h-6ZM216 30h6v6h-6ZM228 30h6v6h-6Z",
    "fill": "var(--icon-strong-base)"
  },
  {
    "letter": "E",
    "cx": 249,
    "weak": "M246 12h3v3h-3Z",
    "stem": "M240 6h6v6h-6ZM246 6h6v6h-6ZM252 6h6v6h-6ZM240 12h6v6h-6ZM240 18h6v6h-6ZM246 18h6v6h-6ZM240 24h6v6h-6ZM240 30h6v6h-6ZM246 30h6v6h-6ZM252 30h6v6h-6Z",
    "fill": "var(--icon-strong-base)"
  },
  {
    "letter": "L",
    "cx": 273,
    "weak": "M270 27h3v3h-3Z",
    "stem": "M264 6h6v6h-6ZM264 12h6v6h-6ZM264 18h6v6h-6ZM264 24h6v6h-6ZM264 30h6v6h-6ZM270 30h6v6h-6ZM276 30h6v6h-6Z",
    "fill": "var(--icon-strong-base)"
  },
  {
    "letter": "A",
    "cx": 297,
    "weak": "M294 12h3v3h-3Z",
    "stem": "M288 6h6v6h-6ZM294 6h6v6h-6ZM300 6h6v6h-6ZM288 12h6v6h-6ZM300 12h6v6h-6ZM288 18h6v6h-6ZM294 18h6v6h-6ZM300 18h6v6h-6ZM288 24h6v6h-6ZM300 24h6v6h-6ZM288 30h6v6h-6ZM300 30h6v6h-6Z",
    "fill": "var(--icon-strong-base)"
  },
  {
    "letter": "Y",
    "cx": 321,
    "weak": "M312 18h3v3h-3Z",
    "stem": "M312 6h6v6h-6ZM324 6h6v6h-6ZM312 12h6v6h-6ZM324 12h6v6h-6ZM318 18h6v6h-6ZM318 24h6v6h-6ZM318 30h6v6h-6Z",
    "fill": "var(--icon-strong-base)"
  }
]
