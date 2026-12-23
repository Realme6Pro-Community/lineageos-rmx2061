# Build the RMX2061 port

Use a dedicated case-sensitive Linux x86-64 workspace (Ubuntu 24.04 recommended), ideally 64 GiB RAM and at least 400 GiB free SSD space. Leave extra space for ccache and artifacts. The full sync downloads Android, LineageOS and the external vendor inputs described in [Sources](SOURCES.md). Review those dependencies before syncing.

## First checkout

Run commands from the kit root, outside the Android checkout. On a new builder install dependencies, configure your own Git identity, then enable Git LFS for your build account. Only package installation needs sudo.

```sh
bash scripts/setup.sh
git lfs install --skip-repo
python3 scripts/patches.py validate
```

Choose **one** initial sync into an empty, writable, absolute directory without spaces. The checked-in lock already includes the device projects. Do not add a second local manifest.

```sh
# Reviewers: use the existing realme-atoll remotes with the exact community pins.
bash scripts/sync.sh /mnt/lineage --upstream
```

```sh
# Maintainers: use the local parent directory with the three bare *.git mirrors.
bash scripts/sync.sh /mnt/lineage --local-mirrors /absolute/path/to/Realme6Pro-Community
```

```sh
# Only once the three mirrors are populated: use the organization URLs in the lock.
bash scripts/sync.sh /mnt/lineage
```

The script uses a shallow standalone manifest. The local option changes the three mirror URLs in a temporary copy; it never writes to the mirrors. All other inputs still need network access. A failed network sync can be resumed inside that checkout using `repo sync -c --no-clone-bundle --no-tags --retry-fetches=2 -j6`. Return to the kit for the next steps. If a pin is missing, preserve the exact failure and open a build issue. Never move a pin silently.

## Build and verify

Start from a fresh pinned checkout. A checkout with an older partial patch series will fail the preflight check. Preserve it separately. For the host checks, install Clang and the standard C++ headers. Run the following from the kit:

```sh
python3 scripts/patches.py check /mnt/lineage
python3 tests/check_baseline.py /mnt/lineage
python3 scripts/patches.py apply /mnt/lineage
python3 tests/check_health.py /mnt/lineage
```

The host checks compile selected patched functions with simulated I/O and exercise the two service launchers with Android API doubles. They cannot validate hardware, Android linking, SELinux access or playback. Once the checks pass and a build is authorized, run:

```sh
bash scripts/build.sh /mnt/lineage
```

Each invocation records the resolved manifest and kit revision in a unique folder below `$HOME/results`. Override the parent with `RESULTS_DIR=/absolute/path`. Use a clean kit commit so the recorded revision describes the scripts. `build.sh` checks the lock before patching, applies the normal series, selects `lineage_RMX2061` / `userdebug`, and checks the lock again after `breakfast`. Keep other projects free of downstream edits and review `source-status.txt` before trusting any output.

The script validates the build graph, runs `check-vintf-all` with kernel inputs, and checks the packaged recovery and OTA layout. Use only one optional mode at a time:

```sh
bash scripts/build.sh /mnt/lineage --vintf-only
bash scripts/build.sh /mnt/lineage --recovery-only
bash scripts/build.sh /mnt/lineage --diagnostics
bash scripts/build.sh /mnt/lineage --signing-inputs
```

`--signing-inputs` requires a clean kit commit. It builds the private target-files and host tools archives instead of an install ZIP. It enables the RMX2061 signing profile, which omits development AVB flag overrides and the extra recovery certificate. Use a dedicated checkout for this profile. No release keys are needed during compilation. See the [builder quick start](BUILDER.md) and [signing review](SIGNING.md).

For incremental builds keep the checkout and `out/` on persistent storage. Do not re-sync or clean between ordinary builds of the same lock. Default concurrency is 12 jobs. Example for a 16-core, 64 GiB host:

```sh
export CCACHE_DIR="$HOME/.cache/ccache"
ccache -M 32G
BUILD_JOBS=16 USE_CCACHE=1 bash scripts/build.sh /mnt/lineage
```

From a completed full run directory, use `sha256sum -c SHA256SUMS` on Linux or `shasum -a 256 -c SHA256SUMS` on macOS. From the kit, use `python3 scripts/verify-build.py /path/to/rom.zip` and `python3 scripts/check_recovery.py /path/to/recovery.img`. These are structural and integrity checks. Independently verify signatures and test hardware before distribution. Only successful runs are candidates for review.
