#!/usr/bin/env bash
# Linux release build. Android SDK platform 35 + build-tools 35.0.0, JDK 21,
# Bash, Python 3, curl, openssl and flock. Run from any working directory.
# ANDROID_HOME/JAVA_HOME override the SDK/JDK. ECHO_ANDROID_STATE selects
# the private state root. Back up android-signing securely for app updates.
set +x
set -euo pipefail
umask 077
export LC_ALL=C.UTF-8 TZ=UTC
die() { printf 'Echo Android: %s\n' "$*" >&2; exit 1; }
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
state=$(realpath -m -- "${ECHO_ANDROID_STATE:-${XDG_STATE_HOME:-$HOME/.local/state}/larp-personal-lab}")
repo=$(realpath -m -- "$src/../..")
[[ "$state/" != "$repo/"* ]] || die "Set ECHO_ANDROID_STATE outside the checkout."
sdk=${ANDROID_HOME:-${ANDROID_SDK_ROOT:-"$state/android-sdk"}}
export JAVA_HOME=${JAVA_HOME:-"$sdk/jdk"}
tools="$sdk/build-tools/35.0.0"
platform="$sdk/platforms/android-35/android.jar"
if [[ ! -x "$JAVA_HOME/bin/javac" ]] && command -v javac >/dev/null; then
    JAVA_HOME=$(dirname "$(dirname "$(realpath "$(command -v javac)")")")
fi
export PATH="$JAVA_HOME/bin:$PATH"
for tool in "$JAVA_HOME/bin/"{javac,jar,keytool} "$tools/"{aapt2,d8,zipalign,apksigner}; do
    [[ -x "$tool" ]] || die "Missing $tool. Check ANDROID_HOME and JAVA_HOME."
done
[[ -r "$platform" ]] || die "Install Android SDK platform 35."
[[ -f "$src/AndroidManifest.xml" && -d "$src/res" && -d "$src/src" ]] || die "Missing manifest, res or src."
out="${NIGHTFALL_ANDROID_OUT:-$state/android-build}"
cache="$state/android-sdk/extras"
keys="$state/android-signing"
apk="$out/Nightfall-Cortex.apk"
mkdir -p -- "$out" "$cache"
for dir in "$out" "$cache"; do
    [[ "$(realpath "$dir")" == "$dir" && -O "$dir" ]] || die "Expected a private directory at $dir"
done
exec 9<"$out"
flock -x 9
work=$(mktemp -d "$out/.build.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work"/{gen,classes,dex,assets/licenses/zxing}
export TMPDIR="$work"
fetch() {
    local file="$cache/$1" hash=$2 url=$3
    if [[ ! -e "$file" ]]; then
        curl -fsSL --proto '=https' --proto-redir '=https' --connect-timeout 10 --max-time 90 --retry 2 "$url" -o "$work/download"
        [[ "$(sha256sum < "$work/download")" == "$hash  -" ]] || die "Bad checksum for $1"
        mv -T -- "$work/download" "$file"
    fi
    [[ -f "$file" && ! -L "$file" && "$(sha256sum < "$file")" == "$hash  -" ]] || die "Unverified dependency $1."
}
fetch core-3.5.3.jar 8d8064c1636fdaef7189dd9055c7d59950a8940a12f2293956446ec3c109fd82 \
    https://repo.maven.apache.org/maven2/com/google/zxing/core/3.5.3/core-3.5.3.jar
zxing=https://raw.githubusercontent.com/zxing/zxing/zxing-3.5.3
fetch LICENSE.txt 3f62881f0566227a24b12e5a754cc79f39aaa94883038e95c94812e1f50af42f "$zxing/LICENSE"
fetch NOTICE.txt 4db4b60aace29ec6c5c4f13ca9cac1930d3c0c54bcc67dceead0c10771120e66 "$zxing/NOTICE"
cp "$cache"/{LICENSE,NOTICE}.txt "$work/assets/licenses/zxing/"
core="$cache/core-3.5.3.jar"
cd "$src"
"$tools/aapt2" compile --dir res -o "$work/res.zip"
assets=()
if [[ -d assets ]]; then assets=(-A assets); fi
"$tools/aapt2" link -I "$platform" --manifest AndroidManifest.xml --min-sdk-version 26 --target-sdk-version 35 \
    --java "$work/gen" -A "$work/assets" "${assets[@]}" -o "$work/resources.apk" "$work/res.zip"
mapfile -d '' sources < <(find src "$work/gen" -type f -name '*.java' -print0 | sort -z)
[[ ${#sources[@]} -gt 0 ]] || die "No Java sources."
javac -encoding UTF-8 -source 8 -target 8 -Xlint:-options -proc:none -g:none -bootclasspath "$platform:$tools/core-lambda-stubs.jar" \
    -cp "$core" -d "$work/classes" "${sources[@]}"
jar cfM "$work/classes.jar" -C "$work/classes" .
"$tools/d8" --release --min-api 26 --lib "$platform" --output "$work/dex" "$work/classes.jar" "$core"
python3 -IB - "$work" <<'PY'
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import sys
work = Path(sys.argv[1])
with ZipFile(work / "resources.apk", "a") as archive:
    for dex in sorted((work / "dex").glob("classes*.dex")):
        archive.writestr(ZipInfo(dex.name), dex.read_bytes(), compress_type=ZIP_DEFLATED)
    required = {"classes.dex", "assets/licenses/zxing/LICENSE.txt", "assets/licenses/zxing/NOTICE.txt"}
    if not required.issubset(archive.namelist()):
        raise SystemExit("Missing bytecode or required third-party notices.")
PY
"$tools/zipalign" -P 16 4 "$work/resources.apk" "$work/aligned.apk"
badging=$("$tools/aapt2" dump badging "$work/aligned.apk")
for field in "package: name='app.larpcode.echo'" "minSdkVersion:'26'" "targetSdkVersion:'35'"; do
    [[ "$badging" == *"$field"* ]] || die "Unexpected manifest. Expected $field"
done
launcher=$(sed -n "s/^launchable-activity: name='\([^']*\)'.*/\1/p" <<< "$badging")
[[ -n "$launcher" && -f "$work/classes/${launcher//.//}.class" ]] || die "Missing compiled launcher activity."
if [[ ! -e "$keys" && ! -L "$keys" ]]; then
    [[ ! -e "$apk" && ! -e "$out/LarpCode-Echo.apk" ]] || die "Restore the original android-signing directory before updating this APK."
    mkdir "$work/keys"
    openssl rand -hex 32 > "$work/keys/release.pass"
    keytool -genkeypair -noprompt -keystore "$work/keys/release.p12" -storetype PKCS12 \
        -storepass:file "$work/keys/release.pass" -alias echo -keyalg RSA -keysize 3072 \
        -validity 12500 -dname 'CN=Nightfall Cortex'
    mv -T -- "$work/keys" "$keys"
fi
for item in "$keys" "$keys/release.p12" "$keys/release.pass"; do
    [[ -O "$item" && ! -L "$item" && "$(stat -c %a "$item")" =~ ^[67]00$ ]] || die "Check ownership and private signing permissions."
done
"$tools/apksigner" sign --ks "$keys/release.p12" --ks-key-alias echo \
    --ks-pass "file:$keys/release.pass" \
    --v4-signing-enabled false --out "$work/signed.apk" "$work/aligned.apk"
"$tools/apksigner" verify --verbose --min-sdk-version 26 "$work/signed.apk"
"$tools/zipalign" -c -P 16 4 "$work/signed.apk"
mv -T -- "$work/signed.apk" "$apk"
# Keep the release checksum beside the APK and portable across downloads.
(cd "$out" && sha256sum Nightfall-Cortex.apk > "$work/SHA256SUMS")
mv -T -- "$work/SHA256SUMS" "$out/SHA256SUMS"
cat "$out/SHA256SUMS"
