# Changelog

## Unreleased — community kit

- Adds candidate fixes for project 19721 USB thermistor readings and recovery, the missing thermal list on SoC ID 407, and the two Dolby Codec2 launchers. Host checks cover the patched logic. Android compilation and hardware validation are pending.
- Preserves the [tested Android 17 source trees](docs/SOURCES.md) using three pinned mirror inputs, two restoration diffs and six device patches.
- Adds ordered patch management, optional diagnostics, offline validation and release documentation. The reorganized kit has not yet completed an independent ROM build.

## RMX2061 changes tested on one handset

- Restored file and metadata encryption settings and passed Android 17 VINTF checks.
- Restored the UFS partition link in recovery and verified sideload access and normal reboot.
- Traced a watchdog timeout to `LightsService` and corrected the AIDL executable label. Android then completed startup.
- Removed temporary boot instrumentation and the black camera mask in an in-place update. See [known issues](docs/KNOWN-ISSUES.md).
