# GT2Pro tweaks module → ROM bake (stages 88/89/91/93/94)

The KernelSU tweaks module (`gt2pro_cos17_tweaks`, slimmed to v1.46) made
boot slow (post-fs-data mounts, pm-install at boot, hook init). Its useful
behaviour is now owned by the ROM images; the module is optional.

## Baked into ROM images

| Feature | Where | Stage |
|---|---|---|
| FP dim-layer flash fix | SystemUI dex patches | 87 |
| FP brightness-stuck-at-zero fix | SystemUI dex (`if-ge`→`if-gez`) | 89 |
| ABC short-term-model poisoning fix | `services.jar` classes2 `ShortTermModel.set` → `return-void` (lockscreen FP path) | 93 |
| Stuck-black AOD panel watchdog + heal | `gt2pro_dpi_watch.sh`: SF-current/policy confirms, KEYCODE_SLEEP/WAKEUP heal cycles until clean, log `/data/local/tmp/gt2pro_bright_watch.log`; DPI `STATE_DIR` moved to `/data/local/tmp/gt2pro_tweaks` (shell domain cannot write `/data/adb`) | 94 |
| Fingerprint style overlays registered | 22 `SystemUIFingerprintRes_*.apk` moved `my_product/overlay` → `product/overlay` (donor OMS does not scan my_product) + fs_config/file_contexts entries | 95 |
| 5GHz SoftAP + BT coex ini keys | `vendor/etc/wifi/qca6490/WCNSS_qcom_cfg.ini` (normalized: `#OplusVersion=2099123102` + keys + `END`; stock 5GHz bonding key preserved) | 88 |
| SoftAP band force (5Gband1) | `oplus-wifi-service.jar` dex: `isSoftapInOnly2GRegion`→false, `pickSoftapBand` "2G"→"5Gband1"; fs-verity meta regenerated (oracle-verified), stale oat dropped | 91 |
| Dual-LED flash daemon | `system_ext/bin/gt2pro_flashd` + init service `gt2pro_flashd.rc` (boot_completed) via `gt2pro_flashd.sh` sh wrapper (init cannot execv a `system_file` binary directly — no shell entrypoint; supersize.rc pattern) | 88 |
| Gemini corner-swipe, super_size sync, carrier cleanup, sched/ostats, AudioxService start, saved-DPI prop | `system_ext/bin/gt2pro_runtime.sh` oneshot init service | 88 |
| DPI persist watcher + reboot relay | `system_ext/bin/gt2pro_dpi_watch.sh` long-running init service (derived from slim module service.sh; flashd/Audiox launches removed) | 88 |
| LSPosed app (power menu, flash QS slider + bridge, DPI/resolution guards, AppZygote/Hans guards, ContextualSearch perm, Dolby redirection) | `system_ext/priv-app/GT2ProTweaks/GT2ProTweaks.apk` (rebuilt slim, FP hooks excised from source) — **enable its scopes in LSPosed manually** | 88 |
| Empty carrier config | `my_region/etc/extension/oplus_carrier_config.xml` | 88 |

Props from the module's `system.prop` were verified already present in
the ROM tree (density screenzoom tables, Dalvik heap 384m/512m/0.75/
2m/8m, brand/series). `ro.product.authentication=0` was deliberately
**not** baked (ROM ships the real cert value).

## Dolby — why LSPosed priv-app, not a dex patch

The native stack is already ROM: `libswdap_v3_6.so`, DAX service,
`multimedia_dolby_dax_default.xml`, `features_audiox.xml` (identical
to the module overlays). The missing behaviour is the donor
AudioEffectCenter's AudioX-engine redirection
(`AudioxService.J()`, `c0.a` f/g/d/e/h/i/b/c, preset binder,
`patchAudioxUuids`). That apk is `sharedUserId=android.uid.system`,
so it cannot be re-signed with a local key and in-place dex patching
would break its signature for the shared UID. The baked priv-app
LSPosed hook performs the redirection with no KSU module involved.
A full in-place dex rewrite of AudioEffectCenter remains a possible
future step (needs care: signature/shared-UID constraints).

## What the slim module still does (if kept)

- One-time persist-ini patch for already-provisioned devices
  (`/mnt/vendor/persist/wlan/WCNSS_qcom_cfg.ini` is generated on first
  boot; the ROM vendor ini covers fresh installs).
- Nothing else essential: DPI watcher, runtime fixups, flashd and the
  LSPosed app are ROM-owned now. The v1.46 module zip (scripts only,
  no APK, no overlays, no FP hooks) can be dropped without losing the
  four baked areas (Dolby via priv-app+LSPosed scope, BT/SoftAP via
  ini+stage91, Gemini via gt2pro_runtime).

Deliberately not baked (ROM versions kept, were "excellent"):
`realme_product_rom_extend_feature_216AC.xml`,
`my_region` app-features/oplus-feature (EU regionlock + extra
features), `sys_wifi_par_config_list.xml` thresholds (43/41).

## Verification (stage88/89/91 --check + image spot-checks)

- stage88 check: ini keys, flashd/carrier/runtime/dpi-watch/rcs
  present, priv-app apk hash == built apk + apksigner verify,
  fs_config/file_contexts entries present.
- stage89 check: stage87 sites + SB0 `if-gez` present in tree apk,
  dex SHA1/Adler valid, signature valid.
- stage91 check: SoftAP patches present in tree jar, dex valid,
  fs-verity meta root/size match patched jar, oat dropped.
- Image spot-checks after stage90: ini keys in vendor.img;
  flashd/scripts/rcs/priv-app in system_ext.img listing with correct
  uid/contexts; patched wifi jar bytes in system_ext.img
  (`12000f00` head, `5Gband1` string idx); carrier xml in my_region.img.

## Stage 92 — ContextualSearch baked (services.jar)

`ContextualSearchManagerService.enforcePermission` in the stage31
patched system image (`services.jar` classes2.dex) now returns
immediately (first insn → `return-void`), replacing the LSPosed hook
that skipped the check for SystemUI/Launcher callers (trade-off: the
check is skipped for all callers on this personal ROM). fs-verity
metadata regenerated (oracle-verified against the shipped meta),
stale services oat dropped, system.erofs repacked on top of the
stage31 image (backup: `v2/50_patches/system.img.pre92`).

The display_color_mode 256 clamp (formerly a system_server
ContentObserver hook) is now polled by the ROM init services:
`gt2pro_runtime.sh` clamps at boot, `gt2pro_dpi_watch.sh` clamps on
its 2s screen-on tick and clears `color_space_adjustment` +
`oplus_last_color_mode`.

## Stage 94 — stuck-black AOD panel watchdog (dpi_watch)

Captured live (2026-12-13): FP-from-AOD wake can leave the panel at
the AOD/dim level (SurfaceFlinger `current brightness`=1) while
`screen_brightness` is normal and the device is Awake — variant A
policy=BRIGHT (DPC commits 2296→3020, panel ignores them after an
SDM `pending_power_state_=3` DOZE_SUSPEND race), variant B
policy=DIM stuck at 8.0. Settings rewrites and
`cmd display set-brightness` do NOT revive the panel (tested);
only a sleep/wake cycle does, and a wake may re-land stuck, so
heals repeat. The shell-domain init service cannot read/write the
backlight sysfs node (SELinux `vendor_sysfs_graphics`), hence
panel brightness is read from `dumpsys SurfaceFlinger`
`current brightness:` (verified == sysfs node value). Heal uses
explicit KEYCODE_SLEEP(223)/WAKEUP(224). Backups:
`system_ext.img.pre94` (pre-watchdog), `.pre94v5` (v4 watchdog).

## Stage 95 — fingerprint styles via product/overlay

Settings' `FingerprintAnimStyleAdapter` enumerates
`OverlayManager.getOverlayInfosForTarget("com.android.systemui")`
(meta-data `fingerprint_icon/anim/sound` = Press packages). The 22
`SystemUIFingerprintRes_*.apk` overlays sat in `/my_product/overlay`,
which the donor OMS scan list does not include (only
`/product/overlay` etc.), so the styles page was empty despite the
files being present. Moved to `/product/overlay` with config
entries (original Oplus signatures kept — they match the recorded
SystemUI signature lineage; the stage87 local key is rejected for
overlays). Verified on device: all 22 registered, styles page
populated and selectable (2026-12-13).

## Still LSPosed-only (priv-app hooks, no KSU module needed)

These need runtime injection into other processes and cannot be
baked as ROM file/dex edits without breaking signatures
(`android.uid.system` apps cannot be re-signed):

- Dolby DAX redirection inside AudioEffectCenter (see above).
- Power-menu slider UI (Recovery/Fastboot buttons + relay).
- QS dual-flash level slider/detail panel UI (daemon is ROM-owned;
  the bridge writer is a system_server hook).
- "Extra small" 480dp radio option in Settings.
- ResolutionSwitch immediacy guards (ROM DPI watcher reapplies
  `wm density` instead; brief resets may be visible).
- AppZygote/HansCGroup deadlock guards (rare watchdog risk returns).
- Settings in-process DPI-reset blockers (watcher covers persist).

Enable the baked priv-app scopes in LSPosed for these. The slim
KSU module (v1.46) is then optional entirely.

## On-device tests pending

- Dolby preset switching in Settings (via priv-app hook) with/without
  LSPosed scope enabled.
- Hotspot on 5GHz Band 1 + BT audio during hotspot (coex).
- Gemini corner-swipe after fresh boot (ROM script reapply).
- Custom DPI survival across reboot (ROM watcher).
- FP unlock brightness not stuck at 0 (stage89/93; repro was intermittent).
- FP-from-AOD stuck-black episodes (stage94 watchdog): live heal
  verified 18:23 on instrumented build; v5 user test 18:34 normal
  across tries (no heal events needed that round).
