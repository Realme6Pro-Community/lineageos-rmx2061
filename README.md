# LineageOS 24.0 for the Realme 6 Pro (RMX2061)

Unofficial Android 17 community build kit. Independent of LineageOS and realme. **Experimental · RMX2061 only · no stable release.**

One Indian RMX2061 booted a privately signed Android 17 build after a clean installation with matching recovery. The phone reported SELinux enforcing, file and metadata encryption, and authenticated USB debugging. **Keep the bootloader unlocked.** Read the [known issues](docs/KNOWN-ISSUES.md) before considering device testing.

> [!WARNING]
> **Charging safety review: OTA testing paused.** Do not install the [Dolby test update](https://github.com/Realme6Pro-Community/lineageos-rmx2061/releases/tag/rmx2061-24.0-1798409652), including a previously downloaded copy. If you use build `1798375596` or `1798409652`, stop charging tests and avoid fast, unattended or overnight charging. Host simulations found cases where the driver could resume charging during a fault or fail to enforce a stop. Hardware behavior remains unverified.

| I want to… | Start here |
| --- | --- |
| Build the ROM | [Linux build guide](docs/BUILD.md) · [Pinned inputs](docs/SOURCES.md) |
| Reproduce the kernel source tree | [Source and toolchain](docs/SOURCES.md#signed-builds) · [Kernel configuration](configs/RMX2061-linux-4.14.357.config) |
| Understand a fix | [Patch series](patches/README.md) · [Changelog](CHANGELOG.md) |
| Prepare a test phone | [Installation prerequisites](docs/INSTALL.md) · [Recovery](docs/RECOVERY.md) |
| Report a problem | [Test checklist](docs/TESTING.md) · [Security reports](SECURITY.md) |
| Build and sign on a replacement VM | [Builder quick start](docs/BUILDER.md) · [Signing review](docs/SIGNING.md) |
| Understand OTA updates | [GitHub update feed](docs/OTA.md) · [Current feed](ota.json) |
| Rehearse key backup and restore locally | [Encrypted key archive](docs/KEYS.md) |
| Contribute or maintain | [Contributing](CONTRIBUTING.md) · [Release process](docs/RELEASING.md) |

## Check the kit locally

With Python 3.9+ and Git, from this directory:

```sh
python3 scripts/patches.py validate
python3 -m unittest discover -s tests -v
```

These commands need neither an Android checkout nor a phone. The [patch series](patches/README.md) covers USB temperature monitoring, thermal reporting and Dolby audio. One handset returned all 11 temperatures and registered both codec stores. Physical USB protection and sustained playback still need validation. [Boot diagnostics](patches/diagnostics/README.md) are opt-in. No normal series changes the Android framework.

The three private mirror repositories are empty pending review of historical binaries and conflicting file notices. Use [the upstream or local mirror option](docs/BUILD.md) during review. Both keep the same pinned revisions. This kit does not bundle vendor binaries or signing keys. See [license](LICENSE) and [attribution](NOTICE).
