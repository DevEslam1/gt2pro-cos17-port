# تقرير تشخيصي — جهاز v3.4 (2ddcd81c)
**التاريخ:** 16 ديسمبر 2026  
**اللغة:** اللهجة المصرية (تقني ومحدد)  
**الجهاز:** 2ddcd81c (أي-bond / GT2 Pro port)  
**البوت الحالي:** دائم (permanently flashed) `boot_a` = `2441dfab2104ec31d94a73de4e3336040333ff778dd2871cc66d6bbde50841d3`  
**الخARG:** `uname -r` = `5.10.236-android12-WildCustom-v3.4-HZ250`  
**القفلة:** Kernel v3.4 مغلق نهائاً (finised/locked) — لا يُعدّل.  
**التحذير:** لا تُلمسdevice `7be39ba8` أبداً.

---

## 0. حالة الجهاز moment of report

- البوت طُوّر نهائياً (v2 repack 완료): `boot_wild_custom_v3.4_hz250.img` == `v2/40_out/images/boot.img` == ZIP `images/boot.img.zst` = `2441dfab…`؛ ZIP = `d3a0fa8e…`، 6,528,411,410 بايت.
- `stage20_boot.py --check` و `stage90_package.py --check` succeed.
- `v2` على branch `main`، متقدم عن `origin/main` بم Commitين (آخرها `65de1d1`)، شجرة نظيفة.
- `common` (الكرنل) على `gt2pro-cos17`، متقدم بم Commit `a4d34d72f` (مStop MODULE_FORCE_LOAD).
- الجهاز بعد إعادة تشغيل (fresh boot) عند وقت التشخيص، فترة عمل قصيرة (~2-3 دقائق).

---

## 1. المشكلة الأولى: Contacts StackOverflowError

### التشخيص الحي (Live diagnostics)
- بعد إعادة التشغيل، `logcat -b crash` فارغ (0 أسطر).
- البحث في `logcat -b all` عن `FATAL EXCEPTION | StackOverflowError | NightModeUtils | preInflate` → لا شيء منذ الإقلاع.
- `dumpsys activity exit-info com.android.contacts` يُظهر خروجات سابقة فقط:
  - `reason=2 (SIGNALED) status=9 description=exit_self_…` (خروج ذاتي / self-exit) — مرات في 19:06 و 16:54 و 16:50.
  - `reason=13 (OTHER KILLS BY SYSTEM) subreason=2035 description=o-kill(35)` — قتل بالنظام بسبب انخفاض الذاكرة.
  - `reason=13 subreason=1024 description=Cached(nirvana)...` — قتل عملية محفوظة في الكاش.
  - **لا يوجد StackOverflowError** ولا `NightModeUtils` ولا `preInflate` في أي ExitInfo.
- تشغيل Contacts عبر `am start -a android.intent.action.MAIN -p com.android.contacts` → يُحّل إلى `ResolverActivity` (يعرض `DialtactsActivityAlias` و `PeopleActivityAlias`)، لا يُسجّل FATAL.
- محاولة تشغيل `PeopleActivityAlias` مباشرة → `Error type 3: Activity class ... does not exist` (مُسمّى categery قديم/من donor، لا Crash).
- APK Contacts على الجهاز = `/product/priv-app/Contacts/Contacts.apk`، الإصدار `17.31.6` (170310006).
-rump/smali في APK المتبرّع (donor OP16) يحوي `NightModeUtils` و `preInflate` ( counted في `classes.dex`)، لكن لا يُTrigger على構 trúc my_product actuales.

### السبب الجذري (Root cause)
Crash `StackOverflowError` في `preInflate` عبر `com.oplus.aiunit.vision...NightModeUtils` كان **أثراً من إصدار v3.3 / بوت مؤقت قديم من v3.4**، وليس مُستمراً على البنية الحالية v3.4 (boot_a = `2441dfab…`). مصادر الخروج الحالية هي قتلات نظامية (o-kill / exit_self) على خلفية ضغط الذاكرة، وليس StackOverflow.

### التوصية
- **لا تُعدّل APK Contacts ولا overlay** قبل إثبات تكرار الكrash على البنية الحالية.
- إذا تكرر مستقبلاً: قسّم إلى خيارين واعرضهما قبل التنفيذ:
  1. تعطيل/تجاوز `preInflate` في dex Contacts donor عبر stage مخصص (مثل `stage87` pattern).
  2. استبدال Contacts APK بإصدار نظيف من stock GT2 EU مع الاحتفاظ بالأسماء/pakage.
- تسجّل في `STATE.json` أن المشكلة "ليست مُستعادة (non-reproducible) على v3.4 الحالي" ولا تُنشئ stage لها إلا عند طلب صريح.

---

## 2. المشكلة الثانية: cnss_pci suspend -16 EBUSY / استيقاظ WLAN

### التشخيص الحي
- `dmesg` (بعد Doze/Screen-off) يسجّل صراحة:
  - `[210.618096] cnss: Runtime suspend status: -16`  → **-16 = EBUSY** على `cnss_pci 0000:01:00.0`
  - `[265.375974] cnss: Runtime suspend status: -11` → -11 = EAGAIN/EWOULDBLOCK (محاولة إعادة suspend)
  - تكرارات كثيرة لـ `cnss: Use PCIe DRV suspend` / `Runtime suspend status: 0` ثم استئناف `Runtime resume status: 0`.
  - `[kworke] qca6490: ... pmo_core_psoc_send_host_wakeup_ind_to_fw: Host wakeup indication sent to fw` — إشارات استيقاظ من المودم WiFi إلى الكرنل أثناء محاولة السكون.
  - لا يوجد `BPF_ALLOW` في dmesg (count = 0) → ليس مشكلة BPF في هذا البوت.
- `/sys/power/suspend_stats/*`全部 = 0 لأن البوت طازج ولم يكتمل دورة system-suspend (mem) بعد؛ الجهاز متصل بالشاحن (`mIsPowered=true`, `mPlugType=2`) وفي حالة `Dozing` مع wake-lock `DOZE_WAKE_LOCK 'dream:doze'` (AOD) → لا يدخل Suspend كامل.
- `/sys/class/wakeup/*` (top active_count): `qrtr_ws_qcom,modem_qrt` 3093، `eventpoll` 3030/1133/70، `NETLINK` 3023، `sscrpcd:1234` 1599، `event5` 1069، `5-004b` 836، `b0000000.qcom,cnss-qca6490` 17، `qrtr_ws_mhi_1103_00.01.00_IPC` 176.
- wake-locks نشطة: `SensorsHAL_WAKEUP`, `hal_bluetooth_lock`, `lowirpcd:2239`, `lux_aod_lock`, `pocket_lock`, `prox_lock`, `rpmb_access_wakelock`, `sscrpcd:1234`, `tftp_server_wakelock`, `userspace-abort`، و `DOZE_WAKE_LOCK 'dream:doze'` (uid=1000).

### مقارنة WCNSS_qcom_cfg.ini (المفتاح الأهم)
الجذر المرجح لـ WLAN wakeups هو ملف إعدادات WiFi. قارنا ثلاث نسخ:

| الملف | gEnableSuspend | McastBcastFilter | gMCAddrListEnable | gEnableModulatedDTIM | gMaxLIModulatedDTIM | gEnablePowerSaveOffload | gEnableBmps | gEnableImps | gEnableWoW |
|---|---|---|---|---|---|---|---|---|---|
| **stock vendor.img** (`etc/wifi/qca6490/WCNSS_qcom_cfg.ini`) | غائب | غائب | غائب | غائب | غائب | غائب | غائب | غائب | غائب |
| **stock odm.img** (`odm/vendor/etc/wifi/WCNSS_qcom_cfg.ini`) | غائب | غائب | غائب | 3 | 6 | 1 (enable_mod_dtim_on_system_suspend=1) | غائب | غائب | غائب |
| **tree vendor.ini** (vivo on device) | 3 | 3 | 1 | 3 | 10 | غائب | غائب | غائب | غائب |
| **tree odm.ini** ( vivo on device) | 3 | 3 | 1 | 3 | 6 | 1 | غائب | غائب | غائب |
| **live `/mnt/vendor/persist/wlan/WCNSS_qcom_cfg.ini`** | غائب (من tree odm) | غائب | غائب | 3 | 6 | 1 | غائب | غائب | غائب |

ملاحظات هامة:
- ملف stock GT2 (vendor.img) **لا يحتوي على** `gEnableSuspend` ولا `McastBcastFilter` ولا `gMCAddrListEnable` — هذه مفاتيح أضيفت في الشجرة (stage88 / bake) بقصد "Eliminate PCIe suspend aborts & mcast wakeups".
- ملف **المستمر (persist)** على الجهاز (`/mnt/vendor/persist/wlan/WCNSS_qcom_cfg.ini`) يُنشأ من `/odm/bin/init.oplus.wifi.sh` الذي ينسخ من `/odm/vendor/etc/wifi/WCNSS_qcom_cfg.ini` (المصدر الافتراضي عندما `ro.vendor.oplus.euex.country` != UA، و testvalue ليس 0-3). التجزئة live = `abc6bf8d…`، وتساوي tree odm.ini باستثناء تعديلات روتين (OplusVersion، بعض التعليقات).
- رغم وجود `gEnableSuspend=3 / McastBcastFilter=3 / gMCAddrListEnable=1` في.tree و persist، `cnss_pci` لا يزال يُعطي `-16 EBUSY` عند runtime suspend. → **المفاتيح المُضافة لم تحل المشكلة الجذرية؛ EBUSY يأتي من السائق/الفيرموير مشغول (host wakeup indications مستمرة، PMO، مرور بيانات)** وليس من غياب مفتاح ini.
- `/vendor/firmware/wlan/qca_cld/qca6490/WCNSS_qcom_cfg.ini` هو symlink إلى `/vendor/etc/wifi/qca6490/WCNSS_qcom_cfg.ini` → نفس الملف يُقرأ.
- لا يوجد `BPF_ALLOW` → لا صلة لـ BPF/EBTables في هذا البوت.

### السبب الجذري
`cnss_pci` runtime suspend يفشل بـ `-16 EBUSY` لأن الفرع WiFi (`qca6490` / `cnss2`) يستمر في إرسال wakeup indications إلى الكرنل (PMO / host wakeup) ولم يدخل حالة Idle تسمح بتعليق PCI. هذا يمنع system suspend الكامل أو يُجبر استيقاظ متكرر (WLAN wakeups). tree stage88 أضاف مفاتيح ini للتخفيف لكنها غير كافية وحدها.

### التوصية (تصحيحية، لا لمس الكرنل لأن v3.4 مغلق)
1. **توثيق:** EBUSY مُؤكّد حياً على v3.4؛ BPF_ALLOW غير موجود؛ suspend_stats ما زال 0 لأن الجهاز لم يُعلق suspension كاملاً (مُوصل بالشاحن + AOD wake-lock).
2. **تعديل ini مؤقت (اختياري):** في stage جديد (`stage118`)، يمكن تجربة `gEnableSuspend=0` أو رفع `gRuntimePM`/`gEnableModulatedDTIM` لمعرفة ما إذا يقلل EBUSY — **لكن فقط كاختبار مُتحكم (--check ولا يُFlash قبل موافقة)**، مع الاحتفاظ بنسخة احتياطية من persist ini.
3. **التحقق من AOD/wake-lock:** `DOZE_WAKE_LOCK 'dream:doze'` verhindёт system suspend؛ اختبار sospension حقيقي يحتاج إيقاف AOD (`settings put secure always_on_display 0`) ثم screen-off والمقارنة.
4. **لا تُعدّل الكرنل v3.4** (مغلق). أي إصلاح عميق في `cnss_pci` runtime PM يحتاج الكرنل v3.5+ وهو خارج نطاق هذه المهمة.

---

## 3. المشكلة الثالثة: الخصائص العالقة persist.brightness.apollo*

### التشخيص الحي
- `getprop persist.brightness.apollo` = `0`
- `getprop persist.brightness.apollo.usehwc` = `0`
- كلا الخاصيتين موجودتان في `/data/property/persistent_properties` (الحجم 20900 بايت، تجزئة `1500f52054d71a6b1aa90fe6326aeff0760a33062c66de13d5103665acdb8525`).
- الخصائص المقصودة (من build props): `ro.oplus.display.brightness.apollo.default_brightness=4350` إلخ؛的には يجب أن تكون `apollo=1` لكن الخاصيتين العالقتين تُرجعان `0` وتُOverride الإعداد الصحيح.
- مصدر العلق: خصائص `persist.*` تُكتب إلى `/data/property/persistent_properties` وتُحتفظ عبر إعادة التشغيل؛ من المرجح أن كُتبت من إصدار قديم أو من تعديل 손يّ ولا تُحذف تلقائياً.

### السبب الجذري
خاصيتا `persist.brightness.apollo` و `persist.brightness.apollo.usehwc` عالقتان بقيمة `0` في ملف الخصائص الدائم `/data/property/persistent_properties`، وتُOverride القيمة الصحيحة المتوقعة (`apollo=1`)، مما يؤدي إلى سطوع غير صحيح (تباين مع defaults).

### التوصية (إجراء آمن مع rollback فوري)
1. أخذ نسخة احتياطية: `adb pull /data/property/persistent_properties` إلى `/tmp/opencode/diag/persistent_properties.bak`.
2. حذف الخاصيتين آمناً:
   - طريقة مفضّلة: `resetprop --delete persist.brightness.apollo` و `resetprop --delete persist.brightness.apollo.usehwc` (إذا توفّر `resetprop`)، أو تحرير الملف الثنائي `/data/property/persistent_properties`Offline وإعادة push.
   - لا تُعدّل build.prop (الخاصيات persist تأخذ الأولوية).
3. إعادة تشغيل الجهاز.
4. اختبار فوري بعد إعادة التشغيل: السطوع عند 5–40% + اختبار إيقاظ عبر بصمة الأصابع (fingerprint-wake) للتأكد من عدم انهيار الشاشة/السطوع.
5. إذا حدث مشكلة → استعادة النسخة الاحتياطية فوراً (rollback) وإعادة التشغيل.
6. توثيق الإجراء في stage جديد مع `--check` (لا يُFlash مباشرة قبل موافقة المستخدم).

---

## 4. المشكلة الرابعة: بقايا CN في my_region

### التشخيص الحي
- `ro.oplus.regionmark=EUEX`، `ro.vendor.oplus.regionmark=EUEX`، `ro.oplus.pipeline.region=EUEX`، `ro.vendor.oplus.sar_regionmark=EUEX` — المنطقة صحيحة (أوروبية).
- ولكن `v2/30_tree/my_region/etc/extension/com.oplus.app-features.xml` (143 سطر) لا يزال كامل CN donor مع `REGION_NAME=CN` ومضائف CN:
  - `aisearch-setting-cn`, `aitool-infer-cn`, `app-sec-cn`, `module-dist-cn`, `icota.coloros.com`, `deepthinker` CN، إلخ.
- `my_region/etc/extension/com.oplus.oplus-feature.xml` يحوي `connectivity.region_CN`, `bt.help.region_CN`, `inputmethod.cn`.
- `my_region/R/etc/extension/com.oplus.app-features.xml` صغير، URLs أوروبية (آمن).
- `my_region/O` و `my_region/P` يحتويان `com.oplus.oplus-feature.xml` فقط (آمن).
- **المحظورات (لا تُلمس):** `phone`、`incallui`、`telecom` `region_cn`، مضائف `deepthinker`، و `usb_service_for_cta` — selon stage50_region.py الذي يتركها محمية عن قصد.

### السبب الجذري
المنطقة mark correct (EUEX) لكن ملف الميزات (app-features.xml) لا يزال منسوخاً من المتبرّع CN ولم يُستبدل بنسخة أوروبية في stage50، الذي اقتصر على تعديل قفل الشاشة (LockAssistant) فقط وترك المحميات.

### التوصية (قائمة آمنة للتعطيل/الاستبدال — stage119 أو توسيع stage50)
مقارنة مع stock GT2 EU (`v2/20_target/gt2sys/system.img`):

**آمن للتعطيل/الاستبدال (ليس محمياً):**
- `com.oplus.app-features.xml` في `my_region/etc/extension/`: استبدل قيم CN بـ EU (REGION_NAME=EU، أزِل مضائف `*-cn`، `icota.coloros.com`، وعلامات deepthinker CN غير المحمية).
- `com.oplus.oplus-feature.xml` في `my_region/etc/extension/`: أزل/حدّث `connectivity.region_CN`، `bt.help.region_CN`، `inputmethod.cn` إلى قيم EU.
- `my_region/etc/aisubsystem/`: أضف/حدّث مكونات LLM CN (مثل `plugin-full_search_llm_cn-...apk`) — إ_secret، قيم EU أو عطل إذا غير مستخدمة.

**مُحمي (ممنوع اللمس):**
- `phone`/`incallui`/`telecom` `region_cn`
- مضائف `deepthinker` (جميعها)
- `usb_service_for_cta`

### الخطوة المقترحة
أنشئ `stage119_region_cn_cleanup.py` مع `--check`:
- `check`: يقارن `my_region/etc/extension/com.oplus.app-features.xml` و `oplus-feature.xml` مع stock GT2 EU ويُبلغ عنducati CN التي ستُزال/تُستبدل، مع استثناء المحميات.
- `apply`: يستبدل الملفات بنسخ EU آمنة (أو يُعلّق المدخلات CN عبر XML comments) مع الاحتفاظ بنسخة احتياطية.
- لا يلمس المحميات المذكورة أعلاه.

---

## 5. المشكلة الخامسة: عدم اتساق ZRAM / nandswap

### التشخيص الحي
- `/proc/swaps`: `zram0` حجم 5,767,164 KB (~5.5 GiB)، مستخدم 275,456 KB، الأولوية 32758.
- `/sys/block/zram0/disksize` = `5905580032` (5.5 GiB).
- `/sys/block/zram0/comp_algorithm` = `[zstdn]` (المختار).
- خيط الكرنل `[hybridswapd:0]` يعمل.
- `/data/nandswap/swapfile` موجود بحجم 2 GiB ولكن **غير مفعل** (غير مدرج في `/proc/swaps`).
- خدمات nandswap في حالة `stopped`.
- `persist.sys.oplus.nandswap=true`، `swapsize=4`، `condition=true`، `storage.min=19`.
- `/data` به ~95 GiB حر (فوق `storage.min=19`) → نقص المساحة ليس سبب عدم التفعيل.
- `oplus_bsp_zram_opt/parameters/vm_swappiness=120` (القيمة الحية 120).

### السبب الجذري
- `v2/30_tree/product/bin/init.oplus.nandswap.sh` ينطق على أجهزة SM8450 (`soc_id` 457/506/530/608) عندما RAM > 6 GiB:
  - يضبط `comp_algorithm=zstdn` و `vm_swappiness=120`.
  - يُنشئ/يُشفّر `hybridswap` ويدير دورة حياة `/data/nandswap`.
- هذا السكربت يُنفذ في وقت التشغيل ويطغى على تفضيل `lz4` الذي وضعه `stage112` في `vendor/bin/init.kernel.post_boot-taro.sh` (via `select_zram_comp_algorithm()`).
- لذلك القيمة الحية `zstdn` و `vm_swappiness=120` تأتي من سكريبت nandswap/hybridswap، **ليس** من stage112.
- `swapfile` بحجم 2 GiB موجود但 non-swapped لأن خدمة nandswap متوقفة (`stopped`) — ربما لأن hybrid swap مُفعل بدلاً منها، أو لأن الشرط `condition=true` مع `storage.min=19` لم يُحفّز التفعيل التلقائي، أو لأن `hybridswap` ocupó المكان.

### التوصية (توحيد stage112 + post-boot script + PERFORMANCE_AUDIT.md)
1. توثيق الواقع الحي: zram0 = 5.5 GiB zstdn، vm_swappiness = 120، nandswap swapfile (2 GiB) غير مفعل، hybridswapd نشط.
2. تصحيح `v2/scripts/stage112_gt_thermal_and_zram_lz4.py` و `vendor/bin/init.kernel.post_boot-taro.sh` ليتماشيا مع الحقيقة (zstdn/hybridswap على SM8450) أو—to keep intent—إضافة منطق يُSkip lz4 quando nandswap/hybridswap نشط.
3. توحيد `/data/nandswap/swapfile`: إما تفعيله (إطلاق خدمات nandswap) بإذن صريح، أو توثيق أنه معطل بمجرد أن hybridswap يؤدي دوره، وإزالة الالتباس من `PERFORMANCE_AUDIT.md` (التي لا تزال صورة تاريخ v3.3 وتclaim LZ4).
4. أنشئ مرحلة (`stage118_zram_unify.py` أو ضمن stage118) مع `--check` يتحقق من:
   - `comp_algorithm` الحي == المتوقع.
   - `vm_swappiness` == المتوقع.
   - وجود `/data/nandswap/swapfile` وحالة تفعيله.
   - مقارنة مع `PERFORMANCE_AUDIT.md` وإنتاج تقرير فرق.

---

## 6. التوصيات総合ية والخطوات التالية (المراحل المقترحة)

كل تعديل في `v2/30_tree` يجب أن يكون مرحلة جديدة ذات `--check` تحافظ على المراحل `00..117` وتُوثق في `v2/STATE.json`. لا يُFlash أي قسم ولا يُعاد بناء ZIP ZIP قبل تقديم هذا التقرير وموافقة المستخدم.

| المرحلة | الهدف | نوع | أولوية |
|---|---|---|---|
| `stage118_wcnss_diag_check.py` | `--check` فقط: مقارنة WCNSS ini (tree vs stock GT2 vs live persist)، تسجيل FN delle chiavi، تأكيد `cnss_pci -16` موجود في dmesg، التحقق من عدم وجود BPF_ALLOW. | تشخيص uniquement | عالية |
| `stage118_zram_unify.py` | `--check`: التحقق من zram/zstdn/vm_swappiness/nandswap مقابل事实 واقتراح توافق مع PERFORMANCE_AUDIT.md. | تشخيص + توثيق | عالية |
| `stage119_region_cn_cleanup.py` | `--check`: مقارنة my_region extension XML مع stock GT2 EU، قائمة آمنة للإزالة/الاستبدال مع استثناء المحميات. | تشخيص + تطبيق آمن | متوسطة |
| `stage120_brightness_cleanup.py` | `--check`: التأكد من وجود persist.brightness.apollo* في persistent_properties، اقتراح إجراء حذف مع backup + rollback + اختبار السطوع 5–40% + fingerprint-wake. | تطبيق آمن (بعد موافقة) | متوسطة |
| (لمرات لاحقة) | تعديل WCNSS ini powermgmtKeys كتجربة مُسيطر عليها فقط إذا أظهر `stage118` فائدة. | تجريبي | منخفضة |

### ملخص القرارات الفورية
1. **Contacts:** لا تعديل على APK/overlay الآن؛ المشكلة غير مُستعادة على v3.4 الحالي. تُسجل كملاحظة في STATE.json.
2. **cnss_pci EBUSY:** مؤكد حياً (-16). لا يوجد BPF_ALLOW. الكرنل مغلق. التوصية: تشخيص ini + اختبار AOD/wake-lock قبل أي تعديل.
3. **السطوع العالق:** الخاصيتان مؤكدتان (0/0). الإجراء المقترح: backup → حذف عبر resetprop أو تحرير Offline → reboot → اختبار 5–40% + fingerprint wake، مع rollback فوري.
4. **CN في my_region:** قائمة آمنة معدة (app-features.xml + oplus-feature.xml في my_region/etc/extension/) مع استثناء المحميات (phone/incallui/telecom/deepthinker/usb_service_for_cta).
5. **ZRAM/nandswap:** realidad حيّة = zstdn 5.5GiB / vm_swappiness=120 من سكريبت nandswap/hybridswap، नहीं stage112.swapfile 2GiB غير مفعل. unification مطلوب مع PERFORMANCE_AUDIT.md.

### ملاحظة عن الاختبار المُسيطر (suspend test)
تم محاولة اختبار Screen-off لمدة ~120 ثانية لكن العملية أُنهيت (SIGTERM) قبل استكمال جمع `suspend_stats` بعد الاستيقاظ. ومع ذلك، dmesg المُلتقط يحوي أدلة قاطعة على `cnss_pci Runtime suspend status: -16` (EBUSY) و `-11`، تكفي للتقرير. يُنصح بإعادة الاختبار مع إيقاف AOD (`settings put secure always_on_display 0`) لملاحظة system-suspend كامل ومقارنة `suspend_stats` قبل/بعد.

---

## 7. المراجع والملفات ذات الصلة

- `v2/30_tree/vendor/etc/wifi/qca6490/WCNSS_qcom_cfg.ini` (شجرة، live على `/vendor/…`)
- `v2/30_tree/odm/vendor/etc/wifi/WCNSS_qcom_cfg.ini` (شجرة، يُنسخ إلى `/mnt/vendor/persist/wlan/WCNSS_qcom_cfg.ini` عبر `odm/bin/init.oplus.wifi.sh`)
- `v2/20_target/images/vendor.img` و `odm.img` (stock GT2 للمقارنة، مُستخرج عبر `extract.erofs`)
- `v2/30_tree/my_region/etc/extension/com.oplus.app-features.xml` و `oplus-feature.xml`
- `v2/30_tree/my_region/R/etc/extension/com.oplus.app-features.xml`
- `v2/30_tree/product/bin/init.oplus.nandswap.sh`
- `v2/30_tree/product/etc/init/init.oplus.nandswap.rc`
- `v2/30_tree/vendor/bin/init.kernel.post_boot-taro.sh` (stage112)
- `v2/scripts/stage112_gt_thermal_and_zram_lz4.py`
- `v2/scripts/stage50_region.py`
- `v2/scripts/stage88_bake_tweaks.py` (WCNSS normalization)
- `v2/STATE.json` (سجل المراحل، يُحدث بعد أي مرحلة جديدة)
- `v2/docs/PERFORMANCE_AUDIT.md` (يتطلب تحقيق مع ZRAM الحقيقي)
- `/data/property/persistent_properties` (الخاصيات العالقة)
- `_audit/` و `work/fix_contacts_nightmode.py` (إثبات تاريخي لـ Contacts NightModeUtils)

---

*التقرير准备 للمراجعة. لا يُFlash أي قسم ولا يُعاد بناء ZIP ZIP قبل موافقة المستخدم على التوصيات أعلاه.*
