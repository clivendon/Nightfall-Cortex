import { For, type ComponentProps } from "solid-js"
import { LETTERS } from "../typography/wordmark/letters"

// Nightfall Relay uses the same glyphs in static and animated views.
export const Mark = (props: { class?: string }) => {
  return (
    <svg
      data-component="logo-mark"
      classList={{ [props.class ?? ""]: !!props.class }}
      viewBox="0 0 100 100"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
    >
      <path data-slot="logo-mark-s" d="M51 15C29 13 11 33 17 56L33 47Q32 27 51 15Z M23 70C40 94 78 88 85 57Q65 75 42 58Z" fill="#ac92ff" /><path d="M9 76L60 38Q66 34 70 17Q71 31 85 32Q68 36 66 51Q64 42 58 46Z" fill="#46daef" />
    </svg>
  )
}

export const Splash = (props: Pick<ComponentProps<"svg">, "ref" | "class">) => {
  return (
    <svg
      ref={props.ref}
      data-component="logo-splash"
      classList={{ [props.class ?? ""]: !!props.class }}
      viewBox="0 0 100 100"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
    >
      <path data-slot="logo-splash-s" d="M51 15C29 13 11 33 17 56L33 47Q32 27 51 15Z M23 70C40 94 78 88 85 57Q65 75 42 58Z" fill="#ac92ff" /><path d="M9 76L60 38Q66 34 70 17Q71 31 85 32Q68 36 66 51Q64 42 58 46Z" fill="#46daef" />
    </svg>
  )
}

export const Logo = (props: { class?: string }) => {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 330 42"
      fill="none"
      classList={{ [props.class ?? ""]: !!props.class }}
    >
      <For each={LETTERS}>
        {(letter) => (
          <g data-letter={letter.letter}>
            <path d={letter.weak} fill="var(--icon-weak-base)" />
            <path d={letter.stem} fill={letter.fill} />
          </g>
        )}
      </For>
    </svg>
  )
}
