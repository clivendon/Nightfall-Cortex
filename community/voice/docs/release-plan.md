# Voice release checks

Run the offline tests in [development](development.md) before [packaging](../../BUILD.md). Review the archive against the file allowlist. No saved profiles, credentials, personal settings or downloaded models belong in a release.

## Live checks

- On Linux, select a physical input and headphone output. Test start and pause, enrollment, practice and recovery after a disconnected device.
- Check that a linked chat names the right provider, a changed chat cancels a pending draft and a stale approval number cannot be used.
- Test background audio with and without cleanup. Use both a second speaker and a silent microphone. Never save real test recordings in the checkout.
- On Windows, verify an installed speech language, microphone tests, F9 menu, dictation, edited drafts, Escape, spoken replies and the keyboard-only fallback.
- Confirm the release preserves any existing stock installation. Record untested hardware separately from passing simulations.
