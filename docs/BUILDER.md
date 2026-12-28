# Build and sign on a trusted VM

Run `python3 scripts/builder.py --help` on the Mac. Use the same SSH alias for any replacement Linux x86-64 VM. The builder command does not provision a cloud account, start or stop a VM, create keys, access a vault, flash a phone or publish a release. See [local key management](KEYS.md) for the disposable rehearsal and encrypted backup.

**Development status.** A sandboxed build with fresh outputs produced the first privately signed baseline. One RMX2061 booted it after a clean installation. A subsequent incremental compilation produced a second full OTA with the same signer. These builds used isolated views of an existing checkout and additional package verification. A fresh source sync on an independent builder and an end-to-end network update remain untested. Review the [release gates](RELEASING.md) before distribution.

## Once per builder

1. Use a dedicated Ubuntu 24.04 x86-64 host and an unprivileged account. Allow 400 GiB free for a fresh sync and another 40 GiB free at signing time. Configure an automatic shutdown and restrict SSH to your own address. Resolve sandbox errors, turn off snapshots during signing, and use a host without swap or hibernation.
2. Configure an SSH alias such as `rom-builder` in your Mac's `~/.ssh/config`. Verify the new SSH host fingerprint through the provider console before adding it to `known_hosts`. For a replacement VM, update the SSH target and verify its new identity. The script requires strict host checking, noninteractive authentication and no agent forwarding.
3. Start with a clean, reviewed Git commit on the Mac. `deploy` sends that committed tree and its revision to a **new** `~/rmx-kit` directory. It excludes the rest of the Git history. For a new revision use a fresh directory with `--kit rmx-kit-v2` on every command. Deployment refuses to overwrite a directory.

```sh
VM=rom-builder
python3 scripts/builder.py "$VM" deploy
ssh -t "$VM" 'bash ~/rmx-kit/scripts/setup.sh'
python3 scripts/builder.py "$VM" check
```

On the VM configure Git identity, run `git lfs install --skip-repo`, and use [the fresh source sync](BUILD.md#first-checkout). Example for an empty directory owned by the build account:

```sh
bash ~/rmx-kit/scripts/sync.sh /mnt/lineage --upstream
```

Keep the deployment separate from the Android source tree. An older checkout with applied patches or superseded pins must be preserved separately. Use the [host checks](BUILD.md#build-and-verify) on the new source tree. The signing profile embeds the [RMX2061 update feed](OTA.md). Preserve the same reviewed signing identities across upgrades.

## Each build

On the Mac, after authorizing builder time:

```sh
python3 scripts/builder.py "$VM" build /mnt/lineage --jobs 16
```

Set `RUN` to the **absolute VM directory** printed after `Build results:`. Set `REVIEW` to a new file outside the kit on the Mac. Keep this file private. The large target-files and otatools archives stay on the VM during this workflow.

```sh
REVIEW="../signing/signing-review.json"
python3 scripts/builder.py "$VM" prepare "$RUN" "$REVIEW"
```

Review the recorded commit, package list, source changes and hashes. Complete the [key alias table](SIGNING.md#2-inventory-and-review) in the JSON. `prepare` needs no private keys. For subsequent builds, a previous review can supply aliases if the package paths, key declarations and policy match. Use a **new** review path and check the new hashes before signing:

```sh
python3 scripts/builder.py "$VM" prepare "$RUN" "$NEW_REVIEW" --reuse "$REVIEW"
```

## Sign and retrieve a private candidate

Activate the [local key environment](KEYS.md#local-rehearsal-without-a-builder). `ARCHIVE` is the encrypted file on the Mac. `OUTPUT` must be a new local directory with an existing parent. The local prompt accepts the archive passphrase. The VM receives neither that passphrase nor the archive.

```sh
python scripts/builder.py "$VM" sign "$RUN" "$REVIEW" \
    --archive "$ARCHIVE" --output "$OUTPUT" --trust-builder
```

Alternatively use `--keys "$KEYS"` with an unlocked directory outside Git (mode `0700`): `<alias>.pk8` and `<alias>.x509.pem` for Android certificates, `<alias>.pem` for APEX payloads and partition keys. Private files must be owner-only and readable noninteractively.

**Trust boundary:** This command gives the VM access to the signing keys for the duration of the operation. The host administrator, software running with the same privileges, or a compromised build tool could copy them. Review the builder, tool archive and device-specific code before granting access. Use the [offline route](SIGNING.md) if this exposure is unacceptable.

- Both ends validate the review. The VM recomputes hashes before requesting files. The Mac validates the selected files and certificate pairs and streams only those files over SSH. The worker uses a private directory under `/dev/shm`, disables core dumps and refuses active swap. Ordinary exits, handled signals and transfer errors trigger cleanup. A hard kill or VM snapshot can defeat those precautions. After interruption, verify cleanup or discard the disposable VM before reuse.
- The worker runs the reviewed Android tools, checks system and recovery OTA trust, verifies the AVB images, builds a full OTA and compares boot, recovery, DTBO and vbmeta images with the signed target files. The worker removes its temporary key directory before streaming back the ZIP. Signed intermediates are temporary. Preserve the private build export separately for audit.
- The Mac checks the transfer digest, pinned signer, recovery trust, AVB flags, build ID, CRCs and OTA layout. Only after success does `OUTPUT` appear with `ota.zip`, `recovery.img`, `ota.x509.pem` and `SHA256SUMS`. Nothing is automatically published. Independently check the remaining APK/APEX signatures and device behavior before distribution.

Archive the verified output and review, close the local unlocked key directory, and deallocate the VM. A new builder should use the same approved signing identity for updates. Keep the phone bootloader unlocked.
