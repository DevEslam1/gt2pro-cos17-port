# Stage 124 — Manual charge limit (80 / 85 / 90%)

## الهدف

حد يدوي لشحن البطارية عند 80% أو 85% أو 90% مع:
- إيقاف الشحن تلقائياً عند الحد.
- استئناف الشحن تلقائياً لما البطارية تنزل 5% تحت الحد (مثلاً 75% لحد 80%).
- تطبيق بإعدادات، وQuick Settings tile، وإشعار دائم فيه زر Turn off.
- من غير أي تعديل على الكيرنل المقفول WildCustom v3.4.

## المعمارية

1. تطبيق priv-app: `com.gt2pro.chargelimit`
   - `MainActivity`: اختيار 80 / 85 / 90 / Off + عرض نسبة البطارية.
   - `ChargeTileService`: الضغط على التايل يلف
     `80 → 85 → 90 → Off`، والضغط المطوّل يفتح الإعدادات.
   - إشعار دائم بالحالة مع زر `Turn off` (وأيضاً يفتح التطبيق بالضغط).
   - يقرأ/يكتب `Settings.Global` بالمفتاح `gt2pro_charge_limit`
     (`0` / `80` / `85` / `90`).

2. Daemon: `/system_ext/bin/gt2pro_charge_limit.sh`
   - init service باسم `gt2pro_charge_limit` بصلاحية `root` وSELinux domain `shell`.
   - يبدأ بعد `sys.boot_completed=1`، ويقرأ الإعداد كل ثانيتين.
   - يكتب في `/sys/class/oplus_chg/common/chg_up_limit` الصيغة:
     - مفعّل: `1,<limit>,0,<limit-5>,0`
     - متوقف: `0,0,0,0,0`
   - الكيرنل هو اللي بينفذ stop/resume عبر
     `monitor_ui_soc_to_enable_chg_up_limit`؛ الـdaemon بس بيوصل الحالة.
   - لأن kernel show buffer بيحتفظ ببواقي قديمة بعد كتابة أقصر، المقارنة
     بتتم على أول 5 حقول فقط (`cut -d, -f1-5`).

3. الصلاحيات والـSELinux:
   - `system_ext/etc/permissions/privapp-permissions-com.gt2pro.chargelimit.xml`:
     `WRITE_SECURE_SETTINGS` للـpriv-app.
   - `system_ext/etc/default-permissions/gt2pro_charge_limit.xml`:
     منح مبدئي لـ`POST_NOTIFICATIONS` (مع طلب وقت التشغيل كـfallback).
   - `system_ext/etc/sysconfig/charge_limit.xml`: `allow-in-power-save`.
   - `system_ext/etc/init/gt2pro_charge_limit.rc`:
     `chmod 0666 /sys/class/oplus_chg/common/chg_up_limit` عند `on boot`
     و`on property:sys.boot_completed=1`، ثم `start gt2pro_charge_limit`.
   - `vendor/etc/selinux/vendor_sepolicy.cil` و`vendor_sepolicy_debug.cil`:
     بلوك Stage 124 بإذن `shell` على `vendor_sysfs_usb_supply`
     (file/lnk_file/dir).
   - ملفات `.sha256` والـprecompiled policy binaries الخاصة بـStage 104
     لم تُلمس؛ الإقلاع مستمر في مسار `secpolicyd` اللي بيعمل compile للـCIL.

## الملفات المضافة

داخل `v2/30_tree/system_ext/`:

- `priv-app/ChargeLimit/ChargeLimit.apk` (موقّع ومُحاذى، `classes.dex` STORED)
- `bin/gt2pro_charge_limit.sh` (0755)
- `etc/init/gt2pro_charge_limit.rc`
- `etc/permissions/privapp-permissions-com.gt2pro.chargelimit.xml`
- `etc/default-permissions/gt2pro_charge_limit.xml`
- `etc/sysconfig/charge_limit.xml`

مع إدخالات `system_ext_fs_config` و`system_ext_file_contexts` المطلوبة.

المصادر في `v2/50_patches/bake_src/charge_limit/` و
`v2/50_patches/bake_src/gt2pro_charge_limit.sh`.

## التحقق الثابت

```bash
python3 v2/scripts/stage124_charge_limit.py --check
```

ويتضمن:
- `apksigner verify` للـAPK، وفحص `classes.dex` والـresources والـmanifest.
- مطابقة الـdaemon المثبت مع المصدر وmode 0755.
- فحص init rc والـXML والـfs_config/file_contexts.
- فحص بلوك CIL في النسختين، وعدم وجود marker مكرر.

## اختبار على الجهاز (بعد الـrepack/الفلاّش)

1. افتح تطبيق **Charge Limit** واختار 80% مثلاً.
2. `adb shell settings get global gt2pro_charge_limit` → `80`
3. `adb shell cat /sys/class/oplus_chg/common/chg_up_limit`
   → أول 5 حقول `1,80,0,75,0`
4. شيل الشاحن/رجّع الشحن وتأكد أن الشحن بيقف عند 80% ويرجع لما ينزل
   تحت 75% (اختبار عملي محتاج وقت/جهاز).
5. من الـQuick Settings ضيف تايل **Charge Limit** وجرّب اللف
   80 → 85 → 90 → Off، والضغط المطوّل يفتح التطبيق.
6. جرّب زر **Turn off** في الإشعار → الإعداد يرجع `0` والـsysfs يبقى
   `0,0,0,0,0`.
7. `adb logcat -s gt2pro_charge_limit` لمتابعة تطبيق الحد، و
   `adb shell dmesg | grep -i avc` لأي SELinux denial.

## ملاحظة

الصور/الـzip لم تُعد إعادة تعبئتها أو تفليشها في هذه الخطوة.
