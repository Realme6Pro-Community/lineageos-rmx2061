# Maintainer release procedure

Releases belong to `Realme6Pro-Community/lineageos-rmx2061`. The [Dolby OTA test](https://github.com/Realme6Pro-Community/lineageos-rmx2061/releases/tag/rmx2061-24.0-1798409652) is an experimental prerelease for validating the first network update. Hardware qualification and rollback testing remain open. Keep test results separate from stable release claims.

## Source preview

1. Review the complete history of every proposed public branch, including author identities, notices, attribution and historical prebuilts. Resolve missing permissions before making that ref public. Keep the previous build archive private. Publish only approved mirror refs. Never push all local refs indiscriminately.
2. Check that all three mirror pins are fetchable without a maintainer account. Validate both manifests and patch application on a fresh Linux checkout without private fallback data. Review the [baseline record](SOURCES.md) if the source trees differ.
3. Run local tests and CI, check relative links, document the support matrix and update the changelog. Tag the reviewed commit and keep each published tag immutable. Clearly mark a source-only preview as such.

## Binary prerelease gates

- Clear redistribution rights for every included binary, including vendor and Dolby components. Make corresponding kernel source, exact configuration, toolchain details, patches and scripts accessible with the release. Retain upstream licenses and notices.
- Follow the [trusted builder workflow](BUILDER.md), [signing review](SIGNING.md) and [LineageOS signing guide](https://wiki.lineageos.org/signing_builds/). Protect private keys and verify offline backups. Generate signed target files and derive the matching OTA and recovery from those files. Validate APK/APEX keys, OTA signature, recovery trust, AVB policy and vendor security patch claims. `build.sh` never uses release keys.
- Test the **final signed** package, clean install, upgrade, firmware preconditions, key transition and rollback on hardware. Complete the [test matrix](TESTING.md). Update installation and recovery instructions for the exact release. Record limitations and a maintenance contact.
- Check `scripts/verify-build.py` and `scripts/check_recovery.py`, independently verify signatures, inspect partition contents, and verify the cutout and lights-service fixes in the packaged images. Confirm no BOOTDIAG code. Hash files after signing; authenticate the checksum list with a separate release signature. Keep logs, backups and private material outside the asset directory.

## GitHub CLI — after approval only

Use a reviewed existing tag, e.g. `v24.0.0-alpha.1`. In a clean staging directory containing only approved files, set `TAG` and `ROM` to the actual values. This example **creates a remote draft**; do not run while staging locally.

```sh
gh release create "$TAG" --repo Realme6Pro-Community/lineageos-rmx2061 \
  --verify-tag --draft --prerelease --title "LineageOS 24.0 for RMX2061 — $TAG (unofficial)" \
  --notes-file release-notes.md "$ROM" recovery.img SHA256SUMS SHA256SUMS.sig manifest.xml
```

The notes should list device and firmware requirements, upgrade and rollback routes, signing-certificate fingerprint, verification instructions, corresponding source link, changes, risks and known issues. Review the staged files manually before a separate publication decision. Advertising a published asset in the [update feed](OTA.md) requires a separate review.
