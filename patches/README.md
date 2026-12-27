# Patch series

Directories below `patches/` match paths in the Android checkout. Each `series` lists one local filename per line, in application order. Blank lines and `#` comments are allowed. Filenames use four digits, a hyphen, a lowercase slug and `.patch`. Git paths inside the diff are relative to that individual repository. The sequence in `series` wins over sorting by filename.

| Project | Patch | Why it exists | Evidence |
| --- | --- | --- | --- |
| RMX2061 | [0001](device/realme/RMX2061/0001-use-lineage-camera.patch) | Select Aperture because the optional Oplus bundle isn't in the manifest. | App present on the test phone. |
| RMX2061 | [0002](device/realme/RMX2061/0002-fix-display-cutout.patch) | Keep the status-bar inset without drawing a black rectangle over the camera pill. | Confirmed in portrait on RMX2061. |
| RMX2061 | [0003](device/realme/RMX2061/0003-use-community-ota-feed.patch) | Point the signing profile's LineageOS Updater at the stable GitHub feed. | Product selection and feed format tested locally. Hardware OTA test pending. |
| sm7125-common | [0000](device/realme/sm7125-common/0000-restore-device-baseline.patch) | Restore the original OTG, charger, policy and Wi-Fi inputs after upstream history changed. | Original tree ID verified. |
| sm7125-common | [0001](device/realme/sm7125-common/0001-enable-file-based-encryption.patch) | Restore file and metadata encryption options for F2FS. | Android reported both enabled. |
| sm7125-common | [0002](device/realme/sm7125-common/0002-update-vintf-compatibility.patch) | Target FCM 7, infer kernel level and enable kernel compatibility checks. | Default and NFC SKU checks passed. |
| sm7125-common | [0003](device/realme/sm7125-common/0003-fix-recovery-bootdevice.patch) | Package the UFS alias script at the recovery init import path; retain Lineage USB handling. | Cache, boot request clearing and sideload tested. |
| sm7125-common | [0004](device/realme/sm7125-common/0004-fix-lights-hal-label.patch) | Give the current AIDL lights binary the standard HAL executable label. | Fixed the observed LightsService boot stall. |
| sm7125-common | [0005](device/realme/sm7125-common/0005-skip-unavailable-bcl-percentage.patch) | Exclude the unreadable charge-percentage zone on SoC ID 407. Keep the battery temperature sensor and existing 443 behavior. | All 11 temperatures returned on the host fixture and one handset. |
| sm7125-common | [0006](device/realme/sm7125-common/0006-enable-avb-for-signing-inputs.patch) | Omit development AVB flag overrides when collecting signing inputs. | Makefile selection tested; signed hardware validation pending. |
| vendor/lineage | [0001](vendor/lineage/0001-scope-recovery-trust-for-signing.patch) | Exclude the additional recovery certificate only for the RMX2061 signing profile. | Makefile selection tested; check both final trust stores. |
| sm7125 kernel | [0000](kernel/realme/sm7125/0000-restore-kernel-baseline.patch) | Restore the original display, power, gauge and WLAN sources. | Original tree ID verified. |
| sm7125 kernel | [0001](kernel/realme/sm7125/0001-restore-usb-temperature-monitoring.patch) | Restore independent project 19721 USB thermistor conversion, confirm read faults and require valid cool readings and disconnect for recovery. | Simulated IIO, PMIC and GPIO checks; electrical behavior unverified. |
| hardware/dolby | [0001](hardware/dolby/0001-build-codec2-services-from-source.patch) | Compile both service launchers against the platform HIDL ComponentStore layout while retaining separate vendor factories. | Android linking and registration passed on one handset; playback pending. |
| hardware/dolby | [0002](hardware/dolby/0002-use-pregain-stagefright-abi.patch) | Remove the unused current Stagefright dependency from a generated copy of the software DAP effect. Let pregain load its existing v33 implementation. | The busy thread entered the current `AHandler::deliverMessage` mutex. The effect imports no symbols from that library. Check idle CPU and playback after installation. |
| prebuilts/extract-tools | [0001](prebuilts/extract-tools/0001-expose-patchelf-to-dolby.patch) | Expose the pinned Linux `patchelf` to the Dolby build rule only. | No binary changes in the source checkout. The build checks installed dependencies. |

The [upstream Dolby compatibility change](https://github.com/realme-atoll/hardware_dolby/commit/10d3ac30f4cb9ee39a7a3dd525e2da4d09bef9fb) already links pregain and volume to v33. The [related Lenovo fix](https://github.com/Nioctris/android_device_lenovo_tb9707f/commit/d1cb04ff68a292d159fac4acd20205142d9b1413) describes the handler layout mismatch. On this device the software DAP effect directly loads the newer library, which can take precedence over pregain's dependency during symbol lookup.

`0000` patches preserve the historical baseline. They roll back later changes, including power-management work, and need separate review before any public binary release. Retire one only when deliberately moving the tested baseline. See [source provenance](../docs/SOURCES.md).

## Commands

```sh
python3 scripts/patches.py validate
python3 scripts/patches.py status /mnt/lineage
python3 scripts/patches.py check /mnt/lineage
python3 scripts/patches.py apply /mnt/lineage
python3 scripts/patches.py apply /mnt/lineage --diagnostics
python3 scripts/patches.py revert /mnt/lineage --diagnostics
python3 scripts/patches.py revert /mnt/lineage
```

`validate` checks lists and manifests without a checkout. `status` and `check` inspect the same seven pinned projects, simulating forward and reverse application with temporary Git indexes. Both report the detected state and fail on conflicts. `apply` is repeatable. Diagnostic application includes the normal series; diagnostic reversal leaves it in place. Full reversal removes all managed changes in reverse order. The two signing conditionals are present in the normal series; only `build.sh --signing-inputs` sets `RMX2061_SIGNING_INPUTS=true`.

Each project must be at its pinned HEAD and either clean or exactly match a complete managed state. Keep unrelated, untracked and staged work elsewhere. Do not run other tools on the same checkout concurrently. On an apply error, the manager attempts to undo only changes made by that invocation. After a power loss or interrupted rollback, inspect `git diff` before repairing any incomplete series. No automatic reset or clean is performed.
