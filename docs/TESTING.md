# Validation checklist

Record the model, region, prior firmware, kit commit, ZIP digest, install route and whether the check was observed, reported by a tester, failed or untested. Keep private logs and identifiers off public issues.

**On-device evidence:** One RMX2061 completed an in-place upgrade from a diagnostic ROM to the [tested Android 17 baseline](SOURCES.md). Boot completed with file and metadata encryption enabled, SELinux enforcing and the lights HAL registered. The tester confirmed the rectangular camera mask disappeared. The earlier diagnostic ROM exposed 60/90 Hz modes. Check [open issues](KNOWN-ISSUES.md) before repeating tests.

For each release candidate:

- [ ] Clean install on a documented firmware baseline and a second RMX2061.
- [ ] Three cold boots, PIN unlock, credential storage locked before first unlock, SELinux enforcing, encryption and recovery access.
- [ ] Touch, brightness, portrait and landscape cutout, selfie preview, lock screen, 60/90 Hz and fingerprint.
- [ ] Both cameras, video, flashlight, speaker, mic, headphone jack, Bluetooth audio and codec stability.
- [ ] Both SIM slots, ordinary calls in both directions, in-call audio and proximity, SMS, LTE, VoLTE/IMS and carrier data. Use an authorized test procedure for emergency-call validation. Never place live emergency test calls.
- [ ] GPS navigation, Wi-Fi, hotspot, Bluetooth, USB file transfer, USB tethering, charging and thermal reporting.
- [ ] 48–72 hours without unexplained restarts, abnormal idle drain or overheating. Document any recurrence of the package-install restart.
- [ ] Same-key signed update retains apps, PIN, files and working recovery. Rehearse the documented rollback on disposable data.
