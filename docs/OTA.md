# RMX2061 updates through GitHub

The [pinned LineageOS Updater](https://github.com/LineageOS/android_packages_apps_Updater/blob/c5f34c1ff81f4bcce6aa535cf4f2c627ecd02c45/README.md) checks one HTTPS address:

```text
https://raw.githubusercontent.com/Realme6Pro-Community/lineageos-rmx2061/main/ota.json
```

The file starts as `[]` (no updates). A reviewed entry points to a versioned GitHub Release ZIP in this repository. Neither a custom domain nor a separate update server is required. The JSON request must succeed without redirects or authentication. The ZIP downloader supports HTTPS redirects. Keep the repository name, `main` branch and feed path stable. A public release asset can be downloaded by anyone.

## Package format and trust

The signed ZIP is a **full block OTA** for RMX2061. It contains the complete Android partitions and does not depend on a specific earlier build. Reusing compiler outputs during a build does not make the ZIP a delta update. A compatible installation with the same signing identities can use the full ZIP for an in-place update. The installer requests no data wipe. Back up important data before installing.

A clean installation also needs compatible firmware and a matching recovery. The ZIP cannot restore factory firmware. Migration from development keys was tested with a reset on one handset. See [installation prerequisites](INSTALL.md) and [known issues](KNOWN-ISSUES.md).

The SHA-256 fingerprint of the community OTA signing certificate (DER) is `861368a0d6f1051d32cf6a4f93d2825ed92968ebda361d557677e78330b3ebf4`. This identifies the signer across builds. Each release ZIP has its own SHA-256 checksum. An empty feed means no OTA is being offered, even when the source for a candidate is available.

## First signed build

1. Build the [signing profile](BUILDER.md), including the feed setting, before changing the behavior you want to test. Keep the feed empty. Rehearse the signing process privately with disposable keys first. Do not publish rehearsal artifacts.
2. Treat migration from public development keys as a separate installation. The existing system and recovery may reject a different signer. Use a matching verified recovery, verified backups and a separately authorized installation procedure. Plan for a possible clean install. Never bypass signature checks or relock the bootloader.
3. On the signed baseline, check that `adb -d shell getprop lineage.updater.uri` returns the exact URL above. Open **Settings → System → Updater** and check for updates. Confirm a successful check with no update offered. Record the build ID, timestamp, OTA certificate fingerprint and functional baseline. Keep the same APK, APEX, OTA and AVB identities for subsequent builds.

## Next signed build

Make a focused fix, sign a newer full build and validate the candidate privately first. For audio regressions, compare the same playback scenario, idle audio thread CPU and off-charger behavior before and after. Confirm a same-key update preserves test files, apps, credentials and settings. A local ZIP import tests installation but does not test network discovery or download.

After [release review](RELEASING.md), prepare the update metadata on the Mac. `BASELINE` and `ROM` are full signed ZIPs. Use the exact release asset filename for `ROM`, the intended immutable GitHub release `TAG`, and an independently pinned public `OTA_CERT`. `PREVIEW` is a new local file outside the kit.

```sh
python3 scripts/ota_feed.py "$BASELINE" "$ROM" --certificate "$OTA_CERT" \
    --tag "$TAG" --output "$PREVIEW"
```

This command makes no network changes. It checks both whole-file signatures, recovery trust, AVB header flags and the full block OTA layout. It requires a later timestamp, a distinct build ID, the same RMX2061 Android 17 / LineageOS 24.0 unofficial channel, and no declared security patch downgrade. It excludes the known development certificate and the kit's disposable rehearsal identity. It cannot certify hardware behavior or redistribution rights.

Only after explicit approval, publish the reviewed asset under the named tag. Confirm an anonymous download matches the preview's SHA-256 and size. GitHub requires each asset to be [under 2 GiB](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases). Keep ZIPs outside Git. Review the preview and replace the root `ota.json` in a separate commit **last**. Verify the raw URL returns HTTP 200 and the expected JSON, allowing for caching. A signed baseline phone should offer the new build; the updated phone should filter it out. To withdraw the offer, change the feed back to `[]`. This does not uninstall an update or revoke a downloaded ZIP.
