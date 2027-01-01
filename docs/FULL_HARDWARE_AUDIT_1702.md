# تقرير الفحص الشامل للهاردوير والسوفتوير (ColorOS 17.0.2 — Realme GT 2 Pro `RMX3301`)

التاريخ: 2027-01-01  
البيلد المفحوص على الجهاز: `RMX3301_17.0.2(Dev_Eslam)` — كيرنل `WildCustom v3.4 HZ250` — سلوت نشط `_a`

---

## 1. ملخص الحالة التنفيذي

| المنظومة | الحالة | أبرز التفاصيل الموثّقة |
|---|---|---|
| **الشاشة + True Tone + Eye Comfort + Visual Comfort + VRR** | ✅ 100% ومختبر لايف | `profile=DEFAULT` (بدون `2.0_support` لمنع رعشة `protectCoeff`)، ملف `multimedia_display_visual_comfort_curve.xml` (6 مستويات × 47 نقطة، سقف `789 nit`)، ملف `samsung1024_s6e3hc3_sensor_lock.xml` (`hbmLux=[7775.0], hbmCct=[78.0]`)، `oplus_vrr_config.json` (COS17 `20260918` بحد `30 nit`)، `dcbacklight_support` محذوف لمنع Bootloop. التفاصيل الكاملة في `TRUE_TONE_EYE_COMFORT_VRR_1702.md`. |
| **تعطيل `zygote_next` نهائيًا** | ✅ مدمج ومفلّش ومختبر | `system_ext/etc/init/gt2pro_disable_zygote_next.rc` مدمج في `v2/30_tree` ومفلّش على `system_ext_a`. اختبار الضغط (`setprop persist.zygote.zygote_next.start_on_boot true`) أعاد القيمة فورًا إلى `false` وبقيت الخدمة `stopped`. |
| **الصوت (Audio & Dolby Atmos)** | ✅ 100% بدون أخطاء | كارت `waipio-mtp-snd-card`، خدمات `audioserver` + `audio-hal` + `audioadsprpcd` + `media.audio.qc.codec`، Dolby `DAP` (`dms360@2.0`) + `Audiox Dolby Bridge` مفعّلان على `AudioOut_25` (`48kHz PCM_FLOAT`, `Enabled=y, Suspended=n`)، `deep_buffer` 24-bit + `compressed_offload` + `aaudio.mmap_policy=2`، و`0` أخطاء في `logcat`. |
| **المايكات ومعايرة ACDB** | ✅ مطابق للستوك 100% | **98 ملفًا** مطابقًا Byte-for-Byte لستوك GT2 Pro (`mixer_paths_waipio_mtp.xml`, `resourcemanager_waipio_mtp.xml`, `odm/etc/acdbdata/acdb_cal.acdb`, `nn_ns_models`, `nn_vad_models`)، **`0` مفقود**. الـ 3 ملفات المعدّلة فقط هي `audio_policy_configuration.xml` (USB/deep_buffer) ومسارات المايكات سليمة، و`fluence.voicecall=true` و`fluence.speaker=true` و`voice_gain_adaptive=true`. |
| **الفايبريشن والـ O-Haptics** | ✅ 100% ومعاير لايف | موتور `PM8350B qcom-hv-haptics` (`vibrator_type=8151`, `lra_frequency_hz=176 Hz`, `vmax=1680 / fifo_vmax=8900`)، خدمات `vendor.oplus.hardware.vibrator-service` + `linearmotor`، ملفات `/my_product/etc/vibrator/*` و`/odm/etc/vibrator/8116/{def,soft}/*.bin` و79 نغمة هبتك (`output158HZ/ringtones`). `OplusPrebakedSegment` يعمل فعليًا. |
| **الواي فاي (`QCA6490 / WCN6855`)** | ✅ بأعلى كفاءة | Wi-Fi 6 (`802.11ax`) + `2x2 MIMO` (`gEnable2x2=1`, `VHT-NSS 2`, `80MHz`) + Beamforming + Low Latency + Dual Wi-Fi + WPA3/OWE/TDLS. النطاق التنظيمي `EG: DFS-ETSI` (`23 dBm` على 5GHz و`20 dBm` على 2.4GHz). `0` أخطاء. |
| **البلوتوث (`Bluetooth 5.3`)** | ✅ بأعلى كفاءة | `BTFW.HSP.2.1.0`، `A2dpOffloadEnabled=true`. الكوديكات المدعومة: `SBC, AAC (ABR), aptX, aptX TWS+, aptX HD, aptX Adaptive R2.1 (vendor), LDAC, LHDC v3/v5` + `LHDC_RING` + `aptX Voice` + `BQR Choppy Heal`. `LE Audio BAP` معطل عمدًا للاستقرار. |
| **السنسورات والتاتش** | ✅ كلها متعرّفة وشغالة | `bmi26x` (Accel/Gyro)، `ak0991x` (Mag)، `tcs3701` (Front ALS/RGB/CCT/Prox)، `tcs3408` (Rear ALS/RGB/Flicker)، `sx933x` (SAR)، `pedometer`، `pocket`، `palm`، `camera_protect`، وعقد `/proc/touchpanel/` كاملة. لا يوجد أي HAL في حالة `restarting` أو فاشل. |
| **الأداء، الذاكرة، الشحن، الشبكة، الكاميرا، الحماية** | ✅ مستقر 100% | CPU على `walt`، GPU Adreno 730 (`msm-adreno-tz`, `220–818 MHz`)، ZRAM `4 GB` بضغط `lz4`، VoLTE على الشريحتين (`Vodafone` + `Etisalat`) + Dual 5G NR (`isNrAvailable=true` على Vodafone) + IWLAN/VoWiFi، شحن وحرارة طبيعية (`34°C`) مع `charger-V12` و`horae` و`thermal-engine-v2`، **5 كاميرات** متعرّفة، بصمة ووجه وNFC وGPS تعمل، `verifiedboot=green / locked=1 / debuggable=0`. |
| **الاستقرار العام واللوجات** | ✅ نضيفة تمامًا | `system_server crashes = 0`، `dmesg err+ = 0`، `avc: denied = 0`. |

---

## 2. تفاصيل التعديلات المدمجة في شجرة البورت + `Port Builder`

### شجرة البورت (`v2/30_tree`)
1. `my_product/vendor/etc/multimedia_display_visual_comfort_curve.xml` — 6 مستويات × 47 نقطة، سقف HBM مضبوط على `789 nit`.
2. `my_product/vendor/etc/samsung1024_s6e3hc3_sensor_lock.xml` — تفعيل `hbmLux/hbmCct` ومنحنيات `Comfortable Rhythm` و`Brightness_Threshold=200`.
3. `my_product/etc/extension/config_product_com.android.providers.settings.xml` — تفعيل `setting_enable_color_temperature_regulation=1` افتراضيًا.
4. `my_product/etc/oplus_vrr_config.json` — نسخة COS17 `20260918` بحد `30 nit` (`30:120` / `30:60`، `hw_nit_limit=30`، `hw_nit_limit_pwm=30`، `hw_nit_lower_limit_dark=[30, 2000]`، `timeout=4000`).
5. `my_product/etc/permissions/oplus.product.display_features.xml` — إبقاء `intelligent_color_temperature_support` فقط (بدون `2.0_support` وبدون `dcbacklight_support`).
6. `system_ext/etc/init/gt2pro_disable_zygote_next.rc` — تعطيل دائم لـ `zygote_next` مع triggers لمنع النظام من إعادة تفعيله.
7. تحديث `v2/scripts/stage30_display.py` (`KEEP_EXTRA`, `VRR_REQUIRED`, `SA_STRATEGY`) + تسجيل كل الملفات الجديدة في `my_product_{fs_config,file_contexts}` و`system_ext_{fs_config,file_contexts}`.

### برنامج البناء (`Port Builder`)
- تعديل `port_builder_app/engine.py` و`v2/port_builder_app/engine.py` لإزالة الكود القديم الذي كان يستبدل `oplus_vrr_config.json` بملف 2022 (`400:30` / `hw_nit_limit=-1`)، وجعله يسحب نسخة `30 nit` تلقائيًا من `v2/30_tree` بدون أي تدخل يدوي من المستخدم.
- اجتياز فحص `py_compile` للنسختين وفحص `python3 v2/scripts/stage30_display.py --check`.

---

## 3. ملاحظات طبيعية / غير مؤثرة ظهرت في الفحص

1. **`VibrationScaler: Got unexpected vibration intensity: 2000`:** طبيعي في ColorOS لأن Oplus تستخدم نطاق `0..2400` بدل `1..3` في AOSP.
2. **`mHasSpatializerEffect: false`:** خاص بـ AOSP Spatializer العام؛ Dolby Atmos يقوم بالدور على GT2 Pro.
3. **`DisplayPanel_Session: setDisplayPanelFeatureValue FeatureID = 184 failed`:** Feature خاص بلوحة OP16 وغير موجود على لوحة `S6E3HC3`.
4. **كراش Direct Boot لحظي في `com.android.contacts` (`CloudKitLogThread`):** يحدث أحيانًا قبل فك قفل الشاشة بعد الإقلاع (`credential encrypted storage not available until user is unlocked`) ولا يتكرر بعد فتح القفل.
5. **`OplusLog_device_manager: grantDeviceIconUriToMyDevices failed`:** صلاحية أيقونة في HeyTap Accessory، غير مؤثرة.
6. **`com.BanqueMisr.MobileBanking`:** ظهر له `ANR` سابق في `WaApduService` (NFC) — يُفضّل استثناؤه من تحسين البطارية إذا استُخدم للدفع عبر NFC.
7. **اختياري لسماعات `aptX Adaptive`:** الـ vendor يدعم `aptxadaptiver2` بالفعل؛ لو لم يُختَر تلقائيًا مع سماعة متوافقة يمكن إضافته إلى `persist.bluetooth.a2dp_offload.cap`.

---

## 4. ما يحتاج اختبارًا عمليًا باليد فقط (خارج نطاق ADB)

- تجربة الـ 3 ميكروفونات في مكالمة فعلية وتسجيل صوت وفيديو.
- تجربة الشحن السريع SuperVOOC 65W ومنفذ USB-C OTG / سماعات Type-C.
- تجربة تثبيت إشارة GPS (Lock) في مكان مفتوح.
- تجربة الدفع بـ NFC.

---

## 5. مراجعة معمارية سريعة (Port vs ColorLab v3.9)

- **يبقى في البورت:** إصلاحات الهاردوير والنظام الأساسية (`gt2pro_disable_zygote_next.rc`، ملفات الشاشة/المعايرة/VRR، الـ Native patches مثل SoftAP 5G وDual Flash، والـ daemons الخفيفة في `system_ext/bin/`).
- **يبقى في ColorLab:** تفضيلات المستخدم والـ Spoofing والـ Control Center Scale وApp Freezer وPer-App Profiles وAutomation وFlasher.
- **تحسين مقترح لاحقًا:** إضافة فحوصات `True Tone / Visual Comfort / Sensor Lock / VRR 30 nit / zygote_next=stopped` إلى `Port Doctor` داخل ColorLab للتحقق بضغطة واحدة بعد أي بيلد جديد.
