# توثيق مشاكل اللوج الحي وحلولها — ColorOS 17.0.2 (`RMX3301` / GT 2 Pro)

وثيقة شاملة توضّح نتائج فحص الجهاز الحي (`logcat` / `dmesg` / `dropbox` / `tombstones` / `ANR`) في 28 ديسمبر 2026، والأسباب الجذرية لكل مشكلة، والحلول المطبّقة في البورت، ونتائج الفحص الفعلي بعد بناء البورت الجديد وتفليشه على الهاتف (`2026-12-29`).

---

## 1. بيئة البناء والتفليش المرجعية

| البند | القيمة |
|---|---|
| الجهاز | Realme GT 2 Pro (`RMX3301` / `RED8ACL1`) |
| الدونر | OnePlus 16 `17.0.2.302` (`PYB110_11.A.49_0490_202612141916`, تصحيح `2026-12-01`) |
| الكيرنل | `5.10.236-android12-WildCustom-v3.4-HZ250` |
| ملف البورت الناتج | `/run/media/eslam/Data/ColorOS17_RMX3301_GT2Pro_Port.zip` (`6.015 GiB`, SHA-256 `4fda58fdc57c9f01...`) |
| مساحة `super` | `7880.1 / 10748.0 MiB` (هامش `+2867.9 MiB`) |
| بوابات `Preflight` | `16/16 PASS` (بما فيها توقيع `SystemUI.apk` الأصلي `O=Oplus`) |
| طريقة التفليش | Dirty Flash عبر `fastbootd` للـ 9 أقسام المحدّثة على `slot _a` بدون مسح `/data` |
| زمن الإقلاع بعد التفليش | `59s` (`sys.boot_completed=1`, `sys.user.0.ce_available=true`) |

---

## 2. ملخص المقارنة (قبل vs بعد التفليش لايف)

| المشكلة في تقرير `2026-12-28` | السبب الحقيقي | بسبب تغيير اسم الفون؟ | الحل المطبّق | النتيجة لايف بعد التفليش (`2026-12-29`) |
|---|---|---|---|---|
| كراش `OppoWeather2` (`UnsatisfiedLinkError: libprivate-constants-v3.so`, 6x) | مكتبات `arm64` الأصلية لم تُستخرج داخل `my_stock/priv-app/OppoWeather2/lib/arm64` عند نقل التطبيق | لا | `_extract_apk_arm64_libs` في البناء | **اتحلت** — 11 مكتبة موجودة والتطبيق فتح بـ **0 كراش** |
| أخطاء `OplusBatteryService` (`getBroadcastDataFromHal err: 4294967274`, 25x) | 21 مفتاحاً في `handleUpdataInfo` بينها حقول هاردوير غير مدعومة (مثل الشحن اللاسلكي) ترجع `-EINVAL` (`4294967274`) وترمي `NumberFormatException` يقطع اللوب ويمنع معالجة باقي الحقول السليمة | لا | [`patch_battery_hal_loop.py`](file:///run/media/eslam/linux/rom/v2/scripts/tools/patch_battery_hal_loop.py) لتغليف `handleUpdataInfo` في `try/catch(NumberFormatException)` لكل مفتاح وإكمال اللوب (في الـ 3 مسارات بناء) | **اتحلت بالكامل** — `0` أخطاء بعد تفليش `system_a` واستمرار تحديث `dumpsys battery` بـ `0` كراشات |
| مخالفات `SELinux` (`vendor_tcmd` 89x + `crash_dump -> init` 1x، إجمالي 340 denial) | محاولات تشخيص مصنع متكررة من `system_server` ومحاولة `crash_dump` فحص `init` | لا | قواعد `dontaudit` في `system_ext_sepolicy*.cil` + تحديث `.sha256` | **اتحلت** — `0` مخالفات `vendor_tcmd`/`crash_dump`، والإجمالي نزل من **340 → 12** |
| كراش `Contacts` (`NightModeUtils.preInflate` / `Direct Boot`) | تعديل `classes.dex` في `Contacts.apk` بدون إعادة توقيع كسر توقيع APK v3 (`CHUNKED_SHA512`) مما يمنع تشغيله على التفليش النظيف | لا | استرجاع `Contacts.apk` الأصلي من الدونر وتعطيل `patch_contacts_boot_crash` افتراضياً في محركات البناء | **تم الإصلاح** — `Contacts.apk` الأصلي موثّق بتوقيع `O=Oplus` (`APK Signature Scheme v3: true`) |
| `OShare` TEE و`OplusLauncher` CTS (`800ms -> 600ms`) | فحص TEE في `OShare` وتأخير 800ms في اللانشر | لا | باتشات `patch_system_apps.py` مع إبقاء `SystemUI` أصلي (`O=Oplus`) | `SystemUI` شغال في `u:r:platform_app` و`OShare` بـ **0 كراش** |
| `ColorLab v2.2` (`ForegroundServiceStartNotAllowedException`) | نسخة قديمة 2.2 | لا | التحديث إلى `ColorLab_v3.4.apk` (`versionCode=340`) | النسخة النشطة `3.4` (`340`) بدون كراش `ColorLab` |
| `App Market` & تحديثات النظام (`SAU`) | فحص `dm-verity` و`Model` في `SystemAppUpdateService` | جزئياً (Model) | `patch_sau.py` + `KeKeMarket` + `Gt2AppIdentity -> PYB110` | `com.oplus.sau` محدث لـ `17999030` والسبوف شغال لايف (`PYB110`) |
| `Google Photos` مش Unlimited بعد التفليش | كاش قديم في `/data/data/com.google.android.apps.photos/shared_prefs/accounts.xml` (`unlimited_reason=-1`) | لا | `Gt2AppIdentity -> Pixel XL` + `gt2pro-photos.xml` (`NEXUS_PRELOAD`) + **Clear Data** | السبوف والـ feature شغالين لايف، ويلزم **مسح بيانات** التطبيق وليس الكاش فقط |
| `wifiPopen` (27x) و`SpeechFindManager` leak | أخطاء درايفر واي فاي وتسريب receiver | لا | تحديث شجرة `17.0.2` وباتشات `port_builder_app` | `SpeechFindManager` = **0**، و`wifiPopen` نزل من **27 → 1** |
| `kswapd` على نواة الـ Prime و`adservices.api` | سلوك الكيرنل الافتراضي وإعلانات Privacy Sandbox | لا | `gt2pro_runtime.sh` (`taskset -p 7f` + `pm disable-user`) | `kswapd0` (`pid 163`) متثبت على `7f` و`adservices.api` متعطل |
| عنوان وخيارات `Display & brightness` في `Settings` غلط | تسرب أوفرلاي `Gt2ExtraSmallDisplayOverlay` (المبني لـ `17.0.1` بأرقام موارد `0x7f` مختلفة عن `17.0.2`) عبر نسخة قديمة من `port_builder_app/engine.py` | لا | حذفه من `keep_product_ovls` في `engine.py` + بوابة `No Stale 17.0.1 Display Overlay` + مسح `v2/30_tree` وإعادة ضغط وتفليش `product_a` | **اتحلت** — الأوفرلاي اختفى وعنوان الشاشة ظهر سليم: `Display & brightness` |
| وجود تطبيقي `ChargeLimit` و`DisplayColor` الزائدين (بجانب `ColorLab`) | نسخة `port_builder_app/engine.py` كانت تنسخهم تلقائياً من `v2/30_tree/system_ext` | لا | إزالة نسخهم + حذفهم من `v2/30_tree` و`v2/50_patches/bake_src` + بوابة `No Obsolete ChargeLimit/DisplayColor` | **اتحلت** — محذوفان من السورس والبورت والهاتف (`18/18` Preflight PASS) |
| `OppoPackageInstaller` (`ClassNotFoundException: PackageInstallerApp`) | تطبيق `PUIInstaller v17.0.1` الإضافي (`addon`) | لا | إضافة/تحديث خارجي في `/system_ext/priv-app/OppoPackageInstaller` | **ما زال موجوداً** في `dropbox` (`00:05:11`) — يحتاج استبدال أو إرجاع نسخة الدونر |
| `init` (`tid 6556`) `SIGABRT` عند الإقلاع | إنهاء عملية أثناء الإقلاع قبل `boot_completed` | لا | عارض لمرة واحدة عند الإقلاع | ظهر مرة واحدة وقت الإقلاع (`00:04:10`) بدون أثر |
| كراشات/ANRs لتطبيقات `/data` (`luckytool`, `BanqueMisr`, `gcam96`) | تطبيقات خارجية مثبتة في `/data` وضغط أول الإقلاع | لا | تحديث/مراجعة التطبيقات نفسها | خارج نطاق الروم (تطبيقات مستخدم) |
| ضجيج الكيرنل/DT/Providers (`bq27541`, `kVRR`, `IRIS_LOG`, `synaptics`, `drs.sdk.track`, `ksu`) | فروق DT/KernelSU/Providers صينية | لا | غير مؤثر (أدوات النظام واللمس والعرض تعمل) | طبيعي وغير مؤثر (`drs.sdk.track` 17x) |

> [!NOTE]
> **هل كانت المشاكل بسبب تغيير اسم الهاتف؟**
> تقريباً جميع الأعطال في اللوج لم تكن بسبب اسم الهاتف (`RMX3301` vs `PYB110`)؛ الاستثناء الوحيد هو التطبيقات التي تتحقق من `Build.MODEL` في سيرفرات OnePlus/OPPO مثل `com.oplus.sau` و`com.oplus.aiunit` و`com.heytap.market` و`com.coloros.gallery3d`، وتم حلها بالكامل عبر `Gt2AppIdentity` داخل `framework.jar` بدون التأثير على باقي النظام.

---

## 3. تفاصيل الإصلاحات المطبّقة في الكود

### 3.1 إصلاح `OppoWeather2` (`libprivate-constants-v3.so`)
* **السبب:** الـ APK موجود في `/my_stock/priv-app/OppoWeather2/OppoWeather2.apk` بدون مجلد `lib/arm64/` المستخرج، فتفشل مكتبة `dlopen` في تحميل `libprivate-constants-v3.so` عند الإقلاع أو تشغيل التطبيق.
* **الحل:** إضافة دالة [`_extract_apk_arm64_libs`](file:///run/media/eslam/linux/rom/v2/scripts/port_1702/build_1702_trees.py#L266-L308) (ومثيلتها في [`engine.py`](file:///run/media/eslam/linux/rom/port_builder_app/engine.py#L1699)) لاستخراج جميع مكتبات `lib/arm64-v8a/*.so` بصلاحية `0644` إلى `lib/arm64/` وتسجيلها في `my_stock_file_contexts` و`my_stock_fs_config`.
* **النتيجة لايف:** وجود 11 مكتبة منها `/my_stock/priv-app/OppoWeather2/lib/arm64/libprivate-constants-v3.so` (`20392 B`)، وعمل `com.coloros.weather2` بدون أي كراش.

### 3.2 إصلاح لوب `OplusBatteryService` (`4294967274` / `NumberFormatException`)
* **السبب الجذري:** دالة `getDataFromHalByUpdate()` في `oplus-services.jar` تقرأ JSON من الـ Charger HAL يحتوي على 21 مفتاحاً في `handleUpdataInfo()` (حقول مدعومة مثل `fastCharge`, `otgOnline`, `usbStatus`, `batteryFcc`, `batteryRm`, `notifyCode`, `bypassChgStatus`, `uiIconType`, `chargeTimeRemaining` وحقول هاردوير/OP16 غير مدعومة في GT 2 Pro مثل `wlsAdapterPower`, `wlsPowerbankStatus`, `enableTx`, `cpaPower`, `uiPower`, `ppsChargePower`). عند قراءة حقل غير مدعوم يرجع الكيرنل/HAL خطأ `-EINVAL` (`-22`) الذي يُقرأ كـ `uint32` (`"4294967274"`). وجود `try/catch (Exception)` خارج الـ `while` loop كان يسبب كسر اللوب فور رمي `Integer.parseInt` لـ `NumberFormatException` فتضيع باقي الحقول السليمة ويتكرر خطأ `getBroadcastDataFromHal err:` كل 5 ثوانٍ. *(كما تبيّن أن البناء من الواجهة الرسومية يمر عبر `port_builder_app/run.sh` الذي يحوّل عبر `exec` إلى `v2/port_builder_app/run.sh` → [`v2/port_builder_app/engine.py`](file:///run/media/eslam/linux/rom/v2/port_builder_app/engine.py)، ولم يكن يحمل باتش البطارية أصلاً).*
* **الحل ([`patch_battery_hal_loop.py`](file:///run/media/eslam/linux/rom/v2/scripts/tools/patch_battery_hal_loop.py)):** إعادة تجميع `classes.dex` عبر `apktool_3.0.3.jar` وتغليف استدعاء `handleUpdataInfo(key, value)` بكتلة `:try_start_gt2_nfe` / `:try_end_gt2_nfe` تلتقط `Ljava/lang/NumberFormatException;` لكل مفتاح على حدة وتعود فوراً إلى `:goto_0` لاستكمال باقي المفاتيح السليمة (مع بقاء معالج `Exception` الخارجي كما هو).
* **مسارات البناء المحدّثة:**
  * [`v2/port_builder_app/engine.py`](file:///run/media/eslam/linux/rom/v2/port_builder_app/engine.py#L2234-L2238) (محرك الواجهة الرسومية النشط)
  * [`port_builder_app/engine.py`](file:///run/media/eslam/linux/rom/port_builder_app/engine.py#L2180-L2184)
  * [`build_1702_system.py`](file:///run/media/eslam/linux/rom/v2/scripts/port_1702/build_1702_system.py#L249-L253)
* **النتيجة لايف:** بعد إعادة بناء [system.img](file:///run/media/eslam/Data/port_builder_work/patches/system.img) (`952.6 MiB`, `fsck PASS`) وتفليش `system_a` والانتظار عدة دورات تحديث (`25s+`): `getBroadcastDataFromHal_err_count = 0` و`getBroadcastDataFromHal_all_count = 0`، و`dumpsys battery` يتحدث بصورة سليمة مع `NO_CRASHES`.

### 3.3 تقليص مخالفات `SELinux` في `dmesg` (`340 → 12`)
* **السبب:** محاولات متكررة غير ضرورية من `system_server` للاتصال بسوكيت `vendor_tcmd` (89x) ومحاولة `crash_dump` استخدام `ptrace` على `init`.
* **الحل:** دالة [`_append_sepolicy_dontaudit`](file:///run/media/eslam/linux/rom/v2/scripts/port_1702/build_1702_trees.py#L311-L332) (و[`engine.py`](file:///run/media/eslam/linux/rom/port_builder_app/engine.py#L1752)) تضيف القاعدتين:
  ```cil
  (dontaudit system_server vendor_tcmd (unix_stream_socket (connectto)))
  (dontaudit crash_dump init (process (ptrace)))
  ```
  إلى `system_ext_sepolicy.cil` و`system_ext_sepolicy_debug.cil` وتُعيد حساب ملفات `.sha256` المقابلة.
* **النتيجة لايف:** `vendor_tcmd` و`crash_dump` اختفت تماماً (`0`)، وانخفض إجمالي `avc: denied` من **340** إلى **12** فقط (ملفات `boringssl_self_test` / `vendor_modprobe` / `prng_seeder` عند الإقلاع).

### 3.4 باتشات تطبيقات النظام والحفاظ على `SystemUI.apk` الأصلي
* **الأداة:** [`patch_system_apps.py`](file:///run/media/eslam/linux/rom/v2/scripts/tools/patch_system_apps.py) و[`patch_sau.py`](file:///run/media/eslam/linux/rom/v2/scripts/tools/patch_sau.py) مع [`repack_keep_sigblock.py`](file:///run/media/eslam/linux/rom/v2/scripts/tools/repack_keep_sigblock.py) للحفاظ على توقيع OPPO (Sig Block 42) عند اللزوم.
* **النتيجة في بناء `17.0.2`:**
  * `Contacts.apk`: **مُعطّل افتراضياً (`patch_contacts_boot_crash=False`)** وتبقّى النسخة الأصلية من الدونر بتوقيع `O=Oplus` (APK Signature Scheme v3 سليمة). تعديل `classes.dex` داخله بدون إعادة التوقيع يكسر `CHUNKED_SHA512 digest` ويمنع التطبيق من العمل على التفليش النظيف (أما الـ Dirty Flash فكان يخفي الكسر مؤقتاً بسبب كاش `packages.xml`).
  * `OShare.apk`: باتش تجاوز `TEE catch` (`Lcom/oplus/oshare/utils/d0;->y` `v1=1`).
  * `OplusLauncher.apk`: تقليل زمن ضغطة Circle to Search من `800ms` إلى `600ms` (`Lwu6;` في `classes2.dex`).
  * `SystemAppUpdateService.apk`: تخطي فحص `dm-verity` لتحديثات الـ APK، استبدال `K()->Build.MODEL` عبر `Lh3/c;->L()`، رفع `versionCode` من `17000030` إلى `17999030` مع الحفاظ على توقيع OPPO.
  * `SystemUI.apk`: بقي **100% أصلي** بتوقيع `O=Oplus` وشغّال في سياق `u:r:platform_app`.
  * `Wallpapers.apk` و`RoundCornerLoader`: غير موجودة بصمتها في هذه النسخة من الدونر فتخطّاها الباتشر بأمان.

### 3.5 السبوف المدمج في `framework.jar` و`Google Photos Unlimited`
* **الملفات:** [`Gt2AppIdentity.java`](file:///run/media/eslam/linux/rom/v2/scripts/tools/propspoof/src/com/android/internal/util/gt2pro/Gt2AppIdentity.java)، [`patch_framework_propspoof.py`](file:///run/media/eslam/linux/rom/v2/scripts/tools/propspoof/patch_framework_propspoof.py)، و[`gt2pro-photos.xml`](file:///run/media/eslam/linux/rom/v2/30_tree/product/etc/sysconfig/gt2pro-photos.xml).
* **الآلية:** حقن `Gt2AppIdentity.set(context)` في دالتي `Instrumentation.newApplication` داخل `framework.jar` لتطبيق تعريف مناسب لكل عملية:
  * `com.google.android.apps.photos` → `Pixel XL` (`marlin`, 12 حقل) + `com.google.android.apps.photos.NEXUS_PRELOAD` (تم التحقق من الـ APK `v8.4.0` أنه لا يتطلب `PIXEL_EXPERIENCE`).
  * `com.oplus.sau` / `com.oplus.aiunit` / `com.heytap.market` / `com.coloros.gallery3d` → `PYB110` (`OP64E1L1`).
  * `com.netflix.mediaclient` → `Pixel 6` + بروفايلات الألعاب.
* **ملاحظة مهمة عند الـ Dirty Flash:**
  > [!WARNING]
  > إذا كان تطبيق **Google Photos** مسجلاً دخولاً قبل تفليش البورت، فإنه يحتفظ بالقيمة المخزنة `0.com.google.android.apps.photos.cloudstorage.quota.unlimited_reason = -1` داخل `/data/data/com.google.android.apps.photos/shared_prefs/accounts.xml`. **مسح الكاش (Clear Cache) لا يكفي** — يجب عمل **مسح البيانات (Clear Data)** أو `pm clear com.google.android.apps.photos` حتى يعيد قراءة حالة `Pixel XL` و`NEXUS_PRELOAD`.

### 3.6 تحسينات الأداء وخصائص `pipa` الموثقة لايف
* [`gt2pro_runtime.sh`](file:///run/media/eslam/linux/rom/v2/30_tree/system_ext/bin/gt2pro_runtime.sh) و[`engine.py`](file:///run/media/eslam/linux/rom/port_builder_app/engine.py#L1490-L1525):
  * تثبيت `kswapd0` (`pid 163`) على `affinity mask: 7f` (استبعاد نواة Prime 7).
  * تعطيل `com.android.adservices.api` وتجميع AOT `-m speed` لحزم الواجهة الأساسية مرة واحدة لكل بناء.
* البروبرتي والـ XML:
  * `oplus.debug.sf.latch_unsignaled=0`, `persist.sys.oplus.disableCompressDedup=1`, `persist.sys.oplus.disableTurboPocket=1`, `ro.oplus.audio.support.audio_sharing=true`.
  * ميزات Dual Wi-Fi و`show_never_timeout` مضافة في `/my_product/etc/extension/*.xml` وإعداد `dual_sta_switch_on` ظاهر في `settings` *(ملاحظة: `pm has-feature` يفحص `/etc/permissions` فقط وليس XMLs إضافات `my_product/etc/extension`)*.
  * تحديث `ColorLab` إلى `v3.4` (`versionCode=340`) وإضافة 18 ميزة Gallery AI في `my_stock/etc/extension/com.oplus.app-features.xml`.

### 3.7 إصلاح لخبطة عنوان `Display & brightness` في `Settings` (`Gt2ExtraSmallDisplayOverlay`)
* **السبب:** أوفرلاي `product/overlay/Gt2ExtraSmallDisplayOverlay/Gt2ExtraSmallDisplayOverlay.apk` (`com.gt2pro.overlay.settings.extrasmall`) كان مبنياً لـ `Settings.apk` الخاص بـ ColorOS `17.0.1` بأرقام موارد ثابتة (`0x7fxxxxxx`) اتغيرت في `Settings.apk` `17.0.2`، فتسبب بتحريف عنوان شاشة `Display & brightness` وبعض خياراتها. ورغم منعه في `v2/port_builder_app/engine.py` و`build_1702_trees.py`، بقيت نسخة [`port_builder_app/engine.py`](file:///run/media/eslam/linux/rom/port_builder_app/engine.py#L2813-L2825) الرئيسية تحتفظ به في `keep_product_ovls`.
* **الحل:** إزالة `"Gt2ExtraSmallDisplayOverlay"` من `keep_product_ovls` وإضافة تنظيف أي أثر له قبل إعادة ضغط `product.img`، ثم تنظيف شجرة `product` (`product_fs_config` / `product_file_contexts`) وإعادة ضغط `product.img` بـ `mkfs.erofs` (`fsck.erofs` PASS) وتفليش `product_a` عبر `fastbootd`.
* **النتيجة لايف:** اختفاء `/product/overlay/Gt2ExtraSmallDisplayOverlay` (`cmd overlay list com.android.settings` يعرض `com.android.settings.overlay.common` فقط)، وظهور العنوان الفعلي لشاشة `DisplaySettingsActivity` بشكل سليم (`Display & brightness` / `Light mode` / `Dark mode` / `Brightness` / `Screen color mode`).

### 3.8 الحذف الدائم لتطبيقي `ChargeLimit` و`DisplayColor` وتحصين `Preflight`
* **السبب:** كان [`port_builder_app/engine.py`](file:///run/media/eslam/linux/rom/port_builder_app/engine.py) ينسخ التطبيقين ومستندات صلاحياتهما من `v2/30_tree/system_ext` رغم أن `ColorLab` قد حلّ محلّهما وتم استبعادهما في مسار `v2/`.
* **الحل:**
  * حذف التطبيقين وملفاتهما وأذوناتهما نهائياً من [v2/30_tree](file:///run/media/eslam/linux/rom/v2/30_tree) (وتنظيف `system_ext_fs_config` و`system_ext_file_contexts` مع الإبقاء على `liboplusdisplaycolormanager.so`)، وكذلك حذف مجلدات السورس من `v2/50_patches/bake_src/{charge_limit,display_color}`.
  * منع نسخهما وتصفية globs في `port_builder_app/engine.py`، وإعادة بناء [system_ext.img](file:///run/media/eslam/Data/port_builder_work/out_images/system_ext.img) النظيف وتحديث الـ ZIP بالصور النظيفة (`product.img` و`system_ext.img`).
  * إضافة بوابتين جديدتين في `run_preflight_checks` لضمان عدم عودة أي منهما مستقبلاً:
    1. `No Stale 17.0.1 Display Overlay` (تمنع وجود `Gt2ExtraSmallDisplayOverlay`)
    2. `No Obsolete ChargeLimit/DisplayColor` (تمنع وجود `ChargeLimit` أو `DisplayColor`)
* **النتيجة:** اجتياز جميع الـ 18 بوابة في `Preflight` (`failed=[]`)، وتطبيقات الهاتف مطابقة مع تحديث `system.img` بباتش `patch_battery_hal_loop.py` *(ملاحظة: أعيد تشغيل خادم الواجهة `v2/port_builder_app/server.py` قبل أي بناء جديد ليقرأ `engine.py` المحدّث، وأعد تجميع الـ ZIP لو أردت تضمين `system.img` الأخير داخله)*.

---

## 4. مشاكل متبقية / خارج نطاق البورت

1. **`com.android.packageinstaller` (`PUIInstaller v17.0.1`):**
   * ظهر في `dropbox` (`2026-12-29 00:05:11`) خطأ: `ClassNotFoundException: Didn't find class "com.android.packageinstaller.PackageInstallerApp"` داخل `/system_ext/priv-app/OppoPackageInstaller/OppoPackageInstaller.apk`.
   * السبب في حزمة `PUIInstaller-3.8.90-magisk.zip` الإضافية؛ الحل المقترح عند الرغبة هو تحديث الحزمة أو تعطيل خيار `include_pui_installer` للرجوع لمثبت الدونر الأصلي.
2. **`init` (`tid 6556`) `SIGABRT` عند الإقلاع:**
   * حدث سطر واحد أثناء الإقلاع (`00:04:10.259`) بدون التأثير على استقرار النظام بعد الإقلاع.
3. **تطبيقات `/data` الخارجية وضغط ما بعد الإقلاع:**
   * `com.luckyzyx.luckytool`: `ForegroundServiceDidNotStartInTimeException` على `AutoStartControllerService`.
   * `com.BanqueMisr.MobileBanking`: `ANR` واحد (`00:05:01`) وقت ضغط الفهرسة بعد الإقلاع مباشرة.
   * ارتفاع الـ Load Average في أول 4 دقائق بعد الإقلاع ناتج عن فهرسة `com.google.android.apps.photos` و`com.google.android.gms` ثم ينخفض تدريجياً.
4. **Providers صينية غير موجودة:**
   * `com.oplus.framework.network.drs.sdk.track` (ظهر 17 مرة في `logcat -b system`) — غير مؤثر على الاستخدام الفعلي.

---

## 5. أوامر التحقق السريع بعد أي تفليش قادم

```bash
adb shell '
ps -AZ | grep com.android.systemui
ls -la /my_stock/priv-app/OppoWeather2/lib/arm64/libprivate-constants-v3.so
echo "battery_err=$(logcat -b system -d | grep -c getBroadcastDataFromHal)"
su -c "echo selinux_tcmd_cd=$(dmesg | grep -E \"vendor_tcmd|crash_dump\" | wc -l)"
for p in $(pgrep -f kswapd); do taskset -p "$p"; done
pm has-feature com.google.android.apps.photos.NEXUS_PRELOAD
logcat -d | grep Gt2AppIdentity | tail -n 10
dumpsys package com.oplus.sau com.gt2pro.colorlab | grep -E "Package \[|versionCode|versionName"
pm list packages -d | grep adservices
cmd overlay list com.android.settings
logcat -b crash -d | tail -n 40
'
```
