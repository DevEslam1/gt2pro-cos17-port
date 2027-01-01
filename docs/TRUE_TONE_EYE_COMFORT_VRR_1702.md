# توثيق True Tone + Eye Comfort + Visual Comfort + LTPO VRR (بورت ColorOS 17.0.2 — GT2 Pro)

التاريخ: 2027-01-01  
الجهاز: Realme GT 2 Pro (`RMX3301` / `S6E3HC3` Samsung LTPO) — ColorOS `17.0.2`

---

## 1. ملخص ما تم فحصه وتعديله ودمجه في البورت (`v2/30_tree` + `port_builder_app`)

| البند | الملف في البورت | الحالة والسبب |
|---|---|---|
| **Visual Comfort Curves** | `v2/30_tree/my_product/vendor/etc/multimedia_display_visual_comfort_curve.xml` | كان مفقودًا (تم حذفه سابقًا في `stage30_display.py`). أُضيف من دونر OP16 17.0.2 بـ 6 مستويات × 47 نقطة مع ضبط سقف الـ HBM الخارجي من `2000 nit` إلى **`789 nit`** (سقف شاشة GT2 Pro). |
| **Sensor Lock + HBM CCT + Rhythm** | `v2/30_tree/my_product/vendor/etc/samsung1024_s6e3hc3_sensor_lock.xml` | كان مفقودًا. `EyeProtectConfig.parserEyeprotectXmlData()` يبحث عنه بالاسم الدقيق `samsung1024_s6e3hc3_sensor_lock.xml`. بعد إضافته تحمّلت قيم `hbmLux=[7775.0], hbmCct=[78.0]` و`Brightness_Threshold=200` ومنحنيات Day/Night Rhythm (`Lock_Lux=30`, `Lock_Cct=5300/5100`). |
| **تفعيل True Tone افتراضيًا** | `v2/30_tree/my_product/etc/extension/config_product_com.android.providers.settings.xml` | أُضيف `<settings_item name="setting_enable_color_temperature_regulation" value="1" category="system"/>`. |
| **منع Gamma Shifting في الإضاءة المنخفضة (LTPO VRR)** | `v2/30_tree/my_product/etc/oplus_vrr_config.json` | تحديث `oplus_vrr_config.json` (نسخة COS17 `20260918`) بحد أدنى **`30 nit`** كامل: `hw_nit_limit=30`، `hw_nit_limit_pwm=30`، `hw_nit_lower_limit_dark=[30, 2000]`، `sa_backlight_strategy` بـ `30:120` (لوضع 120Hz) و`30:60` (لوضع 60Hz)، و`timeout=4000`. |
| **حماية الملفات في سكريبت البناء** | `v2/scripts/stage30_display.py` + `my_product_fs_config` + `my_product_file_contexts` | إضافة `KEEP_EXTRA = ("multimedia_display_visual_comfort_curve.xml",)` وتحديث `VRR_REQUIRED` و`SA_STRATEGY` وتسجيل الصلاحيات (`0644`, `vendor_configs_file`). |
| **تحديث Port Builder GUI** | `port_builder_app/engine.py` و`v2/port_builder_app/engine.py` | إزالة الكود القديم الذي كان يستبدل `oplus_vrr_config.json` بملف GT2 2022 (`400:30` و`hw_nit_limit=-1`) وجعله يسحب نسخة `v2/30_tree` (`30 nit`) تلقائيًا بدون أي تعديل يدوي من المستخدم. |

---

## 2. المشاكل اللي ظهرت وأسبابها الحقيقية (ممنوع تكرارها!)

### ❌ 1. ممنوع تفعيل `oplus.software.display.intelligent_color_temperature_2.0_support`
- **الخطأ اللي بيحصل:** رعشة واضحة بين الأصفر والأبيض أثناء الانتقال بين True Tone وEye Comfort، وفي `logcat` يطبع `E MatrixConverter: protectCoeff size mismatch: 0` بمعدل 60 مرة في الثانية.
- **السبب الجذري (من `oplus-services.jar`):** عند تفعيل `2.0` (`mIsSupportTrueTone=true`)، كلاس `MatrixConverter.buildScreenPair()` يستدعي `getColorTemperatureBuffer(protectCoeff)` بدل `getRgbMatrixBuffer(R, G, B)`. ملفات معايرة شاشة GT2 Pro الستوك (`samsung1024_s6e3hc3_*_eyeprotect_data.xml`) تحتوي على جداول RGB فقط بدون `<Protect_Coeff>`.
- **الحل المعتمد:** إبقاء `oplus.software.display.intelligent_color_temperature_support` فقط (بدون `2.0`).

### ❌ 2. ممنوع تفعيل `oplus.software.display.dcbacklight_support` على COS17
- **الخطأ اللي بيحصل:** **Bootloop / كراش متكرر لـ `system_server`** بخطأ:
  `FATAL EXCEPTION IN SYSTEM PROCESS: DC backlight handler -> java.lang.SecurityException at OplusFeatureDCBacklight.applyApolloDCMode(OplusFeatureDCBacklight.java:298)`.
- **السبب الجذري:** بالرغم من وجود `/sys/kernel/oplus_display/dimlayer_bl_en` و`display_dc_pcc_para.xml` على GT2 Pro، فإن `OplusFeatureDCBacklight` في COS17 يرسل Binder transaction إلى Apollo/SurfaceFlinger غير مسموح به على vendor GT2 Pro.
- **الحل المعتمد:** إبقاء `dcbacklight_support` محذوفًا من `oplus.product.display_features.xml`.

### ❌ 3. ممنوع تفعيل `oplus.software.display.dual_sensor_support` لـ True Tone
- **السبب:** السنسور الخلفي `tcs3408 Oplus RGB Sensor Rear` (`33171052`) على GT2 Pro مخصص لقراءات AWB للكاميرا (`r, g, b, c, w`) وليس لمعايرة True Tone. السنسور الأمامي `tcs3701` (`33171001`) يخرج `values[0]=CCT` و`values[9]=Lux` بشكل متوافق 100% مع `OplusColorAmbientAdapter` في COS17.

### ❌ 4. ممنوع استخدام `oplus_vrr_config.json` القديم بتاع ستوك 2022 (`hw_nit_limit: -1`, `400:30`)
- **الخطأ اللي بيحصل:** Gamma Shifting واضح ومزعج على الشاشات الغامقة (Dark Mode) في الإضاءة المنخفضة لأن LTPO ينزل إلى 30Hz/10Hz حتى في الضلمة التامة.
- **الحل المعتمد:** استخدام نسخة COS17 في `v2/30_tree/my_product/etc/oplus_vrr_config.json` بحد `30 nit` (`30:120` / `30:60` / `hw_nit_limit=30` / `hw_nit_limit_pwm=30` / `hw_nit_lower_limit_dark=[30, 2000]`).

### ❌ 5. ممنوع تفليش `v2/30_tree` (`17.0.1`) مباشرة فوق جهاز شغال `17.0.2`
- **السبب:** `v2/30_tree/my_product/build.prop` هو قاعدة `17.0.1` (`2026-10-30`) بينما البيلد المبني عبر `port_builder_app` هو `17.0.2` (`2026-12-10`). عند تعديل `my_product` على جهاز `17.0.2` حي، يتم سحب `/dev/block/mapper/my_product_a` من الجهاز وفكه وتعديل الملفات المطلوبة وإعادة ضغطه بـ `mkfs.erofs` بنفس UUID (`816ad0af-373e-437c-8cf5-33b8a1c5b494`)، مع تطبيق نفس التعديلات في `v2/30_tree` عشان تنزل تلقائيًا في أي Build قادم عبر `port_builder_app`.

### ℹ️ 6. سلوك طبيعي: "كام نقلة خفيفة" خلال ثانيتين عند قفل True Tone مع Eye Comfort
- `ColorRampAnimator` ينتقل خلال `2000ms` عبر جدول RGB صحيح من `1000` (بخطوات `5` في `samsung1024_s6e3hc3_eyeprotect_data.xml`)، فتظهر 3–5 درجات لونية خفيفة بدون أي قفزة للأبيض أو خطأ في `MatrixConverter`.

---

## 3. أوامر التحقق السريع بعد أي فلاش
```bash
# 0 كراشات و 0 أخطاء MatrixConverter
logcat -b crash -d | grep -c "SYSTEM PROCESS"     # -> 0
logcat -d | grep -c "protectCoeff size mismatch"  # -> 0

# Visual Comfort + Sensor Lock + VRR 30 nit
dumpsys display | grep -E "mIsSupportVisualComfort|mIsSupportColorTemperatureSensor|visual comfort"
dumpsys color_display | grep -E "hbmLux|dayLockLux|colorTemperatureRegulationEnabled|sensorCCT|sensorLux"
grep -E "30:120|30:60|hw_nit_limit" /my_product/etc/oplus_vrr_config.json
```
