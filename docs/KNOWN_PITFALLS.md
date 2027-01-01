# Known Pitfalls, Crashes & False Alarms — GT2 Pro (`RMX3301`) ColorOS 17 Port

مرجع سريع للمشاكل، الكراشات، وفخاخ التوافق اللي اتجرّبت واتعرفت أسبابها الجذرية على **WildCustom 5.10 + ColorOS 17 (`v2`)** عشان ما تتكررش ولا تضيع وقت في تشخيصها تاني.

---

## 1. Bootloop عند حذف `persist.brightness.apollo*` من `/data`
- **ما حدث (2026-12-16 على `2ddcd81c`):** حذف `persist.brightness.apollo=0` و`persist.brightness.apollo.usehwc=0` من `/data/property/persistent_properties` (عبر `resetprop -p --delete`) خلى الجهاز يقلع لـ `boot_completed=1` (`apollo=[1]`) وبعدها دخل في **bootloop** خلال ~دقيقة.
- **الحل الذي أعاد الاستقرار فوراً:** استرجاع نسخة الـ backup من `/data/property/persistent_properties` (`chown root:root` + `chmod 0600` + `restorecon`) ثم `reboot`.
- **القاعدة:** **لا تحذف** `persist.brightness.apollo` أو `persist.brightness.apollo.usehwc` على الجهاز الحي. ولو هتعدل أي خاصية `persist.*` للعرض، خُد backup من `/data/property/persistent_properties` قبلها دائماً.

---

## 2. فخاخ الـ KMI وتعديلات الكيرنل (`5.10.236` + `vendor_dlkm`)
- **`CONFIG_BLK_WBT=y` (كسر KMI واسع):** يضيف `wbt_flags` داخل `struct request` في `include/linux/blkdev.h`، وده غيّر CRC لـ **471 رمزاً مُصدَّراً** (2,466 مرجعاً في موديولات `vendor_dlkm`).
  - **القاعدة:** يظل `# CONFIG_BLK_WBT is not set`.
- **`CONFIG_MODULE_FORCE_LOAD=y` (خطر صامت):** بيسمح بتحميل موديولات رغم اختلاف CRC/offsets مما يؤدي لـ panic أو memory corruption عند أي drift مستقبلي. الستوك GT2 قافله.
  - **القاعدة:** يظل `# CONFIG_MODULE_FORCE_LOAD is not set` في كل نسخ الإصدار (اتقفل في `v3.4` commit `a4d34d72f`).
- **MGLRU (`CONFIG_LRU_GEN`):**
  1. `struct lruvec` في `include/linux/mmzone.h` بدون `ANDROID_KABI_RESERVE` (متصدر في 21 موضع بـ `abi_gki_aarch64.xml`).
  2. موديولات ذاكرة OPLUS في `vendor_dlkm` (`oplus_bsp_hybridswap_zram.ko`, `oplus_bsp_mapped_protect.ko`, `oplus_bsp_kshrink_lruvecd.ko`, `oplus_bsp_kswapd_opt.ko`) بتشتغل مباشرة على قوائم الـ LRU الكلاسيكية؛ فـ MGLRU هيتعارض معاها وظيفياً على ColorOS.
  - **القاعدة:** ممنوع backport لـ MGLRU على بورت ColorOS.
- **`KSM` و`DAMON_RECLAIM`:** مبنيين في الكيرنل (`=y`) لكن مطفيين وقت التشغيل (`ksm/run=0`, `damon_reclaim/enabled=N`) عن قصد؛ تشغيلهم الدائم بيتخانق مع `hybridswapd` ويسحب CPU/بطارية.
- **بوابة التحقق الإلزامية بعد أي تعديل كيرنل:**
  - `python3 verify_kmi.py src/kernel_platform/common/out/vmlinux.symvers kmi_check` → **0 mismatches** (`20,062 / 20,062`).
  - `python3 v2/scripts/stage20_boot.py --check` → **0 unresolved / 0 mismatches** (`45,848 / 45,848`).

---

## 3. فخ خلط `vendor_boot` (كراش/توقف التاتش `tp_*`)
- `device_backup/vendor_boot_a.img` (مبني على `5.10.236`) فيه **63 CRC mismatch** في رموز شاشة اللمس (`tp_*` من `oplus_bsp_tp_comon`) ضد موديولات `vendor_dlkm` الستوك (`5.10.226`).
- **القاعدة:** لازم `vendor_boot` و`vendor_dlkm` يكونوا من نفس طقم الستوك (كما في `stage20_boot.py`). أي تعديل مثل KonaBess Adreno 730 UV يتطبق على `vendor_boot` الستوك بتاع `v2` فقط، مش `device_backup/vendor_boot_a.img`.

---

## 4. إنذارات كاذبة (شغالة طبيعي — لا "تصلحها")
- **WALT Scheduler:** مفيش `CONFIG_SCHED_WALT` في `.config`، فالفحص الثابت بيظن إن WALT ميت. فعلياً موديول `sched-walt.ko` في `vendor_boot` شغال وبيفرض `scaling_governor=walt` على الـ 3 clusters و`/proc/sys/walt` موجود وشغال. لا تستبدله بـ `msm_performance`/`schedutil`.
- **ZRAM و`/data/nandswap/swapfile`:**
  - `product/bin/init.oplus.nandswap.sh` بيشتغل بعد `init.kernel.post_boot-taro.sh` وبيظبط `zram0` على **`zstdn` بحجم `5.5 GiB`** مع `vm_swappiness=120` وبيشغل `[hybridswapd:0]`.
  - وجود `/data/nandswap/swapfile` (`2 GiB`) وعدم ظهوره في `/proc/swaps` طبيعي لأن `hybridswap` بيستخدمه كـ backing storage داخلي.
- **`lib/zstd` في الكيرنل مقابل `zstdn`:** OPLUS بتحمّل موديول `crypto_zstdn.ko` المستقل (Zstd `1.4.10`) من `vendor_dlkm`. تحديث `lib/zstd` لـ `1.5.2` في `v3.4` بيفيد فقط لو استخدمت `zstd` الكيرنل أو F2FS zstd؛ بينما تحديث `lib/lz4` (Linux 6.6) بيفيد EROFS وLZ4 مباشرة.

---

## 5. فخاخ الفريمورك في `my_region` (`stage50_region.py` & `stage118_region_cn_cleanup.py`)
- **ممنوع تماماً** لمس أو حذف أي مفتاح يخص:
  - `deepthinker` (أي مفتاح أو host)
  - `com.android.phone.*`, `com.android.incallui.*`, `com.android.server.telecom.*`
  - `com.android.systemui.usb_service_for_cta`
  - `oplus.software.radio.*` و`com.oplus.simsettings.region_cn`
  - `com.oplus.lockassistant.*` (مملوك لـ `stage50_region.py`)

---

## 6. كراش `com.android.contacts` (`NightModeUtils.preInflate`)
- ظهر `StackOverflowError` على `v3.3` / تجربة قديمة، لكن **غير مستعاد نهائياً على `v3.4` النهائي (`2441dfab...`)** (`logcat -b crash` فاضي، وأي خروج مسجل في `dumpsys activity exit-info` هو `o-kill` / `exit_self` تحت ضغط الذاكرة).
- **القاعدة:** لا تعدّل `Contacts.apk` ولا تضيف له overlay إلا لو ظهر `FATAL EXCEPTION` حقيقي ومؤكد في `logcat -b crash` على `v3.4+`.

---

## 7. تشخيص `cnss_pci -16 EBUSY` (Suspend Wi-Fi)
- ظهور `Runtime suspend status: -16` أثناء توصيل الشاحن أو تفعيل AOD (`DOZE_WAKE_LOCK 'dream:doze'`) لا يمثل system suspend حقيقي (`suspend_stats` تبقى أصفار).
- **القاعدة:** لا تعدّل `WCNSS_qcom_cfg.ini` بناءً على قياس أثناء الشحن؛ لو هتختبر استهلاك الـ standby، اختبر والجهاز مفصول عن الشاحن مع إطفاء AOD ثم اقرأ `/sys/power/suspend_stats/*`.

---

## 8. فخاخ الترقية لدونر OnePlus 16 أحدث (`17.0.2.302` / `OP16_1702_PORT_NOTES.md`)

مرجع سريع لأخطاء الإقلاع اللي ظهرت عند نقل البورت إلى `PYB110_17.0.2.302(CN01)` عشان تتحل في ثواني لو ظهرت في أي تحديث مستقبلي:

| العرض | السبب الجذري | الحل السريع |
|---|---|---|
| **ثابت على شعار Realme قبل `/data` mount** | نقص `system_ext/apex/com.android.vndk.v32.apex` (لازمة لـ `vendor`/`odm` VNDK v32)، أو `gpudrivers.sm8450` / `vulkanLayer` / `GMS` / `overlays` / `my_product/vendor/etc` (`samsung1024`)، أو وجود `my_product/apex/com.oplus.camera.app.apex` مع `camera_155` | شغّل مقارنة الملفات الموازية ضد `v2/30_tree/` واسترجع الناقص + احذف `my_product/apex/` و`apexkeys.txt` والخصائص الخاصة بـ OP16 (`apollo.data_remapping`, `ogfr.exclusive`, `rapid.refresh_rate`, `underlightsensor.*`, `uwb_uci`, `libVkLayerColorX.so`). |
| **ريستارت متكرر عند 96% (`VerifyError` في `system_server`)** | باتش `stage92` (`ContextualSearchManagerService.enforcePermission`) كتب `(0x000E,)` (وحدة واحدة) فوق `invoke-virtual` (3 وحدات) | املأ **كامل عرض التعليمة** بـ `nop`: `(0x000E, 0x0000, 0x0000)`، واتأكد إن `patch_method_head` بتفحص `expect_first_opcode` و`expect_head_units`. |
| **تهنيج عنيف (`load 15+`) + كراش-لوب `com.android.bluetooth` كل 8 ثواني** | خصائص `bluetooth.profile.bap.*` و`persist.sys.oplus.bt.le_audio*` مفعّلة (`true`) في الدونر الجديد → `Abort: [broadcaster.cc:1532] Initialize: HAL requirements not met` | اضبط الـ 6 خصائص إلى `false` في `my_product/build.prop`. |
| **تهنيج + كراش-لوب `com.android.systemui` (`Permission denied` على `sys.persist.browser_swipeup_anim.enable`)** | (1) نقص السطر `sys.persist.browser_swipeup_anim.enable u:object_r:theme_prop:s0` في `system_ext_property_contexts`. (2) إعادة توقيع `SystemUI.apk` بـ `systemui-resign.keystore` تنزّلها من `u:r:platform_app` إلى `u:r:priv_app`. (3) في الـ dirty flash، `/data/system/packages.xml` بيحتفظ بالـ `cert index="22"` القديم! | (1) أضف السطر في `system_ext_property_contexts`. (2) أبقِ `SystemUI.apk` بتوقيع OPPO الأصلي. (3) عند dirty flash من نسخة معاد توقيعها: عدّل `com.android.systemui` و`android.uid.systemui` في `packages.xml` من `cert index="22"` إلى `cert index="0"` عبر `abx2xml`/`xml2abx`. |
| **عناوين وخيارات `Display & Brightness` ملخبطة/بايظة في Settings** | وجود أوفرلاي `product/overlay/Gt2ExtraSmallDisplayOverlay` المبني لـ ColorOS 17.0.1 بأرقام موارد ثابتة (`@0x7f1511ec`) اتغيرت في `Settings.apk` 17.0.2+. | احذف `Gt2ExtraSmallDisplayOverlay` نهائياً ولا تنسخه على 17.0.2+ (ممنوع تلقائياً في `engine.py` و`donor_guard.py`). |
| **بووت-لوب `PackageManagerService` بعد دمج `ColorLab.apk` في `system_ext/priv-app/`** | `ro.control_privapp_permissions=enforce` مفعّل، و`ColorLab` يطلب `WRITE_SECURE_SETTINGS` بدون ملف whitelist في `system_ext/etc/permissions/`. | أضف `system_ext/etc/permissions/privapp-permissions-com.gt2pro.colorlab.xml` دايماً مع `ColorLab.apk` (مدمج تلقائياً + بوابة #10 في `donor_guard.py`). |
| **هاردوير LTPO متوقف (`auto_counter: 0` في `adfr_debug`) والشاشة بتقلب `120↔60` بس** | ملف دونر OP16 (`oplus_vrr_config.json`, `feature_osync: 4`, `"adfr_enable": false`, `"hw_enable": true`) مخصص لـ VRR OSync 4، بينما GT2 Pro (`SM8450`) عنده `mVrrSupported=false` وهاردوير LTPO فيه يشتغل فقط عبر **ADFR 2.0** (`"adfr_enable": true`, `"feature_sa": "true"`, `"feature_osync": 2`). | استخدم ملف ستوك GT2 Pro (`ADFR 2.0`: `"adfr_enable": true`, `"hw_enable": false`) مع تعديل `sa_backlight_strategy` إلى `["400:60", "600:10", "800:5", "1000:1"]`. *(ملاحظة: عدّاد `Show Refresh Rate` في خيارات المطور يعرض `120/90/60` فقط ولا يعرض `1/5/10Hz` الهاردوير؛ التحقق الحقيقي من `/sys/kernel/oplus_display/adfr_debug` ← `auto_counter`).* |
| **اختفاء خيار `5GHz` في الهوت سبوت داخل مصر (`EG`)** | ColorOS يعتبر `EG` منطقة `2G-only` في `OplusSoftapP2pBandControl.isSoftapInOnly2GRegion()` إذا لم يتم استدعاء `hookSoftAp5GBandControl(cl)` في `SystemServerHook.init()`. | تأكد من تفعيل `hookSoftAp5GBandControl(cl)` في `ColorLab` (`SystemServerHook.java`) وتفعيل scope `System Framework` في LSPosed. |
| **تهنيج وكراش Chrome (`Timed out waiting for GPU channel`) + تأخير `procStart` حتى 145 ثانية** | خدمة **`zygote_next`** في أندرويد 17 (`persist.zygote.zygote_next.start_on_boot=true`) تنهار فوراً على كيرنل `5.10` بخطأ `Errno ("EBADF"): "Bad file descriptor"` وتحبس `ActivityManager:procStart` في حلقة `Connection refused`، كما يقوم النظام بإعادة تفعيلها تلقائياً عند الإقلاع. | مدمج نهائياً في البورت عبر `system_ext/etc/init/gt2pro_disable_zygote_next.rc` (يقفل `persist.zygote.zygote_next.start_on_boot=false` ويوقف `zygote_next` فورياً على مستوى `init` حتى لو حاول النظام إعادة تفعيلها). |
| **رعشة أصفر/أبيض مع True Tone + Eye Comfort (`protectCoeff size mismatch: 0`)** | تفعيل `oplus.software.display.intelligent_color_temperature_2.0_support` يحوّل `MatrixConverter` لمسار `<Protect_Coeff>` غير الموجود في ملفات معايرة `S6E3HC3` الستوك. | استخدم `intelligent_color_temperature_support` فقط ولا تضف `2.0_support` (راجع `TRUE_TONE_EYE_COMFORT_VRR_1702.md`). |
| **Bootloop (`OplusFeatureDCBacklight.applyApolloDCMode SecurityException`)** | إضافة `oplus.software.display.dcbacklight_support` في `oplus.product.display_features.xml` تستدعي Binder transaction غير مسموح به على vendor GT2 Pro. | أبقِ `dcbacklight_support` محذوفًا من `oplus.product.display_features.xml`. |
| **Gamma Shifting على الشاشات الغامقة في الإضاءة المنخفضة** | ملف `oplus_vrr_config.json` الستوك القديم (`20220104`) يضع `hw_nit_limit=-1` و`400:30` فيسمح بنزول LTPO لـ 30/10Hz في الضلمة. | استخدم نسخة `v2/30_tree/my_product/etc/oplus_vrr_config.json` بحد `30 nit` (`30:120` / `30:60` / `hw_nit_limit=30` / `hw_nit_limit_pwm=30`). |
