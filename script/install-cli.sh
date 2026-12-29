#!/bin/sh
# For locally built binaries only. Preserve the original executable path for existing users.
set -eu
install_dir="${LARPCODE_INSTALL_DIR:-$HOME/.local/bin}"
executable="$install_dir/larpcode"
version=""
binary=""
uninstall=0

usage() {
  cat <<'EOF'
Usage: install-cli.sh [--version <x.y.z>] [--binary <path>] [--uninstall]

  --version <x.y.z>  Use the Nightfall download page for packaged releases.
  --binary <path>    Install a locally built CLI binary.
  --uninstall        Remove the CLI installed by this script.
  -h, --help         Show this help.

Environment:
  LARPCODE_INSTALL_DIR  Install directory (default: ~/.local/bin).
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --version)
      [ $# -ge 2 ] || { echo "--version needs a value" >&2; exit 2; }
      version="${2#v}"
      shift 2
      ;;
    --binary)
      [ $# -ge 2 ] || { echo "--binary needs a path" >&2; exit 2; }
      binary="$2"
      shift 2
      ;;
    --uninstall)
      uninstall=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [ "$uninstall" -eq 1 ]; then
  if [ -e "$executable" ]; then
    rm -f "$executable"
    echo "Nightfall CLI removed from $executable."
  else
    echo "No Nightfall CLI found at $executable."
  fi
  echo "Sessions and settings were kept. Remove ~/.local/share/opencode and ~/.config/opencode to delete them too."
  exit 0
fi

if [ -z "$binary" ] || [ -n "$version" ]; then
  echo 'Download Nightfall Relay at https://github.com/clivendon/Nightfall-Relay#start-here' >&2
  exit 2
fi
case "$(uname -s)" in
  Linux) ;;
  *)
    echo "This installer is for Linux. On Windows use install-cli.ps1 instead." >&2
    exit 1
    ;;
esac

case "$(uname -m)" in
  x86_64|amd64) platform="linux-x64" ;;
  aarch64|arm64) platform="linux-arm64" ;;
  *)
    echo "Unsupported Linux architecture: $(uname -m). Nightfall CLI supports x86_64 and aarch64." >&2
    exit 1
    ;;
esac

# The published binary is a glibc build. On musl systems (Alpine) it will not
# start, so say so up front instead of installing a broken command.
if [ -e /etc/alpine-release ] || ldd --version 2>&1 | grep -qi musl; then
  echo "This build needs glibc; musl-based systems are not supported yet." >&2
  exit 1
fi
# Stage next to the target and rename into place at the end. The compiled
# CLI is large, so avoid extra copies through a possibly small tmpfs /tmp.
# Renaming over a running executable is fine on Linux.
mkdir -p "$install_dir"
staged="$install_dir/.larpcode.new.$$"
trap 'rm -f "$staged"' EXIT INT TERM

installed_version=""
if [ -n "$binary" ]; then
  [ -f "$binary" ] || { echo "The local build was not found at $binary." >&2; exit 1; }
  echo "Installing Nightfall CLI from a local build..."
  cp "$binary" "$staged"
  chmod 755 "$staged"
  installed_version="$("$staged" --version 2>/dev/null | head -n 1)" || true
  [ -n "$installed_version" ] || {
    echo "The local build did not run. Rebuild it with 'bun run --cwd packages/cli build --single' and try again." >&2
    exit 1
  }
fi
mv -f "$staged" "$executable"

echo ""
  echo "$installed_version (local build) installed."
echo "  $executable"
echo ""

case ":$PATH:" in
  *":$install_dir:"*) ;;
  *)
    echo "$install_dir is not on your PATH yet. Add it, for example:"
    echo "  echo 'export PATH=\"$install_dir:\$PATH\"' >> ~/.profile"
    echo "Then open a new terminal."
    echo ""
    ;;
esac

echo "Run:"
echo "  larpcode --help"
echo ""
