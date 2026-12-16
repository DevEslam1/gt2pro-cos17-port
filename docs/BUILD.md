# v2 BUILD — OnePlus 16 17.0.1.201 → Realme GT2 Pro (RMX3301 / ferrarri)

Status: display + region + camera rebuilt from stock data; full image set and
flashable zip produced by `v2/scripts/stage90_package.py`.

## Pipeline

| stage | script | what it owns |
|-------|--------|--------------|
| 00 | `stage00_inputs.py` | sha256 of both OTAs, donor/target images, kernel, recovery → `v2/00_inputs/SHA256SUMS`, `v2/docs/INPUTS.md` |
| 10 | `stage10_base.py` | lays out `v2/30_tree` (9 repacked partitions) and copies the unmodified donor images |
| 31 | `stage31_system_patch.py` | color-mode 303 dex patch + fs-verity meta regen, repacked system — see `COLOR_MODE_303_FIX.md` |
| 30 | `stage30_display.py` | GT2 panel calibration, brightness table (`min="4"`), LTM config, Apollo/CWB props, VRR + refresh-rate cap at 120 Hz, EyeProtect, color-mode flags, resolution default — see `DISPLAY_AUDIT.md` |
| 50 | `stage50_region.py` | `EUEX_all` identity + EU LockAssistant endpoints — see `REGION.md` |
| 60 | `stage60_charging.py` | smoothed thermal cliffs (VOOC/SVOOC/PD/QC), smart/AI charge default OFF, dtbo warm patch — see `CHARGING_AUDIT.md` |
| 20 | `stage20_boot.py` | vendor_dlkm dedupe + vendor_boot pin (WildCustom 3.4 KMI, full CRC closure) — see `KERNEL.md` |
| 40 | `stage40_fingerprint.py` | face/live-wallpaper features restored |
| 65 | `stage65_extras.py` | Plus-Key prop/features removed (hidden in Settings), sensor stack aligned to GT2 stock — see `SENSORS_AUDIT.md` |
| 80 | `stage80_audio_conn.py` | mixer/vibrator stock restore + Type-C qssi fix — see `REMAINING_AUDIT.md` |
| 70 | `stage70_camera.py` | GT2 `OplusCamera 5.020.849`, GT2 camera libs/configs, donor camera APEXes removed |
| 90 | `stage90_package.py` | rebuilds EROFS images (UUID-stable), stubs, copies stock images/physical images, checks super budget, assembles the zip |

## Partition map

Repacked from `v2/30_tree` (EROFS, `-zlz4hc,12 -C 16384`):

```
my_manifest  my_region  my_carrier  system_ext  my_product  my_stock  product  odm  vendor
```

Stock images passed through:

| partition | source |
|-----------|--------|
| `system` | donor OTA + stage31 color-mode patch (`v2/50_patches/system.img`) |
| `my_bigball`, `my_engineering`, `my_heytap` | donor OTA (`v2/10_donor/images`) |
| `vendor_dlkm` | GT2 stock OTA modules, `modules.load` deduped (`v2/50_patches/vendor_dlkm.img`, stage20) |
| `odm_dlkm` | GT2 stock OTA (`v2/20_target/images`) |
| `boot` | `kernels/wild-510/out/boot_wild_custom_v3.4_hz250.img` (WildCustom 5.10.236 v3.4 Full LTO, SukiSU+SuSFS, `MODULE_FORCE_LOAD` off) |
| `vendor_boot` | GT2 stock OTA (CRC-closed set with stock vendor_dlkm, stage20) |
| `vbmeta`, `vbmeta_system`, `vbmeta_vendor` | GT2 stock OTA |
| `dtbo` | GT2 stock OTA + charging warm-limit patch (`v2/50_patches/dtbo.img`, stage60) |
| `recovery` | `OrangeFox-R12.1_A17_ColorOS-ferrarri.img` |

Empty stubs: `my_company`, `my_preload`.

## Super layout

* `supersize` 11,274,289,152 B, group limit 11,270,094,848 B.
* The installer builds super with `lpmake` directly to `/dev/block/by-name/super`,
  then `bootctl set-active-boot-slot 0` + `avbctl disable-verity/verification`.
* Needs ≥ 10 GiB free on `/data` (images are extracted there first).

## Outputs

* `ColorOS17.0.1.201_RMX3301_GT2Pro_Port_v2.zip` — recovery flashable
  (OrangeFox/TWRP), plain STORED images.
* `v2/40_out/images/*.img` — same images for fastbootd (`flash_gt2pro_linux.sh`
  style: flash `boot/dtbo/vendor_boot/recovery/vbmeta*` + rebuild super from the
  logical images).
* `v2/40_out/SHA256SUMS` — every image plus the zip.

## Flashing

Recovery:

1. Copy the zip to the phone / OTG.
2. Boot OrangeFox R12.1 A17 (`fastboot boot OrangeFox...img` or the installed one).
3. **Format Data** if coming from a different ROM, then Install → pick the zip.

Fastbootd: `boot/vendor_boot/dtbo/recovery/vbmeta*` first, then the 17 logical
images. `vbmeta` flashing must use `--disable-verity --disable-verification`
(or rely on the installer's `avbctl`).

## Verification after boot

```bash
getprop ro.oplus.image.my_region.type                 # EUEX_all
getprop persist.brightness.apollo                      # 1
getprop persist.oplus.display.minifps.normalize        # true
grep -c 'min="827"' /my_product/vendor/etc/display_brightness_config_samsung1024.xml   # 0
grep -c globalLTM /my_product/vendor/etc/multimedia_display_feature_config.xml        # 1
dumpsys SurfaceFlinger | grep -i 'refresh\|mode'       # 60/90/120 only
dumpsys package com.oplus.camera | grep versionName    # 5.020.849
settings get secure oplus_customize_screen_resolution_adjust   # 1
```
