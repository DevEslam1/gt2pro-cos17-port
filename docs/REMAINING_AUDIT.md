# v2 REMAINING-SUBSYSTEMS AUDIT — boot/kernel, fingerprint/face, audio/conn, telephony, haptics, perf

> **Historical snapshot (v3.3 era, 2026-12-11).** The shipped kernel is now
> **WildCustom v3.4** (`boot_wild_custom_v3.4_hz250.img`, SHA-256
> `2441dfab2104ec31…`); see `v2/docs/KERNEL.md` and `v2/STATE.json` for the
> current state. Statements below about the v3.3 boot image are kept as-is.

Everything static (extract + hash compare) unless noted. No device was
attached during this audit; on-device items are listed at the end.

## 1. Boot / kernel (stage20)

* Shipped boot: `boot_wild_custom_v3.3_hz250.img`
  (sha256 `fbe0dff026c0…`, kernel `5.10.236-android12-WildCustom-v3.3-HZ250`)
  — confirmed the latest v3.3 build is the one in the zip. The
  device_backup boot is an older `…-WildCustom-v3` kernel, not used.
* Module compatibility is safe by design, proven in the WildCustom
  source (`src/kernel_platform/common/kernel/module.c`, `same_magic()`):
  with `CONFIG_MODVERSIONS=y` the loader ignores the version prefix of
  vermagic and compares only the flags suffix; the real gate is
  per-symbol CRCs. ACK 5.10 KMI is frozen, and the old port already
  KMI-verified all stock vendor_dlkm modules against WildCustom
  (0 CRC mismatches) on this device.
* `vendor_boot` + `vendor_dlkm` are flashed as the matched GT2 stock set
  (456 ramdisk modules + 373 dlkm modules). Proven by a full CRC closure
  check against the shipped v3.3 kernel's `vmlinux.symvers`: 45,848
  imports across both stages, **0 unresolved, 0 CRC mismatches, 0 provider
  conflicts**. The device_backup vendor_boot (5.10.236-built modules) was
  tested and rejected: its touch-panel common module exports `tp_*`
  symbols with different CRCs than the stock dlkm tp drivers import
  (63 mismatches) — pairing it with the stock dlkm would break touch.
  The experimental `vendor_boot_a_adreno730_uv_step1` (modified dtb) is
  likewise not used.
* `vendor_dlkm`: GT2 stock modules (373 .ko) with `modules.load`
  deduplicated 376→373 (stage20, `v2/50_patches/vendor_dlkm.img`,
  stock UUID + SELinux xattr preserved, `e2fsck` PASS).
* **Kernel source patched for future builds:** `gki_defconfig` now sets
  `CONFIG_MODULE_FORCE_LOAD=y`, and `build_kernel.sh` re-enables it on
  every run (`scripts/config -e MODULE_FORCE_LOAD`, added to the
  verification grep). Any future WildCustom rebase/update will therefore
  still load the stock GT2 vendor modules instead of dying on
  vermagic/CRC drift. Note: the already-built v3.3 boot binary is
  unchanged (this takes effect from the next kernel build); force-load
  trades a clean load-refusal for a possible crash only if a future
  kernel genuinely changes a KMI symbol ABI — acceptable for this port.

## 2. Fingerprint / face (stage40)

* Fingerprint feature + HAL present and device-verified on the old port
  (unlock deaths 0 per CHANGELOG). Binaries are COS17 builds (same-size
  diffs vs GT2 stock); intentionally left untouched.
  `fpsensor`/`sidefp` shims likewise.
* **Face unlock was broken:** donor `com.oppo.features_allnet_android.xml`
  ships `android.hardware.biometrics.face` commented out, and the port
  had no other active declaration (GT2 stock declares it active in
  `com.oppo.features_allnet_common_216AC.xml`). FEATURE_FACE was absent
  → face enrolment hidden. Fix: restored that GT2 file plus
  `realme_product_rom_feature_common.xml` (restores
  `android.software.live_wallpaper`, also missing) into
  `my_product/etc/permissions/`.
* 32-bit `libstfaceunlockocl.so` absent in port = donor COS17 also ships
  only the 64-bit `_uff` variant. Correct as-is.
* AOD / lockscreen extras remain deleted per user request.

## 3. Audio / connectivity (stage80)

* **Mixer paths bug fixed:** `vendor/etc/audio/sku_taro/mixer_paths_waipio_mtp.xml`
  held the GT2 *odm* mixer file (copied there by the old
  `port_odm_vendor.py`), not the vendor sku file. The two stock files
  differ (mic ADC maps, speaker BCS/comp protection, gains). Restored to
  GT2 vendor stock (`39ff5ae1…`). `odm/etc/mixer_paths.xml` already
  matched GT2 odm; resourcemanager files already stock-identical.
* Type-C headphone fix verified present (usb_offload*=false; USB ports
  removed) — and extended to the third policy variant
  `sku_taro_qssi`, which still had inline USB ports (same proven
  transform, XML re-validated).
* NFC: 327/327 files stock-identical. GPS: both gps.conf stock-identical.
  Bluetooth HAL files: 10/10 stock-identical. Wi-Fi cfg: author power
  additions only (kept). USB reverse-charging feature present.

## 4. Telephony

* `persist.radio.multisim.config=dsds` and radio props match GT2 stock.
* IMS props differ only in log toggles (donor defaults disable IMS
  logging) — VoLTE unaffected; logging off is preferable.
* **Airplane mode (live-found on device 2ddcd81c):** no ROM default sets
  airplane — no `persist.radio.airplane_mode_on` in any build.prop
  (port == GT2 stock: absent). The user's no-signal was dirty /data:
  `persist.radio.airplane_mode_on=1` carried from the old port kept the
  voice radio POWER_OFF every boot (qcril/framework read it at boot),
  compounded by `defaultVoiceSubId=-1` (both SIMs usage_setting=DEFAULT
  in telephony.db + absent multi_sim_voice_call). Fixed on-device:
  prop=0 (root), secure multi_sim_voice_call=10-class value via
  provider, telephony.db siminfo usage split (Vodafone=VOICE_CENTRIC),
  and an airplane toggle to re-power the radio. Post-fix: LTE/LTE,
  Vodafone + Etisalat registered, voice IN_SERVICE. Fresh installs are
  unaffected (prop absent -> radio on). Dev-options visibility was
  also restored (development_settings_enabled=1).
* APN database is the newer donor global set (6053 entries vs stock 5790);
  EUEX carrier config comes from stage50 (supl.google.com). No CN lock found.

## 5. Haptics

* Vibrator HAL service + aw8697 driver path stock-identical (22 files,
  same set). `libqtivibratoreffect.so` (donor build) restored to GT2
  stock to match the stock vibrator service (stage80).

## 6. Performance / thermals

* `sys_thermal_control_config.xml`: all 531 `charge=` gear values
  identical to GT2 stock (distribution match verified programmatically);
  port deltas are fps/cpu/refresh attrs in game profiles only (kept).
* `thermal-engine.conf` / `thermal-engine-v2`: stock-identical.
* WALT sched tweaks in `init.kernel.post_boot-taro.sh` (upmigrate 80/85,
  downmigrate 70/75, util_clamp_min_rt 128, input_boost +1344000 kHz):
  intentional author tuning from the old port — kept, noted here.

## On-device verification still needed (no device attached during audit)

```bash
getprop ro.kernel.version                                # WildCustom v3.3
dmesg | grep -iE "module.*(fail|invalid)|oplus_chg"      # no load failures
dumpsys sensorservice | head -40                         # GT2 sensor list
dumpsys fingerprint                                        # HAL alive, enroll works
pm has-feature android.hardware.biometrics.face          # true
pm has-feature android.hardware.fingerprint              # true
adb shell settings get secure face_auto_unlock 2>/dev/null
dumpsys audio | grep -iE "USB|Type-C"                    # no USB DAC ports
cat /sys/class/power_supply/battery/current_now          # charging curve (stage60)
vibrator: Settings → duration test via *#808# engineer Vibration
```
