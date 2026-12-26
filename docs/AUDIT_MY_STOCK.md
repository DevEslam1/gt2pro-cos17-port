# تدقيق شامل لقسم `my_stock` (Partition #3) — بورت ColorOS 17 لهاتف Realme GT 2 Pro (`RMX3301`)

> **النطاق:** مقارنة شاملة بين 4 مصادر (قراءة فقط — دون أي تعديل على شجرات الروم):
> 1. **GT2 Stock (`G`)**: `/run/media/eslam/linux/rom/work/unpacked/gt2/my_stock` (`GDPR_realme`, إصدار `25.9.3.59.20250806...`)
> 2. **Port v2.2 العامل (`V`)**: `/run/media/eslam/linux/rom/v2/30_tree/my_stock` (مبني على ColorOS 17.0.201, إصدار `4.3.0.66.20261030...`)
> 3. **Donor Raw 17.0.2.302 (`I`)**: `/run/media/eslam/Data/op16_1702_images/my_stock.img` (`4.4 GiB`, `PYB110_17.0.2.302(CN01)`, `domestic_OnePlus`, إصدار `7.0.0.93.20261210...`)
> 4. **Port v2.3 الحالي (`P`)**: `/run/media/eslam/Data/op16_1702_port/tree/my_stock` (نتيجة `build_1702_trees.py`)

---

## 1. ملخص هيكلي مقارن للمصادر الأربعة

| المجلد / الملف | GT2 Stock (`G`) | Port v2.2 (`V`) | Port 17.0.2.302 (`P`) | Donor Raw 17.0.2.302 (`I`) | ملاحظات رئيسية |
|---|---:|---:|---:|---:|---|
| `app/` | 51 | 31 | 31 | 59 | حُذف 28 تطبيقاً من `I` في `P` |
| `priv-app/` | 34 | 39 | 39 | 57 | حُذف 19 تطبيقاً من `I` في `P` (+ ترقية `OppoWeather2`) |
| `del-app/` | 5 | 14 | 14 | 34 | حُذف 21 تطبيقاً من `I` في `P` (+ إضافة `SukiSUNova`) |
| `non_overlay/app/` | 0 | 1 (`OBrain`) | 1 (`OBrain`) | 1 (`OBrain`) | محرك الذكاء `OBrain` الجديد في ColorOS 17 |
| `opex/` | 0 | 1 (`Omoji.opex`) | 1 (`Omoji.opex`, 141 MB) | 1 (`Omoji.opex`) | **معطّل** في `app_v2.xml` رغم استهلاكه 141 MB! |
| `cust_ram/` | 0 | 1 (`tier4`) | 7 (`tier4`..`tier32`) | 7 (`tier4`..`tier32`) | `tier6..32` تفعّل `oplus.utfs.ram_enable=true` |
| `etc/` (إجمالي الملفات) | 43 | 111 | 110 | 109 | `P` فقد `realme_stock_app_common_extend_features.xml` |
| `etc/extension/com.oplus.app-features.xml` | 66 علم | 135 علم | 144 علم | 143 علم | `P` فقد 4 مزايا AI Gallery وارتدّ لهوستات CN |
| `overlay/` | 2 APK | 2 APK | 2 APK | 2 APK | `P` و`V` متطابقان (`OplusFwkResOverlay` + `OplusSystemuiResOverlay`) |
| `media/` | 1,978 ملف | 125 ملف | 125 ملف | 125 ملف | `G` يحتوي أيقونات `uxicons` ضخمة؛ نغمات `P` في `my_product/res/audio/` |
| `lib/` & `lib64/` | فارغ (0) | فارغ (0) | فارغ (0) | فارغ (0) | لا توجد مكتبات أصلية في `my_stock` على أي مصدر |
| `applist/applist.txt` | 87 سطر | 150 سطر | 149 سطر | 149 سطر | `P` ما زال يسرد 68 تطبيقاً محذوفاً ويغيب عنه `SukiSUNova` |
| `oplus/` | 1 ملف | 0 | 0 | 0 | `sys_alarm_filterpackages_list.xml` في الستوك فقط |

---

## 2. التصنيف (1): MUST Take from Stock / GT2-Specific Overrides

هذه الملفات والتعديلات **إلزامية** من ستوك GT2 Pro أو من باتشات البورت المخصّصة (`v2/scripts/`). استبدالها بملفات الدونر الخام يكسر وظائف حقيقية أو يعيد سلوكيات CN/OnePlus غير متوافقة.

| المسار النسبي داخل `my_stock/` | المصدر المطلوب | الحالة الحالية في `P` (17.0.2.302) | ماذا ينكسر بالضبط إذا استُبدل بالدونر؟ |
|---|---|---|---|
| `etc/extension/realme_stock_app_common_extend_features.xml` | **GT2 Stock** (نفس نسخة `V`) | **مفقود (BUG!)** | يحتوي على **44 علماً** بصيغة `*.device_rm` (لـ `SystemUI`, `Settings`, `Launcher`, `Gallery3d`, `Weather2`, `GameSpaceUI`, `SmartSidebar`, `FileManager`, `Contacts`, `InCallUI`, `Mms`, `PhoneManager`, `UXDesign`, `EyeProtect`, إلخ) + `com.android.systemui.keep_auto_brightness` + `com.oplus.wirelesssettings.wifi_show_wfd_menu` + `com.oplus.multiapp.support_rlm_ext` + `com.android.launcher.LAUNCH_APP_QUICK_SPEED` + `athena.boot.optimize.delay.ms=210000`. بدون هذا الملف، تفقد تطبيقات النظام سلوكها المخصّص لأجهزة Realme (مثل قائمة Wi-Fi Display، إبقاء السطوع التلقائي، ومضاعفة التطبيقات الموسّعة). |
| `priv-app/OppoWeather2/OppoWeather2.apk` + `etc/permissions/privapp-permissions-com.coloros.weather2.xml` | **Donor 17.0.2.302** (مُرقّى لـ `priv-app`) + XML من `stage130` | **موجود لكن APK قديم من v2.2 (BUG!)** | في الدونر الخام يوجد `OppoWeather2` داخل `del-app/` كتطبيق مستخدم؛ بدون ترقيته إلى `priv-app/` ومنحه `com.oplus.permission.safe.ASSISTANT` في `privapp-permissions-com.coloros.weather2.xml`، يرفض نظام Pantanal الاتصال (`Permission Denial: opening provider com.pantanal.server.decision.result.DecisionProvider`) وتتعطل ودجت الطقس والـ Seedling cards (`result.byteArray is null`). |
| `etc/extension/com.oplus.app-features.xml` (تعديلات GT2/EU/v2) | **Donor + Overrides من `stage127`/`stage128`/`V`/`G`** | **مطبّق جزئياً — 4 مراجع مكسورة (BUG!)** | 1) بدون `com.oplus.systemui.enable_lightfeature_notificationshade=boolean:true` (`stage127`) تتعطل إضاءة/انعكاس حواف Liquid Glass / SpotLight.<br>2) بدون الأعلام الأربعة (`os.graphic.gallery.photoeditor.ai_retoucher`, `ailighting`, `auto_correction`, `eliminate_pen`) تختفي أدوات الذكاء الاصطناعي في محرر صور الجاليري.<br>3) بدون هوستات EU من ستوك GT2 (`gui-server-eu.allawnos.com`, `lang-server-eu.allawnos.com`, `globalcolor-service-eu.allawnos.com`) تتصل حزم الأيقونات واللغة والألوان بخوادم CN (`allawntech.com`).<br>4) بدون `com.android.launcher.INDICATOR_BREENO_ENTRY_ENABLE=boolean:false` يظهر مؤشر Breeno الميت في اللانشر رغم حذف `HeyTapSpeechAssist`. |
| `etc/config/app_v2.xml` | **Donor + Override `stage128`** (⚠️ **لا تأخذ نسخة GT2 Stock بحرفيتها!**) | **مطبّق `stage128`** | نسخة الدونر الخام تعطّل `com.oplus.aimemory` و`com.oplus.aipaint` عند `priority="10"`؛ إزالتهما بـ `stage128` ضرورية لتفعيلهما. **تحذير مهم:** لا يجوز نسخ `app_v2.xml` من GT2 Stock لأن روم GT2 GDPR يعطّل `com.android.contacts` و`com.android.incallui` و`com.android.mms` و`com.oplus.blacklistapp` لصالح تطبيقات Google، مما سيعطّل الاتصال والرسائل بالكامل على بورت ColorOS! |
| `etc/extension/com.oplus.oplus-feature.xml` | **Donor + GT2/v2 Overrides** | **خام من الدونر (فقد `forwardly_freeze`)** | 1) `oplus.software.forwardly_freeze` كان موجوداً في `G` و`V` واختفى في `P` (يؤثر على تجميد التطبيقات الاستباقي مع HANS).<br>2) يحتوي `P` على `oplus.software.radio.vo5g_not_support` مما يمنع تفعيل Vo5G/VoNR؛ يُفضّل إزالته إذا كانت الشبكة تدعم 5G SA.<br>3) أعلام `oplus.software.key_quickoperate_torch` (تشغيل الكشاف السريع بالزر) و`oplus.software.keep_alive` / `keep_alive_ext` موجودة في `G` ومفقودة في `P`. |
| `build.prop` | **Donor + تعديلات GT2 الانتقائية** | **خام من الدونر** | 1) يحمل `ro.camera.privileged.3rdpartyApp=com.mediatek.expert.mtkcamhelper;com.aiunit.aon;` — وجود حزمة MediaTek ميتة بينما ستوك GT2 يضع `com.aiunit.aon;com.oplus.gesture;` (لازمة لإيماءات الكاميرا الهوائية).<br>2) **ممتاز في `P`:** خاصية `ro.oplus.radio.global_regionlock.dynamic=false` أصبحت `false` تلقائياً في 17.0.2.302 (كانت `true` في `V`) — يجب الإبقاء عليها `false`.<br>3) لا نأخذ `ro.oplus.image.my_stock.type=GDPR_realme` إلا بعد التأكد أنه لا يتعارض مع توقيع/مسارات `domestic_OnePlus` في `my_manifest`/`my_region`؛ يُفضّل الإبقاء على قيمة الدونر الحالية. |
| `etc/ThermalServiceConfig/sys_thermal_config.xml` | **Override مخصّص لـ GT2 Pro (SM8450)** | **خام من الدونر (OP16)** | يشير حرفياً إلى `<thermal_heat_path>/sys/class/thermal/thermal_zone84/temp</thermal_heat_path>` (مسار مستشعر حراري خاص بـ OnePlus 16) وقد يقرأ مستشعراً خاطئاً أو غير موجود على كيرنل `5.10` لـ SM8450، كما يفعّل `is_upload_dcs=1` و`is_upload_log=1` رغم حذف `DCS`. |
| `etc/settings/sys_settings_verify_device_name_config.xml` | **إزالة أو تعطيل** | **خام من الدونر** | يرسل اسم الهاتف عبر HTTP غير مشفر (`http://euler-saas-cn.heytapmobi.com/audit-platform/innerapi/product/receive/text`) لخادم الرقابة الصيني عند تغيير اسم الجهاز في الإعدادات. |

> **ملاحظة حول فخ `stage65` (`Plus-Key` / `actionbutton`) و`KNOWN_PITFALLS.md`:** أي تعديل على `actionbutton` لا يخص `my_stock` بل `my_product`، وممنوع حذفه لأنه يكسر صفحة الإعدادات الرئيسية.

---

## 3. التصنيف (2): Doesn't Matter / Safe to Keep Donor or Debloat

### أ) قائمة الـ CN Bloat والخدمات الصينية الآمن حذفها (من أصل 68 تطبيقاً محذوفاً من `IMG302`)

هذه التطبيقات خاصة بالسوق الصيني أو تيليمتري/إعلانات أو بدائل مكررة لتطبيقات Google، وحذفها في `P` **آمن ومستقر تماماً**:

| المجلد | التطبيقات الآمن حذفها (CN Bloat / Telemetry / Duplicated) | أسماء الحزم (`package`) |
|---|---|---|
| `app/` (24 من 28 محذوف) | `ADS`, `AssistantScreen`, `Browser`, `CarLink`, `CardService`, `ChildrenSpace`, `DigitalKeyFramework`, `Gleaner`, `Instant`, `InstantService`, `Karaoke`, `KeKePay`, `MapComFrame`, `Matrix`, `OVoiceManagerSkillService`, `OWork`, `OplusOperationManual`, `OplusPhoneActivation`, `PhoneNOAreaInquireProvider`, `Pictorial`, `RegService`, `RomUpdate`, `SecurePay`, `TasWallet`, `ViewTalk` | `com.opos.ads`, `com.coloros.assistantscreen`, `com.heytap.browser`, `com.heytap.opluscarlink`, `com.nearme.instant.card`, `com.coloros.childrenspace`, `com.oplus.cardigitalkey`, `com.oplus.gleanerservice`, `com.nearme.instant.platform`, `com.oppo.instant.local.service`, `com.coloros.karaoke`, `com.oplus.pay`, `com.coloros.mapcom.frame`, `com.oplus.matrix`, `com.oplus.ovoicemanager`, `com.oplus.owork`, `com.coloros.operationManual`, `com.coloros.activation`, `com.oplus.phonenoareainquire`, `com.heytap.pictorial`, `com.coloros.regservice`, `com.oplus.romupdate`, `com.coloros.securepay`, `com.heytap.tas`, `com.oplus.viewtalk` |
| `priv-app/` (17 من 19 محذوف) | `CTAutoRegist`, `ContentPortal`, `Cota`, `DCS`, `DRS`, `GlobalSearch`, `HeyTapSpeechAssist`, `KeKeAppDetail`, `KeKeMarket`, `KeKeOplusThemeStore-CN`, `NumberRecognition`, `OCar`, `RemoteGuardService`, `SOSHelper`, `SceneService`, `TravelEngine`, `dmp` | `com.oppo.ctautoregist`, `com.oplus.contentportal`, `com.oplus.cota`, `com.oplus.statistics.rom`, `com.oplus.framework.network.drs`, `com.heytap.quicksearchbox`, `com.heytap.speechassist`, `com.oplus.appdetail`, `com.heytap.market`, `com.oplus.themestore`, `com.ted.number`, `com.oplus.ocar`, `com.coloros.remoteguardservice`, `com.oplus.sos`, `com.coloros.sceneservice`, `com.oplus.travelengine`, `com.oplus.dmp` |
| `del-app/` (15 من 21 محذوف) | `BrowserVideo`, `FamilyGuard`, `FinShellWallet`, `Gamecenter`, `Health`, `Music`, `OPCommunity`, `OPPOStore`, `OplusQuickGame`, `PhoneManagerLite`, `RiderMode`, `SoftsimRedteaRoaming`, `TickService`, `Tips`, `UPTsmService` | `com.heytap.yoli`, `com.coloros.familyguard`, `com.finshell.wallet`, `com.nearme.gamecenter`, `com.heytap.health`, `com.heytap.music`, `com.oneplus.bbs`, `com.oppo.store`, `com.oplus.play`, `com.oplus.phonemanagerlite`, `com.oplus.riderMode`, `com.redteamobile.roaming`, `com.tick.service`, `com.oplus.tips`, `UPTsmService.apk` |

*(تطبيقات `AIMemory`, `AIWidgets`, `AIWriter`, `AISeal`, `AIPaper`, `CodeBook`, `OplusDocumentsReader`, `OPBreathMode`, `Shortcuts`, `OplusEmail`, و`OppoWeather2` ليست CN bloat بحتة — راجع التصنيف 3 والتصنيف 4 أدناه).*

### ب) مكونات لا تفرق / آمن بقاؤها من الدونر كما هي

| المكون | الحالة والتبرير |
|---|---|
| `overlay/OplusFwkResOverlay/OplusFwkResOverlay.apk` و`overlay/OplusSystemuiResOverlay/OplusSystemuiResOverlay.apk` | **آمن بقاؤها من الدونر** (متطابقة بين `V` و`P`: `ae9a9fe7e8ee` و`c5e9f3f4c6bc`). استبدالها بـ GT2 Stock (مبنية لـ Android 15/14) قد يسبب تعارض موارد مع Android 17 / SDK 37. |
| `media/audio/` و`media/theme/` | **آمن بقاؤها من الدونر**. تم التحقق أن النغمات المذكورة في `my_stock/build.prop` (`Whoop_doop.ogg`, `Cozy.ogg`, `Cloudscape.ogg`, `Free.ogg`, `OnePlus_new_feeling.ogg`) موجودة فعلياً داخل `my_product/res/audio/haptic_ringtone/output*HZ/` فلا يوجد كسر صوتي. |
| `lib/` و`lib64/` | فارغان في كل المصادر الأربعة (0 ملفات). |
| `etc/bootreg/icon/*.json` (55 ملف) | رسوم Lottie لشاشة الإعداد الأولي (`OplusBootReg`)؛ لا تؤثر بعد الإعداد، بقاؤها من الدونر آمن تماماً. |
| `etc/aisubsystem/*` (4 ملفات) | بلجن `plugin-pcr_code` وكشف التزييف الصوتي `oap_audio_deepfakedetection` الخاص بـ ColorOS 17؛ آمن من الدونر. |
| `etc/oplus_ridermode_config.xml` | إعدادات تطبيقات توصيل صينية (Meituan/Ele.me) لتطبيق `RiderMode` المحذوف — غير مؤثر، يمكن حذفه أو تركه. |
| `etc/extension/sys_osense_*`, `sys_memory_nirvana_config.xml`, `sys_mm_swap_config.xml`, `sys_hans_hardcoded_app_type_list.xml`, `sys_omq_prioritize_message_config.xml`, `sys_oplus_mem_res_config.xml`, `sys_preload_config.xml` | **آمن بقاؤها من الدونر**؛ تم التحقق أن `sys_mm_swap_config.xml` يدعم `nandSupportMem="4|6|8|12"` و`sys_osense_memcg_config.xml` يدعم كيرنل `510` (`419-510-515-601-606-612`). |
| تطبيقات GT2 الستوك القديمة غير الموجودة في الدونر | `IronSource`, `ChromePartnerProvider`, `EmailPartnerProvider`, `CommercialMidGround`, `TBPictorial`, `realmeMovieShot`, `HealthCheck`, `HiAssistant`, `WellbeingAssistant`, `AccessCard`, `Omacp`, `OppoTranslationService`, `OplusRomServer`, `RomCommonService`, `Portrait` — كلها إما Bloat إعلاني (`IronSource`) أو استُبدلت بمكافئات أحدث في ColorOS 17؛ **لا داعي لنقلها من الستوك**. |

---

## 4. التصنيف (3): Not in Stock — Safe to Take from Donor at 100% Capability

### أ) ميزات وتطبيقات ColorOS 17 الجديدة المأخوذة بالفعل في `P` وتعمل بكامل كفاءتها

| المكون / المسار | الحزمة (`package`) | الوظيفة / القيمة المضافة على GT2 Pro |
|---|---|---|
| `priv-app/AIUnit` + `non_overlay/app/OBrain` | `com.oplus.aiunit`, `OBrain` | نواة الذكاء الاصطناعي المحلية في ColorOS 17 (ترقّت `AIUnit` من `app/` في الستوك إلى `priv-app/` في الدونر + محرك `OBrain` مع ميزة `oplus.obrain.support`). |
| `app/BaseOcrScanner` | `com.oplus.baseocr` | محرك مسح النصوص OCR السريع على مستوى النظام. |
| `app/Colorx`, `app/Ether`, `app/OHome`, `app/ShareScreen`, `app/SmartLock`, `app/OplusAudioMonitor`, `app/TTSAccessibilityEngine`, `app/WallpaperChooser`, `app/CloudService`, `app/DigitalWellBeing` | خدمات ColorOS 17 الأساسية | ميزات ColorOS 17 الحديثة: مشاركة الشاشة، القفل الذكي، منتقي الخلفيات الجديد، الرفاهية الرقمية، مراقبة الصوت، والخدمات السحابية. |
| `priv-app/CallServiceKit`, `DeviceHub`, `GlobalDrag`, `MyDevices`, `OplusGames`, `game_settings`, `OplusThirdKit`, `SandboxRuntime`, `SecurityGuard`, `FindMyPhone`, `KeKeUserCenter`, `KeKeUserCenterAccount` | `com.os.callservice`, `com.oplus.devicehub`, `com.globaldrag.dragplugin`, `com.heytap.mydevices`, `com.oplus.games`, `com.coloros.gamesettings`, `com.oplus.thirdkit`, `com.oplus.sandbox.runtime`, `com.coloros.securityguard`, `com.coloros.findmyphone` | منظومة الألعاب الجديدة (`OplusGames` + `game_settings` + `sys_gamespace_gamesettings_fallback.xml`)، السحب والإفلات الشامل (`GlobalDrag`)، ربط الأجهزة (`DeviceHub`/`MyDevices`)، وحماية النظام (`SecurityGuard`). |
| `cust_ram/tier8` و`cust_ram/tier12` (جديد في 17.0.2.302!) | `oplus.utfs.ram_enable=true` | في `v2.2` كان يوجد `tier4` فقط؛ في `17.0.2.302` أُضيفت شرائح `tier6` حتى `tier32` التي تفعّل تسريع UTFS في الرام لأجهزة 8GB و12GB مثل GT2 Pro. |
| `build.prop` (جديد في 17.0.2.302!) | `persist.bluetooth.airpods_support=true`<br>`ro.oplus.bt.3rd_earbuds_extend=true` | دعم أصلي موسّع لسماعات AirPods وسماعات الطرف الثالث في ColorOS 17.0.2.302 (متوافق مع `oplus.software.bt.3rd_earbuds_extend` في `com.oplus.oplus-feature.xml`). |
| `etc/extension/com.oplus.app-features.xml` (محدّث في 17.0.2.302!) | `com.oplus.dfs.3rd_crossdevice_filemanager=int:11` | ترقية مشاركة الملفات عبر الأجهزة من `1` إلى `11`. |
| `del-app/SukiSUNova` | مدير الروت (مضاف من `v2.2`) | آمن الإبقاء عليه في `del-app/` كإضافة بورت اختيارية. |

*(ملاحظة تحقق: التطبيقات `AIUnit`, `DSF`, `SecurityGuard`, `GlobalDrag`, `SandboxRuntime` لا تملك مداخل في `privapp-permissions-*.xml` لأنها تعتمد على صلاحيات `signature` مثل `com.oplus.permission.safe.*` أو صلاحيات عادية `QUERY_ALL_PACKAGES` / `USE_REMOTE_AUTH` ولا تحتاج `privapp-permissions` إضافية — لذا عدم وجودها هناك **ليس خطأً**).*

### ب) تطبيقات مفيدة في `IMG302` (17.0.2.302) حُذفت في `P` ويمكن استرجاعها بأمان 100%

| المسار في `IMG302` | الحزمة (`package`) | الفائدة / سبب التوصية بالاسترجاع |
|---|---|---|
| `app/AIMemory` | `com.oplus.aimemory` | **AI Mind Space** — `stage128` بالفعل يفك حظره من `app_v2.xml` لكن السكربت حذفه! يحتوي على `libtensorflowlite.so` و`libaiunit_sdk_core.so` للعمل المحلي. |
| `app/AIWriter` + `app/AIWidgets` + `priv-app/AISeal` + `del-app/AIPaper` | `com.oplus.aiwriter`, `com.oplus.aiwidgets`, `com.oplus.aiseal`, `com.oplus.aipaper` | حزمة أدوات ColorOS 17 AI (الكتابة بالذكاء الاصطناعي، الودجت الذكية، التوقيع/العلامة المائية الذكية، خلفيات AI). بعضها قد يحتاج حساب HeyTap أو سيرفر، لكن وجودها آمن ولا يسبب كراشات. |
| `del-app/OplusDocumentsReader` | `andes.oplus.documentsreader` | قارئ المستندات الأصلي (كان موجوداً في GT2 Stock أيضاً!) — آمن 100% ومفيد جداً. |
| `del-app/OPBreathMode` | `com.oneplus.brickmode` | وضع Zen / Breath Mode (كان موجوداً في GT2 Stock أيضاً!) — آمن 100%. |
| `del-app/Shortcuts` | `com.coloros.shortcuts` | أتمتة الاختصارات (مشابه لـ Routines/Shortcuts) — آمن 100%. |
| `priv-app/CodeBook` | `com.coloros.codebook` | مدير كلمات المرور المدمج في ColorOS (مع صلاحياته الجاهزة بالفعل في `privapp-permissions`). |
| `opex/Omoji.opex` | `com.oplus.omoji` | موجود بالفعل في `P` (141 MB) — يكفي حذف `<disable pkg="com.oplus.omoji" priority="10"/>` من `app_v2.xml` لتفعيله فوراً (أو حذف الملفين لتوفير 141 MB). |

---

## 5. الأخطاء والمشاكل المخفية المكتشفة في `my_stock` الحالي (`17.0.2.302` / `v2.3`)

تم اكتشاف **9 أخطاء/تناقضات حقيقية** في شجرة `op16_1702_port/tree/my_stock` ناتجة عن منطق `build_1702_trees.py` أو تسرّب إعدادات الدونر الصيني:

| # | الخطورة | المشكلة المكتشفة والأدلة الموثّقة | الحل المقترح |
|---|---|---|---|
| **1** | **عالية** | **`OppoWeather2.apk` في `P` هو النسخة القديمة من `v2.2` (`17.0.201`) وليس `17.0.2.302`!**<br>في `build_1702_trees.py` (`step_my_stock`, السطور 116–133)، حلقة الحذف مرّت على `del-app/` وحذفت `NEW/my_stock/del-app/OppoWeather2` (لأنه لم يكن في `OLD/del-app/` بعد أن رقّاه `stage130` إلى `priv-app/`!)، ثم نُفّذ فرع `else:` ونسخ APK القديم من `v2/30_tree` (`78,641,505 B`, SHA-256 `51c9fb206a6d3cc8`). | نقل `NEW/my_stock/del-app/OppoWeather2` إلى `NEW/my_stock/priv-app/OppoWeather2` **قبل** حلقة حذف تطبيقات الدونر في `step_my_stock()`. |
| **2** | **عالية** | **فقدان ملف `etc/extension/realme_stock_app_common_extend_features.xml` بالكامل في `P`!**<br>موجود في `GT2` وفي `V`، وغائب تماماً من `P` لأن `build_1702_trees.py` لم ينسخه من `OLD` أو `GT2`. هذا يفقد 44 علم `*.device_rm` + `keep_auto_brightness` + `wifi_show_wfd_menu` + `support_rlm_ext`. | نسخ `etc/extension/realme_stock_app_common_extend_features.xml` من `v2/30_tree/my_stock` (أو `gt2/my_stock`) إلى `P`. |
| **3** | **عالية** | **ضياع 4 مزايا AI Photo Editor للجاليري من `etc/extension/com.oplus.app-features.xml` في `P`:**<br>الأعلام `os.graphic.gallery.photoeditor.ai_retoucher`, `ailighting`, `auto_correction`, `eliminate_pen` كانت كلها `boolean:true` في `V`، واختفت تماماً من `P`. | إعادة حقن الأعلام الأربعة كـ `boolean:true` في `my_stock/etc/extension/com.oplus.app-features.xml`. |
| **4** | **عالية** | **تناقض `stage128` مع الشجرة الفعلية (`AIMemory` محذوف و`AIPaint` غير موجود):**<br>`stage128` يزيل تعطيل `com.oplus.aimemory` و`com.oplus.aipaint` من `app_v2.xml` ويضيف `com.oplus.aipaint.function_switch=true`، لكن `build_1702_trees.py` حذف `app/AIMemory/AIMemory.apk` من `P` (موجود في `IMG302`!)، كما أن `AIPaint` غير موجود أصلاً في أي بارتشن في الشجرة. | استثناء `AIMemory` من الحذف في `build_1702_trees.py` (استرجاعه من `IMG302`)، والتحقق من مصدر `AIPaint.apk` إن كان مطلوباً. |
| **5** | **متوسطة-عالية** | **ارتداد هوستات UXDesign إلى خوادم CN + إعادة تفعيل مؤشر Breeno في `com.oplus.app-features.xml`:**<br>- `com.oplus.uxdesign.icons.host` → `gui-server-cn.allawntech.com` (كان `gui-server-eu.allawnos.com` في `V`/`G`).<br>- `com.oplus.uxdesign.language.host` → `lang-server-cn.allawntech.com` (كان `lang-server-eu.allawnos.com`).<br>- `com.oplus.uxdesign.uxcolor.host` → `globalcolor-service-cn.allawntech.com` (كان `globalcolor-service-eu.allawnos.com`).<br>- `com.android.launcher.INDICATOR_BREENO_ENTRY_ENABLE` ارتدّ من `false` (`V`) إلى `true` (`P`) رغم حذف `HeyTapSpeechAssist`. | استرجاع الروابط الأوروبية الثلاثة (`allawnos.com`) + ضبط `INDICATOR_BREENO_ENTRY_ENABLE` إلى `boolean:false` (وتحويل `auth_base_url` لـ `spk-service-eu.allawnos.com/`). |
| **6** | **متوسطة** | **هدر `141 MB` في `opex/Omoji.opex` مع تعطيل `com.oplus.omoji`:**<br>`my_stock/opex/Omoji.opex` حجمه `140,992,126 B` و`build.prop` يضبط `ro.config.omoji_path=/my_stock/etc/Omoji`، بينما `etc/config/app_v2.xml` يعطّل `com.oplus.omoji` عند `priority="10"`. | إما حذف `<disable pkg="com.oplus.omoji" priority="10"/>` من `app_v2.xml` لتفعيل Omoji، أو حذف `opex/Omoji.opex` لتوفير 141 MB من مساحة البارتشن. |
| **7** | **متوسطة** | **مسار حراري خاطئ لـ OP16 في `etc/ThermalServiceConfig/sys_thermal_config.xml`:**<br>يحتوي على `<thermal_heat_path>/sys/class/thermal/thermal_zone84/temp</thermal_heat_path>` و`is_upload_dcs=1` / `is_upload_log=1` / `is_upload_errlog=1` (بينما `DCS` محذوف). | مراجعة `thermal_zone` الفعلي للبطارية/الجسم على GT2 Pro (`SM8450`) وتعطيل `is_upload_dcs`/`is_upload_log`/`is_upload_errlog` (`0`). |
| **8** | **متوسطة** | **رابط HTTP صيني غير مشفر لتدقيق اسم الجهاز في `etc/settings/sys_settings_verify_device_name_config.xml`:**<br>يشير إلى `http://euler-saas-cn.heytapmobi.com/audit-platform/innerapi/product/receive/text` مع `app_secret`. | حذف الملف أو تفريغ `domain_url` لمنع اتصال الإعدادات بخادم رقابة صيني عند تغيير اسم الهاتف. |
| **9** | **منخفضة-متوسطة** | **بقايا CN/MTK وقوائم ميتة (`applist.txt`, `privapp-permissions`, `oplus-feature`, `build.prop`):**<br>- `applist/applist.txt`: ما زال يحتوي على **149** سطراً منها **68 تطبيقاً محذوفاً**، ولا يحتوي على `SukiSUNova`.<br>- `etc/permissions/privapp-permissions-*.xml`: تحتوي على **21 حزمة محذوفة** (`com.oplus.ocar`, `com.heytap.speechassist`, `com.oplus.statistics.rom`, `com.oplus.themestore`, `com.oplus.framework.network.drs`, إلخ).<br>- `com.oplus.app-features.xml` و`com.oplus.oplus-feature.xml`: تحتوي على 8 أعلام لـ `com.oplus.ocar.*` + `speechassist.boot_super_breeno` + `sceneservice.public_transport_*` + `travelengine.shake.enable` + `finshell.wallet.official_warranty_url` لتطبيقات محذوفة، بالإضافة إلى `oplus.software.radio.vo5g_not_support` وغياب `oplus.software.forwardly_freeze`.<br>- `build.prop`: يحتوي على `com.mediatek.expert.mtkcamhelper` في `ro.camera.privileged.3rdpartyApp` بدلاً من `com.oplus.gesture`. | تنظيف `applist.txt` وتوليده من التطبيقات الفعلية فقط؛ إزالة أعلام التطبيقات المحذوفة؛ استبدال `mtkcamhelper` بـ `com.oplus.gesture`؛ استرجاع `oplus.software.forwardly_freeze`. |

---

## 6. قائمة التحقق السريعة لتصحيح `step_my_stock()` في `build_1702_trees.py`

1. **قبل حلقة الحذف:** ترقية `NEW/my_stock/del-app/OppoWeather2` → `NEW/my_stock/priv-app/OppoWeather2` (لتجنب مسح نسخة 17.0.2.302 والرجوع لـ v2.2).
2. **نسخ الملف المفقود:** `my_stock/etc/extension/realme_stock_app_common_extend_features.xml` من `v2/30_tree/` أو `gt2/`.
3. **تحديث `my_stock/etc/extension/com.oplus.app-features.xml`:**
   - إضافة أعلام AI Photo Editor الأربعة (`ai_retoucher`, `ailighting`, `auto_correction`, `eliminate_pen`).
   - تبديل هوستات `uxdesign.icons/language/uxcolor` إلى `allawnos.com` (EU).
   - ضبط `com.android.launcher.INDICATOR_BREENO_ENTRY_ENABLE` إلى `boolean:false`.
   - حذف أعلام `com.oplus.ocar.*` و`sceneservice.public_transport_*` و`travelengine.shake.enable` و`finshell.wallet.official_warranty_url`.
4. **استرجاع `AIMemory`** (واختيارياً `OplusDocumentsReader`, `OPBreathMode`, `Shortcuts`, `CodeBook`) من `IMG302` ليتطابق مع `stage128`.
5. **قرار `Omoji`:** إما تفعيل `com.oplus.omoji` في `app_v2.xml` أو حذف `opex/Omoji.opex` (توفير 141 MB).
6. **تنظيف الهاردوير/الخصوصية:** تعديل `ro.camera.privileged.3rdpartyApp` في `build.prop`، استرجاع `oplus.software.forwardly_freeze` في `com.oplus.oplus-feature.xml`، تعطيل `sys_settings_verify_device_name_config.xml`، ومراجعة `sys_thermal_config.xml` و`applist/applist.txt`.
