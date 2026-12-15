# Stage 103 — Game HAL V2 / gameinference / OPlus vibrator

Script: `v2/scripts/stage103_game_hal_v2.py` (idempotent), then
`python3 v2/scripts/stage90_package.py --parts odm,vendor,system_ext,product`.

## Root causes fixed

| Feature | Cause | Fix |
|---|---|---|
| GPU Control Panel, GPA4, joystick + per-game common settings | Port registered gameopt **V1**; donor `oplus-framework.jar` gates every `notifyCommon*`/`registerCallback` behind `checkVersionAtLeast(2)` (`REMOTE_VER_V2=2`), silently skipping them | Plant donor **V2** service (`vendor.oplus.hardware.gameopt-service`, 5.36 MB) + `gameopt-V2-ndk`, `hummingbird-V1-ndk`, `performance-V1-ndk`, `libosensenativeproxy_client.so`, `libtinyxml2.so` into `odm/lib64`; manifest `<version>2</version>`; merged rc: donor stanza (root, `SYS_NICE SYS_ADMIN`) auto-starts (donor ships disabled+oneshot) and keeps the port's GT2 `/proc/game_opt` chmod block |
| Performance HAL version mismatch | Port service/manifest were V1; donor framework/linking expects V5 | Plant donor `vendor-oplus-hardware-performance-V1-service` binary (links `performance-V5-ndk`) + performance V1–V5 NDK libs; manifest `<version>5</version>` |
| ColorX SR / frame interpolation dead (`[GisBridge] get gameinference service failed`) | `vendor.oplus.hardware.gameinference-service` missing entirely: no binary, manifest, rc, SELinux types or service context | Plant donor service + `vendor.oplus.hardware.gameinference.xml` manifest + donor rc (oneshot/disabled, `start gameinference` on demand) + `gameinference-V1-ndk.so`; add `hal_gameinference_default{,_exec}` + `hal_gameinference_service` types, attributesets and donor allow rules (`_202604`→`_32_0`) to `vendor_sepolicy{,_debug}.cil`; service/file contexts in vendor + odm precompiled contexts |
| 4D / game vibration dead | Donor framework vibrator path (`IOplusVibratorManager`, `LinearMotorVibratorManager`) needs the donor AIDL vibrator HAL `vendor.oplus.hardware.oplusvibrator.IOplusVibrator`; port only had GT2 `vendor.qti.hardware.vibrator.service` | Plant donor `vendor.oplus.hardware.vibrator-service` + vibrator V2/richtap V2/oplusvibrator V2/aac/si/effect libs + `vibrator-default.rc` (env: `RICHTAP_DEVICE_PATH=/dev/awinic_haptic`, `ENV_RICHTAP_CONFIG_PATH=/odm/etc/aac_richtap.config` — GT2 file already in odm) + `vibrator-default.xml` manifest + `/odm/etc/vibrator/vibrator_effect.json` + 8116 def/soft effect bins. Disable qti service (rc stanza removed, manifest deleted) so only one process registers `android.hardware.vibrator.IVibrator/default`. GT2 kernel already provides `aw8697` + `qcom-hv-haptics` (`/dev/awinic_haptic`, `/sys/class/qcom-haptics`). |

Extra donor SELinux allows filtered to types that exist in the port policy
were added for `hal_gameopt_oplus_aidl` (V2: `perf_event`, `sys_admin`,
thermal binder, stats service find, kgsl/sysfs/proc/cgroup/configfs,
memfd to urcc/performance/osense, init socket connect) and
`hal_vibrator_default` (system_suspend, input/block devices,
`vendor_configs_file` read for the effect JSON).

`libui.so` in `odm/lib64` was replaced with the donor odm copy: the GT2
copy needs `android.hardware.graphics.common-V2-ndk_platform.so`, which
exists in neither GT2 stock nor donor images (A17 is on V7), so anything
linking odm `libui.so` (gameinference) could not load. Donor
`graphics.common-V7-ndk`, `allocator-V2-ndk` and
`libaconfig_storage_read_api_cc` were planted into `vendor/lib64`.
Transitive `NEEDED` closure of all four planted services was verified
with `readelf` — every library resolves in odm/vendor/system_ext/product/system.

## Pre-existing SELinux inconsistency repaired (found by hash audit)

`odm/etc/selinux/precompiled_sepolicy{,_debug}` shipped in the tree was
GT2-era: its `.sha256` side files did **not** match the donor
plat/system_ext/product CILs actually flashed (plat computed
`ff615285…` vs stored `dd71953f…`; system_ext computed `ae6b746d…` vs
stored `377c0b2d…` and vs its own side file `85259eec…`; product computed
`d1e28ca7…` vs stored `3f7d8fdd…`). The precompiled policy was therefore
rejected at every boot and secpolicyd recompiled from CIL — which is why
earlier vendor CIL edits (e.g. stage99) took effect despite the stale
binary.

Stage 103 rebuilds both binaries with `secilc -m -M true -G -N -c 30`
(Ubuntu secilc 3.9 in `/tmp/opencode/secilc_pkg`) from
plat_nocap (donor `plat_sepolicy.cil` minus the one
`(policycap functionfs_seclabel)` line this libsepol rejects; the 5.10
kernel predates that capability anyway) + `plat_pub_versioned{,_debug}.cil`
+ tree system_ext/product/vendor CILs, and rewrites **all** hash files
with the verified Android algorithm `sha256(cil || mapping/202604.cil)`
(plat uses the *system* mapping file; system_ext/product use their own):

- plat `ff615285015d…` (= donor system side file, unchanged in system.img)
- system_ext `ae6b746d63ba…`, product `d1e28ca7be17…` (side files in those
  partitions updated to match; product was already correct there)
- debug plat `921db43a7d40…` and product `c8737f18d1d0…` reproduce the
  donor's own stored debug hashes exactly — independent confirmation.

Verified with checkpolicy: rebuilt policy has 5378 types incl.
`hal_gameinference_default`, 109,374 rules.

**Boot risk note:** the hashes now match, so the rebuilt precompiled
policy will be the one loaded (previously secpolicyd recompiled from CIL
every boot). The CIL inputs are unchanged except the appended stage103
block, and the secilc output was audit-dumped for the new types. If a
future bootloop appears, removing/mismatching one `.sha256` side file
falls back to secpolicyd CIL compilation.

## Battery / kernel — deliberately unchanged

- Charger V12 HAL is healthy and all its service dependencies exist.
- Smart/AI charge stays **off**: GT2 kernel lacks `ai_cv_curve` /
  `ai_cv_fc_thresh` nodes the donor logic needs.
- Wireless charging stays **off**: hardware absent; no
  `onwirelesscharger`/`wirelesscharge` flags restored.
- No kernel change required for gameopt V2 / gameinference / vibrator:
  GT2 kernel already exposes `/proc/game_opt/*`, aw8697 haptics and
  qcom-haptics sysfs. The donor `oplus_bsp_game_opt.ko` advanced nodes
  cannot be added (no source, 6.x module vs 5.10 kernel); the V2 service
  degrades gracefully over the nodes that exist. Per owner rule any
  future kernel edit belongs in `kernels/wild-510` first — none needed.
- `powermodel` donor service was **not** transplanted: its config targets
  a different SoC and its consumer is `oplus-lbs-services`, not
  battery/games.

## Verification (static, no device)

- ELF closure: all `NEEDED` of the 4 services + planted libs resolve.
- Manifests in tree: gameopt v2, performance v5, gameinference, vibrator v2.
- `dump.erofs` listing of rebuilt images after stage90 (see STATE.json).
- checkpolicy dump of rebuilt `precompiled_sepolicy` contains the new types.

Still needs on-device confirmation: boot, `service list | grep -i game`,
`lshal | grep -E 'gameopt|gameinference|vibrator'`, a game session with
GPU panel + SR/frame-interpolation toggles, and a vibration test.

## Bootfix & Live Verification (stages 104–110)

### 1. VNDK v32 Shadow Fixes (`stage104`, `stage106`)
- **`stage104_bootfix.py`**: Restored GT2 stock `odm/lib64/libui.so` (and `odm/lib/libui.so`) and restored legacy mismatched `precompiled_sepolicy` `.sha256` side files so `secpolicyd` compiles CILs on boot.
- **`stage105_vendorlibs_bootfix.py`** (superseded): Tried placing A17 `libcutils.so` and `libprocessgroup.so` in `vendor/lib64/`, which shadowed VNDK v32 and failed with 7/9 missing C++ symbols against VNDK v32 `libc++.so`/`libbase.so`, breaking vendor services including USB/ADB.
- **`stage106_vndk_shadow_bootfix.py`**: Removed all three VNDK v32-shadowing A17 libraries (`vendor/lib64/libcutils.so`, `vendor/lib64/libprocessgroup.so`, and `odm/lib64/libtinyxml2.so` which had broken `libsnapdragoncolor-manager.so` `StcOrderParserImpl::Init()` with `SIGSEGV` in `composer`). Restored clean boot (`sys.boot_completed=1`), working `composer`, `surfaceflinger`, `vibrator`, and USB/ADB.

### 2. In-Place `*17.so` ELF `.dynstr` Isolation (`stage109`)
- `stage107` (`patchelf --set-rpath`) rewrote ELF program headers on 16KB-aligned donor binaries, and `stage108` (`setenv LD_LIBRARY_PATH` in `.rc`) was stripped by Android `init` (`AT_SECURE` / SELinux transition).
- **`stage109_a17_inplace_soname.py`** solved this cleanly without altering any ELF layout or size: extracted the 10 required donor Android 17 libraries directly to `odm/lib64/` under exact same-length `*17.so` names (`liba17.so`←`libc++.so`, `libbs17.so`←`libbase.so`, `libcuti17.so`←`libcutils.so`, `libprocessgro17.so`←`libprocessgroup.so`, `libtinyxm17.so`←`libtinyxml2.so`, `lib17.so`←`libui.so`, `libbind17.so`←`libbinder.so`, `libgralloctyp17.so`←`libgralloctypes.so`, `libuti17.so`←`libutils.so`, `libapexsuppo17.so`←`libapexsupport.so`) and patched `DT_NEEDED`, `DT_SONAME`, and `VERNEED.vn_file` in-place inside `.dynstr` across the 3 service binaries (`gameopt`, `performance`, `gameinference`), the 10 `*17.so` libs, and the 4 donor-only NDK client libs.

### 3. Live Device Verification (`2ddcd81c`)
- Boot completed (`sys.boot_completed=1` in 25.3s); zero `restarting` services and zero `CANNOT LINK` errors.
- `vendor.oplus.hardware.gameopt-service` (V2): `running`, registered `vendor.oplus.hardware.gameopt.IGameOptHalService/default`, active during `com.kiloo.subwaysurf` session (`HIGHPERF`, `notify freq control`, `shelltemp`).
- `vendor-oplus-hardware-performance-V1-service` (V5): `running`, registered `vendor.oplus.hardware.performance.IPerformance/default`, unblocked `mediaserver` (`OplusVideoBoostUtils`) and live video wallpapers.
- `vendor.oplus.hardware.vibrator-service`: `running`, registered `android.hardware.vibrator.IVibrator/default`.
- `vendor.qti.hardware.display.composer-service` & `irisfeature-service`: `running`.

### 4. `com.oplus.gtmode` Priv-App Fix (`stage110`)
- **`stage110_gtmode_privapp.py`**: Live logcat showed `com.oplus.gtmode` crashing with `SecurityException: getCurrentUser() requires android.permission.INTERACT_ACROSS_USERS`. Moved `my_product/app/GTMode` → `my_product/priv-app/GTMode`, added `my_product/etc/permissions/privapp-permissions-com.oplus.gtmode.xml`, and updated `my_product` configs.
