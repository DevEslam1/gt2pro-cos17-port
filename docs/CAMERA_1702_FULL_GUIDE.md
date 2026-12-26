# الدليل الكامل لتشغيل كاميرا ColorOS 17.0.2 (`7.012.379`) والفلاتر و`Starry Mode` على Realme GT 2 Pro

ده مرجع شامل لكل المكتبات والباتشات والتعديلات اللي عملناها عشان كاميرا **OnePlus / ColorOS `17.0.2` (`PYB110`)** تشتغل بكامل ميزاتها (بما فيها **الفلاتر** و**`Starry Mode`**) بشكل **Native بدون موديول KernelSU** على **Realme GT 2 Pro (`RMX3301` — SM8450 / Android 12 VNDK 32)**.

---

## 1. ليه الفلاتر كانت سودا؟ (السبب الجذري)

الفلاتر كانت بتطلع سودا في **`7.006.123 (155)`** و**`7.012.379 (17.0.2)`** معًا، والسبب كان **تعارض إصدار مكتبتين**:

1. **`libMsEffectSdk.so` (السبب الرئيسي):**
   - ملف `com.oplus.camera.unit.sdk.jar` (`MeisheFilterSdk` → `MsEffectSdkContextUtils`) بينادي **17 دالة JNI جديدة** زي `nativeInitWithOptions` و`nativeMsIsRenderCapabilitySupported` و`nativeRenderEffectWithHdrTexture` و`nativeMsSetEffectIntValue/StringValue` و`nativeSetFaceBoxes`.
   - النسخة اللي كانت موجودة على الجهاز (`219,192 B` — MD5 `332f6a79c2bccef4fe5e5477e869f140`) كانت قديمة وفيها **11 دالة فقط**.
   - النسخة الحقيقية بتاعة **`17.0.2`** (`382,232 B` — MD5 `427faacacd447632b703709054da4e80`) موجودة جوه:
     `my_product.img:/apex/com.oplus.camera.app.apex!/lib64/libMsEffectSdk.so`
2. **`libmsnativefilter.so` (إصلاح مكمل):**
   - النسخة الأصلية من GT 2 Pro (`6.2 MB`) كانت بتطلع خطأين في اللوج:
     - `OCamFilterMeishe.cpp: dlsym MsSetEffectIntValue failed.`
     - `OCamFilterMeishe.cpp: dlsym MsSetEffectStringValue failed.`
   - استبدالها بنسخة **`17.0.2`** (`11.2 MB` — MD5 `d15379addfdfb2c33a4cd761ad3210f8`) أنهى الخطأين وأضاف دعم `MsIsRenderCapabilitySupported`.

---

## 2. كل المكتبات السبعة المضافة (آمنة 100% على VNDK 32)

كل المكتبات دي **Pure Bionic / NDK / EGL / GLES** — يعني **مفيهاش أي تبعيات Android 17 / VNDK 37** ومش بتكسر الإقلاع أو الشاشة أو الـ USB.

| المكتبة | المسار في الروم | الحجم | MD5 | SELinux Context | المصدر في دونر `17.0.2` | الدور |
|---|---|---:|---|---|---|---|
| `libMsEffectSdk.so` | `my_product/lib64/` *(و`product/lib64/` لو موجود)* | `382,232 B` | `427faacacd447632b703709054da4e80` | `u:object_r:system_file:s0` | `my_product.img:/apex/com.oplus.camera.app.apex!/lib64/` | **إصلاح الفلاتر السودا** (جسر JNI لـ Meishe) |
| `libmsnativefilter.so` | `odm/lib64/` | `11,264,144 B` | `d15379addfdfb2c33a4cd761ad3210f8` | `u:object_r:same_process_hal_file:s0` | `odm.img:/apex/com.oplus.camera.aps.algo.library.apex!/lib64/` | محرك فلاتر Meishe (`MsSetEffectIntValue/StringValue`) |
| `libImplicitWatermark.so` | `odm/lib64/` | `3,008,240 B` | `e27a11c4e01154ac8c48f4ea984f3c3f` | `u:object_r:same_process_hal_file:s0` | `odm.img:/apex/com.oplus.camera.aps.algo.library.apex!/lib64/` | العلامة المائية الضمنية |
| `libai_perception_scene_detect.so` | `odm/lib64/` | `313,464 B` | `040068a3ab1c76725099b512df1f958f` | `u:object_r:same_process_hal_file:s0` | `odm.img:/apex/com.oplus.camera.aps.algo.library.apex!/lib64/` | تمييز المشاهد بالذكاء الاصطناعي |
| `libaisd.so` | `odm/lib64/` | `1,859,072 B` | `5e7139d3a4886fbcb90704ae51c5e2ee` | `u:object_r:same_process_hal_file:s0` | `odm.img:/apex/com.oplus.camera.aps.algo.library.apex!/lib64/` | AI Scene Detection |
| `libaisd_fullfov.so` | `odm/lib64/` | `1,849,496 B` | `eabbcd47a0bdc23c9802f4200b2ac9bf` | `u:object_r:same_process_hal_file:s0` | `odm.img:/apex/com.oplus.camera.aps.algo.library.apex!/lib64/` | AI Scene Detection (Full FOV) |
| `libODNN.so` *(معدّلة)* | `odm/lib64/` | `1,640,872 B` | `d01af34fee35a8bcab40d928095fee98` | `u:object_r:same_process_hal_file:s0` | `odm.img:/apex/com.oplus.camera.aps.algo.library.apex!/lib64/` | محرك ODNN لـ `AIPerception` — **تم تعديل `DT_NEEDED` من `libzlib.so\0` إلى `libz.so\0\0\0\0`** |

> **صلاحيات كل المكتبات:** `0644` (`root:root`)، ولازم تتسجل في:
> - `config/odm_file_contexts` + `config/odm_fs_config` (للـ 6 مكتبات في `odm/lib64/`)
> - `config/my_product_file_contexts` + `config/my_product_fs_config` (لمكتبة `libMsEffectSdk.so`)

### تفاصيل باتش `libODNN.so`
- MD5 الأصلي قبل الباتش: `088d84d96faa435458fa0775d0af9100`.
- كانت بتستورد 3 دوال zlib قياسية فقط (`compress`, `uncompress`, `zlibVersion`) من `libzlib.so` (غير موجودة في GT 2 Pro).
- تم استبدال `b"libzlib.so\x00"` بـ `b"libz.so\x00\x00\x00\x00"` (نفس الطول بدون إزاحة)، فبتشتغل مباشرة على `/system/lib64/libz.so`.

---

## 3. مكتبات **لازم تسيبها زي ما هي** (ممنوع الاستبدال)

| المكتبة | الحجم | MD5 | السبب |
|---|---:|---|---|
| `odm/lib64/libAncFilter.so` | `1,190,208 B` | `39dc8097dc9054b1a3187bbde8324080` | **تحذير خطير:** نسخة `17.0.2` مجرد **Stub فاضي `5.9 KB`** بدون `libEGL`/`libGLESv3` (`dda1eb331dd8836c5d8cf07342d79c75`). استبدالها بيكسر `AncFilter`. |
| `my_product/lib64/libAncFilter_jni.so` | `817,352 B` | `38d38dc92c7811f4b455ba8619a8f962` | متطابقة بايت ببايت بين الاستوك و`155` و`17.0.2`. |
| `my_product/lib64/libCombineLut.so` | `223,312 B` | `6e1d33c92ac29972afbc43193d401223` | متطابقة بايت ببايت بين الاستوك و`155` و`17.0.2`. |
| `my_product/lib64/libCombineLutJni.so` | `9,928 B` | `6a1d3134fe3d697bd9981b501f58c369` | متطابقة بين `155` و`17.0.2` (فيها `initV2/V3` و`processV2/V3` زيادة عن الاستوك). |
| `odm/lib64/libPolarrRender.so` | `9,466,904 B` | `704136faa5be9c1a707a4739dd4d8756` | متطابقة مع استوك GT 2 Pro. |
| `odm/etc/camera/meishe_lut/*` | — | — | متطابقة مع استوك GT 2 Pro (صفر LUTs جديدة في `17.0.2`). |

---

## 4. ملف الـ APK والـ Framework والـ Oat

1. **`my_product/app/OplusCamera/OplusCamera.apk`**
   - الإصدار: **`7.012.379`** (`versionCode=60000`, `minSdk=35`, `targetSdk=36`)
   - الحجم: `176,732,758 B`
   - MD5: `b383101077ea7813fc70161b9f09b1c3`
   - المصدر: `my_product.img:/apex/com.oplus.camera.app.apex!/app/OplusCamera/OplusCamera.apk`
   - **مهم:** امسح `my_product/app/OplusCamera/oat/arm64/*` و`OplusCamera.apk.prof` القديمة.
2. **تزامن `com.oplus.camera.unit.sdk.jar` و`com.oplus.camera.unit.sdk.adapter.jar`:**
   - في ColorOS، مجلد `my_product/product_overlay/framework/` بيعمل **override** على `/product/framework/` وقت التشغيل.
   - لازم النسختين يكونوا **متطابقين 100%** في المسارين، وإلا بيحصل `NoClassDefFoundError: com.oplus.ocs.camera.UxThreadPool`.

---

## 5. إصلاح `Starry Mode` (`com.oplus.camera.unit.sdk.jar` — باتش `v2`)

### المشكلة
1. لما `config.getPictureSurfaces()` كانت بترجع فاضية، `StarryMode.getSurfaceSize` (`classes.dex` @ `0x2f95e0`) كانت بتكرّش بـ `IndexOutOfBoundsException` وبتجمّد الشاشة على بلور.
2. بعد منع الكراش فقط (`v1`)، رجعت `Pair(1920x1440, 1920x1440)` للـ `raw_output`/`reprocess_input` (`format 32 = RAW_SENSOR`)، فـ **IMX766** رفض الجلسة بخطأ `PREVIEW_CONFIG_FAILED (10002)`.

### الحل النهائي (`v2` — MD5 `a60c726c8a600cb6f49c529089d8001b`)
Zero-shift in-place bytecode trampoline في `classes.dex` عند `code_ins_base = 0x2f95e0`:
- `+0x0c..+0x34` (40 بايت):
  `1105 38031000 7210928e0300 0a00 39000a00 72208f8e7300 0c03 1f033d06 29002200 13017200 2817`
- `+0x5c..+0x6e` (18 بايت):
  `2900d9ff 6e20cf8c7400 0a00 32108800 2843`
- السلوك:
  - لو `pictureSurfaces` فاضية أو `null`:
    - لو `surfaceType.charAt(0) == 'r'` (`raw_output`, `raw16_output`, `reprocess_input`) ← بيروح لـ `+0x178` (`CameraCharacteristicsHelper.getSizeByFormat(cameraId, 4/3, 32)` لجلب حجم الـ RAW الحقيقي من IMX766).
    - غير كده (`preview`, `capture`) ← بيروح لـ `+0x0f2` (`Pair(mPreviewSize, mPreviewSize)`).
- إعادة حساب SHA-1 signature (`12..32`) وAdler32 checksum (`8..12`).
- وضع نفس الـ jar في **المسارين**:
  - `product/framework/com.oplus.camera.unit.sdk.jar`
  - `my_product/product_overlay/framework/com.oplus.camera.unit.sdk.jar`
- حذف ملفات `com.oplus.camera.unit.sdk.{odex,vdex}` القديمة من المسارين.

---

## 6. تحسينات الأداء والاستقرار

1. **قفل سبام اللوج (`my_product/build.prop`):**
   - احذف السطر:
     `persist.sys.camera.enable.all.log.in.pre=app,unit,aps`
   - كان بيولّد ~`9,156` سطر `IPU_BaseProcessUnitSDK` في ثواني أثناء فتح الكاميرا والفلاتر. بعد حذفه نزل لسطر `1` فقط.
2. **ترجمة `dex2oat -m speed` تلقائيًا (`system_ext/bin/gt2pro_runtime.sh`):**
   ```sh
   CAM_STAMP="$STATE_DIR/cam_speed_ver"
   CAM_VER=$(dumpsys package com.oplus.camera 2>/dev/null | sed -n 's/.*versionName=\([^ ]*\).*/\1/p' | head -n 1)
   if [ -n "$CAM_VER" ] && [ "$(cat "$CAM_STAMP" 2>/dev/null)" != "$CAM_VER" ]; then
       (cmd package compile -m speed com.oplus.camera >/dev/null 2>&1 && printf '%s\n' "$CAM_VER" > "$CAM_STAMP") &
   fi
   ```
   بيشتغل مرة واحدة فقط لكل إصدار كاميرا وبيحسّن سلاسة الفتح والتنقل بشكل ملحوظ.

---

## 7. السكربتات والملفات الجاهزة عندك

- **السكربت الموحّد (لـ `v2/30_tree`):** [stage129_camera_1702.py](file:///run/media/eslam/linux/rom/v2/scripts/stage129_camera_1702.py)
  ```bash
  python3 v2/scripts/stage129_camera_1702.py               # تطبيق من الملفات المحلية
  python3 v2/scripts/stage129_camera_1702.py --from-donor  # استخراج مباشر من دونر 17.0.2
  python3 v2/scripts/stage129_camera_1702.py --check       # فحص كل MD5 + الصلاحيات + الباتشات
  ```
- **الـ APK المستقل:** [OplusCamera_17.0.2.apk](file:///run/media/eslam/linux/rom/OplusCamera_17.0.2.apk)
- **التوثيق الفني داخل الريبو:** [CAMERA_1702.md](file:///run/media/eslam/linux/rom/v2/docs/CAMERA_1702.md)
- **موديول الاختبار الاحتياطي (KSU):** [GT2Pro_Cam1702_Libs_KSU.zip](file:///run/media/eslam/linux/rom/GT2Pro_Cam1702_Libs_KSU.zip) *(مش محتاجه بعد دمج الملفات في الروم)*
- **النسخة الاحتياطية لـ `155`:** [camera_155_7.006.123](file:///run/media/eslam/linux/rom/camera_155_7.006.123)

---

## 8. ملحوظات سريعة لأي بورت مستقبلي

- **ممنوع** تحط أي مكتبة Android 17 / VNDK 37 في `odm/lib64/` — دايمًا افحص بـ `readelf -d` الأول.
- **ممنوع** تخلط `system` من إصدار (`17.0.2 / Dec 10`) مع `system_ext` من إصدار تاني (`17.0.1 / Oct 30`) — بيكرّش `audioserver` كل 5 ثواني في `libaudiopolicyextimpl.so`.
- لو حبيت ترجع لنسخة كاميرا النظام القديمة من الموبايل، `adb uninstall com.oplus.camera` بيترفض لأنه `keyguard system package`؛ الحل الصح هو:
  `pm install -r -d /product/app/OplusCamera/OplusCamera.apk`
