import { For, type ComponentProps } from "solid-js"
import { LETTERS } from "../typography/wordmark/letters"

// Sable Relay uses the same glyphs in static and animated views.
export const Mark = (props: { class?: string }) => {
  return (
    <svg
      data-component="logo-mark"
      classList={{ [props.class ?? ""]: !!props.class }}
      viewBox="0 0 16 20"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
    >
      <path data-slot="logo-mark-s" d="M0 0H16V4H4V8H16V20H0V16H12V12H0Z" fill="var(--icon-strong-base)" />
    </svg>
  )
}

export const Splash = (props: Pick<ComponentProps<"svg">, "ref" | "class">) => {
  return (
    <svg
      ref={props.ref}
      data-component="logo-splash"
      classList={{ [props.class ?? ""]: !!props.class }}
      viewBox="0 0 80 100"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
    >
      <path data-slot="logo-splash-s" d="M0 0H80V20H20V40H80V100H0V80H60V60H0Z" fill="var(--icon-strong-base)" />
    </svg>
  )
}

export const Logo = (props: { class?: string }) => {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 234 42"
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
