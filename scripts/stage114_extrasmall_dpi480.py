#!/usr/bin/env python3
"""
stage114_extrasmall_dpi480.py:
Permanent non-LSPosed Task 1 implementation:
1. Build & sign static RRO Gt2ExtraSmallDisplayOverlay.apk targeting
   com.android.settings (priority=900) to route Settings -> Display ->
   Display size (`key_screen_zoom_settings`) to FontAndDisplaySettingsFragment
   via SubSettings (with extra_support_font=1), exposing "Extra small" (480dp)
   among 5 display size steps. Updates product_fs_config & product_file_contexts.
2. Ensure my_product/build.prop defines 5 screenzoom steps starting at 360 FHD /
   480 QHD while keeping ro.oplus.density.qhd_default=560.
3. Patch v2/50_patches/system.img (preserving system.img.pre114 backup):
   - services.jar (classes4.dex): DisplayContent.setForcedDensity(II)V
     nop out `const/4 v5, #0` when density == initialDensity (480), so 480
     persists to Settings.Secure.display_density_forced instead of "".
   - oplus-services.jar (classes3.dex):
     * OplusResolutionSwitchImpl.getDensityForResolution(I)I -> return v4
     * OplusResolutionSwitchImpl.adjustDensityForUser(II)I -> return v12 after adjustDensityForResolution
     * DisplayContentExtImpl.setForcedDisplayInfoForWmSize(...) -> nop `const/4 v5, #0`
   Regenerates fs-verity .fsv_meta for both jars, keeps stage31/91/92/93/98
   intact, repacks EROFS image, and verifies via fsck.erofs.
4. Verify gt2pro_runtime.sh and gt2pro_dpi_watch.sh persist custom Developer
   Options / wm density DPIs across SettingsReceiver shutdown/boot resets.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROM = Path(__file__).resolve().parents[2]
TMP = ROM / "work/tmp_stage114"
TMP.mkdir(parents=True, exist_ok=True)

BASE_IMG = ROM / "v2/50_patches/system.img"
BACKUP_IMG = ROM / "v2/50_patches/system.img.pre114"

SETTINGS_APK = ROM / "v2/30_tree/system_ext/priv-app/Settings/Settings.apk"
OVERLAY_DIR = ROM / "v2/30_tree/product/overlay/Gt2ExtraSmallDisplayOverlay"
OVERLAY_APK = OVERLAY_DIR / "Gt2ExtraSmallDisplayOverlay.apk"
PRODUCT_FS_CFG = ROM / "v2/30_tree/config/product_fs_config"
PRODUCT_FILE_CTX = ROM / "v2/30_tree/config/product_file_contexts"

MY_PRODUCT_PROP = ROM / "v2/30_tree/my_product/build.prop"
RUNTIME_PATHS = [
    ROM / "v2/30_tree/system_ext/bin/gt2pro_runtime.sh",
    ROM / "v2/50_patches/bake_src/gt2pro_runtime.sh",
]
WATCH_PATH = ROM / "v2/30_tree/system_ext/bin/gt2pro_dpi_watch.sh"

BUILD_TOOLS = ROM / "tools/android-build/build-tools/35.0.1/android-15"
AAPT2 = BUILD_TOOLS / "aapt2"
ZIPALIGN = BUILD_TOOLS / "zipalign"
APKSIGNER = BUILD_TOOLS / "apksigner"
ANDROID_JAR = ROM / "tools/android-build/platforms/android-35/android-35/android.jar"
RRO_KEYSTORE = ROM / "tools/keys/rro_testkey.jks"
RRO_KEY_ALIAS = "rrokey"
RRO_KEY_PASS = "android"

SCREENZOOM_PROPS = {
    "ro.density.screenzoom.fdh": "360,420,480,510,540",
    "ro.density.screenzoom.qdh": "480,560,640,680,720",
    "ro.oplus.display.density.screenzoom.fdh": "360,420,440,480,540",
    "ro.oplus.display.density.screenzoom.qdh": "480,560,588,612,666",
    "ro.oplus.density.qhd_default": "560",
}

RRO_MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.gt2pro.overlay.settings.extrasmall">
    <application android:hasCode="false" android:extractNativeLibs="false"/>
    <overlay android:targetPackage="com.android.settings"
        android:isStatic="true"
        android:priority="900"/>
</manifest>
"""

DISPLAY_SETTINGS_OPLUS_XML = """<?xml version="1.0" encoding="utf-8"?>
<PreferenceScreen android:title="@*com.android.settings:string/display_and_brightness" android:key="display_settings_screen" settings:keywords="@*com.android.settings:string/keywords_display_new"
  xmlns:android="http://schemas.android.com/apk/res/android" xmlns:settings="http://schemas.android.com/apk/prv/res/com.android.settings">
    <com.oplus.settings.widget.preference.SettingsPreferenceCategory android:key="darkmode_category" settings:isFirstCategory="true">
        <com.oplus.settings.feature.display.darkmode.ui.SettingsDarkModePreviewPreference android:selectable="false" android:key="dark_light_mode_preview" />
        <com.oplus.settings.widget.preference.SettingSwitchPreference android:title="@*com.android.settings:string/darkmode_auto_time_switch" android:key="dark_mode_auto_toggle" settings:controller="com.oplus.settings.feature.display.darkmode.DarkModeAutoChangeController" settings:keywords="@*com.android.settings:string/keywords_dark_mode_auto_toggle_new" settings:userRestriction="no_config_brightness" />
        <com.oplus.settings.widget.preference.SettingsSimpleJumpPreference android:title="@*com.android.settings:string/dark_mode_switch_time_settings_new" android:key="dark_mode_auto_switch_settings" android:fragment="com.oplus.settings.feature.display.darkmode.ui.DarkModeAutoFragment" settings:keywords="@*com.android.settings:string/switch_to_darkmode_when_sunset_new" settings:layoutCategory="no_icon" settings:userRestriction="no_config_brightness" />
        <com.oplus.settings.widget.preference.SettingsSimpleJumpPreference android:title="@*com.android.settings:string/darkmode_settings" android:key="dark_mode_settings" android:fragment="com.oplus.settings.feature.display.darkmode.ui.DarkModeSettingsFragment" settings:layoutCategory="no_icon_and_summary" />
    </com.oplus.settings.widget.preference.SettingsPreferenceCategory>
    <com.oplus.settings.widget.preference.SettingsPreferenceCategory android:title="@*com.android.settings:string/brightness_category_title" android:key="brightness_category">
        <com.oplus.settings.feature.display.SettingsBrightnessPreference android:key="brightness" />
        <com.oplus.settings.widget.preference.RestrictedSwitchPreference android:persistent="false" android:minHeight="50.0dp" android:title="@*com.android.settings:string/auto_brightness_title_new" android:key="auto_brightness" settings:keywords="@*com.android.settings:string/keywords_auto_brightness" settings:userRestriction="no_config_brightness" />
        <com.oplus.settings.widget.preference.SettingSwitchPreference android:persistent="false" android:title="@*com.android.settings:string/increase_brightness_range_title" android:key="increase_brightness_switch" android:summary="@*com.android.settings:string/increase_brightness_range_summary" />
    </com.oplus.settings.widget.preference.SettingsPreferenceCategory>
    <com.oplus.settings.widget.preference.SettingsPreferenceCategory android:key="min_brightness_category">
        <com.oplus.settings.feature.display.ScreenMinBrightnessPreference android:selectable="false" android:key="screen_color_brightness" />
    </com.oplus.settings.widget.preference.SettingsPreferenceCategory>
    <com.oplus.settings.widget.preference.SettingsPreferenceCategory android:title="@*com.android.settings:string/comfort_display" android:key="screen_color_category">
        <com.oplus.settings.widget.preference.SettingsSimpleJumpPreference android:key="night_display_activated" settings:layoutCategory="no_icon" settings:showNormalColor="true" />
        <com.oplus.settings.widget.preference.SettingsSimpleJumpPreference android:layout="@*com.android.settings:layout/coui_preference" android:title="@*com.android.settings:string/oplus_settings_title" android:key="key_color_mode" android:fragment="com.oplus.settings.feature.display.protecteyes.ColorModeFragment" settings:layoutCategory="no_icon_and_summary" />
        <com.oplus.settings.widget.preference.RestrictedSwitchPreference android:persistent="false" android:title="@*com.android.settings:string/oplus_osie_ambient_color_adaptation" android:key="intelligent_color_temperature_adjustment" android:summary="@*com.android.settings:string/settings_color_temperature_summary_new" settings:controller="com.oplus.settings.feature.display.controller.TemperatureAdjustmentController" />
    </com.oplus.settings.widget.preference.SettingsPreferenceCategory>
    <com.oplus.settings.widget.preference.SettingsPreferenceCategory android:key="surface_light_category">
        <com.oplus.settings.widget.preference.SettingsSwitchWithDividerPreference android:layout="@*com.android.settings:layout/coui_switch_with_divider_preference" android:title="@*com.android.settings:string/video_display_enhancement" android:key="key_video_display_enhancement" android:fragment="com.oplus.settings.feature.display.video.VideoDisplayEnhancementFragment" />
    </com.oplus.settings.widget.preference.SettingsPreferenceCategory>
    <com.oplus.settings.widget.preference.SettingsPreferenceCategory android:title="@*com.android.settings:string/display_style">
        <com.oplus.settings.widget.preference.SettingsSimpleJumpPreference android:title="@*com.android.settings:string/settings_font_title" android:key="key_font_settings" settings:controller="com.oplus.settings.feature.display.controller.FontSettingsController" settings:layoutCategory="no_icon_and_summary" />
        <com.oplus.settings.widget.preference.SettingsSimpleJumpPreference android:title="@*com.android.settings:string/screen_zoom_title" android:key="key_screen_zoom_settings" settings:layoutCategory="no_icon_and_summary">
            <intent android:targetPackage="com.android.settings" android:targetClass="com.android.settings.SubSettings">
                <extra android:name=":settings:show_fragment" android:value="com.oplus.settings.feature.display.font.FontAndDisplaySettingsFragment" />
                <extra android:name=":settings:show_fragment_title_resid" android:value="2132094309" />
                <extra android:name="extra_support_font" android:value="1" />
            </intent>
        </com.oplus.settings.widget.preference.SettingsSimpleJumpPreference>
    </com.oplus.settings.widget.preference.SettingsPreferenceCategory>
    <com.oplus.settings.widget.preference.SettingsPreferenceCategory android:key="iris5_super_quality_engine_category">
        <com.oplus.settings.widget.preference.SettingClickableIfDisabledJumpPreference android:title="@*com.android.settings:string/screen_resolution" android:key="screen_resolution" settings:showNormalColor="true">
            <intent android:targetPackage="com.android.settings" android:targetClass="com.oplus.settings.OplusSettingsActivity$ScreenResolutionSettingsActivity" />
        </com.oplus.settings.widget.preference.SettingClickableIfDisabledJumpPreference>
        <com.oplus.settings.widget.preference.SettingClickableIfDisabledJumpPreference android:title="@*com.android.settings:string/screen_refresh_rate" android:key="screen_refresh_rate" android:fragment="com.oplus.settings.feature.display.ScreenRefreshRateFragment" settings:showNormalColor="true" />
        <com.oplus.settings.widget.preference.SettingsSimpleJumpPreference android:title="@*com.android.settings:string/iris5_sr_title_new" android:key="iris5_video_super_resolution" android:fragment="com.oplus.settings.feature.display.video.Iris5SettingsFragment" settings:layoutCategory="no_icon" settings:showNormalColor="true" />
        <com.oplus.settings.widget.preference.SettingsSimpleJumpPreference android:key="osie_iris5_video_display_enhancement" android:fragment="com.oplus.settings.feature.display.video.Iris5SettingsFragment" settings:layoutCategory="no_icon" settings:showNormalColor="true" />
        <com.oplus.settings.widget.preference.SettingsSimpleJumpPreference android:title="@*com.android.settings:string/oplus_osie_iris5_motion_fluency_optimization" android:key="iris5_motion_fluency_optimization_switch" android:fragment="com.oplus.settings.feature.display.video.Iris5SettingsFragment" settings:layoutCategory="no_icon" settings:showNormalColor="true" />
        <com.oplus.settings.widget.preference.SettingsSimpleJumpPreference android:title="@*com.android.settings:string/picture_quality_and_color_enhancement_title" android:key="key_osie" android:summary="@*com.android.settings:string/picture_quality_and_color_enhancement_summary" android:fragment="com.oplus.settings.feature.display.video.OSIESettingsFragment" settings:keywords="@*com.android.settings:string/keywords_picture_quality_and_color_enhancement" settings:layoutCategory="no_icon" settings:showNormalColor="true" />
        <com.oplus.settings.widget.preference.SettingSwitchPreference android:persistent="false" android:title="@*com.android.settings:string/hdr_video_highlight_mode" android:key="key_hdr_video_highlight_mode" android:summary="@*com.android.settings:string/hdr_video_highlight_mode_summary_new" settings:keywords="@*com.android.settings:string/keywords_hdr_video_highlight_mode" />
    </com.oplus.settings.widget.preference.SettingsPreferenceCategory>
    <Preference android:layout="@*com.android.settings:layout/coui_face_pager_footer_preference" android:selectable="false" android:key="iris5_super_quality_tip" android:summary="@*com.android.settings:string/oplus_osie_irirs5_super_quality_engine_tip" />
    <com.oplus.settings.widget.preference.SettingsPreferenceCategory android:title="@*com.android.settings:string/screen_control" android:key="display_more_settings_category">
        <com.oplus.settings.widget.preference.SettingSwitchPreference android:persistent="false" android:key="auto_rotate" settings:keywords="@*com.android.settings:string/keywords_auto_rotate" />
        <com.oplus.settings.widget.preference.SettingsSwitchWithDividerPreference android:layout="@*com.android.settings:layout/coui_switch_with_divider_preference" android:title="@*com.android.settings:string/accelerometer_auto_rotate_title" android:key="auto_rotate_exp" android:fragment="com.oplus.settings.feature.display.AutoRotateFragment" settings:keywords="@*com.android.settings:string/keywords_rotate_exp" />
        <com.oplus.settings.widget.preference.SettingSwitchPreference android:persistent="false" android:title="@*com.android.settings:string/accelerometer_external_auto_rotate_title" android:key="external_auto_rotate" settings:keywords="@*com.android.settings:string/keywords_accelerometer_external_auto_rotate_title" />
        <com.oplus.settings.widget.preference.RestrictedMenuPreference android:entries="@*com.android.settings:array/screen_timeout_entries" android:title="@*com.android.settings:string/oplus_display_settings_screen_timeout_title" android:key="screen_timeout" android:entryValues="@*com.android.settings:array/screen_timeout_values" settings:keywords="@*com.android.settings:string/keywords_screen_timeout_os12_new" settings:restricted="true" settings:showNormalColor="true" settings:useAdminDisabledSummary="false" />
        <com.oplus.settings.widget.preference.SettingSwitchPreference android:key="key_keep_on_looking" settings:persistent="false" settings:showNormalColor="true" />
        <com.oplus.settings.widget.preference.SettingsSingleSelectListPreference android:entries="@*com.android.settings:array/presskey_backlight_timeout_entries" android:layout="@*com.android.settings:layout/coui_preference" android:title="@*com.android.settings:string/oplusos_presskey_backlight" android:key="press_key_backlight" android:widgetLayout="@*com.android.settings:layout/coui_preference_widget_jump" android:entryValues="@*com.android.settings:array/presskey_backlight_timeout_values" settings:coui_jump_mark="@*com.android.settings:drawable/coui_btn_next" settings:restricted="true" settings:showNormalColor="true" settings:useAdminDisabledSummary="true" />
        <com.oplus.settings.widget.preference.SettingsSimpleJumpPreference android:layout="@*com.android.settings:layout/coui_preference" android:title="@*com.android.settings:string/screen_display_area_v2" android:key="key_display_compat" android:fragment="com.oplus.settings.feature.display.displaycompat.CutoutSettingFragment" settings:layoutCategory="no_icon_and_summary" />
        <com.oplus.settings.widget.preference.SettingsSimpleJumpPreference android:layout="@*com.android.settings:layout/coui_preference" android:title="@*com.android.settings:string/app_landscape_mode" android:key="key_app_landscape_mode" android:fragment="com.oplus.settings.feature.display.applandscapemode.AppLandscapeModeFragment" settings:layoutCategory="no_icon_and_summary" />
    </com.oplus.settings.widget.preference.SettingsPreferenceCategory>
    <com.oplus.settings.widget.preference.SettingsPreferenceCategory android:key="key_dc_backlight_category">
        <com.oplus.settings.widget.preference.SettingSwitchPreference android:persistent="false" android:title="@*com.android.settings:string/settings_dc_backlight_mode_title_new" android:key="key_dc_backlight_mode" android:summary="@*com.android.settings:string/dc_backlight_mode_summary" />
    </com.oplus.settings.widget.preference.SettingsPreferenceCategory>
    <com.android.settings.applications.SpacePreference android:layout_height="16.0dp" />
    <com.oplus.settings.widget.preference.RecommendedPreference android:key="display_bottom_recommended" />
</PreferenceScreen>
"""

# Dex patch specifications:
# (class_desc, method_name, expected_len_units, unit_offset, old_words, new_words)
SVC_SPECS = [
    (
        "Lcom/android/server/wm/DisplayContent;",
        "setForcedDensity",
        134,
        0x77,
        (0x0533, 0x0003, 0x0512),
        (0x0533, 0x0003, 0x0000),
    ),
]

OPS_SPECS = [
    (
        "Lcom/android/server/wm/OplusResolutionSwitchImpl;",
        "getDensityForResolution",
        66,
        0x00,
        (0x0438, 0x0041),
        (0x040F, 0x0000),
    ),
    (
        "Lcom/android/server/wm/OplusResolutionSwitchImpl;",
        "adjustDensityForUser",
        297,
        0xA0,
        (0x0C0A, 0xB252, 0x421D),
        (0x0C0A, 0x0C0F, 0x0000),
    ),
    (
        "Lcom/android/server/wm/DisplayContentExtImpl;",
        "setForcedDisplayInfoForWmSize",
        96,
        0x4C,
        (0x0533, 0x0003, 0x0512),
        (0x0533, 0x0003, 0x0000),
    ),
]


def load_mod(name: str, fname: str):
    """Load an existing stage script module by filename."""
    spec = importlib.util.spec_from_file_location(name, ROM / "v2/scripts" / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ensure_lines(path: Path, lines: list[str]) -> None:
    """Append missing lines cleanly to a config file."""
    existing = path.read_text(encoding="utf-8").splitlines()
    missing = [ln for ln in lines if ln not in existing]
    if not missing:
        return
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(existing + missing) + "\n")
    print(f"  appended {len(missing)} lines to {path.relative_to(ROM)}")


def build_overlay() -> None:
    """Compile, zipalign, and sign Gt2ExtraSmallDisplayOverlay.apk."""
    for tool in (AAPT2, ZIPALIGN, APKSIGNER, ANDROID_JAR, SETTINGS_APK, RRO_KEYSTORE):
        assert tool.exists(), f"missing build input: {tool}"

    with tempfile.TemporaryDirectory(prefix="stage114_rro_", dir=str(TMP)) as td_s:
        td = Path(td_s)
        res_dir = td / "res" / "xml"
        res_dir.mkdir(parents=True)
        manifest = td / "AndroidManifest.xml"
        manifest.write_text(RRO_MANIFEST, encoding="utf-8")
        (res_dir / "display_settings_oplus.xml").write_text(
            DISPLAY_SETTINGS_OPLUS_XML, encoding="utf-8"
        )
        compiled = td / "compiled.zip"
        unaligned = td / "unaligned.apk"
        aligned = td / "aligned.apk"

        subprocess.run(
            [str(AAPT2), "compile", "--dir", str(td / "res"), "-o", str(compiled)],
            check=True,
        )
        subprocess.run(
            [
                str(AAPT2),
                "link",
                "-I",
                str(ANDROID_JAR),
                "-I",
                str(SETTINGS_APK),
                "--min-sdk-version",
                "35",
                "--target-sdk-version",
                "35",
                "--package-id",
                "0x80",
                "--manifest",
                str(manifest),
                str(compiled),
                "-o",
                str(unaligned),
            ],
            check=True,
        )
        subprocess.run(
            [str(ZIPALIGN), "-f", "-p", "4", str(unaligned), str(aligned)],
            check=True,
        )
        subprocess.run(
            [
                str(APKSIGNER),
                "sign",
                "--ks",
                str(RRO_KEYSTORE),
                "--ks-key-alias",
                RRO_KEY_ALIAS,
                "--ks-pass",
                f"pass:{RRO_KEY_PASS}",
                "--key-pass",
                f"pass:{RRO_KEY_PASS}",
                "--out",
                str(aligned),
                str(aligned),
            ],
            check=True,
        )
        subprocess.run([str(APKSIGNER), "verify", str(aligned)], check=True)

        OVERLAY_DIR.mkdir(parents=True, exist_ok=True)
        os.chmod(OVERLAY_DIR, 0o755)
        shutil.copyfile(aligned, OVERLAY_APK)
        os.chmod(OVERLAY_APK, 0o644)
        print(f"built & signed RRO: {OVERLAY_APK.relative_to(ROM)} ({OVERLAY_APK.stat().st_size:,} B)")

    _ensure_lines(
        PRODUCT_FS_CFG,
        [
            "/overlay/Gt2ExtraSmallDisplayOverlay 0 0 0755",
            "/overlay/Gt2ExtraSmallDisplayOverlay/Gt2ExtraSmallDisplayOverlay.apk 0 0 0644",
        ],
    )
    _ensure_lines(
        PRODUCT_FILE_CTX,
        [
            "/overlay/Gt2ExtraSmallDisplayOverlay u:object_r:system_file:s0",
            r"/overlay/Gt2ExtraSmallDisplayOverlay/Gt2ExtraSmallDisplayOverlay\.apk u:object_r:system_file:s0",
        ],
    )


def _apply_specs_to_jar(
    src_jar: Path, dst_jar: Path, specs: list[tuple], s92, label: str
) -> None:
    """Apply unit-word patches cleanly to matching dex methods inside a jar."""
    hits_found = set()
    zin = zipfile.ZipFile(src_jar)
    patched_entries: dict[str, bytes] = {}

    for info in zin.infolist():
        if not (info.filename.startswith("classes") and info.filename.endswith(".dex")):
            continue
        dex = zin.read(info.filename)
        dx = s92.Dex(dex)
        b = None
        for desc, mname, exp_len, uoff, old_w, new_w in specs:
            methods = [c for n, c in dx.class_methods(desc) if n == mname]
            if not methods:
                continue
            assert len(methods) == 1, f"{label}: {len(methods)} hits for {desc}->{mname}"
            coff = methods[0]
            insns = dx.insns(coff)
            assert len(insns) == exp_len, (
                f"{label}: {mname} len {len(insns)} != {exp_len}"
            )
            cur = tuple(insns[uoff : uoff + len(old_w)])
            if b is None:
                b = bytearray(dex)
            if cur == new_w:
                print(f"  {label} ({info.filename}): {mname} already patched")
            else:
                assert cur == old_w, (
                    f"{label}: {mname} unexpected insns {[hex(x) for x in cur]} != {[hex(x) for x in old_w]}"
                )
                struct.pack_into(f"<{len(new_w)}H", b, coff + 16 + uoff * 2, *new_w)
                print(
                    f"  patched {label} ({info.filename}): {mname} @ {coff + 16 + uoff * 2:#x}"
                )
            hits_found.add((desc, mname))
        if b is not None:
            patched_dex = s92.refresh_dex(bytes(b))
            assert s92.dex_valid(patched_dex), f"{label}: invalid dex {info.filename}"
            patched_entries[info.filename] = patched_dex

    assert len(hits_found) == len(specs), (
        f"{label}: missing specs {(set((s[0], s[1]) for s in specs) - hits_found)}"
    )

    with zipfile.ZipFile(dst_jar, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = patched_entries.get(info.filename)
            if data is None:
                data = zin.read(info.filename)
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.internal_attr = info.internal_attr
            zi.create_system = info.create_system
            zout.writestr(zi, data)
    zin.close()


def _jar_matches_specs(jar: Path, specs: list[tuple], s92) -> bool:
    """Return True iff every spec in `specs` has its patched `new_w` words in `jar`."""
    matched = set()
    with zipfile.ZipFile(jar) as z:
        for info in z.infolist():
            if not (info.filename.startswith("classes") and info.filename.endswith(".dex")):
                continue
            dex = z.read(info.filename)
            assert s92.dex_valid(dex), f"invalid dex {info.filename} in {jar}"
            dx = s92.Dex(dex)
            for desc, mname, exp_len, uoff, _old_w, new_w in specs:
                methods = [c for n, c in dx.class_methods(desc) if n == mname]
                if not methods:
                    continue
                assert len(methods) == 1
                insns = dx.insns(methods[0])
                if len(insns) != exp_len:
                    return False
                if tuple(insns[uoff : uoff + len(new_w)]) != new_w:
                    return False
                matched.add((desc, mname))
    return len(matched) == len(specs)


def build_system() -> None:
    """Patch services.jar + oplus-services.jar inside v2/50_patches/system.img."""
    s31 = load_mod("stage31", "stage31_system_patch.py")
    s92 = load_mod("stage92", "stage92_contextualsearch.py")
    s93 = load_mod("stage93", "stage93_abc_shortterm.py")
    s98 = load_mod("stage98", "stage98_phone_screenlayout_and_dpi.py")

    src_img = BACKUP_IMG if BACKUP_IMG.is_file() else BASE_IMG
    assert src_img.is_file(), f"missing base system image {src_img}"

    with tempfile.TemporaryDirectory(prefix="stage114_sys_", dir=str(TMP)) as td_s:
        td = Path(td_s)
        svc0 = td / "services.jar"
        svc_meta0 = td / "services.jar.fsv_meta"
        ops0 = td / "oplus-services.jar"
        ops_meta0 = td / "oplus-services.jar.fsv_meta"

        s31.extract_one(src_img, "system/framework/services.jar", svc0)
        s31.extract_one(src_img, "system/framework/services.jar.fsv_meta", svc_meta0)
        s31.extract_one(src_img, "system/framework/oplus-services.jar", ops0)
        s31.extract_one(src_img, "system/framework/oplus-services.jar.fsv_meta", ops_meta0)

        assert s31.build_meta(svc0.read_bytes()) == svc_meta0.read_bytes(), (
            "fs-verity oracle mismatch on base services.jar"
        )
        assert s31.build_meta(ops0.read_bytes()) == ops_meta0.read_bytes(), (
            "fs-verity oracle mismatch on base oplus-services.jar"
        )
        print("oracle OK: base services.jar + oplus-services.jar fsv_meta verified")

        assert s92.jar_patched(svc0), "stage92 missing on base services.jar"
        assert s93.jar_patched93(svc0), "stage93 missing on base services.jar"
        assert s98.jar_patched98(svc0, s92), "stage98 missing on base services.jar"

        svc1 = td / "services.patched.jar"
        ops1 = td / "oplus-services.patched.jar"
        _apply_specs_to_jar(svc0, svc1, SVC_SPECS, s92, "services.jar")
        _apply_specs_to_jar(ops0, ops1, OPS_SPECS, s92, "oplus-services.jar")

        assert s92.jar_patched(svc1), "stage92 lost after services.jar patch"
        assert s93.jar_patched93(svc1), "stage93 lost after services.jar patch"
        assert s98.jar_patched98(svc1, s92), "stage98 lost after services.jar patch"

        svc_meta1 = s31.build_meta(svc1.read_bytes())
        ops_meta1 = s31.build_meta(ops1.read_bytes())

        tree = td / "tree"
        tree.mkdir()
        s31.run([str(s31.EXTRACT), "-i", str(src_img), "-x", "-o", str(tree)])
        src_root = tree / "system" if (tree / "system" / "system" / "framework").is_dir() else tree
        fw = src_root / "framework" if (src_root / "framework").is_dir() else src_root / "system" / "framework"
        assert (fw / "services.jar").is_file() and (fw / "oplus-services.jar").is_file()

        shutil.copyfile(svc1, fw / "services.jar")
        (fw / "services.jar.fsv_meta").write_bytes(svc_meta1)
        shutil.copyfile(ops1, fw / "oplus-services.jar")
        (fw / "oplus-services.jar.fsv_meta").write_bytes(ops_meta1)

        oat_dir = fw / "oat/arm64"
        removed = []
        if oat_dir.is_dir():
            for pat in ("services.*", "oplus-services.*"):
                for f in sorted(oat_dir.glob(pat)):
                    f.unlink()
                    removed.append(f.name)
        print(f"removed stale oat: {removed}")

        tmp_img = td / "system.img"
        s31.run([
            str(s31.MKFS), "-d2", "-zlz4hc,12", "-C", "16384", "-T", s31.SYSTEM_TS,
            "-U", s31.SYSTEM_UUID,
            f"--fs-config-file={s31.DONOR_CFG / 'system_fs_config'}",
            f"--file-contexts={s31.DONOR_CFG / 'system_file_contexts'}",
            str(tmp_img), str(src_root),
        ])
        s31.run([str(s31.FSCK), str(tmp_img)])
        base_paths = s31.image_paths(src_img)
        new_paths = s31.image_paths(tmp_img)
        oat_paths = {
            p
            for p in base_paths
            if "/framework/oat/arm64/services." in p
            or "/framework/oat/arm64/oplus-services." in p
        }
        assert new_paths == base_paths - oat_paths, (
            f"path mismatch: missing={sorted(base_paths - oat_paths - new_paths)[:5]} "
            f"extra={sorted(new_paths - base_paths)[:5]}"
        )
        print(f"path set OK: {len(new_paths)} entries (base {len(base_paths)} - oat {len(oat_paths)})")

        if not BACKUP_IMG.is_file():
            shutil.copyfile(BASE_IMG, BACKUP_IMG)
            print(f"backed up pre-stage114 system image: {BACKUP_IMG.relative_to(ROM)}")
        shutil.copyfile(tmp_img, BASE_IMG)
    print(f"patched system: {BASE_IMG.relative_to(ROM)} ({BASE_IMG.stat().st_size:,} B)")


def _check_verity(jar_p: Path, meta_p: Path, s31, label: str) -> None:
    jar_bytes = jar_p.read_bytes()
    root, _tree = s31.merkle_tree(jar_bytes)
    meta = meta_p.read_bytes()
    assert meta[20:52] == root, f"{label}: meta root mismatch"
    assert struct.unpack_from("<Q", meta, 12)[0] == len(jar_bytes), f"{label}: meta size mismatch"


def check() -> None:
    s31 = load_mod("stage31", "stage31_system_patch.py")
    s92 = load_mod("stage92", "stage92_contextualsearch.py")
    s93 = load_mod("stage93", "stage93_abc_shortterm.py")
    s98 = load_mod("stage98", "stage98_phone_screenlayout_and_dpi.py")

    # 1. Check RRO APK + product configs
    if not OVERLAY_APK.is_file():
        # On the ColorOS 17.0.2.302 base the 17.0.1 RRO is deliberately dropped
        # (its fixed 0x7f resource IDs corrupted Settings' Display page; see
        # docs/DIAGNOSTIC_AND_FIXES_1702.md section 3.7 and the
        # "No Stale 17.0.1 Display Overlay" gate in port_builder_app/engine.py).
        # The framework-side stage114 density patches are re-applied by
        # scripts/port_1702/build_1702_system.py instead.
        engine = ROM / "port_builder_app/engine.py"
        assert engine.is_file() and "No Stale 17.0.1 Display Overlay" in engine.read_text(
            encoding="utf-8"), (
            f"{OVERLAY_APK} missing and no 17.0.2 stale-overlay guard found — "
            "rerun stage114 or verify the overlay removal was intentional")
        print("note: RRO intentionally absent on the 17.0.2 base "
              "(superseded by port_1702 framework patches)")
    else:
        assert OVERLAY_APK.is_file(), f"missing {OVERLAY_APK}"
        subprocess.run([str(APKSIGNER), "verify", str(OVERLAY_APK)], check=True, stdout=subprocess.DEVNULL)
        res_dump = subprocess.check_output(
            [str(AAPT2), "dump", "resources", str(OVERLAY_APK)],
            text=True,
        )
        assert "Package name=com.gt2pro.overlay.settings.extrasmall id=80" in res_dump, (
            f"unexpected package ID in resources dump:\n{res_dump}"
        )
        assert "resource 0x80010000 xml/display_settings_oplus" in res_dump, (
            f"missing 0x80010000 resource in dump:\n{res_dump}"
        )
        dump = subprocess.check_output(
            [str(AAPT2), "dump", "xmltree", str(OVERLAY_APK), "--file", "res/xml/display_settings_oplus.xml"],
            text=True,
        )
        assert "com.oplus.settings.feature.display.font.FontAndDisplaySettingsFragment" in dump
        assert "com.android.settings.SubSettings" in dump
        assert ":settings:show_fragment_title_resid" in dump
        assert "extra_support_font" in dump
        pkg_bytes = {
            b.lower()
            for b in re.findall(r"(?:@0x|\(0x)([0-9a-fA-F]{2})[0-9a-fA-F]{6}", dump)
        }
        assert pkg_bytes <= {"01", "7f"} and "7f" in pkg_bytes, (
            f"unexpected package bytes in xmltree: {sorted(pkg_bytes)}"
        )
        dump_lines = dump.splitlines()
        title_resid_ok = False
        for i, ln in enumerate(dump_lines):
            if "E: extra " in ln:
                block = "\n".join(dump_lines[i : i + 3])
                assert "=@0x" not in block, f"<extra> contains TYPE_REFERENCE: {block}"
                if ":settings:show_fragment_title_resid" in block:
                    assert "=2132094309" in block, f"unexpected title_resid in {block}"
                    title_resid_ok = True
        assert title_resid_ok, "missing :settings:show_fragment_title_resid=2132094309 block"
        fs_cfg = PRODUCT_FS_CFG.read_text(encoding="utf-8").splitlines()
        assert "/overlay/Gt2ExtraSmallDisplayOverlay 0 0 0755" in fs_cfg
        assert "/overlay/Gt2ExtraSmallDisplayOverlay/Gt2ExtraSmallDisplayOverlay.apk 0 0 0644" in fs_cfg
        f_ctx = PRODUCT_FILE_CTX.read_text(encoding="utf-8").splitlines()
        assert "/overlay/Gt2ExtraSmallDisplayOverlay u:object_r:system_file:s0" in f_ctx
        assert r"/overlay/Gt2ExtraSmallDisplayOverlay/Gt2ExtraSmallDisplayOverlay\.apk u:object_r:system_file:s0" in f_ctx

    # 2. Check my_product/build.prop
    prop_lines = MY_PRODUCT_PROP.read_text(encoding="utf-8").splitlines()
    for k, v in SCREENZOOM_PROPS.items():
        assert f"{k}={v}" in prop_lines, f"missing {k}={v} in {MY_PRODUCT_PROP}"

    # 3. Check runtime & watcher scripts
    for rp in RUNTIME_PATHS:
        txt = rp.read_text(encoding="utf-8")
        assert 'STATE_DIR="/data/local/tmp/gt2pro_tweaks"' in txt, f"STATE_DIR missing in {rp}"
        assert 'CUSTOM_DPI_FILE="$STATE_DIR/custom_dpi"' in txt, f"CUSTOM_DPI_FILE missing in {rp}"
    wtxt = WATCH_PATH.read_text(encoding="utf-8")
    assert "sync_dpi_persist()" in wtxt, f"sync_dpi_persist missing in {WATCH_PATH}"

    # 4. Check system.img patches + verity
    with tempfile.TemporaryDirectory(dir=str(TMP)) as td_s:
        td = Path(td_s)
        svc_p = td / "services.jar"
        svc_m = td / "services.jar.fsv_meta"
        ops_p = td / "oplus-services.jar"
        ops_m = td / "oplus-services.jar.fsv_meta"
        s31.extract_one(BASE_IMG, "system/framework/services.jar", svc_p)
        s31.extract_one(BASE_IMG, "system/framework/services.jar.fsv_meta", svc_m)
        s31.extract_one(BASE_IMG, "system/framework/oplus-services.jar", ops_p)
        s31.extract_one(BASE_IMG, "system/framework/oplus-services.jar.fsv_meta", ops_m)

        assert s92.jar_patched(svc_p), "stage92 lost"
        assert s93.jar_patched93(svc_p), "stage93 lost"
        assert s98.jar_patched98(svc_p, s92), "stage98 lost"
        assert _jar_matches_specs(svc_p, SVC_SPECS, s92), "stage114 services.jar patch missing"
        assert _jar_matches_specs(ops_p, OPS_SPECS, s92), "stage114 oplus-services.jar patches missing"
        _check_verity(svc_p, svc_m, s31, "services.jar")
        _check_verity(ops_p, ops_m, s31, "oplus-services.jar")

    print(
        "check OK: Gt2ExtraSmallDisplayOverlay signed+valid, my_product 480dp screenzoom, "
        "runtime/watch DPI persist, services.jar+oplus-services.jar patched+verity valid"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--overlay-only", action="store_true")
    args = ap.parse_args()
    print("== stage114_extrasmall_dpi480 ==")
    if args.check:
        check()
        return
    build_overlay()
    if not args.overlay_only:
        build_system()
    check()


if __name__ == "__main__":
    main()
