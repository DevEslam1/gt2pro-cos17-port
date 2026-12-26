# تدقيق شامل لبارتيشن #10 (`vendor`) — Realme GT 2 Pro (`RMX3301`) ColorOS 17 Port

هذا التقرير يوثّق مقارنة عميقة ملفاً بملف بين:
1. **Stock GT2 Pro (`RMX3301` SM8450 / `taro` VNDK v32):** `/run/media/eslam/linux/rom/work/unpacked/gt2/vendor` (`3,531` ملفاً)
2. **Working v2.2 / v2.3 Port (`vendor` المعاد استخدامه في 17.0.2.302):** `/run/media/eslam/linux/rom/v2/30_tree/vendor` (`3,538` ملفاً) و`/run/media/eslam/linux/rom/v2/40_out/images/vendor.img` (`667.9 MB`)
3. **السكربتات المؤثرة:** `stage86_vendor.py`, `stage112_gt_thermal_and_zram_lz4.py`, `stage113_vibrator_8151_fix.py`, `stage116_vibrator_ohaptics_ringtone.py`, `stage120_wifi_and_audio_fix.py`, `stage131_usb_audio_deep_buffer.py`, و`KNOWN_PITFALLS.md`.

---

## ملخص تنفيذي (Executive Summary)

- **القاعدة الذهبية لبارتيشن `vendor`:** لا يمكن أبداً استخدام `vendor` الخاص بدونر OnePlus 16 (`PYB110` / `SM8975` / VNDK 36) على Realme GT 2 Pro (`RMX3301` / `SM8450` `taro` / VNDK 32)؛ لأن كل تعريفات العتاد (GPU Adreno 730، كاميرا SM8450، مودم X65، واي فاي QCA6490، شحن PM8350C، صوت `audio.primary.taro`، وفيرموير `firmware/`) مرتبطة عضوياً بمعالج SM8450 ونواة `5.10`.
- **حالة `v2/30_tree/vendor` و`v2/40_out/images/vendor.img`:**
  - `vendor.img` في `v2/40_out/images/` محدّث بالكامل (أُعيد تعبئته بعد 45 ثانية من تطبيق `stage131` في `2026-12-24 19:37:50`) ويشمل `stage120` و`stage131`، ويُعاد استخدامه مباشرة في `package_1702.py`.
  - إجمالي الفروق عن الستوك: **1 ملف محذوف** (`vendor.qti.hardware.vibrator.service.xml` عمداً لـ `stage113`/`stage116`)، **8 ملفات مضافة** (5 ملفات permissions + 3 مكتبات AIDL graphics/aconfig)، و**207 ملفاً معدّلاً** (معظمها طقم HALs المثبت عملياً من NE2210 SM8450 + باتشات البورت الموثّقة).
  - تم اكتشاف **5 ملاحظات/أخطاء طفيفة إلى متوسطة** (لا يوجد أي عائق إقلاع أو كراش حرج).

---

## القسم الأول: التصنيف الشامل لمكونات `vendor` (الفئات الثلاث)

### 1.1 الفئة 1 — `MUST stay GT2 Pro Stock` (أي استبدال من دونر SM8975 يكسر الإقلاع أو العتاد)

| المسار / المكون | الحجم / العدد | السبب التقني (ماذا ينكسر لو استُبدل بدونر SM8975؟) |
|---|---|---|
| `vendor/firmware/` (`126` ملفاً، `31.12 MiB` — مثل `a730_sqe.fw`, `a730_zap.*`, `CAMERA_ICP.*`, `evass.*`, `vpu20_1v.mbn`) | `31.12 MiB` | فيرموير GPU Adreno 730 ومعالج الكاميرا ICP والفيديو Venus الخاص بـ SM8450 (`taro`). أي ملف من SM8975 يسبب Kernel Panic أو فشل تشغيل الشاشة/الكاميرا. |
| `vendor/etc/display/thermallevel_to_fps.xml` و`vendor/etc/media_codecs{,_taro,_cape}.xml` و`vendor/etc/media_cape/video_system_specs.json` و`vendor/etc/public.libraries.txt` | مُستعادة للستوك عبر `stage86_vendor.py` | تحمي حدود الحراريات للوحة GT2 Pro (`samsung1024`) وحدود فك تشفير Venus الفعلية لـ SM8450 وتزيل المراجع المكسورة `libaiboost*.so`. |
| `vendor/etc/vintf/manifest/` (كامل ملفات VINTF عدا `vibrator` المستبدل بـ ODM) | طقم `taro` | تعرّف واجهات HAL المتاحة لـ Android 17 `system_server`. استبدالها بـ SM8975 يسبب `VINTF compatibility check failed` أو كراش HALs. |
| `vendor/build.prop` (خصائص المنصة: `ro.product.board=taro`, `ro.board.platform=taro`, `ro.product.first_api_level=31`, `ro.board.api_level=31`, `ro.vendor.build.version.sdk=32`) | أساسي | يربط `vendor` بـ `com.android.vndk.v32.apex` وعتاد `taro`. تغييره يكسر ربط المكتبات (`linkerconfig`) في الإقلاع المبكر. |
| `vendor/lib/` (`609 MiB`) و`vendor/lib64/` (`515 MiB`) و`vendor/bin/hw/` (طقم HALs لـ SM8450: مودم `qcril*`، صوت `audio.primary.taro.so`/`libar-pal.so`، رسوميات `vulkan.adreno.so`/`libGLESv2_adreno.so`، كاميرا `camera.qcom.so`/`com.qti.chi.override.so`، عرض `display.composer-service`) | `~1.24 GiB` | كل هذه الثنائيات مبنية لـ SM8450 VNDK v32 (طقم GT2 + ترقيات NE2210 SM8450 المثبتة على الجهاز). ثنائيات SM8975 غير متوافقة مع الكيرنل `5.10` وDRM/DSP. |

---

### 1.2 الفئة 2 — `Doesn't matter / Safe to leave untouched`

| المسار | التفاصيل | السبب |
|---|---|---|
| `vendor/app/` (`5` ملفات، `2.04 MiB`) و`vendor/overlay/` (`8` ملفات، `0.08 MiB`) و`vendor/oplus/` (`2` ملف، `2.91 MiB`) و`vendor/gpu/` (`4` ملفات، `3.26 MiB`) و`vendor/rfs/` | مطابقة 100% لستوك GT2 Pro | تعمل بصمت ولا تتعارض مع ColorOS 17. |
| `vendor/etc/permissions/{android.hardware.fingerprint, android.hardware.nfc, android.hardware.nfc.hce, android.hardware.nfc.hcef, com.nxp.mifare}.xml` | 5 ملفات مضافة في `v2/30_tree/vendor` | مكررة بدون ضرر (موجودة مسبقاً في `odm/etc/permissions/` كما وثّق `stage86_vendor.py`). |
| `vendor/etc/recovery-resource.dat`, `vendor/etc/group`, `vendor/etc/passwd`, `vendor/etc/perf/targetresourceconfigs.xml` | تعديلات طفيفة من طقم NE2210 | لا تسبب أي مشاكل وظيفية. |

---

### 1.3 الفئة 3 — `Proven GT2 Pro Port Patches Baked into vendor` (باتشات ضرورية لـ ColorOS 17 على GT2 Pro)

| المسار / التعديل | المصدر / المرحلة | الأثر الوظيفي المثبت على الجهاز |
|---|---|---|
| `vendor/etc/usb_audio_policy_configuration.xml` | **`stage131_usb_audio_deep_buffer.py`** | يضيف `flags="AUDIO_OUTPUT_FLAG_DEEP_BUFFER"` + بروفايل `PCM_24_BIT_PACKED` (48/96 kHz) و`PCM_16_BIT` (48 kHz) لـ `usb_device output` → **يحل خطأ `AudioFlinger error -38`** عند تشغيل الصوت عبر سماعات USB-C على ColorOS 17 (مُختبر حياً `S24_3LE 96kHz` بـ 0 underruns). |
| `vendor/etc/wifi/qca6490/WCNSS_qcom_cfg.ini` | **`stage120_wifi_and_audio_fix.py` (`stage88 --ini-only`)** | رفع `#OplusVersion=2099123103` لتحديث النسخة المخبّأة في `/mnt/vendor/persist/wlan/` + إرخاء `gRuntimePMDelay=5000`, `gEnableModulatedDTIM=1`, `bcast_twt=0`, `enable_twt=0`, `gNeighborLookupThreshold=82`, `gper_roam_enabled=0`, `gEnableNUDTracking=0` + `gEnableSuspend=3`, `McastBcastFilter=3` → يزيل تقطيع وتوقف الواي فاي. |
| حذف `vendor/etc/vintf/manifest/vendor.qti.hardware.vibrator.service.xml` + إزالة `service vendor.qti.vibrator` من `vendor/etc/init/vendor.qti.hardware.vibrator.service.rc` (مع إبقاء `chmod 0666 /dev/awinic_haptic`) | **`stage113` / `stage116`** | يمنع تعارض QTI Vibrator القديم مع خدمة `IOplusVibrator` المترقّاة في `odm` ليعمل O-Haptics الكامل في ColorOS 17. |
| `vendor/etc/selinux/{vendor_sepolicy.cil, vendor_sepolicy_debug.cil, vendor_file_contexts, vendor_service_contexts}` | **`stage103` / `stage113`** | تسجيل `IGameinferenceService/default` (`hal_gameinference_service`) و`IOplusVibrator/default` (`hal_vibrator_service`) وقواعد SELinux للـ HALs المرقّاة في `odm`. |
| `vendor/lib64/{android.hardware.graphics.allocator-V2-ndk.so, android.hardware.graphics.common-V7-ndk.so, libaconfig_storage_read_api_cc.so}` | بورت ColorOS 17 | مكتبات AIDL الرسومية و`aconfig` المطلوبة لربط `composer`/`allocator` مع فريمورك Android 17. |
| `vendor/build.prop` → `ro.hwui.use_vulkan=false`, `debug.sf.disable_backpressure=1`, `vendor.audio.feature.usb_offload.enable=false`, `vendor.audio.feature.usb_offload_burst_mode.enable=false`, `dalvik.vm.heapminfree=2m` | `stage85` / `stage86` / `fix_usbc_headphone_audio` | SkiaGL لتفادي أعطال Vulkan UI، تعطيل backpressure لسلاسة 120Hz، وتعطيل USB offload لتفادي تقطع سماعات Type-C. |
| `vendor/etc/init/{mstatdaemon, qapeservice, vendor_flash_recovery}.rc` + `init.target.rc` (تعطيل `vendor.qvirtmgr`) + `init.qcom.rc` (`lowend_plat_opt 0`) | بورت v2 | تعطيل الخدمات الخلفية غير الضرورية ومنع `vendor_flash_recovery` من استبدال OrangeFox عند الإقلاع! |
| `vendor/etc/audio/{sku_taro,sku_taro_qssi}/audio_policy_configuration.xml` و`etc/audio_policy_configuration.xml` و`etc/audio_policy_volumes.xml` | طقم الصوت المثبت لـ ColorOS 17 | مواءمة مسارات الصوت ومنحنيات مستوى الصوت مع ColorOS 17 وDolby Atmos. |

---

## القسم الثاني: الأخطاء والملاحظات المخفية المكتشفة في `v2/30_tree/vendor`

| # | الخطورة | المسار / السكربت | المشكلة المكتشفة والأثر | التوصية |
|---|---|---|---|---|
| **1** | **MEDIUM** | `v2/scripts/stage86_vendor.py` (السطور 88–90) مقابل `vendor/etc/vintf/manifest/vendor.qti.hardware.vibrator.service.xml` | `stage86_vendor.py --check` يفترض أن كل ملفات `gt2/vendor/etc/vintf/manifest/*` موجودة ومتطابقة مع الستوك، لكن `stage113`/`stage116` حذفت `vendor.qti.hardware.vibrator.service.xml` عمداً لصالح `IOplusVibrator` في `odm`. وبالتالي تشغيل `stage86_vendor.py --check` **سيفشل بخطأ `vintf manifest drift`** رغم أن شجرة `vendor` سليمة! | استثناء `vendor.qti.hardware.vibrator.service.xml` داخل فحص `stage86_vendor.py`. |
| **2** | **MEDIUM** | `vendor/build.prop` (`ro.vendor.build.security_patch=2026-03-01`) مقابل `my_manifest/build.prop` (`ro.vendor.build.security_patch=2026-12-01`) | عدم تطابق تاريخ التحديث الأمني بين `vendor/build.prop` (`2026-03-01`) و`my_manifest/build.prop` (`2026-12-01`) في `17.0.2.302`. لا يسبب كراشاً، لكن توحيده يضمن اتساق تقارير النظام. | مزامنة `ro.vendor.build.security_patch` إذا لزم، أو إبقاء `my_manifest` كمصدر الحقيقة. |
| **3** | **LOW** | `vendor/etc/init/hw/init.qcom.rc` (سطر 392) | يحتوي على `mkdir /data/vendor/camera_remote_dump 0777 root system` (مجلد تصحيح أخطاء بصلاحية `0777` موروث من NE2210 وغير موجود في ستوك GT2). | يُفضّل تضييق صلاحيته أو إزالته في أي تنظيف قادم لـ `vendor`. |
| **4** | **LOW** | `vendor/etc/init/mstatdaemon.rc` | خدمة `vendor.mstatservice` معطّلة (`disabled`)، لكن قسم `on boot` ما زال ينفّذ `setprop vendor.mstatservice.enable 1` (خاصية ميتة غير مستخدمة). | لا ضرر منه؛ تنظيف اختياري. |
| **5** | **INFO** | `vendor/bin/init.kernel.post_boot-taro.sh` (`vm_swappiness=160` + `lz4`) | في الإقلاع المبكر يضبط السكربت `lz4` و`vm_swappiness=160` ثم يأتي `product/bin/init.oplus.nandswap.sh` لاحقاً ليضبطه إلى `zstdn` (`5.5 GiB`) و`vm_swappiness=120`. هذا يؤكد أهمية إصلاح `product/bin/init.oplus.nandswap.sh` في `17.0.2.302` (انظر `AUDIT_PRODUCT_AND_MANIFEST.md` #3). | لا يلزم تعديل `vendor` هنا؛ الاعتماد على `product/bin/init.oplus.nandswap.sh` من `v2.2`. |
