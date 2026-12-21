#!/usr/bin/env bash
# Standalone on the builder. No phone connection or flashing commands.
set -eo pipefail
kit=$(cd "$(dirname "$0")" && pwd)
cd "${1:?Pass the synced source directory}"
[[ -f .repo/manifest.xml && -f build/envsetup.sh && -d device/realme/RMX2061 ]] || exit 2
mkdir -p "$HOME/results"
for tree in RMX2061 sm7125-common; do
    patch="$kit/patches/$tree.patch"
    path="device/realme/$tree"
    if ! git -C "$path" apply --reverse --check --quiet "$patch" 2>/dev/null; then
        git -C "$path" apply --check "$patch"
        git -C "$path" apply "$patch"
    fi
    git -C "$path" diff --binary HEAD > "$HOME/results/$tree.patch"
done
source build/envsetup.sh
breakfast RMX2061 userdebug
[[ $TARGET_PRODUCT == lineage_RMX2061 && $TARGET_BUILD_VARIANT == userdebug ]] || exit 2
repo manifest -r -o "$HOME/results/manifest.xml"
repo status > "$HOME/results/source-status.txt"
m -j12 nothing
m -j12 bacon recoveryimage
out="$ANDROID_PRODUCT_OUT"
cp "$out"/lineage-*-RMX2061.zip "$out/recovery.img" "$HOME/results/"
cp "$out/vendor/etc/fstab.default" "$HOME/results/compiled-fstab.default"
cd "$HOME/results"
sha256sum *.zip recovery.img manifest.xml *.patch compiled-fstab.default > SHA256SUMS
