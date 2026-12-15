# مراجعة باتشات البورت — OnePlus 16 (PYB110 17.0.1.201) → Realme GT 2 Pro (RMX3301)

**التاريخ:** 2026-12-12 · **النطاق:** `work/*.py` (61 سكربت) + الصور المبنية في `work/out/images` + الشجرة `work/port` + مراجع ستوك GT2 (`work/unpacked/gt2`) والدونور (`work/op16_imgs`, `op16 ota.zip`).

> **تحديث 2026-12-12 (بعد المراجعة):** المستخدم طلب مسح كل باتشات اللوك سكرين/AOD. اتمسح 5 سكربتات من `work/` و`patches/` (P1، P2/P3، lockscreen_brightness، lockscreen_hwc+charging_ota، apply_lockscreen_fixes) + اتحدّثت الفهارس (`audit.tsv/json`, `SHA256SUMS`, READMEs). الخلاصة الفنية محفوظة في `v2/docs/deleted_lockscreen_aod.md`. الأحكام في التقرير ده تاريخية — بتوضح الحالة قبل المسح.

**طريقة المراجعة:** فحص ثابت للكود (AST + py_compile) + مقارنة بايت-بايت بين الشجرة والصور + مقارنة القيم مع ستوك GT2 + تتبّع ملكية الملفات بين السكربتات. **مفيش جهاز متوصل وقت المراجعة**، فأي «صح» هنا ثابت (static) إلا اللي مكتوب عليه live-verified في CHANGELOG.

> الخلاصة: الباتشات **مش غلط في الفكرة**، لكنها **مش نظام**: 4 سياسات مختلفة بتكتب نفس الملفات، والشجرة اللي بتشتغل عليها مش هي اللي اتبنت منها الصور، وآخر بيلد فيه كاميرتين متعارضتين. مش هنصلّح فوقهم — هنعيد بناء طبقة الباتشات كـ pipeline واحد.

---

## 1) أهم اكتشاف: الشجرة ≠ الصور (وده سبب معظم «المشاكل»)

مقارنة SHA-256 لأهم الملفات: الشجرة (`work/port`) مقابل الصور المبنية (`work/out/images`) مقابل الدونور:

| الملف | الشجرة | الصورة | الحكم |
|---|---|---|---|
| `my_product/build.prop` | `08210bab…` | `335564e5…` | **مختلف** |
| `my_product/…/feature_common_com.android.systemui.xml` (FP blind unlock) | **مش موجود** | `4b0fd5dc…` | **في الصورة بس** |
| `my_stock/etc/extension/feature_aod.xml` | **مش موجود** | `c5aeb039…` | **في الصورة بس** |
| `my_stock/etc/extension/com.oplus.app-features.xml` | `4314f2d2…` | `26bf1017…` | **مختلف** |
| `my_region/build.prop` | `eb302566…` | `123c1ea9…` | **مختلف** |
| `my_manifest/build.prop` | `aa9af787…` | `13e0c62b…` | **مختلف** |
| `display_brightness_config_samsung1024.xml` | `364e4c9e…` (`min="827"`) | `dc233f40…` (`min="100"`) | **مختلف** |
| `sensors.ssc.so` / `surfaceflinger` / charger V12 / APEXات الكاميرا | = | = | متطابق |

**الفروق الفعلية في `my_product/build.prop` (شجرة ← صورة):**

| key | الشجرة | الصورة (آخر بيلد) | ستوك GT2 |
|---|---|---|---|
| `persist.brightness.apollo.usehwc` | `1` | `0` | (مش موجود) |
| `ro.oplus.display.brightness.apollo.ys` | يبدأ `827` | يبدأ `4` | يبدأ `4` |
| `ro.oplus.display.brightness.min_settings.rm` | (مش موجود) | `1,2,25,4.0,2.5#0` | `1,2,25,4.0,2.5#0` |
| `ro.oplus.display.brightness.normal_min_brightness` | `20` | (مش موجود) | (مش موجود) |
| `persist.oplus.display.surfaceflinger.screenshot.cwb` | `1` | `0` | — |
| `persist.vendor.fingerprint.sensor_type=optical` | (مش موجود) | موجود | — |
| `my_region.type` (في my_region/my_manifest) | `CN_all` | `EUEX_all` | `EUEX_all` |

**المعنى:** آخر ZIP (اللي اتمسح) اتبنى من حالة، وبعدين `revert_session_to_stock.py` رجّع الشجرة لحالة أقدم. أي إعادة بناء من الشجرة دلوقتي هترجع `CN_all` + `min=827` + تفقد P1 (blind unlock + AOD host) — يعني نفس المشاكل ترجع. **القاعدة الجديدة: مصدر الحقيقة = الصور/المصادر الخام، مش الشجرة.**

---

## 2) التعارضات المؤكدة (لازم قرار واحد لكل واحدة)

### 2.1 كاميرتين في نفس البيلد — ❌
- `my_product/app/OplusCamera/OplusCamera.apk` = **7.006.123** (`d048384e…`) — نفس الكاميرا اللي في بورت 155.
- `odm/apex/` فيه **3 APEXات** كاميرا: `com.oplus.camera.app.apex` (7.012.185) + `com.oplus.camera.aps.apex` + `com.oplus.camera.aps.algo.library.apex`.
- CHANGELOG §14 يقول إنه **اتلغى** (الكاميرا الجديدة فشلت: GT2 HAL بيصنّف الكاميرا 3 كـ`rear_microscope` type 19، والـSDK الجديد عايز `rear_tele` type 6 → `PREVIEW_CONFIG_FAILED 10002`). لكن §15 «tree-integrity restore» رجّع الـ3 APEXات لـodm تاني.
- النتيجة: نفس الـpackage له نسختين + JNI/SDK متعارضين، والـODM بيحمّل APEX قد يفشل/يتعارض مع الـAPK.
- **القرار:** كاميرا واحدة. الترشيح: ستوك GT2 `5.020.849` (`91932805…`, جاهزة في `_audit/final/my_product`) كأساس، وبعد استقرار النظام نجرّب 7.006 كمرحلة اختيارية.

### 2.2 السطوع — 4 سياسات على نفس الملفات — ❌
| السكربت | جدول البانل | `apollo.ys` | `normal_min` | `min_settings.rm` | `usehwc` |
|---|---|---|---|---|---|
| `rebase_1701_my_product.py` | — | يرفع الكل لـ`≥827` | `20` | يشيله | `1` |
| `rebuild_1701_display.py` | — | `≥827` | `20` | يشيله | `1` |
| `fix_panel_brightness_stock_align.py` | ستوك `min="4"` | ستوك | يشيله | يضيفه | `1` |
| `fix_slider_min8.py` | `min="8"` | — | — | — | — |
| `port_155_display_camera.py` | `min="100"` | ستوك | — | — | `0` |
| `bake_fp_display_into_rom.py` | — | — | — | — | `0` |

**اللي في الصورة فعلًا:** جدول `min=100` + `apollo.ys` يبدأ من `4` + `min_settings.rm` موجود + overlay السلايدر `config_screenBrightnessSettingMinimumFloat = 8/8191` + `usehwc=0`.
**النتيجة العملية:** السلايدر بيقول أدنى قيمة = 8، بس الجدول بيقص عند 100 → أول جزء من السلايدر ميّت / قفزة. و`usehwc=0` عكس اللي مكتوب في §11/§12 إنه `1`.
**القرار:** قيمة واحدة للسلايدر والجدول مع بعض (ترشيح: `8`) + `usehwc` واحد (ترشيح: `1` زي السياسة الموثقة) + منع أي سكربت تاني من لمسهم.

### 2.3 الريجن — ❌
- ستوك GT2 (`work/unpacked/gt2/my_region/build.prop`) = `EUEX_all`.
- الصورة = `EUEX_all` ✅، الشجرة = `CN_all` ❌، و`fix_region_and_chg_usb.py` + `revert_session_to_stock.py` بيرجّعوا `CN_all`.
- لازم الريجن يتحدد في **الأساس** (مرة واحدة) مش كباتش لاحق.

### 2.4 `persist.brightness.apollo` — ⚠️
ستوك GT2 = `1` (Apollo شغال)، لكن البورت بيحطه `0` لأن SurfaceFlinger الدونور بيرفض transact `99992` (`SecurityException` + soft bootloop، موثق §11). ده **مبرر**، بس لازم يتكتب كـ«قيد بورت» في الأساس مع تعليق، مش يتغيّر من 5 سكربتات.

### 2.5 `screenshot.cwb` — ⚠️
- `fix_vrr_dark_snap.py` (155) بيشترط `persist.oplus.display.surfaceflinger.screenshot.cwb=1` وبيعمل assert.
- `fix_panel_brightness_stock_align.py` + آخر صورة = `0`.
- مش متأكد مين الصح لـ201؛ لازم يتحدد من سلوك DPU CWB على GT2، مش بالوراثة من 155.

---

## 3) سكربتات مكسورة/خطر

| السكربت | المشكلة | الدليل |
|---|---|---|
| `port_charger_hal_v12.py` | بيعمل assert على `work/camera_aps_ref/vendor.oplus.hardware.osense.client-V1-ndk.so` — الفولدر **مش موجود** | `ls work/camera_aps_ref` = No such file |
| **28 سكربت** بيشاوروا على ZIP **155 محذوف** | منهم 6 في سلسلة 201 (`apply_final_audit_fixes`, `apply_audit_fixes`, `apply_lockscreen_fixes`, `fix_all_modes_pack`, `build_ofox_a17`, `fix_5ghz_band1_and_480dp`) والباقي legacy/import | `ColorOS17.0.0.155_RMX3301_GT2Pro_Port.zip` مش موجود |
| سكربتات 201 اللي بتحدّث الـZIP بتفشل | `port_155_display_camera.py`, `restore_old_camera_155.py`, `fix_panel_brightness_stock_align.py`, `fix_slider_min8.py` … كلهم `assert FLASH_ZIP.is_file()` | ملف `ColorOS17.0.1.201_RMX3301_GT2Pro_Port.zip` نفسه **اتمسح** (الـsymlink في `flash_kit_v1.22` بقى مكسور) |
| `revert_session_to_stock.py` | أداة جلسة مؤقتة (بترجّع الشجرة لحالة 11 ديسمبر) — وجودها وسط الباتشات خطر، وأي تشغيل بالترتيب الغلط بيلغي P1/P2 | docstring + timestamps (17:56 بعد بناء 17:17) |
| `fix_p2_p3_lockscreen_aod_hal.py` | جزء نقل RROs لـ`product/overlay` **اتعكس** بـ`revert_fp_rros_to_my_product.py`؛ الجزءين لازم ما يتشغلوش مع بعض | تعليق السكربت + CHANGELOG P3.7 revert |
| `port_155_display_camera.py` | بيجيب `min="100"` وكاميرا 155 (`7.006.123`) كحالة نهائية — بيصفّر سياسة الستوك اللي `fix_panel_brightness_stock_align` لسه مطبّقها | قيمة الصورة `min=100` |
| `bake_fp_display_into_rom.py` | بيحط `usehwc=0` (عكس `1` في policy) وبيعدّل موديول KSU من جوه ROM patch | فرق الشجرة/الصورة |
| `fix_sf_fod_boost.py` | patch بايتات في `surfaceflinger` — صح اتجاهًا بس لازم hash-pin + يتطبّق على الصورة نفسها، مش على شجرة فيها symlinks مطلقة | SF في الصورة `6b839a3f…` ≠ الدونور `d9c650d0…` |

---

## 4) الكيرنل والموديولات (خطر إضافي)

- `boot.img` = `5.10.236-android12-WildCustom-v3.3-HZ250` (بناء 11 ديسمبر) ✅
- `vendor_boot.img` = **27 نوفمبر**، `vendor_dlkm.img` = **8 ديسمبر** → أقدم من الكيرنل.
- `msm_drm.ko` نفسه بتاريخ 8 ديسمبر.
- داخل `vendor_dlkm.img`: **373 موديول** vermagic `5.10.236-gki-g0b92723d0f5a` + **4 موديولات** vermagic `5.10.226-gki-g71ee45326d4b`:
  `oplus_chg.ko`, `oplus_chg_symbol.ko`, `oplus_chg_v2.ko`, `ufcs_class.ko` (موديولات الشحن!).
- مع `CONFIG_MODVERSIONS` الكيرنل بيقارن CRC بعد أول مسافة، فممكن تحمّل، **بس** دي مخاطرة ومصدرها غير موثق، ووظيفتها حرجة (الشحن).
- **المطلوب في v2:** بناء مجموعة موديولات واحدة من نفس شجرة الكيرنل + التحقق من vermagic/CRC + `vendor_boot`/`vendor_dlkm` من نفس البناء.

---

## 5) حكم على كل سكربت (201 = اللي يهمنا)

### ✅ سليم مبدئيًا (يتحوّل لـstage)
| السكربت | ليه |
|---|---|
| `fix_p1_lockscreen_aod_region.py` | المفاتيح/الملفات موجودة فعلًا في ستوك GT2 (`feature_common…` فيه `disable_fp_blind_unlock`، `my_stock/…/feature_aod.xml` موجود، الريجن `EUEX_all`) + live-verified في CHANGELOG |
| `fix_panel_brightness_stock_align.py` | بيقارن صح مع ستوك GT2 (`min=4`, `min_settings.rm`, `apollo.ys` ستوك, `normal_min` محذوف) — بس لازم يكون **المالك الوحيد** للسطوع |
| `fix_sensors_ssc_stock.py` | `vendor` لازم يبقى ستوك GT2 (`sensors.ssc.so` 851KB مش 860KB الدونور) — منطق سليم |
| `port_charger_hal_v12.py` | live-verified (service running, libc++ من odm، thermal من `216AC/`) — بس يتصلح الـassert |
| `add_fp_brightness_overlays.py` + `add_fp_framework_overlay_product.py` | `my_product/overlay` مش متقراءة (متأكد on-device) → الحل في `product/overlay` صح؛ بس قيمة `min` لازم تتوحد |
| `fix_sf_fod_boost.py` | الاتجاه صح (تعطيل FP boost مع إبقاء handshake)، لكن يتعمل كـpatch مثبّت بالـhash |
| `fix_p2_p3` (جزء `panoramic_aod=false` بس) | ستوك GT2 مفيهوش الميزة — متوافق |
| `revert_fp_rros_to_my_product.py` | السلوك صح، لكنه «تراجع» مش patch → يتشال من الـpipeline تمامًا |

### ❌ غلط / لازم يتفكك
| السكربت | المشكلة |
|---|---|
| `port_155_display_camera.py` | بيخلط شاشة 155 (`min=100`) + كاميرا 155 في 201. يتفكك: نقل configs شاشة فقط، بدون كاميرا |
| `bake_fp_display_into_rom.py` | `usehwc=0` ضد السياسة؛ بيلمس موديول KSU (خارج نطاق ROM) |
| `rebuild_1701_display.py` | مكرر لـ`fix_panel_brightness_stock_align` بقيم متعارضة (`827`/`20`) |
| `rebase_1701_my_product.py` | المرجع الأساسي، لكنه **مصدر** قيم `827`/`normal_min=20`/`usehwc=1`/`cwb=1` اللي بتتعارض مع مراحل تانية — لازم يتصحح لستوك |
| `fix_slider_min8.py` | قرار مستخدم، مش «إصلاح»؛ يتدمج في مرحلة السطوع بقيمة واحدة |
| `restore_old_camera_155.py` | اسمه مضلل؛ هو استرجاع كاميرا ستوك GT2 5.020.849. يتسمى `camera_stock` |
| `fix_p2_p3_lockscreen_aod_hal.py` | جزء RRO relocation اتعكس — يتشال منه |

### ⚠️ 201_needs_fix (6) — مش قابلة للتشغيل حاليًا
كلها بتستورد `FLASH_ZIP` من `apply_final_audit_fixes.py` = ZIP 155 محذوف: `fix_lockscreen_hwc_and_charging_ota`, `fix_powerbank_charging_speed`, `fix_screenshot_speed`, `apply_pure_battery_gains`, `fix_vdlkm_and_oplus_audit`, `fix_cpu_uclamp_option12`. تتصنّف من جديد: إما تندمج في مرحلة، أو تتشال.

### 🕰️ 155_legacy (31) — خارج v2
كلها بتعدّل شجرة 155 أو بتستورد منها. **مش هتتشغل**، لكن فيها معرفة (شحن/باور بانك/USB-C/5GHz/BT/NFC/لاونشر/تورch) لازم تُعاد كتابتها من أول وجديد على 201 بدل استنساخها — لأن قيم 155 (`min=608`, `min=100`, props) غلط على 201.

---

## 6) اللي ناقص أصلًا (مفيش باتش ليه)

| المجال | الحالة |
|---|---|
| Telephony/Region | باتشات 155 بس؛ مفيش تحويل CN→EU لمنطق `telephony`/`incallui`/`telecom`/APN/CarrierConfig |
| Wi-Fi / BT / GNSS | باتشات 155 (`fix_bt_stability_and_coex`, hotspot 5GHz)؛ مفيش شيء محقق على 201 |
| Audio | `port_odm_vendor.py` فيه `make_fixed_audio_policy` لكن مفيش تحقق على 201 |
| NFC | `upgrade_round2.py` (155) فقط |
| Sensors | `sensors.ssc.so` فقط؛ مفيش تحقق من باقي الـHAL/calibration |
| Haptics | مفيش (aw8697 في vendor) |
| Thermal | شحن فقط (`216AC/charging_thermal_config_default.txt`)؛ مفيش thermal profiles للنظام |
| AVB/vbmeta | مفيش توقيع/تحقق؛ الصور المعدّلة بتتفلش مع تعطيل التحقق |
| Super layout | مفيش تحقق من group sizes/fstab، بس ميزانية في build script |
| First boot | مفيش مرحلة dexopt/APEX activation/overlay scan/permission whitelist |
| GMS/Play | مش واضح إنه موجود أصلًا |

---

## 7) الشكل الجديد المقترح (v2)

**قواعد:**
1. مصدر الحقيقة = `op16 ota.zip` (خام) + `realme gt2pro ota stock.zip` (خام)، ومفيش تعديل يدوي في شجرة بعد البناء.
2. **ملف واحد = مالك واحد.** لو ملف بيتلمس من أكتر من stage → يتعمد على merge واحد في الأساس.
3. كل stage: `precondition → patch → verify → rollback`، ونتيجته تتسجل في `STATE.json` (hash + تاريخ + build id).
4. ممنوع أي stage يعدّل موديول KSU، أو يعتمد على ZIP قديم.

**المراحل:**
| # | Stage | الملفات اللي بيملكها | فحص القبول |
|---|---|---|---|
| 0 | `00_inputs` | — | hash + payload metadata + ميزانية super |
| 1 | `10_base` | كل الـ17 partition (مصدر كل واحد) | fsck + UUID + budget |
| 2 | `20_boot` | boot/vendor_boot/dtbo/vendor_dlkm/vbmeta | إقلاع + `uname` + `lsmod` كامل |
| 3 | `30_display_brightness` | `samsung1024`, `min_settings.rm`, `apollo.ys`, `normal_min`, `usehwc`, overlay float | سياسة واحدة + اختبار سلايدر |
| 4 | `40_fingerprint_aod` | FP blind unlock, feature_aod, RROs في `product/overlay`, SF patch | فتحة واحدة + مفيش دوم لاير |
| 5 | `50_region` | my_region/my_manifest + telephony/APN | `EUEX_all` + شبكة |
| 6 | `60_charging` | odm V12 + thermal + libc++/stats | service running + شحن |
| 7 | `70_camera` | كاميرا واحدة + JNI/SDK | معاينة + تصوير |
| 8 | `80_audio_conn` | audio policy, wifi/bt/gnss/nfc/haptics | اختبار وظيفي |
| 9 | `90_package` | ZIP + SHA + verify script | تثبيت كامل من الصفر |

---

## 8) قرارات محتاجة منك قبل ما نبدأ

1. **أدنى سطوع:** ستوك 4 / 8 / 155's 100؟ (ترشيح: **8**، ويتم توحيده مع overlay).
2. **الكاميرا:** ستوك GT2 5.020.849 (أأمن) ولا 155 7.006 (أحدث، مجرّبة في 155)؟
3. **الريجن:** EUEX_all (زي ستوك GT2) — أأكد؟
4. **المساحة:** في 23 GiB فاضية بس. محتاجين ~20 GiB لبناء نظيف. أوافق على مسح: `work/port155` (6.1G) + `work/out_zst` (6.4G) + `work/out/images` بعد أرشفة (9.2G) + `work/stock_extract` (7G)? و`work/s918b_port` (17G) مشروع تاني — مش هلمسه غير بإذنك.

---

## 9) ملاحظات أمانة

- المراجعة ثابتة (بدون جهاز)؛ أي «صح» هو استدلال من ستوك GT2 + الصور + CHANGELOG، مش اختبار حي جديد.
- `patches/compat/audit.tsv` القديم بيصنّف «الشكل» (155/201/مسار)، مش الصحة — استخدمته كمدخل، وصححت الأحكام هنا.
- CHANGELOG فيه إدعاءات live-verified كتير؛ صدّقتها كما هي، لكن اللي في §15 (رجوع APEXات الكاميرا) **يناقضها** بوضوح.
