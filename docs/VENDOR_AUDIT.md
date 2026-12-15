# v2 VENDOR AUDIT — compatibility with the port

Method: full inventory + hash comparison of `v2/30_tree/vendor` (3,808
files) against GT2 stock vendor (3,803 files), plus VINTF/SELinux/HAL
review against the donor COS17 framework in `system_ext`/`my_product`.
The device ran this vendor lineage for months (old port), so the bar is:
keep what is device-proven, restore only what is demonstrably wrong for
GT2 hardware.

## Inventory summary

* **0 GT2 files missing** in the port vendor.
* **5 extra files**, all permission declarations in `etc/permissions`
  (fingerprint + NFC ×3 + mifare). GT2 declares the same features from
  odm/my_product; duplicates are harmless unions. Kept.
* **210 differing files**, grouped below.

## Kept (device-proven transplanted stack — do not "restore" blindly)

The graphics/camera/audio HAL ecosystem is NE2210-derived (same
SD8-Gen1/Adreno730 platform), paired with GT2 odm/my_product configs
by the port author and **proven on this device**:

* Display: `vendor.qti.hardware.display.allocator-service`,
  `composer-service`, `graphics.mapper@4.0-impl-qti-display`, EGL/Vulkan
  ICDs (`libEGL_adreno`, `vulkan.adreno`, …), `libgralloccore`, `libgsl`.
* Camera: `camera.qcom.so`, `com.qti.chi.override`, eis/stats nodes,
  camx feature2 libs (×~70 lib+lib64).
* Audio: `audio.primary.taro.so`, AGM/PAL libs.
* GPU firmware: `a730_zap.*`, `a710_*`, `a662_*`, `a650_*`, `a610_*`,
  `evass*`, `CAMERA_ICP.*`, `vpu20_4v.mbn` (NE2210 builds; same SoC
  generation, GPU/composer initialised fine on-device for months).
* `wpa_supplicant` (NE2210 build; same qca6490 Wi-Fi).
* `lib/vndk/libstagefright_omx.so` (pairs with the transplanted media stack).

Reverting any of these to GT2-stock wholesale would create an
*untested* cross-version pairing with the COS17 framework/HWC — the
current combination is the one the hardware has been running.

## Kept (deliberate author fixes, verified present)

* Init: missing-binary services disabled (`mstatdaemon`, `qapeservice`,
  `vendor_flash_recovery`, one wlan service), UFS debug script exec
  commented, BFQ scheduler writes replaced by the post_boot SSG block,
  dalvik heapgrowthlimit block commented (props now own it).
* SELinux: `vendor_sepolicy{,_debug}.cil` + `vendor_file_contexts`
  additions (enforcing, 0 AVCs live-verified on the old port).
* `build.prop`: usb_offload=false (Type-C fix), `use_vulkan=false`
  (skiagl fix), oplus dalvik props, `disable_backpressure=1` (stage85).
  Vendor fingerprint/date strings are NE2210-build identity — cosmetic.
* Audio: Type-C policy transforms (all 3 variants after stage80),
  volume-curve additions in `audio_policy_volumes.xml`.
* Wi-Fi cfg power additions; perf `targetresourceconfigs.xml` slash fix;
  post_boot sched/VM tuning (stage85 audit).
* `etc/passwd`/`etc/group` additions for the added services.

## Restored to GT2 stock (stage86) — demonstrably wrong for GT2 hardware

* `etc/display/thermallevel_to_fps.xml`: FPS caps at thermal levels
  5–9 had been raised (90→120, 60→90), undermining the odm thermal
  gear protection (which already governs game FPS by tempGear).
* `etc/media_codecs.xml`, `media_codecs_taro.xml`,
  `media_codecs_cape.xml`: donor limits inflated past GT2 venus
  capability (blocks-per-second ×100, frame-rate to 960). Codec name
  sets were already identical (13/13); limits restored.
* `etc/media_cape/video_system_specs.json`: restored with the above
  (the taro sibling was already stock-identical).
* `etc/public.libraries.txt`: removed dangling `libaiboost.so` /
  `libaiboost_llm.so` declarations (libraries not present in the image).

## VINTF / framework compatibility

* All files under `vendor/etc/vintf/manifest/` are byte-identical to
  GT2 stock (asserted in stage86 `--check`). Split manifests: sensors
  multihal@2.1, thermal@2.0, etc. Frozen HIDL/AIDL versioning plus the
  transplanted newer system-side clients (charger V12 lives in odm)
  satisfied the donor framework at boot on-device (old port), with
  SELinux enforcing and 0 targeted AVCs.

## Kernel/user-space ABI

* Vendor userspace links the GT2-stock kernel module ecosystem;
  CRC closure of the whole module set (vendor_boot ramdisk +
  vendor_dlkm) against the shipped WildCustom v3.3 kernel was proven
  in stage20 (45,848 imports, 0 unresolved, 0 mismatches). The vendor
  HAL binaries above run against those modules on-device today.

## On-device verification still recommended

```bash
getprop ro.vendor.build.fingerprint          # NE2210 identity (cosmetic)
lshal 2>/dev/null | grep -iE "error|dead"    # no dead HALs
service check vendor.qti.hardware.display.composer-service
service check camera.provider@2.4-service    # name may vary on COS17
dumpsys media.codec | grep -i error          # codec HAL spot-check
logcat -s servicemanager:V watchdog:V | grep -i "could not find" | head
```
