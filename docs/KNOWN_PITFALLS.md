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
