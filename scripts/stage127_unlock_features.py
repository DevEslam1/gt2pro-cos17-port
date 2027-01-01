#!/usr/bin/env python3
"""Stage 127 — unlock remaining ColorOS 17 port features (call recording,
Liquid Glass / SpotLight shade, AOD exp flag, Motion Relief, Multi-App Cloner,
and system-wide FLAG_SECURE bypass).

Changes applied:
1. Call recording unlocked globally (`my_product/etc/extension/*/appfeature.country.dynamic_features.xml`):
   Removes all four country-level call-record blocking entries across all 99
   country XMLs (`com.android.incallui.not_support_record`,
   `com.android.incallui.no_display_record`,
   `com.android.phone.no_display_record`,
   `com.oplus.soundrecorder.no_display_record`).
2. Full SpotLight / Liquid Glass notification shade (`my_stock/etc/extension/com.oplus.app-features.xml`):
   Ensures `com.oplus.systemui.enable_lightfeature_notificationshade` stays
   `boolean:true` (on ColorOS 17 201, `true` enables the edge light/reflection).
3. Remove dead CN AOD flag (`my_region/etc/extension/com.oplus.app-features.xml`):
   Removes `com.android.systemui.aod_not_exp_theme`. Protected CN framework
   traps (deepthinker, phone/incallui/telecom.region_cn, usb_service_for_cta,
   lockassistant) are untouched.
4. Motion Relief & Multi-App Cloner (`my_product/etc/extension/com.oplus.oplus-feature.xml`):
   Adds verified `oplus-services.jar` feature flags:
   - `oplus.hardware.display.motion_sickness`
   - `oplus.software.multiapp.add_more_multiapps`
5. Disable `FLAG_SECURE` system-wide (`v2/50_patches/system.img`):
   Patches `WindowState.isSecureLocked()Z` in `services.jar` (`classes4.dex`)
   to `const/4 v0, 0; return v0` (`0x0012, 0x000F`), refreshes DEX SHA-1/Adler,
   regenerates `services.jar.fsv_meta`, and repacks `system.img` preserving UUID.
   Original `system.img` is backed up to `v2/50_patches/system.img.pre127`.

No kernel, SELinux CIL, display/HAL, or stage104 precompiled-policy edits.

Usage:
    python3 v2/scripts/stage127_unlock_features.py
    python3 v2/scripts/stage127_unlock_features.py --check
    python3 v2/scripts/stage127_unlock_features.py --xml-only
"""
from __future__ import annotations

import argparse
import glob
import importlib.util
import json
import os
import re
import shutil
import struct
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE_DEFAULT = ROM / "v2/30_tree"
BASE_IMG = ROM / "v2/50_patches/system.img"
BACKUP_IMG = ROM / "v2/50_patches/system.img.pre127"

MY_STOCK_APP_FEAT_REL = "my_stock/etc/extension/com.oplus.app-features.xml"
MY_REGION_APP_FEAT_REL = "my_region/etc/extension/com.oplus.app-features.xml"
MY_PRODUCT_OPLUS_FEAT_REL = "my_product/etc/extension/com.oplus.oplus-feature.xml"
COUNTRY_FEAT_GLOB = "my_product/etc/extension/*/appfeature.country.dynamic_features.xml"

CALL_RECORD_BLOCK_FLAGS: tuple[str, ...] = (
    "com.android.incallui.not_support_record",
    "com.android.incallui.no_display_record",
    "com.android.phone.no_display_record",
    "com.oplus.soundrecorder.no_display_record",
)

MY_PRODUCT_ADD_FEATURES: tuple[str, ...] = (
    "oplus.hardware.display.motion_sickness",
    "oplus.software.multiapp.add_more_multiapps",
)

MY_REGION_REMOVE_APP_FEATURES: tuple[str, ...] = (
    "com.android.systemui.aod_not_exp_theme",
)

LIGHTFEATURE_NAME = "com.oplus.systemui.enable_lightfeature_notificationshade"

CLS_WINDOW_STATE = "Lcom/android/server/wm/WindowState;"
METHOD_IS_SECURE = "isSecureLocked"
# const/4 v0, 0 (0x0012); return v0 (0x000f)
INSN_RETURN_FALSE = (0x0012, 0x000F)

APP_FEAT_RE = re.compile(r'<app_feature\s+name="([^"]+)"')
OPLUS_FEAT_RE = re.compile(r'<oplus-feature\s+name="([^"]+)"')


def load_mod(name: str, fname: str):
    spec = importlib.util.spec_from_file_location(name, ROM / "v2/scripts" / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def patch_call_recording(tree: Path, check_only: bool) -> int:
    files = sorted(glob.glob(str(tree / COUNTRY_FEAT_GLOB)))
    assert files, f"no country dynamic feature files under {tree}"
    changed_files = 0
    removed_total = 0
    for fstr in files:
        p = Path(fstr)
        text = p.read_text(encoding="utf-8")
        kept: list[str] = []
        removed_here = 0
        for line in text.splitlines(keepends=True):
            m = APP_FEAT_RE.search(line)
            if m and m.group(1) in CALL_RECORD_BLOCK_FLAGS:
                removed_here += 1
                continue
            kept.append(line)
        new_text = "".join(kept)
        # Validate well-formed XML
        ET.fromstring(new_text)
        if check_only:
            if removed_here:
                raise SystemExit(
                    f"call-recording block flag still present in {p.relative_to(tree)} ({removed_here}x)"
                )
        elif removed_here:
            p.write_text(new_text, encoding="utf-8", newline="\n")
            changed_files += 1
            removed_total += removed_here
    if check_only:
        print(f"  [OK] call recording unlocked across all {len(files)} country XMLs")
    else:
        print(
            f"  [DONE] call recording: stripped {removed_total} restriction(s) from {changed_files}/{len(files)} country XMLs"
        )
    return removed_total


def patch_lightfeature_shade(tree: Path, check_only: bool) -> bool:
    p = tree / MY_STOCK_APP_FEAT_REL
    assert p.is_file(), f"missing {p}"
    text = p.read_text(encoding="utf-8")
    target_true = f'<app_feature name="{LIGHTFEATURE_NAME}" args="boolean:true"/>'
    pat_true = re.compile(rf'<app_feature\s+name="{re.escape(LIGHTFEATURE_NAME)}"\s+args="boolean:true"\s*/>')
    pat_false = re.compile(rf'<app_feature\s+name="{re.escape(LIGHTFEATURE_NAME)}"\s+args="boolean:false"\s*/>')
    m_true = pat_true.search(text)
    m_false = pat_false.search(text)
    if check_only:
        if m_false or not m_true:
            raise SystemExit(f"{LIGHTFEATURE_NAME} is not boolean:true in {MY_STOCK_APP_FEAT_REL}")
        ET.fromstring(text)
        print(f"  [OK] {LIGHTFEATURE_NAME}=true")
        return False
    if m_false:
        new_text = pat_false.sub(target_true, text, count=1)
        ET.fromstring(new_text)
        p.write_text(new_text, encoding="utf-8", newline="\n")
        print(f"  [DONE] {LIGHTFEATURE_NAME}: false -> true")
        return True
    if m_true:
        ET.fromstring(text)
        print(f"  [SKIP] {LIGHTFEATURE_NAME} already true")
        return False
    raise SystemExit(f"{LIGHTFEATURE_NAME} not found in {MY_STOCK_APP_FEAT_REL}")


def patch_my_region_app_features(tree: Path, check_only: bool) -> int:
    p = tree / MY_REGION_APP_FEAT_REL
    assert p.is_file(), f"missing {p}"
    text = p.read_text(encoding="utf-8")
    kept: list[str] = []
    removed = 0
    for line in text.splitlines(keepends=True):
        m = APP_FEAT_RE.search(line)
        if m and m.group(1) in MY_REGION_REMOVE_APP_FEATURES:
            removed += 1
            continue
        kept.append(line)
    new_text = "".join(kept)
    ET.fromstring(new_text)
    if check_only:
        if removed:
            raise SystemExit(f"removed CN flag still present in {MY_REGION_APP_FEAT_REL}")
        print(f"  [OK] my_region dead CN AOD flag absent")
        return 0
    if removed:
        p.write_text(new_text, encoding="utf-8", newline="\n")
        print(f"  [DONE] my_region: removed {removed} dead CN flag(s)")
    else:
        print(f"  [SKIP] my_region dead CN flag already absent")
    return removed


def patch_my_product_oplus_features(tree: Path, check_only: bool) -> int:
    p = tree / MY_PRODUCT_OPLUS_FEAT_REL
    assert p.is_file(), f"missing {p}"
    text = p.read_text(encoding="utf-8")
    present = set(OPLUS_FEAT_RE.findall(text))
    missing = [f for f in MY_PRODUCT_ADD_FEATURES if f not in present]
    if check_only:
        if missing:
            raise SystemExit(f"missing oplus-feature(s) in {MY_PRODUCT_OPLUS_FEAT_REL}: {missing}")
        ET.fromstring(text)
        print(f"  [OK] my_product oplus-features present: {', '.join(MY_PRODUCT_ADD_FEATURES)}")
        return 0
    if not missing:
        ET.fromstring(text)
        print(f"  [SKIP] my_product oplus-features already present")
        return 0
    close_tag = "</oplus-config>"
    assert close_tag in text, f"{close_tag} not found in {MY_PRODUCT_OPLUS_FEAT_REL}"
    insert_lines = "".join(f'\t<oplus-feature name="{feat}"/>\n' for feat in missing)
    idx = text.rfind(close_tag)
    new_text = text[:idx] + insert_lines + text[idx:]
    ET.fromstring(new_text)
    p.write_text(new_text, encoding="utf-8", newline="\n")
    print(f"  [DONE] my_product: added {', '.join(missing)}")
    return len(missing)


def find_is_secure_method(dex: bytes):
    s92 = load_mod("stage92", "stage92_contextualsearch.py")
    dx = s92.Dex(dex)
    hits = [coff for name, coff in dx.class_methods(CLS_WINDOW_STATE) if name == METHOD_IS_SECURE]
    if not hits:
        return None
    assert len(hits) == 1, f"{len(hits)} {METHOD_IS_SECURE} methods found - aborting"
    coff = hits[0]
    w = dx.insns(coff)
    return coff, w[0], w[1] if len(w) > 1 else None


def patch_services_jar_flag_secure(src_jar: Path, dst_jar: Path) -> bool:
    s92 = load_mod("stage92", "stage92_contextualsearch.py")
    patched_name = None
    patched_dex = None
    changed = False
    with zipfile.ZipFile(src_jar, "r") as zin:
        for info in zin.infolist():
            if not (info.filename.startswith("classes") and info.filename.endswith(".dex")):
                continue
            dex = zin.read(info.filename)
            found = find_is_secure_method(dex)
            if found is None:
                continue
            coff, first, second = found
            b = bytearray(dex)
            if (first, second) == INSN_RETURN_FALSE:
                print(f"  [SKIP] {METHOD_IS_SECURE} already patched in {info.filename}")
                patched_dex = dex
            else:
                struct.pack_into("<HH", b, coff + 16, *INSN_RETURN_FALSE)
                patched_dex = s92.refresh_dex(bytes(b))
                changed = True
                print(
                    f"  [DONE] patched {info.filename}: {CLS_WINDOW_STATE}->{METHOD_IS_SECURE} "
                    f"-> return false (fileoff {coff + 16:#x})"
                )
            patched_name = info.filename
            break

        assert patched_name is not None, f"{METHOD_IS_SECURE} not found in services.jar"
        assert s92.dex_valid(patched_dex), "patched dex failed validation"
        if not changed:
            shutil.copyfile(src_jar, dst_jar)
            return False

        with zipfile.ZipFile(dst_jar, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                data = patched_dex if info.filename == patched_name else zin.read(info.filename)
                zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                zi.compress_type = info.compress_type
                zi.external_attr = info.external_attr
                zi.internal_attr = info.internal_attr
                zi.create_system = info.create_system
                zout.writestr(zi, data)
    return True


def check_flag_secure() -> None:
    s31 = load_mod("stage31", "stage31_system_patch.py")
    assert BASE_IMG.is_file(), f"missing {BASE_IMG}"
    with tempfile.TemporaryDirectory(prefix="stage127_chk_") as td_s:
        td = Path(td_s)
        s31.extract_one(BASE_IMG, "system/framework/services.jar", td / "services.jar")
        s31.extract_one(BASE_IMG, "system/framework/services.jar.fsv_meta", td / "services.jar.fsv_meta")
        with zipfile.ZipFile(td / "services.jar", "r") as zf:
            found = find_is_secure_method(zf.read("classes4.dex"))
        assert found is not None, f"{METHOD_IS_SECURE} not found in classes4.dex"
        _, first, second = found
        assert (first, second) == INSN_RETURN_FALSE, (
            f"unexpected insns for {METHOD_IS_SECURE}: {first:#06x} {second:#06x}"
        )
        jar_bytes = (td / "services.jar").read_bytes()
        root, _ = s31.merkle_tree(jar_bytes)
        meta = (td / "services.jar.fsv_meta").read_bytes()
        assert meta[20:52] == root, "services.jar.fsv_meta Merkle root mismatch"
        assert struct.unpack_from("<Q", meta, 12)[0] == len(jar_bytes), "services.jar.fsv_meta size mismatch"
    print("  [OK] services.jar classes4.dex FLAG_SECURE bypassed + fsv_meta verified")


def patch_system_img() -> bool:
    s31 = load_mod("stage31", "stage31_system_patch.py")
    assert BASE_IMG.is_file(), f"missing {BASE_IMG}"
    if not BACKUP_IMG.is_file():
        shutil.copy2(BASE_IMG, BACKUP_IMG)
        print(f"  backed up {BASE_IMG.name} -> {BACKUP_IMG.name}")

    with tempfile.TemporaryDirectory(prefix="stage127_build_") as td_s:
        td = Path(td_s)
        s31.extract_one(BASE_IMG, "system/framework/services.jar", td / "services.jar")
        changed = patch_services_jar_flag_secure(td / "services.jar", td / "services_patched.jar")
        if not changed:
            return False

        meta1 = s31.build_meta((td / "services_patched.jar").read_bytes())

        tree = td / "tree"
        tree.mkdir()
        s31.run([str(s31.EXTRACT), "-i", str(BASE_IMG), "-x", "-o", str(tree)])
        if (tree / "system" / "system" / "framework").is_dir():
            src_root = tree / "system"
        else:
            src_root = tree
        fw = src_root / "framework" if (src_root / "framework").is_dir() else src_root / "system" / "framework"
        assert (fw / "services.jar").is_file(), f"services.jar not found under {fw}"
        shutil.copyfile(td / "services_patched.jar", fw / "services.jar")
        (fw / "services.jar.fsv_meta").write_bytes(meta1)

        oat_dir = fw / "oat/arm64"
        if oat_dir.is_dir():
            for f in sorted(oat_dir.glob("services.*")):
                f.unlink()

        tmp_img = td / "system_new.img"
        s31.run([
            str(s31.MKFS), "-d2", "-zlz4hc,12", "-C", "16384", "-T", s31.SYSTEM_TS,
            "-U", s31.SYSTEM_UUID,
            f"--fs-config-file={s31.DONOR_CFG / 'system_fs_config'}",
            f"--file-contexts={s31.DONOR_CFG / 'system_file_contexts'}",
            str(tmp_img), str(src_root),
        ])
        s31.run([str(s31.FSCK), str(tmp_img)])
        shutil.copyfile(tmp_img, BASE_IMG)
        print(f"  [DONE] repacked {BASE_IMG} ({BASE_IMG.stat().st_size:,} B)")
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=TREE_DEFAULT)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--xml-only", action="store_true")
    ap.add_argument("--skip-flag-secure", action="store_true",
                    help="Keep Android FLAG_SECURE intact (skip services.jar patch)")
    args = ap.parse_args()
    tree = args.tree.resolve()

    print("== stage127_unlock_features ==")
    patch_call_recording(tree, check_only=args.check)
    patch_lightfeature_shade(tree, check_only=args.check)
    patch_my_region_app_features(tree, check_only=args.check)
    patch_my_product_oplus_features(tree, check_only=args.check)

    if not args.xml_only and not args.skip_flag_secure:
        if args.check:
            check_flag_secure()
        else:
            patch_system_img()
            check_flag_secure()

    if args.check:
        print("stage127 --check PASS")
        return

    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["127_unlock_features"] = (
        "done (global call recording unlocked across all 99 country XMLs; "
        "enable_lightfeature_notificationshade=true for SpotLight/Liquid Glass edge reflection; "
        "removed dead CN aod_not_exp_theme from my_region; "
        "added oplus.hardware.display.motion_sickness and oplus.software.multiapp.add_more_multiapps "
        "to my_product; services.jar classes4.dex WindowState.isSecureLocked -> return false "
        "with refreshed fsv_meta; backup system.img.pre127)"
    )
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("stage127 applied and STATE.json updated.")


if __name__ == "__main__":
    main()
