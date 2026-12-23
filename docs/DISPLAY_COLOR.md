# Stage 125 — Display Color Controls (KCAL-style RGB / Gamma / Saturation / Temperature)

## Overview

`v2/scripts/stage125_display_color.py` installs the privileged **DisplayColor**
app (`com.gt2pro.displaycolor`) and a root init-shell daemon that applies a
compositor color matrix through **SurfaceFlinger transaction 1015**. It gives
manual color-grade controls on top of the existing ColorOS display stack:

| Control | Range | Default | Notes |
|---|---|---|---|
| Red gain | 0–200% | 100% | KCAL-style direct channel multiplier |
| Green gain | 0–200% | 100% | direct channel multiplier |
| Blue gain | 0–200% | 100% | direct channel multiplier |
| Saturation | 0–200% | 100% | Rec.709 luma-weighted saturation matrix; 0 = grayscale |
| Gamma / mid-tone | 50–200% | 100% | brightness approximation `2^(1 - pct/100)`; 100% neutral |
| Color temperature | 3000–8500 K (step 100 K) | 6500 K | Tanner Helland RGB approximation, normalized to 6500 K |

The app also has an enable switch and **Reset to defaults** button. Every
change is persisted in `Settings.Global` and applied within ~2 seconds.

## Why this route (not KCAL sysfs)

* The locked WildCustom v3.4 kernel (`5.10.236-android12-WildCustom-v3.4-HZ250`)
  has no KCAL / `rgb_gain` / gamma sysfs and no `oplus_display` color nodes.
  Modifying the kernel is out of scope and the kernel is kept untouched.
* The Oplus/Qualcomm display color HAL (`vendor.display.color@1.0-service`)
  exposes `setPCCCfg` / `setGammaCfg` / picture-adjustment, but those are
  panel PCC/gamma paths that overlap with the stage97 Direct Backlight PCC LUT
  (`my_product/vendor/etc/display_apollo_list.xml` with coefficients `1.00000`).
  Driving that HAL could disturb Direct Backlight calibration and requires a
  native HIDL client.
* SurfaceFlinger transaction 1015 is a compositor-level client color matrix
  that composes with SF's global saturation/daltonizer path and existing Oplus
  color modes, while leaving the kernel, Direct Backlight XML/PCC and display
  HAL services untouched. It is applied as a 4×4 matrix to the final composited
  image, so it affects the whole UI and is fully reversible by sending the
  identity matrix.

## Matrix generation

`ColorMatrix.java` builds `Sat(s) * Diag(dr, dg, db)` from the slider values:

* Color temperature uses the Tanner Helland approximation normalized to
  6500 K; the >6500 K side amplifies the deviation by 2.5× so cool temperatures
  visibly shift toward blue.
* Gamma maps 100% to 1.0; lower values brighten mid-tones and higher values
  darken them.
* RGB gains multiply each channel directly before saturation.
* Saturation uses Rec.709 luma weights (`0.2126`, `0.7152`, `0.0722`).

The 16 floats are stored as a column-major matrix string in
`Settings.Global gt2pro_color_matrix` and passed as:

```
service call SurfaceFlinger 1015 i32 1 f <m0> f <m1> ... f <m15>
```

with the last row/column identity (`0 0 0 1`) so SurfaceFlinger's last-row
check passes.

## Settings keys

All values live under `Settings.Global`:

| Key | Meaning |
|---|---|
| `gt2pro_color_enabled` | `1` enabled, `0`/unset disabled |
| `gt2pro_color_red` | Red gain 0–200 |
| `gt2pro_color_green` | Green gain 0–200 |
| `gt2pro_color_blue` | Blue gain 0–200 |
| `gt2pro_color_saturation` | Saturation 0–200 |
| `gt2pro_color_gamma` | Gamma / mid-tone 50–200 |
| `gt2pro_color_temp` | Color temperature 3000–8500 (K) |
| `gt2pro_color_matrix` | Derived 16-float column-major matrix |

## Installed components

Under `v2/30_tree/system_ext/`:

```
priv-app/DisplayColor/DisplayColor.apk
    MainActivity + ColorMatrix + DisplayColorStore (built/signed by stage125)
etc/permissions/privapp-permissions-com.gt2pro.displaycolor.xml
    WRITE_SECURE_SETTINGS privapp allowlist
bin/gt2pro_display_color.sh
    root shell-domain daemon:
      - waits for sys.boot_completed=1
      - reads gt2pro_color_enabled / gt2pro_color_matrix via cmd settings
      - validates 16 numeric floats and calls SurfaceFlinger transaction 1015
      - applies identity matrix when disabled (once on transition)
      - re-applies the stored matrix every 2 s while enabled so SF resets after
        screen wake/state changes are recovered
etc/init/gt2pro_display_color.rc
    init service user root / group root / seclabel u:r:shell:s0
    started on property:sys.boot_completed=1
```

`config/system_ext_fs_config` and `config/system_ext_file_contexts` get the
matching entries (script `0755`, APK/XML/rc `0644`, directories `0755`).

## SELinux

`vendor/etc/selinux/vendor_sepolicy.cil` and `vendor_sepolicy_debug.cil` get a
stage125 block:

```cil
;; BEGIN stage125 display color shell surfaceflinger allows
(allow shell surfaceflinger_service (service_manager (find)))
(allow shell surfaceflinger (binder (call transfer)))
;; END stage125 display color shell surfaceflinger allows
```

The daemon runs as uid 0 in the shell domain. SurfaceFlinger's backdoor
transaction 1015 requires `AID_SYSTEM` or the `HARDWARE_TEST` permission; its
native `PermissionCache::checkPermission` automatically grants uid 0, so root
in shell domain is sufficient once the binder call/find rules are present.

**Stage 104 compatibility:** precompiled policy binaries and their intentionally
mismatched `.sha256` side files are not touched. `secpolicyd` compiles the
CILs including stage125 at boot. Both normal and debug policies were verified to
compile with `secilc` 3.9 (`-m -M true -G -N -c 30`).

## On-device validation (after repack/flash)

```bash
# App installed as privileged
adb shell pm path com.gt2pro.displaycolor
adb shell dumpsys package com.gt2pro.displaycolor | grep -i WRITE_SECURE

# Open app and adjust sliders, or set directly:
adb shell settings put global gt2pro_color_enabled 1
adb shell settings get global gt2pro_color_matrix
adb logcat -s gt2pro_display_color

# Quick check of the daemon service
adb shell getprop sys.boot_completed
adb shell ps -A | grep gt2pro_display_color

# Reset to neutral
adb shell settings put global gt2pro_color_enabled 0
```

Expected: toggling the switch/sliders changes screen color within ~2 s without
reboot; turning off restores neutral color; Direct Backlight brightness curve
and existing Oplus color modes continue to work.

## Limitations / notes

* Gamma is a linear luminance/mid-tone approximation, not a per-panel LUT
  gamma; extreme values can clip highlights or crush shadows.
* Some protected/hardware-overlay video planes may bypass the client color
  matrix depending on HWC composition; normal UI and apps are affected.
* This stage is only present in `v2/30_tree` until images/ZIP are repacked.
* Rollback: run `settings put global gt2pro_color_enabled 0` (daemon applies
  identity), or remove the installed files/config entries via a future change.
