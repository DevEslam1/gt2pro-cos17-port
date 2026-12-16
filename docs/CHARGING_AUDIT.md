# v2 CHARGING AUDIT — VOOC / SuperVOOC / PPS / PD / QC / smart charging

Symptom reported: charging starts fast, then drops hard.
Device at audit time: old port (no device attached for live logs), so every
conclusion below is from static comparison of the three trees:

* GT2 stock (RMX3301 H.19, Android 15): `work/unpacked/gt2`
* Donor (OnePlus 16, ColorOS 17.0.1.201): `op16 ota.zip` → odm extracted
  to `/tmp/opencode/donor_odm/odm.img` during the audit
* Port tree: `v2/30_tree` (seeded from `work/port`)

## Protocol paths — verdict per type

| Protocol | Path in port | Verdict |
|----------|--------------|---------|
| VOOC | HAL V12 parses GT2 table; kernel `oplus_chg*.ko` GT2 stock; charger MCU GT2 hardware | OK, cliff smoothed (below) |
| SuperVOOC (65W Dart) | same HAL/kernel path, GT2 SVOOC steps | OK, cliff smoothed |
| PPS | `PPS_THERMAL_CONTROL` section present (GT2 stock) | OK, smoothed |
| PD (USB-C PD / powerbank) | HAL PD section + dtbo `pd_temp_warm` limit | raised table kept, smoothed; dtbo patch restored |
| QC (Quick Charge) | HAL QC section + dtbo `qc_temp_warm` limit | raised table kept, smoothed; dtbo patch restored |
| DCP/SDP/CDP | BC1.2 sections | stock, unchanged (spec-capped anyway) |
| UFCS | donor-only (`ufcsd` absent on GT2, disabled in rc) | correctly absent |
| Wireless | no coil on GT2 (`wlschgd` disabled, no wireless feature) | correctly absent |

## Root causes of "fast then drops hard"

1. **Cliff thermal steps (HAL table, screen-off scenario).**
   GT2 stock VOOC: `360,3200` → `380,2200` is a −1000 mA (−31%) step at
   exactly 38.0 °C battery temp. The previously raised PD/QC table still
   had a −600 mA cliff at 43 °C (`410,1800` → `430,1200`). Battery temp
   crosses these thresholds a few minutes into a fast charge, so the
   current visibly collapses in one step. The donor table shows the modern
   shape: SVOOC/UFCS in ≤500 mA steps every 0.5–1.5 °C.
   → **Fix (stage60):** split every cliff into ~500 mA steps, GT2 endpoints
   unchanged (VOOC 3200→2200, SVOOC 5000→2000, PPS 3000→2000,
   PD/QC 1800→1200, DCP 1600→1200). Same currents at the temperature
   extremes, no single-step collapse in between.

2. **Lost dtbo warm-limit patch (kernel, screen-on charging).**
   The old port carried a dtbo patch (`fragment@42`): pd/qc warm
   700→1200 mA, generic warm 700→1100 mA, led-on warm 300→500 mA,
   led input 1200→1500 mA (thresholds untouched). The v2 zip shipped the
   **stock** dtbo while keeping the raised HAL table — an untested,
   inconsistent pair: with the screen on, the kernel caps input current
   at 1200 mA once the battery passes 35 °C (`led_warm_bat_decidegc`),
   i.e. a hard drop while using the phone.
   → **Fix (stage60 + stage90):** patch re-applied from the stock OTA dtbo
   (preconditions verified: 700/300/1200 values, thresholds 450/530/350/370),
   AVB hash footer re-attached, `verify_image` PASS. Stage90 now prefers
   `v2/50_patches/dtbo.img` and copies physical images by hash, not size.

3. **Smart / AI charging forcing slow-downs.**
   * Donor `feature_com.android.battery.xml` declares
     `os.charge.settings.smartchargeswitch.open` ("smart charge switch is
     default open") and `os.charge.settings.longchargeprotection.ai`.
     With the COS17 Battery app these default smart-charge protection and
     the HAL's AiLongCharge subsystem ON.
   * GT2 stock V6 HAL has **no** AiLongCharge/DtAi code at all (0 strings);
     the donor V12 HAL has it, config from `/data/vendor/battery/ai_config/`
     with built-in defaults. This is port-introduced behaviour, not stock.
   * The v2 tree still carried the GT2-stock battery.xml (only
     `smart_refresh`), which also silently dropped the battery-health and
     life-mode features the old port had kept.
   → **Fix (stage60):** battery.xml now declares exactly life-mode +
     battery-health + smart-refresh. `smartchargeswitch.open` and
     `longchargeprotection.ai` stay absent ⇒ smart/AI charging default OFF.
     Note: preferences persist in `/data`; a Format Data (already required
     for this ROM) resets any smart-charge toggle the user had enabled on
     the old port. Verify in Settings → Battery → Battery health that
     smart charging is off after first boot.

## COS17 HAL V12 Follow-up Fixes (2026-12-17, Live-Verified on 65W SuperVOOC)

Full audit of `vendor.oplus.hardware.charger-V12-service` + `oplus_chg.ko` + `OplusBattery` revealed three mismatches fixed across `stage60`, `stage111`, and `stage115`:

1. **Hyper-Mode & `isSupportSpeedCharge` (`stage111_hyperchg_config.py`):**
   - `charger-V12-service` (`get_config_path`) looks up `single_charging_hyper_mode_config.txt` under `/odm/firmware/fastchg/216AC/` and parses `SINGLE_HYPER_SUPPORT:=` (defaulting to `80` W when missing, which caused GT2 Pro's `65` W adapter to return `isSupportSpeedCharge=2`).
   - Added `SINGLE_HYPER_SUPPORT:=65` and installed both `charging_hyper_mode_config.txt` and `single_charging_hyper_mode_config.txt` with `odm_file_contexts` / `odm_fs_config` entries.
2. **Rapid Charging UI Toggle (`stage60_charging.py`):**
   - Enabled `com.oplus.battery.speed_charge_mode` (`boolean:true`) in `my_product/etc/extension/feature_com.android.battery.xml` so Settings → Battery shows **Rapid charging** (`speed_charge_switch_pref`), removing screen-on `setSmartCoolDown` throttling (`cool_down` drops from `7–12` to `0`).
3. **Battery Health SOH (`stage115_bypass_charging_dtbo.py`):**
   - `oplus_chg.ko` checks `qcom,smart_chg_soh_support` in `/fragment@42/__overlay__`; without it `smartchg_soh_support` returned `0` and HAL V12 logged `oplus_chg_init_ui_soh smart chg soh not support` (`real_soh: 0`).
   - Injected `qcom,smart_chg_soh_support` alongside `oplus,plc_support` into `v2/50_patches/dtbo.img` and re-signed AVB (`sha256` footer).

### Live On-Device Verification (`RMX3301`, 65W SuperVOOC)
* Kernel DT & sysfs: `qcom,smart_chg_soh_support is 1`, `smartchg_soh_support=1`, `battery_soh=60`, `common/plc` `status=2` (`system:system`).
* Charger HAL V12: `SingleHyperPath not found` eliminated; `cpaPower=65000`, `getIsSingleHyperSupport=1, cpaPower=65`, `isSupportSpeedCharge=1`, `fastCharge=1`, `uiIconType=3`, `ui_soh_data.real_soh :64 1`.
* `SystemUI` / `OplusBattery`: displays `SuperVOOC charging`, **Rapid charging** switch present (`speed_charge_state=3` removes `cool_down=7..12` throttling), and **Bypass charging** (`Threshold 20%`) active in Charging settings.

## Things checked and deliberately NOT changed

* `odm/etc/charge.cfg` — byte-identical to GT2 stock (binary calibration),
  read by both V6 and V12 HALs from `/vendor/odm/etc/charge.cfg`.
* Donor fastchg extras (`smart_chg_config_table.txt` OCV tables,
  `soh_config.json`, `oplus_fuel_gauge_*.json`, `batt_eis_config.txt`,
  `batt_si_loss_config_table.txt`, `battery_damage_config.json`,
  `bms_heating_config.txt`, `batt_dchg_ctrl_config_table.txt`) — these are
  calibrated to the OnePlus 16 cell (e.g. donor `cap_cell_max=4259`).
  GT2 stock ships none of them; both HALs fall back identically on stock.
  Copying them would feed wrong OCV/SOH curves into smart-charging and
  damage detection. **Not copied.**
* Donor `25825/charging_hyper_mode_config.txt` — donor fold/hyper feature,
  no GT2 equivalent. **Not copied.**
* `sys_thermal_control_config.xml` port deltas — only game fps/refresh
  gear attrs; `charge=` gear values identical to stock. **Unchanged.**
* `thermal-engine.conf` / `thermal-engine-v2` — identical to GT2 stock.

## Verification (static, inside the built images)

```bash
python3 v2/scripts/stage60_charging.py --check
# extract from rebuilt images and confirm:
#   odm.img  /firmware/fastchg/charging_thermal_config_default.txt  (flat + 216AC/)
#   my_product.img /etc/extension/feature_com.android.battery.xml
#   dtbo.img FDT values + avbtool verify_image
```

## On-device verification after flashing

Charge curve spot-check (adb):

```bash
adb shell dumpsys battery | grep -E "level|status|powered|temperature"
adb shell cat /sys/class/power_supply/battery/current_now   # µA, sign = charge
adb shell cat /sys/class/power_supply/usb/current_now
adb shell getprop persist.sys.oplus.charger.type 2>/dev/null
adb logcat -s OPLUS_CHG | grep -iE "vooc|svooc|pd|qc|pps|thermal|curr" | tail
```

Expected curve: VOOC/SVOOC start at full rate, then a **gradual stair**
down as the battery passes 36–41 °C (no single >500 mA cliff), PD/QC from
a powerbank holds ~1800 mA input until ~41 °C, then 1500 → 1200 mA.
With the screen on, input stays at the 1500 mA LED cap instead of
collapsing to 1200 mA at 35 °C. Above ~80% SOC the normal CC→CV taper
still applies — that part is battery physics, not a bug.
