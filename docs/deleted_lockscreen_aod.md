# باتشات اللوك سكرين / AOD — اتمسحت (2026-12-12)

بأمر المستخدم: **كل باتشات اللوك سكرين/AOD اتشالت** من `work/` ومن نسخ `patches/`. الملف ده بيحفظ **الخلاصة الفنية** اللي كانت جواها (مش الكود) عشان لو احتجناها في v2 نعيد بناءها من المصادر صح.

## اللي اتمسح

| الملف (work + patches) | كان بيعمل إيه | حقائق قابلة لإعادة الاستخدام |
|---|---|---|
| `fix_p1_lockscreen_aod_region.py` | P1: قارن ستوك GT2 مع بورت 201 | 1) ستوك GT2 فيه `my_product/etc/extension/feature_common_com.android.systemui.xml` وجواه `com.android.systemui.disable_fp_blind_unlock` (بورت 201 كان ناسيه). 2) ستوك GT2 فيه `my_stock/etc/extension/feature_aod.xml` + مفتاح `com.oplus.aod.support_app_host=https://aodscene-service-fr.allawnos.com` في `my_stock/etc/extension/com.oplus.app-features.xml`. 3) ريجن ستوك GT2 = `EUEX_all`. 4) مفاتيح LockAssistant EU: `com.oplus.lockassistant.region_assistant_server_url=https://regionlock-dist-fr.allawnos.com/` + `support_region_batch_unlock`. |
| `fix_p2_p3_lockscreen_aod_hal.py` | P2/P3: panoramic AOD + نقل RROs | ستوك GT2 مفيهوش `com.oplus.systemui.panoramic_aod.enable` (القيمة false كانت اختيار حتمي مش إصلاح). نقل RROs البصمة لـ`product/overlay` **اتعكس** بعد شكوى «بصمتين» — السلوك الصح هو `my_product/overlay` غير المتقراءة. |
| `fix_lockscreen_brightness.py` | توحيد سطوع اللوك سكرين مع الهوم (Apollo/HWC) | الفكرة كانت: `fingerprint_disable_dimlayer` + `reduce_brightness_rm` موجودين في ستوك GT2، و`usehwc=1`. القيم دي بتتعارض مع سياسة السطوع الجديدة (v2: ملف واحد مالك السطوع). |
| `fix_lockscreen_hwc_and_charging_ota.py` | HWC Apollo + Smart Charging زي OTA | `persist.brightness.apollo.usehwc=1` + `persist.brightness.apollo=0` (لتفادي SecurityException على transact 99992). تنظيم `feature_com.android.battery.xml` (يتبقى `com.oplus.battery.support.smart_refresh`، ويشيل `life.mode.notificate` و`batteryhealth`). شيل `os.charge.endurance.mode.support` من `com.oplus.oplus-feature.xml`. |
| `apply_lockscreen_fixes.py` | أمن اللوك سكرين (KeyMint/Gatekeeper) + eID/NFC | `ro.product.first_api_level=31`، `ro.vendor.build.security_patch=2026-03-01`، شيل eID HAL بتاع NE2210 (`ro.oplus.eid.enable.state=1` + service/.so/rc/VINTF)، وشيل `vendor/etc/permissions/android.hardware.nfc.ese.xml` الزيادة. **دي مش لوك سكرين UI — دي أمن/أجهزة؛ لازم تتعاد في stage الهاردوير لو محتاجة.** |

## لسه موجود وبيلمس نفس المنطقة (مش باتش لوك سكرين)

- `work/port_155_display_camera.py`: **اتصلّح 2026-12-12** — بلوك `panoramic_aod` اتشال خلاص، والسكربت بقى شاشة/سطوع/كاميرا فقط (النسخة في `patches/` اتزامنت والـhash اتحدّث).
- `work/revert_session_to_stock.py`: أداة جلسة بترجّع backups فيها P1/P2 — مش باتش، لكنها مصدر اللبس القديم. مش هتستخدم في v2.
- `work/rebase_1701_my_product.py`: فيه تعليق عن `KeyguardFeatureOption.getUdfpsType()` و`fingerprint_disable_dimlayer` (سطوع بصمة، مش AOD). لسه موجود لحد ما مرحلة البصمة تتكتب.
- `work/bake_fp_display_into_rom.py`, `fix_sf_fod_boost.py`, `revert_fp_rros_to_my_product.py`: بصمة/UDFPS — مش لوك سكرين/AOD، فماتمسحوش.

## قرار v2

- الريجن `EUEX_all` **اتعمل فعليًا** في `v2/scripts/stage50_region.py` (متجرّب: مرتين = no-op) — راجع `v2/docs/REGION.md`.
- `feature_aod.xml` / AOD host و`disable_fp_blind_unlock` هيبقوا قرار **stage 40 (fingerprint/AOD)** لو لزم الأمر — من غير باتشات قديمة.
- مفيش أي كود من الملفات الخمسة دي هيتنقل لـv2؛ اللي فوق مجرد مرجع.
