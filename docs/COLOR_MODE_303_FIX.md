# COLOR MODE 303 BOOTLOOP — root cause & permanent ROM fix (stage31)

> Recipe for future ports. Written after fixing it live on device
> `2ddcd81c` (Realme GT2 Pro) and baking the fix into the ROM
> (`v2/scripts/stage31_system_patch.py` → `v2/50_patches/system.img`,
> preferred by `stage90_package.py`).

## Symptom

Device reaches `boot_completed`, then ~90 s later `system_server`
dies and the phone restart-loops forever. Crash buffer:

```
*** FATAL EXCEPTION IN SYSTEM PROCESS: Color mode handler
java.lang.IllegalArgumentException: Invalid colorMode: 303
    at com.android.server.display.color.ColorDisplayService.setColorModeInternal(...)
    at com.oplus...ColorDisplayServiceExtImpl.setColorModeExt(...)
    at com.oplus...OplusFeatureColorMode.updateColorMode1(...)
    at com.oplus...OplusFeatureColorMode$ColorModeHandler.handleMessage(...)
```

## Root cause chain

1. Persisted secure setting `oplus_customize_color_mode=11`
   (carried over in dirty `/data` from the previous ROM — the main
   trigger; fresh installs don't have it).
2. `OplusFeatureColorMode.readCurrentColorMode()` reads that secure
   key (default depends on WCG flags, see Prevention below).
3. `updateColorMode1(11)` looks up the hardcoded static table
   `QCOM_COLOR_MODE_CONFIGS` (in `framework/oplus-services.jar`,
   `classes.dex` `<clinit>`, built via `putCfg(mode, config)`):
   mode 10 → intent **301**, mode 11 → **303**, mode 12 → **307**,
   modes 0–4/6/8 → 0/256/257/258/259/264.
4. It calls `setColorModeExt(303)`. AOSP `ColorDisplayService`
   validates against the composer-reported supported modes.
   The GT2 (NE2210-transplant) composer does **not** report 303
   (the donor OP16 panel does), so it throws
   `IllegalArgumentException: Invalid colorMode: 303` — uncaught on
   the handler thread → `system_server` death loop.

Mode **10 (intent 301) is valid on GT2** (verified live, stable).
Modes 11/12 (303/307) are not.

## Diagnosis recipe (any future occurrence)

```bash
adb shell logcat -b crash -d | grep -A15 "Color mode handler"
adb shell settings get secure oplus_customize_color_mode   # expect 11
# confirm the mapping in the framework jar:
#   extract framework/oplus-services.jar from the donor system image,
#   dexdump its classes.dex (-d), search putCfg / QcomColorModeConfig
#   constructions in <clinit> (const/16 intent values 301/303/307).
```

## Quick device fix (no reflash)

While the device is in a boot window (adbd appears each cycle):

```bash
adb wait-for-device
adb shell settings get secure oplus_customize_color_mode   # 11
adb shell settings put secure oplus_customize_color_mode 10
```

Persisted by the provider itself (typed value written correctly).
Deleting the key also works on this ROM (absent → safe default,
see Prevention). **Do not hand-edit `settings_secure.xml` bytes**:
it is ABX (binary XML) and the value is a typed int — string-pool
byte patches do not change the effective value, and the provider
may fall back to `settings_secure.xml.fallback`.

## Permanent ROM fix (stage31) — the actual trick

Patch the dex intents **303 → 256** and **307 → 256** (keep 301),
so any persisted/future 11/12 maps to the always-valid standard
intent 256 and can never crash contributed by this path again.

Verified const/16 sites in `classes.dex` of `oplus-services.jar`
(re-verify patterns before patching — assert in script):

| dex offset | bytes | meaning | action |
|---|---|---|---|
| `0x44561c` | `13 04 2d 01` | mode 10 → intent 301 | **keep** (valid on GT2) |
| `0x445634` | `13 03 2f 01` | mode 11 → intent 303 | → `13 03 00 01` (256) |
| `0x44564c` | `13 01 33 01` | mode 12 → intent 307 | → `13 01 00 01` (256) |

(`const/16 vX, #imm16` opcode `0x13`; imm16 little-endian at +2.)

Then, in order:

1. **Fix dex header**: SHA1 signature = `SHA1(file[32:])` written at
   `[12:32]`, then Adler32 = `adler32(file[12:])` written LE at
   `[8:12]`. (Order matters: signature first, checksum second.)
2. **Rebuild the jar** preserving every entry's metadata
   (compression type, timestamps, attrs) — only `classes.dex` changes.
3. **Regenerate fs-verity `.fsv_meta`** (the jar is fs-verity
   protected; a patched jar with the old meta will not load).
   Android `.fsv_meta` layout:
   `u32 version=1` + 256 B `fsverity_descriptor`
   (version=1, alg=1/SHA256, log_blocksize=12, salt_size=0,
   data_size, root_hash[64] (32 B used), salt[32]=0, reserved[144]=0)
   + zero-pad to 4096 + Merkle tree **top-level-first**
   (SHA256 per 4 KiB block, no salt, last block zero-padded;
   root = SHA256 of the top block).
   **Oracle check first**: regenerate the meta for the *original*
   jar and require byte-equality with the donor meta before
   trusting the generator (stage31 asserts this).
4. **Drop the stale oat** (`framework/oat/arm64/oplus-services.*`
   incl. their `.fsv_meta`) so ART re-dexopts the patched dex on
   first boot instead of trusting a checksum-mismatched oat.
5. **Repack `system.erofs`** from the donor tree with the donor
   UUID (`de94fb7d-eebd-5063-a40b-aca1a1c5bbe7`), donor
   `system_fs_config`/`system_file_contexts`,
   `-zlz4hc,12 -C 16384`, donor timestamp. Donor image paths carry
   the `/system` prefix — verify the rebuilt image's path set
   equals the donor's minus the dropped oat files (stage31 does).
6. **Flash & prove it**: fastbootd `flash system_a`, boot, then
   `settings put secure oplus_customize_color_mode 11` live —
   with the patch the device must stay up (11 now maps to 256).

Script: `v2/scripts/stage31_system_patch.py` (`--check` re-verifies
the built image). Stage90 prefers `v2/50_patches/system.img`.

## Prevention in ROM defaults (already in this port)

* **Keep `oplus.software.display.wcg_2.0_support` OFF** (stage30):
  `OplusFeatureColorMode.readCurrentColorMode()` picks its default
  from feature flags — with WCG2 on (donor default) the absent-value
  default resolves to mode 11 (→303 crash); with it off (GT2 stock
  also doesn't declare it) the default resolves to mode 1 (→256, safe).
* **Never drop required VRR config keys** (stage30 learned the hard
  way): `partial_refresh_ratios`, `sf_framerate_ranges`,
  `frtc_framerate_ranges` and the histogram family are parsed with
  `optJSONArray` + null-skip setters; a missing key leaves a null
  `Vector` that `OPlusSurfaceFlingerController.setRefreshInfoRecord`
  dereferences → identical bootloop signature, different thread
  (`oplus.vrr`). Values may be retuned; keys must exist.

## Related dirty-data traps found on the same device

* `device_provisioned=0` (global settings) hides the Settings
  search pill (`HomepageSearchFeature.isSearchDisabled` →
  `WizardManagerHelper.isDeviceProvisioned`) and can hide
  Developer Options entry. Fresh setup sets it to 1.
* `persist.radio.airplane_mode_on=1` carried in `/data/property`
  keeps the voice radio POWER_OFF every boot; ROM build.props
  correctly don't set it — clean your data or flip the prop once
  with `su -c 'setprop persist.radio.airplane_mode_on 0'` + radio
  re-toggle.
* Both SIMs `usage_setting=DEFAULT` in `telephony.db` ⇒
  `defaultVoiceSubId=-1` ⇒ voice radio stays off. ROM default is
  fine; dirty DBs may need the usage split
  (one sub `USAGE_SETTING_VOICE_CENTRIC=1`, data sub stays 0)
  or picking defaults in Settings → SIM settings.
* General rule: **a port is only as clean as its `/data`**. For
  major version jumps, Format Data is the supported path; every
  persisted secure/persist value from the old ROM is a potential
  cross-version landmine (color mode being exhibit A).
