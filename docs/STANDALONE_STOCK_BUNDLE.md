# دليل بناء حزمة الأساس المستقلة لهاتف Realme GT 2 Pro (`GT2Pro_Base_Pack`) — الاستغناء التام عن روم الستوك

> **الهدف:** فحص شجرة الجهاز الموجودة حالياً في مساحة العمل، وتحديد ما ينقصها بالضبط لتكوين حزمة واحدة مستقلة (**GT2 Pro Base Pack**) تُمكّنك من بناء أي تحديث ColorOS مستقبلي باستخدام **(Donor OTA + Base Pack فقط)** وحذف روم الستوك (`realme gt2pro ota stock.zip`, `6.52 GiB`) ومجلدات التفكيك نهائياً.

---

## 1. ماذا يوجد حالياً في شجرة الجهاز داخل مساحة العمل (`repos/`)؟

تم فحص مجلد `/run/media/eslam/linux/rom/repos/` وتبيّن وجود 3 مستودعات Device Tree:

| المستودع | الحجم | المحتوى الفعلي | هل يكفي لبورت ColorOS 17؟ |
|---|---:|---|---|
| `repos/device_realme_ferrarri` | `680 KB` | ملفات بناء مصدرية لـ LineageOS/AOSP Android 14 (`device.mk`, `BoardConfig.mk`, `audio/*.xml`, `overlay/*`, وقوائم نصية `proprietary-files.txt` **بدون الملفات الثنائية نفسها**). | **لا** — لا يحتوي أي ملفات ثنائية (blobs) أو صور بارتشنات أو ملفات ColorOS. |
| `repos/device_oneplus_sm8450-common` | `44 MB` | ملفات بناء AOSP مشتركة + `com.android.vndk.current.on_vendor.apex` (`43 MB`, Android 14 VNDK وليس VNDK v32!) + قوائم `modules.load` و`proprietary-files.txt`. | **لا** — لا يصلح لبورت ColorOS 17 ولا يحتوي `vndk.v32.apex`. |
| `repos/recovery_device_oplus_ferrarri` | `33 MB` | شجرة بناء ريكفري TWRP/OrangeFox فقط. | **لا** — للريكفري فقط. |

> **الخلاصة:** شجرة الجهاز في `repos/` هي **شجرة بناء AOSP/LineageOS مصدرية** (تخلو تماماً من ملفات الهاردوير الثنائية وصور `vendor`/`odm`/`boot` وإعدادات ColorOS). **النسخة الحقيقية الكاملة والمُجرّبة لملفات GT2 Pro موجودة بالفعل جاهزة داخل `v2/40_out/images/` و`v2/30_tree/` و`camera_155_7.006.123/`!**

---

## 2. كل ما ينقص لبناء `GT2Pro_Base_Pack` مستقل 100% (مُستخلص من كل التقارير الـ 8)

يتكوّن الـ Base Pack من **طبقتين فقط** (كلاهما جاهز ومُختبَر لديك على القرص الآن):

### أ) طبقة صور الهاردوير والإقلاع الثابتة (`BasePack/images/` — 13 صورة من `v2/40_out/images/`)

هذه الأقسام **لا يمكن أخذها أبداً من الدونر** (`SM8975`/كيرنل `6.x`)، وتُعاد استخدامها كما هي مع كل تحديث ColorOS قادم:

| الصورة | الحجم (خام) | المصدر الجاهز في مساحة العمل | سبب الإلزام |
|---|---:|---|---|
| `odm.img` | `1,672.15 MiB` | `v2/40_out/images/odm.img` | HALs GT2 Pro + `gameopt V2`/`performance V5`/`gameinference`/`vibrator 8151`/`charger V12`/`stage109` shims + Dolby/Wi-Fi. |
| `vendor.img` | `637.00 MiB` | `v2/40_out/images/vendor.img` | هاردوير SM8450 + `stage131` (سماعة Type-C `DEEP_BUFFER`) + `stage120` Wi-Fi + `stage86` thermal/audio. |
| `boot.img` | `192.00 MiB` | `v2/40_out/images/boot.img` | كيرنل `WildCustom v3.4 HZ250` (`5.10.236`, KMI `20,062/20,062`). |
| `vendor_boot.img` | `192.00 MiB` | `v2/40_out/images/vendor_boot.img` | `vendor_ramdisk` الستوك (`456` موديول `5.10.226`, 0 أخطاء `tp_*`) + `stage119` Adreno 730 Step-1 UV. |
| `vendor_dlkm.img` | `151.77 MiB` | `v2/40_out/images/vendor_dlkm.img` | `373` موديول كيرنل GT2 Pro `5.10.226` (متطابق KMI `45,848/45,848`). |
| `recovery.img` | `100.00 MiB` | `v2/40_out/images/recovery.img` | ريكفري OrangeFox R12.1 A17. |
| `dtbo.img` | `24.00 MiB` | `v2/40_out/images/dtbo.img` | GT2 `216AC` DTBO + `stage60` warm-limit + `stage115` Bypass Charging (`oplus,plc_support`). |
| `odm_dlkm.img` | `0.33 MiB` | `v2/40_out/images/odm_dlkm.img` | Stub GT2 Stock الرسمي. |
| `vbmeta.img`, `vbmeta_system.img`, `vbmeta_vendor.img` | `0.02 MiB` | `v2/40_out/images/vbmeta*.img` | جداول AVB لـ `RMX3301` (يُفضّل وجود نسخة `flags=0x3` اختيارية). |
| `my_preload.img`, `my_company.img` | `0.01 MiB` | `v2/40_out/images/{my_preload,my_company}.img` | 4 KiB EROFS stubs لازمة لـ `super`/`fstab`. |
| **إجمالي القسم (أ)** | **`2,969.28 MiB` (`2.90 GiB`)** | — | **13 صورة ثابتة جاهزة 100%** |

---

### ب) طبقة ملفات GT2 Pro التي تُحقن داخل بارتشنات الدونر الـ 5 (`BasePack/os_overlay/`)

هذه الملفات الصغيرة تُنسخ فوق شجرة الدونر الجديدة (سواء `17.0.2.302` أو `17.1` أو `18.0` مستقبلاً) عبر `port_builder_app/engine.py`:

| البارتشن المستهدف | الحجم | الملفات المطلوبة بالضبط (مصدرها `v2/30_tree/` و`camera_155_7.006.123/` و`gt2/`) |
|---|---:|---|
| **`system_ext/`** | **`21.05 MiB`** | `apex/com.android.vndk.v32.apex` (إجبارية للإقلاع!), `priv-app/{DolbyServiceBridge,ChargeLimit,ColorLab}`, `app/OplusOtaStub`, `bin/gt2pro_{charge_limit,display_color,dpi_watch}.sh`, `etc/init/gt2pro_{charge_limit,display_color,dpi_watch,flashd}.rc`, `etc/sysconfig/{dolby_service_bridge,charge_limit}.xml`, `etc/default-permissions/gt2pro_charge_limit.xml`, `etc/permissions/privapp-permissions-com.gt2pro.chargelimit.xml`. |
| **`product/`** | **`35.68 MiB`** | `overlay/` (كل الـ 26 overlay: `Gt2FpFrameworkOverlay`, `ContextualSearchOverlay`, `GmsConfigOverlayCommonEx`, `Gt2ExtraSmallDisplayOverlay`, `SystemUIFingerprintRes*`), `bin/init.oplus.nandswap.sh` (`vm_swappiness=120`, `zram_increase_limit=0`). |
| **`my_product/`** | **`657.61 MiB`**<br>*(منها `582.64 MiB` حزمة GMS، و`74.97 MiB` فقط لملفات GT2 Pro!)* | - **شاشة وVRR وهاردوير (`14.67 MiB`)**: `vendor/etc/` (شاشة `samsung1024` + 8 ملفات `EyeProtect`), `gt2/my_product/etc/oplus_vrr_config.json` (ADFR 2.0), `etc/{extension,permissions,display_brightness,camera,sysconfig,refresh_rate_config.xml,sys_resolution_switch_config.xml,sys_display_feature_config.xml,multimedia_display_*,bsp_memory_app_heap_opt_list.xml}`, `priv-app/GTMode`, `overlay/` (6 overlays لـ SM8450/Realme/GMS).<br>- **تعريفات GPU (`5.05 MiB`)**: `app/com.oplus.gpudrivers.sm8450.api31`, `app/com.oplus.vulkanLayer`.<br>- **مكتبات SM8450/Camera (`40.37 MiB`)**: `lib/` (2) + `lib64/` (42).<br>- **البوت أنيميشن (`14.64 MiB`)**: `media/bootanimation/bootanimation.zip` (`1440×3216`).<br>- **حزمة GMS العالمية (`582.64 MiB`)**: `priv-app/{GmsCore,Phonesky,GoogleOneTimeInitializer,GooglePartnerSetup}`, `app/{LatinImeGoogle,TrichromeLibrary64,WebViewGoogle64}`, `non_overlay/priv-app/GoogleFeedback`. |
| **`camera_155_7.006.123/`** | **`205.14 MiB`** | `OplusCamera.apk` + `product_overlay/framework/com.oplus.camera.unit.sdk*.jar` + `product/framework/` + permissions. |
| **`my_region/`** | **`0.42 MiB`** | `global/etc/extension/` (شبكات مصر `1308_Orange-EG`, `1258_WE`, `1551_Vodafone-EG`, `1257_Etisalat`), `etc/oplus_carrier_config.xml` (`60201`–`60204`), `etc/battery/sys_deviceidle_whitelist.xml` (EUEX), `etc/{cellular,wifi}_network_config.xml`, `etc/engineermode/config.json`, `R/etc/extension/com.oplus.app-features.xml`, `etc/extension/sys_hans_config.xml`. |
| **`my_stock/`** | **`11.46 MiB`** | `etc/extension/realme_stock_app_common_extend_features.xml`, `etc/permissions/privapp-permissions-com.coloros.weather2.xml`, `del-app/SukiSUNova`. |
| **إجمالي القسم (ب)** | **`931.36 MiB` (`0.91 GiB`)** | *(`348.72 MiB` فقط بدون حزمة GMS)* |

---

## 3. الحجم الإجمالي النهائي لحزمة `GT2Pro_Base_Pack` المستقلة

| المكوّن | الحجم الخام (Uncompressed) | الحجم التقريبي مضغوط (`tar.zst`) |
|---|---:|---:|
| (أ) صور الهاردوير والإقلاع الثابتة (13 صورة) | `2,969.28 MiB` (`2.90 GiB`) | `~1.65 GiB` |
| (ب) ملفات طبقة النظام والـ Overlays + Camera 155 + GMS | `931.36 MiB` (`0.91 GiB`) | `~0.65 GiB` |
| **إجمالي `GT2Pro_Base_Pack` الكامل** | **`3,900.64 MiB` (`3.81 GiB`)** | **`~2.30 GiB`** |

### الخلاصة العملية
بمجرد تجميع هذين المجلدين (`BasePack/images/` + `BasePack/os_overlay/`) بمساحة **`3.81 GiB` خام** (أو **`~2.3 GiB` مضغوطة**):
1. يمكنك **حذف `realme gt2pro ota stock.zip` (`6.52 GiB`) و`work/unpacked/gt2/` و`v2/20_target/` نهائياً** ولن تحتاج روم ستوك GT2 Pro مرة أخرى أبداً!
2. يصبح بناء أي تحديث ColorOS قادم (17.0.2.x / 17.1 / 18.0) معتمداً على **مدخلين فقط**:
   - **ملف تحديث الدونر (`Donor OTA ZIP`)**
   - **مجلد `GT2Pro_Base_Pack/`** (يُمرّر مباشرة إلى `port_builder_app`).
