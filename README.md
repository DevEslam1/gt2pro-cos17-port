# ColorOS 17 Port — OnePlus 16 (PYB110) → Realme GT2 Pro (RMX3301 / 216AC / ferrarri)

Reproducible patch pipeline, audit documentation, native sources (`50_patches/bake_src/`), and verification checks for porting **OnePlus 16 ColorOS 17** OTAs onto **Realme GT2 Pro (`RMX3301` / SM8450)** with WildCustom kernel `5.10.236` (`v3.4 HZ250`, Full LTO).

> **Note:** Raw OTA archives, extracted trees (`10_donor/`, `20_target/`, `30_tree/`), and repacked `.img` / `.zip` outputs are excluded by `.gitignore`.

---

## Repository Layout

| Path | Purpose |
|------|---------|
| `scripts/stage00_*.py` .. `stage120_*.py` | Ordered, idempotent patch & verification (`--check`) scripts |
| `scripts/erofs_util.py` | Shared EROFS extract / inspect helper |
| `50_patches/bake_src/` | Native C/Java sources (`dolby_bridge`, `dolby_service_bridge`, `dual_flash`, `ota_stub`, `gt2pro_runtime.sh`, `gt2pro_flashd`, `oplus_carrier_config.xml`) |
| `docs/` | Root-cause audits (`DISPLAY_AUDIT.md`, `CHARGING_AUDIT.md`, `GAME_HAL_V2.md`, `FINGERPRINT_HBM_FIX.md`, `KERNEL.md`, `PORTING_PLAYBOOK.md`, etc.) |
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
4. **HAL V2, Thermal, Vibrator, DPI 480, Charging, UV, Wi-Fi & Audio (`stage103` → `stage120`)**:
   - `stage103_game_hal_v2.py` → `stage104_bootfix.py` → `stage106_vndk_shadow_bootfix.py` → `stage109_a17_inplace_soname.py` *(supersedes 105/107/108)*
   - `stage110_gtmode_privapp.py`, `stage112_gt_thermal_and_zram_lz4.py`
   - `stage111_hyperchg_config.py` (`charging_hyper_mode_config.txt` + `single_charging_hyper_mode_config.txt` with `SINGLE_HYPER_SUPPORT:=65` for 65W `isSupportSpeedCharge=1`, paired with `com.oplus.battery.speed_charge_mode` in `stage60_charging.py`)
   - `stage113_vibrator_8151_fix.py` + `stage116_vibrator_ohaptics_ringtone.py` (8116 waveforms + `IOplusVibrator` RichTap `.he` + motor call/alarm/notification vibration)
   - `stage114_extrasmall_dpi480.py` (`--package-id 0x80` static RRO + 5-step 480dp + framework density persistence)
   - `stage115_bypass_charging_dtbo.py` (`oplus,plc_support` + `qcom,smart_chg_soh_support` DTBO injection + AVB re-sign, enabling kernel Bypass Charging & `smartchg_soh_support=1` in Charger HAL V12)
   - `stage117_remove_tweaks_and_relax_watch.py` (removes `GT2ProTweaks`, relaxes `gt2pro_dpi_watch.sh` to `15s` screen-on / `60s` screen-off)
   - `stage118_region_cn_cleanup.py`, `stage119_adreno730_uv.py` (EU `my_region` cleanup + Adreno 730 Step-1 GPU undervolt)
   - `stage120_wifi_and_audio_fix.py` (`stage88 --ini-only` Wi-Fi `WCNSS_qcom_cfg.ini` stall/DTIM/TWT/RuntimePM tuning + `#OplusVersion=2099123103` persist refresh; pass-through `libaudiox_dolby_bridge.so` + stock `multimedia_dolby_dax_default.xml` with `volume-leveler` disabled to stop low-volume auto-ramping)
5. **Verify & Package (`--check` + `stage90_package.py`)**: Run `--check` on all active stage scripts, repack EROFS images + assemble the recovery ZIP via `stage90_package.py`.
