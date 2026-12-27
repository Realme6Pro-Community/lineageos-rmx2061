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

## Candidate regression checks

- [ ] Run the [host checks](BUILD.md#build-and-verify) before building. On a separately authorized install, verify 11 current temperatures (8 CPU, GPU, skin, battery), populated cache, unchanged trip thresholds and agreement with the battery service. Check for repeated `soc` read errors.
- [ ] Confirm both USB thermistors give plausible ambient readings with authorized telemetry. Verify low-power charging and unplug behavior under supervision. Confirm recovery requires two valid cool inputs and detachment on a qualified test fixture. Keep fault injection and temperature excursions off the handset. Review PMIC mitigation separately before high-power tests.
- [ ] Confirm `IComponentStore/default1` and `IComponentStore/dolby` register after boot and survive codec enumeration. Verify decoder selection and sound with AC-3, E-AC-3, AC-4, ordinary audio/video, seeking and an appropriate Dolby Vision sample. Compare service PIDs and native crash records before and after playback.
- [ ] Play and stop audio with Dolby enabled and disabled. Confirm output threads reach standby in `dumpsys media.audio_flinger`. Compare `Dolby Pregain H` CPU time in `adb -d shell ps -A -T -o PID,TID,STAT,ETIME,TIME,COMM` over at least a minute. Check that CPU time stops growing in standby and playback resumes normally. Repeat after reboot.
