#!/usr/bin/env python3
"""Stage 132 — static RRO tightening Control Center horizontal side margins
at custom DPI (e.g. 490) without changing global wm density.

SystemUI dimens (verified via aapt2 dump resources on SystemUI.apk):
  - qs_panel_max_margin_horizontal:              48.0dp -> 16.0dp
  - qs_panel_min_margin_horizontal:              18.0dp -> 14.0dp
  - qs_header_panel_side_padding:                24.0dp -> 16.0dp
  - notification_shade_content_margin_horizontal: 16.0dp -> 12.0dp
  - overlay_qs_layout_horizontal_padding:        16.0dp -> 12.0dp

Builds product/overlay/Gt2QsWidthOverlay/Gt2QsWidthOverlay.apk
(package com.gt2pro.overlay.systemui.qswidth, isStatic=true, priority=900,
package-id 0x81) and registers it in product_fs_config / product_file_contexts.

Usage:
    python3 v2/scripts/stage132_qs_width_overlay.py
    python3 v2/scripts/stage132_qs_width_overlay.py --check
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
BUILD_TOOLS = ROM / "tools/android-build/build-tools/35.0.1/android-15"
AAPT2 = BUILD_TOOLS / "aapt2"
ZIPALIGN = BUILD_TOOLS / "zipalign"
APKSIGNER = BUILD_TOOLS / "apksigner"
ANDROID_JAR = ROM / "tools/android-build/platforms/android-35/android-35/android.jar"
RRO_KEYSTORE = ROM / "tools/keys/rro_testkey.jks"
RRO_KEY_ALIAS = "rrokey"
RRO_KEY_PASS = "android"

SYSTEMUI_APK = ROM / "v2/50_patches/SystemUI.apk.stage89"
OUT_DIR = TREE / "product/overlay/Gt2QsWidthOverlay"
OUT_APK = OUT_DIR / "Gt2QsWidthOverlay.apk"

RRO_MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.gt2pro.overlay.systemui.qswidth">
    <application android:hasCode="false" android:extractNativeLibs="false"/>
    <overlay android:targetPackage="com.android.systemui"
        android:isStatic="true"
        android:priority="900"/>
</manifest>
"""

DIMENS_XML = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <dimen name="qs_panel_max_margin_horizontal">16.0dp</dimen>
    <dimen name="qs_panel_min_margin_horizontal">14.0dp</dimen>
    <dimen name="qs_header_panel_side_padding">16.0dp</dimen>
    <dimen name="notification_shade_content_margin_horizontal">12.0dp</dimen>
    <dimen name="overlay_qs_layout_horizontal_padding">12.0dp</dimen>
</resources>
"""


def _ensure_lines(path: Path, lines: list[str]) -> None:
    existing = path.read_text(encoding="utf-8").splitlines()
    missing = [ln for ln in lines if ln not in existing]
    if not missing:
        return
    path.write_text("\n".join(existing + missing) + "\n", encoding="utf-8")
    print(f"  [cfg ] appended {len(missing)} line(s) to {path.relative_to(ROM)}")


def build_overlay() -> None:
    for tool in (AAPT2, ZIPALIGN, APKSIGNER, ANDROID_JAR, SYSTEMUI_APK, RRO_KEYSTORE):
        assert tool.exists(), f"missing build input: {tool}"

    with tempfile.TemporaryDirectory(prefix="stage132_rro_") as td_s:
        td = Path(td_s)
        res_dir = td / "res/values"
        res_dir.mkdir(parents=True)
        manifest = td / "AndroidManifest.xml"
        manifest.write_text(RRO_MANIFEST, encoding="utf-8")
        (res_dir / "dimens.xml").write_text(DIMENS_XML, encoding="utf-8")

        compiled = td / "compiled.zip"
        unaligned = td / "unaligned.apk"
        aligned = td / "aligned.apk"

        subprocess.run(
            [str(AAPT2), "compile", "--dir", str(td / "res"), "-o", str(compiled)],
            check=True,
        )
        subprocess.run(
            [
                str(AAPT2), "link",
                "-I", str(ANDROID_JAR),
                "-I", str(SYSTEMUI_APK),
                "--min-sdk-version", "35",
                "--target-sdk-version", "35",
                "--package-id", "0x81",
                "--manifest", str(manifest),
                str(compiled),
                "-o", str(unaligned),
            ],
            check=True,
        )
        subprocess.run(
            [str(ZIPALIGN), "-f", "-p", "4", str(unaligned), str(aligned)],
            check=True,
        )
        subprocess.run(
            [
                str(APKSIGNER), "sign",
                "--ks", str(RRO_KEYSTORE),
                "--ks-key-alias", RRO_KEY_ALIAS,
                "--ks-pass", f"pass:{RRO_KEY_PASS}",
                "--key-pass", f"pass:{RRO_KEY_PASS}",
                aligned,
            ],
            check=True,
        )
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(aligned, OUT_APK)
        os.chmod(OUT_DIR, 0o755)
        os.chmod(OUT_APK, 0o644)
        print(f"  [apk ] built {OUT_APK.relative_to(ROM)} ({OUT_APK.stat().st_size:,} B)")

    _ensure_lines(
        TREE / "config/product_fs_config",
        [
            "/overlay/Gt2QsWidthOverlay 0 0 0755",
            "/overlay/Gt2QsWidthOverlay/Gt2QsWidthOverlay.apk 0 0 0644",
        ],
    )
    _ensure_lines(
        TREE / "config/product_file_contexts",
        [
            "/overlay/Gt2QsWidthOverlay u:object_r:system_file:s0",
            r"/overlay/Gt2QsWidthOverlay/Gt2QsWidthOverlay\.apk u:object_r:system_file:s0",
        ],
    )


def check() -> None:
    assert OUT_APK.is_file(), f"missing {OUT_APK}"
    out = subprocess.run(
        [str(AAPT2), "dump", "resources", str(OUT_APK)],
        capture_output=True, text=True, check=True,
    ).stdout
    for name in (
        "qs_panel_max_margin_horizontal",
        "qs_panel_min_margin_horizontal",
        "qs_header_panel_side_padding",
        "notification_shade_content_margin_horizontal",
        "overlay_qs_layout_horizontal_padding",
    ):
        assert f"dimen/{name}" in out, f"missing dimen/{name} in RRO"
    fs = (TREE / "config/product_fs_config").read_text(encoding="utf-8")
    assert "/overlay/Gt2QsWidthOverlay/Gt2QsWidthOverlay.apk" in fs
    print(f"  [OK] {OUT_APK.name} verified ({OUT_APK.stat().st_size:,} B, 5 dimens)")
    print("stage132 --check PASS")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    print("== stage132_qs_width_overlay ==")
    if args.check:
        check()
        return

    build_overlay()
    check()

    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["132_qs_width_overlay"] = (
        "done (static RRO product/overlay/Gt2QsWidthOverlay targeting com.android.systemui "
        "priority=900 package-id=0x81; tightens qs_panel_max_margin_horizontal 48->16dp, "
        "min 18->14dp, header_side_padding 24->16dp, shade_content_margin 16->12dp, "
        "overlay_qs_layout_horizontal_padding 16->12dp)"
    )
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("stage132 applied and STATE.json updated.")


if __name__ == "__main__":
    main()
