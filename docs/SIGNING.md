# Signing review for RMX2061

Use the [builder commands](BUILDER.md) to compile and sign on the same trusted VM. This page documents the key-free review, the optional offline workflow and independent verification. A Linux rehearsal with disposable keys verified the signed package and recovery offline. Production key custody and distribution require separate approval.

## 1. Collect a private build export

Use a reviewed, clean kit revision and the [pinned Linux checkout](BUILD.md). Resolve build sandbox warnings before trusting the host. Keep signing keys and backups outside the Android checkout, persistent VM storage and CI. The pinned [Soong finder](https://github.com/LineageOS/android_build_soong/blob/e25cd8c9937ec7a739a209a310986064d4785dce/ui/build/finder.go) includes `.pk8` and `.pem` files from several source directories in the OTA tools archive. Treat even a development export as private. Do not upload it to a release.

When a build is authorized:

```sh
bash scripts/build.sh /mnt/lineage --signing-inputs
```

This mode retains the normal manifest, source tree, VINTF, recovery and no-diagnostics checks. It requests `target-files-package otatools-package dist` in a new output directory. The [pinned Android 17 build rules](https://github.com/LineageOS/android_build/blob/90d006387398ae6899145e6531a304500cfa0f70/tools/otatools_package/Android.bp) package the Linux tools as `otatools.zip`. A regular flashable ZIP lacks the APK/APEX signing metadata and cannot substitute for `target-files.zip`.

For offline review or archival, transfer the nine files listed in `SHA256SUMS` plus the list itself. Authenticate the list through a trusted channel. A checksum transported with the files detects accidental corruption but does not establish provenance. Review the resolved revisions, kit commit, `source-status.txt`, kernel configuration and VINTF log. Keep the full kernel source and toolchain record for the release process. Both archives can contain executable code, including `META/releasetools.py`. Never run unreviewed builder output on a machine holding permanent keys.

## 2. Inventory and review

For the SSH workflow, `builder.py prepare` creates the review file directly. Skip to the table below. For offline use, run Python 3.9+ from the same reviewed kit. Set `INPUTS` to the private export directory and `REVIEW` to a new directory outside the repository. Use `shasum -a 256 -c SHA256SUMS` on macOS in place of `sha256sum`.

```sh
umask 077
mkdir "$REVIEW"
(cd "$INPUTS" && sha256sum -c SHA256SUMS)
python3 scripts/signing.py inventory "$INPUTS" > "$REVIEW/local-inventory.json"
cmp "$INPUTS/inventory.json" "$REVIEW/local-inventory.json"
cp "$REVIEW/local-inventory.json" "$REVIEW/signing-review.json"
```

Inspect the `target` section. It records installed package paths, signing declarations, OTA trust, extra recovery keys, AVB references and actual vbmeta header flags. The Linux export uses `deapexer` to list APKs in the shipped APEX and CAPEX payloads in `nested-apks.json`. This excludes unshipped test apps from the key map while retaining nested APKs. The worker repeats the scan with the exported tools before requesting keys. Presigned APEXes are reviewed intact. Without this sidecar the offline inventory conservatively retains all APK declarations. Confirm the build ID, source hashes and expected signer groups. The inventory cannot establish tool provenance or verify the actual package signatures.

Edit **only** `review` in `signing-review.json`. Use key aliases such as `platform` or `com.android.media`, never private material, passwords or filesystem paths. No aliases are automatically approved.

| Section | Decision |
| --- | --- |
| `certificates` | Map each source basename to a destination certificate alias. Preserve distinct Android signing identities. Review `extra_ota` and `extra_recovery` explicitly. Mapping two entries in one trust store to the same alias creates duplicate ZIP members and is rejected. |
| `ota_signer` | Select one original entry from `target.ota.trusted`. Its mapped certificate must sign the OTA. |
| `external_apks` | Assign a reviewed signer to every `EXTERNAL` APK. |
| `apex_containers`, `apex_payloads` | Review both layers for each module. `.capex` uses the `.apex` module name. Use separate payload keys per module and keep them separate from partition keys. |
| `avb` | Assign AVB aliases for `vbmeta`, `vbmeta_system` and `recovery`. The current template expects SHA256_RSA4096. Changes to the partition set or algorithm require review. |
| `presigned` | Enter `KEEP` only for an independently verified exception. Confirm the upstream certificate and package provenance. Stop if the package needs a different signing policy. |

```sh
python3 scripts/signing.py plan "$INPUTS" "$REVIEW/signing-review.json" > "$REVIEW/signing-plan.json"
```

The planner recomputes the inventory and hashes, rejects incomplete or changed reviews and emits **inert argument lists** for the [pinned releasetools](https://github.com/LineageOS/android_build/blob/90d006387398ae6899145e6531a304500cfa0f70/tools/releasetools/sign_target_files_apks.py). `@KEYS@` is a placeholder. APK and container aliases identify `.x509.pem`/`.pk8` pairs; payload and AVB aliases identify `.pem` files. The plan cannot prove key ownership or validate actual key pairs. Do not pipe its contents into a shell. Use the [key tool](KEYS.md) for local key setup, archive verification and restore.

## 3. Rehearsal and release gates

- Review `policy_blockers` before any rehearsal. The current development configuration uses public test certificates and main vbmeta flags `3`, which disable verification and hash-tree enforcement. Changing the signing key alone leaves that policy intact. Review the board configuration and rollback indexes before any release. Keep the bootloader unlocked.
- The [pinned product configuration](https://github.com/LineageOS/android_vendor_lineage/blob/01802561b81812b6ffb5870d32c21f36d8bbb6de/config/common.mk#L300) adds a recovery-only Lineage certificate. The [signing profile patches](../patches/README.md) omit that certificate and the development AVB overrides for signing exports. The builder checks the resolved settings and packaged metadata. Never edit the inventory to conceal a blocker.
- After separate approval, rehearse with disposable keys and reviewed tools on isolated Linux. Follow the [LineageOS signing guide](https://wiki.lineageos.org/signing_builds/). Use `sign_target_files_apks` first, then `ota_from_target_files` on its signed output. Extract **`IMAGES/recovery.img` from the signed target files**. Check the final system and recovery OTA trust stores, actual APK and APEX signatures (including nested content), AVB signatures and chained descriptors against independently approved public fingerprints. Do not reuse a development recovery for distribution.
- Before permanent signing, designate a signing owner, verify restoration from a separate encrypted offline backup and document rotation and loss procedures. Test migration on expendable data. A different signing identity can require a clean install.

## 4. Verify a candidate locally

`OTA_CERT` must point to the independently pinned public PEM certificate. Never establish trust by copying the certificate out of the ZIP under test. These checks require Python 3.9+ and OpenSSL with `cms` support on Linux or macOS.

```sh
python3 scripts/verify-build.py "$OTA"
python3 scripts/check_recovery.py "$RECOVERY"
python3 scripts/verify_ota_trust.py "$OTA" --certificate "$OTA_CERT"
```

The trust check verifies the detached Android whole-file CMS signature using only the supplied signer, compares `META-INF/com/android/otacert`, and checks the packaged recovery ramdisk's `otacerts.zip`. It rejects the known Android test certificate, additional recovery trust, or nonzero `vbmeta`/`vbmeta_system` header flags. A valid development signature can therefore be followed by a release-policy failure. This check does not authenticate AVB signatures, establish bootloader trust or replace testing the [final signed candidate](TESTING.md). Public distribution also requires the [release gates](RELEASING.md).
