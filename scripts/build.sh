#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# No device access. Run from a fresh shell on a dedicated Linux builder.
set -eo pipefail
scripts=$(cd "$(dirname "$0")" && pwd)
src=${1:?Usage: build.sh /absolute/source/path [--vintf-only|--recovery-only|--diagnostics|--signing-inputs]}
mode=${2:-}
case $mode in
    ''|--vintf-only|--recovery-only|--diagnostics|--signing-inputs) ;;
    *) echo 'Unknown build mode' >&2; exit 2 ;;
esac
jobs=${BUILD_JOBS:-12}
[[ $# -le 2 && $jobs =~ ^[1-9][0-9]*$ && $src == /* && $src != *' '* && $EUID != 0 && $(uname -sm) == 'Linux x86_64' ]] || {
    echo 'Check arguments, BUILD_JOBS and Linux host requirements.' >&2; exit 2
}
dest=${RESULTS_DIR:-$HOME/results}
[[ $dest == /* && -z ${WITH_ADB_INSECURE:-} ]] || {
    echo 'Use an absolute RESULTS_DIR and leave WITH_ADB_INSECURE unset.' >&2; exit 2
}
cd "$src"
[[ -f .repo/manifest.xml && -f build/envsetup.sh ]] || { echo 'Missing Android checkout' >&2; exit 2; }
# Android's sourced completion scripts reuse the shell variable `src`.
rmx_source_root=$(pwd -P)
readonly rmx_source_root
unset RMX2061_SIGNING_INPUTS
if [[ $mode == --signing-inputs ]]; then
    kit_status=$(git -C "$scripts" status --porcelain)
    [[ -z $kit_status ]] || {
        echo 'Export requires a clean build kit revision.' >&2; exit 2
    }
    python3 "$scripts/../tests/check_baseline.py" "$rmx_source_root"
    export RMX2061_SIGNING_INPUTS=true
fi
mkdir -p "$dest"
run_dir=$(mktemp -d "$dest/RMX2061-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")
echo "Build results: $run_dir"
repo manifest -r -o "$run_dir/manifest.xml"
python3 "$scripts/manifest.py" --resolved "$run_dir/manifest.xml"
git -C "$scripts" rev-parse HEAD > "$run_dir/build-kit-revision.txt"
unset TARGET_UNOFFICIAL_BUILD_ID
if [[ ${USE_CCACHE:-} == 1 || ${USE_CCACHE:-} == true ]]; then
    CCACHE_EXEC=$(command -v ccache) || { echo 'Install ccache first.' >&2; exit 2; }
    export CCACHE_EXEC CC_WRAPPER="$CCACHE_EXEC" CXX_WRAPPER="$CCACHE_EXEC"
    export CCACHE_DIR="${CCACHE_DIR:-$HOME/.cache/ccache}" CCACHE_COMPILERCHECK=content
    mkdir -p "$CCACHE_DIR"
    "$CCACHE_EXEC" --show-stats > "$run_dir/ccache-before.txt"
fi
diagnostic=false
cleanup() {
    if [[ -n ${CCACHE_EXEC:-} ]]; then
        "$CCACHE_EXEC" --show-stats > "$run_dir/ccache-after.txt" || true
    fi
    if [[ $diagnostic == true ]]; then
        python3 "$scripts/patches.py" revert "$rmx_source_root" --diagnostics || exit 1
    fi
}
trap cleanup EXIT
python3 "$scripts/patches.py" apply "$rmx_source_root"
if [[ $mode == --diagnostics ]]; then
    python3 "$scripts/patches.py" apply "$rmx_source_root" --diagnostics
    diagnostic=true
    export TARGET_UNOFFICIAL_BUILD_ID=BOOTDIAG
fi
source build/envsetup.sh
breakfast RMX2061 userdebug
[[ $TARGET_PRODUCT == lineage_RMX2061 && $TARGET_BUILD_VARIANT == userdebug ]] || exit 2
if [[ $mode == --signing-inputs ]]; then
    avb_args=$(get_build_var BOARD_AVB_MAKE_VBMETA_IMAGE_ARGS)
    recovery_keys=$(get_build_var PRODUCT_EXTRA_RECOVERY_KEYS)
    ota_keys=$(get_build_var PRODUCT_EXTRA_OTA_KEYS)
    if [[ $avb_args == *--set_hashtree_disabled_flag* || $avb_args == *--flags* || -n $recovery_keys$ota_keys ]]; then
        echo 'Signing profile still has AVB flag overrides or additional trusted keys.' >&2
        exit 1
    fi
fi
repo manifest -r -o "$run_dir/manifest.xml"
python3 "$scripts/manifest.py" --resolved "$run_dir/manifest.xml"
repo status > "$run_dir/source-status.txt"
echo "Build concurrency: $jobs jobs"
m -j"$jobs" nothing
product_dir=$ANDROID_PRODUCT_OUT
if [[ $mode == --recovery-only ]]; then
    m -j"$jobs" recoveryimage
    python3 "$scripts/check_recovery.py" "$product_dir/recovery.img"
    cp "$product_dir/recovery.img" "$run_dir/"
    (cd "$run_dir" && sha256sum recovery.img manifest.xml build-kit-revision.txt > SHA256SUMS)
    exit 0
fi
m -j"$jobs" check-vintf-all
vintf_log="$product_dir/obj/PACKAGING/check_vintf_all_intermediates/check_vintf_compatible.log"
cp "$vintf_log" "$run_dir/"
if ! grep -q -- '--kernel ' "$vintf_log" || ! grep -q '<manifest .*target-level="7"' "$product_dir/vendor/etc/vintf/manifest.xml"; then
    echo 'Expected a level-7 device manifest and a VINTF check with kernel inputs.' >&2
    exit 1
fi
if [[ $mode == --vintf-only ]]; then exit 0; fi
if [[ $mode == --signing-inputs ]]; then
    # The ordinary otatools goal builds individual tools. Request the archive
    # explicitly, using a fresh dist directory to exclude previous builds.
    export DIST_DIR="$run_dir/dist"
    m -j"$jobs" target-files-package otatools-package dist
else
    m -j"$jobs" bacon recoveryimage
fi
version=$(get_build_var LINEAGE_VERSION)
[[ $version == 24.0-*-RMX2061 ]] || exit 1
if [[ $diagnostic == true ]]; then
    [[ $version == *-BOOTDIAG-RMX2061 ]] || exit 1
    grep -q 'rmx2061-stage wait-apex' "$product_dir/system/etc/init/hw/init.rc"
    grep -q 'rmx2061-stage mounting-data' "$product_dir/vendor/etc/init/hw/init.target.rc"
    grep -q 'service rmx-boot-events ' "$product_dir/system/etc/init/bootstat-debug.rc"
    grep -Fxq 'on zygote-start && property:ro.build.type=userdebug && property:ro.product.system.device=RMX2061' "$product_dir/system/etc/init/bootstat-debug.rc"
    grep -Fq 'rmx2061-core-state' "$product_dir/system/etc/init/hw/init.rc"
    grep -aq 'rmx2061-events' "$product_dir/system/bin/bootstat"
else
    [[ $version != *BOOTDIAG* ]] || exit 1
    for f in system/bin/bootstat system/etc/init/bootstat-debug.rc system/etc/init/hw/init.rc vendor/etc/init/hw/init.target.rc; do
        [[ -r $product_dir/$f ]] || exit 1
        if grep -aEq 'rmx-boot-events|rmx2061-(early|stage|events|core-state)' "$product_dir/$f"; then
            echo "Unexpected diagnostic code in $f" >&2; exit 1
        fi
    done
fi
grep -Fxq 'ro.build.type=userdebug' "$product_dir/system/build.prop"
grep -Fxq 'ro.product.system.device=RMX2061' "$product_dir/system/build.prop"
grep -Fxq 'ro.adb.secure=1' "$product_dir/system_ext/etc/build.prop"
grep -Fxq 'ro.secure=1' "$product_dir/system/build.prop"

# Check the installed ELF dependencies, including incremental builds.
patchelf="$rmx_source_root/prebuilts/extract-tools/linux-x86/bin/patchelf-0_18"
vendor_lib="$product_dir/vendor/lib64"
dap_needed=$("$patchelf" --print-needed "$vendor_lib/soundfx/libswdap.so")
pregain_needed=$("$patchelf" --print-needed "$vendor_lib/libdlbpreg.so")
foundation=libstagefright_foundation-v33.so
if [[ ! -s "$vendor_lib/$foundation" ]] ||
   ! grep -Fxq libdlbpreg.so <<<"$dap_needed" ||
   ! grep -Fxq "$foundation" <<<"$pregain_needed" ||
   grep -Fxq libstagefright_foundation.so <<<"$dap_needed" ||
   grep -Fxq libstagefright_foundation.so <<<"$pregain_needed"; then
    echo 'Unexpected Dolby pregain Stagefright dependencies.' >&2
    exit 1
fi

python3 "$scripts/check_recovery.py" "$product_dir/recovery.img"
if [[ $mode == --signing-inputs ]]; then
    targets=("$run_dir"/dist/lineage_RMX2061-target_files*.zip)
    [[ ${#targets[@]} == 1 && -s ${targets[0]} && -s $run_dir/dist/otatools.zip ]] || {
        echo 'Expected one RMX2061 target-files archive and matching otatools.zip.' >&2; exit 1
    }
    mv "${targets[0]}" "$run_dir/target-files.zip"
    mv "$run_dir/dist/otatools.zip" "$run_dir/otatools.zip"
    cp "$product_dir/obj/PACKAGING/check_vintf_all_intermediates/kernel_configs.txt" "$run_dir/"
    python3 "$scripts/apex_inventory.py" "$run_dir/target-files.zip" "$ANDROID_HOST_OUT/bin" > "$run_dir/nested-apks.json"
    python3 "$scripts/signing.py" inventory "$run_dir" --require-signing-profile > "$run_dir/inventory.json"
    cd "$run_dir"
    sha256sum target-files.zip otatools.zip kernel_configs.txt manifest.xml build-kit-revision.txt \
        check_vintf_compatible.log source-status.txt nested-apks.json inventory.json > SHA256SUMS
    echo 'Private signing inputs only. Review inventory.json offline before signing.'
    exit 0
fi
python3 "$scripts/verify-build.py" "$product_dir/lineage-$version.zip"
cp "$product_dir/lineage-$version.zip" "$product_dir/recovery.img" "$run_dir/"
cp "$product_dir/vendor/etc/fstab.default" "$run_dir/compiled-fstab.default"
cd "$run_dir"
sha256sum *.zip recovery.img manifest.xml build-kit-revision.txt compiled-fstab.default > SHA256SUMS
