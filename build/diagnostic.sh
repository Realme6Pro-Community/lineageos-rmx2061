#!/usr/bin/env bash
# Temporary RMX2061 userdebug instrumentation. Run on a synced, idle tree.
set -eo pipefail
kit=$(cd "$(dirname "$0")" && pwd)
cd "${1:?Pass the synced source directory}"
src=$PWD
common=device/realme/sm7125-common
[[ -f .repo/manifest.xml && -d $common && -d system/core ]] || exit 2
mkdir -p "$HOME/results"

# Apply only these two changes and undo only our own hunks. Keep ordinary
# device patches (applied by assemble.sh) in the incremental workspace.
core_patch="$kit/diagnostics/core.patch"
device_patch="$kit/diagnostics/device.patch"
git -C system/core apply --check "$core_patch"
git -C "$common" apply --check "$device_patch"
git -C system/core apply "$core_patch"
trap 'git -C system/core apply -R "$core_patch"' EXIT
git -C "$common" apply "$device_patch"
trap 'git -C "$common" apply -R "$device_patch"; git -C system/core apply -R "$core_patch"' EXIT
cp "$core_patch" "$HOME/results/bootdiag-core.patch"
cp "$device_patch" "$HOME/results/bootdiag-device.patch"
TARGET_UNOFFICIAL_BUILD_ID=BOOTDIAG bash "$kit/assemble.sh" "$src"
