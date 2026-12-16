# OnePlus 16 (COS17) → Realme GT2 Pro (`RMX3301` / `216AC`) Porting Playbook

This playbook documents **every active stage** in `scripts/`, why each patch exists, what to watch out for when a **new OnePlus 16 ColorOS 17 OTA** is released, and how to verify everything before flashing.

---

## 1. Prerequisites on Host

Outside this git repository (in the parent workspace `/run/media/eslam/linux/rom/`):
- `v2/10_donor/images/` — extracted **new OnePlus 16 OTA** partition images (`system.img`, `system_ext.img`, `product.img`, `my_product.img`, `my_stock.img`, `my_region.img`, `my_carrier.img`, `my_manifest.img`, `my_bigball.img`, `my_engineering.img`, `my_heytap.img`, `odm.img`, `vendor.img`, etc.).
- `v2/20_target/images/` — **GT2 Pro stock (`RMX3301_11.H.19`)** physical & hardware partitions (`boot.img` / WildCustom kernel `5.10.236-v3.3-HZ250`, `vendor_boot.img`, `dtbo.img`, `recovery.img`, `odm.img`, `odm_dlkm.img`, `vendor.img`, `vendor_dlkm.img`, `vbmeta*.img`).
- `tools/` — `mkfs.erofs`, `fsck.erofs`, `extract.erofs`, `aapt2`, `zipalign`, `apksigner`, `apktool_3.0.3.jar`, `avbtool.py`, `secilc`, `platform-tools/{adb,fastboot}`, and `tools/keys/rro_testkey.jks` (or your signing key).

---

## 2. Stage Execution Order (for a New Donor OTA)

### Phase A — Base Layout & Kernel (`00` → `20`)
| Stage | Script | Purpose |
|---|---|---|
| `00` | `stage00_inputs.py` | Record SHA-256 of donor OTA, GT2 stock images, kernel, recovery (`00_inputs/SHA256SUMS`, `docs/INPUTS.md`). |
| `10` | `stage10_base.py` | Populate `v2/30_tree/` for the 9 repacked EROFS partitions and stage unmodified donor images. |
| `20` | `stage20_boot.py` | Pin `vendor_boot` + dedupe `vendor_dlkm` `modules.load` (`376 → 373`) to match WildCustom `5.10.236 v3.4 HZ250` KMI CRCs (`45,848` symbols, 0 mismatch). |

### Phase B — Display, Region, Charging, Sensors, Camera, Audio/Perf (`30` → `86`)
| Stage | Script | Root Cause & Fix |
|---|---|---|
| `30` | `stage30_display.py` | Restores GT2 `samsung1024` calibration (`min="4"`), LTM→AD/HQV/DPP, removes `globalLTM`, caps refresh rate at `120 Hz` (no donor 144/165/185 modes), restores GT2 EyeProtect & smart resolution (`1440x3216` / `1080x2412`). See `DISPLAY_AUDIT.md`. |
| `31` | `stage31_system_patch.py` | Patches `oplus-services.jar` inside `v2/50_patches/system.img` (`color_mode` `303`/`307 → 256`, keeps `301`), refreshes DEX SHA1/Adler, regenerates `.fsv_meta` fs-verity. See `COLOR_MODE_303_FIX.md`. |
| `40` | `stage40_fingerprint.py` | Restores face unlock + live wallpaper features (AOD/lockscreen extras stay deleted). |
| `50` | `stage50_region.py` | Sets `EUEX_all` region identity + EU LockAssistant endpoints. See `REGION.md`. |
| `60` | `stage60_charging.py` | Smooths thermal charging cliffs (`~500 mA` steps), keeps Smart/AI Charge OFF (GT2 kernel lacks `ai_cv_curve`/`ai_cv_fc_thresh`), applies warm-limit patch to `dtbo.img`. See `CHARGING_AUDIT.md`. |
| `65` | `stage65_extras.py` | Removes donor Plus-Key prop/feature, restores GT2 `sensors.ssc.so` (32-bit) & `oplus_sensor_ssr`. See `SENSORS_AUDIT.md`. |
| `70` | `stage70_camera.py` | Restores GT2 `OplusCamera 5.020.849` + GT2 camera libs/configs, removes donor camera APEXes. See `OP16_CAMERA.md`. *(Note: `stage71..73` were experimental OP16 camera studies.)* |
| `80` | `stage80_audio_conn.py` | Restores GT2 mixer paths, Type-C qssi fix, NFC/GPS/BT/telephony alignment. See `REMAINING_AUDIT.md`. |
| `85` | `stage85_perf.py` | Fixes `zram` selector recursion, keeps `disable_backpressure=1` + `skiagl` + `predict_hwc=0`. See `PERFORMANCE_AUDIT.md`. |
| `86` | `stage86_vendor.py` | Aligns vendor thermal levels, codecs, and `public.libraries` to GT2 stock. See `VENDOR_AUDIT.md`. |

### Phase C — Framework, SystemUI & Native Bridges (`87` → `102`)
| Stage | Script | Root Cause & Fix |
|---|---|---|
| `87` | `stage87_fingerprint_hbm.py` | `SystemUI` DEX patch (`isDisableAppDimLayer→false`, `UiMech.initWindow` dim-layer NOP) fixing full-screen HBM flash on fingerprint auth; re-signs `SystemUI.apk`. See `FINGERPRINT_HBM_FIX.md`. |
| `88` | `stage88_bake_tweaks.py` | Bakes WCNSS 5G/BT-coex INI keys, `gt2pro_flashd`, `gt2pro_runtime.sh`, `gt2pro_dpi_watch.sh`, `oplus_carrier_config.xml`. See `MODULE_BAKE.md`. |
| `89` | `stage89_fp_brightness_zero.py` | `SystemUI` `UiMech.updateScreenBrightness` (`if-ge → if-gez`) eliminating stuck-at-zero brightness after FP unlock. |
| `91` | `stage91_softap_patch.py` | `oplus-wifi-service.jar` DEX (`isSoftapInOnly2GRegion→false`, `'2G'→'5Gband1'`) + `.fsv_meta`. |
| `92` | `stage92_contextualsearch.py` | `services.jar` `ContextualSearchManagerService.enforcePermission → return-void` + `.fsv_meta`. |
| `93` | `stage93_abc_shortterm.py` | `services.jar` `ShortTermModel.set → return-void` (prevents auto-brightness learning transient FP lux). |
| `95` | `stage95_fingerprint_overlays.py` | Moves 22 `SystemUIFingerprintRes*` overlays from `my_product/overlay` → `product/overlay` (donor OMS only scans `product/overlay`). |
| `97` | `stage97_apollo_direct_bl.py` | Sets `display_apollo_list.xml` PCC coefficients `5..2848` to `1.00000` so brightness always uses direct `HWPeripheralDRM::SetPanelBrightness` (`stage94` superseded). |
| `98` | `stage98_phone_screenlayout_and_dpi.py` | Clamps `WindowContainer.computeScreenLayout` to `0x22` (`NORMAL\|LONG_YES`) at `>= 480dp`; sets `STATE_DIR=/data/local/tmp/gt2pro_tweaks`. |
| `99` | `stage99_native_dual_flash.py` | Compiles `50_patches/bake_src/dual_flash/` into `SystemUI` (`DualFlashNative` + `CircleToSearchNative` + `PowerMenuNative`) + SELinux genfscon for PM8350C LEDs. |
| `100` | `stage100_native_dolby_bridge.py` | Compiles C soundfx bridge `libaudiox_dolby_bridge.so` (`AudioX UUID → libswdap_v3_6.so`). |
| `101` | `stage101_dolby_service_bridge.py` | Compiles/signs `DolbyServiceBridge.apk` (`system_ext/priv-app/`) proxying `com.oplus.dolbyeffect.controlservice.START → AudioxService`. |
| `102` | `stage102_ota_port_card.py` | Compiles/signs `OplusOtaStub.apk` (`com.oplus.ota.MAIN` About device card). |

### Phase D — HAL V2, Thermal, Vibrator/O-Haptics, DPI 480, Bypass Charging (`103` → `117`)
| Stage | Script | Root Cause & Fix |
|---|---|---|
| `103` | `stage103_game_hal_v2.py` | Transplants donor `gameopt` V2, `performance` V5, `gameinference` (+ SELinux types/contexts), and donor `vendor.oplus.hardware.vibrator-service` + `8116` waveforms (disabling conflicting GT2 `vendor.qti` vibrator). See `GAME_HAL_V2.md`. |
| `104` | `stage104_bootfix.py` | Restores GT2 `odm/lib64/libui.so` + intentional `precompiled_sepolicy` `.sha256` mismatch so `secpolicyd` compiles CILs cleanly at boot. |
| `106` | `stage106_vndk_shadow_bootfix.py` | Removes `vendor/lib64/{libcutils,libprocessgroup}.so` and `odm/lib64/libtinyxml2.so` VNDK-shadowing leftovers (`stage105` superseded). |
| `109` | `stage109_a17_inplace_soname.py` | Plants 10 donor A17 shared libs in `odm/lib64` under equal-length `*17.so` names with in-place ELF64 `.dynstr` `DT_NEEDED`/`DT_SONAME`/`VERNEED` patching (`stage107`/`108` superseded). |
| `110` | `stage110_gtmode_privapp.py` | Moves `GTMode` to `my_product/priv-app/GTMode` + `privapp-permissions-com.oplus.gtmode.xml`. |
| `111` | `stage111_hyperchg_config.py` | Adds `odm/firmware/fastchg/216AC/charging_hyper_mode_config.txt` for charger V12 HAL. |
| `112` | `stage112_gt_thermal_and_zram_lz4.py` | Smooths GT Mode `thermal_cpulevel` `1..9` & `thermal_gpulevel` `1..3` in `sys_thermal_control_config_gt.xml`; prefers `lz4` in `init.kernel.post_boot-taro.sh`. |
| `113` | `stage113_vibrator_8151_fix.py` | 4-byte branch patch `@ 0x101b8` in `odm/bin/hw/vendor.oplus.hardware.vibrator-service` mapping GT2 `vibrator_type=8151 → VibratorType 5` (`8116` 88 `def_style` + 22 `soft_style` waveforms). **Note:** check offset if donor `vibrator-service` binary changes! |
| `114` | `stage114_extrasmall_dpi480.py` | Builds static RRO `Gt2ExtraSmallDisplayOverlay.apk` (`--package-id 0x80` so `mAppAsLib=0` preserves `Settings.apk` `0x7f` IDs; `:settings:show_fragment_title_resid=2132094309` = `0x7f152d65`), sets 5-step `screenzoom` (`480..720` QHD / `360..540` FHD), patches `services.jar` (`DisplayContent.setForcedDensity`) & `oplus-services.jar` (`OplusResolutionSwitchImpl`, `DisplayContentExtImpl`) so `480dp` persists across reboots. |
| `115` | `stage115_bypass_charging_dtbo.py` | Injects empty boolean `oplus,plc_support` into `/fragment@42/__overlay__` of `v2/50_patches/dtbo.img` + AVB re-signs, enabling Bypass Charging (`/sys/class/oplus_chg/common/plc`). |
| `116` | `stage116_vibrator_ohaptics_ringtone.py` | Adds `oplus.hardware.vibrator_oplus_v1` in `oplus.feature.android.xml` (routes RichTap `.he` via `IOplusVibrator` → `/dev/awinic_haptic` in `qcom-hv-haptics.ko`), disables `oplus.software.audio.haptic_channel_support` (fixes silent incoming calls in Ring & Vibrate modes), and maps all `280` missing `effect_waveform.xml` IDs in `effect_waveform_override.xml` to `8116` waveforms. |
| `117` | `stage117_remove_tweaks_and_relax_watch.py` | Removes `system_ext/priv-app/GT2ProTweaks`, removes dead `gt2pro_reboot_req` poll, relaxes `gt2pro_dpi_watch.sh` to `sleep 15` (screen-on) / `sleep 60` (screen-off). |

---

## 3. Critical Rules When Updating to a Newer OnePlus 16 OTA

1. **Always check DEX method patterns/offsets** for `system.img` (`stage31`, `91`, `92`, `93`, `98`, `114`) and `SystemUI.apk` (`87`, `89`, `99`). Never ignore failed assertions; inspect `smali` in the new donor JAR/APK if a signature shifts.
2. **Never modify & re-sign `Settings.apk`** (`sharedUserId="android.uid.system"`). Use static RROs in `product/overlay/` with **`--package-id 0x80`** (never default `0x7f`, otherwise `AssetManager2` `mAppAsLib=1` remaps `Settings.apk` `0x7fxxxxxx` IDs to `0x0fxxxxxx` and crashes `DisplaySettingsFragment`).
3. **Never re-run `stage105` / `stage107` / `stage108`** — use `stage106` + `stage109` (`*17.so` in-place SONAME renaming in `odm/lib64`) so VNDK v32 `vendor/lib64` & `SurfaceFlinger`/`composer`/USB are never shadowed.
4. **If donor `odm/bin/hw/vendor.oplus.hardware.vibrator-service` changes**, verify `VibratorType` mapping for `vibrator_type == 8151` (`stage113`) via `objdump` / `llvm-objdump` before patching `0x101b8`.
5. **Run all `--check` scripts + repack + `testzip()`** before flashing:

```bash
for s in v2/scripts/stage31_system_patch.py v2/scripts/stage60_charging.py \
         v2/scripts/stage85_perf.py v2/scripts/stage91_softap_patch.py \
         v2/scripts/stage92_contextualsearch.py v2/scripts/stage93_abc_shortterm.py \
         v2/scripts/stage97_apollo_direct_bl.py v2/scripts/stage98_phone_screenlayout_and_dpi.py \
         v2/scripts/stage111_hyperchg_config.py v2/scripts/stage112_gt_thermal_and_zram_lz4.py \
         v2/scripts/stage113_vibrator_8151_fix.py v2/scripts/stage114_extrasmall_dpi480.py \
         v2/scripts/stage115_bypass_charging_dtbo.py v2/scripts/stage116_vibrator_ohaptics_ringtone.py \
         v2/scripts/stage117_remove_tweaks_and_relax_watch.py; do
    python3 "$s" --check
done

TMPDIR=/var/tmp python3 v2/scripts/stage90_package.py
```
