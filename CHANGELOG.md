# Changelog

## Unreleased — community kit

- Preserves the tested Build 09 source content using three pinned mirror inputs, two restoration diffs and six device patches.
- Adds ordered patch management, optional diagnostics, offline validation and release documentation. The reorganized kit has not yet completed an independent ROM build.

## Development milestones

| Build | Result |
| --- | --- |
| 09 (`b64bd79`, incremental `1797977230`) | Removed boot instrumentation and the black camera cutout rectangle. Successful in-place update on one RMX2061. See [source provenance](docs/SOURCES.md) and [known issues](docs/KNOWN-ISSUES.md). |
| 08 | Fixed the AIDL lights executable label. First verified Android 17 boot. |
| 05–07 | Instrumented early boot and traced a repeating watchdog timeout to `LightsService`. |
| 04 | Fixed the recovery UFS link and confirmed partition access and normal reboot. Android stalled during startup. |
| 01–03 | Restored encryption options and resolved VINTF compatibility. Build 03 recovery lacked the UFS alias; do not use it. |

These are internal test identifiers, not public release tags.
