# DISPLAY AUDIT — OnePlus 16 17.0.1.201 → Realme GT2 Pro (RMX3301 / ferrarri / SM8450)

Date: 2026-12-12 · Status: static audit complete, waiting on 4 decisions · Device: **not attached**

Sources compared (raw, not `work/port`-derived):

| tag | path | what it is |
|-----|------|------------|
| DONOR | `_audit/donor` | OnePlus 16 `system`, `system_ext`, `product`, `my_product`, … (ColorOS 17.0.1.201) |
| GT2 | `work/unpacked/gt2` | Realme GT2 Pro stock `RMX3301_11.H.19` (Android 15) |
| PORT | `work/port` | the deleted port tree that must be rebuilt |

All current PORT display files were copied by `work/port_155_display_camera.py` from the
**155 device assets** (`work/keep_bridge/port_155_assets/`), not from GT2 and not from
the OP16 donor. That single fact explains most of the damage below.

---

## 1. Verdict summary

| # | File (relative to partition) | GT2 sha | PORT sha | Verdict | Required action |
|---|------------------------------|---------|----------|---------|-----------------|
| 1 | `my_product/vendor/etc/display_brightness_config_samsung1024.xml` | `20c5ffac` | `364e4c9e` | ❌ **wrong panel calibration** | restore GT2 bytes |
| 2 | `my_product/vendor/etc/multimedia_display_feature_config.xml` | `fb7356d9` | `4b698e76` | ❌ **LTM removed → gamma shift** | restore GT2 bytes |
| 3 | `system_ext/etc/display_brightness_config_common.xml` | `80daa7c7` | `1b2f26cd` | ⚠️ wrong set of lux tables | restore GT2 bytes |
| 4 | `my_product/etc/oplus_vrr_config.json` | `30e3d508` | `d0da4e8c` | ❌ OP16/155 LTPO tuning + 165/185 fps | decision D2 |
| 5 | `my_product/etc/refresh_rate_config.xml` | `27c2baae` | `6da46c5b` | ❌ 231 entries request 144/165/185 Hz | prune to 60/90/120 |
| 6 | `my_product/build.prop` (display keys) | — | — | ❌ brightness floors + Apollo off | restore GT2 keys |
| 7 | `my_product/etc/permissions/oplus.product.display_features.xml` | (none) | `7b0d697c` | ⚠️ 4 flags stripped, 1 invented | decision D3 |
| 8 | `my_product/etc/permissions/oplus.product.display_system_features.xml` | (none) | `83062cb2` | ✅ = donor, WCG 2.0 only | keep |
| 9 | `my_product/vendor/etc/EyeProtect/*` (8 files) | (in `odm/etc`) | — | ⚠️ 7/8 = GT2 data, 1 mis-mapped | decision D4 |
| 10 | `my_product/vendor/etc/display_apollo_list.xml` | `5ec3b5f8` | `5ec3b5f8` | ✅ | keep |
| 11 | `my_product/vendor/etc/display_curve_map.xml` | `7e4b8c68` | `7e4b8c68` | ✅ | keep |
| 12 | `my_product/vendor/etc/display_dc_pcc_para.xml` | `873413ac` | `873413ac` | ✅ | keep |
| 13 | `my_product/vendor/etc/multimedia_display_perf_list.xml` | `d33738d3` | `d33738d3` | ✅ | keep |
| 14 | `my_product/vendor/etc/display_brightness_app_list.xml` | `568677a5` | `568677a5` | ✅ | keep |
| 15 | `system_ext/etc/display_brightness_config_default.xml` | `0cf4765e` | `0cf4765e` | ✅ | keep |
| 16 | `vendor/etc/qdcm_calib_data_samsung_S6E3HC3*.xml` | `8dae9790` | `8dae9790` | ✅ | keep |
| 17 | `vendor/etc/ltm_config_samsung_S6E3HC3*.xml` | `e5c9dda2` / `3fe1b0e2` | same | ✅ | keep |
| 18 | `vendor/etc/snapdragon_color_libs_config.xml` | `004ab3b1` | `004ab3b1` | ✅ | keep |
| 19 | `vendor/*/hw/android.hardware.graphics.mapper@4.0-impl-qti-display.so` | — | — | ✅ only GNU build-id differs (16 B) | keep |
| 20 | `odm/overlay/*216AC.apk`, `my_product/overlay/aon_*` | — | — | ✅ GT2 resources (cutout, light sensor) | keep |
| 21 | `ro.oplus.resolution.high=1440,3216` / `low=1080,2412` | (absent) | (added) | ⚠️ geometry correct, GT2 never had the props | decision D1 |

---

## 2. Root cause of the gamma shift (three layers)

The panel calibration itself is **intact**: GT2 `qdcm_calib_data_samsung_S6E3HC3_*`,
`ltm_config_samsung_S6E3HC3_*`, `display_dc_pcc_para.xml`, `display_curve_map.xml`,
`irissoft_*`, `snapdragon_color_libs_config.xml` and the display HAL are all GT2 stock.
The shift comes from the three config layers that *feed* that calibration:

### Layer 1 — `display_brightness_config_samsung1024.xml` (primary)
Rebuilt by `work/rebase_1701_my_product.py` (lines 641-680) with a hard-coded floor.

* `brightness_table min="4"` → **`min="827"`**.
* Levels **1..826 were replaced**; levels 827..10239 are byte-identical to GT2.
* GT2 level 1: `1,1,2.0700936,1` · PORT level 1: `1,20,4.5690933,0.98007`
* GT2 level 50: `50,8,2.3533523,0.93161` · PORT level 50: `50,20,4.5739933,0.98007`
* PORT fabricates `nit = 4.5690933 + 0.0001·(idx-1)` and pins `cin = 0.98007` for all 826
  rows, i.e. it throws away the real low-brightness gamma/coefficient curve and replaces it
  with a nearly flat line at roughly **2× GT2's nit** value.
* 857 raw levels (1..827) clamp to brightness 20 → the bottom of the slider is a dead zone,
  and the lowest reachable brightness is 20/4095 instead of GT2's 1/4095.

Result: visible gamma/tint shift at low and medium brightness, minimum too bright.
This is the single biggest defect and must be reverted byte-for-byte.

### Layer 2 — `multimedia_display_feature_config.xml` (primary)
| marker | GT2 | PORT |
|--------|-----|------|
| `useAospBrightnessPath` | 0 (absent) | 0 |
| `globalLTM` | **1** | **0 (removed)** |
| per-app `<mode>` | `LTM` ×5 | `AD` ×5, `HQV` ×5, `DPP` ×47 |
| feature blocks | OplusDEE(DC+globalLTM), curtain | BindCore, OplusDEE(DC only), DispKeventThread, PartialUpdate, hecate, OplusFeature2Flag, curtain, DisplaySwitchSize |

GT2's file is 4,820 B; PORT's is 29,690 B (155 asset, version 20251211). Dropping
`<globalLTM>` and replacing `LTM` with `AD/HQV/DPP` disables local tone mapping, which the
GT2's `ltm_config_samsung_S6E3HC3` + `libdpps` expect. → HDR/high-contrast gamma shift.
Restore GT2 bytes (it is also the only file that matches the GT2 panel feature set).

### Layer 3 — display props in `my_product/build.prop` (secondary, amplifies L1/L2)
| prop | GT2 | PORT | effect |
|------|-----|------|--------|
| `persist.brightness.apollo` | `1` | `0` | Apollo auto-brightness disabled |
| `persist.brightness.apollo.usehwc` | absent | `1` | OP16 path injected |
| `ro.oplus.display.brightness.apollo.ys` | `4,608,928,…` | `827,827,928,…` | curve clamped at level 827 |
| `ro.oplus.display.brightness.ys` | `16,40,71,…` | `20,40,71,…` | floor 20 vs GT2 16 |
| `ro.oplus.display.brightness.normal_min_brightness` | absent | `20` | extra floor |
| `ro.oplus.display.brightness.min_settings.rm` | `1,2,25,4.0,2.5#0` | **missing** | GT2 slider metadata lost |
| `persist.sys.feature.uhdr.support` | absent | `true` | donor-only UHDR pipeline |
| `ro.display.brightness.new.animation` | absent | `1` | donor-only animation |

Also missing GT2 flags: `persist.oplus.display.cwb.debug=0`,
`persist.vendor.oplus.display.cwb.debug=0`, `persist.vendor.oplus.display.cwb.dump=0`,
`persist.oplus.display.regionsampling.animation=1`,
`persist.oplus.display.surfaceflinger.regionsampling.cwb=0`;
`persist.oplus.display.surfaceflinger.screenshot.cwb` is `1` in PORT vs `0` in GT2.
CWB = content white balance (region-based color sampling) — wrong values can shift color
on screenshots/regions.

---

## 3. Refresh rates / VRR

### 3.1 `refresh_rate_config.xml` (per-app preferred rate)
PORT is the donor/155 COS17 list (`version="20260902"`), GT2 is `20231215` with
`ratemagic="865R60_90_120"`.

* PORT: **2,216** `<item>` entries, **231** of them carry rate id `4`, `7` or `8`
  (144 / 165 / 185 Hz) — 565 rate-id fields in total.
* GT2 hardware tops out at **120 Hz**. Those 231 apps will keep asking for a mode that
  does not exist; SF clamps or drops frames → stutter/frame-pacing, and game mode reports
  a fake 165/185 capability.
* PORT also lost GT2's `ratemagic` and the `185 test` entry was removed but 7/8 ids remain.

Action: keep the COS17 list (it has the modern 5-field schema) but map every field
`4/5/6/7/8 → 3` (120) and drop `<config … maxrefreshsettings>` values > 3 if any.
Alternatively use GT2's 1,945-line list; it is correct but does not know COS17 apps.

### 3.2 `oplus_vrr_config.json` (LTPO/ADFR engine)
PORT is the 155 asset, 43,896 B, `version 20260918`, 24 sections. GT2 is 8,539 B,
`version 20220104`, 11 sections.

Confirmed wrong values (GT2 → PORT):

| key | GT2 | PORT | note |
|-----|-----|------|------|
| `timeout` | 4000 | 2500 | idle→low-fps too aggressive |
| `content_threshold` | 60 | 10 | far more sensitive |
| `content_gap_ms` | 200 | 800 | |
| `content_gap_loop_percent` | — | 25 | OP16-only |
| `hw_nit_limit` | 30 | 12 | OP16 1-nit panel tuning |
| `hw_nit_limit_pwm` | — | 12 | OP16-only |
| `histogram_enable` / `hist_*` / `hw_nit_lower_limit_dark` | — | present | OP16 histogram dimming |
| `strategy` / `frtc_capability` | — | 1 / 120 | OK |
| `sf_framerate_ranges` | — | 120,90,60,30,10 | plausible for LTPO |
| `partial_refresh_ratios` | — | 30,50,70,90,99,100 | OP16-only |
| `game_dynamic_te_enable` | — | true | |
| `sa_backlight_strategy` | `30:120`, `30:30` | `12:120`, `12:30` | 155 holds 120 Hz at 12 lux; GT2 needs 30 |
| `GameListV2` | absent | 17 games, **all** with `Fps` >120 (36 params, max **185**) | impossible on GT2 |

The new-schema keys are understood by the donor `oplus-services.jar` (all key strings are
present), so the file will parse. But the values are tuned for the OP16 panel; on GT2 they
are the likely cause of the low-brightness flicker / "dark snap" and of 165/185 fps
requests. See decision D2.

---

## 4. Auto-brightness LUT (`system_ext/.../display_brightness_config_common.xml`)

* GT2: 75,027 B, 48 `lux_table` ids (0..47).
* PORT: 88,051 B, 52 `lux_table` ids (0..47 + 49..52), id 48 missing.
* Every common id 0..47 is **identical** between GT2 and donor (verified pair-by-pair).
* Donor adds ids 49-52 and extra HBM rows on id 42
  (`140000/150000/160000 lx → 1400/1600/1800`), i.e. a panel that goes far above GT2's
  ~1000-nit HBM. Harmless in the dark, wrong at direct sunlight.

Action: restore GT2 bytes. Auto-brightness then uses the GT2 panel's real HBM ceiling.

---

## 5. Color modes

* `ro.oplus.display.colormode.vivid=102 / soft=101 / cinema=101 / colorful=100` are
  **identical** in GT2 and PORT. ✅
* GT2 qdcm contains `vivid_V1`, `sRGB_V1`, `adapt_sRGB`, `adapt_P3`, `cinema_P3`,
  `colorful_P3`, `Native`, HDR modes, so all four GT2 presets have real calibration. ✅
* `oplus.product.display_features.xml` removals vs donor:
  `colormode_standard_support`, `allbrightness_colorappearance`,
  `enhance_brightness_with_uidimming`, `dolby_vision_support` — plus one invention:
  `dual_sensor_support`.
  * `dolby_vision_support` off is correct (GT2 has no DV display panel).
  * `allbrightness_colorappearance` / `enhance_brightness_with_uidimming` off is safer on GT2.
  * `colormode_standard_support` is the only one that can *hide a UI mode* (Standard/sRGB).
    GT2 has `sRGB_V1` calibration, so it can support it. See D3.
  * `dual_sensor_support` is not in the donor and not in GT2's own feature list; GT2 already
    advertises `dual_lightsensor_support`. Unverified, may affect auto-brightness with two
    sensors. Recommend removing it unless a test proves it is required.
* No display feature is missing overall: every feature GT2 had in
  `oplus.product.feature_multimedia_unique.xml` is present in PORT's
  `oplus.product.display_features.xml` (moved file, not lost).

---

## 6. Resolution

* PORT added `ro.oplus.resolution.high=1440,3216`, `low=1080,2412` — **correct GT2 geometry**
  (1440×3216 ⇔ 1080×2412 at the same 20:9). Donor had 1272×2772 / 1080×2354, so leaving
  donor's values would have been a real bug.
* GT2 stock has no such props; it switched resolution through
  `oplus_customize_screen_resolution_adjust`. PORT also restores that settings item with
  `value="1"` (smart resolution **on by default**, inherited from donor).
* The props are consumed by `oplus-services.jar` (`ro.oplus.resolution.high/low` are present
  as literals), so on COS17 they are needed. Keep them, but validate the default (D1).
* `debug.sf.predict_hwc_composition_strategy` is `0` on GT2 and `1` in PORT (GT2 vendor
  build.prop). Unrelated to gamma but worth aligning.

---

## 7. EyeProtect data (verdict: content good, one mapping suspect)

COS17 expects `my_product/vendor/etc/EyeProtect/<panel>_<mode>_eyeprotect_data.xml`;
GT2 stores the same data in `odm/etc/`. PORT relocated 8 files. Hash comparison against
GT2 `odm/etc`:

| PORT file | equals GT2 |
|-----------|-----------|
| `samsung1024_s6e3hc3_eyeprotect_data.xml` | ✅ `samsung1024_s6e3hc3_eyeprotect_data.xml` |
| `..._cinema_...` | ✅ cinema |
| `..._colorful_...` | ✅ colorful |
| `..._srgb_...` | ✅ srgb |
| `..._cm2_standard_...` | ✅ srgb (mapping chosen by port) |
| `..._cm2_vivid_enhance_...` | ✅ colorful |
| `..._cm2_vivid_standard_...` | ❌ = **cinema**, not a GT2 file |
| `..._adapt_...` | ✅ srgb |

`cm2_vivid_standard` duplicates `cinema`; in donor semantics "vivid standard" equals the
**default** eyeprotect data. Eye comfort tint may be wrong only in that one mode. See D4.

---

## 8. What is already correct (do not touch)

`display_apollo_list.xml`, `display_curve_map.xml`, `display_dc_pcc_para.xml`,
`multimedia_display_perf_list.xml`, `display_brightness_app_list.xml`,
`display_brightness_config_default.xml`, all `qdcm_calib_data_samsung_S6E3HC3*`,
all `ltm_config_samsung_S6E3HC3*`, `snapdragon_color_libs_config.xml`,
`irissoft_*`, `display_brightness_config_*` panel bindings, the GT2 display HAL/`.so`
stack (mapper only differs by GNU build-id), GT2 overlay APKs (cutout / light sensor /
AON), `ro.oplus.display.colormode.*`, panel init and `init.qti.display_boot.rc`.

---

## 9. Decisions (locked 2026-12-12)

* **D1 — resolution:** smart resolution default **ON** (`oplus_customize_screen_resolution_adjust=1`),
  keep `ro.oplus.resolution.high=1440,3216` / `low=1080,2412`.
* **D2 — VRR config:** keep the **COS17 schema** (new keys), but with **GT2 values**:
  `timeout=4000`, `content_threshold=60`, `content_gap_ms=200`, `hw_nit_limit=30`,
  drop histogram/`hw_nit_limit_pwm`/`partial_refresh_ratios`/`game_dynamic_te_enable`,
  `sa_backlight` 30-lux floor, every `Fps` and game param **≤120**.
* **D3 — display features:** re-add `colormode_standard_support`, remove
  `dual_sensor_support`.
* **D4 — EyeProtect `cm2_vivid_standard`:** map to the **default** eyeprotect data
  (`samsung1024_s6e3hc3_eyeprotect_data.xml`), not cinema.

Slider minimum stays **8/8191 in the RRO only**; the restored table keeps `min="4"`,
so the bottom of the slider is reachable and there is no dead zone.
Confirmed in `product/overlay/Gt2FpFrameworkOverlay/Gt2FpFrameworkOverlay.apk`:
`dimen/config_screenBrightnessSettingMinimumFloat = 0.000976682` (= 8/8191).

Two extra prop groups found after the decisions:

* **COS17 props with no GT2 counterpart — keep the donor value** (the port had drifted):
  `persist.oplus.display.minifps.normalize` was **false** in PORT but **true** in donor;
  enforce `true`, plus `persist.oplus.display.vrr.pdfr=1`,
  `persist.oplus.display.vrr.high.load.refresh.rate=1`,
  `sys.oplus.display.refreshrate_thread=true`.
* **vendor/build.prop SurfaceFlinger keys — restore GT2**:
  `debug.sf.predict_hwc_composition_strategy` was **1** in PORT (**0** on GT2) and
  `ro.surface_flinger.game_default_frame_rate_override` was **120** (**60** on GT2).
  The new pipeline takes GT2's vendor partition, so this is only a guard.

## 10. `stage30_display.py` (implemented, tested)

`v2/scripts/stage30_display.py` owns every item above. Idempotent, supports
`--dry-run` and `--check`, tested on two synthetic trees:

* port-like tree (155 leftovers): 22 files → `--check` PASS after one run,
  second run "no changes".
* donor-like tree (OP16 `my_product` + `system_ext`): 67 changes → `--check` PASS,
  second run "no changes".
* tamper test: editing the table to `min="827"` or `minifps.normalize=false`
  makes `--check` fail; a normal run heals it and the table hash returns to
  `20c5ffac`.

Result on both test trees:

| check | result |
|-------|--------|
| `samsung1024` sha | `20c5ffac` (GT2) |
| `multimedia_display_feature_config` sha | `fb7356d9` (GT2) |
| `display_brightness_config_common` sha | `80daa7c7` (GT2) |
| EyeProtect `cm2_vivid_standard` sha | `23796887` (GT2 default) |
| whole `my_product/vendor/etc` display set | byte-identical to GT2 (8 files + EyeProtect) |
| donor panel files (`AA688_P_3`, `*_P_3.xml`, `multimedia_display_*` extras) | pruned |
| refresh rate ids 4-8 | 0 |
| VRR `Fps` >120 | none; game set = 60/90/120 |
| VRR timeout / threshold / hw_nit_limit | 4000 / 60 / 30 |
| `persist.brightness.apollo` | 1 |
| `min="827"` / `normal_min_brightness` / `usehwc` / `uhdr` / `new.animation` | gone |
| `minifps.normalize` | true (donor) |
| vendor `predict_hwc` / `game_default_frame_rate_override` | 0 / 60 (GT2) |
| `colormode_standard_support` / `dual_sensor_support` | present / gone |
| resolution default | 1 |


Stage order inside the script: prune donor panel files → restore GT2
`my_product/vendor/etc` display set (+ `system_ext` brightness configs) →
relocate EyeProtect → props → VRR JSON → refresh-rate ids → feature flags →
resolution default → verify.

