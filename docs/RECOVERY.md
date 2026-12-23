# Recovery and troubleshooting

RMX2061 has a separate recovery partition and a single OS slot. The recovery image must be usable independently of Android. Keep the matching release files, checksums, Platform Tools and instructions on another machine. Never publish raw partition backups.

## Non-destructive rehearsal

1. With the device off, hold **Volume Down + Power**. If a Fastboot menu appears, select Recovery with volume and power. If Android works, `adb -d reboot recovery` is another entry route.
2. Confirm the RMX2061 recovery screen and working buttons. **Advanced → Enable ADB** is for a shell. **Apply update → Apply from ADB** is the separate sideload mode. Check `adb devices` locally, then cancel without sending anything. Do not paste serial numbers in reports.
3. Select **Reboot system now** once and confirm Android starts. Bootloader Fastboot and recovery's userspace fastbootd are different modes.

## Failure handling

| Symptom | Response |
| --- | --- |
| Cache or `misc` missing; boot request won't clear | Stop. Build 03 lacked the UFS link. Never install from it. Verify the matching recovery and `/dev/block/bootdevice/by-name/` paths before continuing. |
| Recovery cannot mount `/data` | Encrypted raw userdata can appear unreadable to recovery. Never format it just to clear a warning. |
| ZIP rejected or interrupted | Record the error privately, verify the package, source build and recovery trust. A reset does not reinstall the OS. |
| Stuck in animation or repeatedly restarting | After installation has finished, collect the relevant error and timestamps before further normal boots. Follow the release-specific fallback procedure only if it has been validated. |
| Only bootloader available | Check the model, unlock state and recovery compatibility first. Never guess partition names, change slots or overwrite `persist`, radio or identity partitions. |
| Neither mode works | Check cable, port, charge and hardware keys. Contact authorized service if still inaccessible. Data loss is possible. |

The project has not demonstrated a complete stock restoration. If the only copy of important data is on the phone, stop before any destructive action.
