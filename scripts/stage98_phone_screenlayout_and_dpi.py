#!/usr/bin/env python3
"""Stage 98 — system-wide phone screenLayout clamp + native DPI polish.

Fixes two ROM-level issues without relying on LSPosed / GT2ProTweaks.apk:

1. System-wide narrow floating dialogs / PhotoPicker (`services.jar` `classes4.dex`):
   At higher custom DPIs (such as 480 dp / `ro.sf.lcd_density=480` on QHD 1440x3216),
   Android's `WindowContainer.computeScreenLayout(int sourceScreenLayout, int wDp, int hDp)`
   can promote `screenLayout` size bits to `SCREENLAYOUT_SIZE_LARGE` (3) or `XLARGE` (4).
   Material / AndroidX `DialogWhenLarge` themes (including Google PhotoPicker,
   PermissionController, and system dialogs) switch into narrow centered floating windows
   whenever `(screenLayout & SCREENLAYOUT_SIZE_MASK) >= LARGE`.
   Patching the first instruction of `WindowContainer.computeScreenLayout:(III)I`:
       and-int/lit8 v3, v3, #0x3f   (0x03dd 0x3f03)
    -> const/16 v3, #0x22            (0x0313 0x0022 = SCREENLAYOUT_SIZE_NORMAL | LONG_YES)
   bounds `sourceScreenLayout` before `Configuration.reduceScreenLayout` so size never
   exceeds `NORMAL` (2), while still allowing `SMALL` (1) if bounds ever shrink.
   fs-verity metadata is regenerated (oracle-verified) and `system.erofs` is repacked on
   top of stage92/stage93 (preserving ContextualSearch + ShortTermModel patches).
   Backup: `v2/50_patches/system.img.pre98`.

2. Native DPI polish:
   - Fix `STATE_DIR` in `gt2pro_runtime.sh` (`/data/adb/gt2pro_tweaks` -> `/data/local/tmp/gt2pro_tweaks`)
     so `shell` init domain can read/write `custom_dpi` at boot.
   - Update `my_product/build.prop` `screenzoom` tables so the smallest native Display Size step
     corresponds to 480 dp (`360` FHD / `480` QHD) without needing SettingsHook.

Usage:
    python3 v2/scripts/stage98_phone_screenlayout_and_dpi.py [--check]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import struct
import tempfile
import zipfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
BASE_IMG = ROM / "v2/50_patches/system.img"
BACKUP_IMG = ROM / "v2/50_patches/system.img.pre98"
TMP = ROM / "v2/50_patches/.tmp98"
TMP.mkdir(parents=True, exist_ok=True)

WC_DESC = "Lcom/android/server/wm/WindowContainer;"
OLD_INSNS = (0x03DD, 0x3F03)  # and-int/lit8 v3, v3, #0x3f
NEW_INSNS = (0x0313, 0x0022)  # const/16 v3, #0x22 (NORMAL | LONG_YES)

RUNTIME_TARGETS = [
    ROM / "v2/30_tree/system_ext/bin/gt2pro_runtime.sh",
    ROM / "v2/50_patches/bake_src/gt2pro_runtime.sh",
]
OLD_STATE_DIR = 'STATE_DIR="/data/adb/gt2pro_tweaks"'
NEW_STATE_DIR = 'STATE_DIR="/data/local/tmp/gt2pro_tweaks"'

MY_PRODUCT_PROP = ROM / "v2/30_tree/my_product/build.prop"
SCREENZOOM_UPDATES = {
    "ro.density.screenzoom.fdh": "360,420,480,510,540",
    "ro.density.screenzoom.qdh": "480,560,640,680,720",
    "ro.oplus.display.density.screenzoom.fdh": "360,420,440,480,540",
    "ro.oplus.display.density.screenzoom.qdh": "480,560,588,612,666",
}


def load_mod(name: str, fname: str):
    """Load an existing stage script module by filename."""
    spec = importlib.util.spec_from_file_location(name, ROM / "v2/scripts" / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def find_compute_screen_layout(dex: bytes, s92) -> tuple[int, int, int | None] | None:
    """Return (code_off, unit0, unit1) for WindowContainer.computeScreenLayout or None."""
    dx = s92.Dex(dex)
    hits = [coff for name, coff in dx.class_methods(WC_DESC) if name == "computeScreenLayout"]
    if not hits:
        return None
    assert len(hits) == 1, f"{len(hits)} computeScreenLayout methods - aborting"
    coff = hits[0]
    w = dx.insns(coff)
    return coff, w[0], w[1] if len(w) > 1 else None


def patch_jar(src_jar: Path, dst_jar: Path, s92, s93) -> str:
    """Clamp WindowContainer.computeScreenLayout sourceScreenLayout in services.jar."""
    assert s92.jar_patched(src_jar), "stage92 ContextualSearch patch missing in base jar"
    assert s93.jar_patched93(src_jar), "stage93 ShortTermModel.set patch missing in base jar"

    zin = zipfile.ZipFile(src_jar)
    patched_name = None
    patched_dex = None
    for info in zin.infolist():
        if not (info.filename.startswith("classes") and info.filename.endswith(".dex")):
            continue
        dex = zin.read(info.filename)
        found = find_compute_screen_layout(dex, s92)
        if found is None:
            continue
        coff, unit0, unit1 = found
        assert patched_name is None, "computeScreenLayout found in multiple dexes"
        b = bytearray(dex)
        pair = (unit0, unit1)
        if pair == NEW_INSNS:
            print(f"  already patched in {info.filename}")
        else:
            assert pair == OLD_INSNS, (
                f"unexpected prologue {unit0:#06x} {unit1:#06x} at {coff:#x} - refusing blind patch"
            )
            struct.pack_into("<HH", b, coff + 16, *NEW_INSNS)
            print(
                f"  patched {info.filename}: WindowContainer.computeScreenLayout "
                f"{unit0:#06x} {unit1:#06x} -> const/16 v3, #0x22 (fileoff {coff + 16:#x})"
            )
        patched_dex = s92.refresh_dex(bytes(b))
        assert s92.dex_valid(patched_dex)
        patched_name = info.filename

    assert patched_name is not None, "WindowContainer.computeScreenLayout not found in any dex"
    with zipfile.ZipFile(dst_jar, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = patched_dex if info.filename == patched_name else zin.read(info.filename)
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.internal_attr = info.internal_attr
            zi.create_system = info.create_system
            zout.writestr(zi, data)
    zin.close()
    assert s92.jar_patched(dst_jar), "stage92 patch lost after rebuild"
    assert s93.jar_patched93(dst_jar), "stage93 patch lost after rebuild"
    return patched_name


def jar_patched98(jar: Path, s92) -> bool:
    """Verify WindowContainer.computeScreenLayout carries the stage98 clamp."""
    with zipfile.ZipFile(jar) as z:
        for info in z.infolist():
            if not (info.filename.startswith("classes") and info.filename.endswith(".dex")):
                continue
            found = find_compute_screen_layout(z.read(info.filename), s92)
            if found is not None:
                _coff, unit0, unit1 = found
                return (unit0, unit1) == NEW_INSNS
    raise SystemExit("WindowContainer.computeScreenLayout not found in jar")


def patch_runtime_files() -> None:
    """Update STATE_DIR in gt2pro_runtime.sh copies to /data/local/tmp/gt2pro_tweaks."""
    for path in RUNTIME_TARGETS:
        if not path.is_file():
            print(f"  runtime target missing (skipped): {path}")
            continue
        raw = path.read_text(encoding="utf-8")
        if NEW_STATE_DIR in raw and OLD_STATE_DIR not in raw:
            print(f"  runtime STATE_DIR already updated: {path.relative_to(ROM)}")
            continue
        assert OLD_STATE_DIR in raw, f"expected {OLD_STATE_DIR} in {path}"
        updated = raw.replace(OLD_STATE_DIR, NEW_STATE_DIR)
        assert OLD_STATE_DIR not in updated
        with path.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(updated)
        print(f"  updated STATE_DIR -> /data/local/tmp/gt2pro_tweaks: {path.relative_to(ROM)}")


def patch_screenzoom_props() -> None:
    """Set 480 dp equivalent as the smallest native Display Size step in my_product/build.prop."""
    assert MY_PRODUCT_PROP.is_file(), f"missing {MY_PRODUCT_PROP}"
    raw = MY_PRODUCT_PROP.read_text(encoding="utf-8")
    lines = raw.splitlines()
    found_keys: set[str] = set()
    changed = 0
    new_lines: list[str] = []
    for ln in lines:
        if "=" in ln and not ln.lstrip().startswith("#"):
            k, v = ln.split("=", 1)
            if k in SCREENZOOM_UPDATES:
                target_v = SCREENZOOM_UPDATES[k]
                found_keys.add(k)
                if v != target_v:
                    ln = f"{k}={target_v}"
                    changed += 1
        new_lines.append(ln)
    assert found_keys == set(SCREENZOOM_UPDATES), (
        f"missing screenzoom keys in {MY_PRODUCT_PROP}: {set(SCREENZOOM_UPDATES) - found_keys}"
    )
    if changed:
        with MY_PRODUCT_PROP.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(new_lines) + "\n")
        print(f"  updated {changed} screenzoom props in {MY_PRODUCT_PROP.relative_to(ROM)}")
    else:
        print(f"  screenzoom props already updated in {MY_PRODUCT_PROP.relative_to(ROM)}")


def build() -> None:
    s31 = load_mod("stage31", "stage31_system_patch.py")
    s92 = load_mod("stage92", "stage92_contextualsearch.py")
    s93 = load_mod("stage93", "stage93_abc_shortterm.py")

    src_img = BACKUP_IMG if BACKUP_IMG.is_file() else BASE_IMG
    assert src_img.is_file(), f"missing base system image {src_img}"

    with tempfile.TemporaryDirectory(prefix="stage98_", dir=str(TMP)) as td_s:
        td = Path(td_s)
        jar0 = td / "services.jar"
        meta0 = td / "services.jar.fsv_meta"
        s31.extract_one(src_img, "system/framework/services.jar", jar0)
        s31.extract_one(src_img, "system/framework/services.jar.fsv_meta", meta0)
        orig_jar = jar0.read_bytes()
        assert s31.build_meta(orig_jar) == meta0.read_bytes(), (
            "fs-verity oracle mismatch on base services.jar - aborting"
        )
        print("oracle OK: regenerated meta == shipped meta for base services.jar")
        assert not jar_patched98(jar0, s92) or src_img == BACKUP_IMG, (
            "base image already stage98-patched but no pre98 backup - aborting"
        )

        jar1 = td / "services.patched.jar"
        patch_jar(jar0, jar1, s92, s93)
        meta1 = s31.build_meta(jar1.read_bytes())

        tree = td / "tree"
        tree.mkdir()
        s31.run([str(s31.EXTRACT), "-i", str(src_img), "-x", "-o", str(tree)])
        if (tree / "system" / "system" / "framework").is_dir():
            src_root = tree / "system"
        else:
            src_root = tree
        fw = (
            src_root / "framework"
            if (src_root / "framework").is_dir()
            else src_root / "system" / "framework"
        )
        assert (fw / "services.jar").is_file(), f"services.jar not found under {fw}"
        shutil.copyfile(jar1, fw / "services.jar")
        (fw / "services.jar.fsv_meta").write_bytes(meta1)
        oat_dir = fw / "oat/arm64"
        removed = []
        if oat_dir.is_dir():
            for f in sorted(oat_dir.glob("services.*")):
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
        oat_paths = {p for p in base_paths if "/framework/oat/arm64/services." in p}
        assert new_paths == base_paths - oat_paths, (
            f"path mismatch: missing={sorted(base_paths - oat_paths - new_paths)[:5]} "
            f"extra={sorted(new_paths - base_paths)[:5]}"
        )
        print(f"path set OK: {len(new_paths)} entries (base {len(base_paths)} - oat {len(oat_paths)})")

        if not BACKUP_IMG.is_file():
            shutil.copyfile(BASE_IMG, BACKUP_IMG)
            print(f"backed up stage93 system image: {BACKUP_IMG}")
        shutil.copyfile(tmp_img, BASE_IMG)
    print(f"patched system: {BASE_IMG} ({BASE_IMG.stat().st_size:,} B)")

    patch_runtime_files()
    patch_screenzoom_props()


def check() -> None:
    s31 = load_mod("stage31", "stage31_system_patch.py")
    s92 = load_mod("stage92", "stage92_contextualsearch.py")
    s93 = load_mod("stage93", "stage93_abc_shortterm.py")

    with tempfile.TemporaryDirectory(dir=str(TMP)) as td_s:
        td = Path(td_s)
        jar_p = td / "s.jar"
        meta_p = td / "s.meta"
        s31.extract_one(BASE_IMG, "system/framework/services.jar", jar_p)
        s31.extract_one(BASE_IMG, "system/framework/services.jar.fsv_meta", meta_p)
        assert jar_patched98(jar_p, s92), "computeScreenLayout clamp missing"
        assert s92.jar_patched(jar_p), "stage92 ContextualSearch patch lost"
        assert s93.jar_patched93(jar_p), "stage93 ShortTermModel.set patch lost"
        with zipfile.ZipFile(jar_p) as z:
            for info in z.infolist():
                if info.filename.startswith("classes") and info.filename.endswith(".dex"):
                    assert s92.dex_valid(z.read(info.filename)), f"invalid dex {info.filename}"
        jar_bytes = jar_p.read_bytes()
        root, _tree = s31.merkle_tree(jar_bytes)
        meta = meta_p.read_bytes()
        assert meta[20:52] == root, "meta root mismatch"
        assert struct.unpack_from("<Q", meta, 12)[0] == len(jar_bytes), "meta size mismatch"

    for path in RUNTIME_TARGETS:
        if path.is_file():
            txt = path.read_text(encoding="utf-8")
            assert NEW_STATE_DIR in txt and OLD_STATE_DIR not in txt, (
                f"runtime STATE_DIR not fixed in {path}"
            )

    prop_lines = MY_PRODUCT_PROP.read_text(encoding="utf-8").splitlines()
    for k, v in SCREENZOOM_UPDATES.items():
        assert f"{k}={v}" in prop_lines, f"missing {k}={v} in {MY_PRODUCT_PROP}"

    print(
        "check OK: computeScreenLayout clamped (0x22), stage92+93 intact, "
        "dex+verity valid, runtime STATE_DIR fixed, screenzoom 480dp native"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage98_phone_screenlayout_and_dpi ==")
    if args.check:
        check()
        return
    build()
    check()
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["98_phone_screenlayout_and_dpi"] = (
        "done (services.jar classes4 WindowContainer.computeScreenLayout "
        "clamped sourceScreenLayout -> const/16 v3, #0x22 [NORMAL|LONG_YES] "
        "eliminating LARGE/XLARGE narrow DialogWhenLarge/PhotoPicker windows "
        "system-wide at 480dp+; dex SHA1/Adler refreshed; fs-verity meta "
        "regenerated+oracle-verified; system.erofs repacked -> v2/50_patches/"
        "system.img; gt2pro_runtime.sh STATE_DIR -> /data/local/tmp/gt2pro_tweaks; "
        "my_product screenzoom smallest step tuned to 360 FHD / 480 QHD; "
        "backup system.img.pre98)"
    )
    state_path.write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
