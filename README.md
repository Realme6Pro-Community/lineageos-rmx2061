# LineageOS 24.0 for the Realme 6 Pro (RMX2061)

Unofficial Android 17 community build kit. Independent of LineageOS and realme. **Developer preview · RMX2061 only · no public ROM release yet.**

One Indian RMX2061 booted a privately signed Android 17 build after a clean installation with matching recovery. The phone reported SELinux enforcing, file and metadata encryption, and authenticated USB debugging. **Keep the bootloader unlocked.** Read the [known issues](docs/KNOWN-ISSUES.md) before considering device testing.

The next signed build includes a change for high idle CPU use in Dolby audio processing. Its [full OTA package](docs/OTA.md) passed offline verification. We still need to test the update and audio behavior on the phone. The public feed is empty.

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
