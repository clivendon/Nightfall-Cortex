#!/usr/bin/env bash
# Desktop JDK with Android SDK 35. No emulator, credentials or network.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
src="$here/../../src/app/larpcode/echo"
sdk="${ANDROID_HOME:-${ANDROID_SDK_ROOT:?Set ANDROID_HOME or ANDROID_SDK_ROOT}}"
platform="$sdk/platforms/android-35/android.jar"
if [[ -n "${JAVA_HOME:-}" ]]; then export PATH="$JAVA_HOME/bin:$PATH"; fi
classes=$(mktemp -d)
trap 'rm -rf -- "$classes"' EXIT
# Compile production code first against the real platform stubs.
javac -encoding UTF-8 -proc:none -cp "$platform" -d "$classes" "$src"/{Desktop,SpokenAudio,SpeedSeries,EchoClient}.java
javac -encoding UTF-8 -proc:none -cp "$classes:$platform" -d "$classes" \
  "$here"/ChildApprovalTest.java "$here"/../SpeedSeriesTest.java "$here"/android/content/*.java "$here"/org/json/*.java
java -ea -cp "$classes:$platform" app.larpcode.echo.ChildApprovalTest
java -ea -cp "$classes:$platform" app.larpcode.echo.SpeedSeriesTest
