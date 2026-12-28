# Build LarpCode Community

Build from a clean checkout on Linux using Bash, Python 3.10 or newer, and the
Bun version pinned in the root `package.json`. Use a clean build account and
review the code and dependencies before distributing binaries. Initial
dependency installation and cross-compilation may need network access.
The release targets x64 Windows and x64 Linux with glibc.

## Compile both terminals

From the repository root, run the following in one shell. The build script
**deletes its output directory** before each target, so each target gets its
own fresh directory. Install native dependencies for both platforms before
using `--skip-install`.

```bash
set -eu
work=$(mktemp -d)
bun install --filter '@opencode/cli' --filter '@opencode/tui' --filter '@opencode/script' \
  --filter '@larpcode/community-voice' --filter './packages/app' \
  --os='*' --cpu=x64 --ignore-scripts --frozen-lockfile
for os in linux windows; do
  (
    cd packages/cli
    OPENCODE_CHANNEL=community OPENCODE_VERSION=1.1.1 LARPCODE_RELEASE=1 \
      OPENCODE_TARGET="$os-x64-baseline" \
      bun run script/build.ts --skip-install --outdir="$work/$os"
  )
done
linux="$work/linux/cli-linux-x64-baseline/bin/opencode"
windows="$work/windows/cli-windows-x64-baseline/bin/opencode.exe"
```

The terminal builds include the web UI for phone access. Windows voice controls and the speed display are
compiled into the terminal. Linux includes the optional voice setup sources
and asset notices. The setup step obtains its own audio dependencies.
Project checkpoint sources ship under `app/community/projects` on both
platforms. Both archives include the optional Google Workspace helper under
`app/community/integrations`. It ships without credentials or active services.
See [projects](projects/README.md) and [Google setup](integrations/README.md)
for opt-in configuration. Run `python3 -IB community/integrations/test_google.py`
to check the helper without an account.

## Package and verify

If you already built the executables, set `linux`, `windows` and `work` to
your paths. Use a fresh output directory on a filesystem supporting hard links.

```bash
python3 community/package.py --linux "$linux" --windows "$windows" --out "$work/release"
(
  cd "$work/release"
  sha256sum -c SHA256SUMS
  tar -tzf LarpCode-Community-Linux-x64.tar.gz
  python3 -m zipfile -t LarpCode-Community-Windows-x64.zip
)
```

The script packages the exact two executable files you supply. Check their
origin and architecture separately. It includes a fixed allowlist of source
files, with no directory scans. Update that list when adding runtime files.
Each archive has a top-level README, installer, and `SHA256SUMS.txt` for every
file in `app/`. The outer `SHA256SUMS` covers the archives. Publish those three
outputs together and provide checksums through a trusted channel.

Before release, extract each archive into its own empty folder and check its
inner manifest. Use disposable accounts on both target systems to test setup,
launch, F9, upgrades, and uninstall. Confirm user settings survive removal.
Review the [Linux installer](install/linux/README.md) and [Windows installer](install/windows/README.md)
for their individual test commands. Packaging alone never runs an executable,
installs software, starts a microphone or uploads a release.

## Exercise the compiled release

On Linux with Bubblewrap and Python, run the following from the checkout root.
The tests create isolated temporary homes and loopback-only test services. They
do not open a live internet tunnel, send mail or access the microphone.

```bash
export LARPCODE_TEST_BINARY="$linux"
python3 -IB community/test_phone.py
python3 -IB community/test_handoff.py
python3 -IB community/voice/tests/test_binary_link.py
python3 -IB community/install/linux/test_install.py
python3 -IB community/test_bench_local.py
```

For a public artifact, use a clean build environment with a neutral checkout
path, for example `/src`. Bun may embed compilation paths in the executable.
Check for personal paths and credentials, compare archive manifests and test
the installers in disposable accounts. Keep the Android, Windows and Linux
hardware test results separate from automated test results.
