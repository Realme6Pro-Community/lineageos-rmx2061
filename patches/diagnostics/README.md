# Optional boot diagnostics

Use only on a test phone. `bash scripts/build.sh /mnt/lineage --diagnostics` sets the `BOOTDIAG` suffix. Its exit handler removes the diagnostic patches while leaving the baseline applied. After an interruption check `python3 scripts/patches.py status /mnt/lineage` and, if needed, `python3 scripts/patches.py revert /mnt/lineage --diagnostics`.

- [Core patch](system/core/0001-boot-diagnostics.patch): records init milestones and a limited set of System Server, watchdog and crash labels. Starts at `zygote-start` after APEX activation. The event collector stops at boot completion or after 300 seconds. The timestamps are collection times since boot. It writes at most three occurrences per ordinary label and twelve source line references per allowlisted file.
- [Device patch](device/realme/sm7125-common/0001-boot-stage-markers.patch): marks hardware service, Keymaster and late-mount steps. These markers identify which commands ran; they do not prove a service is healthy.

These files reside outside encrypted userdata. No raw messages are retained by this collector. Old markers can survive installing a normal build. Read them immediately after one attempt, compare timestamps and remove identifying information before sharing. The patches do not disable the watchdog or change ADB authorization, SELinux or encryption.

In **RMX2061 recovery only**, enable ADB. If `/metadata` is unmounted, read the markers without replaying the journal:

```sh
adb -d shell 'set -e
test "$(getprop ro.bootmode)" = recovery
test "$(getprop ro.product.device)" = RMX2061
if grep -q " /metadata " /proc/mounts; then exit 1; fi
mkdir -p /tmp/rmx-diag
mount -t ext4 -o ro,noload /dev/block/by-name/metadata /tmp/rmx-diag
trap "umount /tmp/rmx-diag" EXIT
for f in /tmp/rmx-diag/rmx2061-early /tmp/rmx-diag/bootstat/rmx2061-*; do
    if test -f "$f" && ! test -L "$f"; then echo "$f"; head -c 16384 "$f"; echo; fi
done'
```
