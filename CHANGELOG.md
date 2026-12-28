# Changelog

## Experimental Dolby OTA — RMX2061

- [Full signed update](https://github.com/Realme6Pro-Community/lineageos-rmx2061/releases/tag/rmx2061-24.0-1798409652) for testing on the existing community-signed baseline. The package targets high idle CPU usage in the Dolby pregain thread. Hardware results are pending.

## Unreleased — community kit

- Documents the signed baseline and full OTA candidate, including the exact kernel configuration. One RMX2061 booted the signed baseline after a clean installation. Network delivery and the same-key update still need testing.
- Removes the software Dolby effect's unused dependency on current Stagefright to let the pregain library use its existing v33 dependency. Checks both installed ELF files and preserves the checkout path across Android shell setup. The signed candidate passed offline verification; idle CPU and playback checks are pending.
- Adds a GitHub update feed for future signed builds and checks that a proposed update is newer, signed by the same certificate and compatible with the RMX2061 channel. The initial feed advertises no downloads.
- Adds separate setup modes for disposable and permanent signing keys, encrypted age backups and local restore verification. The Mac can use an archive directly when signing on a trusted builder.
- Adds a portable SSH builder workflow with a signing-only build profile, reusable key mappings, temporary key staging, signed OTA and recovery packaging and independent download checks. The inventory excludes ART profiles and unshipped test apps, and verifies nested APKs before key transfer.
- Adds an opt-in private signing input export, a dry-run key mapping review, and a whole-file OTA signature and recovery trust check. Production signing and distribution remain separate maintainer decisions.
- Adds fixes for project 19721 USB thermistor readings and recovery, the missing thermal list on SoC ID 407, and the two Dolby Codec2 launchers. An incremental Android build booted on one handset. Physical USB protection and playback tests remain pending.
- Preserves the [tested Android 17 source trees](docs/SOURCES.md) using three pinned mirror inputs, two restoration diffs and six device patches.
- Adds ordered patch management, optional diagnostics, offline validation and release documentation. The reorganized kit has not yet completed an independent ROM build.

## RMX2061 changes tested on one handset

- Confirmed 11 current and cached temperatures with thresholds preserved, plus startup of both Dolby codec stores. The separate Dolby audio effect still needs investigation.
- Restored file and metadata encryption settings and passed Android 17 VINTF checks.
- Restored the UFS partition link in recovery and verified sideload access and normal reboot.
- Traced a watchdog timeout to `LightsService` and corrected the AIDL executable label. Android then completed startup.
- Removed temporary boot instrumentation and the black camera mask in an in-place update. See [known issues](docs/KNOWN-ISSUES.md).
