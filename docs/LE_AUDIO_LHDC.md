# Stage 122 — LE Audio + Auracast + LHDC

## الهدف

تفعيل LE Audio (BAP unicast + broadcast / Auracast) والبروفايلات المرتبطة
به (VCP / CSIP / MCP / CCP) وLHDC v3/v5 على GT2 Pro من غير تعديل الكيرنل
المقفول WildCustom v3.4.

## السبب والحل

- نسخة GT2 الأصلية كانت ناقصة/مقفولة فيها مفاتيح LE Audio وLHDC، بينما
  Donor ColorOS 17 والـBluetooth stack الموجودين في التري (`oplus_bluetooth_common_ext.jar`,
  `soc_bluetooth_ext.jar`, QTI Bluetooth audio HAL) بيدعموا الميزات دي.
- الكيرنل v3.4 فيه `CONFIG_BT_LE=y`، ودعم L2CAP ECRED في شجرة 5.10
  unconditional (مفيش Kconfig toggle ليه).
- Stage 122 بتعدّل `build.prop` فقط، من غير أي تعديل على الكيرنل أو APK أو
  SELinux أو ملفات `.sha256` الخاصة بالـprecompiled policy.

## الملفات والمفاتيح

### `my_product/build.prop`

- `persist.sys.oplus.bt.le_audio=true`
- `persist.sys.oplus.bt.le_audio_white_list_enable=true`
- `persist.sys.oplus.bt.le_audio_over_spp=true`
- `bluetooth.profile.bap.broadcast.assist.enabled=true`
- `bluetooth.profile.bap.broadcast.source.enabled=true`
- `bluetooth.profile.bap.unicast.client.enabled=true`
- `bluetooth.profile.vcp.controller.enabled=true`
- `bluetooth.profile.csip.set_coordinator.enabled=true`
- `bluetooth.profile.mcp.server.enabled=true`
- `bluetooth.profile.ccp.server.enabled=true`
- `persist.vendor.bluetooth.leaudio_mode=ums-cg`
- `persist.vendor.bluetooth.3rd.lhdcv5.support=true`
- `persist.vendor.bluetooth.3rd.lhdcv3.support=true`
- `ro.oplus.audio.support.LHDC_RING=true`
- `persist.bluetooth.spatial_audio_support=true`
- `ro.audio.spatializer_headtracking_support_hogp=true`
- `ro.audio.spatializer_enabled=true`
- `ro.audio.spatializer_type=oplus`
- `audio.spatializer.pose_predictor_type=1`

### `system_ext/etc/build.prop`

- `bluetooth.hfp.codec_aptx_voice.enabled=true`
- `bluetooth.hfp.swb.aptx.power_management.enabled=true`
- `ro.bluetooth.leaudio_offload.supported=true`
- `persist.bluetooth.leaudio_offload.disabled=false`
- `persist.bluetooth.leaudio.bypass_allow_list=true`
- `bluetooth.leaudio.dual_bidirection_swb.supported=true`
- `persist.bluetooth.a2dp.lhdc=true`

اتركنا `persist.bluetooth.leaudio.allow.multiple.context=false` بقيمته
الأصلية من GT2.

## التحقق الثابت

```bash
python3 v2/scripts/stage122_le_audio_lhdc.py --check
```

الـcheck بيتأكد من كل المفاتيح في الملفين، ومن وجود `CONFIG_BT_LE=y` في
`kernels/wild-510/out/wild_custom_v3.4.config` من غير أي تعديل على الكيرنل.

## اختبار على الجهاز (بعد الـrepack/الفلاّش)

1. `adb shell getprop persist.sys.oplus.bt.le_audio` → `true`
2. `adb shell getprop persist.bluetooth.a2dp.lhdc` → `true`
3. `adb shell getprop persist.vendor.bluetooth.3rd.lhdcv5.support` → `true`
4. `adb shell dumpsys bluetooth_manager | grep -iE 'leaudio|le_audio|bap|broadcast|codec'`
5. وصّل سماعة LE Audio وتأكد من ظهور خيار LE Audio / Auracast في إعدادات
   البلوتوث، ومن اختيار LHDC مع سماعة LHDC.
6. `adb shell dmesg | grep -i avc` لمتابعة أي SELinux denial غير متوقع.

## ملاحظة

الكيرنل v3.4 مقفول ومش جزء من تعديلات الـstage. الصور/الـzip لم تُعد إعادة
تعبئتها أو تفليشها في هذه الخطوة.
