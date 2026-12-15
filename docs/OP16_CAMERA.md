# كاميرا OnePlus 16 (PYB110) على Realme GT 2 Pro — بورت opt-in

**الحالة:** مبنية ومتحقق منها على مستوى الصور. التجربة على الجهاز لسه
معمولة وقت الفلاش (مفيش جهاز متصل وقت البناء). الشجرة الأساسية
`v2/30_tree` والـzip الأساسي `ColorOS17..._Port_v2.zip` **متلمسوش** —
دي حزمة fastbootd منفصلة قابلة للرجوع.

## ليه البورت القديم (§14 V3) كان بيطلع شاشة سودا؟

- كاميرا OP16 هي APEX اسمه `com.oplus.camera.app` جواه
  `OplusCamera 7.012.185` — مش APK عادي يتنسخ لوحده.
- الـapp بيفتح والمعاينة بتشتغل لحد ما الـSAT session يطلب كاميرا
  `rear_tele` (type 6). هاردوير GT 2 Pro مفيهوش tele أصلاً: الكاميرا
  التالتة (id 3، ‏gc02m1) هي **microscope** والـHAL بينشرها type 19.
  النتيجة: `getCustomRawMaxSize("rear_tele")` بيرجع null →
  `PREVIEW_CONFIG_FAILED (10002)` قبل ما يوصل للـHAL، وبعدها
  `CF_DECISION_RESULT_IS_NULL` عند التصوير. ده مثبت على الجهاز قبل كده.

## الإصلاح (config-only، من غير لمس الـAPEX الموقّع ولا CamX)

1. `odm/etc/camera/CameraHWConfiguration.config`:
   `[OemCameraTypeMap] Mode[3]: 3;19 → 3;6` — وده بالظبط الجدول اللي
   `libextensionlayer.so` بيقراه وبينشره في vendor tag
   `com.oplus.supported.cameraid.type`. ‏`MicCameraID=3` و`TeleCameraId=3`
   وخرائط SAT TELE زي ما هي (الـHAL أصلاً بيستخدم id 3 كـSAT tele slave).
   + قسم `[OemSupportedCustomImageSizes3]` بأحجام microscope الآمنة.
2. `odm/etc/camera/config/camera_unit_config`: إضافة مدخل `rear_tele`
   في `mode_type_list` (نفس modes الـOP16 على modes الـGT2).
3. نقل ستاك الـPYB110 كامل (نفس اللي خلى الـapp يفتح في V3):
   - `my_product`: حذف `app/OplusCamera` (5.020.849) + ‏40 JNI libs
     (إبقاء Dolby) + unit-sdk jars/XML القديمة؛ الـAPEX شايل بتاعه.
   - `odm/apex`: الـ3 APEXات (`camera.app` + `camera.aps` +
     `camera.aps.algo.library`) — التانيين namespace providers
     (`libstdc++`/`libApsLoader`/`libAlgoProcess`)، من غيرهم الـapp بيموت
     `UnsatisfiedLinkError`. الـlocation لازم `odm/apex` لأن apexd بتاع
     GT2 مش بيبص على `/my_product/apex`.
   - `odm/lib64/libApsLoader.so` → symlink للـaps APEX.
   - `vendor/lib64`: ‏`offlinecamera-V2-ndk` + `camera.device-V2-ndk` +
     `camera.metadata-V2-ndk` (باقي احتياجات AlgoProcess جاية من
     system الـOP16 اللي الـv2 بيحطه زي ما هو).
   - HAL الـGT2 وAlgoProcess/Interface والـmodels زي ما هي بالبايت.
4. `odm/etc/camera/config/oplus_camera_config`: النسخة المعدّلة الجاهزة
   (SHA-256 `42e6b277…`، ‏29,816 B — نفس ملف شجرة `_audit/final`):
   الـ245 entry الستوك محفوظة + ‏8 ‏tags نهضة: master filters
   (Radiance/Serenity/Emerald — الـLUTs موجودة في `meishe_lut` بتاع GT2)،
   ‏AI enhancement video3، ‏scene hint، ‏livephoto gyro/bitrate، watermark.

**المقايضة المقبولة:** وضع الـMicroscope في الـapp هيختفي، وزوم الـtele
هيحرّك سنسور الـmicroscope. الهدف إن الصورة/الفيديو الأساسي والـSAT
يشتغلوا بالواجهة الحديثة.

## البناء والفلاش

```bash
python3 v2/scripts/stage71_camera_op16.py          # إعادة بناء (اختياري)
python3 v2/scripts/stage71_camera_op16.py --check  # تحقق من الحزمة الجاهزة
./work/op16cam_out/flash_op16_camera.sh            # فلاش my_product+odm+vendor (slot A، بيحتفظ بالـdata)
./work/op16cam_out/restore_v2_camera.sh            # رجوع لكاميرا stage70 الستوك
```

الناتج في `work/op16cam_out/images/`:
`my_product.img` ‏1,014,976,512 B (UUID `816ad0af…`) ·
`odm.img` ‏2,848,509,952 B (UUID `747cfd94…`) ·
`vendor.img` ‏667,926,528 B (UUID `48a6bc91…`) — الـsuper بـheadroom
‏+1864 MiB. كل الملفات الـdonor مثبتة بالـSHA-256 في السكربت
(`work/op16cam_ref/`).

## التحقق بعد البوت

```bash
adb shell pm path com.oplus.camera
# المتوقع: /apex/com.oplus.camera.app@<ver>/app/OplusCamera
adb shell dumpsys package com.oplus.camera | grep -E 'versionName|codePath'
# المتوقع: versionName=7.012.185
adb shell dumpsys media.camera | grep -A2 supported.cameraid.type
# المتوقع: الكاميرا 3 نوعها 6 (tele) مش 19
adb shell pm clear com.oplus.camera   # لو علّق على أول فتح
adb logcat -d | grep -E 'PREVIEW_CONFIG_FAILED|10002|CF_DECISION'
# المتوقع: مفيش نتائج
```

لو لسه سودا: ابعت ناتج `dumpsys media.camera` و`logcat` — الخطوة الجاية
هتبقى فحص أي vendor tag تاني الـSDK الجديد بيقراه من
`oplus_camera_config` (المشفر) قبل أي تعديل تاني.

سكربت تجميع التشخيص في خطوة واحدة (بعد الفلاش وبعد الـrestore للمقارنة):

```bash
./work/op16cam_out/collect_diag.sh op16cam     # APK path + types + focal + logcat مصفّى
./work/op16cam_out/collect_diag.sh restored   # بعد restore_v2_camera.sh
diff op16cam_diag_op16cam_*.txt op16cam_diag_restored_*.txt | head -n 100
```

## التحسينات الجاية — بالترتيب (حسب نتيجة أول تجربة على الجهاز)

**Tier 1 — معمول وجاهز في البيلد الحالي:** إصلاح الـtele (19→6 +
`rear_tele` + CustomImageSizes3)، وملف الـtags المعدّل أعلاه، وسكربت
التشخيص. دي كلها config/ملفات مثبتة بالهاش ومش بتلّمس توقيع الـAPEX.

**Tier 2 — تجارب أحادية الملف، كل واحدة لوحدها وبعد التأكد إن الأساسي شغال:**
- تبديل `camera_unit_feature_config.protobuf` بنسخة الـOP16 (من
  `com.oplus.camera.aps` APEX، نفس طريقة symlink الـdonor): بيفتح
  `master_video_mode` وخصائص الـtele الكاملة، بس فيه entries خاصة
  بهاردوير OP16 (`rear_ultra_tele`، ‏open-gate video) — لو الـUI عرض
  حاجة انكسرت، ارجع للنسخة GT2 فوراً (ملف واحد + إعادة فلاش odm).
- تعديل zoom presets: الـSDK بيحسب الـstops من focal lengths من الـHAL،
  وسنسور id 3 عدسته microscope — لو الـtele بيظهر عند x غلط، نعدّل في
  `camera_unit_feature_config` (قيم `pref_none_sat_tele_angle` بتاعة OP16
  موجودة فيه) مش في الـHAL.

**Tier 3 — بدائل أكبر لو OP16 فضل أسود:**
- كاميرا **7.006.123** (بورت 155): APK عادي في `my_product/app` + ‏16 JNI
  + الـSDK القديم (نفس dex بتاع GT2، ‏4606904 B) — وبالتالي غالباً
  بيحترم الـmicroscope type 19 ومش محتاج إعادة تصنيف HAL. نفس الـpackage
  `com.oplus.camera` بـvc60000، فمش هينفع يتثبت جنب 7.012. ما اتجربش على
  جهاز في الـ201 (موثق pending) — يتبني كحزمة my_product منفصلة لو لزم.
- تعديل dex داخل SDK الـAPEX (fallback من microscope لـtele):
  الـAPEX موقّع بمفتاح Oplus — إعادة التوقيع هتكسر التحقق، آخر حل خالص.

## نسخة الموديول (KernelSU + NoMount) — `v2/scripts/stage72_camera_op16_module.py`

نفس المحتوى بالظبط، متغلفة كموديول KSU بدل صور البارتشنز (نفس نمط
GT2ProTweaks v1.45): الـpartitions مش بتتلمس؛ الـmetamodule بتاع NoMount
بيعمل `nm module load` على مجلدات الـpartition (`odm/`، ‏`vendor/`،
‏`my_product/`) وبيحقنها في الـVFS، و`post-fs-data.sh` بيثبت الـcontexts
(‏`vendor_apex_file` للـAPEXات إلخ) — من غير metamodule بيحاول قواعد
`nm rule add` مباشرة، وبعدها fallback bind محدود.

الحذف بيتم بآلية NoMount نفسها (مقروءة من `userspace/src/nm.h`):
مجلد فيه `.remove` = whiteout، ومجلد فيه `.replace` = opaque:
- `.remove` على `app/OplusCamera` و`lib` و`product_overlay/framework`
  وملف `unit.sdk_product.xml` نفسه (حيلة dir+marker)
- `.replace` على `lib64` مع نسختين Dolby بس = الـ40 مكتبة القديمة بتختفي

ملحوظة: `libApsLoader.so` ملف حقيقي مش symlink الـdonor، لأن الـwalk
بتاع `nm` بيتخطى الـsymlink اللي هدفه لسه مش موجود وقت الحقن.

```bash
python3 v2/scripts/stage72_camera_op16_module.py
# الناتج: work/op16cam_module/GT2Pro_OP16Camera_KSU_v1.0.zip (1,246,699,305 B)
# يتفلش من KernelSU/SukiSU Manager (NoMount metamodule الأول)، ثم reboot.
# الإلغاء: disable/remove الموديول + reboot = الكاميرا الستوك راجعة.
# لوجات: /data/adb/gt2pro_op16cam/{post-fs-data,service}.log
```

التحقق تم بمحاكاة `nm module load` على الشجرة (13 ملف + 4 whiteout +
‏1 opaque = 18 قاعدة) وبفحص الـzip والهاشات — التجربة على الجهاز هي
اللي بتأكد تفعيل الـAPEX في التوقيت الصح (`pm path` + لوج الـservice).

### نسخة Lite التجريبية (`v2/scripts/stage73_camera_op16_module_lite.py`)

الـ`algo.library.apex` الكامل (1,081,606,144 B) أغلبه 87 مكتبة ArcSoft
للـHDR/الليل/البورتريه (أكبر واحدة 311MB) — لكن اللي الـnamespace
محتاجه فعلياً لفتح الكاميرا هو `libstdc++.so` بس (68KB). الـLite بيعيد
بناء الـAPEX ده بمكتبتين C++ بس (+`linker.config.pb`)، مع trimming
لـ`provides_libs` في الـmanifest وتعديل الـfs_config في الـbuild_info،
وإعادة توقيع الـpayload بـAVB hashtree (SHA256_RSA4096،
`apex.key=com.oplus.camera` زي الأصلي) بمفتاح الروم التجريبي
`tools/keys/testkey_rsa4096.pem`. الحجم: ‏APEX ‏1,498,685 B بدل
1.08GB، والموديول كله 166,591,020 B بدل 1,246,699,305 B.

```bash
python3 v2/scripts/stage73_camera_op16_module_lite.py --check
# الناتج: work/op16cam_module_lite/GT2Pro_OP16Camera_Lite_Experimental_KSU_v1.0.zip
```

المخاطر المقبولة في التجربة: (1) ‏apexd ممكن يرفض الـvendor APEX
الموقّع بمفتاح مش OEM — ساعتها نرجع للنسخة الكاملة (نفس الـid،
`versionCode=101` للـLite)، و(2) مودز الـHDR/الليل المتقدمة هتقع على
نسخ ArcSoft الـGT2 الموجودة أصلاً في `/odm/lib64` أو تفشل. التحقق
الأوفلاين: `avbtool verify_image` عدّى على الـpayload الجديد، وبنية
الـzip وترتيب ملفاته وباقي الإدخالات مطابقة للأصل بايت ببايت.
