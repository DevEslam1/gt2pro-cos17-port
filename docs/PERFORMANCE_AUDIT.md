# v2 PERFORMANCE AUDIT — CPU / GPU / RAM / Vulkan / ZRAM

> **Historical snapshot (v3.3 era).** Current shipped kernel is WildCustom
> **v3.4** (Full LTO, `MODULE_FORCE_LOAD` off); see `v2/docs/KERNEL.md`.

Static comparison GT2 stock (H.19) vs port tree, plus WildCustom kernel
config (`out/.config`, v3.3-HZ250 build). No device attached; on-device
checks listed at the end.

## CPU

* Governor path is stock-shaped: `schedutil` + WALT (kernel
  `CONFIG_UCLAMP_TASK=y`, HZ=250). Author tuning in
  `init.kernel.post_boot-taro.sh` (kept, all guarded by `-w` checks):
  `sched_upmigrate 80 85`, `sched_downmigrate 70 75` (more willing to
  move work to big cores than stock), `sched_util_clamp_min_rt_default=128`,
  top-app `cpu.uclamp.latency_sensitive=1` + `uclamp.min=10`, and
  `input_boost_freq` +1344000 kHz on the Gold core.
  Trade-off to know: snappier foreground response, slightly higher
  idle/background power than stock. The old port shipped these on-device.
* PerfHAL configs (`vendor/etc/perf/*`) are GT2 stock except one
  author fix: a missing leading `/` in the
  `sched_group_downmigrate` node path in `targetresourceconfigs.xml`
  (correct fix, kept).

## GPU / Vulkan

* Adreno props identical to GT2 stock (`ro.hardware.vulkan/egl=adreno`,
  `ro.gfx.driver.1=…taro.api32`, HDR10 GPU target on). GPU governor is
  the stock kgsl `simple_ondemand` (kernel config present).
* **HWUI Vulkan is intentionally OFF** (`ro.hwui.use_vulkan=false`,
  skiavk overrides removed by `fix_video_skiagl.py`): the Adreno-12
  Vulkan HWUI/SurfaceFlinger path produced AV1 (Facebook Reels via
  dav1d) green-striping on this device; NE2210 ColorOS 17 alignment
  uses SkiaGL for UI. Games still get full Adreno Vulkan (ICD prop
  untouched). Do not flip this without re-testing video playback.
  (Cost: UI rendering uses GLES — slightly more CPU in compose.)
* `debug.sf.predict_hwc_composition_strategy`: an earlier perf script
  set 1; stage30 (display) set 0 and that wins — HWC composition
  prediction on the donor HWC + GT2 panel caused display defects.
  Kept at 0 deliberately.
* **Restored (stage85):** `debug.sf.disable_backpressure=1` — GT2 stock
  smoothness tuning that the donor tree dropped. Reduces
  producer-blocking jank in SurfaceFlinger; it is the stock GT2 setting.

## RAM / LMK

* Standard Dalvik heap props are identical to GT2 stock. OPlus dalvik
  props (growth 384m / size 512m / target 0.75) come from the donor —
  appropriate for the 12 GB tier, kept.
* LMK: port uses donor COS17 thresholds
  (`lmkd_super_critical_threshold_12g=1000` vs GT2 stock 2000, 8g tier
  800 vs 1500) and lacks GT2's `sys.lmk.oplus.force_use_old_strategy`.
  This is a matched pair: COS17 lmkd runs the new strategy (old-strategy
  flag irrelevant) with its own thresholds. The old port ran these on
  device without kill-happiness complaints. Kept as-is; changing back
  to GT2 values without the old strategy flag would be the inconsistent
  combination — don't mix.
* `debug.egl.hw=0` (GT2 stock only) not present in port: an A15-era EGL
  workaround; COS17 EGL stack doesn't need it (donor default HW on).

## ZRAM

* **Live runtime reality (verified on `2ddcd81c` running WildCustom v3.4):**
  * `product/bin/init.oplus.nandswap.sh` (triggered by `init.oplus.nandswap.rc` for SM8450 with RAM > 6 GB) runs after `init.kernel.post_boot-taro.sh` and configures **`zram0` = `5.5 GiB` (`5905580032` bytes)** with **`[zstdn]`** (`crypto_zstdn.ko`), **`vm_swappiness=120`** (via `oplus_bsp_zram_opt`), and starts **`[hybridswapd:0]`**.
  * `/data/nandswap/swapfile` (`2 GiB`) exists on `/data` and is used internally as **`hybridswap` backing storage** (so it intentionally does not appear in `/proc/swaps`).
  * `stage112` changed `vendor/bin/init.kernel.post_boot-taro.sh` `select_zram_comp_algorithm()` to prefer `lz4`, which is overridden at runtime by `init.oplus.nandswap.sh` (`zstdn`).
* The zram device itself is Oplus's module stack in `vendor_dlkm`
  (`oplus_bsp_zram_opt`, `oplus_bsp_hybridswap_zram`,
  `oplus_bsp_zsmalloc`); mainline `CONFIG_ZRAM` is off in both kernels.
* Author VM block at script end (swappiness 80, vfs_cache_pressure 60,
  watermark_scale_factor 50, dirty_writeback 500, SSG IO scheduler +
  read_ahead 128 / nr_requests 64 on UFS): guarded writes, kept.
  `watermark_scale_factor=50` (stock 10) trades slightly more
  background kswapd work for fewer allocation stalls.

## Stage 85 changes (only these)

1. `init.kernel.post_boot-taro.sh`: zram selector recursion → `lz4` fallback.
2. `vendor/build.prop`: `debug.sf.disable_backpressure=1` restored.
Invariants asserted by the stage: `use_vulkan=false` and
`predict_hwc_composition_strategy=0` preserved.

## On-device verification

```bash
cat /sys/block/zram0/comp_algorithm        # [zstd] expected
cat /sys/block/zram0/disksize              # 4294967296
cat /proc/sys/vm/swappiness                # 80 (mainline knob; zram_opt governs-60/160)
getprop debug.sf.disable_backpressure      # 1 (build.prop, needs reboot)
getprop ro.hwui.use_vulkan                 # false (intentional, skiagl)
dumpsys gfxinfo <pkg> framestats           # UI jank check
dumpsys meminfo | grep -iE "zram|swap"     # swap usage
cat /sys/kernel/debug/ion/heaps            # (if available)
```
