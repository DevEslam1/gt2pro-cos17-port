# تدقيق شامل لقسم `my_product` (Partition #6) — بورت ColorOS 17 لهاتف Realme GT 2 Pro (`RMX3301`)

> **النطاق:** مقارنة شاملة (قراءة فقط — دون أي تعديل على شجرات الروم) بين 4 مصادر:
> 1. **GT2 Stock (`G`)**: `/run/media/eslam/linux/rom/work/unpacked/gt2/my_product` (`216AC_1500_V.1.0...`, شاشة `samsung1024_s6e3hc3`, بطارية `5000 mAh`, معالج `SM8450`)
> 2. **Port v2.2 العامل (`V`)**: `/run/media/eslam/linux/rom/v2/30_tree/my_product` (`216AC_1700_C.1.0...`, ColorOS 17.0.201)
> 3. **Donor Raw 17.0.2.302 (`I`)**: `/run/media/eslam/Data/op16_1702_images/my_product.img` (`PYB110_17.0.2.302(CN01)`, `25825`, `3,493` ملف، يشمل `com.oplus.camera.app.apex`)
> 4. **Port v2.3 الحالي (`P`)**: `/run/media/eslam/Data/op16_1702_port/tree/my_product` (نتيجة `build_1702_trees.py`)

---

## 1. ملخص هيكلي مقارن للمصادر الأربعة

| المجلد / الملف | GT2 Stock (`G`) | Port v2.2 (`V`) | Port 17.0.2.302 (`P`) | Donor Raw 17.0.2.302 (`I`) | ملاحظات رئيسية |
|---|---:|---:|---:|---:|---|
| `build.prop` | 197 مفتاح | 246 مفتاح | 259 مفتاح | — | `P` تسرّب إليه 13 خاصية OP16/LE Audio/BT RF + إصدار `25825` |
| `app/` | 24 | 13 | 14 | 9 | `P` أبقى `app/Keyboard` الصيني (`108.6 MB`) |
| `priv-app/` | 16 | 7 | 13 | 10 | `P` أبقى 6 تطبيقات CN/IR/OP16 (`~320 MB` منها `NewCallSdk` 175 MB!) |
| `del-app/` | 0 | 0 | 4 | 4 | `P` أبقى 4 تطبيقات CN/IR (`~312.6 MB`: Baidu/Sogou/IR/heytapbook) |
| `overlay/` | 19 | 9 | 14 | 32 | `P` ما زال يحتوي على **5 overlays خاصة بـ OP16 (`25825`) / OnePlus**! |
| `apex/` | 0 | 0 | 0 | 1 | `com.oplus.camera.app.apex` (`133 MB`) أُزيل بنجاح في `P` |
| `lib/` & `lib64/` | 2 / 34 | 2 / 42 | 2 / 42 | 0 / 2 | مكتبات `SM8450` والكاميرا + `libdolbyeffect_5.0.so` محفوظة في `P` |
| `vendor/etc/` | 8 ملفات | 16 ملف | 16 ملف | — | شاشة `samsung1024` + 8 ملفات `EyeProtect/samsung1024_s6e3hc3_*` محفوظة في `P` |
| `etc/extension/` | — | 144 ملف | 144 ملف | — | متطابق 100% بين `V` و`P` (شامل فتح تسجيل المكالمات + `stage127`) |
| `etc/permissions/` | 38 ملف | 44 ملف | 44 ملف | — | متطابق 100% بين `V` و`P` |
| `etc/sysconfig/` | 7 ملفات | 5 ملفات | 5 ملفات | — | متطابق 100% بين `V` و`P` |
| `etc/camera/` | 5 ملفات | 9 ملفات | 7 ملفات | — | `P` فقد `mtInputparam.xml` و`mwInputparam.xml` وبه ملفات معايرة `25825` |
| `etc/oplus_vrr_config.json` | 8,539 B (`ADFR2.0`) | 34,962 B (OP16) | 8,539 B (`ADFR2.0`) | — | **تحسّن في `P`:** يستخدم نسخة ستوك GT2 (`hw_enable=false, adfr_enable=true`) |
| `etc/power_profile/` | غير موجود | غير موجود | 1 ملف (`15.9 KB`) | 1 ملف | **BUG خطير:** `battery.capacity=9000` وCPU `3-3-2` خاص بـ OP16! |
| `etc/fusionlight_profile/` & `etc/hw/` | غير موجود | غير موجود | 2 ملف OP16 | 2 ملف | **BUG:** معايرة حساس ضوء `25825` + `usb_params.json` خاص بـ OP16! |
| `cust_osr/` & `cust_ram/` | 0 / 0 | 0 / 0 | 1 / 4 | 1 / 4 | `cust_ram/tier12` يفعّل `panorama_work_station` (مفيد لـ 12GB RAM) |
| `product_overlay/` | `etc` + `framework` | `etc` + `framework` | `etc` + `framework` | `etc` فقط | `camera_155` + `com.oplus.camera.unit.sdk*.jar` متزامنان في `P` |
| `media/` | 244 ملف | 1,882 ملف | 1,880 ملف | — | `bootanimation.zip` (1440×3216) محفوظ؛ لكن `media/spatializer/` (3.85 MB) ما زال موجوداً |

---

## 2. التصنيف (1): MUST Take from Stock / GT2-Specific Port Overrides

هذه الملفات والتعديلات **إلزامية وحرجة للهاردوير**. استبدالها بملفات دونر OnePlus 16 (`25825`) يسبب **توقف الإقلاع (Bootloop)** أو **أعطال شاشة/سطوع/لمس/كاميرا/بلوتوث/بطارية**.

| المسار داخل `my_product/` | المصدر المطلوب | الحالة الحالية في `P` | ماذا ينكسر بالضبط إذا استُبدل بالدونر؟ |
|---|---|---|---|
| `vendor/etc/` (`display_brightness_config_samsung1024.xml`, `display_apollo_list.xml`, `display_curve_map.xml`, `display_dc_pcc_para.xml`, `EyeProtect/samsung1024_s6e3hc3_*.xml`) | **GT2 Stock + v2.2 EyeProtect** | **محفوظ في `P` (سليم)** | الدونر يحمل ملفات شاشة OnePlus 16 (`AA688_P_3_A0041`)؛ غياب `samsung1024` يوقف الجهاز على شعار Realme قبل `/data` mount (كما وثّق `KNOWN_PITFALLS.md`) ويكسر السطوع التلقائي وDC Dimming وEye Care. |
| `etc/oplus_vrr_config.json` | **GT2 Stock** (`ADFR2.0`, `hw_enable=false`, `adfr_enable=true`) | **محفوظ في `P` (سليم)** | شاشة GT2 Pro تعمل بـ LTPO ADFR 2.0 البرمجي؛ استخدام ملف الدونر (`hw_enable=true, adfr_enable=false`) يكسر التردد المتغير LTPO ويسبب تجمّد/ومضات في معدل التحديث. |
| `etc/display_brightness/`, `etc/refresh_rate_config.xml`, `etc/sys_resolution_switch_config.xml`, `etc/sys_display_feature_config.xml`, `etc/multimedia_display_feature_config.xml`, `etc/multimedia_display_brightness_config.xml` | **GT2 Stock / v2.2** | **محفوظ في `P` (سليم)** | تتحكم في تبديل الدقة (`1440×3216` ↔ `1080×2412`) ومنحنيات السطوع وتبديل التردد (`60/90/120Hz`) على شاشة GT2 Pro. |
| `app/com.oplus.gpudrivers.sm8450.api31` + `app/com.oplus.vulkanLayer` | **GT2 Stock / v2.2** | **محفوظ في `P` (سليم)** | تعريفات Adreno 730 (SM8450)؛ غيابها يسبب **توقف الإقلاع على الشعار** أو تعطل SurfaceFlinger/Vulkan (وثّق في `KNOWN_PITFALLS.md`). |
| `app/OplusCamera` (`camera_155_7.006.123`) + `product_overlay/framework/com.oplus.camera.unit.sdk*.jar` + `product_overlay/etc/permissions/com.oplus.camera.unit.sdk_product.xml` + `lib/` (2) + `lib64/` (40 مكتبة كاميرا/SM8450) | **Port Camera 155 + v2.2/GT2 libs** (مع **حذف `apex/com.oplus.camera.app.apex`**) | **محفوظ في `P` (سليم)** | وجود `my_product/apex/com.oplus.camera.app.apex` يتعارض مع `camera_155` ويكسر الإقلاع؛ وغياب `libAPSClient*` / `libAnc*` / `libarcsoft*` / `unit.sdk*.jar` يكسر الكاميرا والوضع الليلي والبورتريه والبانوراما. |
| `app/{LatinImeGoogle,TrichromeLibrary64,WebViewGoogle64}` + `priv-app/{GmsCore,Phonesky,GoogleOneTimeInitializer,GooglePartnerSetup,GTMode}` + `non_overlay/priv-app/GoogleFeedback` | **GT2 Stock / v2.2** | **محفوظ في `P` (سليم)** | الدونر الصيني يشحن `WebViewGoogle64CN` و`AndroidAutoStubCN` بدون Play Store (`Phonesky`) أو `GTMode`؛ استبدالها يكسر متجر Google Play والخدمات ووضع GT Mode. |
| `overlay/{CarrierConfig.platform.8475.8450.7450.apk,ContextualSearchOverlay,GmsConfigOverlayCommonEx,OplusGmsConfigOverlayCommon,aon_framework_res_overlay.display.product.apk,oplus_framework_res_rro_realme.apk}` | **GT2 Stock / v2.2** | **محفوظ في `P` (لكن يتزاحم مع 5 overlays لـ OP16 — BUG!)** | `CarrierConfig.platform.8475.8450.7450` لازمة لمودم SM8450، و`GmsConfigOverlayCommonEx` + `OplusGmsConfigOverlayCommon` لازمة لتشغيل GMS عالمياً، و`oplus_framework_res_rro_realme` لهوية Realme، و`ContextualSearchOverlay` لـ Circle to Search. |
| `etc/extension/` (144 ملف: شامل 99 ملف `*/appfeature.country.dynamic_features.xml` بعد `stage127` + `com.oplus.oplus-feature.xml` بـ `motion_sickness` و`add_more_multiapps` + `feature_com.android.battery.xml` لصحة البطارية) | **v2.2 + `stage127`** | **محفوظ في `P` (سليم)** | استبدالها بالدونر يعيد حظر تسجيل المكالمات في 99 دولة، ويلغي Motion Relief وMulti-App Cloner وBattery Health، ويعيد قيود `actionbutton` المكسورة. |
| `etc/permissions/` (44 ملف) + `etc/sysconfig/{google-initial-package-stopped-states.xml,google_experience.xml,oplus_screenshot_exemptions.xml}` | **v2.2 / GT2 Stock** | **محفوظ في `P` (سليم)** | لازمة لتعريف صلاحيات GMS وGTMode والكاميرا (`com.oplus.camera.unit.sdk`). |
| `build.prop` (قيود SM8450 وإغلاق LE Audio وUniRender وSpatial Audio) | **v2.2 + `stage128` + `DISABLE_LE_AUDIO_PROPS`** | **مطبّق جزئياً (13 خاصية OP16 تسرّبت — BUG!)** | 1) بدون إغلاق 6 خصائص LE Audio/BAP يدخل `com.android.bluetooth` في كراش-لوب كل 8 ثوانٍ (`broadcaster.cc:1532`).<br>2) بدون `ro.oplus.sys.unirender.composeuni.enable=0` تزيد الحرارة والـ jank على SM8450.<br>3) بدون حذف خصائص OP16 (`apollo.data_remapping`, `ogfr.exclusive`, `uwb_uci`, `libVkLayerColorX.so`, إلخ) يتوقف الإقلاع.<br>4) يجب ضبط `ro.sf.lcd_density=480` و`1440,3216` / `1080,2412`. |
| `media/bootanimation/bootanimation.zip` | **v2.2 (دقة `1440×3216`)** | **محفوظ في `P` (سليم)** | أنيميشن OP16 بدقة مختلفة لا تطابق شاشة GT2 Pro WQHD+. |
| `etc/bsp_memory_app_heap_opt_list.xml` | **GT2 Stock / v2.2** | **مفقود في `P` (BUG!)** | قائمة تحسين الـ heap للذاكرة المخصّصة لـ SM8450 (موجودة في `G` و`V`، ضاعت في `P`). |

---

## 3. التصنيف (2): Doesn't Matter / Safe to Keep Donor or Remove (Debloat)

### أ) التطبيقات الصينية وتطبيقات الهاردوير غير الموجود في GT2 Pro (يجب حذفها — توفر **~741 MB** من `super`!)

كل هذه التطبيقات موجودة حالياً في `P` (`op16_1702_port/tree/my_product`) رغم أنها **غير موجودة في `V` أو `G`** ولا فائدة لها على GT2 Pro:

| المسار في `P` | الحجم | السبب والتوصية |
|---|---:|---|
| `priv-app/NewCallSdk` | `175.0 MB` | حزمة 5G NewCall الصينية (China Mobile/Unicom/Telecom) — **احذفها**. |
| `del-app/BaiduInput_U_Product_Del` | `114.6 MB` | لوحة مفاتيح Baidu الصينية — **احذفها**. |
| `app/Keyboard` | `108.6 MB` | لوحة مفاتيح صينية إضافية (لدينا `LatinImeGoogle`) — **احذفها**. |
| `del-app/SogouInput_U_Product_Del` | `101.8 MB` | لوحة مفاتيح Sogou الصينية — **احذفها**. |
| `del-app/heytapbook` | `59.5 MB` | متجر الكتب الصيني HeyTap Book — **احذفها**. |
| `priv-app/RemoteControl` | `57.0 MB` | تطبيق ريموت الأشعة تحت الحمراء (GT2 Pro **لا يملك IR Blaster**) — **احذفها**. |
| `priv-app/AICallAssistant` | `47.3 MB` | مساعد المكالمات الصيني (مرتبط بـ Breeno/CN) — **احذفها**. |
| `priv-app/OVoiceManagerService` | `36.8 MB` | خدمة إدارة الصوت لـ Breeno الصيني (`HeyTapSpeechAssist` محذوف) — **احذفها**. |
| `del-app/ConsumerIRApp` | `36.7 MB` | تطبيق IR Blaster (لا يوجد هاردوير IR في GT2 Pro) — **احذفها**. |
| `priv-app/SystemHelper-release-20260609` | `3.9 MB` | أداة مساعدة/تيليمتري من دونر OP16 — آمن حذفها. |
| `media/spatializer/` | `3.85 MB` | ملفات صوت مكاني ميتة (Spatial Audio معطّل بالكامل في البورت) — آمن حذفها. |

### ب) مكونات لا تفرق / آمن بقاؤها من الدونر أو إزالتها

| المكون | الحالة والتبرير |
|---|---|
| `cust/` (12 إقليم: `APC`, `CN`, `EUEX`, `EUEX-ALL-CUST`, `ID`, `IN`, `JP`, `MEA`, `MX`, `OCA`, `RU`, `US`) | آمن بقاؤها من الدونر (متطابقة بين `V` و`P`). |
| `media/{HoloAudio,quickboot,theme,touchstyle}` + `res/audio/haptic_ringtone/` | آمن بقاؤها من الدونر؛ `res/audio/haptic_ringtone/` تحتوي على نغمات `Whoop_doop.ogg` و`OnePlus_new_feeling.ogg` التي يعتمد عليها `my_stock/build.prop`. |
| `etc/{DexConfig,aisubsystem,breenospeech2,dolby_vision.cfg,regionlock_config.xml,report_rate_config.xml,rf_event_config.xml,string_super_computing.zip,super_computing_config.json,sys_background_vsync_config.xml,sys_dynamic_frame_config.xml,sys_gamespace_gamesettings.xml,sys_global_uni_render_list.xml,sys_multiwindow_frame_config.xml,vocalprominence-whitelist.xml,wifi_*config.xml}` | آمن بقاؤها من الدونر (نفس الطقم العامل بنجاح في `v2.2`). |
| `cust_osr/etc/config/oplus_app_config.xml` | سطر واحد يعطّل `OplusDocumentsReader.apk` فقط على أجهزة `memory="4"` (4GB RAM) — غير مؤثر على GT2 Pro (8/12GB). |
| تطبيقات Google المدمجة في GT2 Stock فقط (`CalendarGoogle`, `Chrome64`, `Gmail2`, `GoogleLens`, `Maps`, `YouTube`, `Gemini`, `Wellbeing`, `GoogleFiles`, `GoogleRestore`, `AndroidAutoStub`) | لا داعي لنقلها من الستوك؛ يمكن تثبيتها وتحديثها بسهولة من Play Store وتوفر مئات الميجابايت من مساحة `super`. |

---

## 4. التصنيف (3): Not in Stock — Safe to Take from Donor at 100% Capability

| المكون / الميزة في `17.0.2.302` | المسار / الخاصية | الفائدة على GT2 Pro (آمن 100%) |
|---|---|---|
| **Ultra HDR Support** (جديد في 17.0.2.302) | `build.prop`: `persist.sys.feature.uhdr.support=true` | تفعيل دعم صور Ultra HDR على شاشة GT2 Pro OLED 10-bit. |
| **Stepless Volume** (جديد في 17.0.2.302) | `build.prop`: `ro.oplus.audio.support.stepless_volume=true` | تحكم سلس ودقيق بمستوى الصوت بدون قفزات حادة. |
| **Panorama Workstation (12GB RAM)** (جديد في 17.0.2.302) | `cust_ram/tier12/etc/extension/com.oplus.oplus-feature.xml` (`oplus.software.wms.panorama_work_station`) | يفعّل وضع تعدد المهام Panorama Workstation تلقائياً على نسخ GT2 Pro 12GB RAM. |
| **Dolby Effect 5.0 Libraries** | `lib64/libdolbyeffect_5.0.so` + `lib64/liboplusdolbyeffect_5.0.so` | مكتبات Dolby 5.0 الحديثة من ColorOS 17 (تعمل بنجاح مع `DolbyServiceBridge`). |
| **ColorOS 17 Utilities** | `app/AmbientLightSeedlingV2`, `app/DeviceSettings`, `app/SmartMediaController` | بطاقات الإضاءة المحيطة، إعدادات الأجهزة الحديثة، والتحكم الذكي بالوسائط. |
| **ColorOS 17 System Overlays** | `overlay/GmsConfigOverlayNoSafetyCenter`, `overlay/NewCallOverlay`, `overlay/OplusConfigOverlayComms` | تهيئات ColorOS 17 الحديثة للاتصالات وGMS (نفس العاملة في `V`). |
| **GMS Security Patch / Version** | `build.prop`: `ro.com.google.gmsversion=17_202610` | إصدار GMS الأحدث المتوافق مع SDK 37 / Android 17. |

---

## 5. الأخطاء والمشاكل المخفية المكتشفة في `my_product` الحالي (`17.0.2.302` / `v2.3`)

تم اكتشاف **9 أخطاء وتسرّبات هاردوير حقيقية من OnePlus 16 (`25825`)** ما زالت موجودة في `op16_1702_port/tree/my_product`:

| # | الخطورة | المشكلة المكتشفة والأدلة الموثّقة | الحل المقترح |
|---|---|---|---|
| **1** | **حرجة (CRITICAL)** | **وجود `etc/power_profile/power_profile.xml` الخاص بـ OnePlus 16!**<br>يضبط `<item name="battery.capacity">9000</item>` (**9,000 mAh** بدل **5,000 mAh** لـ GT2 Pro!)، ويضبط `cpu.clusters.cores` على **`3, 3, 2`** (بدل `4, 3, 1` لـ SM8450)، وقيم استهلاك شاشة OP16 (`109.8 / 177.6 mA`). هذا يُفسد إحصائيات البطارية وحسابات استهلاك التطبيقات وScreen-on Time في النظام! | **حذف** مجلد `my_product/etc/power_profile/` بالكامل (غير موجود في `GT2` أو `V2`؛ النظام يقرأ ملف GT2 الصحيح من `framework-res`/`odm`). |
| **2** | **عالية (HIGH)** | **وجود 5 Overlays خاصة بـ OnePlus 16 (`25825`) / OnePlus داخل `my_product/overlay/`!**<br>- `android_framework_res_overlay.display.product.25825.apk` (`16.7 KB`)<br>- `com.android.SystemUIResOverlay.25825.apk` (`188.6 KB`)<br>- `com.android.wallpaper.livepicker.overlay.25825.apk` (`512.7 KB`)<br>- `framework_res_overlay.network.25825.apk` (`12.6 KB`)<br>- `oplus_framework_res_rro_oneplus.apk` (`12.6 KB` — يتعارض مع `oplus_framework_res_rro_realme.apk`!)<br>`build_1702_trees.py` حذف فقط `CarrierConfigOverlay.product.25825.apk` ونسي هذه الخمسة! | **حذف** كل ملفات `*25825*` و`oplus_framework_res_rro_oneplus.apk` من `my_product/overlay/`. |
| **3** | **عالية (HIGH)** | **هدر `~741 MB` من مساحة `super` في 10 تطبيقات CN / IR Blaster من دونر OP16!**<br>`priv-app/NewCallSdk` (`175 MB`), `del-app/BaiduInput_U_Product_Del` (`114.6 MB`), `app/Keyboard` (`108.6 MB`), `del-app/SogouInput_U_Product_Del` (`101.8 MB`), `del-app/heytapbook` (`59.5 MB`), `priv-app/RemoteControl` (`57 MB`), `priv-app/AICallAssistant` (`47.3 MB`), `priv-app/OVoiceManagerService` (`36.8 MB`), `del-app/ConsumerIRApp` (`36.7 MB`), `priv-app/SystemHelper-release-20260609` (`3.9 MB`). | **حذف** هذه التطبيقات العشرة في `step_my_product()` (ومطابقة قائمة `my_product/{app,priv-app,del-app}` مع `v2.2`). |
| **4** | **عالية (HIGH)** | **تسرّب خصائص LE Audio وRF/SAR ومعايرة هوائي OP16 في `my_product/build.prop`:**<br>- `persist.sys.bt.leacoexist=true` و`ro.oplus.audio.support.a2dp_lea_delay_optimize=true` (بقايا LE Audio رغم تعطيل BAP/LE Audio لعدم دعم HAL!).<br>- `persist.bluetooth.ble.bg_cn.ctrl.mode=1`, `persist.bluetooth.support.sar=CN|IN`, `persist.bluetooth.dc_sar.support=true`, `persist.bluetooth.dc_sar.version=2`, `persist.sys.bluetooth.rssi_offset_of_phone=-10`, `persist.sys.bluetooth.rssi_offset_of_ap_model=0,0,0,0,0,0,0,+5`, `persist.sys.oplus.bt.cs_key_params=true` (إزاحات RSSI وSAR لهوائي OP16!).<br>- `ro.oplus.radio.dual_nr_toggle_enabled=true` (كان `false` في `G` و`V`).<br>- `ro.oplus.image.my_product.version=25825_1700_C.1.0...` (يحمل رقم مشروع `25825` بدل `216AC`). | إضافة هذه المفاتيح إلى `OP16_ONLY_MY_PRODUCT_PROPS` في `build_1702_trees.py` (مع الإبقاء على `uhdr.support=true` و`stepless_volume=true`)، وإرجاع `dual_nr_toggle_enabled=false` ومعرّف `216AC`. |
| **5** | **متوسطة-عالية** | **بقايا معايرة هاردوير OP16 في `etc/fusionlight_profile/` و`etc/hw/`:**<br>- `etc/fusionlight_profile/fusionlight_Main_1_D.json` (`65.7 KB`, يحتوي على `25825` لمعايرة حساس الإضاءة تحت الشاشة لـ OP16).<br>- `etc/hw/usb_params.json` (سجلات Qualcomm USB PHY خاصة بلوحة OP16). | **حذف** `my_product/etc/fusionlight_profile/` و`my_product/etc/hw/` (غير موجودين في `G` أو `V`). |
| **6** | **متوسطة** | **ملفات معايرة كاميرا OP16 (`25825`) وفقدان ملفين في `etc/camera/`:**<br>`mtInputparam.xml` و`mwInputparam.xml` (موجودان في `G` و`V`) مفقودان في `P`، بينما `mtCalibrationCfg.xml` و`mwCalibrationCfg.xml` و`mt105CalibrationCfg.xml` في `P` تحمل معرف `25825` (OP16) بدلاً من نسخ `GT2`/`V2`. | نسخ `etc/camera/{mtCalibrationCfg.xml,mwCalibrationCfg.xml,mtInputparam.xml,mwInputparam.xml}` من `v2/30_tree/my_product/etc/camera/` (أو `gt2`). |
| **7** | **متوسطة** | **فقدان `etc/bsp_memory_app_heap_opt_list.xml` في `P`:**<br>موجود في `G` و`V` (`860 B`)، وغائب عن `P`. | نسخه من `v2/30_tree/my_product/etc/bsp_memory_app_heap_opt_list.xml`. |
| **8** | **منخفضة-متوسطة** | **وجود `etc/atomconfig.xml` (تيليمتري AtomTracker بحد `81.9 MB/day`) في `P`:**<br>غير موجود في `G` أو `V`. | حذفه من `my_product/etc/atomconfig.xml`. |
| **9** | **منخفضة** | **وجود `media/spatializer/` (`3.85 MB`) ومرجع `25825` في `etc/settings/nfc_payment_animation.json`:**<br>ملفات صوت مكاني غير مستخدمة بعد تعطيل Spatial Audio. | حذف `my_product/media/spatializer/`. |

---

## 6. قائمة التحقق السريعة لتصحيح `step_my_product()` في `build_1702_trees.py`

1. **حذف ملفات هاردوير OP16 القاتلة:**
   - `my_product/etc/power_profile/` (`battery.capacity=9000`, CPU `3-3-2`)
   - `my_product/etc/fusionlight_profile/` (`25825` ambient light)
   - `my_product/etc/hw/` (`usb_params.json`)
   - `my_product/etc/atomconfig.xml`
   - `my_product/media/spatializer/`
2. **حذف الـ 5 Overlays الخاصة بـ OP16/OnePlus:**
   - كل `my_product/overlay/*25825*` + `my_product/overlay/oplus_framework_res_rro_oneplus.apk`.
3. **حذف الـ 10 تطبيقات CN/IR Bloat (توفير ~741 MB من `super`):**
   - `app/Keyboard`, `priv-app/{AICallAssistant,NewCallSdk,OVoiceManagerService,RemoteControl,SystemHelper-release-20260609}`, `del-app/{BaiduInput_U_Product_Del,ConsumerIRApp,SogouInput_U_Product_Del,heytapbook}`.
4. **استعادة المفقود من `v2/30_tree/my_product`:**
   - `etc/bsp_memory_app_heap_opt_list.xml`
   - `etc/camera/{mtCalibrationCfg.xml,mwCalibrationCfg.xml,mtInputparam.xml,mwInputparam.xml}`
5. **تنظيف `my_product/build.prop`:**
   - حذف خصائص LE Audio (`persist.sys.bt.leacoexist`, `ro.oplus.audio.support.a2dp_lea_delay_optimize`) وخصائص OP16 BT RF/SAR الـ 7 (`ble.bg_cn.ctrl.mode`, `support.sar`, `dc_sar.*`, `rssi_offset_*`, `cs_key_params`)، وضبط `ro.oplus.radio.dual_nr_toggle_enabled=false` مع الإبقاء على `persist.sys.feature.uhdr.support=true` و`ro.oplus.audio.support.stepless_volume=true`.
