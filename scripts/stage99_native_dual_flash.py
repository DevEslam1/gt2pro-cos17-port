#!/usr/bin/env python3
"""Stage 99 — native dual-LED flash + screen-off gestures (Zero LSPosed / Zero Daemon).

Replaces GT2ProTweaks' SystemUiHook + SystemServerHook dual-flash bridge AND
the obsolete gt2pro_flashd background daemon with a completely native ROM stack:

1. Vendor SELinux policy (`vendor/etc/selinux/vendor_sepolicy{,_debug}.cil`):
   - Defines `vendor_sysfs_gt2pro_flash` and labels the PM8350C flash LED sysfs tree
     (`/devices/platform/soc/c42d000.qcom,spmi/spmi-0/0-02/c42d000.qcom,spmi:qcom,pm8350c@2:qcom,flash_led@ee00/leds`)
     via `genfscon`.
   - Grants `platform_app_32_0` (SystemUI), `hal_camera_default`, `init_32_0`, and
     `vendor_init_32_0` access cleanly without hitting coredomain `neverallow`s.
2. Init RC (`system_ext/etc/init/gt2pro_flashd.rc`):
   - Removes the obsolete `gt2pro_flashd` background service.
   - Applies `chmod 0666` on the 7 PM8350C `brightness` nodes (`led:torch_0..3`,
     `led:switch_0..2`) at `on boot` and `sys.boot_completed=1`.
3. `SystemUI.apk`:
   - Compiles pure-Java `DualFlashNative.java` -> `classes10.dex`.
   - Disassembles `classes2.dex` and `classes4.dex` cleanly via `apktool_3.0.3.jar`,
     inserts surgical smali hooks into all 7 flashlight classes (QS tile, detail slider,
     level helper 1..100, memory controller, `FlashlightControllerImpl`, and
     `FlashlightControllerImpl$2` torch callback so screen-off `V` gesture & power-key
     off drive BOTH LEDs cleanly with default mode = 3 BOTH and default level = 80).
   - Preserves `stage87` and `stage89` (`classes3.dex` untouched byte-for-byte),
     removes stale oat files, `zipalign`s, and re-signs with `systemui-resign.keystore`.

Usage:
    python3 v2/scripts/stage99_native_dual_flash.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
APK = TREE / "system_ext/priv-app/SystemUI/SystemUI.apk"
BACKUP = ROM / "v2/50_patches/SystemUI.apk.pre99"
OAT_DIR = TREE / "system_ext/priv-app/SystemUI/oat/arm64"
TMP = ROM / "v2/50_patches/.tmp99"
TMP.mkdir(parents=True, exist_ok=True)

DUAL_FLASH_SRC = ROM / "v2/50_patches/bake_src/dual_flash/com/gt2pro/sysui/DualFlashNative.java"
CTS_SRC = ROM / "v2/50_patches/bake_src/dual_flash/com/gt2pro/sysui/CircleToSearchNative.java"
FLASH_RC = TREE / "system_ext/etc/init/gt2pro_flashd.rc"
RUNTIME_SH_TARGETS = [
    TREE / "system_ext/bin/gt2pro_runtime.sh",
    ROM / "v2/50_patches/bake_src/gt2pro_runtime.sh",
]

TOOLS = ROM / "tools/android-build"
JAVA = TOOLS / "jdk17/bin/java"
JAVAC = TOOLS / "jdk17/bin/javac"
ANDROID_JAR = TOOLS / "platforms/android-35/android-35/android.jar"
D8 = TOOLS / "build-tools/35.0.1/android-15/d8"
APKTOOL = ROM / "tools/bin/apktool_3.0.3.jar"

SEPOLICY_TARGETS = [
    TREE / "vendor/etc/selinux/vendor_sepolicy.cil",
    TREE / "vendor/etc/selinux/vendor_sepolicy_debug.cil",
]

CIL_MARKER = "; GT2Pro stage99: dedicated sysfs label for PM8350C dual flash LEDs"
LED_GENFS_PATH = (
    "/devices/platform/soc/c42d000.qcom,spmi/spmi-0/0-02/"
    "c42d000.qcom,spmi:qcom,pm8350c@2:qcom,flash_led@ee00/leds"
)
CIL_BLOCK = (
    f"{CIL_MARKER}\n"
    "(type vendor_sysfs_gt2pro_flash)\n"
    "(roletype object_r vendor_sysfs_gt2pro_flash)\n"
    "(typeattributeset fs_type (vendor_sysfs_gt2pro_flash))\n"
    "(typeattributeset sysfs_type (vendor_sysfs_gt2pro_flash))\n"
    "(typeattributeset mlstrustedobject (vendor_sysfs_gt2pro_flash))\n"
    f'(genfscon sysfs "{LED_GENFS_PATH}" (u object_r vendor_sysfs_gt2pro_flash ((s0) (s0))))\n'
    "(allow platform_app_32_0 sysfs (dir (search)))\n"
    "(allow platform_app_32_0 vendor_sysfs_gt2pro_flash (dir (read open search getattr)))\n"
    "(allow platform_app_32_0 vendor_sysfs_gt2pro_flash (file (read write open getattr)))\n"
    "(allow platform_app_32_0 vendor_sysfs_gt2pro_flash (lnk_file (read getattr open)))\n"
    "(allow hal_camera_default vendor_sysfs_gt2pro_flash (dir (ioctl read getattr lock open watch watch_reads search)))\n"
    "(allow hal_camera_default vendor_sysfs_gt2pro_flash (file (ioctl read write getattr lock append map open watch watch_reads)))\n"
    "(allow hal_camera_default vendor_sysfs_gt2pro_flash (lnk_file (read getattr open)))\n"
    "(allow hal_camera vendor_sysfs_gt2pro_flash (dir (read open search getattr)))\n"
    "(allow hal_camera vendor_sysfs_gt2pro_flash (file (read write open getattr)))\n"
    "(allow hal_camera vendor_sysfs_gt2pro_flash (lnk_file (read getattr open)))\n"
    "(allow cameraserver_32_0 vendor_sysfs_gt2pro_flash (dir (read open search getattr)))\n"
    "(allow cameraserver_32_0 vendor_sysfs_gt2pro_flash (file (read write open getattr)))\n"
    "(allow cameraserver_32_0 vendor_sysfs_gt2pro_flash (lnk_file (read getattr open)))\n"
    "(allow system_server_32_0 vendor_sysfs_gt2pro_flash (dir (read open search getattr)))\n"
    "(allow system_server_32_0 vendor_sysfs_gt2pro_flash (file (read write open getattr)))\n"
    "(allow system_server_32_0 vendor_sysfs_gt2pro_flash (lnk_file (read getattr open)))\n"
    "(allow hal_light_default vendor_sysfs_gt2pro_flash (dir (read open search getattr)))\n"
    "(allow hal_light_default vendor_sysfs_gt2pro_flash (file (read write open getattr)))\n"
    "(allow hal_light_default vendor_sysfs_gt2pro_flash (lnk_file (read getattr open)))\n"
    "(allow hal_oplus_misc_default vendor_sysfs_gt2pro_flash (dir (read open search getattr)))\n"
    "(allow hal_oplus_misc_default vendor_sysfs_gt2pro_flash (file (read write open getattr)))\n"
    "(allow hal_oplus_misc_default vendor_sysfs_gt2pro_flash (lnk_file (read getattr open)))\n"
    "(allow hal_oplus_misc_aidl_default vendor_sysfs_gt2pro_flash (dir (read open search getattr)))\n"
    "(allow hal_oplus_misc_aidl_default vendor_sysfs_gt2pro_flash (file (read write open getattr)))\n"
    "(allow hal_oplus_misc_aidl_default vendor_sysfs_gt2pro_flash (lnk_file (read getattr open)))\n"
    "(allow vendor_thermal-engine vendor_sysfs_gt2pro_flash (dir (read open search getattr)))\n"
    "(allow vendor_thermal-engine vendor_sysfs_gt2pro_flash (file (read write open getattr)))\n"
    "(allow vendor_thermal-engine vendor_sysfs_gt2pro_flash (lnk_file (read getattr open)))\n"
    "(allow init_32_0 vendor_sysfs_gt2pro_flash (file (read write open getattr setattr)))\n"
    "(allow vendor_init_32_0 vendor_sysfs_gt2pro_flash (file (read write open getattr setattr)))\n"
)

LED_NODES = [
    f"/sys/{LED_GENFS_PATH.lstrip('/')}/led:torch_0/brightness",
    f"/sys/{LED_GENFS_PATH.lstrip('/')}/led:torch_1/brightness",
    f"/sys/{LED_GENFS_PATH.lstrip('/')}/led:torch_2/brightness",
    f"/sys/{LED_GENFS_PATH.lstrip('/')}/led:torch_3/brightness",
    f"/sys/{LED_GENFS_PATH.lstrip('/')}/led:switch_0/brightness",
    f"/sys/{LED_GENFS_PATH.lstrip('/')}/led:switch_1/brightness",
    f"/sys/{LED_GENFS_PATH.lstrip('/')}/led:switch_2/brightness",
]

RC_CONTENT = (
    "# GT2Pro stage99: direct sysfs LED permissions for native SystemUI dual-flash\n"
    "# (replaces obsolete gt2pro_flashd background daemon and system_server bridge)\n\n"
    "on boot\n"
    + "".join(f"    chmod 0666 {p}\n" for p in LED_NODES)
    + "\non property:sys.boot_completed=1\n"
    + "".join(f"    chmod 0666 {p}\n" for p in LED_NODES)
)

EXPECTED_DUALFLASH_CLASSES = [
    ("classes2.dex", "Lcom/android/systemui/statusbar/policy/FlashlightControllerImpl;"),
    ("classes2.dex", "Lcom/android/systemui/statusbar/policy/FlashlightControllerImpl$2;"),
    ("classes2.dex", "Lcom/android/systemui/statusbar/policy/FlashlightMemoryLevelController;"),
    ("classes4.dex", "Lcom/oplusos/systemui/common/flashlight/OplusFlashLightLevelHelper;"),
    ("classes4.dex", "Lcom/oplus/systemui/qs/tiles/OplusFlashlightTile;"),
    ("classes4.dex", "Lcom/oplus/systemui/qs/detail/flashlight/OplusQSFlashlightDetailView;"),
    ("classes4.dex", "Lcom/oplus/systemui/qs/detail/flashlight/OplusQSFlashlightDetailProvider;"),
]

EXPECTED_CTS_CLASSES = [
    ("classes4.dex", "Lcom/oplus/systemui/navigationbar/gesture/sidegesture/OplusNavigationHandle;"),
    ("classes4.dex", "Lcom/oplus/systemui/navigationbar/gesture/otherbusiness/GestureHomeHandleEventController;"),
]


def load_mod(name: str, fname: str):
    spec = importlib.util.spec_from_file_location(name, ROM / "v2/scripts" / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def patch_sepolicy() -> None:
    """Append vendor_sysfs_gt2pro_flash rules idempotently to vendor CIL files."""
    for path in SEPOLICY_TARGETS:
        assert path.is_file(), f"missing {path}"
        raw = path.read_text(encoding="utf-8")
        if CIL_MARKER in raw:
            # Update existing block if trailing content differs
            idx = raw.index(CIL_MARKER)
            updated = raw[:idx].rstrip("\n") + "\n\n" + CIL_BLOCK
            if updated == raw:
                print(f"  sepolicy already up-to-date: {path.relative_to(ROM)}")
                continue
        else:
            updated = raw.rstrip("\n") + "\n\n" + CIL_BLOCK
        with path.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(updated)
        print(f"  updated sepolicy: {path.relative_to(ROM)}")


def patch_rc() -> None:
    """Write stage99 chmod 0666 rc (dropping legacy gt2pro_flashd service)."""
    FLASH_RC.parent.mkdir(parents=True, exist_ok=True)
    if FLASH_RC.is_file() and FLASH_RC.read_text(encoding="utf-8") == RC_CONTENT:
        print(f"  init rc already up-to-date: {FLASH_RC.relative_to(ROM)}")
        return
    with FLASH_RC.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(RC_CONTENT)
    os.chmod(FLASH_RC, 0o644)
    print(f"  updated init rc: {FLASH_RC.relative_to(ROM)}")


def compile_dual_flash_dex(td: Path, s87) -> bytes:
    """Compile DualFlashNative.java and CircleToSearchNative.java into classes10.dex."""
    assert DUAL_FLASH_SRC.is_file(), f"missing {DUAL_FLASH_SRC}"
    assert CTS_SRC.is_file(), f"missing {CTS_SRC}"
    cls_dir = td / "df_classes"
    dex_dir = td / "df_dex"
    cls_dir.mkdir(parents=True, exist_ok=True)
    dex_dir.mkdir(parents=True, exist_ok=True)
    java_files = sorted(str(p) for p in DUAL_FLASH_SRC.parent.rglob("*.java"))
    assert java_files, "no java files found for SystemUI native helpers"
    s87.run([
        str(JAVAC), "--release", "11",
        "-cp", str(ANDROID_JAR),
        "-d", str(cls_dir),
        *java_files,
    ])
    class_files = sorted(str(p) for p in cls_dir.rglob("*.class"))
    assert class_files, "no compiled class files produced for SystemUI native helpers"
    s87.run([
        str(D8), "--release", "--min-api", "31",
        "--lib", str(ANDROID_JAR),
        "--output", str(dex_dir),
        *class_files,
    ])
    dex_path = dex_dir / "classes.dex"
    assert dex_path.is_file(), "d8 did not produce classes.dex"
    dex_bytes = dex_path.read_bytes()
    assert s87.dex_valid(dex_bytes), "compiled native helpers dex failed checksum check"
    return dex_bytes


# ==================== Surgical Smali Editing Helpers ====================

def _find_method_span(lines: list[str], sig: str) -> tuple[int, int]:
    """Return (start_idx, end_idx) inclusive of .method and .end method."""
    hits = [i for i, ln in enumerate(lines) if ln.startswith(".method ") and sig in ln]
    assert len(hits) == 1, f"expected 1 match for method {sig!r}, found {len(hits)}"
    s = hits[0]
    e = s + 1
    while e < len(lines) and not lines[e].startswith(".end method"):
        e += 1
    assert e < len(lines), f"unterminated method {sig!r}"
    return s, e


def replace_method_body(text: str, sig: str, body_lines: list[str]) -> str:
    """Replace a smali method body while preserving its .method / .end method headers."""
    lines = text.splitlines()
    s, e = _find_method_span(lines, sig)
    new_lines = lines[:s + 1] + body_lines + lines[e:]
    return "\n".join(new_lines) + "\n"


def _body_start_index(lines: list[str], s: int, e: int) -> tuple[int, int]:
    """Return (locals_idx, first_code_idx) inside a smali method."""
    loc_idx = None
    for idx in range(s + 1, e):
        if lines[idx].strip().startswith(".locals "):
            loc_idx = idx
            break
    assert loc_idx is not None, f".locals not found in {lines[s]}"
    k = loc_idx + 1
    in_annot = False
    while k < e:
        st = lines[k].strip()
        if st.startswith(".annotation "):
            in_annot = True
        elif st == ".end annotation":
            in_annot = False
        elif in_annot or st == "" or st.startswith(".param"):
            pass
        else:
            break
        k += 1
    assert k < e, f"no code lines found in {lines[s]}"
    return loc_idx, k


def inject_at_entry(text: str, sig: str, inject_lines: list[str]) -> str:
    """Insert smali instructions right at method entry (after .locals/annotations)."""
    lines = text.splitlines()
    s, e = _find_method_span(lines, sig)
    _loc_idx, first_code = _body_start_index(lines, s, e)
    new_lines = lines[:first_code] + inject_lines + [""] + lines[first_code:]
    return "\n".join(new_lines) + "\n"


def inject_before_returns(
    text: str,
    sig: str,
    inject_lines: list[str],
    ret_prefixes: tuple[str, ...] = ("return-void",),
    save_this_locals: tuple[int, int, str] | None = None,
) -> str:
    """Optionally save p0 at entry (bumping .locals) and insert calls before every matching return."""
    lines = text.splitlines()
    s, e = _find_method_span(lines, sig)
    if save_this_locals is not None:
        old_loc, new_loc, save_reg = save_this_locals
        loc_idx, first_code = _body_start_index(lines, s, e)
        cur_loc_line = lines[loc_idx].strip()
        assert cur_loc_line == f".locals {old_loc}", (
            f"expected '.locals {old_loc}' in {lines[s]}, got {cur_loc_line!r}"
        )
        lines[loc_idx] = f"    .locals {new_loc}"
        move_op = f"    move-object/from16 {save_reg}, p0" if int(save_reg[1:]) >= 16 else f"    move-object {save_reg}, p0"
        lines = lines[:first_code] + [move_op, ""] + lines[first_code:]
        s, e = _find_method_span(lines, sig)

    out_body: list[str] = []
    ret_count = 0
    for idx in range(s + 1, e):
        st = lines[idx].strip()
        if any(st == p or st.startswith(p + " ") for p in ret_prefixes):
            out_body.extend(inject_lines)
            out_body.append("")
            ret_count += 1
        out_body.append(lines[idx])
    assert ret_count >= 1, f"no return instruction matching {ret_prefixes} found in {sig}"
    new_lines = lines[:s + 1] + out_body + lines[e:]
    return "\n".join(new_lines) + "\n"


def patch_smali_tree(dec_dir: Path) -> None:
    """Apply verified stage99 smali patches to decoded classes2 and classes4 trees."""
    # 1. FlashlightControllerImpl.smali (classes2 -> smali/)
    ctrl_p = dec_dir / "smali/com/android/systemui/statusbar/policy/FlashlightControllerImpl.smali"
    assert ctrl_p.is_file(), f"missing {ctrl_p}"
    txt = ctrl_p.read_text(encoding="utf-8")
    txt = inject_before_returns(
        txt,
        "<init>(Lcom/android/systemui/dump/DumpManager;",
        ["    invoke-static {p0}, Lcom/gt2pro/sysui/DualFlashNative;->onControllerInit(Ljava/lang/Object;)V"],
        ret_prefixes=("return-void",),
    )
    txt = inject_before_returns(
        txt,
        "getCameraId()Ljava/lang/String;",
        ["    invoke-static/range {v13 .. v13}, Lcom/gt2pro/sysui/DualFlashNative;->onControllerInit(Ljava/lang/Object;)V"],
        ret_prefixes=("return-object",),
        save_this_locals=(13, 14, "v13"),
    )
    txt = replace_method_body(txt, "isAvailable()Z", [
        "    .locals 1", "",
        "    invoke-static {}, Lcom/gt2pro/sysui/DualFlashNative;->isAvailable()Z", "",
        "    move-result v0", "",
        "    return v0",
    ])
    txt = replace_method_body(txt, "isEnabled()Z", [
        "    .locals 1", "",
        "    invoke-static {}, Lcom/gt2pro/sysui/DualFlashNative;->isEnabled()Z", "",
        "    move-result v0", "",
        "    return v0",
    ])
    txt = replace_method_body(txt, "getFlashlightLevel()I", [
        "    .locals 1", "",
        "    invoke-static {}, Lcom/gt2pro/sysui/DualFlashNative;->getFlashLevel()I", "",
        "    move-result v0", "",
        "    return v0",
    ])
    txt = replace_method_body(txt, "setFlashlight(ZZ)V", [
        "    .locals 0", "",
        "    invoke-static {p0, p1}, Lcom/gt2pro/sysui/DualFlashNative;->setFlashlight(Ljava/lang/Object;Z)V", "",
        "    return-void",
    ])
    txt = replace_method_body(txt, "setLevel(I)V", [
        "    .locals 0", "",
        "    invoke-static {p0, p1}, Lcom/gt2pro/sysui/DualFlashNative;->setLevel(Ljava/lang/Object;I)V", "",
        "    return-void",
    ])
    txt = replace_method_body(txt, "setFlashlightLevel(IZ)V", [
        "    .locals 0", "",
        "    invoke-static {p0, p1}, Lcom/gt2pro/sysui/DualFlashNative;->setFlashlightLevel(Ljava/lang/Object;I)V", "",
        "    return-void",
    ])
    ctrl_p.write_text(txt, encoding="utf-8")

    # 2. FlashlightControllerImpl$2.smali (classes2 -> smali/)
    cb_p = dec_dir / "smali/com/android/systemui/statusbar/policy/FlashlightControllerImpl$2.smali"
    assert cb_p.is_file(), f"missing {cb_p}"
    txt = cb_p.read_text(encoding="utf-8")
    txt = replace_method_body(txt, "onTorchModeChanged(Ljava/lang/String;Z)V", [
        "    .locals 1", "",
        "    iget-object v0, p0, Lcom/android/systemui/statusbar/policy/FlashlightControllerImpl$2;->this$0:Lcom/android/systemui/statusbar/policy/FlashlightControllerImpl;", "",
        "    invoke-static {v0, p1, p2}, Lcom/gt2pro/sysui/DualFlashNative;->onExternalTorchChanged(Ljava/lang/Object;Ljava/lang/String;Z)V", "",
        "    return-void",
    ])
    txt = replace_method_body(txt, "onTorchModeUnavailable(Ljava/lang/String;)V", [
        "    .locals 1", "",
        "    iget-object v0, p0, Lcom/android/systemui/statusbar/policy/FlashlightControllerImpl$2;->this$0:Lcom/android/systemui/statusbar/policy/FlashlightControllerImpl;", "",
        "    invoke-static {v0, p1}, Lcom/gt2pro/sysui/DualFlashNative;->onTorchUnavailable(Ljava/lang/Object;Ljava/lang/String;)V", "",
        "    return-void",
    ])
    txt = replace_method_body(txt, "onTorchStrengthLevelChanged(Ljava/lang/String;I)V", [
        "    .locals 0", "",
        "    return-void",
    ])
    cb_p.write_text(txt, encoding="utf-8")

    # 3. FlashlightMemoryLevelController.smali (classes2 -> smali/)
    mem_p = dec_dir / "smali/com/android/systemui/statusbar/policy/FlashlightMemoryLevelController.smali"
    assert mem_p.is_file(), f"missing {mem_p}"
    txt = mem_p.read_text(encoding="utf-8")
    txt = replace_method_body(txt, "queryMemoryFlashlightLevel()I", [
        "    .locals 1", "",
        "    invoke-static {}, Lcom/gt2pro/sysui/DualFlashNative;->getFlashLevel()I", "",
        "    move-result v0", "",
        "    return v0",
    ])
    mem_p.write_text(txt, encoding="utf-8")

    # 4. OplusFlashLightLevelHelper.smali (classes4 -> smali_classes2/)
    lvl_p = dec_dir / "smali_classes2/com/oplusos/systemui/common/flashlight/OplusFlashLightLevelHelper.smali"
    assert lvl_p.is_file(), f"missing {lvl_p}"
    txt = lvl_p.read_text(encoding="utf-8")
    txt = replace_method_body(txt, "constructor <clinit>()V", [
        "    .locals 1", "",
        "    new-instance v0, Lcom/oplusos/systemui/common/flashlight/OplusFlashLightLevelHelper;", "",
        "    invoke-direct {v0}, Ljava/lang/Object;-><init>()V", "",
        "    sput-object v0, Lcom/oplusos/systemui/common/flashlight/OplusFlashLightLevelHelper;->INSTANCE:Lcom/oplusos/systemui/common/flashlight/OplusFlashLightLevelHelper;", "",
        "    const/16 v0, 0x64", "",
        "    sput v0, Lcom/oplusos/systemui/common/flashlight/OplusFlashLightLevelHelper;->maxFlashLightLevel:I", "",
        "    const/16 v0, 0x19", "",
        "    sput v0, Lcom/oplusos/systemui/common/flashlight/OplusFlashLightLevelHelper;->superSaveLightLevel:I", "",
        "    const/16 v0, 0x50", "",
        "    sput v0, Lcom/oplusos/systemui/common/flashlight/OplusFlashLightLevelHelper;->defaultLightLevel:I", "",
        "    return-void",
    ])
    txt = replace_method_body(txt, "mapToLevel$default(FF)I", [
        "    .locals 1", "",
        "    invoke-static {p1}, Lcom/gt2pro/sysui/DualFlashNative;->mapToLevel(F)I", "",
        "    move-result v0", "",
        "    return v0",
    ])
    txt = replace_method_body(txt, "getMaxFlashLightLevel()I", [
        "    .locals 1", "",
        "    const/16 v0, 0x64", "",
        "    return v0",
    ])
    txt = replace_method_body(txt, "mapFromLevel(I)Lkotlin/Pair;", [
        "    .locals 1", "",
        "    invoke-static {p1}, Lcom/gt2pro/sysui/DualFlashNative;->mapFromLevel(I)Ljava/lang/Object;", "",
        "    move-result-object v0", "",
        "    check-cast v0, Lkotlin/Pair;", "",
        "    return-object v0",
    ])
    lvl_p.write_text(txt, encoding="utf-8")

    # 5. OplusFlashlightTile.smali (classes4 -> smali_classes2/)
    tile_p = dec_dir / "smali_classes2/com/oplus/systemui/qs/tiles/OplusFlashlightTile.smali"
    assert tile_p.is_file(), f"missing {tile_p}"
    txt = tile_p.read_text(encoding="utf-8")
    txt = inject_before_returns(
        txt,
        "handleUpdateState(Lcom/android/systemui/plugins/qs/QSTile$BooleanState;Ljava/lang/Object;)V",
        ["    invoke-static {v5, p1}, Lcom/gt2pro/sysui/DualFlashNative;->afterTileUpdateState(Ljava/lang/Object;Ljava/lang/Object;)V"],
        ret_prefixes=("return-void",),
        save_this_locals=(5, 6, "v5"),
    )
    tile_p.write_text(txt, encoding="utf-8")

    # 6. OplusQSFlashlightDetailView.smali (classes4 -> smali_classes2/)
    dv_p = dec_dir / "smali_classes2/com/oplus/systemui/qs/detail/flashlight/OplusQSFlashlightDetailView.smali"
    assert dv_p.is_file(), f"missing {dv_p}"
    txt = dv_p.read_text(encoding="utf-8")
    txt = inject_at_entry(
        txt,
        "applyProgressToUi(FFLcom/oplus/systemui/qs/detail/flashlight/ProgressRenderMode;)V",
        ["    invoke-static {p0, p2}, Lcom/gt2pro/sysui/DualFlashNative;->onDetailApplyProgress(Ljava/lang/Object;F)V"],
    )
    txt = inject_before_returns(
        txt,
        "inflateSecondaryLayout()V",
        ["    invoke-static {v5}, Lcom/gt2pro/sysui/DualFlashNative;->onDetailInflate(Ljava/lang/Object;)V"],
        ret_prefixes=("return-void",),
        save_this_locals=(5, 6, "v5"),
    )
    txt = inject_before_returns(
        txt,
        "rebuildStructureForOrientation(Z)V",
        ["    invoke-static {v2}, Lcom/gt2pro/sysui/DualFlashNative;->onDetailRebuild(Ljava/lang/Object;)V"],
        ret_prefixes=("return-void",),
        save_this_locals=(2, 3, "v2"),
    )
    txt = inject_before_returns(
        txt,
        "renderSwitchState(Z)V",
        ["    invoke-static {v3, p1}, Lcom/gt2pro/sysui/DualFlashNative;->onDetailRenderSwitch(Ljava/lang/Object;Z)V"],
        ret_prefixes=("return-void",),
        save_this_locals=(3, 4, "v3"),
    )
    dv_p.write_text(txt, encoding="utf-8")

    # 7. OplusQSFlashlightDetailProvider.smali (classes4 -> smali_classes2/)
    prov_p = dec_dir / "smali_classes2/com/oplus/systemui/qs/detail/flashlight/OplusQSFlashlightDetailProvider.smali"
    assert prov_p.is_file(), f"missing {prov_p}"
    txt = prov_p.read_text(encoding="utf-8")
    txt = inject_before_returns(
        txt,
        "createDialogView(Landroid/content/Context;)Landroid/view/View;",
        ["    invoke-static {p1}, Lcom/gt2pro/sysui/DualFlashNative;->onDetailInflate(Ljava/lang/Object;)V"],
        ret_prefixes=("return-object",),
    )
    prov_p.write_text(txt, encoding="utf-8")

    # 8. OplusNavigationHandle.smali (classes4 -> smali_classes2/): native Circle to Search eligibility
    nh_p = dec_dir / "smali_classes2/com/oplus/systemui/navigationbar/gesture/sidegesture/OplusNavigationHandle.smali"
    assert nh_p.is_file(), f"missing {nh_p}"
    txt = nh_p.read_text(encoding="utf-8")
    txt = inject_before_returns(
        txt,
        "shouldHandlePress()Z",
        [
            "    invoke-static {v1, p0}, Lcom/gt2pro/sysui/CircleToSearchNative;->shouldHandlePress(Ljava/lang/Object;Z)Z",
            "",
            "    move-result p0",
        ],
        ret_prefixes=("return",),
        save_this_locals=(1, 2, "v1"),
    )
    nh_p.write_text(txt, encoding="utf-8")

    # 9. GestureHomeHandleEventController.smali (classes4 -> smali_classes2/): invoke ContextualSearch
    gh_p = dec_dir / "smali_classes2/com/oplus/systemui/navigationbar/gesture/otherbusiness/GestureHomeHandleEventController.smali"
    assert gh_p.is_file(), f"missing {gh_p}"
    txt = gh_p.read_text(encoding="utf-8")
    txt = inject_at_entry(
        txt,
        "onLongClick()V",
        [
            "    invoke-static {p0}, Lcom/gt2pro/sysui/CircleToSearchNative;->onHomeHandleLongClick(Ljava/lang/Object;)Z",
            "",
            "    move-result v0",
            "",
            "    if-eqz v0, :cond_gt2pro_cts_fallback",
            "",
            "    return-void",
            "",
            "    :cond_gt2pro_cts_fallback",
        ],
    )
    gh_p.write_text(txt, encoding="utf-8")

    # 10. OplusGlobalActionsDialog$OplusShutdownAction.smali (classes9 -> smali_classes3/): attach Recovery/Fastboot slider
    sa_p = dec_dir / "smali_classes3/com/oplus/systemui/shutdown/OplusGlobalActionsDialog$OplusShutdownAction.smali"
    assert sa_p.is_file(), f"missing {sa_p}"
    txt = sa_p.read_text(encoding="utf-8")
    txt = inject_before_returns(
        txt,
        "create(Landroid/content/Context;Landroid/view/View;Landroid/view/ViewGroup;Landroid/view/LayoutInflater;)Landroid/view/View;",
        ["    invoke-static {v0}, Lcom/gt2pro/sysui/PowerMenuNative;->attachSliderFromAction(Ljava/lang/Object;)V"],
        ret_prefixes=("return-object",),
        save_this_locals=(0, 1, "v0"),
    )
    sa_p.write_text(txt, encoding="utf-8")

    # 11. OplusGlobalActionsDialog.smali (classes4 -> smali_classes2/): reset slider on show & dismiss
    ga_p = dec_dir / "smali_classes2/com/oplus/systemui/shutdown/OplusGlobalActionsDialog.smali"
    assert ga_p.is_file(), f"missing {ga_p}"
    txt = ga_p.read_text(encoding="utf-8")
    txt = inject_at_entry(
        txt,
        "handleShow()V",
        ["    invoke-static {p0}, Lcom/gt2pro/sysui/PowerMenuNative;->onDialogShow(Ljava/lang/Object;)V"],
    )
    txt = inject_at_entry(
        txt,
        "onDismiss(Landroid/content/DialogInterface;)V",
        ["    invoke-static {p0}, Lcom/gt2pro/sysui/PowerMenuNative;->onDialogDismiss(Ljava/lang/Object;)V"],
    )
    ga_p.write_text(txt, encoding="utf-8")

    # 12. OplusShutdownView.smali (classes9 -> smali_classes3/): align stock pill/icons & center Emergency SOS
    sdv_p = dec_dir / "smali_classes3/com/oplus/systemui/shutdown/OplusShutdownView.smali"
    assert sdv_p.is_file(), f"missing {sdv_p}"
    txt = sdv_p.read_text(encoding="utf-8")
    emg_target = (
        "    iget-object v3, v0, Lcom/oplus/systemui/shutdown/OplusShutdownView;->mEmergencyBarRectF:Landroid/graphics/RectF;\n\n"
        "    iget-object v5, v0, Lcom/oplus/systemui/shutdown/OplusShutdownView;->mBarRectF:Landroid/graphics/RectF;\n\n"
        "    iget v5, v5, Landroid/graphics/RectF;->left:F\n\n"
        "    iget v6, v0, Lcom/oplus/systemui/shutdown/OplusShutdownView;->mBarWidth:I\n\n"
        "    div-int/lit8 v6, v6, 0x2\n\n"
        "    int-to-float v6, v6\n\n"
        "    add-float/2addr v5, v6"
    )
    emg_repl = (
        "    iget-object v3, v0, Lcom/oplus/systemui/shutdown/OplusShutdownView;->mEmergencyBarRectF:Landroid/graphics/RectF;\n\n"
        "    invoke-virtual {v0}, Landroid/view/View;->getWidth()I\n\n"
        "    move-result v5\n\n"
        "    int-to-float v5, v5\n\n"
        "    const/high16 v6, 0x40000000    # 2.0f\n\n"
        "    div-float/2addr v5, v6"
    )
    assert txt.count(emg_target) == 1, f"expected 1 Emergency SOS center target in OplusShutdownView, found {txt.count(emg_target)}"
    txt = txt.replace(emg_target, emg_repl, 1)
    txt = inject_before_returns(
        txt,
        "onMeasure(II)V",
        ["    invoke-static {p0}, Lcom/gt2pro/sysui/PowerMenuNative;->onShutdownViewMeasure(Landroid/view/View;)V"],
        ret_prefixes=("return-void",),
    )
    txt = inject_before_returns(
        txt,
        "onDraw(Landroid/graphics/Canvas;)V",
        [
            "    move-object/from16 v0, p0",
            "",
            "    invoke-static {v0}, Lcom/gt2pro/sysui/PowerMenuNative;->onShutdownViewDraw(Landroid/view/View;)V",
        ],
        ret_prefixes=("return-void",),
    )
    sdv_p.write_text(txt, encoding="utf-8")
    print("  smali patches applied across 7 flashlight + 2 Circle to Search + 3 Power Menu classes")


def rebuild_systemui(s87, s89) -> None:
    """Patch SystemUI.apk from BACKUP (.pre99), verify stage87/89 preserved, zipalign + sign."""
    assert APK.is_file(), f"missing {APK}"
    assert APKTOOL.is_file(), f"missing {APKTOOL}"
    if not BACKUP.is_file():
        with zipfile.ZipFile(APK) as z:
            assert s89.sb0_state(z) == "patched", "stage89 missing on tree SystemUI.apk"
        BACKUP.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(APK, BACKUP)
        print(f"  backed up stage87+89 SystemUI.apk -> {BACKUP.relative_to(ROM)}")

    with zipfile.ZipFile(BACKUP) as z:
        assert s89.sb0_state(z) == "patched", "stage89 missing on backup SystemUI.apk.pre99"
        orig_c3_sha = hashlib.sha256(z.read("classes3.dex")).hexdigest()

    with tempfile.TemporaryDirectory(prefix="stage99_", dir=str(TMP)) as td_s:
        td = Path(td_s)
        dex10_bytes = compile_dual_flash_dex(td, s87)
        print(f"  compiled DualFlashNative -> classes10.dex ({len(dex10_bytes):,} B)")

        mini_apk = td / "mini.apk"
        with zipfile.ZipFile(BACKUP) as zin, zipfile.ZipFile(
            mini_apk, "w", compression=zipfile.ZIP_STORED
        ) as zmini:
            zmini.writestr("AndroidManifest.xml", zin.read("AndroidManifest.xml"))
            zmini.writestr("classes.dex", zin.read("classes2.dex"))
            zmini.writestr("classes2.dex", zin.read("classes4.dex"))
            zmini.writestr("classes3.dex", zin.read("classes9.dex"))

        dec_dir = td / "dec"
        s87.run([
            str(JAVA), "-jar", str(APKTOOL),
            "d", "-f", "-r", "--no-assets", "-j", "8",
            "-o", str(dec_dir), str(mini_apk),
        ])
        patch_smali_tree(dec_dir)

        built_mini = td / "mini_built.apk"
        s87.run([
            str(JAVA), "-jar", str(APKTOOL),
            "b", "-f", "-j", "8", "-o", str(built_mini), str(dec_dir),
        ])
        with zipfile.ZipFile(built_mini) as zb:
            new_c2 = zb.read("classes.dex")
            new_c4 = zb.read("classes2.dex")
            new_c9 = zb.read("classes3.dex")
        assert s87.dex_valid(new_c2), "rebuilt classes2.dex failed dex_valid"
        assert s87.dex_valid(new_c4), "rebuilt classes4.dex failed dex_valid"
        assert s87.dex_valid(new_c9), "rebuilt classes9.dex failed dex_valid"

        unaligned = td / "SystemUI.unaligned.apk"
        with zipfile.ZipFile(BACKUP) as zin, zipfile.ZipFile(
            unaligned, "w", compression=zipfile.ZIP_DEFLATED
        ) as zout:
            for info in zin.infolist():
                if info.filename.startswith("META-INF/") or info.filename == "classes10.dex":
                    continue
                if info.filename == "classes2.dex":
                    data = new_c2
                elif info.filename == "classes4.dex":
                    data = new_c4
                elif info.filename == "classes9.dex":
                    data = new_c9
                else:
                    data = zin.read(info.filename)
                zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                zi.compress_type = info.compress_type
                zi.external_attr = info.external_attr
                zi.internal_attr = info.internal_attr
                zi.create_system = info.create_system
                zout.writestr(zi, data)

            zi10 = zipfile.ZipInfo("classes10.dex", date_time=(2009, 1, 1, 0, 0, 0))
            zi10.compress_type = zipfile.ZIP_STORED
            zout.writestr(zi10, dex10_bytes)

        signed = s87.resign(unaligned)
        shutil.copyfile(signed, APK)
        if signed.is_file():
            signed.unlink()
        print(f"  installed signed SystemUI.apk ({APK.stat().st_size:,} B)")

    if OAT_DIR.is_dir():
        removed = []
        for f in sorted(OAT_DIR.glob("SystemUI.*")):
            if f.suffix in (".art", ".odex", ".vdex"):
                f.unlink()
                removed.append(f.name)
        if removed:
            print(f"  removed stale oat: {removed}")

    with zipfile.ZipFile(APK) as z:
        assert hashlib.sha256(z.read("classes3.dex")).hexdigest() == orig_c3_sha, (
            "classes3.dex changed unexpectedly"
        )


def _find_method_insns(dex: bytes, s92, desc: str, method_name: str) -> list[int]:
    dx = s92.Dex(dex)
    hits = [coff for name, coff in dx.class_methods(desc) if name == method_name]
    assert hits, f"{method_name} not found in {desc}"
    return dx.insns(hits[0])


def check() -> None:
    s87 = load_mod("stage87", "stage87_fingerprint_hbm.py")
    s89 = load_mod("stage89", "stage89_fp_brightness_zero.py")
    s92 = load_mod("stage92", "stage92_contextualsearch.py")

    for p in SEPOLICY_TARGETS:
        assert p.is_file(), f"missing {p}"
        txt = p.read_text(encoding="utf-8")
        assert CIL_BLOCK in txt, f"stage99 CIL block missing in {p}"

    assert FLASH_RC.is_file() and FLASH_RC.read_text(encoding="utf-8") == RC_CONTENT, (
        f"init rc mismatch: {FLASH_RC}"
    )

    assert APK.is_file(), f"missing {APK}"
    res = subprocess.run([str(s87.APKSIGNER), "verify", str(APK)], capture_output=True, text=True)
    assert res.returncode == 0, f"apksigner verify failed:\n{res.stdout}\n{res.stderr}"

    with zipfile.ZipFile(APK) as z:
        for dn in ("classes2.dex", "classes3.dex", "classes4.dex", "classes9.dex", "classes10.dex"):
            info = z.getinfo(dn)
            assert info.compress_type == zipfile.ZIP_STORED, f"{dn} must be STORED"
            assert s87.dex_valid(z.read(dn)), f"{dn} dex checksum invalid"

        assert s89.sb0_state(z) == "patched", "stage89 SB0 patch lost in classes3.dex"
        if BACKUP.is_file():
            with zipfile.ZipFile(BACKUP) as zb:
                assert hashlib.sha256(z.read("classes3.dex")).digest() == hashlib.sha256(
                    zb.read("classes3.dex")
                ).digest(), "classes3.dex differs from pre99 backup"

        d4 = z.read("classes4.dex")
        vh89_insns = _find_method_insns(
            d4,
            s92,
            "Lcom/oplusos/systemui/common/feature/KeyguardFeatureOption;",
            "$r8$lambda$vh89e6iVJtakstICHi7amzY1Lt0",
        )
        assert vh89_insns[:2] == [0x0012, 0x000F], (
            f"stage87 vh89 patch lost: {[hex(x) for x in vh89_insns[:4]]}"
        )

        d10 = z.read("classes10.dex")
        assert b"Lcom/gt2pro/sysui/DualFlashNative;" in d10, "DualFlashNative missing in classes10.dex"
        assert b"Lcom/gt2pro/sysui/CircleToSearchNative;" in d10, "CircleToSearchNative missing in classes10.dex"
        assert b"Lcom/gt2pro/sysui/PowerMenuNative;" in d10, "PowerMenuNative missing in classes10.dex"
        assert b"Lcom/gt2pro/sysui/AdvancedRebootSliderView;" in d10, "AdvancedRebootSliderView missing in classes10.dex"
        d9 = z.read("classes9.dex")
        assert b"Lcom/gt2pro/sysui/PowerMenuNative;" in d9, "PowerMenuNative missing in classes9.dex"

        dex_cache = {"classes2.dex": z.read("classes2.dex"), "classes4.dex": d4}
        for dn, desc in EXPECTED_DUALFLASH_CLASSES:
            dex = dex_cache[dn]
            assert b"DualFlashNative" in dex, f"DualFlashNative reference missing in {dn}"
            dx = s92.Dex(dex)
            assert dx.class_methods(desc), f"{desc} missing from {dn}"

        assert b"Lcom/gt2pro/sysui/CircleToSearchNative;" in d4, "CircleToSearchNative missing in classes4.dex"
        assert b"onHomeHandleLongClick" in d4, "onHomeHandleLongClick call missing in classes4.dex"
        dx4 = s92.Dex(d4)
        for dn, desc in EXPECTED_CTS_CLASSES:
            assert dx4.class_methods(desc), f"{desc} missing from {dn}"

    for rt_p in RUNTIME_SH_TARGETS:
        assert rt_p.is_file(), f"missing {rt_p}"
        rt_txt = rt_p.read_text(encoding="utf-8")
        assert "search_press_hold_nav_handle_enabled" in rt_txt, f"CTS press_hold default missing in {rt_p}"
        assert "circle_to_search_enable_navi" in rt_txt, f"CTS navi default missing in {rt_p}"
    assert RUNTIME_SH_TARGETS[0].read_bytes() == RUNTIME_SH_TARGETS[1].read_bytes(), (
        "gt2pro_runtime.sh out of sync between 30_tree and 50_patches/bake_src"
    )

    assert not list(OAT_DIR.glob("SystemUI.*")) if OAT_DIR.is_dir() else True

    print(
        "check OK: vendor CIL present, gt2pro_flashd.rc chmod 0666 ready, "
        "SystemUI.apk signed+aligned, classes2/3/4/10 dex valid, "
        "stage87+stage89 intact, DualFlashNative wired in 7 classes, "
        "CircleToSearchNative wired in 2 nav-handle classes + gt2pro_runtime.sh synced"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage99_native_dual_flash ==")
    if args.check:
        check()
        return
    s87 = load_mod("stage87", "stage87_fingerprint_hbm.py")
    s89 = load_mod("stage89", "stage89_fp_brightness_zero.py")
    patch_sepolicy()
    patch_rc()
    rebuild_systemui(s87, s89)
    check()
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["99_native_dual_flash"] = (
        "done (vendor_sysfs_gt2pro_flash genfscon + platform_app/hal_camera_default/"
        "init rules in vendor_sepolicy{,_debug}.cil; gt2pro_flashd.rc sets chmod 0666 "
        "on PM8350C LED brightness nodes without background daemon; pure-Java "
        "DualFlashNative + CircleToSearchNative compiled into SystemUI classes10.dex "
        "with surgical smali hooks in classes2/4 for dual-LED QS tile/slider/V-gesture "
        "AND nav-handle Circle to Search + gt2pro_runtime.sh Gemini/CTS defaults; "
        "stage87+89 preserved; backup SystemUI.apk.pre99)"
    )
    state_path.write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
