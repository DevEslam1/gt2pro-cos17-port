# ColorOS 17.0.2.302 (`PYB110`) Port Notes — Realme GT 2 Pro (`RMX3301`)

توثيق كامل لبورت **v2.3** المبنية على تحديث OnePlus 16 **`PYB110_17.0.2.302(CN01)`** (`ota-id=PYB110_11.A.49_0490_202612141916`, Android 17 / SDK 37 / `CP2A.260605.016`, تحديث أمان **`2026-12-01`**).

> **مسار البناء:** `/run/media/eslam/Data/op16_1702_port/` (مفصول عن شجرة `v2.2` الشغّالة في `v2/30_tree/`).  
> **الملف النهائي:** `/run/media/eslam/Data/ColorOS17.0.2.302_RMX3301_GT2Pro_Port_v2.3.zip`

---

## ملخص الباتشات المطبّقة
- **`system.img`** (`build_1702_system.py`):
  - `services.jar` (`classes2.dex`): `stage92` (`ContextualSearchManagerService.enforcePermission` → `return-void + nop + nop`), `stage93` (`ShortTermModel.set` → `return-void + nop`).
  - `services.jar` (`classes3.dex`): `stage121` (`AppIdPermissionPolicy.shouldGrantPermissionBySignature` → `return true`).
  - `services.jar` (`classes4.dex`): `stage98` (`computeScreenLayout` → `0x22`), `stage114` (`setForcedDensity`), `stage127` (`WindowState.isSecureLocked` → `return false`).
  - `oplus-services.jar`: `stage31` (`303/307 → 256`, `301` محفوظة), `stage114` (`getDensityForResolution`, `adjustDensityForUser`, `setForcedDisplayInfoForWmSize`).
- **باقي البارتشنات** (`build_1702_trees.py`):
  - `my_stock`: حذف 68 تطبيق صيني (28 `app` / 19 `priv-app` / 21 `del-app`)، ترقية `OppoWeather2` لـ `priv-app` (`stage130`)، `SukiSUNova`، فك `aimemory`/`aipaint` (`stage128`)، `enable_lightfeature_notificationshade=true` (`stage127`).
  - `my_manifest`: هوية `RMX3301` / `RED8ACL1` / `EUEX_all` / `216AC` / `17.0.2.302` / `2026-12-01`.
  - `my_region`: `EUEX` + شبكات مصر `60201`–`60204` (`stage123`) + إصلاح HANS (`stage126`) + إزالة `aod_not_exp_theme`.
  - `my_product`: إعدادات GT2 Pro + `camera_155_7.006.123` (مع مزامنة `product_overlay/framework/`) + البوت أنيميشن `1440×3216` + بدون Spatial Audio + بدون `com.oplus.camera.app.apex`.
  - `product`: SDK jars الخاصة بالكاميرا + `23` overlay (`SystemUIFingerprintRes*` + `Gt2ExtraSmallDisplayOverlay`).
  - `system_ext`: تطبيقات `ChargeLimit`/`DisplayColor`/`DolbyServiceBridge`/`OplusOtaStub`، سكربتات `gt2pro_*.sh` (شاملة إصلاح Eye Care `LAST="off"`), `oplus-wifi-service.jar` (`SoftAP 5GHz`, `stage91`), و**`SystemUI.apk` الأصلية بتوقيع OPPO الأصلي**.
  - `odm`/`vendor`/`vendor_dlkm`/`odm_dlkm`/`boot` (`WildCustom v3.4 HZ250`)/`dtbo`/`vendor_boot`/`recovery`/`vbmeta*`: نفس الصور المجرّبة من `v2.2` (شاملة إصلاح سماعة Type-C `DEEP_BUFFER 24-bit/96kHz`).

---

## المشاكل اللي ظهرت وقت التشغيل وحلولها الجذرية

### 1. الوقوف على شعار Realme (قبل `/data` mount)
- **السبب:** عند مقارنة الـ 8 بارتشنات بالتوازي ضد `v2.2` تبيّن نقص ملفات أساسية متوافقة مع هاردوير GT2 Pro:
  - **`system_ext/apex/com.android.vndk.v32.apex`** (إجبارية لـ `vendor`/`odm` المبنيين على VNDK v32).
  - **`my_product/app/com.oplus.gpudrivers.sm8450.api31`** و**`com.oplus.vulkanLayer`**.
  - `my_product/vendor/etc/` كان لسه بتاع شاشة OnePlus 16 (`AA688_P_3_A0041`) بدل `samsung1024` بتاعة GT2 Pro.
  - تطبيقات GMS و6 overlays خاصة بـ SM8450/realme و28 مكتبة في `lib`/`lib64`، بالإضافة لوجود `my_product/apex/com.oplus.camera.app.apex` (`133 MB`) متعارض مع `camera_155_7.006.123`.
  - خصائص `ro.oplus.image.my_product.type=25825` و`ro.vendor.oplus.version=cn` و`ro.hardware.uwb_uci=SR100` و`ro.vulkan.layers.oem=libVkLayerColorX.so`.
- **الحل:** استرجاع الملفات الناقصة من `v2.2`، إزالة `my_product/apex/` و`apexkeys.txt` و25 خاصية OP16 فقط، وإرجاع `EUEX` و`216AC`.

### 2. ريستارت متكرر عند 96% (`VerifyError` في `system_server`)
- **الخطأ الحي:**
  ```text
  java.lang.VerifyError: ContextualSearchManagerService.enforcePermission(String):
  [0xFFFFFFFF] register index out of range (12 >= 5)
  ```
- **السبب:** في `build_1702_system.py` باتش `stage92` كتب `(0x000E,)` (وحدة واحدة) فوق `invoke-virtual` المكونة من **3 وحدات** (`0x106e 0x418f 0x0003`).
- **الحل:** استبدالها بـ `(0x000E, 0x0000, 0x0000)` (`return-void; nop; nop`). باقي باتشات `head` (`stage93`, `stage121`, `stage127`) تغطي 2 units بالكامل.

### 3. كراش-لوب `com.android.bluetooth` كل ~8 ثواني (`load average 15.69`)
- **الخطأ الحي:**
  ```text
  Abort message: '[broadcaster.cc:1532] Initialize: HAL requirements not met. Init aborted.'
  ```
- **السبب:** خصائص LE Audio / BAP في دونر `17.0.2.302` كانت `true` (`bluetooth.profile.bap.*` و`persist.sys.oplus.bt.le_audio*`) وهي غير مدعومة من HAL البلوتوث على GT2 Pro.
- **الحل:** ضبط الـ 6 خصائص إلى `false` في `my_product/build.prop`.

### 4. كراش-لوب `com.android.systemui` (`Permission denied` على `sys.persist.browser_swipeup_anim.enable`)
- **السبب الأول:** السطر `sys.persist.browser_swipeup_anim.enable u:object_r:theme_prop:s0` كان ناقصًا من `system_ext/etc/selinux/system_ext_property_contexts`.
- **السبب الثاني (الأهم عند dirty flash فوق `v2.2`):** حتى بعد إرجاع **`SystemUI.apk` الأصلية بتوقيع OPPO الأصلي**، ملف `/data/system/packages.xml` كان لسه مخزّن التوقيع القديم بتاع `v2.2` (`cert index="22"`, `systemui-resign.keystore`) لـ `android.uid.systemui` → فـ `SystemUI` كانت بتشتغل في نطاق **`u:r:priv_app`** بدل **`u:r:platform_app`**.
- **الحل:**
  1. إضافة `sys.persist.browser_swipeup_anim.enable u:object_r:theme_prop:s0` إلى `system_ext_property_contexts`.
  2. إرجاع `SystemUI.apk` الأصلية بتوقيع OPPO الأصلي (`102,295,296 B`).
  3. في حالة الـ dirty flash فوق `v2.2`: تحديث `com.android.systemui` و`android.uid.systemui` في `/data/system/packages.xml` من `cert index="22"` إلى **`cert index="0"`** (توقيع OPPO الأصلي) باستخدام `abx2xml`/`xml2abx` (وبعدها `chown system:system` و`chmod 660` و`restorecon`).

### 5. عناوين `Display & Brightness` ملخبطة في Settings (`Gt2ExtraSmallDisplayOverlay`)
- **السبب:** أوفرلاي `product/overlay/Gt2ExtraSmallDisplayOverlay.apk` كان مبنياً على `Settings.apk` الخاص بـ 17.0.1 بأرقام موارد ثابتة (`@0x7f1511ec`) اتغيرت في 17.0.2.
- **الحل:** إزالة `Gt2ExtraSmallDisplayOverlay` نهائياً من `product/overlay/` ومنعه في `engine.py` و`build_1702_trees.py` و`donor_guard.py`.

### 6. `ColorLab.apk` في `priv-app` وصلاحيات `enforce`
- **السبب:** مع `ro.control_privapp_permissions=enforce`، وجود `ColorLab.apk` بدون `system_ext/etc/permissions/privapp-permissions-com.gt2pro.colorlab.xml` يسبب bootloop.
- **الحل:** توليد `privapp-permissions-com.gt2pro.colorlab.xml` تلقائياً (`WRITE_SECURE_SETTINGS` + `PACKAGE_USAGE_STATS`) + بوابة فحص #10 في `donor_guard.py`.

### 7. تفعيل LTPO (`1–120Hz`) بدون رعشة الإضاءة المنخفضة
- **السبب:** ملف ستوك GT2 القديم (`ADFR 2.0`, `"hw_enable": false`) عطّل محرك LTPO في ColorOS 17 (`OPlus ADFR Mode: 0`, الشاشة ثابتة `120Hz`). بينما ملف ColorOS 17 الخام ينزل لـ `10Hz` عند إضاءة `31/4095` مما يسبب رعشة رمادي غامق.
- **الحل:** الإبقاء على ملف ColorOS 17 (`"hw_enable": true`) مع تعديل `sa_backlight_strategy` إلى `["400:60", "600:10", "800:5", "1000:1"]` (`60Hz` مريحة بدون رعشة تحت إضاءة 400، و`10→5→1Hz` فوق 400).

### 8. هوت سبوت `5GHz` في مصر (`EG`)
- **الحل:** تفعيل استدعاء `hookSoftAp5GBandControl(cl)` في `ColorLab` (`SystemServerHook.init`) لتجاوز `isSoftapInOnly2GRegion()` وتثبيت `5Gband1`.

---

## التحقق الحي النهائي (`2ddcd81c`)
- `ro.build.display.id.show`: `RMX3301_17.0.2.302_Dev_Eslam`
- `ro.build.version.security_patch`: `2026-12-01`
- `sys.boot_completed`: `1`
- `com.android.systemui`: يعمل في **`u:r:platform_app:s0:c512,c768`** (توقيع OPPO الأصلي)
- `com.android.bluetooth`: يعمل بدون كراشات
- `com.android.launcher`: يعمل في **`u:r:platform_app:s0:c512,c768`**
- `sys.persist.browser_swipeup_anim.enable`: `true`
- `logcat -b crash`: **فارغ (0 كراشات)**
