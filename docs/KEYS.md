# Encrypted signing-key backup

The Mac keeps one passphrase-encrypted `.age` file containing a ZIP with the reviewed alias map and its exact key and certificate files. `setup` generates **disposable rehearsal identities only**. Never distribute a ROM signed with them. `backup` can package a separately approved existing set. Neither command connects to a VM or vault.

## Local rehearsal without a builder

Use OpenSSL 3 or newer and CPython 3.10+ on macOS or Linux. From the kit root, install the pinned [pyrage](https://github.com/woodruffw/pyrage) wheel in a private environment outside the checkout. On a Mac with Homebrew Python 3.14, use `python3.14` for the `venv` command if the system Python is older.

```sh
umask 077
BASE="$HOME/rmx-signing"
mkdir -p "$BASE"
python3.14 -m venv "$BASE/env"
. "$BASE/env/bin/activate"
python -m pip install --require-hashes --only-binary=:all: -r scripts/requirements-keys.txt
python tests/rehearse_keys.py
```

The smoke test uses a small synthetic review with APK, OTA, APEX container, APEX payload and AVB roles. It creates temporary keys, verifies the encrypted archive, rejects a wrong passphrase and altered ciphertext, restores the files and compares a second backup. It removes its temporary directory on exit. This does not exercise an Android build or a real target-files signing run.

## Create and verify an archive for a reviewed build

After [preparing a review](BUILDER.md#each-build), fill in its aliases and presigned decisions. Use a new path on a local filesystem with hard-link support. Run this **once per disposable identity set**, not for every update:

```sh
ARCHIVE="$BASE/rehearsal.age"
python scripts/keyset.py setup --disposable "$REVIEW" "$ARCHIVE"
python scripts/keyset.py verify "$ARCHIVE"
```

Use a strong unique passphrase in the private terminal prompt. Record the printed public OTA certificate SHA-256 independently. The tool generates RSA-2048 APK/OTA pairs and RSA-4096 APEX container pairs, payload keys and partition keys, with seven-day rehearsal certificates. It checks the pairs, refuses duplicate identities, and decrypts and compares the saved archive before making it available. Actual APEX algorithms and acceptance must still be checked against the real export. A certificate's expiry does not make its private key safe to publish.

For an **existing** reviewed set, use the following instead of `setup`. `KEYS` must be a private directory outside the repository. Only files selected by the review are included. Check that the review covers every identity you intend to preserve.

```sh
python scripts/keyset.py backup "$REVIEW" "$KEYS" "$BASE/backup.age"
```

The encrypted file can be stored as a Bitwarden attachment if supported by your plan. Keep an independent copy and a recoverable passphrase. Verify a retrieved copy against the recorded fingerprint. Never send the archive or passphrase in chat, add them to Git, or place them in the Android source tree.

## Use or restore

For normal signing, use [the builder's `--archive` option](BUILDER.md#sign-and-retrieve-a-private-candidate). It decrypts locally in memory and checks that the key mappings match the new review. The VM receives the selected unlocked key files during signing. The passphrase and encrypted archive remain local.

For an explicit recovery drill, restore to a **new directory** on an encrypted local volume:

```sh
python scripts/keyset.py restore "$ARCHIVE" "$BASE/restore-check"
```

Restoring writes unlocked files with owner-only access, including the original `signing-review.json`. Compare the OTA fingerprint and verify the keys before relying on the backup. Remove the unlocked directory when done. If the current review has changed, reconcile the roles deliberately; regenerating keys can break update compatibility.
