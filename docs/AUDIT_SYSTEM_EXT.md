# تدقيق شامل لبارتيشن #7 (`system_ext`) — Realme GT 2 Pro (`RMX3301`) ColorOS 17 Port

هذا التقرير يوثّق مقارنة عميقة ملفاً بملف وخاصيةً بخاصية بين **4 مصادر فعلية على القرص** لبارتيشن `system_ext`:

1. **Stock GT2 Pro (`RMX3301` EUEX A15):** `/run/media/eslam/linux/rom/work/unpacked/gt2/system_ext`
2. **Donor 17.0.2.302 Raw (`PYB110` CN01 A17):** `/run/media/eslam/Data/op16_1702_images/system_ext.img`
3. **Working v2.2 Port (`17.0.1.201`):** `/run/media/eslam/linux/rom/v2/30_tree/system_ext`
4. **Current 17.0.2.302 Port (`v2.3`):** `/run/media/eslam/Data/op16_1702_port/tree/system_ext` و`build_1702_trees.py`

---

## ملخص تنفيذي (Executive Summary)

| المقياس | Stock GT2 Pro (A15) | Donor 17.0.2.302 Raw | Port v2.2 (17.0.1) | Port 17.0.2.302 (v2.3) |
|---|---|---|---|---|
| **عدد مجلدات `app/`** | 66 (`837.8 MiB`) | 77 (`494.6 MiB`) | 60 (`389.4 MiB`) | **78 (`494.6 MiB`) — به 18 تطبيق CN/OTA/Satellite زائد + تضارب `OTA` مع `OplusOtaStub`!** |
| **عدد مجلدات `priv-app/`** | 42 (`611.6 MiB`) | 47 (`703.7 MiB`) | 47 (`634.0 MiB`) | **49 (`703.2 MiB`) — به 3 تطبيقات CN/BeiDou/UpgradeGuide زائدة، وغياب `ChargeLimit` و`DisplayColor` (مع وجود `ColorLab`)** |
| **`apex/`** | 2 (`43.5 MiB` منها `vndk.v32`) | 2 (`3.48 MiB` بدون `vndk.v32`) | 3 (`24.44 MiB` مع `vndk.v32`) | **3 (`24.44 MiB` — سليم!)** |
| **`etc/sysconfig/`** | 7 ملفات | 13 ملفاً | 15 ملفاً | **13 ملفاً — مفقود `dolby_service_bridge.xml` و`charge_limit.xml`!** |
| **`etc/default-permissions/`** | 0 | 0 | 1 (`gt2pro_charge_limit.xml`) | **0 — مفقود `gt2pro_charge_limit.xml`!** |

---

## القسم الأول: التصنيف الشامل لمكونات `system_ext` (الفئات الثلاث)

### 1.1 الفئة 1 — `MUST Stock / GT2 Overlay` (استبدالها بالدونر يكسر الإقلاع أو الوظائف الأساسية)

| المسار / الخاصية | Stock GT2 / Port `v2.2` | Donor `17.0.2.302` | الحالة في `17.0.2.302` Port | ماذا ينكسر إذا استُبدل بالدونر؟ |
|---|---|---|---|---|
| `system_ext/apex/com.android.vndk.v32.apex` (`20.96 MiB`) | **Stock/v2.2:** مطلوب لربط مكتبات VNDK v32 الخاصة بـ `vendor`/`odm` لـ GT2 Pro (`first_api_level=31`) | غير موجود في دونر OP16 (`first_api_level=36`) | **سليم** (منسوخ في `build_1702_trees.py` وله بوابة preflight) | **تعليق فوري على شعار Realme قبل mount `/data`** (موثق في `KNOWN_PITFALLS.md` #8). |
| `system_ext/etc/selinux/system_ext_property_contexts` (دمج سطور v2.2 الناقصة مثل `sys.persist.browser_swipeup_anim.enable u:object_r:theme_prop:s0`) | **v2.2:** يحتوي السطر المطلوب لـ `SystemUI` | ناقص في دونر 17.0.2.302 | **سليم** (مدمج في `build_1702_trees.py` وله بوابة preflight) | **تهنيج عنيف + كراش-لوب `com.android.systemui`** (`Permission denied` على `sys.persist.browser_swipeup_anim.enable`). |
| `system_ext/framework/oplus-wifi-service.jar` + `.fsv_meta` (مع حذف `oat/arm64/oplus-wifi-service.*`) | **v2.2 (`stage91_softap_patch.py`):** باتش SoftAP 5GHz Band 1 لـ GT2 Pro + تحديث Merkle root في `.fsv_meta` | دونر خام بدون باتش SoftAP | **سليم** (`jar=5,327,650 B`، `fsv_meta` متطابق الحجم، 0 ملفات `oat` قديمة) | فشل تشغيل نقطة الاتصال 5GHz (Hotspot) على GT2 Pro. |
| `system_ext/priv-app/DolbyServiceBridge` + `etc/permissions/privapp-permissions-com.gt2pro.dolbybridge.xml` + **`etc/sysconfig/dolby_service_bridge.xml`** | **v2.2 (`stage101`):** جسر Dolby Atmos الرسمي مع `<allow-in-power-save>` و`<hidden-api-whitelisted-app>` | غير موجود في الدونر | **ناقص في 17.0.2.302!** (`CRITICAL #2`) — الـ APK و`privapp-permissions` موجودان، لكن **`etc/sysconfig/dolby_service_bridge.xml` مفقود!** | بدون `dolby_service_bridge.xml`، يقوم Doze بقتل `com.gt2pro.dolbybridge` في الخلفية ويمنع استدعاءات الـ hidden API على Android 17! |
| `system_ext/priv-app/ChargeLimit` + `privapp-permissions-com.gt2pro.chargelimit.xml` + `etc/default-permissions/gt2pro_charge_limit.xml` + `etc/sysconfig/charge_limit.xml` + `bin/gt2pro_charge_limit.sh` + `etc/init/gt2pro_charge_limit.rc` | **v2.2 (`stage124`):** تطبيق وخدمة حد الشحن اليدوي (80%/85%/90%) مع صلاحية الإشعارات واستثناء Doze | غير موجود في الدونر | **مكسور جزئياً في 17.0.2.302!** (`HIGH #3`) — `bin/gt2pro_charge_limit.sh` و`rc` موجودان، لكن **`priv-app/ChargeLimit` و`privapp-permissions` و`default-permissions/gt2pro_charge_limit.xml` و`sysconfig/charge_limit.xml` مفقودة!** | يعمل السكربت الخلفي بدون واجهة تحكم `ChargeLimit` في النظام، وإذا أُعيدت الواجهة بدون `default-permissions` و`sysconfig` ستفقد الإشعارات وتُقتل في Doze. |
| `system_ext/priv-app/ColorLab` (بديل `DisplayColor` في 17.0.2.302) + `privapp-permissions-com.gt2pro.colorlab.xml` + `bin/gt2pro_display_color.sh` + `etc/init/gt2pro_display_color.rc` | **v2.2 (`stage125`):** `DisplayColor` + daemon SurfaceFlinger (`LAST="off"`) | غير موجود في الدونر | **`ColorLab` مثبّت بدلاً من `DisplayColor`** (تحقق أن `gt2pro_display_color.sh` متوافق معه؛ وهو بالفعل يحتوي `LAST="off"`) | فقدان التحكم بألوان الشاشة (KCAL/SurfaceFlinger matrix). |
| `system_ext/app/OplusOtaStub` (بديلاً عن `system_ext/app/OTA`) | **v2.2 (`stage102`):** بطاقة OTA مخصصة للبورت مع **حذف** `system_ext/app/OTA` الأصلي | دونر به `app/OTA` (`21.73 MiB`) | **مكسور في 17.0.2.302!** (`CRITICAL #1`) — **`app/OTA` و`app/OplusOtaStub` موجودان معاً!** | تضارب حزم (`com.oplus.ota` مكرر) أو استمرار عمل عميل OTA الصيني الخاص بـ OP16 بدلاً من الـ stub! |
| `system_ext/bin/gt2pro_runtime.sh`, `gt2pro_dpi_watch.sh` + `etc/init/{gt2pro_runtime,gt2pro_dpi_watch,gt2pro_flashd}.rc` + `bin/storage.tracing.services` + `etc/init/storage_tracing.rc` | **v2.2 (`stage88` / `stage99`):** خدمات GT2 Pro الأساسية (`gt2pro_flashd.rc` يضبط صلاحيات `0666` على sysfs الفلاش المزدوج PM8350C) | غير موجودة في الدونر | **سليم** (منسوخة في `build_1702_trees.py`) | تعطل الفلاش المزدوج من SystemUI، وتعطل مراقبة DPI وإعدادات الإقلاع. |
| `system_ext/etc/build.prop` → `ro.oplus.image.system_ext.brand=realme` + تعطيل 4 خصائص LE Audio + تعطيل 5 خصائص BT logging + حذف `ro.hardware.uwb_uci` و`persist.vendor.bluetooth.haltest` | **v2.2:** مضبوط لـ GT2 Pro (`realme` + لا UWB + لا LE Audio offload) | دونر به `uwb_uci` وLE Audio مفعّل | **سليم أساسياً**، لكن **8 خصائص Telemetry/Debug رجعت مفعّلة** + نقص `persist.bluetooth.leaudio.allow.multiple.context=false` (`HIGH #4`) | تفعيل UWB/LE Audio offload يسبب أخطاء HAL وبطء بلوتوث، وتفعيل `ostatsd`/`junkmonitor`/`tpcatcher` يستهلك CPU وبطارية. |

---

### 1.2 الفئة 2 — `Doesn't matter / Safe to Debloat` (تطبيقات وملفات CN/OP16/ميتة يجب حذفها)

| المسار | الحجم في `17.0.2.302` | التصنيف | السبب |
|---|---|---|---|
| **21 تطبيق CN / OTA / Satellite / Subsys في `app/` و`priv-app/`** (محذوفة كلها في `v2.2`!) | **`184.38 MiB`!** | **فئة 2 (حذف إلزامي للنظافة وتوفير `super`)** | • **OTA/Upgrade CN (`67.74 MiB`):** `app/OTA` (`21.73 MiB` — يتعارض مع `OplusOtaStub`!), `priv-app/UpgradeGuide` (`37.84 MiB`), `app/SystemAppUpdateService` (`8.14 MiB`), `app/SAUHelper` (`0.03 MiB`)<br>• **Telemetry/CN Bloat (`103.55 MiB`):** `app/LogTrialCommercial` (`35.56 MiB`), `app/PostmanService` (`30.95 MiB`), `app/OplusLocationService` (`27.28 MiB`), `app/OplusCredentialCN` (`8.13 MiB`), `app/CrsVcrbtSwitch` (`1.63 MiB`)<br>• **OP16 Satellite/BeiDou HW غير موجود على GT2 (`4.66 MiB`):** `priv-app/BeidouMsgService` (`4.49 MiB`), `app/NtnSatApp` (`0.11 MiB`), `app/RsmcSatelliteAuth` (`0.03 MiB`), `app/TTSatelliteAuth` (`0.03 MiB`)<br>• **OP16 Subsys CN Plugins (`8.44 MiB`):** `priv-app/SubsysInterfacePlugin` (`4.28 MiB`), `app/SubsystemApp` (`1.04 MiB`), `app/SubsysPlugins_plugin_{AppSense,BorderPreSearch,CellMap,CellularQoe,MotionSense,WifiQoe}` (`3.12 MiB`) + `framework/subsys-swnet-llm-plugin.jar` (`0.39 MiB`). |
| `system_ext/bin/gt2pro_flashd` و`system_ext/bin/gt2pro_flashd.sh` | ملفان ميتان (`MEDIUM #5`) | **فئة 2 (حذف)** | كما يوثّق `etc/init/gt2pro_flashd.rc` نفسه (`stage99`): تم استبدال daemon `gt2pro_flashd` بصلاحيات `chmod 0666` مباشرة؛ الثنائي والسكربت غير مستدعيين نهائياً! (**تنبيه:** أبقِ `etc/init/gt2pro_flashd.rc`!). |

---

### 1.3 الفئة 3 — `Not in Stock — Safe 100% from Donor` (مكاسب ColorOS 17.0.2.302)

| المسار | التفاصيل في Donor `17.0.2.302` | التصنيف | ملاحظات وتحذيرات |
|---|---|---|---|
| `system_ext/priv-app/SystemUI/SystemUI.apk` و`Settings/Settings.apk` وباقي تطبيقات النظام الأساسية في ColorOS 17.0.2.302 | أحدث نسخة ColorOS 17.0.2.302 (`sub_api=26`, `2026-12-10`) | **فئة 3 (حرج)** | **قاعدة ذهبية (`KNOWN_PITFALLS.md` #8):** يجب بقاء `SystemUI.apk` بتوقيع **OPPO الأصلي** (`O=Oplus`) وعدم إعادة توقيعه أبداً وإلا هبط من `u:r:platform_app` إلى `u:r:priv_app` ودخل في كراش-لوب! |
| `system_ext/etc/selinux/{system_ext_sepolicy.cil, system_ext_sepolicy_debug.cil, plat_sepolicy_debug.cil, *.sha256}` | سياسة SELinux المحدثة لـ Android 17.0.2.302 | **فئة 3** | **ممنوع استبدالها بملفات `v2.2` (`17.0.1`)**؛ فقط دمج السطور الناقصة في `system_ext_property_contexts`. |
| `system_ext/framework/` (376 ملفاً بعد حذف `oplus-wifi-service.*` oat و`subsys-swnet-llm-plugin.jar`) و`lib/` و`lib64/` و`opex/` و`oplus/` و`overlay/` و`etc/vintf/manifest/` | فريمورك ومكتبات ColorOS 17.0.2.302 الكاملة | **فئة 3** | آمنة 100% من الدونر. |
| `system_ext/etc/permissions/privapp-permissions-pui.xml` | صلاحية `START_ACTIVITIES_FROM_BACKGROUND` لمثبّت PUI | **فئة 3** | آمنة ومطلوبة إذا كان PUI مستبدلاً لـ PackageInstaller. |

---

## القسم الثاني: قائمة الأخطاء والانحدارات المخفية المكتشفة في `17.0.2.302` (`system_ext`)

| # | الخطورة | المسار في `op16_1702_port/tree/system_ext` | المشكلة المكتشفة والأثر الفعلي | الإصلاح المطلوب في `build_1702_trees.py` |
|---|---|---|---|---|
| **1** | **CRITICAL** | `app/OTA` (`21.73 MiB`) + 20 تطبيق CN/Satellite/Logging/Subsys (`162.65 MiB`) — المجموع **`184.38 MiB`** | `build_1702_trees.py` أضاف `app/OplusOtaStub` دون حذف `app/OTA` الأصلي (تضارب حزمة `com.oplus.ota`!) ولم يحذف الـ 20 تطبيقاً الصينية/الفضائية التي حذفها `v2.2` (`UpgradeGuide`, `LogTrialCommercial`, `PostmanService`, `OplusLocationService`, `OplusCredentialCN`, `BeidouMsgService`, `NtnSatApp`, `RsmcSatelliteAuth`, `TTSatelliteAuth`, `SAUHelper`, `SystemAppUpdateService`, `CrsVcrbtSwitch`, `SubsystemApp`, `SubsysInterfacePlugin`, `SubsysPlugins_plugin_*`). | حذف `app/OTA` والـ 20 تطبيقاً المذكورة (+ `framework/subsys-swnet-llm-plugin.jar*`) داخل `step_system_ext()` لتوفير **`~185 MiB`** من `super` ومنع تضارب `OplusOtaStub`. |
| **2** | **CRITICAL** | `etc/sysconfig/dolby_service_bridge.xml` | **مفقود بالكامل** رغم تثبيت `priv-app/DolbyServiceBridge`! بدون هذا الملف يفقد جسر Dolby Atmos استثناء Doze (`<allow-in-power-save>`) واستثناء الـ hidden API (`<hidden-api-whitelisted-app>`). | نسخ `v2/30_tree/system_ext/etc/sysconfig/dolby_service_bridge.xml` إلى `NEW/system_ext/etc/sysconfig/` داخل `step_system_ext()`. |
| **3** | **HIGH** | `priv-app/ChargeLimit` + `etc/permissions/privapp-permissions-com.gt2pro.chargelimit.xml` + `etc/default-permissions/gt2pro_charge_limit.xml` + `etc/sysconfig/charge_limit.xml` | `bin/gt2pro_charge_limit.sh` و`etc/init/gt2pro_charge_limit.rc` يعملان عند كل إقلاع، لكن تطبيق الواجهة `priv-app/ChargeLimit` وملفات صلاحياته و`default-permissions` و`sysconfig` **كلها مفقودة** من `P1702`! (بينما `ColorLab` موجود كبديل لـ `DisplayColor`). | استعادة `priv-app/ChargeLimit` + `etc/permissions/privapp-permissions-com.gt2pro.chargelimit.xml` + `etc/default-permissions/gt2pro_charge_limit.xml` + `etc/sysconfig/charge_limit.xml` من `v2/30_tree/system_ext/` (ما لم يكن `ColorLab` يدمج ميزة ChargeLimit داخله، وفي تلك الحالة يُتحقق من `gt2pro_charge_limit.rc`). |
| **4** | **HIGH** | `etc/build.prop` (8 خصائص Telemetry/Debug + خاصية LE Audio) | رجعت 8 خصائص تسجيل وتتبّع ثقيلة إلى التفعيل من دونر 17.0.2.302: `persist.sys.ostatsd.enable=1`, `persist.sys.ostats_pullerd.enable=1`, `persist.sys.ostats_tpd.enable=1`, `persist.sys.log.lfeh=true`, `persist.sys.oppo.junkmonitor=true`, `persist.sys.oplusdebug.tpcatcher=14`, `persist.vendor.tracing.hsuart.enabled=1`, `log.tag.DeviceStatisticsService=DEBUG`، بالإضافة لغياب `persist.bluetooth.leaudio.allow.multiple.context=false`. | إضافة هذه الـ 9 خصائص (معطّلة مثل `v2.2`) إلى `set_props()` في `step_system_ext()`. |
| **5** | **MEDIUM** | `bin/gt2pro_flashd` و`bin/gt2pro_flashd.sh` | ملفان ثنائيان/سكربتان ميتان منذ `stage99` (لا يستدعيهما `etc/init/gt2pro_flashd.rc`). | حذف `bin/gt2pro_flashd` و`bin/gt2pro_flashd.sh` مع **الإبقاء على `etc/init/gt2pro_flashd.rc`** لضبط صلاحيات الفلاش المزدوج. |
