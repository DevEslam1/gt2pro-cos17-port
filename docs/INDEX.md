# فهرس التوثيق (v2/docs)

## 1. ابدأ من هنا
- `PORTING_PLAYBOOK.md` — خطوات البورت من الأول للآخر
- `BUILD.md` — البناء والتجميع
- `KNOWN_PITFALLS.md` — الأخطاء المعروفة وحلولها السريعة (**اقرأه أول ما يحصل مشكلة**)
- `STANDALONE_STOCK_BUNDLE.md` — إزاي تستغنى عن روم الستوك (GT2Pro Base Pack)

## 2. بورت 17.0.2.302 (OnePlus 16)
- `OP16_1702_PORT_NOTES.md` — كل المشاكل والحلول
- `DIAGNOSTIC_AND_FIXES_1702.md` — توثيق مشاكل اللوج الحي وحلولها ونتائج الفحص بعد التفليش (قبل وبعد)
- `FULL_HARDWARE_AUDIT_1702.md` — تقرير الفحص الشامل (الشاشة، `zygote_next`، الصوت، المايكات، الفايبريشن، الواي فاي، البلوتوث، السنسورات، النظام، وتحديثات `Port Builder`)
- `PIPA_PORT_ADOPTIONS.md` — الإضافات والتحسينات والأدوات المنقولة من `pipa-cos17-port` + تحديثات أداة البناء `v2/port_builder_app` وبناء 17.0.2
- `CAMERA_1702_FULL_GUIDE.md` / `CAMERA_1702.md` — الكاميرا الجديدة + 7 مكتبات + Starry Mode
- سكربتات البناء: `../scripts/port_1702/` (`build_1702_system.py`, `build_1702_trees.py`, `package_1702.py`)
- أدوات مساعدة: `../scripts/tools/` (`repack_keep_sigblock.py`, `featureaudit/`)

## 3. تقارير التدقيق (Stock vs Donor vs Port)
| البارتشن | التقرير |
|---|---|
| my_carrier/bigball/engineering/heytap/preload/company + my_region | `AUDIT_STUBS_AND_REGION.md` |
| my_stock | `AUDIT_MY_STOCK.md` |
| product + my_manifest | `AUDIT_PRODUCT_AND_MANIFEST.md` |
| my_product | `AUDIT_MY_PRODUCT.md` |
| system_ext | `AUDIT_SYSTEM_EXT.md` |
| vendor_dlkm + odm_dlkm + odm | `AUDIT_DLKM_AND_ODM.md` |
| vendor | `AUDIT_VENDOR.md` |
| boot/vendor_boot/dtbo/vbmeta | `AUDIT_BOOT_DTBO_VBMETA.md` |

## 4. مواضيع تقنية
- شاشة/ألوان: `DISPLAY_AUDIT.md`, `DISPLAY_COLOR.md`, `COLOR_MODE_303_FIX.md`, `FINGERPRINT_HBM_FIX.md`, `TRUE_TONE_EYE_COMFORT_VRR_1702.md`
- شحن: `CHARGING_AUDIT.md`, `CHARGE_LIMIT.md`
- شبكات/منطقة: `REGION.md`, `EGYPT_CARRIERS.md`
- صوت/بلوتوث: `LE_AUDIO_LHDC.md`
- أداء/خلفية/حساسات: `PERFORMANCE_AUDIT.md`, `BACKGROUND_FREEZE.md`, `SENSORS_AUDIT.md`, `GAME_HAL_V2.md`
- كيرنل: `KERNEL.md`, `DIAGNOSTIC_REPORT_v3.4.md`
- كاميرا قديمة: `OP16_CAMERA.md`, `UNLOCKS_AND_CAMERA_155.md`
- أخرى: `MODULE_BAKE.md`, `PATCH_REVIEW.md`, `PATCH_AUDIT_AUTO.md`, `REMAINING_AUDIT.md`, `VENDOR_AUDIT.md`, `deleted_lockscreen_aod.md`
