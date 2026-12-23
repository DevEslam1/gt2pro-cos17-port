# Stage 123 — Egyptian carrier profiles

## الهدف

إضافة/إصلاح بروفايلات مشغلي مصر الأربعة في `my_region` مع تفعيل
VoLTE وVoWiFi و5G SA وVoNR وIMS، والحفاظ على APNs المصرية الموجودة.

| Carrier ID | Operator | MCC/MNC |
|---|---|---|
| `1308_Orange-EG` | `EG-Orange` | `60201` |
| `1551_Vodafone-EG` | `EG-Vodafone` | `60202` |
| `1257_Etisalat` | `EG-Etisalat` | `60203` |
| `1258_WE` | `EG-WE` | `60204` |

## الملفات المتعدّلة

لكل مشغل:

- `my_region/global/etc/extension/<carrier_id>/carrierReady/oplus_carrier_config.xml`
- `my_region/global/etc/extension/<carrier_id>/carrierReady/com.oplus.app-features.xml`

الملف الرئيسي:

- `my_region/etc/oplus_carrier_config.xml`
  - بلوكات المشغلين الأربعة بين
    `<!-- BEGIN stage123 Egypt carriers -->` و
    `<!-- END stage123 Egypt carriers -->`، وكل بلوك فيه `mccmnc` والمفاتيح
    الأساسية.

كذلك تم تحديث:

- `config/my_region_fs_config`
- `config/my_region_file_contexts`

بمدخلات المجلدات والملفات الجديدة.

## إعدادات البروفايل

- VoLTE / VoWiFi: status وvisible = 1، وpreferred/roaming preferred mode = 1.
- 5G SA / VoNR / Vo5G: `fiveg_visible=1`, `vo5g_visible=1`,
  `smart5g_status=1`, `smart5g_visible=1`.
- IMS: `carrier_allow_transfer_ims_call_bool=true`,
  `carrier_allow_transfer_cs_call_bool=true`, `hide_ims_apn_bool=false`.
- أيقونات HD: `display_hd_audio_property_bool=true`,
  `display_hd_plus_icon_bool=true`.
- قائمة الشبكات: 5G/4G/3G auto و4G/3G auto و3G auto، مع قيم `33;9;0` و`9;0`
  و`oplus_2g_only_auto:hide`.
- مفتاح SA في إعدادات SIM وVoNR/Vo5G/HD icons وVoWiFi tile/help.
- GPS SUPL: `supl.google.com:7275` و`0x20004` مع `gps.nfw_proxy_apps=com.oplus.locationproxy`.
- Vodafone: تم إصلاح `volte_visible` من 0 إلى 1.
- Etisalat: محتفظ بـ`com.android.phone.simsettings.disable_vowifi_on_airplaneon_dynamic`.
- WE: كان مجلدها ناقص واتعمل بالكامل.

## APNs

`my_product/etc/apns-conf.xml` الأصلي فيه APNs مصرية كاملة واتحافظ عليها
واتعمل لها تحقق:

- `default` + `ims` لكل المشغلين الأربعة.
- `mms` لـOrange وEtisalat وWE.
- `xcap` لـVodafone.

## التحقق الثابت

```bash
python3 v2/scripts/stage123_egypt_carriers.py --check
```

## اختبار على الجهاز

1. شغّل خط مصري وشوف إعدادات SIM/الشبكة: خيارات VoLTE وVoWiFi و5G SA/VoNR.
2. `adb shell dumpsys carrier_config | grep -iE '6020[1-4]|volte|vowifi|vonr'`
3. `adb shell content query --uri content://telephony/carriers --where "mcc='602'"`
   للتأكد من ظهور APNs المتاحة.
4. جرّب مكالمة VoLTE ومكالمة مع تفعيل VoWiFi (حسب دعم الخط من المشغل).
5. `adb shell dmesg | grep -i avc` بعد الإقلاع.

## ملاحظة

الصور/الـzip لم تُعد إعادة تعبئتها أو تفليشها في هذه الخطوة.
