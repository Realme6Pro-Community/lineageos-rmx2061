# Known issues — Realme 6 Pro on LineageOS 24.0

The baseline was tested on one Indian RMX2061. No other variant or carrier configuration is certified.

| Area | Evidence and status |
| --- | --- |
| App installation | One Android framework restart during package installation. The stack showed an icon parceling exception. No confirmed root cause, recurrence or workaround. |
| Dolby | The audio codec service crashed during startup. Both audio and Vision launchers were compiled with a different ComponentStore size from the shipped library. Replacement launchers await Android build and playback tests. |
| Thermal reporting | A disabled state-of-charge provider left the framework temperature list empty. The HAL correction awaits device testing. The PM6150 battery cooling map still has no usable levels; no board-qualified replacement limits are available. |
| USB charging | The tested kernel omitted project 19721 connector temperature conversion. The candidate may interrupt charging after persistent sensor errors. Avoid fast charging, unattended charging and stress tests pending validation of both channels and recovery. |
| Mobile service | Both SIM slots were empty during initial checks. Calls, carrier IMS/VoLTE, SMS and data need dedicated tests. Do not rely on the device for emergency use. |
| Firmware and recovery | The precise starting stock firmware, clean installation of the release candidate, stock restore and private signing-key migration remain unverified. |
| Security | The test build uses public development keys with an unlocked bootloader and AVB verification and hash-tree checks disabled. Vendor patch date is derived from the platform; the displayed date is not evidence of current proprietary firmware support. |
| Display | The cutout fix removed the unwanted rectangle in portrait. Check landscape, lock screen and the camera-active mask separately. |

Report reproducible failures with the exact build identifier and sanitized steps. See [Testing](TESTING.md) and [Security](../SECURITY.md).
