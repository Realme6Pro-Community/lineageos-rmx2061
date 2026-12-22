# Realme 6 Pro (RMX2061) — unofficial LineageOS 24.0 build kit

Experimental Android 17 bring-up for the Qualcomm SM7125 (`atoll`) Realme 6 Pro. **Not a tested release.** A successful build alone does not establish that it boots, protects data or supports the phone's radios. This repository is for building, not flashing.

**Do not use Build 03 recovery.** It lacks `/dev/block/bootdevice`. Build 04 fixes the missing init import. On the RMX2061 the corrected recovery automatically created the link, mounted cache, cleared the boot request, exposed USB sideload and rebooted to the existing OS. Build 04 installed but stalled at the LineageOS animation. It is not a working daily driver.

## Reproduce the build

Use a dedicated Ubuntu 24.04 x86-64 machine with at least 400 GiB free on a case-sensitive filesystem and preferably 64 GiB RAM. Use an unprivileged account with sudo for package installation only. `packages.sh` sets the disposable account's Git identity for `repo`. Choose a dedicated, writable build path. Run from this repository:

```sh
bash build/packages.sh
bash build/sync.sh /mnt/lineage "$PWD/build/lineage-24.0.lock.xml"
bash build/assemble.sh /mnt/lineage
```

Optional C/C++ cache: first `export CCACHE_DIR="$HOME/.cache/ccache"`, then run `ccache -M 32G` and verify `ccache -k max_size` in that same environment. Explicitly setting `CCACHE_DIR` can change which configuration file ccache reads. Use `USE_CCACHE=1 bash build/assemble.sh /mnt/lineage`. Keep the cache on a persistent volume. The script saves before/after cache statistics in `~/results`. Use the same settings for compatibility-only and full builds.

Set `BUILD_JOBS` to tune build concurrency (default 12). For example, on a 64-core machine with 128 GiB RAM, start with `BUILD_JOBS=48 USE_CCACHE=1 bash build/assemble.sh /mnt/lineage`. Monitor memory pressure before increasing it. The same limit applies to the graph check, VINTF check and packaging.

The [lock file](build/lineage-24.0.lock.xml) records all 1,247 repositories in the initial [LineageOS `lineage-24.0`](https://github.com/LineageOS/android/tree/lineage-24.0) checkout. The [local manifest](build/RMX2061.xml) pins six device repositories from the [realme-atoll manifest](https://github.com/realme-atoll/RMX2061-manifest/tree/lineage/24.0). To deliberately refresh the platform instead, omit the second argument to `sync.sh` in a fresh workspace. **Save `~/results/manifest.xml` for each completed sync**: it records the exact source revisions including the device projects. A manifest records commits, not uncommitted changes. Keep the associated patch set and build-kit Git revision with it.

To replay a completed sync on a fresh Linux builder, use a separate copy of the pinned XML and run `bash build/sync.sh /mnt/lineage /absolute/path/to/manifest.xml` instead of the initial sync command. Use the corresponding kit revision. The lock includes the device projects. Do not install a second local manifest. This approach requires the upstream Git objects to remain available; it is not an offline platform mirror.

**Known replay issue:** GitHub returned `not our ref` for the pinned `sm7125-common` device tree and `sm7125` kernel during the second sync. Keep trusted snapshots of those repositories. If those are the only missing objects, use the following from the source root, with the two original bare repositories under `$HOME/pinned/`. Verify the exact locked commits before continuing; do not substitute the current branch tips.

```sh
git -C device/realme/sm7125-common fetch --depth=1 --no-tags "file://$HOME/pinned/android_device_realme_sm7125-common.git" 1cf1e040622923dab9ad4a2ca88ad51926c3fcc4
git -C kernel/realme/sm7125 fetch --depth=1 --no-tags "file://$HOME/pinned/android_kernel_realme_sm7125.git" 04ad0adf3c117161271f10bcfd1ad405e3a3cf0a
repo sync -l -j8
repo manifest -r -o "$HOME/results/manifest.xml"
```

Compare every project path and revision in the resulting manifest with `build/lineage-24.0.lock.xml` in this kit. Stop on any mismatch.

The build selects `lineage_RMX2061` / `userdebug` via LineageOS `breakfast`, validates the build graph with `m nothing` and runs `m check-vintf-all` before attempting the OTA and recovery. For only the compatibility stage, use `bash build/assemble.sh /mnt/lineage --vintf-only` after sync. This still builds dependencies, including APEXes and kernel inputs. On success, run the normal assembly command in the same checkout to reuse that work. `~/results` holds the resolved manifest, source status, diffs and, if compilation succeeds, the ZIP, recovery, generated vendor fstab and checksums. Check the logs and the final artifacts separately.

## Local changes

- `build/patches/sm7125-lights.patch`: label the actual AIDL lights executable with the upstream `hal_light_default_exec` type. Builds 06 and 07 packaged it as `vendor_file` because the old rule named the retired HIDL executable. Build 07's watchdog identified the main thread waiting for LightsService. Build 08 completed boot on RMX2061 with `ILights/default` registered and the service in the `hal_light_default` domain. This is an initial boot result, not a daily-driver qualification.

- `build/patches/sm7125-recovery.patch`: put the Qualcomm UFS alias script at the actual recovery init import path. Keep the working Lineage USB implementation. `bash build/assemble.sh /mnt/lineage --recovery-only` builds just recovery; `python3 build/check-recovery.py path/to/recovery.img` inspects the packaged ramdisk. The static check cannot confirm runtime mounts or a working USB connection.
- `build/patches/RMX2061.patch`: select the LineageOS camera (Aperture). The optional Oplus camera bundle is absent from the device manifest.
- `build/patches/RMX2061-cutout.patch`: stop drawing a solid black rectangle over the physical dual front cameras. The Build 09 in-place update booted on RMX2061 and removed the rectangle while retaining the 108 px top inset. Check landscape, lock screen and selfie preview separately: Android 17's SystemUI also gates the optional camera-active mask on this fill flag.
- `build/patches/sm7125-common.patch`: request file and metadata encryption on `/data` using the policy reported by the working RMX2061 PixelExperience Plus 13 installation. The upstream common tree requests `inlinecrypt` alone. The kernel defconfig has F2FS encryption and dm-default-key support; **runtime support on Android 17 is unverified**. Verify the compiled fstab, key handling and credential-protected data after a clean install on a test device. Do not reuse an encrypted data partition across ROMs.
- `build/patches/sm7125-vintf.patch`: target device FCM 7, the earliest level supplied by this Android 17 tree. Let the kernel level be inferred: `assemble_vintf` rejects an explicit kernel level at device level 7. Keep shipping API 29 and re-enable kernel requirements in compatibility checks. The original 4.14.357 build contains the Clang, LLD and LLVM assembler configuration symbols the device tree assumed were missing. Build 03 passed `check-vintf-all` and OTA packaging with the NFC ODM SKU logged. A separate empty-SKU `checkvintf` run passed too. Hardware tests are pending.

## Diagnostic build (test devices only)

Run `BUILD_JOBS=16 USE_CCACHE=1 bash build/diagnostic.sh /mnt/lineage` on a synced tree with an empty `~/results` directory. The wrapper adds two temporary patches, sets `TARGET_UNOFFICIAL_BUILD_ID=BOOTDIAG`, builds a full userdebug ZIP, then reverses the diagnostic hunks. Keep the normal device patches applied. Check for leftovers after an interrupted build. Don't distribute this build as a release.

The last init stage is written to `/metadata/bootstat/rmx2061-stage`; `/metadata/rmx2061-early` tracks earlier progress. The bootstat extension records only fixed labels for selected framework milestones, error categories and crashes, at most three occurrences per label. Times are seconds since boot at collection, not original message timestamps. The collector is stopped at boot completion or after 300 seconds. It does not save raw messages, change SELinux policy, enable Android ADB, or alter encryption. These files are outside encrypted userdata. Read them after a single boot attempt, before starting another normal boot. They are overwritten on subsequent attempts if their respective stages run. Missing files are not evidence that a particular subsystem failed.

Build 06 starts the collector at `zygote-start`, after APEX activation, and adds independent init service markers. It captured repeated system-server watchdog events. The Build 07 candidate also records allowlisted system startup steps and blocked-thread labels, plus at most 12 numeric stack line references per allowlisted framework source file. These are intended to locate the stall, not to turn off the watchdog.

In recovery with ADB enabled, check that `/metadata` is not already mounted. If unmounted, the following reads just the diagnostic markers from the dedicated ext4 metadata partition without replaying the journal:

```sh
adb -d shell 'set -e; test "$(getprop ro.bootmode)" = recovery; test "$(getprop ro.product.device)" = RMX2061; mkdir -p /tmp/rmx-diag; mount -t ext4 -o ro,noload /dev/block/by-name/metadata /tmp/rmx-diag; trap "umount /tmp/rmx-diag" EXIT; for f in /tmp/rmx-diag/rmx2061-early /tmp/rmx-diag/bootstat/rmx2061-*; do echo "$f"; if test -f "$f" && ! test -L "$f"; then head -c 8192 "$f"; echo; else echo absent; fi; done'
```

## Before distributing anything

The shared tree specifies development AVB keys and verification-disabling flags, and it derives the vendor security patch date from the platform. Neither a current Android build nor a userdebug ZIP establishes current vendor firmware security. Review these settings before release. Keep the bootloader unlocked on experimental builds.

Upstream projects retain their own licensing and attribution. Links to vendor inputs do not grant redistribution rights. Keep vendor binaries, private source archives, recovery material, logs, signing credentials and device-specific data out of public Git history. Publish the exact corresponding source and configuration for any GPL-covered binaries you distribute, including kernel changes and build instructions. The local kit has not been published or assigned a new license.
