# Stage 126 — Lock-Screen / Background App Freeze Fix

## Overview

`v2/scripts/stage126_background_freeze_fix.py` restores stock Realme GT2 Pro
global (EUEX) background behavior by removing two donor-only restrictive feature
flags from `my_region/etc/extension/com.oplus.oplus-feature.xml`:

| Flag | Action | Why |
|---|---|---|
| `oplus.software.hans_restriction_exp` | removed | Enables ColorOS HANS/OGuard freezing on non-China builds |
| `oplus.software.startup_strategy_restrict` | removed | Forces the China startup/broadcast restriction strategy instead of global |
| `oplus.software.hans_restriction` | ensured absent | Already removed by earlier fix; kept out to prevent China HANS mode |

Symptom addressed: apps and background work (music/streaming, downloads,
foreground services) stop or freeze as soon as the lock screen is locked, even
while the app is still running.

The stage edits only that one XML file. It does **not** touch the locked
WildCustom v3.4 kernel, SELinux policy, display/HAL files, stage97 Direct
Backlight, or the stage104 precompiled-policy state.

## Root Cause (from `oplus-services.jar` / `oplus-framework.jar` bytecode)

1. **HANS feature gate**
   - `com.android.server.hans.scene.OplusBgSceneManager.setMarketRegion()` reads
     `oplus.software.hans_restriction` (China) and
     `oplus.software.hans_restriction_exp` (non-China export) into its region
     feature fields.
   - `isHansFeatureEnable()` returns true when either China mode or the export
     feature is enabled; `isExpRegion()` also depends on
     `hans_restriction_exp`.
   - `OplusHansManager.initOther()` calls
     `mHansConfig.setHansFeatureEnable(OplusBgSceneManager.isHansFeatureEnable())`.
   - `OplusHansManager$HansConfig.updateHansEnable()` computes:

     ```text
     mHansEnabled = mIsDBConfigValid && mHansRUSEnable &&
                    mHansPropEnable && mAmsInitEnable && mFeatureEnable
     ```

     With `mFeatureEnable=false`, `mHansEnabled` is false even though stock GT2
     keeps `persist.vendor.enable.hans=true`.
   - `OplusHansManager.hansEnabled()` / `isReady()` gate the HANS cgroup
     freeze/unfreeze paths (`hansFreeze`, `HansCGroup`, `HansSceneManager`).
   - `OplusHansManager.hansDaemonEnable(false)` writes `sys.hans.enable=false`,
     clears `HansRUSEnable`, and calls `HansSceneManager.onHansDisabled()`,
     which stops the `/system_ext/bin/hans` daemon via `hans.rc`.
2. **OGuard / CpnProxy dependency**
   - `CpnProxyManager.isFeatureEnabled()` uses `hans_restriction_exp` for the
     non-China path.
   - `OGuardManager.bootCompleted()` requires
     `oplus.software.oguard.enable && (hans_restriction || hans_restriction_exp)`,
     so removing both restriction flags also disables OGuard's freeze path.
3. **Startup/broadcast restriction**
   - `OplusAppStartupConfig.initFeature()` sets
     `isExpVersion = !hasFeature("oplus.software.startup_strategy_restrict")`.
   - `OplusAppStartupManager$OplusStartupStrategy.initFeature()` sets
     `mIsExpVersion` with the same inverse test.
   - `OplusBrJobSchedulerService.init()` sets
     `mStartupStrategyFeatureOn = hasFeature("oplus.software.startup_strategy_restrict")`,
     switching the broadcast/send policy to the restrictive donor behavior.
   - Removing the flag restores the stock GT2 global/export startup and
     broadcast policy.

The stock GT2 EUEX file
(`work/unpacked/gt2/my_region/etc/extension/com.oplus.oplus-feature.xml`)
contains none of these three flags. The tree inherited
`startup_strategy_restrict` from the CN NE2210 donor and re-added
`hans_restriction_exp` in the older `fix_all_modes_pack.py` / region rebase
work.

## Features Intentionally Kept

- `persist.vendor.enable.hans=true` in `system_ext/etc/build.prop` — same as
  stock GT2; it is only a prerequisite input and the feature gate above is what
  disables HANS.
- `oplus.software.forwardly_freeze` in `my_stock/etc/extension/com.oplus.oplus-feature.xml`
  — present in stock GT2; kept as stock behavior.
- `oplus.software.oguard.enable` in `my_stock` — present in stock GT2; OGuard
  freeze still needs one of the removed restriction flags.
- `oplus.software.pms_app_frozen` in `my_region` — telephony components use it
  to query `OplusPackageManager.getOplusFreezePackageState()` (for example
  `OplusFreezePackageHelper` in `TeleService`); no system_server freeze path in
  the port jars is gated by this string, so it is left untouched to avoid
  changing telephony behavior.
- All unrelated donor/region flags (radio/smart5g, jobscheduler,
  `background_start_activity_permission`, etc.).

## Files Changed

- `v2/30_tree/my_region/etc/extension/com.oplus.oplus-feature.xml`
  - removed `oplus.software.hans_restriction_exp`
  - removed `oplus.software.startup_strategy_restrict`
  - verified `oplus.software.hans_restriction` is absent
- `v2/scripts/stage126_background_freeze_fix.py`
- `v2/STATE.json`
- `v2/README.md`
- `v2/docs/BACKGROUND_FREEZE.md` (this file)

No new CIL, APK, daemon, kernel, or partition image was added or built.

## Static Verification

```bash
cd /run/media/eslam/linux/rom
python3 v2/scripts/stage126_background_freeze_fix.py --check
python3 - <<'PY'
import xml.etree.ElementTree as ET
from pathlib import Path
p = Path("v2/30_tree/my_region/etc/extension/com.oplus.oplus-feature.xml")
t = p.read_text()
ET.fromstring(t)
for bad in (
    "oplus.software.hans_restriction",
    "oplus.software.hans_restriction_exp",
    "oplus.software.startup_strategy_restrict",
):
    assert f'name="{bad}"' not in t, bad
print("XML valid; HANS/restriction flags absent")
PY
```

The script is idempotent: a second run prints `no changes (already clean)`.

## Packaging (not yet done)

Stages 122–126 currently exist only in `v2/30_tree` and have not been repacked
or flashed. When ready, package the affected partitions:

```bash
python3 v2/scripts/stage90_package.py --parts my_product,my_region,system_ext,vendor
```

`my_region` is the only partition changed by stage126 itself; the other parts
carry the pending stage122–125 features.

## Device Validation (pending hardware availability)

After packaging and flashing, verify that HANS no longer freezes background
apps:

```bash
adb shell getprop sys.hans.enable        # expect false/0 after boot
adb shell getprop persist.vendor.enable.hans   # still true (stock)
adb shell dumpsys hans | head -80        # inspect hansEnabled / feature state
adb shell dumpsys activity hans          # if supported on this build
adb shell dumpsys activity oguard | head -80
adb shell getprop | grep -i hans
```

Functional test: start music/streaming or a long download or foreground
service, lock the screen for several minutes, then unlock and confirm playback
and progress continue without a 4-second/STANDBY freeze or process kill. Check
`logcat -b events | grep -i` and `dumpsys activity processes` if needed.

If the freeze persists on device, capture `dumpsys hans`, `dumpsys activity
oguard`, `getprop sys.hans.enable`, and the cgroup freezer state before changing
any other flags; also verify the flashed `my_region` XML actually contains the
removed flags as absent.

## Rollback

If any regression appears, re-add the removed lines inside `<oplus-config>` in
`v2/30_tree/my_region/etc/extension/com.oplus.oplus-feature.xml` and repack
`my_region`. Do not modify the locked kernel or stage104 policy side files.
