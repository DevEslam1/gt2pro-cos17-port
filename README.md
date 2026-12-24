# ColorOS 17 Port — OnePlus 16 (PYB110) → Realme GT2 Pro (RMX3301 / 216AC / ferrarri)

Reproducible patch pipeline, audit documentation, native sources (`50_patches/bake_src/`), and verification checks for porting **OnePlus 16 ColorOS 17** OTAs onto **Realme GT2 Pro (`RMX3301` / SM8450)** with WildCustom kernel `5.10.236` (`v3.4 HZ250`, Full LTO).

> **Note:** Raw OTA archives, extracted trees (`10_donor/`, `20_target/`, `30_tree/`), and repacked `.img` / `.zip` outputs are excluded by `.gitignore`.

---

## Repository Layout

| Path | Purpose |
|------|---------|
| `scripts/stage00_*.py` .. `stage132_*.py` | Ordered, idempotent patch & verification (`--check`) scripts |
| `scripts/erofs_util.py` | Shared EROFS extract / inspect helper |
| `50_patches/bake_src/` | Native C/Java sources (`dolby_bridge`, `dolby_service_bridge`, `dual_flash`, `ota_stub`, `gt2pro_runtime.sh`, `gt2pro_flashd`, `gt2pro_charge_limit.sh`, `charge_limit/`, `gt2pro_display_color.sh`, `display_color/`, `oplus_carrier_config.xml`) |
| `docs/` | Root-cause audits (`DISPLAY_AUDIT.md`, `CHARGING_AUDIT.md`, `GAME_HAL_V2.md`, `FINGERPRINT_HBM_FIX.md`, `LE_AUDIO_LHDC.md`, `EGYPT_CARRIERS.md`, `CHARGE_LIMIT.md`, `DISPLAY_COLOR.md`, `BACKGROUND_FREEZE.md`, `KERNEL.md`, `PORTING_PLAYBOOK.md`, etc.) |
| `STATE.json` | Canonical record of design decisions, active stages, and verified outputs |
| `40_out/flash_fastbootd.sh` | Fastbootd helper for flashing partition images |
| `40_out/SHA256SUMS` | Reference checksums for built images and final ZIP |

---

## Quick Start: Porting a New OnePlus 16 Update

See [docs/PORTING_PLAYBOOK.md](docs/PORTING_PLAYBOOK.md) for full details and troubleshooting. High-level order:

1. **Stage inputs & trees (`stage00` → `stage10`)**: Place new donor OTA images in `10_donor/images/`, keep GT2 stock target images in `20_target/images/`, and lay out `30_tree/`.
2. **Kernel & vendor/charging/region/display/camera base (`stage20` → `stage86`)**: Run `stage20_boot.py`, `stage30_display.py`, `stage31_system_patch.py`, `stage40_fingerprint.py`, `stage50_region.py`, `stage60_charging.py`, `stage65_extras.py`, `stage70_camera.py`, `stage80_audio_conn.py`, `stage85_perf.py`, `stage86_vendor.py`.
3. **Framework & SystemUI native fixes (`stage87` → `stage102`)**:
   - Fingerprint HBM & zero-brightness fixes (`stage87`, `stage89`)
   - SoftAP 5GHz, ContextualSearch, ABC ShortTermModel (`stage91`, `stage92`, `stage93`)
   - Fingerprint overlays & Apollo direct backlight (`stage95`, `stage97`)
   - ScreenLayout `0x22` clamp, native Dual Flash + Circle to Search (`stage98`, `stage99`)
   - Native Dolby bridge + service bridge + OTA Port card (`stage100`, `stage101`, `stage102`)
4. **HAL V2, Thermal, Vibrator, DPI 480, Charging, UV, Wi-Fi, Audio & New Features (`stage103` → `stage132`)**:
   - `stage103_game_hal_v2.py` → `stage104_bootfix.py` → `stage106_vndk_shadow_bootfix.py` → `stage109_a17_inplace_soname.py` *(supersedes 105/107/108)*
   - `stage110_gtmode_privapp.py`, `stage112_gt_thermal_and_zram_lz4.py`
   - `stage111_hyperchg_config.py` (`charging_hyper_mode_config.txt` + `single_charging_hyper_mode_config.txt` with `SINGLE_HYPER_SUPPORT:=65` for 65W `isSupportSpeedCharge=1`, paired with `com.oplus.battery.speed_charge_mode` in `stage60_charging.py`)
   - `stage113_vibrator_8151_fix.py` + `stage116_vibrator_ohaptics_ringtone.py` (8116 waveforms + `IOplusVibrator` RichTap `.he` + motor call/alarm/notification vibration)
   - `stage114_extrasmall_dpi480.py` (`--package-id 0x80` static RRO + 5-step 480dp + framework density persistence)
   - `stage115_bypass_charging_dtbo.py` (`oplus,plc_support` + `qcom,smart_chg_soh_support` DTBO injection + AVB re-sign, enabling kernel Bypass Charging & `smartchg_soh_support=1` in Charger HAL V12)
   - `stage117_remove_tweaks_and_relax_watch.py` (removes `GT2ProTweaks`, relaxes `gt2pro_dpi_watch.sh` to `15s` screen-on / `60s` screen-off)
   - `stage118_region_cn_cleanup.py`, `stage119_adreno730_uv.py` (EU `my_region` cleanup + Adreno 730 Step-1 GPU undervolt)
   - `stage120_wifi_and_audio_fix.py` (`stage88 --ini-only` Wi-Fi `WCNSS_qcom_cfg.ini` stall/DTIM/TWT/RuntimePM tuning + `#OplusVersion=2099123103` persist refresh; pass-through `libaudiox_dolby_bridge.so` + stock `multimedia_dolby_dax_default.xml` with `volume-leveler` disabled to stop low-volume auto-ramping)
   - `stage121_systemui_sig_perm.py` (`services.jar` signature-permission fix for clean-install SystemUI crash)
   - `stage122_le_audio_lhdc.py` (LE Audio BAP/VCP/CSIP/MCP/CCP + Auracast broadcast + LHDC v3/v5 props; spatial audio removed; locked kernel untouched; [docs](docs/LE_AUDIO_LHDC.md))
   - `stage123_egypt_carriers.py` (Orange/Vodafone/Etisalat/WE VoLTE/VoWiFi/5G SA/VoNR/IMS carrierReady profiles, main Egypt blocks, APN verification; [docs](docs/EGYPT_CARRIERS.md))
   - `stage124_charge_limit.py` (ChargeLimit priv-app + Quick Tile + notification + root shell daemon driving kernel `chg_up_limit` for 80/85/90% stop/resume; [docs](docs/CHARGE_LIMIT.md))
   - `stage125_display_color.py` (DisplayColor priv-app + root shell daemon applying a compositor color matrix via SurfaceFlinger 1015: RGB gain, gamma, saturation, color temperature; kernel/stage97 Direct Backlight untouched; [docs](docs/DISPLAY_COLOR.md))
   - `stage126_background_freeze_fix.py` (removes donor `hans_restriction_exp` / `startup_strategy_restrict` flags from `my_region` feature XML so HANS/OGuard lock-screen app freezing is disabled and stock GT2 global startup behavior is restored; kernel untouched; [docs](docs/BACKGROUND_FREEZE.md))
   - `stage127_unlock_features.py` (removes call-recording block flags across all 99 country XMLs, sets `enable_lightfeature_notificationshade=false`, removes dead CN `aod_not_exp_theme`, adds `oplus.hardware.display.motion_sickness` + `oplus.software.multiapp.add_more_multiapps`, and patches `services.jar` `WindowState.isSecureLocked` -> `return false` with refreshed `fsv_meta`)
   - `stage128_ai_unirender_fixes.py` (unblocks `com.oplus.aimemory` + `com.oplus.aipaint` in `my_stock/etc/config/app_v2.xml`, adds `com.oplus.aipaint.function_switch=true`, and sets `ro.oplus.sys.unirender.composeuni.enable=0`)
   - `stage129_camera_155.py` (transplants 155 `OplusCamera` 7.006.123 / vc60000 APK/prof/oat + configs + 14 JNI libs + `product/framework` SDK jars/oat; [docs](docs/UNLOCKS_AND_CAMERA_155.md))
   - `stage130_weather2_privapp.py` (promotes `my_stock/del-app/OppoWeather2` -> `my_stock/priv-app/OppoWeather2` + `privapp-permissions-com.coloros.weather2.xml` for `com.oplus.permission.safe.ASSISTANT`)
   - `stage131_usb_audio_deep_buffer.py` (adds `AUDIO_OUTPUT_FLAG_DEEP_BUFFER` + `PCM_24_BIT_PACKED` 48/96 kHz + `PCM_16_BIT` 48 kHz fallback to `vendor/etc/usb_audio_policy_configuration.xml`; fixes USB-C headset error `-38`)
   - `stage132_qs_width_overlay.py` (static RRO `product/overlay/Gt2QsWidthOverlay` tightening Control Center side margins at 490 DPI without changing global `wm density`)
5. **Verify & Package (`--check` + `stage90_package.py`)**: Run `--check` on all active stage scripts, repack EROFS images + assemble the recovery ZIP via `stage90_package.py`.
