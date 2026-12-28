# Installation prerequisites — RMX2061

**The [experimental Dolby OTA](https://github.com/Realme6Pro-Community/lineageos-rmx2061/releases/tag/rmx2061-24.0-1798409652) is intended only for the existing community-signed RMX2061 baseline.** Back up important data, then use **Settings → System → Updater** to check for updates. Both builds may display the same date. Check the package name against the prerelease. The update requests no reset. Stop on any signature or compatibility warning.

One RMX2061 migrated from development keys to the signed baseline using the matching recovery and a factory reset. Installation from a documented stock firmware version, a same-key signed update and a complete rollback still need testing. Do not use this test to migrate from a different signing key.

## Before any installation

1. Confirm the hardware model **RMX2061** in Settings and with `adb -d shell getprop ro.product.device`. A shared `atoll` platform ID cannot distinguish every model. RMX2063 and other Realme variants are outside this port's tested scope.
2. Confirm the release's required firmware and region. The test phone started from a custom ROM and the exact stock firmware was unknown. Its Android fingerprint does not prove the underlying firmware revision. The development ZIP cannot replace a complete factory restore package.
3. Back up files and app data off-device. Verify account and authenticator recovery. Unlocking and a clean install can erase internal storage. Use only manufacturer-supported unlock procedures for the exact model and region. **Do not relock a custom build.**
4. Rehearse [recovery access](RECOVERY.md) without Android, and have a verified fallback available offline. There is no secondary system slot on this phone. The test bootloader rejected temporary `fastboot boot`.
5. Use a charged test phone, working USB data cable and current Android Platform Tools. Verify package signature, checksums, supported source build and matching recovery before proceeding. Stop on any mismatch.

## Procedure to qualify before release

On the development handset, the maintainer installed the matching recovery to its dedicated partition, booted directly into it and verified partition access before formatting. A switch from another ROM used a factory reset. Subsequent same-key updates used **Apply update → Apply from ADB** and `adb -d sideload <verified-file.zip>` without a reset. A progress display ending at 47% can be normal; check for recovery status **0**. Never override signature or compatibility failures. Choose **Reboot system now** after success.

The first signed release must document the exact prior firmware, tested recovery file, key migration and expected first-boot behavior. Treat a test-key to release-key transition as potentially destructive. A successful development update does not guarantee that migration.
