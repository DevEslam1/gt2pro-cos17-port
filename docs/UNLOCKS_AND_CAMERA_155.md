# Feature Unlocks, AI/UniRender Fixes & 155 Camera (`stage127`–`stage129`)

Summary of the changes applied in `v2.2` on top of `stage122`–`stage126`.

## `stage127_unlock_features.py`
- **Global call recording:** Removed 87 country-level restriction entries (`com.android.incallui.not_support_record`, `com.android.incallui.no_display_record`, `com.android.phone.no_display_record`, `com.oplus.soundrecorder.no_display_record`) across 40/99 XMLs under `my_product/etc/extension/*/appfeature.country.dynamic_features.xml`.
- **Full SpotLight / Liquid Glass shade:** Ensures `com.oplus.systemui.enable_lightfeature_notificationshade` is `boolean:true` in `my_stock/etc/extension/com.oplus.app-features.xml` (on ColorOS 17 201, `true` enables the edge light/reflection effect; `false` disabled it).
- **Dead CN AOD flag:** Removed `com.android.systemui.aod_not_exp_theme` from `my_region/etc/extension/com.oplus.app-features.xml`. Protected CN framework traps (`phone`/`incallui`/`telecom.region_cn`, `deepthinker`, `usb_service_for_cta`, `lockassistant`) remain untouched.
- **Motion Relief & Multi-App Cloner:** Added `oplus.hardware.display.motion_sickness` and `oplus.software.multiapp.add_more_multiapps` (verified present in `oplus-services.jar`) to `my_product/etc/extension/com.oplus.oplus-feature.xml`.
- **`FLAG_SECURE` bypass:** Patched `WindowState.isSecureLocked()Z` in `services.jar` (`classes4.dex`, file offset `0x2ca80c`) to `const/4 v0, 0; return v0`, refreshed DEX SHA-1/Adler32, regenerated `services.jar.fsv_meta`, and repacked `v2/50_patches/system.img` preserving UUID (`lz4hc,12 -C 16384`). Backup: `v2/50_patches/system.img.pre127`.

## `stage128_ai_unirender_fixes.py`
- **AI packages unblocked:** Removed `<disable pkg="com.oplus.aimemory" priority="10"/>` and `<disable pkg="com.oplus.aipaint" priority="10"/>` from `my_stock/etc/config/app_v2.xml`.
- **AI Paint switch:** Added `<app_feature name="com.oplus.aipaint.function_switch" args="boolean:true"/>` to `my_stock/etc/extension/com.oplus.app-features.xml`.
- **UniRender disabled:** Set `ro.oplus.sys.unirender.composeuni.enable=0` in `my_product/build.prop` while keeping `anim_level=1`, `upgrade_anim_level=1`, and dynamic blur intact.
- **Unchanged / already present:** Battery Health (`os.charge.settings.batterysettings.batteryhealth` in `my_product/etc/extension/feature_com.android.battery.xml`), Widevine (`persist.vendor.oplus.widevine.licenses=1`, `drm.service.enabled=true`), `ro.product.model=RMX3301`, and `EUEX_all` / Egypt carrier profiles (`stage123`).

## `stage129_camera_155.py`
- Transplanted `OplusCamera 7.006.123` (`vc60000`, `177,503,773 B`, MD5 `048575fcf3723242f46981a6a4786ceb`) from `ColorOS17.0.0.155_RMX3301_GT2Pro_Port.zip` into `v2/30_tree`:
  - `my_product/app/OplusCamera/` (APK, `.prof`, `oat/arm64/*`)
  - `my_product/etc/camera/{calibrationCfg.xml,cdr_aging_set.json,engineer_camera_config,engineer_camera_config.json}`
  - 14 differing camera JNI libs in `my_product/lib64/` (Dolby libs untouched)
  - `product/framework/com.oplus.camera.unit.sdk{,.adapter}.jar` + `oat/arm64/*`
  - `my_product/product_overlay/framework/com.oplus.camera.unit.sdk{,.adapter}.jar` + `oat/arm64/*` (critical: `my_product/product_overlay` overlays `/product` at runtime on ColorOS; leaving the old GT2 4.6 MB jars there shadows the 155 5.3 MB SDK and crashes with `NoClassDefFoundError: com.oplus.ocs.camera.UxThreadPool`)
- Backups saved under `v2/50_patches/pre129_camera/`.

## Boot Animation Fix (`my_product/media/bootanimation/bootanimation.zip`)
- Original `bootanimation_orbital_3d_red.zip` declared `1440 3216 30` in `desc.txt` while its frames were `720×1608`, causing top-left clipping under ColorOS's bootanimation renderer.
- Resized all 270 frames to native **`1440×3216`** (Lanczos, JPEG quality 85, `ZIP_STORED`), dropped `preview.jpg`, and switched `desc.txt` to ColorOS format (`g 1440 3216 0 0 30`). Backup: `v2/50_patches/bootanimation.zip.orig`.
