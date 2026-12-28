# Known issues — Realme 6 Pro on LineageOS 24.0

The baseline was tested on one Indian RMX2061. No other variant or carrier configuration is certified.

| Area | Evidence and status |
| --- | --- |
| App installation | One Android framework restart during package installation. The stack showed an icon parceling exception. No confirmed root cause, recurrence or workaround. |
| Dolby | Both rebuilt codec launchers registered. The separate Dolby pregain thread used nearly one CPU core in standby. The signed candidate changes the software effect's Stagefright dependency. Idle CPU, battery impact and playback on the candidate await testing. |
| Kernel modules | Fresh and incremental builds produced different module indexes and load lists despite identical kernel configuration. The baseline showed no loaded modules. Verify the packaging and repeat audio and Wi-Fi tests before release. |
| Thermal reporting | All 11 real temperature readings returned on the test handset. The PM6150 battery cooling map still has no usable levels; no board-qualified replacement limits are available. |
| USB charging | The updated kernel restores project 19721 connector temperature conversion and can interrupt charging after persistent sensor errors. Avoid fast charging, unattended charging and stress tests pending physical validation of both channels and recovery. |
| Removable storage | One SDHC card showed repeated read timeouts and a FAT unclean-unmount warning. Compare with a known-good card and an independent reader before assigning a cause. |
| Screen lock | One report of PIN rejection after earlier successful unlocks. Cause unconfirmed. No recurrence reported after fresh setup. Back up important data before testing. |
| Mobile service | Both SIM slots were empty during initial checks. Calls, carrier IMS/VoLTE, SMS and data need dedicated tests. Do not rely on the device for emergency use. |
| Firmware and recovery | The signed baseline booted after a factory reset with matching recovery. The precise starting stock firmware, installation of the Dolby candidate and stock restore remain unverified. |
| Security | The signed baseline is `userdebug` with an unlocked bootloader. Signed images have zero AVB flags. Ordinary development builds still use public test keys and disable AVB verification and hash-tree checks. The platform patch date does not establish current proprietary firmware support. |
| Display | The cutout fix removed the unwanted rectangle in portrait. Check landscape, lock screen and the camera-active mask separately. |

Report reproducible failures with the exact build identifier and sanitized steps. See [Testing](TESTING.md) and [Security](../SECURITY.md).
