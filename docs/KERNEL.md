# Kernel Summary — WildCustom v3.4 (`5.10.236-android12-WildCustom-v3.4-HZ250`)

Reference summary of the custom GKI kernel used by this ColorOS 17 port (`v2/scripts/stage20_boot.py` & `v2/scripts/stage90_package.py`).
*(The kernel source tree lives outside this git repository at `/run/media/eslam/linux/rom/kernels/wild-510/`.)*

## Active Binary in Port
- **Image:** `kernels/wild-510/out/boot_wild_custom_v3.4_hz250.img`
- **Size:** `201,326,592` B (`SHA-256: 2441dfab2104ec31d94a73de4e3336040333ff778dd2871cc66d6bbde50841d3`)
- **Kernel:** `5.10.236-android12-WildCustom-v3.4-HZ250` (Full LTO, Clang `r416183c`, `HZ=250`)
- **Modules:** Stock GT2 `vendor_boot.img` + `vendor_dlkm.img` (`modules.load` deduped `376 → 373` by `stage20_boot.py`; `20062/20062` KMI CRCs matched, `0` mismatches; full closure `45,848/45,848`, `0` unresolved).

## Included Kernel Features & Fixes
- **Root / Hiding / Mounts:** SukiSU-Nova (`CONFIG_KSU=y`, `CONFIG_KSU_FEATURE_ADBROOT=y`), `CONFIG_KPM=y` (KPM patch `kpimg` `0xe00`), SUSFS v2.4.0 (`CONFIG_KSU_SUSFS=y`, logging disabled), NoMount (`CONFIG_NOMOUNT=y`), Baseband Guard (`CONFIG_BBG=y`).
- **Build / ABI:** Full LTO (`CONFIG_LTO_CLANG_FULL=y`, ThinLTO disabled), `CONFIG_MODVERSIONS=y` and **`CONFIG_MODULE_FORCE_LOAD` disabled** (`# CONFIG_MODULE_FORCE_LOAD is not set`, matching stock GT2/v3.3); module compatibility is enforced by CRC matching, never by force-loading drifted modules.
- **Scheduler / CPU / I/O / Memory:** `HZ=250`, `CONFIG_WQ_POWER_EFFICIENT_DEFAULT=y`, default `schedutil` governor (ignores bootloader `cpufreq.default_governor=performance`), `scaling_min_freq_limit` clamped to `[min_freq, max_freq]`, `oplus_locking_strategy` futex hook warning silenced, Samsung SSG I/O scheduler (`CONFIG_MQ_IOSCHED_SSG=y`, `CONFIG_MQ_IOSCHED_SSG_CGROUP=y`), TEO cpuidle (`CONFIG_CPU_IDLE_GOV_TEO=y`, MENU removed), `CONFIG_KSM=y` (runtime opt-in), `CONFIG_NTSYNC=y`, `KFENCE_SAMPLE_INTERVAL=0`, `CONFIG_PM_WAKELOCKS_GC=y`.
- **Crypto / Compression:** ARM64 CE/NEON crypto (`CRYPTO_GHASH_ARM64_CE`, `CRYPTO_AES_ARM64_CE_CCM`, `CRYPTO_SHA1_ARM64_CE`, `CRYPTO_SHA512_ARM64_CE`, `CRYPTO_NHPOLY1305_NEON`), LZ4 6.6-LTS backport, Zstd 1.5.2 backport (`ZSTD_DEF_LEVEL=1`).
- **Networking:** BBRv3 + FQ default (`CONFIG_TCP_CONG_BBR3=y`, `CONFIG_DEFAULT_BBR3=y`, `CONFIG_DEFAULT_FQ=y`), IPv6 NAT/Masquerade (`CONFIG_IP6_NF_NAT=y`, `CONFIG_IP6_NF_TARGET_MASQUERADE=y`).
- **Security Backports:** Linux `5.10.237–5.10.276` selective security fixes (Binder, f2fs/ext4/erofs, netfilter/IPv6 mcast with `__GENKSYMS__` KABI guards, USB, Bluetooth, ALSA, mm/audit/proc/cpufreq); AVB security patch `2026-12-01`.
- **Note on DTBO patches:** Charging warm-zone limits (`stage60`) and Bypass Charging `oplus,plc_support` (`stage115`) are patched in `v2/50_patches/dtbo.img`, not inside `boot.img`.

## Verification (2026-12-16)
- Build `./build_kernel.sh`: 809 s, 0 errors; `out/.config` has `CONFIG_LTO_CLANG_FULL=y`, `CONFIG_LTO_CLANG_THIN` unset, `# CONFIG_MODULE_FORCE_LOAD is not set`.
- `verify_kmi.py`: `vmlinux exported symbols: 14697 | Checked .ko modules: 377 | Matched CRCs: 20062 | Mismatches: 0`.
- `stage20_boot.py --check`: `vendor_boot 456 ko + vendor_dlkm 373 ko, 45,848 imports, 45,848 matched, 0 unresolved, 0 mismatches, 0 provider conflicts`.
- `avbtool verify_image`: footer and `SHA256_RSA4096` vbmeta verified; `boot` SHA-256 descriptor verified; fingerprint `qti/taro/taro:12/SKQ1.221119.001/1779794507392:user/release-keys`, security patch `2026-12-01`.
- Temporary `fastboot boot` gate on `2ddcd81c` (boot_a untouched, still v3.3 `fbe0dff0…`): boot completed, KSU root OK, 511 modules loaded, Wi‑Fi connected (`TP-LINK 5G`, 11ac/5240 MHz, RSSI -80, IP 192.168.1.7), **no CCM/GCM/GHASH crypto errors**.

## Packaging
- `out/Image_v3.4` — `54,218,352` B, SHA-256 `f1a8ad590cbd7e96d9494daa5d72b5e8530ef29cacf437e5908d81758bc7a683`
- `out/Image_v3.4_nokpm` — `53,920,660` B, SHA-256 `e23f36330f475c6f5f733d4fe37175b2cfb87f4db20a00b8d9fd4b7008efc73f`
- `out/AK3_GT2Pro_COS17_WildCustom_v3.4_HZ250_KPM.zip` — `24,723,879` B, SHA-256 `1eadbb52b806f1fd86e68cce028dff8443c237c1e749b40ab11efc54a6e53905`
- Full changelog: `kernels/wild-510/out/CHANGELOG_V3.4.md`
