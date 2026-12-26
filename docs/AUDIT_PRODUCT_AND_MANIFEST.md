# تدقيق شامل لبارتيشن #4 (`product`) وبارتيشن #5 (`my_manifest`) — Realme GT 2 Pro (`RMX3301`) ColorOS 17 Port

هذا التقرير يوثّق مقارنة عميقة ملفاً بملف وخاصيةً بخاصية بين **4 مصادر فعلية على القرص** لبارتيشني `product` و`my_manifest`:

1. **Stock GT2 Pro (`RMX3301` EUEX A15):** `/run/media/eslam/linux/rom/work/unpacked/gt2/{product,my_manifest}`
2. **Donor 17.0.2.302 Raw (`PYB110` CN01 A17):** `/run/media/eslam/Data/op16_1702_images/{product,my_manifest}.img`
3. **Working v2.2 Port (`17.0.1.201`):** `/run/media/eslam/linux/rom/v2/30_tree/{product,my_manifest}`
4. **Current 17.0.2.302 Port (`v2.3`):** `/run/media/eslam/Data/op16_1702_port/tree/{product,my_manifest}` و`build_1702_trees.py`

---

## ملخص تنفيذي (Executive Summary)

### نظام التصنيف المعتمد
- **الفئة 1 (`MUST Stock / GT2 Overlay`):** يجب أخذه من الستوك أو من طبقة تخصيص GT2 Pro (`v2/30_tree` / `camera_155`). استبداله بالدونر يكسر السطوع/البصمة، أو Circle to Search / GMS overlays، أو يفرض `vm_swappiness=200` على SM8450، أو يفسد هوية الجهاز RMX3301.
- **الفئة 2 (`Doesn't matter / Safe Donor or Debloat`):** لا يؤثر بقاؤه من الدونر أو حذفه (مثل ملفات `etc/*.map`، `data_embedded_file.csv`، تطبيقات A15 القديمة في ستوك `product/app`).
- **الفئة 3 (`Donor-Only — Safe 100%`):** غير موجود في ستوك GT2 Pro وآمن أخذه من دونر `17.0.2.302` بكامل قدراته (مثل `com.google.android.gmssystem.prodvic.apex`، `qti-telephony-utils-prd.jar`، `StatementService`، و`product_sepolicy.cil` المتوافق مع A17).

### نظرة سريعة على الحجم والحالة في `17.0.2.302`

| البارتيشن | Stock GT2 Pro | Donor 17.0.2.302 | Port v2.2 | Port 17.0.2.302 | الحالة في `17.0.2.302` |
|---|---|---|---|---|---|
| **`product`** | 201 ملف (~16 MiB، بدون `apex`/`priv-app`) | 240 ملف (~170 MiB مع `gmssystem.prodvic.apex`) | 264 ملف (~209 MiB مع 22 FP overlay + `Gt2FpFrameworkOverlay` + `camera_155`) | 266 ملف (~212 MiB) | **به 4 أخطاء/انحدارات مخفية** (أخطرها فقدان `Gt2FpFrameworkOverlay` و`ContextualSearchOverlay` و`GmsConfigOverlayCommonEx` من `product/overlay/`، ورجوع `init.oplus.nandswap.sh` إلى `vm_swappiness=200`!) |
| **`my_manifest`** | 18 ملف (`build.prop` 77 خاصية + `.map`) | 20 ملف (`build.prop` 81 خاصية + `.map` + `data_embedded_file.csv`) | 20 ملف (`build.prop` 83 خاصية) | 20 ملف (`build.prop` 84 خاصية) | **به انحدار متوسط/عالي** (`ro.build.display.ota=PYB110_11_A.49` لم يُعدّل مثل v2.2، وبقايا `PYB110`/`domestic_OnePlus`/`SM8975`) |

---

## القسم الأول: المراجعة العميقة لبارتيشن #4 (`product`)

### 1.1 الفئة 1 — `MUST Stock / GT2 Overlay` (استبدالها بالدونر يكسر وظائف حقيقية)

| المسار / الخاصية | Stock GT2 / Port `v2.2` | Donor `17.0.2.302` | الحالة في `17.0.2.302` Port | ماذا ينكسر إذا أُخذ من الدونر؟ |
|---|---|---|---|---|
| `product/overlay/Gt2FpFrameworkOverlay/Gt2FpFrameworkOverlay.apk` | **v2.2:** RRO مخصص لـ GT2 Pro (`priority=900`, target `android`) يضبط `config_screenBrightnessSettingMinimumFloat = 8/8191` وإعدادات إطار البصمة/السطوع لـ GT2 Pro | غير موجود في الدونر | **مفقود تماماً في 17.0.2.302!** (`CRITICAL #1`) | يرجع الحد الأدنى لشريط السطوع وخريطة السطوع التلقائي وإطار البصمة لقيم OP16 بدلاً من لوحة GT2 Pro (`samsung1024`). ويجب وجوده في `/product/overlay` لأن ColorOS 17 OMS لا يمسح `/my_product/overlay`. |
| `product/overlay/ContextualSearchOverlay/ContextualSearchOverlay.apk` و`product/overlay/GmsConfigOverlayCommonEx/GmsConfigOverlayCommonEx.apk` | **v2.2:** موجودان داخل `product/overlay/` (بالإضافة إلى `my_product/overlay/`) | غير موجودين في `product/overlay/` | **مفقودان من `product/overlay/` في 17.0.2.302!** (`CRITICAL #2`) | وفقاً لـ `stage95_fingerprint_overlays.py`، خدمة `OverlayManagerService` في ColorOS 17 تفحص `/product/overlay` **فقط** ولا تفحص `/my_product/overlay`! غيابهما من `product/overlay/` يعني عدم تسجيل Circle to Search (`ContextualSearchOverlay`) وإعدادات GMS الأوروبية (`GmsConfigOverlayCommonEx`). |
| `product/overlay/SystemUIFingerprintRes_*.apk` (22 ملف RRO) | **v2.2 (`stage95`):** 22 ملفاً لأنماط أيقونة وأنيميشن البصمة بتوقيع OPLUS الأصلي في `product/overlay/` | موجودة في `my_product/overlay/` فقط في الدونر | **سليم** (منسوخة بواسطة `build_1702_trees.py`) | بدون نقلها لـ `product/overlay/` تظهر صفحة أنماط البصمة في الإعدادات فارغة (`mOverlayStyles is empty`). |
| `product/overlay/Gt2ExtraSmallDisplayOverlay/Gt2ExtraSmallDisplayOverlay.apk` | **v2.2 (`stage114`):** دعم مقاس العرض Extra Small عند `480 dpi` على GT2 Pro | غير موجود في الدونر | **سليم** (منسوخ بواسطة `build_1702_trees.py`) | فقدان خيار Extra Small Display Size على شاشة GT2 Pro. |
| `product/bin/init.oplus.nandswap.sh` | **v2.2 (`KNOWN_PITFALLS.md` #4):** مضبوط لـ GT2 Pro SM8450 على `vm_swappiness=120` و`zram_increase_limit=0` مع `comp_algorithm="zstdn"` (`5.5 GiB` ZRAM) | **Donor 17.0.2.302:** يضبط `vm_swappiness=160` عاماً، و**`vm_swappiness=200`** في بلوك `# SM8450 SM7450 SM8475 SM7550` مع `zram_increase_limit=2048`! | **مكسور / راجع للدونر في 17.0.2.302!** (`HIGH #3`) | يفرض `vm_swappiness=200` شديد العدوانية على GT2 Pro SM8450 مما يسبب تبديلاً مفرطاً لـ ZRAM واستهلاك CPU/بطارية أعلى وتقطيع في الخلفية. |
| `product/framework/com.oplus.camera.unit.sdk.adapter.jar` (+ حذف `oat/arm64/*camera*`, `*ocs*`) | **v2.2 (`camera_155_7.006.123`):** مكتبة SDK المتوافقة مع كاميرا GT2 Pro SM8450 بدون ملفات `oat` قديمة | نسخة OP16 SM8975 | **سليم** (`build_1702_trees.py` ينسخ `camera_155/product/framework` ويحذف `oat/arm64/*camera*` و`*ocs*`) | استبداله بنسخة OP16 يكسر تطبيق الكاميرا (`camera_155`) وميزات العدسات. |
| `product/etc/build.prop` → حذف `ro.vulkan.layers.oem=libVkLayerColorX.so` | **v2.2 (`KNOWN_PITFALLS.md` #8):** الخاصية محذوفة لأن `libVkLayerColorX.so` خاص بـ OP16 | الدونر يفرض `ro.vulkan.layers.oem=libVkLayerColorX.so` | **سليم** (الخاصية محذوفة في `build_1702_trees.py`؛ لكن الثنائيات `.so` ما زالت متروكة في `product/lib{,64}/vulkan/` — انظر `MEDIUM #4`) | بقاؤها مفعّلة يسبب تعليق الإقلاع أو كراش رسومي على Adreno 730 (SM8450). |

---

### 1.2 الفئة 2 — `Doesn't matter / Safe Donor or Debloat`

| المسار | Stock vs Donor 17.0.2.302 | التصنيف | السبب |
|---|---|---|---|
| `product/app/` في Stock A15 (`DeviceStatisticsService`, `datastatusnotification`, `remoteSimLockAuthentication`, `remotesimlockservice`, `uimgbaservice`, `com.google.mainline.{adservices,telemetry}`) | موجودة في Stock A15 فقط؛ غير موجودة في Donor 17.0.2.302 وv2.2 | **فئة 2** | تطبيقات Android 15 قديمة تم استبدالها بـ Mainline/APEX (`gmssystem.prodvic.apex`) أو لم تعد مستخدمة في ColorOS 17. |
| `product/lib/vulkan/libVkLayerColorX.so` (`15.8 KiB`) و`product/lib64/vulkan/libVkLayerColorX.so` (`32 KiB`) | موجودة في Donor 17.0.2.302 وP1702؛ غير موجودة في Stock وv2.2 | **فئة 2** (يُفضّل حذفها — `MEDIUM #4`) | غير محمّلة بعد حذف `ro.vulkan.layers.oem` من `product/etc/build.prop`، لكنها ملفات OP16 يتيمة يُفضل حذفها. |
| `product/media/` (22 ملفاً، `0.25 MiB`) | متطابقة تقريباً في الكل | **فئة 2** | نغمات وأصوات نظام قياسية. |
| `product/etc/NOTICE.xml.gz`, `product/etc/build_flags.json` | قياسية من الدونر | **فئة 2** | بيانات وصفية لا تؤثر على التشغيل. |

---

### 1.3 الفئة 3 — `Not in Stock — Safe 100% from Donor` (مكاسب ColorOS 17.0.2.302)

| المسار | المحتوى في Donor 17.0.2.302 | التصنيف | ملاحظات مهمة |
|---|---|---|---|
| `product/apex/com.google.android.gmssystem.prodvic.apex` (`151.37 MiB`) | حزمة Mainline/GMS System APEX المحدثة لـ Android 17 (`17.0.2.302`، كانت `147.88 MiB` في v2.2) | **فئة 3** | **أساسية وآمنة 100% من الدونر.** |
| `product/app/{ModuleMetadata, uimremoteclient, uimremoteserver}` و`product/priv-app/StatementService` | تطبيقات نظام Android 17 / QTI المحدثة مع `oat` حديث | **فئة 3** | آمنة 100% من الدونر. |
| `product/framework/qti-telephony-utils-prd.jar` (+ `oat/{arm,arm64}`) و`ims-ext-common`, `qti-telephony-hidl-wrapper-prd`, `uimremote*` | مكتبات QTI Telephony لـ Android 17 (`qti-telephony-utils-prd.jar` جديد/محدث في 17.0.2.302) | **فئة 3** | آمنة 100% من الدونر (مع إبقاء `camera_155` jar فقط لـ `com.oplus.camera.unit.sdk.adapter`). |
| `product/overlay/OplusCarrierConfig.apk` وباقي الـ 30 overlay من الدونر | تحديثات ColorOS 17.0.2.302 | **فئة 3** | آمنة 100% من الدونر. |
| `product/etc/selinux/product_sepolicy.cil` و`product_sepolicy_debug.cil` و`*.sha256` | سياسة SELinux المتوافقة مع `system`/`system_ext` في Android 17.0.2.302 | **فئة 3** (مع تحذير!) | **تحذير:** يجب إبقاؤها من دونر `17.0.2.302` وعدم استبدالها بملف `v2.2` (`17.0.1`) لتجنب تعارض `domain`/`neverallow` عند ترجمة السياسة وقت الإقلاع. |
| `product/etc/vintf/manifest/vendor.qti.qvirt-service.xml` و`product/bin/{qvirtmgr, vendor.qti.qvirt-service, vendor.qti.qvirt-service_rs, init.fg.protect.sh-qcom, init.qti.display.sh, nandswap_tool}` | خدمات وواجهات VINTF القياسية في QSSI Android 17 | **فئة 3** | آمنة 100% من الدونر (باستثناء `init.oplus.nandswap.sh` الذي يتبع الفئة 1). |
| `product/etc/permissions/` (16 ملف XML) | مطابقة 100% بين v2.2 و17.0.2.302 | **فئة 3** | آمنة 100% من الدونر. |
| `product/etc/build.prop` (باقي الخصائص بعد حذف `ro.vulkan.layers.oem`) | `ro.product.build.version.sdk=37`, `ro.build.version.security_patch=2026-12-01`, `remote_provisioning.hostname=remoteprovisioning.googleapis.com`, `ro.product.locale=en-US`, خصائص الصوت `aaudio`/`offload` | **فئة 3** | نظيفة تماماً وخالية من الروابط الصينية! آمنة 100%. |

---

## القسم الثاني: المراجعة العميقة لبارتيشن #5 (`my_manifest`)

بارتيشن `my_manifest` لا يحتوي على `etc/vintf/manifest.xml` (لا في Stock ولا في Donor 17)؛ وإنما يتكون من `build.prop` (يحدد هوية الجهاز، الموديل، المصنّع، المنطقة، الإصدار، الـ fingerprint) وملفات `etc/*.map` و`etc/config/app_v2.xml` و`etc/oplus/prerom_tempres/temp_res`.

### 2.1 جدول تصنيف محتويات وخصائص `my_manifest`

| المسار / الخاصية | Stock GT2 / Port `v2.2` | Donor `17.0.2.302` | الحالة في `17.0.2.302` Port | التصنيف والسبب |
|---|---|---|---|---|
| `my_manifest/build.prop` → هوية الجهاز والبراند:<br>`ro.product.{,vendor.,odm.,bootimage.}brand=realme`<br>`ro.product.{,vendor.,odm.,bootimage.}manufacturer=realme`<br>`ro.product.{,vendor.,odm.,bootimage.}model=RMX3301`<br>`ro.product.{,vendor.,odm.,bootimage.}name=RMX3301`<br>`ro.build.product=RMX3301`<br>`ro.product.{,vendor.,odm.,bootimage.}device=RED8ACL1`<br>`ro.product.first_api_level=31`<br>`ro.oplus.image.my_product.type=216AC`<br>`ro.{,vendor.}oplus.market.{,en}name=Realme GT2 pro`<br>`ro.oplus.image.my_region.type=EUEX_all`<br>`ro.build.oplus_ext_partitions=...` | هوية Realme GT2 Pro (`RMX3301` / `RED8ACL1` / `216AC` / `EUEX_all`) | OnePlus `PYB110` / `OP64E1L1` / `25825` / `CN_all` / `first_api_level=36` | **سليم** (مطبّق في `build_1702_trees.py`) | **فئة 1 (`MUST GT2 Overlay`).** تغييرها إلى OP16 يكسر تعريف الجهاز، وتوافق `vendor`/`odm` (`first_api_level=31`)، وتطابق `my_product.type=216AC` و`my_region.type=EUEX_all`. |
| `ro.build.display.id`, `ro.build.display.id.show`, `ro.build.version.oplusrom.display` | **v2.2:** `RMX3301_17.0.1.201(Dev_Eslam)` / `17.0.1 \| Dev_Eslam` | `PYB110_17.0.2.302(CN01)` / `17.0.2` | **سليم** (`RMX3301_17.0.2.302(Dev_Eslam)` / `17.0.2 \| Dev_Eslam`) | **فئة 1 (`MUST GT2 Overlay`).** |
| `ro.build.display.ota` و`ro.build.version.ota` و`ro.build.display.full_id` | **v2.2:** `ro.build.display.ota=RMX3301_17.0.1.201_Dev_Eslam` (بينما `version.ota` و`display.full_id` بقيا `PYB110`) | `ro.build.display.ota=PYB110_11_A.49`<br>`ro.build.version.ota=PYB110_11.A.49_0490_202612141916`<br>`ro.build.display.full_id=PYB110domestic_11_17.0.2.302(CN01)_...` | **انحدار في 17.0.2.302!** (`HIGH #4`) — `build_1702_trees.py` عدّلها في `my_product/build.prop` فقط ونسي `my_manifest/build.prop`! | **فئة 1 (`MUST GT2 Overlay`).** يسبب تضارباً بين `my_product` و`my_manifest` وقد يُظهر `PYB110_11_A.49` في About Phone / التشخيص / OTA card. |
| `ro.build.fingerprint`, `ro.odm.build.fingerprint`, `ro.vendor.build.fingerprint`, `ro.bootimage.build.fingerprint`, `ro.build.version.security_patch` | **v2.2:** `OnePlus/PYB110/OP64E1L1:17/CP2A.260605.016/...` (`2026-11-01`) | `OnePlus/PYB110/OP64E1L1:17/CP2A.260605.016/C.1661d8e_10db682_111fa62:user/release-keys` (`2026-12-01`) | **متوافق مع v2.2** (`2026-12-01`) | **فئة 3 (مقصود من الدونر).** إبقاء fingerprint أندرويد 17 من الدونر يمنع تضارب إصدار API 37 بين `system`/`product` و`my_manifest`. |
| `ro.oplus.image.my_stock.type=domestic_OnePlus`, `ro.oplus.image.my_preload.type=domestic_25825_OnePlus_CN_ALLNET`, `ro.oplus.image.my_aimodel.type=domestic_QCOM_SM8975`, `ro.oplus.my_manifest.uuid` | نفس القيم موجودة في v2.2 و17.0.2.302 | قيم دونر OP16 | موجودة في 17.0.2.302 (`LOW #5`) | **فئة 2.** خصائص وصفية/تشخيصية فقط؛ لا تكسر التشغيل، وإن كان يفضل عدم الاعتماد عليها في أي منطق إقليمي. |
| `ro.product.ab_ota_partitions` و`ro.vendor.build.ab_ota_partitions` | في Stock: بارتيشنات GT2 SM8450؛ في v2.2 و17.0.2.302: بارتيشنات OP16 SM8975 (`pvmfw`, `qtvm_dtbo`, `secretkeeper`, `system_dlkm`, `vm-bootsys`...) | قائمة OP16 SM8975 | قائمة OP16 SM8975 | **فئة 2.** غير مستخدمة لأن OTA الرسمي معطّل عبر `OplusOtaStub`. |
| `my_manifest/etc/*.map` (14 ملف خرائط) + `etc/oplus/prerom_tempres/temp_res` (`335 KiB`) + `etc/data_embedded_file.csv` (`70 B`) | خرائط ملفات للتحقق من OTA الرسمي + سطر `/data/preload_img/my_aimodel.img` | نسخة OP16 17.0.2.302 | نسخة OP16 17.0.2.302 | **فئة 2.** تُستخدم فقط في تحديثات OTA التفاضلية الرسمية (معطّلة في البورت). لا ضرر منها. |
| `my_manifest/etc/config/app_v2.xml` | Stock يعطّل `com.heytap.market` ويفعّل `com.oplus.accesscard`؛ Donor/v2.2/1702 ملف فارغ `<app></app>` (`52 B`) | فارغ `<app></app>` | فارغ `<app></app>` | **فئة 2.** الفارغ أنظف وأسلم. |

---

## القسم الثالث: قائمة الأخطاء والانحدارات المخفية المكتشفة في `17.0.2.302` (`product` و`my_manifest`)

| # | الخطورة | البارتيشن والمسار | المشكلة المكتشفة والأثر الفعلي | الإصلاح المطلوب في `build_1702_trees.py` |
|---|---|---|---|---|
| **1** | **CRITICAL** | `product/overlay/Gt2FpFrameworkOverlay/Gt2FpFrameworkOverlay.apk` | **مفقود بالكامل** من `op16_1702_port/tree/product/overlay/` (وغير موجود حتى في `my_product/overlay/`). هذا الـ RRO (`priority=900`, target `android`) يضبط الحد الأدنى للسطوع `8/8191` وإعدادات إطار البصمة الخاصة بلوحة GT2 Pro (`samsung1024`). | نسخ `v2/30_tree/product/overlay/Gt2FpFrameworkOverlay` إلى `NEW/product/overlay/Gt2FpFrameworkOverlay` داخل `step_product()`. |
| **2** | **CRITICAL** | `product/overlay/ContextualSearchOverlay` و`product/overlay/GmsConfigOverlayCommonEx` | `build_1702_trees.py` نسخهما إلى `my_product/overlay/` فقط وتجاهل `product/overlay/`! ولأن `OverlayManagerService` في ColorOS 17 يفحص `/product/overlay` **فقط** ولا يفحص `/my_product/overlay` (كما أثبت `stage95_fingerprint_overlays.py`)، فلن يتم تسجيل Circle to Search (`ContextualSearchOverlay`) ولا `GmsConfigOverlayCommonEx`! | نسخ `ContextualSearchOverlay` و`GmsConfigOverlayCommonEx` من `v2/30_tree/product/overlay/` إلى `NEW/product/overlay/` داخل `step_product()`. |
| **3** | **HIGH** | `product/bin/init.oplus.nandswap.sh` | راجع لنسخة دونر OP16 17.0.2.302 التي تفرض `vm_swappiness=160` عاماً و**`vm_swappiness=200`** في بلوك `SM8450` مع `zram_increase_limit=2048`، بدلاً من نسخة `v2.2` المضبوطة لـ GT2 Pro (`vm_swappiness=120`, `zram_increase_limit=0`). | نسخ `v2/30_tree/product/bin/init.oplus.nandswap.sh` إلى `NEW/product/bin/init.oplus.nandswap.sh` داخل `step_product()`. |
| **4** | **HIGH** | `my_manifest/build.prop` → `ro.build.display.ota` (و`ro.build.version.ota`) | نسي `step_my_manifest()` تحديث `ro.build.display.ota` (فبقيت `PYB110_11_A.49` رغم أنها كانت `RMX3301_17.0.1.201_Dev_Eslam` في `v2.2` ورغم تحديثها في `my_product/build.prop` إلى `RMX3301_17.0.2.302_Dev_Eslam`). | إضافة `"ro.build.display.ota": "RMX3301_17.0.2.302_Dev_Eslam"` (واختيارياً `"ro.build.version.ota": "RMX3301_17.0.2.302_Dev_Eslam"`) في `step_my_manifest()`. |
| **5** | **MEDIUM** | `product/lib/vulkan/libVkLayerColorX.so` و`product/lib64/vulkan/libVkLayerColorX.so` | ثنائيات Vulkan layer الخاصة بـ OP16 ما زالت موجودة في `product/lib{,64}/vulkan/` رغم حذف الخاصية `ro.vulkan.layers.oem=libVkLayerColorX.so` من `product/etc/build.prop`. | حذف `NEW/product/lib/vulkan/libVkLayerColorX.so` و`NEW/product/lib64/vulkan/libVkLayerColorX.so` (أو مجلدي `vulkan` إن أفرغا) داخل `step_product()`. |
| **6** | **LOW / INFO** | `my_manifest/build.prop` (خصائص `PYB110` / `domestic_OnePlus` / `SM8975` / `ab_ota_partitions` / `uuid`) و`my_manifest/etc/*.map` | بقايا وصفية من الدونر (مطابقة لـ `v2.2`). لا تؤثر على الإقلاع أو الاستخدام اليومي، بينما يجب إبقاء `ro.*.build.fingerprint` و`product/etc/selinux/product_sepolicy.cil` من دونر `17.0.2.302` للحفاظ على توافق Android 17 API 37 وSELinux. | لا يلزم تعديل `fingerprint` ولا `product_sepolicy.cil`؛ التعديل المطلوب فقط هو #1–#5 أعلاه. |
