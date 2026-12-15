# v2 SENSORS + PLUS-KEY AUDIT

## Plus Key (extra button) settings — removed

COS17 Settings gates the Action Button page on the system property
`ro.oplus.key.actionbutton` (Settings.apk: `TopMagicCubeKeyController`,
`com.oplus.gesture.actionbuttonkey.ActionButtonSettingsActivity`).
GT2 Pro has no action/plus key; GT2 stock never sets this prop. The port
inherited `ro.oplus.key.actionbutton=1` from the donor
`my_product/build.prop`, which made Settings show a dead Plus-Key page.

Fix (`stage65_extras.py`): prop line removed from `my_product/build.prop`,
and the two donor app-features removed from
`my_product/etc/extension/com.oplus.app-features.xml`:
`com.oplus.actionbutton_title_unified_show` and
`com.oplus.actionbutton_title_unified_show_ENABLE`
(only referenced by OplusGestureUI's `actionbuttonkey` UI).
Result: no Plus-Key entry in Settings on GT2 hardware.

## Sensor stack — verdict: GT2 stock, three donor leftovers aligned

Full inventory comparison `work/unpacked/gt2` (stock) vs `v2/30_tree`
(148 vs 150 sensor-path files in vendor+odm, camera image-sensors
excluded — those are owned by stage70):

**Byte-identical to GT2 stock:** multihal service
(`android.hardware.sensors@2.1-service.multihal`), `sensors.qti`,
sensorscalibrate service, all `vendor/etc/sensors/config/*.json`
(SSC/Kconfig: bmi26x, ak0991x, alsps sx933x, aont, ccd, dae, pedometer…),
`vendor/etc/sensors/hals.conf`, `snapdragon` init scripts + rc files,
VINTF multihal manifest, `odm/etc/sensor.cfg`,
`odm/etc/sensor/sensor_config.json`, `odm/etc/sensor/config/*`
(gyro cal, alsps, ak0991x, bmi26x, palm, pocket, lux_aod…),
`oplusSensor` V1 AIDL service + manifest, all
`android.hardware.sensor.*` feature permission XMLs, sensor props
(`ro.vendor.display.sensortype=2`, same as stock).

**Fixed by stage65 (donor leftovers):**

| File | Was | Now |
|------|-----|-----|
| `odm/lib[64]/hw/sensors.dynamic_sensor_hal.so` | donor extra (292,040 B) — GT2 stock ships none; stock hals.conf lists it and the loader tolerates absence | removed (+ config entries stripped) |
| `vendor/lib/sensors.ssc.so` (32-bit) | donor build (575,456 B) | GT2 stock restored (572,260 B); 64-bit `lib64` copy was already stock and is what the aarch64 HAL loads |
| `odm/bin/oplus_sensor_ssr` | donor-platform build (extra `usleep`, 11,480 B) | GT2 stock restored (11,472 B, mode 0755) |

**Deliberately untouched:**

* `odm/lib64/hw/fpsensor_fingerprint.default.so` differs from GT2 stock
  (same size) — fingerprint unlock was device-verified working on the old
  port (see CHANGELOG), so it stays. Flagged here for awareness.
* `oplus.software.aon_sensorhub_enable` (my_product oplus-feature.xml) —
  donor flag, but every AON/SSC config it drives (`sns_aont.json`,
  `sns_dae.json`, ccd/pedometer) exists and is stock-identical on GT2. Keep.
* `oem_acc_sensor_three_finger` (my_stock) — just a settings-key rename
  mapping (oppo→oplus), not a sensor enable. Harmless. Keep.
* Kernel sensor drivers live in the GT2-stock `vendor_dlkm` image
  (passed through unmodified) — no userspace action needed.

**Nothing missing:** no GT2-stock sensor file is absent from the port;
no sensor feature declared in the port lacks GT2 hardware (light feature
XML is byte-identical to stock).

On-device spot-check after flashing: `dumpsys sensorservice` should list
the GT2 set (accel/gyro/mag/als+ps/baro/step counter+detector/AON
gestures) with no missing-HAL errors for dynamic_sensor_hal beyond the
stock-tolerated notice.
