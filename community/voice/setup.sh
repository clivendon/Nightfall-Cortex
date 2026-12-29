#!/usr/bin/env bash
# The Nightfall Cortex terminal already includes F9. Install only the optional worker.
set -eu
umask 077
here="$(cd -- "$(dirname -- "$0")" && pwd -P)"
if ! command -v python3 >/dev/null 2>&1; then
    echo 'Linux Voice needs Python 3.12 or newer with venv and pip.' >&2
    exit 1
fi
case ${1-} in
    --help|-h) echo 'Run larpcode-community --setup-voice to choose a microphone and headphones. Add --check to verify an existing runtime.'; exit 0 ;;
    --check) mode=--check ;;
    '') mode=--setup ;;
    *) echo 'Use --help for options.' >&2; exit 2 ;;
esac
if [ "$#" -gt 1 ]; then echo 'Use --help for options.' >&2; exit 2; fi
exec python3 -IB "$here/scripts/install.py" "$mode"
