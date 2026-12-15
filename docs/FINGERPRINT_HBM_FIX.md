# Fingerprint full-screen HBM flash — root cause & fix (stage87)

## Symptom
Pressing the under-display fingerprint on the COS17 port flashes the whole
screen at HBM brightness instead of only brightening the finger area.
GT2 stock (A15) does not flash.

## Verified mechanism (stock GT2 SystemUI A15 vs donor COS17 SystemUI)

Identical in both (verified by dexdump/disassembly):
- `OnScreenHighLightControl.highlightControl(true)` →
  `talkToSurfaceFlingerForHighlight` (SF transact 20005) +
  `hbmControl(true)` → DP HAL feature 22 → HAL writes
  `/sys/kernel/oplus_display/hbm=1` (global HBM) +
  `controlPartialUpdate(false)` (vendor display-config HAL).
- HAL service binary (`vendor.oplus.hardware.displaypanelfeature@1.0-service`)
  is byte-identical to GT2 stock; vendor_dlkm is GT2 stock.
- SF (A15 GT2 vs A17 donor): transact 20005 handler and
  `getDisplayPanelFeatureValue(211)` fpType handling are equivalent
  (both only test fpType bit2). No 0x400-style regression in SF.

The flash is masked by the app dim-layer window
`OnScreenFingerprintDimLayer` (opaque black ImageView, type 2315), which
`UiMech.initWindow/initDimLayerWin` creates only when:
`isSupportOpticalFps && !isDisableAppDimLayer && !isLocalHBM`
(dump-verified in both GT2 stock `initDimLayerWin` and COS17
`access$initWindow`: local-HBM devices use the kernel/SF dimlayer path
instead and never create the app window).

COS17 regressions vs GT2 stock in `KeyguardFeatureOption`
(classes4.dex, Lambda3 delegates):
- `isLocalHBM` itself is unchanged (case 0: `fpType!=-1 && fpType&0x10`,
  same as GT2 stock `$2` lambda). The new `isLocalHBMAccel` delegate
  (case 13: `&0x10 && &0x400`) only picks the pressed-icon asset.
- `isDisableAppDimLayer` ($r8$lambda$vh89..., case 15): GT2 stock falls
  back when `fpType==-1`; COS17 falls back when `fpType==0`
  (udfps + `oplus.software.display.fingerprint_disable_dimlayer`, which
  the port ships in `oplus.product.feature_multimedia_unique.xml`)
  → returns true → app dim layer suppressed
  (`notifyHighlightVisibleUpdate` early-return, window never created).
- Combined with the `!isLocalHBM` creation gate, the masking window is
  missing while feature-22 global HBM still fires → full-screen flash.

## Fix (stage87, framework/SystemUI side — in ROM files, not live-only)
`v2/scripts/stage87_fingerprint_hbm.py` patches donor `SystemUI.apk`:
1. classes4.dex @0x59C1DC — vh89 body → `const/4 v0,#0; return v0`
   (`isDisableAppDimLayer == false`, restoring GT2-stock result).
2. classes3.dex @0x4CB59A — `access$initWindow` codeoff 0x3b
   `goto skip-dim-window` → `nop` (dim window always created on optical).
3. Dex SHA1/Adler32 refreshed; stale `oat/` dropped; apk re-signed
   (SystemUI `sharedUserId=android.uid.systemui`, sole member — local
   key in `v2/50_patches/systemui-resign.keystore`; backup of the pristine
   donor apk in `v2/50_patches/SystemUI.apk.orig`).
4. `stage90 --parts system_ext` repacks system_ext.img + zip.

Verified: `stage87 --check`, dexdump of both sites in the final apk,
zip CRCs valid, `apksigner verify` OK, patches present inside the
rebuilt `v2/40_out/images/system_ext.img`, oat files absent.

## On-device verification (when the device is back)
- Flash the zip (includes stage31 system patch too), boot, unlock with FP:
  screen should dim (black mask) with only the finger area bright.
- `adb logcat | grep -iE "initDimLayerWin|isLocalHBM val|fpType|sOnScreenFingerprintType"`
  Expect `initDimLayerWin` logged at SystemUI start and no flash.
- If SystemUI fails to start (signature enforcement surprise), restore
  `v2/50_patches/SystemUI.apk.orig` into the tree and re-run stage90.

## Rollback
`cp v2/50_patches/SystemUI.apk.orig v2/30_tree/system_ext/priv-app/SystemUI/SystemUI.apk`
(+ restore oat from a fresh stage10 tree), then re-run stage90.
