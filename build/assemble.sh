#!/usr/bin/env bash
# Standalone on the builder. No phone connection or flashing commands.
set -eo pipefail
kit=$(cd "$(dirname "$0")" && pwd)
case ${2:-} in
    ''|--vintf-only|--recovery-only) ;;
    *) echo 'Expected a source directory and optional --vintf-only or --recovery-only' >&2; exit 2 ;;
esac
mode=${2:-}
build_jobs=${BUILD_JOBS:-12}
if [[ ! $build_jobs =~ ^[1-9][0-9]*$ ]]; then
    echo 'BUILD_JOBS must be a positive integer.' >&2
    exit 2
fi
cd "${1:?Pass the synced source directory}"
[[ -f .repo/manifest.xml && -f build/envsetup.sh && -d device/realme/RMX2061 ]] || exit 2
if [[ ${TARGET_UNOFFICIAL_BUILD_ID:-} != BOOTDIAG ]] &&
   grep -q 'rmx2061-stage\|rmx-boot-events' system/core/rootdir/init.rc system/core/bootstat/bootstat-debug.rc device/realme/sm7125-common/rootdir/etc/vendor/init.target.rc; then
    echo 'Diagnostic init changes present; refusing to build an unmarked image.' >&2
    exit 2
fi
mkdir -p "$HOME/results"
if [[ ${USE_CCACHE:-} == 1 || ${USE_CCACHE:-} == true ]]; then
    CCACHE_EXEC=$(command -v ccache) || { echo 'ccache requested but not installed' >&2; exit 2; }
    export CCACHE_EXEC CC_WRAPPER="$CCACHE_EXEC" CXX_WRAPPER="$CCACHE_EXEC"
    export CCACHE_DIR="${CCACHE_DIR:-$HOME/.cache/ccache}" CCACHE_COMPILERCHECK=content
    mkdir -p "$CCACHE_DIR"
    "$CCACHE_EXEC" --show-stats > "$HOME/results/ccache-before.txt"
    trap '"$CCACHE_EXEC" --show-stats > "$HOME/results/ccache-after.txt" || true' EXIT
fi
for tree in RMX2061 sm7125-common; do
    path="device/realme/$tree"
    patches=("$kit/patches/$tree.patch")
    if [[ $tree == RMX2061 ]]; then
        patches+=("$kit/patches/RMX2061-cutout.patch")
    elif [[ $tree == sm7125-common ]]; then
        patches+=("$kit/patches/sm7125-vintf.patch" "$kit/patches/sm7125-recovery.patch" "$kit/patches/sm7125-lights.patch")
    fi
    for patch in "${patches[@]}"; do
        if ! git -C "$path" apply --reverse --check --quiet "$patch" 2>/dev/null; then
            git -C "$path" apply --check "$patch"
            git -C "$path" apply "$patch"
        fi
    done
    git -C "$path" diff --binary HEAD > "$HOME/results/$tree.patch"
done
source build/envsetup.sh
breakfast RMX2061 userdebug
[[ $TARGET_PRODUCT == lineage_RMX2061 && $TARGET_BUILD_VARIANT == userdebug ]] || exit 2
repo manifest -r -o "$HOME/results/manifest.xml"
repo status > "$HOME/results/source-status.txt"
echo "Build concurrency: $build_jobs jobs"
m -j"$build_jobs" nothing
out="$ANDROID_PRODUCT_OUT"
if [[ $mode == --recovery-only ]]; then
    m -j"$build_jobs" recoveryimage
    python3 "$kit/check-recovery.py" "$out/recovery.img"
    cp "$out/recovery.img" "$HOME/results/"
    (cd "$HOME/results" && sha256sum recovery.img manifest.xml *.patch > recovery.sha256)
    exit 0
fi
m -j"$build_jobs" check-vintf-all
vintf_log="$ANDROID_PRODUCT_OUT/obj/PACKAGING/check_vintf_all_intermediates/check_vintf_compatible.log"
cp "$vintf_log" "$HOME/results/"
if ! grep -q -- '--kernel ' "$vintf_log" || ! grep -q '<manifest .*target-level="7"' "$ANDROID_PRODUCT_OUT/vendor/etc/vintf/manifest.xml"; then
    echo 'Expected a level-7 device manifest and a VINTF check with kernel inputs.' >&2
    exit 1
fi
if [[ $mode == --vintf-only ]]; then exit 0; fi
m -j"$build_jobs" bacon recoveryimage
python3 "$kit/check-recovery.py" "$out/recovery.img"
version=$(get_build_var LINEAGE_VERSION)
[[ $version == 24.0-*-RMX2061 ]] || exit 1
if [[ ${TARGET_UNOFFICIAL_BUILD_ID:-} == BOOTDIAG ]]; then
    [[ $version == *-BOOTDIAG-RMX2061 ]] || exit 1
    grep -q 'rmx2061-stage wait-apex' "$out/system/etc/init/hw/init.rc"
    grep -q 'rmx2061-stage mounting-data' "$out/vendor/etc/init/hw/init.target.rc"
    grep -q 'service rmx-boot-events ' "$out/system/etc/init/bootstat-debug.rc"
    grep -Fxq 'on zygote-start && property:ro.build.type=userdebug && property:ro.product.system.device=RMX2061' "$out/system/etc/init/bootstat-debug.rc"
    grep -Fq 'rmx2061-core-state' "$out/system/etc/init/hw/init.rc"
    grep -Fxq 'ro.build.type=userdebug' "$out/system/build.prop"
    grep -Fxq 'ro.product.system.device=RMX2061' "$out/system/build.prop"
    grep -Fxq 'ro.adb.secure=1' "$out/system_ext/etc/build.prop"
    grep -Fxq 'ro.secure=1' "$out/system/build.prop"
    grep -aq 'rmx2061-events' "$out/system/bin/bootstat"
fi
cp "$out/lineage-$version.zip" "$out/recovery.img" "$HOME/results/"
cp "$out/vendor/etc/fstab.default" "$HOME/results/compiled-fstab.default"
cd "$HOME/results"
sha256sum *.zip recovery.img manifest.xml *.patch compiled-fstab.default > SHA256SUMS
