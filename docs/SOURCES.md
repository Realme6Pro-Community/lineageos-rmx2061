# Source provenance and reproducibility

Build 09's original build record identifies kit `f133315c133b0d46449dce5bcea9313d01437ddb`. After correcting Git attribution, the identical tree in this repository is `b64bd798d9cf133be885766f1ea95abda7062ef1`. Retrieve its lock with `git show b64bd79:build/lineage-24.0.lock.xml`.

The [community lock](../manifests/lineage-24.0.lock.xml) retains 1,245 of the 1,247 original commit pins. The [device subset](../manifests/RMX2061.xml) derives from [realme-atoll/RMX2061-manifest](https://github.com/realme-atoll/RMX2061-manifest/tree/9d4d1eb2b0aa9bdfc28652efd6e43f01bf9e81f8). The platform comes from [LineageOS](https://github.com/LineageOS/android/tree/lineage-24.0) and [AOSP](https://android.googlesource.com/).

## Pristine mirrors

**Private review status:** the organization names are reserved. The original device history includes compiled kernels and device trees under `prebuilt/`. Two common-tree media XMLs and two QTI init scripts carry proprietary notices. The kernel history includes legacy firmware, and `drivers/staging/fw-api/hw/qca6390/v1/tlv_tag_def.h` contains conflicting distribution language. Keep these histories local until permissions are verified. The `--upstream` option explicitly selects the original hosts for these three projects without changing a single pin. If a commit disappears, use the verified local archives; do not switch to a moving branch.

The three `community` projects use their original repository names. Preserve upstream commits, branches, copyright headers and attribution. Import only reviewed history into the community organization. Keep all downstream changes in this kit. Never force-sync upstream or push a patched working tree into a mirror. Keep prior released pins reachable when adding new versions.

| Source | Build 09 original commit | Community input commit |
| --- | --- | --- |
| [Device](https://github.com/realme-atoll/android_device_realme_RMX2061) | `bc8b8d955616389a230fa9cd0719d972047f0a71` | Same (`lineage/24.0`) |
| [Common](https://github.com/realme-atoll/android_device_realme_sm7125-common) | `1cf1e040622923dab9ad4a2ca88ad51926c3fcc4` | `f8ac852ddc1a87dcfa0370f71c3483256df94cc9` (`android/17`) |
| [Kernel](https://github.com/realme-atoll/android_kernel_realme_sm7125) | `04ad0adf3c117161271f10bcfd1ad405e3a3cf0a` | `0edce72ff551839d0008e684770c64ea82d55a63` (`android/17`) |

The common and kernel pins stopped fetching upstream. Their original shallow snapshots retained the Git objects at the tips but lacked full parent history. The two `0000` patches are text diffs from reachable commits to those exact archived trees. The source files and modes are restored, not the missing ancestry or commit IDs. Both baseline merge commits were authored by Nikhil Suryavanshi. Retain attribution to all original contributors.

[Baseline checks](../tests/check_baseline.py) compare the restored trees and the result of applying the six regular fixes against Build 09's recorded source diffs. This cannot guarantee a byte-identical signed ROM: timestamps, toolchains, signing material and kernel local-version metadata can vary. An independent Linux build and hardware retest are still required.

## External inputs

The other three device dependencies are [RMX2061 vendor](https://github.com/realme-atoll/android_vendor_realme_RMX2061), [SM7125 vendor](https://github.com/realme-atoll/android_vendor_realme_sm7125-common) and [Dolby](https://github.com/realme-atoll/hardware_dolby). The sync fetches proprietary inputs externally at pinned revisions. Their availability and rights are independent of this kit. Do not upload copies, LFS objects or extracted device files here. Document and verify blob sources, licenses and reproducible extraction before redistribution or upstream submission.

## Licensing

See [LICENSE](../LICENSE) and [NOTICE](../NOTICE). Existing files and patches follow applicable upstream terms. Respect the kernel's `COPYING` and per-file licenses. Any binary publication needs the complete corresponding kernel source including configuration, patches and build scripts. Preserve the kernel configuration actually used, not just `atoll_defconfig` (the input selected by the common tree). Verify historical prebuilt objects and license notices in each proposed public ref before publication.
