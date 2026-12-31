# توثيق الإضافات والتحسينات المنقولة من `pipa-cos17-port`

توثيق كامل لكل التحسينات، الخصائص، السكربتات، وأدوات الصيانة التي تم أخذها وتكييفها من مشروع **[Stefan-Atanasov/pipa-cos17-port](https://github.com/Stefan-Atanasov/pipa-cos17-port)** (بورت ColorOS 17 لجهاز Xiaomi Pad 6) وتطبيقها على بورت **Realme GT 2 Pro (`RMX3301` — ColorOS 17.0.2)**.

> **المبدأ الأساسي في الاختيار:** تجنّب أي شيمات (HAL Shims) أو إصلاحات خاصة بعتاد Xiaomi (`SM8250`/MIUI vendor/القلم/الكيبورد)، والاعتماد فقط على تحسينات **ColorOS 17 / SurfaceFlinger / Wi-Fi / BT / Memory / Telemetry / أدوات الهندسة العكسية** المفيدة والمتوافقة مع `RMX3301`.

---

## 1. جدول الملخص والتعديلات المطبّقة

| # | الميزة / التحسين | المصدر في `pipa` | الملفات المعدّلة محلياً | الفائدة التقنية |
|---|---|---|---|---|
| 1 | منع `SurfaceFlinger` من سحب فريمات GPU غير مكتملة | `99-c6-oplus-no-unsignaled-latch.sh` (BUGS 265) | `v2/30_tree/product/etc/build.prop`<br>`v2/scripts/port_1702/build_1702_trees.py`<br>`port_builder_app/engine.py` | إيقاف `oplus.debug.sf.latch_unsignaled=0` يمنع انتظار `kgsl` على فريمات التطبيق غير المنتهية ويقلل التقطيع اللحظي (hitches) عند فتح/قفل التطبيقات. |
| 2 | تعطيل مهام صيانة التخزين غير المدعومة (`CompressDedup` & `TurboPocket`) | `77-4x-defrag-no-dedup.sh` | `v2/30_tree/product/etc/build.prop`<br>`v2/scripts/port_1702/build_1702_trees.py`<br>`port_builder_app/engine.py` | يمنع `oplus_defrag` أثناء idle maintenance من عمل مسح MD5 وفحص ioctls خاصة بكيرنل OPPO/UFS غير موجودة في كيرنل GT2 Pro (مع إبقاء `F2FS` file defrag شغالاً). |
| 3 | مشاركة صوت البلوتوث لسماعتين معاً (`Audio Sharing`) | `99-6e-bt-audio-sharing.sh` (BUGS 90) | `v2/30_tree/product/etc/build.prop`<br>`v2/scripts/port_1702/build_1702_trees.py`<br>`port_builder_app/engine.py` | إظهار وتشغيل ميزة مشاركة الصوت لسماعتي A2DP في منتقي الوسائط via `ro.oplus.audio.support.audio_sharing=true`. |
| 4 | تسريع Wi-Fi المزدوج (`Dual Wi-Fi / Dual STA`) | `99-9a-dual-wifi.sh` (BUGS 173) | `v2/30_tree/my_product/etc/extension/com.oplus.oplus-feature.xml`<br>`v2/30_tree/system_ext/etc/sys_wifi_par_config_list.xml`<br>`build_1702_trees.py`, `engine.py` | تفعيل `oplus.software.wlan.dual_sta` وإضافة `com.android.chrome` و`com.android.vending` لقوائم التطبيقات المدعومة (2.4GHz + 5GHz معاً). |
| 5 | إضافة خيار "أبداً" (`Never`) في مهلة إطفاء الشاشة | `99-6o-never-timeout.sh` | `v2/30_tree/my_product/etc/extension/com.oplus.oplus-feature.xml`<br>`v2/30_tree/my_product/etc/extension/com.oplus.app-features.xml`<br>`build_1702_trees.py`, `engine.py` | إتاحة خيار `Never` (24 ساعة) في `Settings > Display > Auto screen off`. *(تنبيه AMOLED بالأسفل)* |
| 6 | إبعاد `kswapd` عن الـ Prime Core (`CPU 7`) | `20-2r-kswapd-pen-once.sh` + `service.sh` | `v2/30_tree/system_ext/bin/gt2pro_runtime.sh`<br>`v2/50_patches/bake_src/gt2pro_runtime.sh` | تثبيت كل خيوط `kswapd*` على الأنوية `0-6` (`taskset -p 7f`) حتى لا يسرق ضغط ZRAM/Hybridswap نواة الـ Prime (`cpu7`) من اللانشر والألعاب. |
| 7 | تجميع AOT (`speed`) لتطبيقات الواجهة مرة واحدة لكل بناء | `16-2n-ux-speed-compile.sh` + `78-4y-speed-compile-check.sh` | `v2/30_tree/system_ext/bin/gt2pro_runtime.sh`<br>`v2/50_patches/bake_src/gt2pro_runtime.sh`<br>`v2/scripts/port_1702/post_flash_setup.sh` | تنفيذ `cmd package compile -m speed -f` لـ `com.android.systemui` و`com.android.launcher` و`com.android.settings` بجانب `com.oplus.camera` في الخلفية مرة واحدة لكل Build ID. |
| 8 | تعطيل إعلانات Privacy Sandbox + تأكيد إزالة `DCS` | `99-a1-no-telemetry-ads.sh` | `gt2pro_runtime.sh`<br>`v2/scripts/port_1702/post_flash_setup.sh` | تعطيل `com.android.adservices.api` مرة واحدة لكل بناء (قابل للاسترجاع)، مع استمرار حذف `my_stock/priv-app/DCS` (`com.oplus.statistics.rom`) تلقائياً من شجرة البناء. |
| 9 | أداة تعديل الـ APK مع الحفاظ على توقيع OPPO الأصلي | `maintainer/capsule-left/repack_keep_sigblock.py` | `v2/scripts/tools/repack_keep_sigblock.py` | استبدال ملفات DEX/موارد داخل APKs النظام على بارتشن read-only مع إبقاء `APK Sig Block 42` الأصلي بدون كسر `u:r:platform_app`. |
| 10 | طقم أدوات تدقيق خصائص ومميزات ColorOS (`featureaudit`) | `maintainer/featureaudit/*` | `v2/scripts/tools/featureaudit/{prop_scan,settings_walk,callsites,dexdump2smali,prioritize}.py` | مسح آلي لمقارنة خصائص `vendor`/`odm`/`my_product` وخصائص `Settings` عند الترقية لأي دونر جديد (مثل `17.0.2` → `17.0.3`). |

---

## 2. التفاصيل الدقيقة لكل تعديل وقابلية التراجع

### أ. خصائص `product/etc/build.prop`
أُضيفت الخصائص التالية إلى `v2/30_tree/product/etc/build.prop` وتم ربطها تلقائياً داخل `step_product()` في `v2/scripts/port_1702/build_1702_trees.py` ومرحلة `[5/6] product` في `port_builder_app/engine.py`:

```prop
oplus.debug.sf.latch_unsignaled=0
persist.sys.oplus.disableCompressDedup=1
persist.sys.oplus.disableTurboPocket=1
ro.oplus.audio.support.audio_sharing=true
```

- **التراجع:** احذف أي سطر من هذه الأسطر من `product/etc/build.prop` (أو عدّل القيم في `build_1702_trees.py` و`engine.py`).

### ب. مميزات `my_product` و`Dual Wi-Fi` في `system_ext`
1. `v2/30_tree/my_product/etc/extension/com.oplus.oplus-feature.xml`:
   - `<oplus-feature name="oplus.software.wlan.dual_sta"/>`
   - `<oplus-feature name="oplus.software.screen_off_never_support"/>`
2. `v2/30_tree/my_product/etc/extension/com.oplus.app-features.xml`:
   - `<app_feature name="com.android.settings.show_never_timeout" args="boolean:true"/>`
3. `v2/30_tree/system_ext/etc/sys_wifi_par_config_list.xml`:
   - إضافة `,com.android.chrome` إلى `<NETWORK_DUAL_STA_APPS_EXP>`
   - إضافة `,com.android.vending` إلى `<NETWORK_DUAL_STA_DOWNLOAD_APPS>`

> [!WARNING]
> **تنبيه خاص بشاشة LTPO AMOLED على GT 2 Pro:** تفعيل خيار `Never` (24 ساعة) يضيف الاختيار داخل الإعدادات **دون تغيير المهلة الافتراضية** (تبقى كما هي). تجنّب ترك الشاشة على `Never` لفترة طويلة على محتوى ثابت لتفادي الاحتراق (burn-in).

### ج. سكربت التشغيل (`gt2pro_runtime.sh`) وسكربت ما بعد الفلاش (`post_flash_setup.sh`)
- **في كل إقلاع (`gt2pro_runtime.sh`):**
  - يتم البحث عن كل `/proc/[0-9]*/comm` المطابقة لـ `kswapd*` وتنفيذ `taskset -p 7f "$p"` لقصرها على أنوية `0-6` (بدلاً من نوى `0-7` بما فيها Prime CPU 7).
- **مرة واحدة لكل إصدار روم (`$STATE_DIR/pipa_adoptions_ver`):**
  - تعطيل `com.android.adservices.api` عبر `pm disable-user --user 0 com.android.adservices.api`.
  - عمل AOT compilation (`cmd package compile -m speed -f`) في الخلفية لـ:
    - `com.android.systemui`
    - `com.android.launcher`
    - `com.android.settings`
    - *(بالإضافة إلى `com.oplus.camera` الموجود مسبقاً بختم `cam_speed_ver`)*

- **للتراجع عن تعطيل إعلانات Privacy Sandbox على الهاتف الحي:**
  ```bash
  adb shell su -c "pm enable com.android.adservices.api"
  ```

---

## 3. أوامر التحقق الحي عبر ADB بعد التفليش

```bash
# 1. التحقق من خصائص product الجديدة
adb shell getprop oplus.debug.sf.latch_unsignaled        # المتوقع: 0
adb shell getprop persist.sys.oplus.disableCompressDedup # المتوقع: 1
adb shell getprop persist.sys.oplus.disableTurboPocket   # المتوقع: 1
adb shell getprop ro.oplus.audio.support.audio_sharing   # المتوقع: true

# 2. التحقق من تفعيل Dual Wi-Fi و Never Screen Off
adb shell pm has-feature oplus.software.wlan.dual_sta              # المتوقع: true
adb shell pm has-feature oplus.software.screen_off_never_support   # المتوقع: true
adb shell dumpsys wifi | grep -i "STA + STA"

# 3. التحقق من تثبيت kswapd بعيداً عن Prime Core (CPU 7 -> mask 7f)
adb shell "su -c 'for p in \$(pgrep kswapd); do echo -n \"\$p: \"; taskset -p \$p; done'"
# المتوقع: current affinity mask: 7f

# 4. التحقق من حالة Privacy Sandbox AdServices وختم AOT Speed Compile
adb shell pm list packages -d | grep adservices
adb shell su -c "cat /data/local/tmp/gt2pro_tweaks/pipa_adoptions_ver"
adb shell dumpsys package com.android.systemui | grep -E "status=|reason=" | head -n 5
adb shell dumpsys package com.android.launcher | grep -E "status=|reason=" | head -n 5

# 5. التحقق من App Market / SAU ومزايا ذكاء المعرض وباتشات تطبيقات النظام والـ PropSpoof
adb shell pm list packages | grep -E "heytap.market|oplus.sau|heytap.themestore"
adb shell dumpsys package com.oplus.sau | grep versionCode
# المتوقع: versionCode=179990xx (يبقى الباتش محمياً من الاستبدال الذاتي)
adb shell pm has-feature com.google.android.apps.photos.NEXUS_PRELOAD
# المتوقع: true
adb logcat -d | grep -E "Gt2AppIdentity|NightModeUtils|preInflate|EncryptOrDecryptUtil" || true
# المتوقع: ظهور Gt2AppIdentity عند فتح الصور/الألعاب، وعدم وجود StackOverflowError في Contacts

# 6. التحقق من عدم وجود كراشات
adb logcat -b crash -d
```

---

## 4. كيفية استخدام الأدوات المستوردة عند تحديثات الدونر القادمة

### أ. تعديل APK نظام مع إبقاء توقيع OPPO (`repack_keep_sigblock.py`)
مفيد لو احتجت تعديل `classes*.dex` داخل `SystemUI.apk` أو `OplusLauncher` أو `Settings.apk` دون تغيير التوقيع الذي يكسر `u:r:platform_app` (راجع `OP16_1702_PORT_NOTES.md #4`).
تم تعديل الدالة `find_zipalign()` في `/run/media/eslam/linux/rom/v2/scripts/tools/repack_keep_sigblock.py` لتجد `zipalign` تلقائياً في `/run/media/eslam/linux/rom/tools/android-build/build-tools/`.

```bash
python3 /run/media/eslam/linux/rom/v2/scripts/tools/repack_keep_sigblock.py \
  IN.apk OUT.apk classes2.dex=/tmp/patched_classes2.dex
```
> **ملاحظة:** هذه التقنية صالحة فقط للتطبيقات الموجودة على بارتشنات نظام read-only (`system` / `system_ext` / `product` / `my_product` / `my_stock/app` أو `priv-app`)، ولا تصلح لتطبيقات `del-app` لأن أندرويد يتحقق من الـ digest الخاص بها.

### ب. طقم `featureaudit` لاكتشاف الفجوات في أي دونر جديد (`17.0.3+`)
المسار: `/run/media/eslam/linux/rom/v2/scripts/tools/featureaudit/`
- `prop_scan.py`: يفحص الـ DEX/APKs في الشجرة لاستخراج خصائص `ro.` / `persist.` / `oplus.` المقروءة والمفقودة في شجرة البورت.
- `settings_walk.py`: يتتبع صفحات `Settings.apk` والـ controllers لمعرفة لماذا يختفي أو يظهر خيار معين.
- `callsites.py` و`dexdump2smali.py` و`prioritize.py`: لتتبع مواضع الاستدعاء وترتيب الأولويات.

---

## 5. ما تم استبعاده عمداً (لا تنقله لـ GT 2 Pro)

1. **`ro.hwui.use_vulkan=true` (`99-c9`):** مرفوض لأن التفعيل الكامل لـ HWUI Vulkan يسبب خطوطاً خضراء في تشغيل فيديو AV1 (مثل Facebook Reels) على Adreno 730؛ راجع `PERFORMANCE_AUDIT.md`. البورت يعتمد `SkiaGL` للواجهة مع Vulkan للألعاب.
2. **باتشات الـ HAL Shims (`chargershim`, `cryptoeng`, `touchshim`, `halshims`, `aecshim`, `dolby-eq`):** خاصة بفيندور Xiaomi (`pipa`)؛ `RMX3301` يمتلك فيندور OPLUS أصلياً وتطبيق `ColorLab` متكامل.
3. **الباتش الثنائي لـ `surfaceflinger` (`99-d3`):** مخصص لـ HIDL 2.4 composer على SM8250 بدون `ExpectedPresentTime`.
4. **تعديلات التابلت والقلم والكيبورد وحجم الشاشة Low-res.**

---

## 6. أفكار اختيارية للتجربة مستقبلاً

- **اختبار A/B لـ `debug.sf.disable_backpressure` (`99-c7`):** حالياً مضبوطة على `1` في `vendor/build.prop` (مثل ستوك GT2). في `pipa` وجدوا أن `0` يقلل تأخر سلاسل الإطارات (late chains). يمكن اختبارها بـ `resetprop` + قياس `dumpsys SurfaceFlinger` قبل اعتمادها.
- **تسريع Circle to Search من `800ms` إلى `600ms` (`75-4v`):** يمكن تطبيقه على `OplusLauncher` و`SystemUI` باستخدام `repack_keep_sigblock.py`.
- **تزييف هوية التطبيقات داخل `framework.jar` بدون LSPosed (`42-3o` + `43-3p`):** لإعطاء Google Photos ميزة `NEXUS_PRELOAD` أو رفع فريمات الألعاب بدون الحاجة لتفعيل LSPosed.
- **إيقاف موديولات KernelSU تلقائياً أثناء A/B OTA (`99-a5` + `99-a9`):** مفيد إذا تم تطوير `ColorLab` مستقبلاً لتثبيت تحديثات OTA كاملة عبر `update_engine`.

---

## 7. التحكم من واجهة برنامج بناء البورت (`port_builder_app`)

تم ربط جميع التحسينات الـ 13 كخيارات قابلة للتشغيل أو الإيقاف من واجهة **GT2 Pro ColorOS Port Builder** ([engine.py](file:///run/media/eslam/linux/rom/v2/port_builder_app/engine.py) و[app.js](file:///run/media/eslam/linux/rom/v2/port_builder_app/static/app.js))، وعند إلغاء أي خيار يقوم المحرك بإزالة آثاره تلقائياً من الشجرة الناتجة حتى عند النسخ من `v2/30_tree/`:

| مفتاح الخيار (`options`) | الافتراضي | الاسم في الواجهة | تأثير التفعيل / الإلغاء |
|---|---|---|---|
| `sf_no_unsignaled_latch` | `true` | منع تأخير فريمات SurfaceFlinger | يضيف أو يزيل `oplus.debug.sf.latch_unsignaled=0` من `product/etc/build.prop` |
| `disable_unsupported_idle_maint` | `true` | تعطيل صيانة التخزين غير المدعومة | يضيف أو يزيل `persist.sys.oplus.disableCompressDedup=1` و`persist.sys.oplus.disableTurboPocket=1` من `product/etc/build.prop` |
| `bt_audio_sharing` | `true` | مشاركة صوت البلوتوث لسماعتين | يضيف أو يزيل `ro.oplus.audio.support.audio_sharing=true` من `product/etc/build.prop` |
| `enable_dual_wifi` | `true` | تسريع Wi-Fi المزدوج (`Dual Wi-Fi`) | يدير `oplus.software.wlan.dual_sta` في `my_product` وإضافة Chrome/Play Store في `system_ext/etc/sys_wifi_par_config_list.xml` |
| `enable_never_screen_timeout` | `true` | إضافة خيار "أبداً" لإطفاء الشاشة | يدير `oplus.software.screen_off_never_support` و`com.android.settings.show_never_timeout` |
| `runtime_kswapd_ui_aot_privacy` | `true` | تحسينات التشغيل (`kswapd` + AOT UI + Privacy) | يضيف أو يزيل كتل تثبيت `kswapd` على `0-6` وتجميع الواجهة `speed` وتعطيل `adservices` من `system_ext/bin/gt2pro_runtime.sh` |
| `enable_gallery_ai_full` | `true` | فتح كل مزايا ذكاء المعرض (`Gallery AI Full`) | يضيف الـ 18 علم ذكاء اصطناعي في `my_stock/etc/extension/com.oplus.app-features.xml` (أو يكتفي بالأساسية عند التعطيل) |
| `enable_app_market_sau_updates` | `true` | تحديثات تطبيقات النظام وApp Market (`SAU`) | يبقي `KeKeMarket` و`SAUHelper` و`SystemAppUpdateService` مع تطبيق باتش `patch_sau.py` |
| `patch_contacts_boot_crash` | `true` | إصلاح كراش الخلفية في `Contacts` | يباتش `Contacts.apk` لمنع `StackOverflowError` في `NightModeUtils.preInflate` داخل السجلات |
| `patch_oshare_and_wallpapers` | `true` | باتش `OShare TEE` + إظهار Blur في `Wallpapers` | تخطي خطأ TEE في `OShare.apk` وإظهار خيارات `Textured visual effects` في `Wallpapers.apk` |
| `patch_cts_600ms_and_launcher` | `true` | تسريع Circle to Search (`600ms`) + اللانشر | ضبط مؤقت شريط الإيماءات في `OplusLauncher.apk` إلى `600ms` (مع إبقاء `SystemUI.apk` أصلية) |
| `enable_themestore_region_fix` | `false` | إصلاح منطقة متجر الثيمات (`No Data`) | ينقل `KeKeThemeSpace` إلى `my_stock/app/` ويباتش قيد الدولة/الشريحة لفتح الكتالوج الرسمي (بدون تعديل المدفوعات) |
| `enable_per_app_identity_spoof` | `true` | تزييف هوية التطبيقات داخل النظام (`framework.jar`) | يحقن `Gt2AppIdentity` في `framework.jar` مع `gt2pro-photos.xml` (Google Photos Pixel XL + ألعاب + Netflix) بدون LSPosed |

---

## 8. فتح كل مزايا AI في المعرض + تحديثات App Market (`SAU`)

### أ. مزايا ذكاء المعرض (`Gallery AI Full` — 18 علماً أصلياً)
بدلاً من الاكتفاء بـ 4 أو 5 أعلام فقط في `my_stock/etc/extension/com.oplus.app-features.xml`، تم حقن الـ **18 علماً الكاملة** المستخرجة من `OppoGallery2.apk` مباشرة داخل الشجرة ([com.oplus.app-features.xml](file:///run/media/eslam/linux/rom/v2/30_tree/my_stock/etc/extension/com.oplus.app-features.xml)) وخطوط البناء ([build_1702_trees.py](file:///run/media/eslam/linux/rom/v2/scripts/port_1702/build_1702_trees.py) و[engine.py](file:///run/media/eslam/linux/rom/v2/port_builder_app/engine.py)):
- `os.graphic.gallery.photoeditor.aibesttake` (`int:1`)
- `os.graphic.gallery.photoeditor.ailighting`, `ai_retoucher`, `eliminate_pen`, `auto_correction`
- `os.graphic.gallery.photoeditor.ai_deblur`, `ai_dereflection`, `ai_composition`, `ai_hd`, `ai_eliminate`, `local_hdr`, `olive.slow_motion`
- `com.oplus.gallery3d.rm_ai_deblur_support`, `aihd_support`, `ai_eliminate_rm_support`
- `os.graphic.gallery.search.andes_search`, `os.graphic.gallery.supertextv2`, `os.graphic.gallery.supertextv1.ocr`

> **ملاحظة:** إذا تطلّبت ميزة سحابية معينة في خوادم OPPO فحص موديل OnePlus/منطقة الهند، ما زال بإمكانك تفعيل `spoof_gallery_ai` من داخل `ColorLab > Tweaks` في أي وقت بجانب هذه الأعلام الأصلية.

### ب. متجر التطبيقات وتحديثات تطبيقات النظام (`KeKeMarket` + `SystemAppUpdateService`)
- استُبقي `my_stock/priv-app/KeKeMarket` (مع الحفاظ على `privapp-permissions` لـ `com.heytap.market` في `build_1702_trees.py`) وكذلك `system_ext/app/SAUHelper` و`system_ext/app/SystemAppUpdateService` (مع إبقاء `system_ext/app/OTA` محذوفاً منعاً لتعارضه مع `OplusOtaStub`).
- تم إنشاء أداة [patch_sau.py](file:///run/media/eslam/linux/rom/v2/scripts/tools/patch_sau.py) (مكتفية ذاتياً بدون اعتماديات خارجية) لتعديل `SystemAppUpdateService.apk` في مكانه مع **إبقاء توقيع OPPO الأصلي**:
  1. تجاوز بوابة `dm-verity` داخل `SAUAppService.onStartCommand` لتحديثات تطبيقات النظام APK فقط (بينما تبقى تحديثات `opex` للنظام مقفولة حفاظاً على ملفات البورت).
  2. إرسال `android.os.Build.MODEL` في دالة الاستعلام `K()` بدلاً من `ro.product.name`.
  3. رفع `android:versionCode` إلى نطاق `17999xxx` لمنع `SAU` من استبدال نفسه بنسخة غير مباتشة، مع حذف مجلد `oat/` القديم.

---

## 9. باتشات تطبيقات النظام الموحدة ([patch_system_apps.py](file:///run/media/eslam/linux/rom/v2/scripts/tools/patch_system_apps.py))

تم تجميع باتشات تطبيقات النظام في أداة واحدة بدون اعتماديات خارجية (بدون `androguard` أو `baksmali`) مع إبقاء `APK Sig Block 42` الأصلي من OPPO وحذف مجلد `oat/` تلقائياً:

1. **`Contacts.apk` — إصلاح خطأ الخلفية `NightModeUtils.preInflate` (`patch_contacts_preinflate` / BUGS 288):**
   - في بعض الإصدارات يبدأ ثريد `preInflate` عند الإقلاع ويقرأ `DarkMode_BackgroundMaxL_System` قبل جاهزية الـ Context فيرجع `-1.0f` ويدخل في تكرار لانهائي (`StackOverflowError`) يظهر في `logcat` رغم عمل التطبيق لاحقاً.
   - الباتش يعدّل التعليمة `15 01 80 bf` (`const/high16 v1, -1.0f`) إلى `01 71 00 00` (`move v1, v7; nop`) داخل `Lcom/oplus/aiunit/vision/ls6;->e(...)` ليرجع القيمة الافتراضية (`0.0f`) مباشرة.
2. **`OShare.apk` — تجاوز خطأ `TEE / GukManager` (`patch_oshare_tee`):**
   - يعدّل كتلة `catch` داخل `Lcom/oplus/oshare/utils/c0;->y(...)` لترجع `true` (`const/4 v1, 1`) عند غياب مفتاح TEE حتى لا يتوقف الإرسال مع أجهزة OPPO/OnePlus.
3. **`Wallpapers.apk` — إظهار خيارات الـ Blur (`patch_wallpapers_blur_entry`):**
   - يتجاوز فحص `DeviceInfoUtilsKt.b() <= 2` قبل `page_blurred_texture_key` لتظهر إعدادات `Textured visual effects` في التخصيص بغض النظر عن مستوى الأنيميشن.
4. **`OplusLauncher.apk` — تسريع Circle to Search إلى `600ms` (`patch_cts_navhandle_600ms`) + فحص `RoundCornerLoader`:**
   - يخفض ثابت `800ms` (`0x0320`) إلى `600ms` (`0x0258`) في `NavigationGestureDetector#init` داخل `OplusLauncher.apk`.
   - **قرار السلامة بخصوص `SystemUI.apk`:** تُترك `SystemUI.apk` أصلية 100% دون أي تعديل حتى تنجح أداة `apksigner verify --print-certs` بشهادة `O=Oplus` كاملة (بوابة الفحص #6 في `engine.py` و`build_1702_trees.py`).
5. **`KeKeThemeSpace.apk` — إصلاح خطأ المنطقة `No Data` (`patch_themestore_region` / اختياري `false` افتراضياً):**
   - يعدّل `UserInfoManager.B()` في `classes4.dex` لتجاوز قيد دولة الحساب ودولة الشريحة فقط، ويرفع `android:versionCode` (`1711210 -> 1711212`) وينقل التطبيق لـ `my_stock/app/KeKeThemeSpace` عند تفعيله (ولا يمس الثيمات المدفوعة أو نظام الدفع).

---

## 10. تزييف هوية التطبيقات داخل `framework.jar` بدون LSPosed (`Gt2AppIdentity` + `NEXUS_PRELOAD`)

- **المصادر المضافة:**
  - [Gt2AppIdentity.java](file:///run/media/eslam/linux/rom/v2/scripts/tools/propspoof/src/com/android/internal/util/gt2pro/Gt2AppIdentity.java)
  - [patch_framework_propspoof.py](file:///run/media/eslam/linux/rom/v2/scripts/tools/propspoof/patch_framework_propspoof.py)
  - [gt2pro-photos.xml](file:///run/media/eslam/linux/rom/v2/30_tree/product/etc/sysconfig/gt2pro-photos.xml) (مع تسجيله في [product_file_contexts](file:///run/media/eslam/linux/rom/v2/30_tree/config/product_file_contexts) و[product_fs_config](file:///run/media/eslam/linux/rom/v2/30_tree/config/product_fs_config))
- **آلية العمل:** يتم تجميع `Gt2AppIdentity.java` بـ `javac` + `d8` ثم حقنه في آخر `classesN.dex` (`classes6.dex`) واستدعاء `Gt2AppIdentity.set(context)` في بداية دالتي `Instrumentation.newApplication` في `classes.dex` عبر `apktool_3.0.3.jar` + `zipalign` مع إعادة توليد `framework.jar.fsv_meta` وحذف `oat/`.
  - **Google Photos:** يرى جهاز `Pixel XL` (`marlin`) مع ميزة `com.google.android.apps.photos.NEXUS_PRELOAD` للنسخ الاحتياطي غير المحدود بالجودة الأصلية.
  - **Netflix:** يرى `Pixel 6` (`oriole`) لقائمة Widevine L1.
  - **الألعاب:** يرى قوائم الأجهزة المخصّصة لفتح أعلى إطارات (مثل `RedMagic Nova` لـ PUBG/Racing Master، و`ROG6`، و`Lenovo Y700` لـ CODM، وغيرها).
- **التخصيص الفوري من الهاتف (لتطبيقات المستخدم غير النظامية فقط):**
  ```bash
  # تحديد بروفايل معين أو إرجاع الجهاز الحقيقي لتطبيق
  adb shell settings put global gt2pro_app_identity "com.tencent.ig=rm_nova;com.netflix.mediaclient=real"
  # أو تعيين قيم مخصصة: brand|manufacturer|device|product|model
  adb shell settings put global gt2pro_app_identity_custom_com.pkg "nubia|nubia|NP03J|NP03J|NP03J"
  ```
- **ملاحظة أول إقلاع:** بعد تعديل `framework.jar` يقوم نظام ART (`odrefresh`) بإعادة تجميع صورة الإقلاع في `/data/misc/apexdata/com.android.art` خلال أول إقلاع بعد الفلاش فقط، لذا قد يستغرق الإقلاع الأول وقتاً أطول قليلاً من المعتاد.
- **التعطيل من البناء:** أوقف خيار `enable_per_app_identity_spoof` من واجهة **GT2 Pro ColorOS Port Builder**.

---

## 11. إصلاحات التشخيص الحي (`OppoWeather2` / `SELinux dontaudit` / `OplusBatteryService`)

بناءً على فحص السجلات الحية للجهاز (`2ddcd81c`) تم إصلاح المشاكل الفعلية التالية:

1. **كراش `com.coloros.weather2` (`libprivate-constants-v3.so not found`):**
   - فحص `OppoWeather2.apk` أظهر وجود **11 مكتبة أصلية** (`lib/arm64-v8a/*.so` من بينها `libprivate-constants-v3.so`) لم تكن مستخرجة داخل `my_stock/priv-app/OppoWeather2/lib/arm64/`.
   - تم استخراج المكتبات الـ 11 إلى `/run/media/eslam/linux/rom/v2/30_tree/my_stock/priv-app/OppoWeather2/lib/arm64/` بصلاحيات `0644` (و`0755` للمجلدات) وتسجيلها في `my_stock_file_contexts` و`my_stock_fs_config`، مع إضافة دالة `_extract_apk_arm64_libs` في [build_1702_trees.py](file:///run/media/eslam/linux/rom/v2/scripts/port_1702/build_1702_trees.py) و[engine.py](file:///run/media/eslam/linux/rom/port_builder_app/engine.py).
2. **ضوضاء `SELinux` في `dmesg` (`vendor_tcmd` 89× و`crash_dump -> init`):**
   - تمت إضافة قواعد `(dontaudit system_server vendor_tcmd (unix_stream_socket (connectto)))` و`(dontaudit crash_dump init (process (ptrace)))` إلى `system_ext_sepolicy.cil` و`system_ext_sepolicy_debug.cil` مع تحديث ملفات `.sha256` عبر `_append_sepolicy_dontaudit` في [build_1702_trees.py](file:///run/media/eslam/linux/rom/v2/scripts/port_1702/build_1702_trees.py) و[engine.py](file:///run/media/eslam/linux/rom/port_builder_app/engine.py).
3. **رسالة خطأ `OplusBatteryService: getBroadcastDataFromHal err: For input string: "4294967274"`:**
   - تم إسكات استدعاء `Slog.e` المتكرر في `OplusBatteryService.getDataFromHalByUpdate()` داخل `oplus-services.jar` عبر `silence_battery_hal_err_log` في [build_1702_system.py](file:///run/media/eslam/linux/rom/v2/scripts/port_1702/build_1702_system.py) و[engine.py](file:///run/media/eslam/linux/rom/port_builder_app/engine.py) دون تغيير مسار بيانات الشحن.
4. **تشخيص ارتفاع `Load Average (15.70)`:**
   - أظهر الفحص الحي (`top -b -n 1`) أن الارتفاع كان مؤقتاً بسبب فهرسة ما بعد الإقلاع (`com.google.android.apps.photos` 80% + `gms` + `media.module`) وهبط الحمل إلى `9.52` مع `587%/800%` خمول بدون أي خدمة نظام عالقة.

### تحديث 2026-12-28: توسيع حقول `Pixel XL` وتشخيص Google Photos (`8.4.0.1038368332`)
- **التعديلات في [Gt2AppIdentity.java](file:///run/media/eslam/linux/rom/v2/scripts/tools/propspoof/src/com/android/internal/util/gt2pro/Gt2AppIdentity.java):**
  - توسيع `FIELDS` من 6 إلى **12 حقلاً**: `BRAND`, `MANUFACTURER`, `DEVICE`, `PRODUCT`, `MODEL`, `FINGERPRINT`, `ID`, `TYPE`, `TAGS`, `BOARD`, `HARDWARE`, `DISPLAY`.
  - إضافة القيم الجديدة لبروفايل `PIXEL_XL` (`marlin`):
    - `ID`: `"QP1A.191005.007.A3"`، `TYPE`: `"user"`، `TAGS`: `"release-keys"`، `BOARD`: `"marlin"`، `HARDWARE`: `"marlin"`، `DISPLAY`: `"QP1A.191005.007.A3"`.
  - تغيير شرط الحلقة إلى `i < id.length && i < FIELDS.length` للحفاظ على توافق البروفايلات ذات الـ 6 حقول (`PIXEL_6`, `DONOR_OP16`, الألعاب, `custom`) دون تعديل.
  - إضافة عدد الحقول المطبّقة في اللوج: `pkg -> MODEL (N fields)`.
  - **قرار السلامة:** عدم تزييف `Build.VERSION.SDK_INT` لأن Google Photos `8.4` يشترط `minSdk=32` (تزييفه إلى Android 10 يتسبب في كراش التطبيق).
- **نتائج التحقق على الجهاز الحي (`2ddcd81c`):**
  - نجح فحص الترجمة بـ `javac --release 17` + `d8 --release --min-api 35` (`classes.dex` بحجم `8.7K`).
  - تم التحقق من وجود النسخة المحدّثة في `/system/framework/framework.jar` (`52268715` بايت، `classes6.dex` مع الـ hook في `classes.dex`) وتحميلها مباشرة عبر `zygote64`.
  - ملف `/product/etc/sysconfig/gt2pro-photos.xml` موجود و`pm list features` يبلّغ عن كل من `com.google.android.apps.photos.NEXUS_PRELOAD` و`com.google.android.apps.photos.nexus_preload`.
  - إعداد `settings get global gt2pro_app_identity` قيمته `null`، ودوال `Field.getOffset()` و`Unsafe.putObjectVolatile` متاحة من الـ bootclasspath في `core-oj.jar`.
  - بعد مسح بيانات Google Photos وتفعيل النسخ الاحتياطي (`backup_prefs_account_id = 0`)، سُجّل في `logcat`:
    ```text
    I Gt2AppIdentity: com.google.android.apps.photos -> Pixel XL (12 fields)
    ```
    دون أي استثناءات (`cannot set Build.*`).
- **الوضع المفتوح / الخطوة التالية:**
  - ما زال `accounts.xml` يعرض `unlimited_reason = -1` (والحساب مرتبط بخطة Google One سعة `5 TB` = `5497558138880` بايت).
  - الخطوة التالية للتحقق الحاسم: رفع صورة تجريبية وفحص **تفاصيل الصورة** لمعرفة هل تُحتسب من المساحة، وإذا كانت تُحتسب يتم فحص `base.apk` الخاص بـ Google Photos `8.4` للتحقق مما إذا كان يقرأ `SystemProperties` (`ro.product.*`) أو يطلب `hasSystemFeature()` لمزايا Pixel إضافية غير `NEXUS_PRELOAD` (مثل `PIXEL_EXPERIENCE` / `PIXEL_2016_PRELOAD`).

---

## 11. تشخيص وإصلاح تهنيج كروم على الموبايل (`zygote_next`) + استهلاك النت

### أ. تهنيج وكراش Chrome بسبب `zygote_next` في Android 17
- **السبب الجذري (تم إثباته من اللوجات الحية على `2ddcd81c`):**
  - Chrome يطلب تشغيل `NativeOnlySandboxedProcessService0` عبر `zygote_next` (`persist.zygote.zygote_next.start_on_boot=true`).
  - على كيرنل `5.10` تنهار خدمة `zygote_next` فوراً بخطأ:
    ```text
    E zygote_next: Native Zygote: Error encountered while running server:
      Failed to poll client socket: Libc error: Errno ("EBADF"): "Bad file descriptor"
    ```
  - يدخل `system_server` (`ActivityManager:procStart`) في حلقة `Got error connecting to zygote, retrying (Connection refused)` لمدة **104 إلى 145 ثانية** (`Slow operation: 145846ms`)، ثم ينهار Chrome بخطأ:
    ```text
    Abort message: '[FATAL:content/browser/gpu/browser_gpu_channel_host_factory.cc:54] Timed out waiting for GPU channel.'
    ```
  - بينما الـ `AppZygote` الكلاسيكي (`zygote64`) يعمل بشكل طبيعي.
- **الحل المضاف في ColorLab (`ColorLab_v3.4.apk`):**
  - [TweaksStore.java](file:///run/media/eslam/linux/rom/work/colorlab/app/src/com/gt2pro/colorlab/TweaksStore.java): إضافة `isZygoteNextDisabled()` و`setZygoteNextDisabled(boolean)` بصلاحية الروت للتحكم في:
    - `persist.zygote.zygote_next.start_on_boot` (`false` / `true`) — يستمر بعد إعادة التشغيل.
    - إيقاف/تشغيل الخدمة (`stop zygote_next` / `start zygote_next`).
    - ضبط `zygote.zygote_next.server_ready false` عند التعطيل.
  - [TweaksScreen.java](file:///run/media/eslam/linux/rom/work/colorlab/app/src/com/gt2pro/colorlab/TweaksScreen.java): إضافة سويتش `swZygoteNext` أسفل **توافق AppZygote** (`Tweaks > System Framework`) مع مزامنة الحالة غير متزامناً وإرجاع السويتش تلقائياً عند عدم توفر الروت.
  - الترجمات (EN / AR / HI): في [values/strings.xml](file:///run/media/eslam/linux/rom/work/colorlab/app/res/values/strings.xml) و[values-ar/strings.xml](file:///run/media/eslam/linux/rom/work/colorlab/app/res/values-ar/strings.xml) و[values-hi/strings.xml](file:///run/media/eslam/linux/rom/work/colorlab/app/res/values-hi/strings.xml).
  - **التحقق والبناء والتثبيت:**
    - نجحت اختبارات [test.sh](file:///run/media/eslam/linux/rom/work/colorlab/scripts/test.sh): **`167` اختبار JVM و`16` اختبار شيل (`failed: 0`)**.
    - تم بناء وتوقيع [ColorLab_v3.4.apk](file:///run/media/eslam/linux/rom/ColorLab_v3.4.apk) (`459K`) وتثبيته بنجاح على `2ddcd81c` (`Performing Streamed Install: Success`).

### ب. تشخيص استهلاك الواي فاي المرتفع على الموبايل (`2ddcd81c`)
- سحب `wlan0` حوالي **`128 MB` في أقل من دقيقة** (`1342.6 MB` ← `1476.9 MB`).
- **الأسباب الفعلية:**
  1. **`com.oplus.aiunit` (السبب الرئيسي):** **16 اتصال TCP** نشط، يحمّل موديلات/بلاجنز الذكاء الاصطناعي في `/data/user/0/com.oplus.aiunit/files/Detector/` (وصل حجم بياناته إلى **`1.9 GB`**).
  2. **`com.heytap.market` (سبب ثانوي):** **9 اتصالات TCP** مع `api-cn.store.heytapmobi.com` و`api.cdo.oppomobile.com`، واستهلاك **`108%` CPU** (حجم بياناته `65 MB`).
- لإيقاف تحميل `AIUnit` مؤقتاً عند الحاجة:
  ```bash
  adb shell am force-stop com.oplus.aiunit
  ```

---

## 12. توحيد وتحديث أداة بناء البورت (`v2/port_builder_app/`) وبناء 2026-12-28

### أ. توحيد النسخة الفعلية الشغالة (`v2/port_builder_app/`)
- **المشكلة المكتشفة:** كانت أيقونة التطبيق وملف التشغيل [run.sh](file:///run/media/eslam/linux/rom/port_builder_app/run.sh) يشغّلان السيرفر الموجود في `v2/port_builder_app/`، بينما التعديلات السابقة نُفّذت في `port_builder_app/` فقط.
- **الحل المطبّق:** دمج كل التحديثات بالكامل داخل النسخة الموحدة:
  - [v2/port_builder_app/engine.py](file:///run/media/eslam/linux/rom/v2/port_builder_app/engine.py)
  - [v2/port_builder_app/server.py](file:///run/media/eslam/linux/rom/v2/port_builder_app/server.py)
  - [v2/port_builder_app/static/app.js](file:///run/media/eslam/linux/rom/v2/port_builder_app/static/app.js)
  - [v2/port_builder_app/port_profile.json](file:///run/media/eslam/linux/rom/v2/port_builder_app/port_profile.json)
- **الحفاظ على كل مميزات `v2`:** إبقاء `donor_guard.py` و`flash_health.py` و`mini_zip_and_diff.py` و`gt2pro_base_pack.tar.zst` و`Smart Donor Reuse` وفك/ضغط EROFS بالتوازي (`ThreadPoolExecutor`) ومكتبات `OppoWeather2` وضبط `sa_backlight_strategy` في `ADFR 2.0` وتثبيت `PUIInstaller` في `my_stock/del-app/PUIInstaller` وملف `privapp-permissions-com.gt2pro.colorlab.xml` مع الـ 13 خيار الجديدة ← **30 خياراً متطابقاً** في المحرك والواجهة.

### ب. الاختيار التلقائي الذكي لآخر نسخة + التحقق من الهوية والإنذارات
1. **ترتيب الإصدارات والبحث الذكي (`_version_sort_key` / `_find_latest_asset` / `resolve_latest_defaults`):**
   - اختيار أحدث نسخة صالحة رقمياً تلقائياً في `get_defaults()` و`inspect_inputs()` و`PortBuilderJob.__init__()` وعند استدعاء `/api/inspect` و`/api/build` في `server.py`.
   - أولوية مجلدات الكيرنل (`inputs/kernel` و`kernels/wild-510/out`) قبل `kernels/stock-510` لاختيار `boot_wild_custom_v3.4_hz250.img`.
   - ترقية مسار الملف المحفوظ في `load_profile()` داخل `server.py` تلقائياً عندما يظهر إصدار أحدث صالح في نفس المجلد (أو إذا فُقد المسار السابق).
2. **فحص هوية الحزم ومنع الاختيار الخاطئ (`_manifest_has_any`):**
   - `inspect_colorlab()`: يفحص وجود `com.gt2pro.colorlab` داخل `AndroidManifest.xml` ويرفض أي APK مختلف.
   - `inspect_pui_installer()`: يتحقق من `files/PackageInstaller.apk` أو `files/GooglePackageInstaller.apk` داخل الـ ZIP أو معرّف `packageinstaller` داخل الـ APK.
   - `inspect_camera_apk()`: يتحقق من `com.oplus.camera` أو اسم الكاميرا.
   - `inspect_kernel()` و`inspect_recovery()`: يمنعان تبديل صور البوت بالريكفري.
3. **الإنذارات وتوسيع فحوصات البيئة:**
   - توسيع `check_tools()` إلى **14 أداة** (بإضافة `apktool_3.0.3.jar` و`javac` و`d8` و`zipalign` و`android.jar`)، و`check_patches()` + فحص الإضافات في `inspect_inputs()` إلى **15 بنداً**.
   - تمرير `options` لـ `inspect_inputs(..., options=...)` لإصدار تحذيرات صريحة وتعطيل الجاهزية (`ok=False`) إذا كان أي ملف أو أداة مطلوبة مفقوداً أو بهوية خاطئة.

### ج. نتيجة التحقق والبناء الكامل (`2026-12-28`)
- **فحوصات الكود و`dry_run`:** نجاح `py_compile`، مطابقة الـ **30 خياراً**، `14/14` أداة، `15/15` باتش، اختبارات الرفض السلبي للملفات المفقودة/الخاطئة، واكتمال `dry_run` بنسبة `100%`.
- **البناء الكامل (`dry_run: false`, `job_id: 14b559b84e`):**
  - اكتملت المراحل الـ **7** بنسبة **`100%`** (`error: null`)، ونجحت جميع بوابات الـ Preflight الـ **16** (`PASS`).
  - استهلاك Super: `8,237,256,704 / 11,270,094,848 B` (~`7855.7 / 10748.0 MiB`).
  - المخرج النهائي: [ColorOS17_RMX3301_GT2Pro_Port.zip](file:///run/media/eslam/Data/ColorOS17_RMX3301_GT2Pro_Port.zip) بحجم **`6.0G`** (اكتمل الساعة `18:46`، وبعدها تم إغلاق السيرفر المحلي على `127.0.0.1:8765`).
- **ملاحظة ColorLab (`v2.3` ← `v3.4`):** البناء `14b559b84e` استخدم `ColorLab_v2.3.apk` المتاح وقت بدء البناء؛ وبعد وضع [ColorLab_v3.4.apk](file:///run/media/eslam/linux/rom/inputs/addons/ColorLab_v3.4.apk) في `inputs/addons/` أصبحت `resolve_latest_defaults()` و`load_profile()` تلتقطان `ColorLab_v3.4.apk` تلقائياً لأي بناء قادم.

---

## 13. تحسينات ما بعد التجميع وبناء `2026-12-29` + مراجعة اللوج الحي

### أ. تفعيل 5 ميزات آمنة من مسح `featureaudit` (`prop_scan.py`)
بمسح الشجرة المجمّعة عبر [prop_scan.py](file:///run/media/eslam/linux/rom/v2/scripts/tools/featureaudit/prop_scan.py) (`1136` feature مفعّلة مقابل `3596` مقروءة في التطبيقات وغير مفعّلة)، أُضيفت الـ 5 ميزات المتوافقة مع عتاد GT 2 Pro إلى [com.oplus.oplus-feature.xml](file:///run/media/eslam/linux/rom/v2/30_tree/my_product/etc/extension/com.oplus.oplus-feature.xml) وربطها في [build_1702_trees.py](file:///run/media/eslam/linux/rom/v2/scripts/port_1702/build_1702_trees.py) و[engine.py](file:///run/media/eslam/linux/rom/port_builder_app/engine.py):
- `oplus.software.audio.super_volume`
- `oplus.software.audio.super_volume_3x`
- `oplus.software.audio.super_volume.multi_level`
- `oplus.software.audio.haptic_channel_support`
- `oplus.software.display.wcg_2.0_support`

### ب. تثبيت خصائص `SurfaceFlinger` قبل الإقلاع (`backpressure` + `latch_unsignaled`)
- أُضيفت `debug.sf.disable_backpressure=0` و`debug.sf.latch_unsignaled=0` مع `oplus.debug.sf.latch_unsignaled=0` إلى [product/etc/build.prop](file:///run/media/eslam/linux/rom/v2/30_tree/product/etc/build.prop) (مربوطة بخيار `sf_no_unsignaled_latch` في `engine.py` و`build_1702_trees.py`).
- أُضيف بلوك `on post-fs` داخل [gt2pro_runtime.rc](file:///run/media/eslam/linux/rom/v2/30_tree/system_ext/etc/init/gt2pro_runtime.rc) لتجاوز القيم الافتراضية في `vendor/build.prop` (`1`) قبل `class_start core` التي تشغّل `surfaceflinger`، دون تعديل `vendor.img`.

### ج. واجهة التحكم في `Gt2AppIdentity` داخل `ColorLab v3.5`
- أُنشئ [AppIdentityCard.java](file:///run/media/eslam/linux/rom/work/colorlab/app/src/com/gt2pro/colorlab/AppIdentityCard.java) ورُبط داخل تبويب Advanced في [AdvancedScreen.java](file:///run/media/eslam/linux/rom/work/colorlab/app/src/com/gt2pro/colorlab/AdvancedScreen.java) للتحكم الحي بتزييف هوية تطبيقات المستخدم عبر `Settings.Global` (`gt2pro_app_identity` و`gt2pro_app_identity_custom_<pkg>`) مع `am force-stop` فوري، دون حاجة لـ LSPosed أو إعادة تشغيل.
- يدعم كل البروفايلات المطابقة لـ [Gt2AppIdentity.java](file:///run/media/eslam/linux/rom/v2/scripts/tools/propspoof/src/com/android/internal/util/gt2pro/Gt2AppIdentity.java) (`real`, `pixelxl`, `pixel6`, `op16`, `rm_nova`, `rog6`, `rog6d`, `y700`, `op8p`, `op9p`, `mi11tp`, `mi13p`, `pocof5`, `bs4`, `s24u`, `custom`).
- تحديث [AndroidManifest.xml](file:///run/media/eslam/linux/rom/work/colorlab/app/AndroidManifest.xml) لـ `versionCode=350` / `versionName=3.5` والترجمات في [strings.xml](file:///run/media/eslam/linux/rom/work/colorlab/app/res/values/strings.xml) و[values-ar/strings.xml](file:///run/media/eslam/linux/rom/work/colorlab/app/res/values-ar/strings.xml)، والبناء عبر [build.sh](file:///run/media/eslam/linux/rom/work/colorlab/build.sh) → [ColorLab_v3.5.apk](file:///run/media/eslam/linux/rom/inputs/addons/ColorLab_v3.5.apk) (SHA-256: `04e543343fd8f1a5b9b372caaf98cfa50d3bd26f90d77b62fcaf9bd7b88665ac`).

### د. تحديث باتش `Wallpapers.apk` (مدخل Blur) لدونر `17.0.2`
- توسيع نافذة البحث العكسي في `patch_wallpapers_blur_entry()` داخل [patch_system_apps.py](file:///run/media/eslam/linux/rom/v2/scripts/tools/patch_system_apps.py#L410) من `24` إلى `64` بايت (`range(max(0, o - 64), o, 2)`) لالتقاط المسافة الفعلية (`30` بايت) في `classes7.dex` بنسخة `17.0.2`.
- تم التحقق من الباتش آلياً وبناء الروم: `[PATCH] Wallpapers.apk: unlocked Textured visual effects entry (classes7.dex)` مع `testzip=None` وidempotency.

### هـ. نتيجة بناء وتفليش `2026-12-29` ومراجعة اللوج الحي على `RMX3301`
- **البناء (`PortBuilderJob`, `job_id: e44a63ec27`, المدة `909.1s`):**
  - المخرج النهائي: [ColorOS17_RMX3301_GT2Pro_Port.zip](file:///run/media/eslam/Data/ColorOS17_RMX3301_GT2Pro_Port.zip) (`6.015 GiB`, 33 عنصراً، SHA-256: `f87ccf6cfbf8012c...`) + صور الأقسام في [out_images](file:///run/media/eslam/Data/port_builder_work/out_images).
  - مساحة Super: `7879.6 / 10748.0 MiB` (هامش `+2868.4 MiB`)، واجتياز `16/16` في بوابات Preflight (بما فيها توقيع `SystemUI.apk` الأصلي `O=Oplus`).
- **التفليش (`fastbootd`, slot `_a` بدون مسح `/data`):** تم تفليش `my_product`, `my_stock`, `product`, `system_ext` بنجاح في `2m26s` واكتمل الإقلاع في `1m0s`.
- **نتيجة فحص اللوجات الحية (`2026-12-29 00:58`):**
  - `OplusBatteryService` (`getBroadcastDataFromHal`): **`0`** أخطاء (بعد 25 خطأً سابقاً).
  - `wifiPopen` / `IOplusWifiService` و`OppoWeather2` (`UnsatisfiedLinkError`): **`0`** أخطاء فعلية في `logcat`.
  - خصائص `SurfaceFlinger` بعد إعادة التشغيل: `debug.sf.disable_backpressure=0`، `debug.sf.latch_unsignaled=0`، `oplus.debug.sf.latch_unsignaled=0` (`Total missed frame count: 183`، `GPU: 83`).
  - مخالفات SELinux في `dmesg`: اختفاء `vendor_tcmd` و`crash_dump -> init` (`0`)، وانخفاض إجمالي `avc: denied` إلى **`53`** فقط (أغلبها `isolated_app -> app_zygote` و`untrusted_app_34_userfaultfd` و`mmlistservice`).
  - `SystemUI` يعمل في `u:r:platform_app:s0:c512,c768` بـ `0` كراش، و`ColorLab` و`Wallpapers` يفتحان بدون كراش.
  - **الملاحظات المتبقية المرصودة في اللوج:**
    1. `com.android.packageinstaller` (`ClassNotFoundException: com.android.packageinstaller.PackageInstallerApp` في `dropbox` `00:57:30`): سببه أن [port_builder_app/engine.py](file:///run/media/eslam/linux/rom/port_builder_app/engine.py) ما زال يضع `PUIInstaller` مكان `system_ext/priv-app/OppoPackageInstaller` بدلاً من عزله في `my_stock/del-app/PUIInstaller` كما تفعل [build_1702_trees.py](file:///run/media/eslam/linux/rom/v2/scripts/port_1702/build_1702_trees.py) و[v2/port_builder_app/engine.py](file:///run/media/eslam/linux/rom/v2/port_builder_app/engine.py).
    2. `com.android.contacts` (`IllegalStateException: SharedPreferences in credential encrypted storage` عبر `SPUtil`/`CloudKitLogUtil`) مرة واحدة أثناء `Direct Boot` عند `00:56:57` قبل فك قفل المستخدم `0`.
    3. سطر `init` `SIGABRT` واحد عند الإقلاع (`crash_dump` فشل تشغيله) وبعض تحذيرات الكيرنل الاعتيادية (`OPLUS_CHG` DT, `kVRR`, `synaptics` edge firmware).
