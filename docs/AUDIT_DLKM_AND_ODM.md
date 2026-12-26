# تدقيق شامل لأقسام `vendor_dlkm` + `odm_dlkm` (Partition #8) و`odm` (Partition #9) — بورت ColorOS 17 لهاتف Realme GT 2 Pro (`RMX3301`)

> **النطاق:** مقارنة شاملة (قراءة فقط — دون أي تعديل على شجرات الروم) بين ستوك GT2 Pro (`SM8450`, ACK `5.10.226`) وصور البورت الحالية (`v2.2` / `v2.3` على كيرنل `WildCustom 5.10.236-v3.4-HZ250`):
> - **GT2 Stock**: `/run/media/eslam/linux/rom/work/unpacked/gt2/odm` و`/run/media/eslam/linux/rom/v2/20_target/images/{vendor_dlkm,odm_dlkm,odm}.img`
> - **Port v2.2/v2.3**: `/run/media/eslam/linux/rom/v2/30_tree/odm`، `/run/media/eslam/linux/rom/v2/50_patches/vendor_dlkm.img`، و`/run/media/eslam/linux/rom/v2/40_out/images/{odm,odm_dlkm,vendor_dlkm}.img`

---

## 1. ملخص هيكلي ومقارنة صور الأقسام الثلاثة

| القسم | نوع نظام الملفات / UUID | حجم GT2 Stock | حجم Port (`40_out`) | الفرق الفعلي | الحالة |
|---|---|---:|---:|---|---|
| **`vendor_dlkm.img`** | `ext2/ext4`, UUID `d6fab311-ed60-4752-86d2-1a9a966a1781` | `159,145,984 B` (`8a8a34c41153ac99`) | `159,145,984 B` (`9dcccf14ce194129`) | **373 `.ko` متطابقة 100%**. التعديل الوحيد: إزالة 3 أسطر مكررة من `lib/modules/modules.load` (`6,685 B → 6,628 B`: `qca_cld3_qca6490.ko`, `qca_cld3_qca6750.ko`, `qca_cld3_kiwi.ko`). | **سليم 100%** (45,848/45,848 KMI PASS) |
| **`odm_dlkm.img`** | `ext2/ext4`, UUID `378ca52f-abee-41e7-a1d8-f64f194d4e79` | `348,160 B` (`638c2c8b293f192e`) | `348,160 B` (`638c2c8b293f192e`) | **تطابق بايت-لبايت**. يحتوي **0 موديولات `.ko`** — مجرد stub فارغ (`etc/build.prop`, `etc/NOTICE.xml.gz`, `fs_config_*`). | **سليم 100%** |
| **`odm.img` (`odm/`)** | EROFS (`2,483` ملف في Stock مقابل `2,709` ملف في Port) | `1,650,479,104 B` (`8e89bd37dc6889f4`) | `1,753,374,720 B` (`663b2a8c98af6b92`) | **`+244` مضاف**، **`-18` محذوف**، **`~172` معدّل** (`+102.9 MB`: ترقيات HALs + Camera 155 + QNN HTP V69 + Vibrator 8116 + شيمز A17). | **يعمل بكفاءة** مع 5 ملاحظات/بقايا مخفية أدناه |

---

## 2. التصنيف (1): MUST Stay GT2 Pro Stock (أو Override خاص بـ GT2 Pro)

استبدال أي من هذه المكونات بملفات دونر OnePlus 16 (`SM8975` / `SM8850` / كيرنل `6.x`) يسبب **Kernel Panic فوري، كسر KMI، تعطل التاتش/الواي فاي/المودم/الكاميرا، أو الوقوف على شعار Realme**.

| القسم / المسار | المكون | لماذا يجب بقاؤه من GT2 Stock (أو باتش GT2) وماذا ينكسر مع الدونر؟ |
|---|---|---|
| **`vendor_dlkm`** (`lib/modules/*.ko`, `373` موديول) | موديولات الكيرنل (`camera.ko`, `cnss2.ko`, `oplus_chg_v2.ko`, `aw8697.ko`, `oplus_bsp_hybridswap_zram.ko`, `crypto_zstdn.ko`, `oplus_bsp_tp_comon`, إلخ) | مبنية لكيرنل ACK `5.10.226` ومطابقة بالـ CRC (`45,848` رمزاً) مع `WildCustom 5.10.236` و`vendor_boot` الستوك. موديولات الدونر مبنية لكيرنل وهاردوير مختلفين كلياً → رفض تحميل كامل أو kernel panic (وخلط `vendor_boot` يكسر 63 رمز `tp_*` للتاتش كما في `KNOWN_PITFALLS.md`). |
| **`odm_dlkm`** (`etc/build.prop`, stub) | قسم `odm_dlkm` الستوك | يظل مطابقاً للستوك؛ استبداله بديول `odm_dlkm` الخاص بـ OP16 يحمل موديولات غير متوافقة مع كيرنل `5.10`. |
| **`odm/etc/build.prop`** | خصائص `odm` (مطابقة 100% للستوك) | تحدد معرّفات الهاردوير وVNDK v32 والمنصة `taro` (`SM8450`). |
| **`odm/etc/power_profile/power_profile.xml`** | ملف الطاقة الحقيقي لـ GT2 Pro (`5000 mAh`, `4-3-1`) | مطابق للستوك مع إصلاح خطأ مطبعي واحد كان في ستوك Realme (`542.8.8` → `542.8`). استبداله بملف OP16 (`9000 mAh`, `3-3-2`) يفسد إحصائيات البطارية. |
| **`odm/etc/selinux/precompiled_sepolicy*.sha256`** | ملفات التحقق من سياسة SELinux (`stage104`) | **قاعدة حرجة (`stage104`):** يجب أن تظل قيم `.sha256` غير مطابقة للـ CIL حتى يقوم `secpolicyd` بإعادة تجميع السياسة وقت الإقلاع؛ تطابقها يجبر `init` على تحميل `precompiled_sepolicy` المبني بأداة `secilc` مختلفة فيرفضه الكيرنل ويعلق الجهاز على شعار Realme! |
| **`odm/etc/dolby/multimedia_dolby_dax_default.xml`** | إعدادات Dolby DAX (`stage120`) | استُعيدت لستوك GT2 Pro في `stage120` لإيقاف تضخيم الصوت التلقائي (`volume-leveler-amount` / `volmax-boost`) عند المستويات المنخفضة. |
| **`odm/vendor/etc/wifi/WCNSS_qcom_cfg.ini`** | إعدادات Wi-Fi (`stage88` + `stage120`) | ستوك GT2 Pro (`qca6490`) مع تحسينات زمن الاستجابة وDTIM/TWT/Roaming (`#OplusVersion=2099123103`). ملف OP16 خاص بشريحة Wi-Fi 7 مختلفة. |
| **`odm/bin/oplus_sensor_ssr` + طقم الحساسات/NFC/GPS/BT/البصمة** | `hals.conf`, `sensor_config.json`, `327` ملف NFC, `gps.conf`, `10` ملفات BT HAL, `lib64/hw/fpsensor_fingerprint.default.so`, `sidefp_fingerprint.default.so`, `libgf_hal_G7.so` | مرتبطة مباشرة بهاردوير GT2 Pro (حساسات SSC، قارئ بصمة Goodix G7 تحت الشاشة، شريحة NFC وGPS). أي ملف من OP16 يكسر البصمة أو الحساسات (`stage65` و`stage80`). |
| **`odm/firmware/fastchg/216AC/*` + `odm/etc/temperature_profile/sys_thermal_control_config{_gt,}.xml`** | جداول الشحن السريع 65W (`stage111`) والتحكم الحراري لـ GT Mode (`stage112`) | مضبوطة لبطارية Dual-Cell وشاحن 65W SuperVOOC وحدود حرارة SM8450. |
| **`odm/etc/vintf/telephony_manifest_{dsds,ssss}.xml` + `manifest_oplus_*`** | تعريفات VINTF للـ HALs | مطابقة لإصدارات الـ HALs المثبتة فعلياً على `odm` (شامل ترقية `gameopt V2` و`performance V5` و`charger V12` و`vibrator` و`gameinference`). |

---

## 3. التصنيف (2): Doesn't Matter / Safe to Strip or Ignore

| المسار / المكون | الحجم | التبرير |
|---|---|---|
| الـ **18 ملفاً المحذوفة** من ستوك `odm` (`vendor.oplus.hardware.charger-V6-service*`, `subsys-V3`/`subsys_radio-V4` ndk, `device_manifest_subsys.xml`, و7 مكتبات كاميرا 32-bit قديمة في `lib/` مثل `libstfaceunlockocl.so` 64.8 MB و`libancbase_rt_retain.so` 20.7 MB و`libCNamaSDK_vendor.so` 17.3 MB) | وفّرت ~115 MB | استُبدلت بإصدارات أحدث (`charger-V12`, `subsys-V5/V8`) أو مكتبات 64-bit فقط؛ حذفها آمن تماماً. |
| **`odm/lib{,64}/soundfx/libswspatializer.so`, `liboplusupmixeffect.so`, `lib{,64}/libspatializerparamstorage.so`** | `4.58 MB` | بقايا Spatial Audio غير مسجّلة في `odm/etc/audio_effects.xml` بينما Spatial Audio معطّل في البورت — **آمن حذفها تماماً**. |
| **`odm/etc/selinux/precompiled_sepolicy*`** (الملفات الثنائية المجمّعة مسبقاً) | `4.60 MB` | لا تُستخدم فعلياً وقت الإقلاع بسبب عدم تطابق `.sha256` المتعمّد في `stage104` (لا تغيّر ملفات `.sha256`؛ فقط لاحظ أن الثنائيات نفسها خاملة). |
| **`odm/etc/init/init.vendor.soccp_logger_daemon.rc`** | `412 B` | يعتمد على `vendor/bin/diag_mdlog` و`odm/etc/charge.cfg` (كلاهما موجود فعلياً) لتسجيل تشخيص الشحن عند التفعيل فقط — آمن تركه أو حذفه. |

---

## 4. التصنيف (3): Donor-Upgradable Pieces — تعمل بكفاءة 100% على GT2 Pro

هذه المكونات نُقلت أو رُقّيت من دونر ColorOS 17 داخل `odm` وتم التحقق من سلامة اعتماديات ELF الخاصة بها (0 روابط مكسورة، 0 تضارب VNDK v32):

| المكون المرقّى | الملفات الرئيسية في `odm/` | حالة التوافق والتحقق التقني |
|---|---|---|
| **GameOpt HAL V2 + Performance HAL V5 + GameInference V1** (`stage103` + `stage109`) | `bin/hw/vendor.oplus.hardware.gameopt-service`, `bin/hw/vendor-oplus-hardware-performance-V1-service`, `bin/hw/vendor.oplus.hardware.gameinference-service` + `lib64/vendor.oplus.hardware.{gameopt-V2,performance-V1..V5,gameinference-V1,hummingbird-V1,osense.client-V1}-ndk.so` + `libosensenativeproxy_client.so` | **100% متوافق.** يحلّ تجاهل ColorOS 17 لاستدعاءات الألعاب (`checkVersionAtLeast(2)`) ويشغّل ColorX SR / Frame Interpolation بدون أخطاء. |
| **مكتبات الشيم المعاد تسميتها A17 In-Place SONAME (`stage109`)** | **10 مكتبات في `odm/lib64/`** (`4.05 MB` إجمالاً): `lib17.so`, `liba17.so` (16 مستخدماً), `libapexsuppo17.so`, `libbind17.so`, `libbs17.so` (8), `libcuti17.so` (7), `libgralloctyp17.so`, `libprocessgro17.so`, `libtinyxm17.so`, `libuti17.so` (6) | **10/10 مستخدمة فعلياً — 0 شيمز ميتة!** تصميم ذكي يمنع تماماً حجب (shadowing) مكتبات `VNDK v32` (`libcutils`, `libprocessgroup`, `libtinyxml2`) الذي سبّب تعطل composer/USB في `stage105`/`stage106`. |
| **OPlus Vibrator AIDL + RichTap O-Haptics** (`stage103` + `stage113` + `stage116`) | `bin/hw/vendor.oplus.hardware.vibrator-service` (مُعدّل بـ `stage113` لموتور 8151), `etc/vibrator/vibrator_effect.json`, `etc/vibrator/8116/*` (`111` ملف، `1.95 MB`), `libaacvibrator.so`, `libsivibrator.so`, `liboplusvibratoreffect.so`, `vendor.aac.hardware.richtap.vibrator-V2-ndk.so`, `vendor.oplus.hardware.oplusvibrator-V2-ndk.so` | **100% متوافق.** يشغّل الاهتزاز التفاعلي O-Haptics وملفات `.he` فوق درايفر `/dev/awinic_haptic` في `qcom-hv-haptics.ko` مع إصلاح اهتزاز المكالمات الواردة. |
| **Charger HAL V12 + `gauged`** | `bin/hw/vendor.oplus.hardware.charger-V12-service`, `bin/hw/gauged`, `etc/init/vendor.oplus.hardware.charger-V12-service.rc`, `etc/vintf/manifest/manifest_oplus_charger_aidl.xml`, `lib{,64}/vendor.oplus.hardware.charger-V12-ndk.so` | **يعمل بكفاءة** (يستبدل V6 لتوافق واجهة ColorOS 17 للشحن وصحة البطارية) — باستثناء سطر `service ufcsd` الميت المذكور في البند 5. |
| **AudioX Dolby Bridge** (`stage100` + `stage120`) | `lib64/soundfx/libaudiox_dolby_bridge.so` + تسجيل UUID `41f6c0f4-5d8f-11ec-bf63-0242ac130002` في `etc/audio_effects.xml` | **100% متوافق** (`NEEDED=3`, بدون اعتماديات مفقودة). يعمل كـ pass-through شفاف يمنع معالجة Dolby مرتين مع `DolbyServiceBridge`. |
| **Camera 155 / ArcSoft / QNN HTP V69** (`stage71`) | `lib64/aiframe/` (9 ملفات، `86.3 MB` شامل `libQnnHtpV69Skel.so` المطابق لمعالج Hexagon V69 في SM8450!) + مكتبات ArcSoft Turbo Fusion / Super Night RAW المحدّثة | **100% متوافق** مع `camera_155_7.006.123` على SM8450. |
| **Subsys V5 / Radio V8 / EID V2** | `app/EidService_V2/EidService_V2.apk`, `lib64/libqti-radio-service.so`, `lib64/libqti-subsys-service.so`, `lib64/libsubsys-service.so`, `lib/vendor.oplus.hardware.subsys{-V5,_radio-V8}-ndk_platform.so` | **100% متوافق** مع فريمورك اتصالات ColorOS 17. |

---

## 5. الأخطاء المخفية والبقايا المكتشفة في `odm` و`vendor_dlkm` الحاليين (`v2.2` / `v2.3`)

بعد فحص كل الروابط الرمزية (`0` مكسور)، اعتماديات `readelf -d`، ملفات `etc/init/*.rc`، والمكتبات في `odm` و`vendor_dlkm`:

| # | الخطورة | المشكلة المكتشفة والأدلة الموثّقة | الحل المقترح |
|---|---|---|---|
| **1** | **متوسطة** | **تعريف خدمة ميتة `service ufcsd` في `odm/etc/init/vendor.oplus.hardware.charger-V12-service.rc`:**<br>يحتوي الملف على `service ufcsd /odm/bin/hw/ufcsd`، بينما الملف الثنائي **`/odm/bin/hw/ufcsd` غير موجود أصلاً** في `odm/bin/hw/` (وGT2 Pro يدعم SuperVOOC 65W ولا يملك شريحة UFCS). عند تفعيل أي trigger للـ UFCS يسجّل `init` خطأ `Cannot find '/odm/bin/hw/ufcsd'`. | إزالة بلوك `service ufcsd` وأي `start ufcsd` من `odm/etc/init/vendor.oplus.hardware.charger-V12-service.rc`. |
| **2** | **متوسطة** | **6 مكتبات Spatial Audio / Upmix يتيمة (`4.58 MB`) ما زالت في `odm`:**<br>- `odm/lib/soundfx/libswspatializer.so` (`2.16 MB`) و`odm/lib64/soundfx/libswspatializer.so` (`2.34 MB`)<br>- `odm/lib/soundfx/liboplusupmixeffect.so` (`15 KB`) و`odm/lib64/soundfx/liboplusupmixeffect.so` (`24 KB`)<br>- `odm/lib/libspatializerparamstorage.so` (`16 KB`) و`odm/lib64/libspatializerparamstorage.so` (`28 KB`)<br>غير مسجّلة في `odm/etc/audio_effects.xml` والـ Spatial Audio معطّل بالكامل في البورت. | حذف المكتبات الست من `v2/30_tree/odm` لتوفير `4.58 MB` وتنظيف `odm_fs_config`/`odm_file_contexts`. |
| **3** | **منخفضة-متوسطة** | **ملفات `precompiled_sepolicy*` الخاملة (`4.60 MB`) في `odm/etc/selinux/`:**<br>تشمل `precompiled_sepolicy` (`1.99 MB`)، `precompiled_sepolicy_debug` (`2.02 MB`)، و3 ملفات مضافة في البورت (`precompiled_file_contexts` `280 KB`, `precompiled_property_contexts` `244 KB`, `precompiled_service_contexts` `73 KB`). بسبب تعطيل `stage104` المتعمّد لملفات `.sha256`، هذه الملفات الثنائية لا تُحمّل وقت الإقلاع. | **لا تلمس ملفات `.sha256` المقصود اختلافها في `stage104`** (إلا لو اختبرت التجميع على الجهاز)، ويمكن تنظيف الـ 3 ملفات `precompiled_*_contexts` المضافة إن لم تكن مطلوبة لـ `secpolicyd`. |
| **4** | **منخفضة** | **حذف `odm/bin/init.vendor.wifi.smart_antenna_switch.sh` (`1,376 B`) من ستوك GT2:**<br>السكربت كان موجوداً في `gt2/odm/bin/` وحُذف في `v2/30_tree/odm`. | التحقق إن كانت أي خدمة `init` في `vendor`/`odm` ما زالت تستدعيه؛ وإن كان الأمر كذلك، استرجاعه من `gt2/odm/bin/`. |
| **5** | **منخفضة** | **`odm/etc/init/init.camera_update.rc` ينشئ `/data/vendor/camera_update` بصلاحية `0777`:**<br>السطر `mkdir /data/vendor/camera_update 0777 camera camera` — صلاحية أوسع من اللازم أمنياً (تُفضّل `0770`). | تضييقها إلى `0770 camera camera` في أي تنظيف مستقبلي لـ `odm`. |

---

## 6. ملخص التقييم النهائي للأقسام الثلاثة

- **`vendor_dlkm.img` و`odm_dlkm.img`:** **مثاليان وجاهزان 100%** — لا يحتاجان أي تعديل (373 موديول KMI سليم، `modules.load` منظّف، `odm_dlkm` stub مطابق للستوك).
- **`odm.img` (`v2/30_tree/odm`):** **مستقر جداً ونظيف معمارياً** — جميع شيمز `stage109` (`*17.so`) الـ 10 مستخدمة بلا أي شيم ميت، ولا توجد روابط مكسورة أو تضارب `VNDK v32`، وإصلاح `power_profile.xml` (`542.8`) و`Dolby`/`Wi-Fi`/`Vibrator`/`GameOpt V2` كلها مطبّقة بدقة. التنظيف المقترح محدود ببساطة في حذف `service ufcsd` الميت وحذف الـ 6 مكتبات Spatializer اليتيمة (`4.58 MB`).
