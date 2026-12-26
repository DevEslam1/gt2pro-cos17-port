# تدقيق شامل لبارتيشنات المجموعة #1 (Stubs/Light) وبارتيشن `my_region` — Realme GT 2 Pro (`RMX3301`) ColorOS 17 Port

هذا التقرير يوثّق مقارنة عميقة ملفاً بملف وخاصيةً بخاصية بين **4 مصادر فعلية على القرص** لبارتيشنات المجموعة #1 (`my_carrier`, `my_bigball`, `my_engineering`, `my_heytap`, `my_preload`, `my_company`) وبارتيشن #2 (`my_region`):

1. **Stock GT2 Pro (`RMX3301` EUEX):** `/run/media/eslam/linux/rom/work/unpacked/gt2/`
2. **Donor 17.0.2.302 Raw (`PYB110` CN01):** `/run/media/eslam/Data/op16_1702_images/*.img`
3. **Working v2.2 Port (`17.0.1.201`):** `/run/media/eslam/linux/rom/v2/30_tree/` و`/run/media/eslam/linux/rom/v2/40_out/images/`
4. **Current 17.0.2.302 Port (`v2.3`):** `/run/media/eslam/Data/op16_1702_port/tree/` و`build_1702_trees.py` و`package_1702.py`

---

## ملخص تنفيذي (Executive Summary)

### نظام التصنيف المعتمد في التقرير
- **الفئة 1 (`MUST Stock / GT2 Overlay`):** يجب أخذه من الستوك أو من طبقة تخصيص GT2 Pro (مثل `stage50`/`stage88`/`stage118`/`stage123`/`stage126`/`stage127`). استبداله بالدونر يكسر وظيفة حقيقية (VoLTE/VoWiFi/5G مصر، إشعارات Doze/GMS، فحص الإنترنت/Wi-Fi، أو يفعّل تجميد الخلفية HANS).
- **الفئة 2 (`Safe Donor / Empty Stub`):** لا يؤثر استبداله أو بقاؤه فارغاً (`stub`)؛ يُترك من الدونر الخام أو كـ EROFS فارغ (4 KiB) لتوفير مساحة `super`.
- **الفئة 3 (`Donor-Only — Safe 100%`):** غير موجود في ستوك GT2 Pro، وآمن أخذه من الدونر بكامل قدراته، مع الإشارة لأي بقايا CN أو ملاحظات يجب الانتباه لها.

### نظرة عامة على البارتيشنات السبعة

| البارتيشن | في Stock GT2 Pro | في Donor 17.0.2.302 | في Port v2.2 | في Port 17.0.2.302 | التصنيف العام | الحالة في 17.0.2.302 |
|---|---|---|---|---|---|---|
| **`my_carrier`** | غير موجود (مُدمج/فارغ) | `335,872 B` (16 عنصر، `ALLNET_all`) | Repacked (`8,192 B` من الدونر) | Repacked من Donor 17.0.2.302 | **فئة 3** (آمن 100% من الدونر) | سليم — لا مشاكل |
| **`my_bigball`** | ضخم (107 عنصر: GMS/Google/Facebook/RSA3 EUEX) | `335,872 B` (`type=empty` stub) | Raw Donor (`335,872 B`) | Raw Donor (`335,872 B` مطابق لـ v2.2) | **فئة 2** (آمن كـ empty stub من الدونر) | سليم — GMS منقول لـ `my_product` |
| **`my_engineering`** | غير موجود في unpacked | `335,872 B` (28 عنصر: certs + `key.config` + `oplus.feature.android.xml`) | Raw Donor (`335,872 B`) | Raw Donor (`335,872 B`، فرق تاريخ `build.prop` فقط) | **فئة 3** (آمن 100% من الدونر) | سليم — لا مشاكل |
| **`my_heytap`** | غير موجود في unpacked | `335,872 B` (`type=empty` stub) | Raw Donor (`335,872 B`) | Raw Donor (`335,872 B` مطابق لـ v2.2) | **فئة 2** (آمن كـ empty stub من الدونر) | سليم — لا مشاكل |
| **`my_preload`** | غير موجود في unpacked | غير موجود في صور الدونر | Empty EROFS Stub (`4,096 B`) | يعيد استخدام Stub من v2.2 (`4,096 B`) | **فئة 2** (Empty Stub إلزامي لجدول `super`) | سليم — لا مشاكل |
| **`my_company`** | غير موجود في unpacked | غير موجود في صور الدونر | Empty EROFS Stub (`4,096 B`) | يعيد استخدام Stub من v2.2 (`4,096 B`) | **فئة 2** (Empty Stub إلزامي لجدول `super`) | سليم — لا مشاكل |
| **`my_region`** | EUEX كامل (`900` ملف `global` + `45` في `etc` + `2` priv-app) | CN01 كامل (`767` ملف `global` + `41` في `etc` + `8.15 MiB` AI CN) | هجين EUEX نظيف + `stage123` مصر + `stage118/126/127` | **به 6 انحدارات/أخطاء مخفية!** | **مختلط (فئة 1 + 2 + 3)** | **يحتاج إصلاحاً في `build_1702_trees.py`** |

---

## القسم الأول: مراجعة المجموعة #1 (`my_carrier`, `my_bigball`, `my_engineering`, `my_heytap`, `my_preload`, `my_company`)

### 1.1 `my_carrier`
- **المقارنة:** غير موجود كبارتيشن منفصل في `work/unpacked/gt2/`. في دونر `17.0.2.302` (`op16_1702_images/my_carrier.img` بحجم `335,872 B`) يحتوي على 16 عنصراً خفيفاً (`build.prop` + 4 ملفات XML + مجلدات فارغة)، ومطابق بالكامل لما في `v2/30_tree/my_carrier` عدا تحديث التاريخ والنسخة في `build.prop` (`17.0.0371.20261117...` بدلاً من `20261020...`).
- **التفصيل والتصنيف:**

| المسار / الخاصية | المحتوى في Donor 17.0.2.302 | التصنيف | السبب والتأثير |
|---|---|---|---|
| `my_carrier/build.prop` | `ro.oplus.image.my_carrier.type=ALLNET_all`, `ro.oplus.pipeline.carrier=ALLNET`, `ro.oplus.image.my_carrier.version_name=X00CNQW00` | **فئة 3** | بروفايل مفتوح لكل الشبكات (`ALLNET`). لا يقيد أي شريحة ولا يتعارض مع `EUEX`. |
| `my_carrier/etc/permissions/com.oplus.android-features.xml` & `com.oppo.allnet_config.xml` | `<feature name="oplus.all.client"/>` | **فئة 3** | يعرّف الجهاز كنسخة مفتوحة الشبكات (`all.client`). آمن 100%. |
| `my_carrier/etc/extension/com.oplus.app-features.xml` | `com.android.systemui.keyguard_show_pinpukremains`, `com.oplus.cota.query_enterprise=true` | **فئة 3** | يعرض المحاولات المتبقية لـ PIN/PUK على شاشة القفل. آمن 100%. |
| `my_carrier/etc/extension/feature_oplus.software.android.add_persistent_app.xml` | `athena.kill.general.whitelist.carrier` → `com.mobiletools.systemhelper` | **فئة 2** | استثناء قتل للعملية المذكورة (غير موجودة أصلاً أو خاملة). غير مؤثر. |
| `app/`, `priv-app/`, `lib/`, `lib64/`, `overlay/`, `applist/applist.txt` | مجلدات فارغة + `applist.txt` (`0 B`) | **فئة 2** | فارغة؛ إعادة التعبئة عبر `mkfs.erofs` تضغط البارتيشن لـ `8,192 B` فقط. |

> **الخلاصة لـ `my_carrier`:** آمن 100% من الدونر بدون أي تعديل.

---

### 1.2 `my_bigball`
- **المقارنة:**
  - **في Stock GT2 Pro (`EUEX`):** بارتيشن كبير (107 عنصر) يحمل تطبيقات Google وFacebook المسبقة (`Photos`, `LatinImeGoogle`, `GoogleContacts`, `GoogleWallet`, `Keep`, `GoogleAssistantShell`, `GoogleDialer`, `Messages`, `AndroidSystemIntelligence_Infrastructure`, `PrivateComputeServices`, `SearchSelector`, `PlayAutoInstallConfig`, `Facebook-*`, `del-app-pre/*`) وملفات `etc/region/build.prop` (معرفات RSA3/RLZ/PartnerID و`ro.vendor.oplus.regionmark=EUEX`) و`etc/sysconfig/*` و`etc/permissions/com.oplus.android.feature.PAI.xml`.
  - **في Donor 17.0.2.302 (`op16_1702_images/my_bigball.img`):** صورة `stub` فارغة بحجم `335,872 B` (مطابقة SHA-256 تماماً لـ `v2/10_donor/images/my_bigball.img`: `d5fc02100b52`) تحتوي فقط على مجلدات فارغة و`build.prop`:
    ```properties
    ro.oplus.image.my_bigball.type=empty
    ro.oplus.image.my_bigball.version=version_stub.e34e76d3
    ```
- **التفصيل والتصنيف:**

| المسار / المكون | الحالة في البورت | التصنيف | السبب |
|---|---|---|---|
| كامل `my_bigball.img` (من Donor `type=empty`) | يُفلّش مباشرة من `op16_1702_images/my_bigball.img` (`335,872 B`) | **فئة 2** | **آمن تماماً كـ empty stub.** في بورت ColorOS 17، حزمة GMS الأساسية (`GmsCore`, `Phonesky`, `GoogleOneTimeInitializer`, `GooglePartnerSetup`, `LatinImeGoogle`, `WebViewGoogle64`, `TrichromeLibrary64`) وملفات `google_experience.xml` و`GmsConfigOverlayCommonEx` موجودة بالفعل داخل `my_product/` ومُختبرة على الجهاز. |
| تطبيقات Stock `my_bigball/{app,priv-app,del-app-pre}` (Facebook, Drive, Meet, GoogleDialer, Messages...) | محذوفة / غير منقولة | **فئة 2** | تطبيقات bloatware أو تطبيقات A15 قديمة تُحمّل من Play Store بنسخ أحدث، واستعادتها ستستنزف مساحة `super` (>700 MiB) وتتعارض مع `Contacts`/`InCallUI` الخاصة بـ ColorOS 17. |
| `Stock my_bigball/etc/region/build.prop` | غير منقول | **فئة 2** | يحتوي `persist.sys.timezone=America/New_York` و`persist.sys.oplus.region=US` ومعرفات تسويقية (AppsFlyer/Adjust/Facebook partnerid). عدم نقله أفضل لتجنب فرض المنطقة الزمنية US. |

> **الخلاصة لـ `my_bigball`:** يُبقى `my_bigball.img` الخام من الدونر (`empty stub`) — آمن 100% ويوفر مئات الميجابايت من `super`.

---

### 1.3 `my_engineering`
- **المقارنة:** غير موجود في `work/unpacked/gt2/`. في Donor 17.0.2.302 (`op16_1702_images/my_engineering.img`, `335,872 B`, SHA `e82920913213`) يختلف عن دونر 17.0.1.201 (`ecc7d08c7f8e`) فقط في تاريخ `build.prop` وخيارات `mkfs`.
- **التفصيل والتصنيف:**

| المسار / الخاصية | المحتوى في Donor 17.0.2.302 | التصنيف | السبب والتأثير |
|---|---|---|---|
| `my_engineering/build.prop` | `ro.oplus.image.my_engineering.type=release`, `persist.vendor.oplus.radio.rpcreleasever=PKG_V1.9_AMT_...` | **فئة 3** | يضبط وضع الإنتاج `release` (وليس `factory`/`eng`). آمن 100%. |
| `my_engineering/etc/permissions/oplus.feature.android.xml` | `oplus.software.notification.show_toast`, `oplus.software.logkit.hide_desktop_icon` | **فئة 3** | يخفي أيقونة Logkit من اللانشر ويدعم إشعارات Toast. آمن 100%. |
| `my_engineering/etc/security/{opex,opex_256,otacerts,specialcerts,specialcerts_256}.zip` & `etc/key.config` | شهادات OPLUS/OPEX الرسمية الخاصة بإصدار ColorOS 17 | **فئة 3** | مطلوبة لتوافق التحقق الداخلي لخدمات OPLUS في فريمورك ColorOS 17. آمنة 100%. |
| `my_engineering/etc/sysconfig/my_engineering_common_sysconfig.xml` | `<hidden-api-whitelisted-app package="com.mobiletools.systemhelper"/>` | **فئة 2** | Whitelist لتطبيق اختبار خامل؛ لا ضرر منه. |
| `etc/permissions/my_engineering_common_*.xml` وباقي المجلدات | ملفات XML فارغة ومجلدات فارغة | **فئة 2** | هيكلية فارغة. |

> **الخلاصة لـ `my_engineering`:** يُؤخذ الخام من دونر `17.0.2.302` (`op16_1702_images/my_engineering.img`) كما هو — آمن 100%.

---

### 1.4 `my_heytap`
- **المقارنة:** غير موجود في `work/unpacked/gt2/`. في Donor 17.0.2.302 (`op16_1702_images/my_heytap.img`, `335,872 B`, SHA `083e1ebbbdb9`) مطابق بايت-ببايت لدونر 17.0.1.201، وهو عبارة عن `stub` فارغ:
  ```properties
  ro.oplus.image.my_heytap.type=empty
  ro.oplus.image.my_heytap.version=version_stub.b1a8772d
  ```
- **التصنيف:** **فئة 2 (Safe Donor Empty Stub)**. آمن 100% كما هو بدون تعديل.

---

### 1.5 `my_preload` و `my_company`
- **المقارنة:** غير موجودين في `work/unpacked/gt2/` ولا في صور دونر `op16_1702_images/`، لكنهما مُدرجان في `ro.build.oplus_ext_partitions` وفي `LOGICAL_PARTS` داخل `stage90_package.py` و`package_1702.py` ومربوطان بـ UUIDs ثابتة:
  - `my_preload`: `90d7d636-20aa-4ac1-890c-8201f5370a4b` (`4,096 B` EROFS فارغ)
  - `my_company`: `ed4dbf46-34b7-4f39-8874-9c3fe9aeda1f` (`4,096 B` EROFS فارغ)
- **التصنيف:** **فئة 2 (Empty Stub إلزامي)**.
  - **ملاحظة مهمة:** يجب استمرار وجود الصورتين الفارغتين (`4 KiB` لكل واحدة) لأن `fstab` و`my_manifest/build.prop` (`ro.build.oplus_ext_partitions`) يتوقعان mount point لهما داخل `super` أثناء الإقلاع المبكر. `package_1702.py` يعيد استخدامهما بنجاح من `v2/40_out/images/`.

---

## القسم الثاني: المراجعة العميقة لبارتيشن `my_region` (Partition #2)

بارتيشن `my_region` هو **أكثر بارتيشن حساس إقليمياً وشبكياً** في ColorOS 17: يتحكم في هوية المنطقة (`EUEX` مقابل `CN`)، بروفايلات شبكات الاتصال وVoLTE/VoWiFi/5G SA/VoNR (خصوصاً شبكات مصر)، قائمة استثناءات Doze للبطارية (`sys_deviceidle_whitelist.xml`)، خوادم فحص الإنترنت والواي فاي، استراتيجية تجميد الخلفية (`HANS` / `startup_strategy_restrict`)، وفخاخ الفريمورك الحرجة.

### 2.1 جدول التصنيف الشامل لمحتويات `my_region`

#### أ. الفئة 1 — `MUST Stock / GT2 Overlay` (استبدالها بالدونر يكسر وظائف حقيقية)

| المسار / الخاصية | Stock GT2 (`EUEX`) / Port `v2.2` | Donor `17.0.2.302` (`CN01`) | الحالة في `17.0.2.302` Port | ماذا ينكسر إذا أُخذ من الدونر؟ |
|---|---|---|---|---|
| `my_region/build.prop` (خصائص المنطقة والخوادم) | `ro.oplus.image.my_region.type=EUEX_all`<br>`ro.oplus.pipeline.region=EUEX`<br>`ro.vendor.oplus.regionmark=EUEX`<br>`ro.vendor.oplus.radio.sar_regionmark=EUEX`<br>`ro.oplus.radio.user_nr_mode_by_sub=1`<br>`ro.vendor.oplus.nwopt=true`<br>`ro.vendor.oplus.radio.always_send_plmn_name=true`<br>`ro.oplus.server_url_1/2=https://fourier-newds0{1,2}-eu.allawnos.com/...`<br>مع حذف `cn_nvbk`, `cn_ims_register`, `cn_use_3gpp2`, `ro.oplus.ltw.domestic`, `persist.sys.ocloud.newurl`, `remote_provisioning.hostname` | `CN_all` / `CN` + `cn_nvbk=TRUE` + `cn_ims_register=true` + `cn_use_3gpp2=true` + `allawntech.com` | **سليم** (مطبّق في `build_1702_trees.py`) | تحويل الجهاز لهوية CN يفعّل تسجيل IMS الصيني (`cn_ims_register`) و`3gpp2` و`cn_nvbk` (يكسر توافق مودم GT2 EUEX) ويوجه المزامنة والوقت لخوادم الصين. |
| `my_region/global/etc/extension/{1308_Orange-EG, 1551_Vodafone-EG, 1257_Etisalat, 1258_WE}/carrierReady/{oplus_carrier_config.xml, com.oplus.app-features.xml}` | **v2.2 (`stage123`):** بروفايلات كاملة لـ VoLTE + VoWiFi + 5G SA + VoNR + HD Voice + Google SUPL للشبكات الأربع (`60201`–`60204`) | Orange-EG وWE **غير موجودين**؛ Vodafone-EG فيه `volte_visible=0` وبدون `app-features.xml`؛ Etisalat بدون 5G SA/VoNR/VoLTE flags | **مكسور / مفقود في 17.0.2.302!** (`CRITICAL #1`) | **يختفي مفتاح VoLTE على Vodafone EG (`volte_visible=0`)**، وتختفي إعدادات 5G SA / VoNR / VoWiFi Control Center / HD+ على Orange EG وWE وEtisalat وVodafone. |
| `my_region/etc/oplus_carrier_config.xml` | **v2.2 (`stage123`):** يحتوي بلوكات `EG-Orange` (`60201`), `EG-Vodafone` (`60202`), `EG-Etisalat` (`60203`), `EG-WE` (`60204`) مع `gps.supl_host=supl.google.com` وVoLTE/VoWiFi/5G | الدونر الخام (`17,004 B`) **بدون أي بلوك لمصر (`602xx`)** | **مكسور / مفقود في 17.0.2.302!** (`CRITICAL #1`) | يفقد المشغّلون المصريون إعدادات الـ fallback الرئيسية للـ GPS SUPL وVoLTE/VoWiFi/5G في `oplus_carrier_config.xml`. |
| `my_region/etc/battery/sys_deviceidle_whitelist.xml` | **Stock/v2.2 (`6,665 B`, 195 سطر):** قائمة Doze whitelist لـ EUEX (تضم `com.android.vending`, `com.google.android.googlequicksearchbox`, `com.google.android.onetimeinitializer`, `com.google.android.configupdater`, `com.android.providers.telephony`, `com.coloros.alarmclock`, إلخ) | **Donor CN (`1,739 B`, 52 سطر):** تضم فقط تطبيقات صينية (`com.tencent.mm`, `com.tencent.mobileqq`, `meituan`, `didi`, `pinduoduo`, `baidu.map.location`, `amap`) ولا تضم أي تطبيق Google/EUEX! | **مكسور في 17.0.2.302!** (`CRITICAL #2`) | تأخر إشعارات التطبيقات العالمية وخدمات Google/Play Store وتقطع المزامنة في وضع Doze لأنها غير مدرجة في whitelist النظام. |
| `my_region/etc/cellular_network_config.xml` | **Stock/v2.2 (`967 B`):** خوادم `conn-service-eu-01..08.allawnos.com/generate204` | **Donor CN (`1,604 B`):** `google.cn`, `sina.com.cn`, `alidns.com`, `dnspod.cn`, `conn-service-cn-07/08.allawntech.com`, `DEFAULT_DNS_SERVER=114.114.114.114`, `xiaohongshu`, `NO_MONEY_URL=189.cn/10086.cn` | **مكسور في 17.0.2.302!** (`HIGH #3`) | فشل/بطء فحص الاتصال بالبيانات (Captive Portal / No Internet false warning) وتوجيه استعلامات DNS الافتراضية لخادم صيني `114.114.114.114`. |
| `my_region/etc/wifi_network_config.xml` | **Stock/v2.2 (`687 B`):** `conn-service-eu-04/05/07/08.allawnos.com` | **Donor CN (`1,031 B`):** `m.baidu.com`, `sina.cn`, `m.toutiao.com`, `conn-service-cn-04/05/07/08.allawntech.com`, `360.cn`, `114.114.114.114`, `180.76.76.76,223.5.5.5`, `miwifi.com` | **مكسور في 17.0.2.302!** (`HIGH #3`) | بطء/أخطاء Wi-Fi Assistant واختبار جودة الشبكة (Dual-Channel / Auto-switch) وتوجيه فحص HTTPS إلى Baidu/Sina/Toutiao. |
| `my_region/etc/extension/oplus_carrier_config.xml` | **v2.2 (`stage88`):** ملف فارغ `<carrier_config></carrier_config>` (`35 B`) | **Donor CN (`598 B`):** يفرض `gps.supl_host=supl.bd-caict.com` (سيرفر GPS صيني) و`ortc-signal-cn.heytapmobi.com` | **سليم** (منسوخ من `v2.2/my_region/etc/extension`) | استبداله بالدونر يبطئ تثبيت A-GPS خارج الصين بسبب `supl.bd-caict.com`. |
| `my_region/etc/extension/com.oplus.oplus-feature.xml` | **v2.2 (`stage118` + `stage126`):** 54 ميزة؛ حذف `hans_restriction`, `hans_restriction_exp`, `startup_strategy_restrict`, `connectivity.region_CN`, `bt.help.region_CN`, `inputmethod.cn`, `speech_assist_for_breeno`, `pms_gp_verification_disabled`, `radio.data_stall_google_disable`, `radio.cmcc_dm`؛ وإضافة `smart5g`, `smart5g_exp_cfg`, `dual_sims_smart5g_enabled` | **Donor CN:** 63 ميزة تشمل `hans_restriction`, `startup_strategy_restrict`, `pms_gp_verification_disabled`, `data_stall_google_disable`, `connectivity.region_CN`, إلخ | **سليم** (منسوخ من `v2.2/my_region/etc/extension`) | استبداله بالدونر **يعيد تجميد التطبيقات والموسيقى فور قفل الشاشة** (`HANS` + `startup_strategy_restrict`) ويعطّل فحص data stall لجوجل وSmart 5G العالمي. |
| `my_region/etc/extension/com.oplus.app-features.xml` | **v2.2 (`stage50` + `stage118` + `stage127`):** 102 مفتاح (تحديث `REGION_NAME=EUEX` وروابط `lockassistant` / `heysynergy` / `padconnect` الأوروبية، حذف 24+ مفتاح CN منها `CN_VERSION`, `cn_signal_ui`, `aod_not_exp_theme`, Alipay/WeChatPay، مع **الحفاظ التام على فخاخ الفريمورك المحمية**) | **Donor CN:** 161 مفتاح (كلها روابط `allawntech`/`heytapmobi` + `google_assistant_supported=false` + `CN_VERSION` + `cn_signal_ui` + `aod_not_exp_theme`) | **سليم أساسياً** (منسوخ من v2.2؛ لكنه يحمل بقايا CN غير محمية موثّقة في `LOW #7`) | استبداله بالدونر يعطّل Google Assistant، ويعيد أيقونة الشبكة الصينية، ويعطّل ثيمات AOD العالمية، ويوجه LockAssistant لخوادم الصين. |
| `my_region/etc/engineermode/config.json` | **Stock/v2.2 (`124 B`):** `login-decrypt-eu.allawnos.com`, `"engineer.region": "eu"` | **Donor CN (`126 B`):** `login-decrypt-cn.allawntech.com`, `"engineer.region": "cn"` | **مكسور في 17.0.2.302!** (`MEDIUM #4`) | فشل مصادقة وضع المهندس (`*#899#` / Secrecy decrypt) خارج الصين. |
| `my_region/R/etc/extension/com.oplus.app-features.xml` | **Stock/v2.2:** `com.oplus.gallery3d.aihd_url` → `https://realme-ai-nl.allawntech.com/` (سيرفر هولندا/أوروبا) | **Donor CN:** `https://realme-ai-cn.allawntech.com/` (سيرفر الصين) | **مكسور في 17.0.2.302!** (`MEDIUM #5`) | ميزة تحسين الصور بالذكاء الاصطناعي في المعرض (AI HD / Gallery3D) تتصل بسيرفر الصين بدلاً من سيرفر أوروبا. |
| `my_region/etc/extension/default_app_list.xml` | **v2.2 (`2,092 B`):** قائمة التطبيقات الافتراضية النظيفة | **Donor CN (`2,771 B`):** تتضمن تطبيقات CN محذوفة من البورت | **سليم** (منسوخ من `v2.2/my_region/etc/extension`) | إشارات لتطبيقات CN غير مثبتة كـ default apps. |
| `my_region/etc/extension/<EU_carriers>/` (مثل `1046_Orange-FR`, `1401_Telekom-DE`, `1027_Bouygues`, `1367_EE`, `1408_Cosmote`, `disallow/com.oplus.simswitch-app-features.xml`) | **Stock/v2.2:** 22 ملفاً لمشغّلي أوروبا وكندا وملف `simswitch` | غير موجودة في Donor CN | **سليم** (منسوخة من `v2.2/my_region/etc/extension`) | فقدان تخصيصات شبكات أوروبا وتبديل الشرائح. |

---

#### ب. الفئة 2 — `Doesn't matter / Safe Donor or Omit` (لا يؤثر أخذها من الدونر أو حذفها)

| المسار | Stock vs Donor | التصنيف | السبب |
|---|---|---|---|
| `my_region/priv-app/ImsServiceEntitlement` (`6.9 MiB`) و`NOTIFICATION` (`5.2 MiB`) | موجودة في Stock A15 فقط؛ غير موجودة في Donor 17 وv2.2 | **فئة 2** | غير مطلوبة على ColorOS 17 وتستهلك `12 MiB`؛ عدم وجودها مُختبر ومستقر في v2.2. |
| `my_region/etc/permissions/privapp-permissions-ImsServiceEntitlement.xml` و`default-grant-permissions-com.cota.notification.xml` و`sim_reboot_dialog.xml` و`com.oplus.android-features.xml` | في Stock فقط (و`ImsServiceEntitlement.xml` بقي في v2.2 كملف يتيم بدون APK) | **فئة 2** | عدم وجود APK يجعل ملف الصلاحيات غير مستخدم. |
| `my_region/etc/extension/{1001_CMCC, 1001S1DT_CMCC, 1002_CU, 1003_CT, 1004_CBN, 1006_CMHK, 1007_CMHKairport, 1166_CSL, 1167_SmarTone-HK}` | في Donor + v2.2 + 17.0.2.302 | **فئة 2** | لا تتفعل إلا عند تركيب شريحة صينية أو هونج كونج (`MCC 460/454`). خاملة تماماً خارج الصين. |
| `my_region/etc/extension/default_wallet_configuration.xml` و`sys_minigame_config.json` و`{O,P}/etc/extension/sys_minigame_config.json` | في Donor + v2.2 + 17.0.2.302 | **فئة 2** | إعدادات محفظة FinShell وMiniGame (غير مثبتين في البورت). لا ضرر منها. |
| `my_region/etc/config/app_v2.xml` | Stock يعطّل `fmradio`/`mms`/`dfs` ويفعّل `taboola`؛ Donor/v2.2/1702 يعطّل `FinShellPay`/`appbooster`/`ses.entitlement.o2` | **فئة 2** | نسخة الدونر أنظف (لا تفعّل `com.taboola.scoop` الإعلاني ولا تعطّل `com.android.mms`). |
| `my_region/etc/aisubsystem/` (`8.15 MiB`: `plugin-full_search_llm_cn-*.apk` و`plugin-cloud_livephoto_matting-*-domestic-*.apk`) | في Donor + v2.2 + 17.0.2.302 | **فئة 2** (مرشح للتنظيف لتوفير 8 MiB) | بلوجينز ذكاء اصطناعي CN (`full_search_llm_cn`, `livephoto_matting domestic`). لا تسبب كراشات حالياً في v2.2، لكنها تشغل ~8.15 MiB في `my_region`. |
| `my_region/etc/NOTICE.xml.gz`, `applist/applist.txt`, `app/`, `priv-app/`, `lib/`, `lib64/`, `overlay/` | فارغة/قياسية | **فئة 2** | لا تأثير. |

---

#### ج. الفئة 3 — `Not in Stock — Safe 100% from Donor` (مكاسب ومزايا ColorOS 17.0.2.302 الآمنة)

| المسار / الخاصية | المحتوى والميزة | التصنيف | ملاحظات |
|---|---|---|---|
| `my_region/build.prop` (خصائص ColorOS 17 الجديدة) | `ro.vendor.oplus.modemdump_enable=1`, `persist.sys.oplus.radio.default_sa=true`, `ro.oplus.radio.auto_nr_mode=3`, `ro.oplus.radio.auto_nr_mode_sub=3`, `ro.oplus.bpf.region.support=1`, `persist.sys.ocloud.encode.alg=RSA/ECB/PKCS1Padding` + بيانات `date`/`version` لـ `17.0.2.302` | **فئة 3** | تفعيل 5G SA افتراضياً ودعم BPF الإقليمي. آمنة 100% ومُختبرة في v2.2 و17.0.2.302. |
| `my_region/global/` (باقي الـ 767 ملفاً لمشغّلي العالم — باستثناء المشغّلين المصريين الأربعة من `stage123`) | تحديثات 17.0.2.302 لـ 54 مشغّلاً عالمياً (مثل `STC`, `Zain`, `SFR`, `Jio`, `Cosmote`, `Claro`, `Turkcell`, وإضافة `1676_TuneTalk`) | **فئة 3** | **مكسب حقيقي من 17.0.2.302** بشرط تطبيق `stage123_egypt_carriers.py` فوقه لإعادة بناء ملفات المشغّلين المصريين الأربعة (`1308_Orange-EG`, `1551_Vodafone-EG`, `1257_Etisalat`, `1258_WE`). |
| `my_region/{O,P,R}/etc/extension/com.oplus.oplus-feature.xml` | `oplus.software.radio.cell_map_enabled` | **فئة 3** | ميزة خريطة الشبكة الخلوية في ColorOS 17. آمنة 100%. |
| `my_region/etc/atomconfig.xml` (`16,478 B`) | قواعد Atom / نظام تتبع الأداء الداخلي لـ ColorOS 17.0.2 | **فئة 3** | محدثة في 17.0.2.302 (+173 B عن v2.2). آمنة 100%. |
| `my_region/etc/startup/{cdo_game_apps_config_list.xml, safe_boot_whitelist.xml, sys_startup_v3_config_list.xml, sys_startupmanager_config_list.xml}` | قوائم بدء التشغيل لـ ColorOS 17.0.2 (`sys_startup_v3_config_list.xml` محدّث +9.5 KiB) | **فئة 3** | آمنة طالما أن `oplus.software.startup_strategy_restrict` محذوفة من `com.oplus.oplus-feature.xml` (بواسطة `stage126`). |
| `my_region/etc/permissions/privapp-permissions-oplus-products.xml` | صلاحيات `READ_SMS` و`RECEIVE_SMS` لـ `com.oplus.subsys` (جديد في 17.0.2.302) | **فئة 3** | ضروري لتجنب `Privileged permission not in privapp-permissions` إذا وُجد `com.oplus.subsys` في 17.0.2.302. آمن 100%. |

---

### 2.2 فخاخ الفريمورك المحمية في `my_region` (Framework Traps — ممنوع لمسها!)

استناداً إلى `v2/docs/KNOWN_PITFALLS.md` (بند #5) و`stage50_region.py` و`stage118_region_cn_cleanup.py`، يجب **الحفاظ الصارم** على المفاتيح التالية داخل `my_region/etc/extension/com.oplus.app-features.xml` و`com.oplus.oplus-feature.xml` رغم احتواء بعضها على `region_cn` أو `allawntech.com`:

1. أي مفتاح يحتوي `deepthinker` (`com.oplusos.deepthinker.apptype.host`, `com.oplus.deepthinker.domain_name_release`, `com.oplus.deepthinker.domain_name_dev`)
2. `com.android.phone.*` (بما فيها `com.android.phone.region_cn` و`com.android.phone.simsettings.domestic_demand_region`)
3. `com.android.incallui.*` (بما فيها `com.android.incallui.region_cn` و`com.android.incallui.cmcc_mobile_video`)
4. `com.android.server.telecom.*` (بما فيها `com.android.server.telecom.region_cn`)
5. `com.android.systemui.usb_service_for_cta`
6. `oplus.software.radio.*` (بما فيها `oplus.software.radio.andesbrain_cloud_sync_url*`) و`com.oplus.simsettings.region_cn`
7. `com.oplus.lockassistant.*` (مُدارة حصراً بواسطة `stage50_region.py` بروابط EUEX: `regionlock-dist-fr.allawnos.com` و`eu-phone-service.realme.com`)

---

## القسم الثالث: الأخطاء والانحدارات المخفية المكتشفة في بورت `17.0.2.302` (`op16_1702_port/tree/`)

بمقارنة `build_1702_trees.py` و`op16_1702_port/tree/my_region` مع `v2/30_tree/my_region`، تبيّن أن `step_my_region()` نسخت فقط `my_region/etc/extension` وعدّلت `my_region/build.prop`، مما ترك **انحدارات حقيقية ومخفية** من دونر `17.0.2.302` الصيني:

| # | الخطورة | الملف / المسار في `op16_1702_port/tree/` | المشكلة المكتشفة والأثر الفعلي | الإصلاح المطلوب في `build_1702_trees.py` |
|---|---|---|---|---|
| **1** | **CRITICAL** | `my_region/global/etc/extension/{1308_Orange-EG, 1551_Vodafone-EG, 1257_Etisalat, 1258_WE}` + `my_region/etc/oplus_carrier_config.xml` | **`stage123_egypt_carriers.py` لم يُطبَّق على 17.0.2.302!** مجلد `global/` مطابق تماماً للدونر الخام (`767` ملف): اختفت ملفات `Orange-EG` و`WE` بالكامل، ورجع `Vodafone-EG` إلى `volte_visible=0` (يخفي مفتاح VoLTE!) بدون `com.oplus.app-features.xml`، ورجع `Etisalat` للإعداد الخام، واختفت بلوكات `60201..60204` من `my_region/etc/oplus_carrier_config.xml`. | تشغيل منطق `stage123_egypt_carriers.py` على شجرة `op16_1702_port/tree` (مع إبقاء باقي تحديثات الـ 54 مشغّلاً العالميين في `global/` من 17.0.2.302). |
| **2** | **CRITICAL** | `my_region/etc/battery/sys_deviceidle_whitelist.xml` | رجع لنسخة الدونر الصيني (`1,739 B`, 52 سطراً: WeChat, QQ, Meituan, Didi, Pinduoduo, Baidu, Amap) وفقد نسخة EUEX الستوك (`6,665 B`, 195 سطراً: Play Store, Google QuickSearchBox, Telephony, Calendar, Downloads, AlarmClock). **الأثر:** تأخر إشعارات FCM وتجميد خدمات جوجل في وضع Doze. | نسخ `v2/30_tree/my_region/etc/battery/sys_deviceidle_whitelist.xml` إلى `NEW/my_region/etc/battery/sys_deviceidle_whitelist.xml`. |
| **3** | **HIGH** | `my_region/etc/cellular_network_config.xml` و`my_region/etc/wifi_network_config.xml` | رجعا لنسخة الدونر الصيني: فحص الاتصال يذهب إلى `m.baidu.com`, `sina.cn`, `m.toutiao.com`, `google.cn`, `conn-service-cn-*.allawntech.com`، وDNS افتراضي `114.114.114.114` (`alidns`, `dnspod`, `360.cn`, `miwifi.com`) و`NO_MONEY_URL` لشركات صينية (`189.cn`, `10086.cn`). **الأثر:** بطء أو إنذارات كاذبة لانقطاع الإنترنت وفشل Wi-Fi Assistant خارج الصين. | نسخ الملفين من `v2/30_tree/my_region/etc/` (النسخة الأوروبية `conn-service-eu-*.allawnos.com`). |
| **4** | **MEDIUM** | `my_region/etc/engineermode/config.json` | رجع إلى `login-decrypt-cn.allawntech.com` و`"engineer.region": "cn"` بدلاً من `login-decrypt-eu.allawnos.com` و`"eu"`. | نسخ `v2/30_tree/my_region/etc/engineermode/config.json`. |
| **5** | **MEDIUM** | `my_region/R/etc/extension/com.oplus.app-features.xml` | رجع `com.oplus.gallery3d.aihd_url` إلى `https://realme-ai-cn.allawntech.com/` بدلاً من سيرفر أوروبا `https://realme-ai-nl.allawntech.com/` (الموجود في Stock وv2.2). | نسخ `v2/30_tree/my_region/R/etc/extension/com.oplus.app-features.xml`. |
| **6** | **MEDIUM** | `my_region/etc/bt_config.xml` | ملف جديد في دونر 17.0.2.302 (`228 B`) غير موجود في Stock ولا v2.2؛ يحتوي فقط رابط مساعدة بلوتوث صيني (`https://ocs-cn-south1.heytapcs.com/bluetooth-boot-heytapmobi-com/index.html#/`) وهو نفس الرابط الذي حذفته `stage118` من `com.oplus.app-features.xml`. | حذف `my_region/etc/bt_config.xml` في `step_my_region()`. |
| **7** | **LOW** | `my_region/etc/extension/com.oplus.app-features.xml` (بقايا CN غير محمية — موجودة في v2.2 و17.0.2.302) | مفاتيح صينية غير مشمولة في قائمة فخاخ الفريمورك المحمية ما زالت باقية:<br>• `com.oplus.satellite.package_activation_link` → رابط شحن China Telecom (`finzfin.com`)<br>• `com.oplus.trafficmonitor.wallet_H5_uri` و`wallet_uri` → `finzfin.com`<br>• `com.oplus.camera.skin_detect_3rd_party_url` و`_privacy_url` → `meiyilab.com` و`skin_detect_test_url` و`sticker_test_url` (`wanyol.com`)<br>• `com.oplus.aiunit.tools.transmit` → `ocs-cn-north1.heytapcs.com` و`oss-cn-beijing.aliyuncs.com`<br>• `com.android.systemui.display_cnsv_logo=true` | اختياري: إضافتها لتنظيف `stage118_region_cn_cleanup.py` (مع بقاء قائمة `PROTECTED_SUBSTRINGS` مغلقة تماماً). |
| **8** | **LOW** | `my_region/etc/aisubsystem/` (`8.15 MiB`) | يحمل `plugin-full_search_llm_cn-189796359-150017-pall-CN.apk` (`5.5 MiB`) و`plugin-cloud_livephoto_matting-185622557-1006-full-domestic-33-aall-release.apk` (`2.65 MiB`). | لا يسبب مشاكل حالياً؛ يمكن الإبقاء عليه أو حذفه إذا احتجت توفير `~8 MiB` من `super` (مع ملاحظة أن `livephoto_matting` قد يستخدمه المعرض محلياً). |

---

## ملخص التوصيات العملية الفورية لـ `17.0.2.302`

1. **بارتيشنات المجموعة #1 (`my_carrier`, `my_bigball`, `my_engineering`, `my_heytap`, `my_preload`, `my_company`):**
   - **لا تحتاج أي تعديلات إضافية.** الوضع الحالي في `package_1702.py` سليم 100%:
     - `my_carrier`: من دونر 17.0.2.302 (Repacked).
     - `my_bigball`, `my_engineering`, `my_heytap`: صور الدونر الخام من `op16_1702_images/`.
     - `my_preload`, `my_company`: صور EROFS الفارغة (`4,096 B`) المعاد استخدامها من v2.2.
2. **بارتيشن `my_region` في `build_1702_trees.py` (`step_my_region()`):**
   - إضافة نسخ 5 ملفات EUEX حاسمة من `v2/30_tree/my_region/`:
     - `etc/battery/sys_deviceidle_whitelist.xml`
     - `etc/cellular_network_config.xml`
     - `etc/wifi_network_config.xml`
     - `etc/engineermode/config.json`
     - `R/etc/extension/com.oplus.app-features.xml`
   - حذف `my_region/etc/bt_config.xml`.
   - تطبيق `stage123_egypt_carriers.py` على `op16_1702_port/tree` لاستعادة بروفايلات `Orange-EG`, `Vodafone-EG`, `Etisalat`, `WE` وبلوكات `60201..60204` في `my_region/etc/oplus_carrier_config.xml` مع الاحتفاظ بتحديثات باقي الـ 54 مشغّلاً عالمياً من `17.0.2.302`.
