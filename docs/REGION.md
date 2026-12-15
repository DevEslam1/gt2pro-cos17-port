# Stage 50 — الريجن (EUEX_all)

## ليه

باتش `fix_p1_lockscreen_aod_region.py` كان شايل مع اللوك سكرين/AOD حاجة **مش** لوك سكرين: تحويل ريجن الجهاز لـEU. الباتش اتمسح، فالجزء ده اتنقل هنا عشان ميضيعش.

## الحقائق (من ستوك GT2 EU)

- `work/unpacked/gt2/my_region/build.prop` → `ro.oplus.image.my_region.type=EUEX_all`
- `work/unpacked/gt2/my_manifest/build.prop` → نفس القيمة
- `work/unpacked/gt2/my_region/etc/extension/com.oplus.app-features.xml` فيه:
  - `com.oplus.lockassistant.region_assistant_server_url = https://regionlock-dist-fr.allawnos.com/`
  - `com.oplus.lockassistant.region_batch_unlock_server_url = https://eu-phone-service.realme.com/`
- الدونور (OnePlus 16 CN) فيه بدالهم مفتاح CN ميت:
  `com.oplus.lockassistant.region_assistant_server_policy_url = https://regionlock-dist-cn.allawntech.com/`
- بورت LockAssistant 17 بيقرا كمان `com.oplus.lockassistant.support_region_batch_unlock` (زي ما P1 أثبت Live).

## السكربت

```bash
python3 v2/scripts/stage50_region.py --tree v2/30_tree          # يطبق
python3 v2/scripts/stage50_region.py --tree v2/30_tree --dry-run # يعرض بس
```

Idempotent: تشغيله مرتين مش بيكرر مفاتيح. بيتحقق قبل الكتابة:
- النوع `EUEX_all` في `my_region` و`my_manifest`
- صفر occurrence للمفتاح CN الميت
- المفاتيح الأوروبية موجودة مرة واحدة
- XML parse سليم

## سايبها CN عن قصد

`phone` / `incallui` / `telecom` (`region_cn`)، `deepthinker` hosts، `usb_service_for_cta` — دي قرارات تحويل ريجن أعمق وبتلمس خدمات حساسة. CHANGELOG P1 سابها عن قصد («framework traps») ولسه مش متغطاة في v2. لو عايز EU كامل، دي مرحلة منفصلة محتاجة اختبار شبكة/مكالمات.

## الترتيب

`stage 10 (base) → … → stage 50 (region) → repack`. متشغّلش `rebase_1701_stock_region.py` كبديل: هو بيظبط `regionmark` بس وسايب نوع `my_region` CN.
