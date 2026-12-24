# Source provenance and reproducibility

The tested RMX2061 Android 17 ROM (Android incremental ID `1797977230`) corresponds to kit commit `00fdf80897ba50c27669fc9b9e60d1442f9ed17b`. Retrieve its original source lock with `git show 00fdf80:build/lineage-24.0.lock.xml`.

The [community lock](../manifests/lineage-24.0.lock.xml) retains 1,245 of the 1,247 original commit pins. The [device subset](../manifests/RMX2061.xml) derives from [realme-atoll/RMX2061-manifest](https://github.com/realme-atoll/RMX2061-manifest/tree/9d4d1eb2b0aa9bdfc28652efd6e43f01bf9e81f8). The platform comes from [LineageOS](https://github.com/LineageOS/android/tree/lineage-24.0) and [AOSP](https://android.googlesource.com/).

## Pristine mirrors

**Private review status:** the organization names are reserved. The original device history includes compiled kernels and device trees under `prebuilt/`. Two common-tree media XMLs and two QTI init scripts carry proprietary notices. The kernel history includes legacy firmware, and `drivers/staging/fw-api/hw/qca6390/v1/tlv_tag_def.h` contains conflicting distribution language. Keep these histories local until permissions are verified. The `--upstream` option explicitly selects the original hosts for these three projects without changing a single pin. If a commit disappears, use the verified local archives; do not switch to a moving branch.

The three `community` projects use their original repository names. Preserve upstream commits, branches, copyright headers and attribution. Import only reviewed history into the community organization. Keep all downstream changes in this kit. Never force-sync upstream or push a patched working tree into a mirror. Keep prior released pins reachable when adding new versions.

| Source | Original tested revision | Community input commit |
| --- | --- | --- |
| [Device](https://github.com/realme-atoll/android_device_realme_RMX2061) | `bc8b8d955616389a230fa9cd0719d972047f0a71` | Same (`lineage/24.0`) |
| [Common](https://github.com/realme-atoll/android_device_realme_sm7125-common) | `1cf1e040622923dab9ad4a2ca88ad51926c3fcc4` | `f8ac852ddc1a87dcfa0370f71c3483256df94cc9` (`android/17`) |
| [Kernel](https://github.com/realme-atoll/android_kernel_realme_sm7125) | `04ad0adf3c117161271f10bcfd1ad405e3a3cf0a` | `0edce72ff551839d0008e684770c64ea82d55a63` (`android/17`) |

The common and kernel pins stopped fetching upstream. Their original shallow snapshots retained the Git objects at the tips but lacked full parent history. The two `0000` patches are text diffs from reachable commits to those exact archived trees. The source files and modes are restored, not the missing ancestry or commit IDs. Both baseline merge commits were authored by Nikhil Suryavanshi. Retain attribution to all original contributors.

[Baseline checks](../tests/check_baseline.py) verify the original restored trees and six tested fixes first. A second set of tree IDs covers the subsequent thermal HAL, kernel USB monitor, Dolby service and signing-profile changes. The common tree is also checked immediately before the signing conditional. `--tested-only` checks the preserved four-project snapshot without the new patches. These checks cannot guarantee a byte-identical signed ROM: timestamps, toolchains, signing material and kernel local-version metadata can vary. An independent Linux build and hardware retest are still required.

The signing profile also changes the device product makefile to select the [community OTA feed](OTA.md). Baseline verification checks the original device tree after its two tested patches, then checks the tree with the conditional feed setting separately.

The USB patch adapts the [Realme Android R project 19721 reader](https://github.com/realme-kernel-opensource/realme_6pro_7pro_8pro_X2-AndroidR-kernel-source/blob/14ebd408cef784a3f60ba52d0892b46fe85e1a5a/drivers/power/oppo/charger_ic/oplus_battery_msm7125_R.c#L10615-L10753) from before kernel change `1a320ce99ba7`. It uses the existing Oplus NTC table and divider definitions in `op_charge.h`. It changes sampling error handling and recovery independently of the vendor charging limits. The Dolby patch uses the [pinned Codec2 HIDL service defaults](https://github.com/LineageOS/android_frameworks_av/blob/a4cbc7eac824fcf845a8115d23b76807e94fa8d3/media/codec2/hal/hidl/1.0/utils/Android.bp) and replaces only the launcher modules. Both proprietary stores remain external.

## External inputs

The other three device dependencies are [RMX2061 vendor](https://github.com/realme-atoll/android_vendor_realme_RMX2061), [SM7125 vendor](https://github.com/realme-atoll/android_vendor_realme_sm7125-common) and [Dolby](https://github.com/realme-atoll/hardware_dolby). The sync fetches proprietary inputs externally at pinned revisions. Their availability and rights are independent of this kit. Do not upload copies, LFS objects or extracted device files here. Document and verify blob sources, licenses and reproducible extraction before redistribution or upstream submission.

## Licensing

See [LICENSE](../LICENSE) and [NOTICE](../NOTICE). Existing files and patches follow applicable upstream terms. Respect the kernel's `COPYING` and per-file licenses. Any binary publication needs the complete corresponding kernel source including configuration, patches and build scripts. Preserve the kernel configuration actually used, not just `atoll_defconfig` (the input selected by the common tree). Verify historical prebuilt objects and license notices in each proposed public ref before publication.
