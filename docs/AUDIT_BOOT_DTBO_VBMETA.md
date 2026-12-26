# تدقيق شامل لمجموعتي الأقسام الفيزيائية #11 (`vbmeta*`, `dtbo`) و#12 (`vendor_boot`, `boot`) — بورت ColorOS 17 لهاتف Realme GT 2 Pro (`RMX3301`)

> **النطاق:** فحص قراءة فقط (دون أي تعديل على شجرات الروم) لجميع الصور الفيزيائية بين ستوك GT2 Pro (`v2/20_target/images/`)، وباتشات البورت (`v2/50_patches/` و`kernels/wild-510/out/`)، ومخرجات البورت العامل (`v2/40_out/images/`)، وسكربتات التغليف (`stage90_package.py`, `package_1702.py`, `port_builder_app/engine.py`).

---

## 1. جدول مقارنة الصور الفيزيائية الـ 6 (الحجم، SHA-256، ورؤوس AVB/Boot)

| الصورة | GT2 Stock (`20_target`) | Port (`40_out` / `50_patches`) | تفاصيل الرأس وAVB | الحالة |
|---|---|---|---|---|
| **`boot.img`** | `201,326,592 B`<br>`0395312bac950bb0`<br>(`ANDROID! v4`, kernel `48.0 MB`) | `201,326,592 B`<br>`2441dfab2104ec31`<br>(تطابق 100% مع `boot_wild_custom_v3.4_hz250.img`, kernel `20.9 MB`) | `ANDROID! v4`, AVB Footer `v1.0`, `SHA256_RSA4096`, `Flags: 0` (`avbtool 1.3.0`) | **PASS** (KMI `20,062/20,062` و`45,848/45,848`) |
| **`vendor_boot.img`** | `201,326,592 B`<br>`f51dd9549470b461`<br>(`VNDRBOOT v4`, ramdisk `21,764,525 B`) | `201,326,592 B`<br>`746b5edce94b13a2`<br>(تطابق `50_patches` == `40_out`, نفس ramdisk الستوك `21,764,525 B`!) | `VNDRBOOT v4`, `stage119` (42 GPU UV corners PASS), AVB Footer `Algorithm: NONE`, SHA-256 `f47dc4b9...` | **PASS** (`stage119 --check` PASS, 0 KMI mismatch) |
| **`dtbo.img`** | `25,165,824 B`<br>`6fac7f6adb8722df`<br>(`0xd7b7ab1e`, `dt_count=1`) | `25,165,824 B`<br>`2e41d901c74ab883`<br>(تطابق `50_patches` == `40_out`, `total_size=906,047 B`) | `stage60` warm-limit + `stage115` (`oplus,plc_support` + `qcom,smart_chg_soh_support`), AVB Footer `Algorithm: NONE`, SHA-256 `60da95db...` | **PASS** (`stage115 --check` PASS) |
| **`vbmeta.img`** | `12,288 B`<br>`9f43a5c323d81a2b` | `12,288 B`<br>`9f43a5c323d81a2b` (مطابق للستوك) | `AVB0`, `SHA256_RSA4096`, **`Flags: 0x0`**, chains `boot`/`vendor_boot`/`dtbo` للمفتاح الستوك `1a386384...` | **تنبيه أمان/dm-verity** (راجع القسم 5) |
| **`vbmeta_system.img`** | `4,096 B`<br>`68a1d30a33975ec8` | `4,096 B`<br>`68a1d30a33975ec8` (مطابق للستوك) | `AVB0`, `SHA256_RSA2048`, **`Flags: 0x0`**, يثبّت `system/system_ext/product` Android 12 (`2025-07-01`) | **تنبيه أمان/dm-verity** (راجع القسم 5) |
| **`vbmeta_vendor.img`** | `4,096 B`<br>`d36d7ef8628cb063` | `4,096 B`<br>`d36d7ef8628cb063` (مطابق للستوك) | `AVB0`, `SHA256_RSA2048`, **`Flags: 0x0`**, يثبّت `vendor/vendor_dlkm` (`2025-07-01`) | **تنبيه أمان/dm-verity** (راجع القسم 5) |

---

## 2. التصنيف (1): MUST Stay GT2 Pro Stock (أو طقم متطابق مع هاردوير GT2 Pro)

**قاعدة مطلقة:** لا يجوز إطلاقاً أخذ أي من الأقسام الفيزيائية الـ 6 (`boot`, `vendor_boot`, `dtbo`, `vbmeta*`) من دونر OnePlus 16 (`SM8975` / كيرنل `6.x`)؛ أي خلط يسبب **Hard Brick مؤقت (EDL/Fastboot loop) أو Kernel Panic فوري**.

| القسم | لماذا يجب بقاؤه من GT2 Pro Stock؟ وماذا ينكسر لو خُلط؟ |
|---|---|
| **`vendor_boot` (`vendor_ramdisk` = `456` موديول `5.10.226`)** | يجب أن يتطابق `vendor_boot` مع `vendor_dlkm` (`373` موديول `5.10.226`) من نفس طقم الستوك. خلط `device_backup/vendor_boot_a.img` (`5.10.236`) يسبب **63 خطأ CRC في رموز التاتش `tp_*`** (`oplus_bsp_tp_comon`) فيتوقف اللمس تماماً (`KNOWN_PITFALLS.md #3`). |
| **`dtbo.img` (قاعدة GT2 `216AC` فقط)** | يحتوي على شجرة الأجهزة (Device Tree Overlay) لـ GT2 Pro (الشاشة، الكاميرا، الشحن `oplus_chg` في `/fragment@42/__overlay__`، البطارية، الهزاز). ملف OP16 خاص بلوحة مختلفة كلياً ولن يقلع. |
| **`vbmeta.img`, `vbmeta_system.img`, `vbmeta_vendor.img`** | مرتبطة بمفاتيح وتقسيمات `RMX3301` في ABL؛ ملفات OP16 تحمل مفاتيح وتقسيمات مختلفة. |
| **`boot.img` (قاعدة ACK 5.10 GKI + KMI المجمد)** | يجب الالتزام التام بقواعد KMI (`KNOWN_PITFALLS.md #2`): `# CONFIG_BLK_WBT is not set` (تفعيله يكسر 471 رمزاً و2,466 مرجعاً)، `# CONFIG_MODULE_FORCE_LOAD is not set`، وممنوع backport لـ `MGLRU` لتعارضه مع `oplus_bsp_hybridswap_zram.ko` و`oplus_bsp_kshrink_lruvecd.ko`. |

---

## 3. التصنيف (2): Doesn't Matter / Safe to Ignore

- **تسمية `dtbo` في `stage90_package.py` (السطر 190):** السكربت ما زال يطبع `"GT2 stock + charging warm patch (stage60)"` دون ذكر `stage115` (`oplus,plc_support`) — مجرد نص توضيحي غير مؤثر على الصورة الفعلية.
- **مجلد `recovery.img`:** يُنسخ من `v2/40_out/images/recovery.img` كما هو ضمن `PHYSICAL_PARTS` دون حاجة لتعديله من الدونر.

---

## 4. التصنيف (3): الباتشات المخصّصة المطبّقة على GT2 Pro (موثّقة ومفحوصة 100%)

| القسم | الباتش المطبّق | التحقق الفعلي (`--check` / `avbtool`) |
|---|---|---|
| **`boot.img`** | **`WildCustom v3.4 HZ250`** (`5.10.236-android12-WildCustom-v3.4-HZ250`, Full LTO, `lz4` Linux 6.6, KernelSU/SukiSU) | تطابق SHA-256 `2441dfab2104ec31` بين `kernels/wild-510/out/` و`v2/40_out/images/boot.img`؛ **0 أخطاء KMI** (`20,062/20,062` + `45,848/45,848`). |
| **`vendor_boot.img`** | **`stage119_adreno730_uv.py`** — خفض جهد Adreno 730 (Step-1 UV) على 42 مستوى طاقة (`qcom,level`) داخل DTB فوق `vendor_boot` الستوك (مع الحفاظ التام على `vendor_ramdisk` `21,764,525 B` لـ 0 أخطاء KMI!) | `stage119 --check` **PASS** (`42 GPU pwrlevel corners verified at Step-1 UV; AVB verified`). |
| **`dtbo.img`** | **`stage60_charging.py` + `stage115_bypass_charging_dtbo.py`**:<br>1) رفع حدود الشحن الدافئ (`pd/qc_warm=1200 mA`, `warm=1100 mA`, `led_on=500 mA`, `input_led=1500 mA`).<br>2) إضافة `oplus,plc_support` و`qcom,smart_chg_soh_support` في `/fragment@42/__overlay__` لتفعيل Bypass Charging (`PLC`) الدائم وصحة البطارية.<br>3) إعادة توقيع AVB Hash Footer. | `stage115 --check` **PASS** (`total_size=906047; AVB verified`). |

---

## 5. المخاطر والثغرات المخفية المكتشفة (خاصة في `vbmeta*` و`port_builder_app/engine.py`)

| # | الخطورة | المشكلة / الخطر المكتشف بالأدلة | التوصية / الحل |
|---|---|---|---|
| **1** | **عالية (HIGH)** | **ملفات `vbmeta.img`, `vbmeta_system.img`, `vbmeta_vendor.img` في `40_out` تحمل `Flags: 0x0` (تفعيل AVB + dm-verity الستوك!):**<br>السكربتات `stage90_package.py` و`package_1702.py` و`port_builder_app/engine.py` تضمّن `vbmeta*.img` الستوك كما هي (`Flags: 0x0`) وتفلّشها داخل ملف ZIP. هذا يمسح أي تعطيل سابق (`flags=0x3` من `fastboot --disable-verity --disable-verification`) عند كل تفليش! ورغم أن البوتلودر المفتوح يتجاوز بعض فحوصات AVB، فإن تفليش `vbmeta` بـ `Flags: 0x0` فوق بارتشنات معدّلة (`system`/`my_product`/`boot`/`dtbo`) يعرّض المستخدم لـ **dm-verity bootloop** على السلوات النظيفة إذا لم يعِد تنفيذ `fastboot --disable-verity --disable-verification` يدوياً. | إنشاء/حفظ نسخة `vbmeta.img` معدّلة بـ `Flags: 0x3` (`avbtool make_vbmeta_image --flags 3` أو تعديل البايت `123` إلى `0x03`) — أو على الأقل تحذير المستخدم/توفير خيار `Disable AVB/dm-verity (flags=0x3)` في `port_builder_app`. |
| **2** | **عالية (HIGH)** | **غياب تام لأي بوابة تحقق (Preflight Gate) للأقسام الفيزيائية في `port_builder_app/engine.py`!**<br>دالة `run_preflight_checks()` في `engine.py` تفحص الأقسام المنطقية فقط، بينما تنسخ `PHYSICAL_PARTS` (`boot`, `vendor_boot`, `dtbo`, `vbmeta*`) عمياءً من `base_port_out_images` دون التحقق من:<br>1) أن `vendor_boot.img` ليس نسخة `device_backup/vendor_boot_a.img` المكسورة (63 CRC mismatch في `tp_*` → موت التاتش، `KNOWN_PITFALLS.md #3`).<br>2) وجود `VNDRBOOT` header و`ANDROID!` header و`AVBf` footer الصحيح لـ `boot`/`vendor_boot`/`dtbo`.<br>3) وجود `stage115` (`oplus,plc_support`) في `dtbo.img` وعدم خلط `boot.img` من دونر OP16. | إضافة **3 بوابات Preflight جديدة** في `port_builder_app/engine.py`:<br>- `Physical Images Present & Valid Headers` (`boot` = `ANDROID!`, `vendor_boot` = `VNDRBOOT`, `dtbo` = `0xd7b7ab1e` + `AVBf`).<br>- `Vendor Boot KMI Guard` (رفض `device_backup/vendor_boot_a.img` والتحقق من تطابق حجم `vendor_ramdisk` مع الستوك `21,764,525 B` أو قائمة SHA-256 المعتمدة `746b5edce94b13a2` / `f51dd9549470b461`).<br>- `VBMeta AVB Flags Check` (تنبيه واضح إذا كانت `vbmeta.img` بـ `flags=0x0`). |
| **3** | **منخفضة** | **توقيع `vendor_boot.img` و`dtbo.img` بـ `Algorithm: NONE` (`avbtool 1.3.0`) بينما `boot.img` موقّع بـ `SHA256_RSA4096` (مفتاح مخصّص `2597c218...`) و`vbmeta.img` يربط الثلاثة بمفتاح الستوك `1a386384...`:**<br>هذا طبيعي ومتوقع مع بوتلودر مفتوح، لكنه يؤكد مجدداً أن البورت يعتمد بالكامل على تجاهل البوتلودر المفتوح لتوقيع AVB — وممنوع تماماً محاولة إعادة قفل البوتلودر (`fastboot flashing lock`) وإلا سيدخل الجهاز في Hard Red-State Brick! | توثيق تحذير "ممنوع إعادة قفل البوتلودر" بوضوح في واجهة `port_builder_app` أو ملاحظات الإصدار. |
