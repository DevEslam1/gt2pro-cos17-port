# Realme GT2 Pro (`RMX3301` / `216AC` / `ferrarri`) — ColorOS 17 Port Patches & Fixes Guide

**Donor:** OnePlus 16 (`PYB110_17.0.1.201`, Android 17, SDK 37, CN01)  
**Target Stock:** Realme GT2 Pro (`RMX3301_11.H.19`, Android 15, SDK 35, EEA)  
**Kernel:** WildCustom v3.4 (`5.10.236`, HZ250, Full LTO, KMI-compatible with stock `vendor_boot` + `vendor_dlkm`)  
**Goal:** Full native port with **zero LSPosed / KernelSU modules required**.

---

## Quick Porting Architecture (`v2/`)

- `v2/00_inputs/` & `v2/10_donor/` & `v2/20_target/`: Source donor & stock images (`stage00_inputs.py`).
- `v2/30_tree/`: Unpacked writable partition trees (`my_product`, `my_stock`, `my_region`, `my_manifest`, `my_carrier`, `odm`, `product`, `system_ext`, `vendor`).
- `v2/50_patches/`: Patch artifacts, backups (`*.pre*`, `*.orig`), native source (`bake_src/`), patched `system.img`, `dtbo.img`, `vendor_dlkm.img`.
- `scripts/`: Reproducible, idempotent Python stage scripts (`stage00` -> `stage129`), most supporting `--check`.
- `v2/40_out/images/`: Final EROFS (`-d2 -zlz4hc,12`) + physical images for `fastbootd` / recovery zip (`stage90_package.py`).

---

## All Fixes & Root Causes (By Subsystem)

### 1. Boot, Kernel & Vendor Modules (`stage20_boot.py`)
- **Problem:** Donor `vendor_dlkm` / kernel mismatch breaks boot or modules fail CRC check.
- **Fix:**
  - Kept WildCustom v3.4 `boot.img` + stock GT2 `vendor_boot.img` + stock `vendor_dlkm.img` as a CRC-closed set (45,848 symbol imports, 0 unresolved/mismatch).
  - Deduped `modules.load` in `vendor_dlkm` (`376 -> 373` entries) with `CONFIG_MODULE_FORCE_LOAD` disabled (matching stock GT2).

### 2. Display, Gamma & VRR (`stage30_display.py`, `v2/docs/DISPLAY_AUDIT.md`)
- **Problem:** Donor ColorOS 17 carried 144/165/185 Hz refresh tables, wrong `samsung1024` gamma/brightness curves, LTM/AD/HQV/DPP flags, and missing `partial_refresh_ratios` / histogram keys caused a bootloop.
- **Fix:**
  - Restored GT2 `samsung1024` display panel calibration, `sa_backlight` 30-lux floor, smart resolution (`1440x3216` / `1080x2412`) ON by default.
  - Tuned COS17 VRR schema to GT2 values (`<= 120 Hz`, `timeout=4000`, `content_threshold=60`, `content_gap_ms=200`, `hw_nit_limit=30`), keeping parser-required `partial_refresh_ratios`/histogram keys.
  - Re-added `colormode_standard_support`, removed `dual_sensor_support`, kept `predict_hwc=0`, `game_default_frame_rate_override=60`, and COS17 `minifps.normalize=true`.

### 3. Screen Brightness Stuck at Zero After Reboot / Fingerprint Unlock (4-Layer Root Fix)
This was caused by **four** independent bugs interacting across `SystemUI`, `services.jar`, and `Apollo` display calibration:

1. **SystemUI Full-Screen HBM Dim Layer Flash (`stage87_fingerprint_hbm.py`, `v2/docs/FINGERPRINT_HBM_FIX.md`):**
   - Patched `SystemUI.apk` `classes4.dex` (`vh89.isDisableAppDimLayer -> false`) and `classes3.dex` (`UiMech.initWindow` dim-layer `goto -> nop`) to eliminate full-screen HBM flash during fingerprint auth.
2. **SystemUI FP Brightness Zero / `adj` Corruption (`stage89_fp_brightness_zero.py`):**
   - Patched `SystemUI.apk` `classes3.dex` (`UiMech.updateScreenBrightness` `if-ge -> if-gez` at `0x4CBF54`) to disable the FP brightness capture / 15-nit raise / restore cycle that left brightness stuck at `0`.
   - Note: `SystemUI.apk` is re-signed with `v2/50_patches/systemui-resign.keystore`.
3. **Auto-Brightness Short-Term Model Learning FP Lux (`stage93_abc_shortterm.py`):**
   - Patched `services.jar` (`v2/50_patches/system.img`) `classes2.dex` (`ShortTermModel.set -> return-void`) so auto-brightness never learns transient fingerprint-unlock lux dips while preserving manual slider adjustments (`setUserBrightness`).
4. **ApolloService Sync Brightness Calibration (`stage97_apollo_direct_bl.py`):**
   - Updated `display_apollo_list.xml` PCC coefficients (`5..2848`) to `1.00000` while preserving `isOpen=1`, `range=8191`, and stock GT2 `level`/`src_bl`/`real_bl` LUT so `ApolloService::NeedSyncBrightness` returns `false` and `BrightnessQueueConsumer` always uses direct `HWPeripheralDRM::SetPanelBrightness`.

> **Important rule for `services.jar` / `oplus-services.jar` / `oplus-wifi-service.jar` patches:**  
> Donor `system.img` enforces fs-verity metadata. Every `system.img` jar patch MUST refresh DEX `SHA1`/`Adler32` checksums, drop stale `oat`, regenerate fs-verity metadata (`fsverity` oracle-verified), and repack `system.img` via EROFS (`stage31`, `stage91`, `stage92`, `stage93`, `stage98`).

### 4. Fingerprint Styles Page Empty (`stage95_fingerprint_overlays.py`)
- **Problem:** Donor OMS overlay scanner does not scan `my_product/overlay`, leaving the Fingerprint Styles picker empty.
- **Fix:** Moved all 22 `SystemUIFingerprintRes` overlays from `my_product/overlay` to `product/overlay` and updated `product_fs_config` / `product_file_contexts`.

### 5. Dual LED Flash + Screen-Off `V` Gesture + Circle to Search (`stage99_native_dual_flash.py`)
- **Problem:** GT2 Pro has two PM8350C LED flash channels (`led:torch_0`, `led:torch_1`, `led:switch_0`). Donor `SystemUI` only drove 1 LED, had no dual-LED/brightness-slider/V-gesture support without LSPosed, and lacked Circle to Search long-press nav-handle hooks.
- **Fix (`v2/50_patches/bake_src/dual_flash/`):**
  - Compiled pure-Java `DualFlashNative` + `CircleToSearchNative` into `SystemUI.apk` `classes10.dex` with surgical smali hooks in `classes2.dex` / `classes4.dex` (preserving `stage87` + `stage89` in `classes3.dex`).
  - Supports modes `Both` (default) / `LED 1` / `LED 2`, 1–100% brightness slider, screen-off `V` gesture toggle, and power-key off.
  - Added `gt2pro_flashd.rc` to `chmod 0666` PM8350C sysfs brightness/switch nodes at boot (no background daemon needed).
  - **SELinux (`vendor/etc/selinux/vendor_sepolicy{,_debug}.cil`):** Added `vendor_sysfs_gt2pro_flash` (`fs_type`, `sysfs_type`, **`mlstrustedobject`**) + `(allow platform_app_32_0 sysfs (dir (search)))` + rules for `platform_app_32_0`, `hal_camera_default`, `init_32_0`, `vendor_init_32_0` (validated with `secilc -N`). Without `mlstrustedobject` + `sysfs:dir search`, `SystemUI` (`c512,c768`) gets `EACCES`.
  - `gt2pro_runtime.sh` sets `search_press_hold_nav_handle_enabled=1` and `circle_to_search_enable_navi=1` defaults when unset.

### 6. Custom DPI Persistence & Narrow Split/Dialog Fix (`stage98_phone_screenlayout_and_dpi.py`, `gt2pro_dpi_watch.sh`)
- **Problem:**
  1. At `480dp+` / custom DPI, Android classifies `screenLayout` as `LARGE`/`XLARGE`, causing PhotoPicker, DialogWhenLarge, and popups to render in a narrow column.
  2. ColorOS resets custom `wm density` back to stock on reboot.
- **Fix:**
  - Patched `services.jar` `classes4.dex` (`WindowContainer.computeScreenLayout`) to clamp `sourceScreenLayout` to `0x22` (`NORMAL | LONG_YES`), fixing narrow dialogs system-wide across all apps.
  - Tuned `my_product/build.prop` `screenzoom` smallest step to `360 dp` (FHD) / `480 dp` (QHD) so "Small" maps directly to the `480 dp` ("Extra small") density.
  - `system_ext/bin/gt2pro_dpi_watch.sh` (long-running init service via `gt2pro_dpi_watch.rc`, `STATE_DIR=/data/local/tmp/gt2pro_tweaks`) protects saved custom DPI during the first 75s after boot and persists any new user DPI change across reboots.

### 7. Dolby Atmos & Music Equalizer Native Bridge (`stage100_native_dolby_bridge.py`, `stage101_dolby_service_bridge.py`)
- **Problem:**
  1. Donor `Settings.apk` (`sharedUserId="android.uid.system"`, cannot be re-signed) binds `com.oplus.dolbyeffect.controlservice.START` (missing when `oplus.software.audio.audiox_support` is off) or `AudioxService` (unexported, `uid 1000` only -> `SecurityException` / ANR).
  2. GT2 Pro `odm` uses HIDL audio HAL (`android.hardware.audio.service_64`) + `libswdap_v3_6.so` (Dolby DAX 3.6).
- **Fix (Zero `Settings.apk` modification):**
  - **Stage 100 (`v2/50_patches/bake_src/dolby_bridge/audiox_dolby_bridge.c`):** Freestanding C `aarch64` SoundFX library `odm/lib64/soundfx/libaudiox_dolby_bridge.so` exporting `AELI` (`tag=0x41454c54`) registered in `odm/etc/audio_effects.xml` under AudioX UUID `41f6c0f4-5d8f-11ec-bf63-0242ac130002` (runs as a transparent pass-through in `stage120` so `AudioxService` does not double-process Dolby DAX on top of `DolbyBridgeService`).
  - **Stage 101 (`v2/50_patches/bake_src/dolby_service_bridge/`):** Standalone persistent `system_ext/priv-app/DolbyServiceBridge/DolbyServiceBridge.apk` (`com.gt2pro.dolbybridge`) answering `com.oplus.dolbyeffect.controlservice.START` and implementing all 16 `IOplusEffectService` Binder transactions directly against Dolby DAX 3.6 (`9d4921da-8225-4f29-aefa-39537a04bcaa`) on session 0.
  - `system_ext/etc/sysconfig/dolby_service_bridge.xml` grants `<allow-in-power-save>` and `<hidden-api-whitelisted-app>` (needed for `AudioEffect.setParameter(int, byte[])`).
  - `DolbyBridgeService.detectConnectedDevice()` reports `"2"` (Bluetooth/BLE), `"4"` (Wired/USB), `"1"` (Speaker) for `dolby_get_device_status` so `DolbyAudioModePreference` shows the Music Equalizer UI on headphones/BT.
  - `DolbyBridgeService.mapCategoryToDolbyProfile()` translates ColorOS modes (`1=Music`, `2=Movie`) to Dolby DAX 3.6 profile IDs (`2=Music`, `1=Movie`).
  - Enabled `ro.oplus.audio.dolby.equalizer_support=true` in `my_product/build.prop`.

### 8. Spatial Audio Removal & Plus-Key Removal (`stage65_extras.py`, `my_product`)
- **Spatial Audio:** Audited GT2 Pro `odm` — `libswspatializer.so` is an unlinked SDK leftover missing `libdapparamstorage_sp.so`, `libdlbpreg_sp.so`, `vendor.dolby_sp.hardware.dmssp@2.0.so`, and `dmssp@2.0-service`, and is absent from `odm/etc/audio_effects.xml` (while donor uses AIDL `libOplusSpatializerAidl.so`, incompatible with GT2 Pro's HIDL audio HAL). Removed `oplus.software.spatializer_speaker` from `oplus.product.feature_multimedia_unique.xml` and removed active spatializer props from `my_product/build.prop` (keeping `ro.audio.spatializer_enabled=false` & `persist.bluetooth.spatial_audio_support=false`).
- **Shortcut / Plus-Key:** Removed `ro.oplus.key.actionbutton=1` from `my_product/build.prop` so the non-existent hardware button menu is hidden from Settings.

### 9. Remaining System, Connectivity, Camera, Charging & Audio Fixes
- **Color Mode 303 & Contextual Search (`stage31_system_patch.py`, `stage92_contextualsearch.py`):** Remapped `oplus-services.jar` intents `303/307 -> 256` and patched `ContextualSearchManagerService.enforcePermission -> return-void` in `services.jar` so Google/Circle to Search works cleanly.
- **5GHz Hotspot (`stage91_softap_patch.py`):** Patched `oplus-wifi-service.jar` (`isSoftapInOnly2GRegion -> false`, `pickSoftapBand "2G" -> "5Gband1"`).
- **WCNSS / Tweaks Bake (`stage88_bake_tweaks.py`, `stage120_wifi_and_audio_fix.py`):** Baked 5G/BT-coex and low-stall keys into both `odm/vendor/etc/wifi/WCNSS_qcom_cfg.ini` and `vendor/etc/wifi/qca6490/WCNSS_qcom_cfg.ini` (`#OplusVersion=2099123103` so `init.oplus.wifi.sh` refreshes `/mnt/vendor/persist/wlan/WCNSS_qcom_cfg.ini` on boot; `gRuntimePMDelay=5000`, `gEnableModulatedDTIM=1`, `gMaxLIModulatedDTIM=1`, `enable_mod_dtim_on_system_suspend=0`, `bcast_twt=0`, `enable_twt=0`, `gNeighborLookupThreshold=82`, `gper_roam_enabled=0`, `gper_roam_low_rate_th=50`, `gEnableNUDTracking=0`). Use `stage88 --ini-only` so `stage117` (`GT2ProTweaks` removal) is preserved.
- **Low-Volume Audio Auto-Ramp Fix (`stage120_wifi_and_audio_fix.py`):** Restored GT2 stock `odm/etc/dolby/multimedia_dolby_dax_default.xml` with `volume-leveler-enable="false"`, `volume-leveler-amount="0"`, and `mi-dv-leveler-steering-enable="false"` across all profiles, combined with pass-through `libaudiox_dolby_bridge.so` so low speaker volume steps stay stable without auto-ramping.
- **Camera (`stage70_camera.py`):** Restored stock GT2 `OplusCamera 5.020.849`, libs/configs, and removed donor camera APEXes.
- **Charging, Hyper-Mode, SOH & Bypass (`stage60_charging.py`, `stage111_hyperchg_config.py`, `stage115_bypass_charging_dtbo.py`):**
  - `stage60_charging.py`: Smoothed thermal charging steps (~500mA), AI/smart charging default OFF, `com.oplus.battery.speed_charge_mode=true` (Rapid charging toggle), and `dtbo.img` warm-limit patch (`1200/1100/500/1500 mA`).
  - `stage111_hyperchg_config.py`: Added `odm/firmware/fastchg/216AC/charging_hyper_mode_config.txt` and `single_charging_hyper_mode_config.txt` (with `SINGLE_HYPER_SUPPORT:=65` to match GT2 Pro's 65W charger instead of HAL V12's `80W` fallback), fixing `SingleHyperPath not found` and enabling `isSupportSpeedCharge=1` (`getIsSingleHyperSupport=1, cpaPower=65`).
  - `stage115_bypass_charging_dtbo.py`: Injected empty boolean properties `oplus,plc_support` (Bypass Charging / `/sys/class/oplus_chg/common/plc`) and `qcom,smart_chg_soh_support` (Battery Health SOH / `smartchg_soh_support=1` -> Charger HAL V12 `ui_soh_data.real_soh`) into `/fragment@42/__overlay__` of `v2/50_patches/dtbo.img` with AVB `sha256` footer re-signing.
- **Sensors (`stage65_extras.py`):** Restored stock GT2 `sensors.ssc.so` (32-bit) + `oplus_sensor_ssr`.
- **Audio & Performance (`stage80_audio_conn.py`, `stage85_perf.py`, `stage86_vendor.py`):** Restored GT2 `mixer_paths`, vibrator effect lib, thermal levels, codecs, `public.libraries`, and fixed zram selector recursion -> `lz4`.
- **Region & Fingerprint/Face (`stage40_fingerprint.py`, `stage50_region.py`):** `EUEX_all` region setup + GT2 `216AC` face/live_wallpaper features.

### 10. Stages `121`–`129` Additions
- **`stage121_systemui_sig_perm.py`:** `services.jar` `AppIdPermissionPolicy.shouldGrantPermissionBySignature` fix for clean-install SystemUI signature permissions.
- **`stage122_le_audio_lhdc.py`:** LE Audio (BAP/VCP/CSIP/MCP/CCP) + Auracast + LHDC v3/v5 props (spatial audio removed).
- **`stage123_egypt_carriers.py`:** Orange/Vodafone/Etisalat/WE (`60201`–`60204`) VoLTE/VoWiFi/5G SA/VoNR profiles.
- **`stage124_charge_limit.py`:** ChargeLimit priv-app + QS tile + daemon driving `chg_up_limit` (80/85/90/Off).
- **`stage125_display_color.py`:** DisplayColor priv-app + daemon applying SurfaceFlinger 1015 matrix.
- **`stage126_background_freeze_fix.py`:** Removes donor `hans_restriction_exp` / `startup_strategy_restrict` flags from `my_region`.
- **`stage127_unlock_features.py`:** Global call recording unlock, `enable_lightfeature_notificationshade=false`, dead CN `aod_not_exp_theme` removal, `motion_sickness`, `add_more_multiapps`, and optional `FLAG_SECURE` bypass (`--skip-flag-secure` to keep intact).
- **`stage128_ai_unirender_fixes.py`:** Unblocks `com.oplus.aimemory` + `com.oplus.aipaint`, adds `com.oplus.aipaint.function_switch=true`, sets `ro.oplus.sys.unirender.composeuni.enable=0`.
- **`stage129_camera_1702.py`:** Integrates ColorOS 17.0.2 `OplusCamera 7.012.379` (`vc60000`) APK + 5 `odm/lib64/` libs (`libImplicitWatermark`, `libai_perception_scene_detect`, `libaisd`, `libaisd_fullfov`, `libmsnativefilter`) + `my_product/lib64/libMsEffectSdk.so` (fixes black Meishe filters natively). See `docs/CAMERA_1702.md`.

---

## Rebuilding & Packaging (`stage90_package.py`)

- **Repack specific partitions for `fastbootd`:**
  ```bash
  python3 scripts/stage90_package.py --skip-zip --parts my_product,system_ext
  ```
- **Build compressed flashable Recovery ZIP (`ColorOS17.0.1.201_RMX3301_GT2Pro_Port_v2.2.zip`):**
  ```bash
  python3 scripts/stage90_package.py --skip-repack
  ```
  *(Compresses all `.img` files with `zstd -T0 -19` as `images/*.img.zst` inside the zip; `META-INF/.../update-binary` uses bundled `bin/android/zstd` to decompress during flashing in OrangeFox/TWRP.)*
