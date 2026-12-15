# PATCH AUDIT — static pass (auto)

scripts: 61 · dirs: work/ · generated: auto

## Prop key conflicts (same key, different values across scripts)

| key | scripts and values |
|---|---|
| `com.oplus.battery.one_key_power_save` | `fix_all_modes_pack.py` = `true.`<br>`fix_powerbank_and_powersave.py` = `false.` |
| `file` | `fix_vdlkm_and_oplus_audit.py` = `"/system/system_ext/framework/vendor.oplus.hardware.cryptoeng-V1-java.jar"/>`<br>`fix_vdlkm_and_oplus_audit.py` = `"/system/system_ext/framework/vendor.oplus.hardware.cryptoeng-V1.0-java.jar"/>`<br>`rebase_1701_system_ext.py` = `"/system/system_ext/framework/vendor.oplus.hardware.cryptoeng-V1-java.jar"/>`<br>`rebase_1701_system_ext.py` = `"/system/system_ext/framework/vendor.oplus.hardware.cryptoeng-V1.0-java.jar"/>` |
| `package` | `add_circle_to_search.py` = `"com.oplus.overlay.contextualsearch"`<br>`add_fp_brightness_overlays.py` = `"`<br>`add_fp_framework_overlay_product.py` = `"`<br>`rebase_1701_my_product.py` = `"com.oplus.overlay.contextualsearch"` |
| `persist.brightness.apollo.usehwc` | `bake_fp_display_into_rom.py` = `0`<br>`bake_fp_display_into_rom.py` = `1`<br>`fix_ltpo_vrr.py` = `1` |
| `persist.oplus.display.surfaceflinger.screenshot.cwb` | `fix_panel_brightness_stock_align.py` = `0`<br>`fix_vrr_dark_snap.py` = `1` |
| `ro.build.version.security_patch` | `apply_lockscreen_fixes.py` = `2026-10-01`<br>`rebase_1701_stock_region.py` = `2026-11-01` |
| `ro.oplus.display.brightness.min_settings.rm` | `apply_brightness_gms_fixes.py` = `1,2,`<br>`fix_panel_brightness_stock_align.py` = `1,2,25,4.0,2.5#0` |
| `ro.oplus.image.my_region.type` | `fix_p1_lockscreen_aod_region.py` = `CN_all`<br>`fix_p1_lockscreen_aod_region.py` = `EUEX_all`<br>`fix_region_and_chg_usb.py` = `CN_all`<br>`revert_session_to_stock.py` = `CN_all` |

## Same output path written by multiple scripts

none

## Per script

| script | syntax | missing inputs | local imports | props | notes |
|---|---|---|---|---|---|
| `add_circle_to_search.py` | ok | - | apply_final_audit_fixes | `package` | - |
| `add_fp_brightness_overlays.py` | ok | - | port_odm_vendor | `package` | - |
| `add_fp_framework_overlay_product.py` | ok | - | port_odm_vendor | `package` | - |
| `add_gemini_permissions.py` | ok | - | apply_final_audit_fixes |  | - |
| `apply_audit_fixes.py` | ok | - | port_odm_vendor |  | - |
| `apply_brightness_gms_fixes.py` | ok | - | port_odm_vendor | `ro.oplus.display.brightness.apollo.ys`<br>`ro.oplus.display.brightness.min_settings.rm` | - |
| `apply_dev_eslam_branding.py` | ok | - | port_odm_vendor |  | - |
| `apply_final_audit_fixes.py` | ok | - | port_odm_vendor |  | tools |
| `apply_launcher_hotspot_dpi_debloat.py` | ok | - | apply_final_audit_fixes | `ro.density.screenzoom.fdh`<br>`ro.density.screenzoom.qdh`<br>`ro.oplus.display.density.screenzoom.fdh` +2 | - |
| `apply_lockscreen_fixes.py` | ok | - | port_odm_vendor | `ro.build.version.security_patch`<br>`ro.product.first_api_level`<br>`ro.vendor.build.security_patch` | - |
| `apply_pure_battery_gains.py` | ok | - | port_odm_vendor, apply_final_audit_fixes |  | - |
| `apply_usb_quickshare_fixes.py` | ok | - | port_odm_vendor | `persist.bluetooth.a2dp_offload.disabled`<br>`ro.bluetooth.a2dp_offload.supported`<br>`vendor.audio.feature.a2dp_offload.enable` +2 | - |
| `bake_fp_display_into_rom.py` | ok | - | port_odm_vendor | `persist.brightness.apollo.usehwc`<br>`persist.brightness.apollo.usehwc`<br>`persist.vendor.fingerprint.sensor_type` | tools |
| `build_1701_port.py` | ok | - | port_odm_vendor |  | tools |
| `build_ofox_a17.py` | ok | - | - | `EXPECTED_SHA256`<br>`EXPECTED_SIZE`<br>`GETPROP` +11 | tools |
| `fix_5ghz_band1_and_480dp.py` | ok | - | apply_final_audit_fixes |  | - |
| `fix_all_modes_pack.py` | ok | - | port_odm_vendor, apply_final_audit_fixes | `com.oplus.battery.one_key_power_save` | tools |
| `fix_apollo_usehwc.py` | ok | - | port_odm_vendor, apply_final_audit_fixes |  | tools |
| `fix_bt_stability_and_coex.py` | ok | - | port_odm_vendor, apply_final_audit_fixes | `audio.offload.video`<br>`persist.bluetooth.a2dp_offload.disabled`<br>`persist.vendor.bt.aac_frm_ctl.enabled` +6 | - |
| `fix_contacts_nightmode.py` | ok | - | apply_final_audit_fixes |  | - |
| `fix_cpu_ram_storage.py` | ok | - | apply_final_audit_fixes | `dalvik.vm.heapminfree`<br>`dalvik.vm.madvise.artfile.size`<br>`debug.sf.disable_client_composition_cache` +30 | hardcoded: sha256:7acf446b3504dc4f… |
| `fix_cpu_uclamp_option1.py` | ok | - | port_odm_vendor, apply_final_audit_fixes |  | tools |
| `fix_cpu_uclamp_option12.py` | ok | - | port_odm_vendor, apply_final_audit_fixes |  | tools |
| `fix_gfx_anim_tuning.py` | ok | - | port_odm_vendor, apply_final_audit_fixes | `r_buffer_cache_size` | - |
| `fix_gpu_display_cleanups.py` | ok | - | apply_final_audit_fixes | `debug.sf.disable_client_composition_cache`<br>`debug.sf.high_fps_early_gl_phase_offset_ns`<br>`debug.sf.high_fps_late_sf_phase_offset_ns` +2 | - |
| `fix_hans_bg_music_freeze.py` | ok | - | port_odm_vendor, apply_final_audit_fixes |  | - |
| `fix_hw_audit_polish.py` | ok | - | port_odm_vendor, apply_final_audit_fixes | `persist.brightness.apollo`<br>`persist.oplus.display.minifps.normalize`<br>`samplingRates` +2 | - |
| `fix_lockscreen_brightness.py` | ok | - | port_odm_vendor, apply_final_audit_fixes | `persist.oplus.display.disable_dynamic_offset` | - |
| `fix_lockscreen_hwc_and_charging_ota.py` | ok | - | apply_final_audit_fixes |  | - |
| `fix_ltpo_vrr.py` | ok | - | port_odm_vendor, apply_final_audit_fixes | `persist.brightness.apollo`<br>`persist.brightness.apollo.usehwc`<br>`persist.oplus.display.minifps.normalize` +2 | - |
| `fix_p1_lockscreen_aod_region.py` | ok | - | port_odm_vendor | `ro.oplus.image.my_region.type`<br>`ro.oplus.image.my_region.type`<br>`ro.oplus.pipeline.region` +1 | tools |
| `fix_p2_p3_lockscreen_aod_hal.py` | ok | - | port_odm_vendor |  | tools |
| `fix_panel_brightness_stock_align.py` | ok | - | port_odm_vendor | `persist.oplus.display.cwb.debug`<br>`persist.oplus.display.regionsampling.animation`<br>`persist.oplus.display.surfaceflinger.regionsampling.cwb` +4 | tools |
| `fix_powerbank_and_powersave.py` | ok | - | apply_final_audit_fixes | `com.oplus.battery.one_key_power_save` | hardcoded: ver:542.8.8 |
| `fix_powerbank_charging_speed.py` | ok | - | - |  | - |
| `fix_powerkey_torch.py` | ok | - | port_odm_vendor, apply_final_audit_fixes |  | tools |
| `fix_region_and_chg_usb.py` | ok | - | apply_final_audit_fixes | `ro.oplus.image.my_region.type`<br>`ro.oplus.pipeline.region` | - |
| `fix_rom_bt_usb_debloat.py` | ok | - | port_odm_vendor |  | - |
| `fix_screenshot_speed.py` | ok | - | apply_final_audit_fixes |  | - |
| `fix_sensors_ssc_stock.py` | ok | - | port_odm_vendor |  | tools |
| `fix_sf_fod_boost.py` | ok | - | port_odm_vendor |  | - |
| `fix_slider_min8.py` | ok | - | port_odm_vendor |  | tools |
| `fix_usbc_headphone_audio.py` | ok | - | port_odm_vendor, apply_final_audit_fixes |  | - |
| `fix_vdlkm_and_oplus_audit.py` | ok | - | port_odm_vendor, apply_final_audit_fixes | `file`<br>`file` | tools |
| `fix_video_and_bypass_dtbo.py` | ok | - | port_odm_vendor, apply_final_audit_fixes |  | tools |
| `fix_video_skiagl.py` | ok | - | apply_final_audit_fixes |  | - |
| `fix_vrr_dark_snap.py` | ok | - | apply_final_audit_fixes | `persist.oplus.display.surfaceflinger.screenshot.cwb` | - |
| `port_155_display_camera.py` | ok | - | port_odm_vendor | `persist.oplus.display.vrr.high.load.refresh.rate`<br>`persist.oplus.display.vrr.pdfr`<br>`ro.oplus.display.switch.size` +2 | tools |
| `port_charger_hal_v12.py` | ok | - | port_odm_vendor |  | tools; hardcoded: sha256:4db54eb2742e0e9a…, sha256:73e5299aa05f4d64…, sha256:7643c0eee93812b9… |
| `port_odm_vendor.py` | ok | - | - | `channelMasks` | hardcoded: ver:5.10.236 |
| `port_step5.py` | ok | - | port_odm_vendor |  | - |
| `rebase_1701_my_product.py` | ok | - | port_odm_vendor | `package` | hardcoded: sha256:7acf446b3504dc4f… |
| `rebase_1701_stock_region.py` | ok | - | - | `ro.build.version.security_patch`<br>`ro.product.first_api_level`<br>`ro.vendor.build.security_patch` | - |
| `rebase_1701_system_ext.py` | ok | - | port_odm_vendor | `file`<br>`file` | - |
| `rebuild_1701_display.py` | ok | - | port_odm_vendor, apply_final_audit_fixes |  | tools |
| `restore_old_camera_155.py` | ok | - | port_odm_vendor, apply_final_audit_fixes |  | hardcoded: sha256:11b950e005946dc6…, sha256:25d331a2f8aaeb69…, sha256:2c45656fb3dd99ad… |
| `restore_stock_screenzoom.py` | ok | - | apply_final_audit_fixes | `ro.sf.lcd_density` | tools |
| `revert_fp_rros_to_my_product.py` | ok | - | port_odm_vendor |  | tools |
| `revert_session_to_stock.py` | ok | - | port_odm_vendor | `ro.oplus.image.my_region.type` | tools |
| `upgrade_my_product.py` | ok | - | port_odm_vendor |  | - |
| `upgrade_round2.py` | ok | - | port_odm_vendor |  | - |
