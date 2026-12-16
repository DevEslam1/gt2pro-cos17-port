# Kernel Summary — WildCustom v3.3 (`5.10.236-android12-WildCustom-v3.3-HZ250`)

Reference summary of the custom GKI kernel used by this ColorOS 17 port (`v2/scripts/stage20_boot.py` & `v2/scripts/stage90_package.py`).
*(The kernel source tree lives outside this git repository at `/run/media/eslam/linux/rom/kernels/wild-510/`.)*

## Active Binary in Port
- **Image:** `kernels/wild-510/out/boot_wild_custom_v3.3_hz250.img`
- **Size:** `201,326,592` B (`SHA-256: fbe0dff026c070ba087c4024f7032d7b648833ef6de667fd910afd5c54f25f98`)
- **Modules:** Stock GT2 `vendor_boot.img` + `vendor_dlkm.img` (`modules.load` deduped `376 → 373` by `stage20_boot.py`; `20062/20062` KMI CRCs matched, `0` mismatches).

## Included Kernel Features & Fixes
- **Root / Hiding / Mounts:** SukiSU-Nova (`CONFIG_KSU=y`, `CONFIG_KSU_FEATURE_ADBROOT=y`), `CONFIG_KPM=y`, SUSFS v2.4.0 (`CONFIG_KSU_SUSFS=y`, logging disabled), NoMount (`CONFIG_NOMOUNT=y`), Baseband Guard (`CONFIG_BBG=y`).
- **Scheduler / CPU / I/O / Memory:** `HZ=250`, `CONFIG_WQ_POWER_EFFICIENT_DEFAULT=y`, default `schedutil` governor (ignores bootloader `cpufreq.default_governor=performance`), `scaling_min_freq_limit` clamped to `[min_freq, max_freq]`, `oplus_locking_strategy` futex hook warning silenced, Samsung SSG I/O scheduler (`CONFIG_MQ_IOSCHED_SSG=y`, `CONFIG_MQ_IOSCHED_SSG_CGROUP=y`), `CONFIG_KSM=y` (runtime opt-in), `CONFIG_NTSYNC=y`, `KFENCE_SAMPLE_INTERVAL=0`.
- **Networking:** BBRv3 + FQ default (`CONFIG_TCP_CONG_BBR3=y`, `CONFIG_DEFAULT_BBR3=y`, `CONFIG_DEFAULT_FQ=y`), IPv6 NAT/Masquerade (`CONFIG_IP6_NF_NAT=y`, `CONFIG_IP6_NF_TARGET_MASQUERADE=y`).
- **Security Backports:** Linux `5.10.237–5.10.276` selective security fixes (Binder, f2fs/ext4/erofs, netfilter/IPv6 mcast with `__GENKSYMS__` KABI guards, USB, Bluetooth, ALSA, mm/audit/proc/cpufreq); AVB security patch `2026-12-01`.
- **Future Rebuild Flag:** `kernels/wild-510/build_kernel.sh` also has `CONFIG_MODULE_FORCE_LOAD=y` enabled for future kernel rebuilds.
- **Note on DTBO patches:** Charging warm-zone limits (`stage60`) and Bypass Charging `oplus,plc_support` (`stage115`) are patched in `v2/50_patches/dtbo.img`, not inside `boot.img`.
