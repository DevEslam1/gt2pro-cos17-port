#!/usr/bin/env python3
"""Mini / Dirty-Flash Patch ZIP Builder & Donor Diff / Changelog Generator."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROM_ROOT = Path("/run/media/eslam/linux/rom")
INSTALLER_DIR = ROM_ROOT / "work/out"
DEFAULT_OUT_IMAGES = Path("/run/media/eslam/Data/port_builder_work/out_images")
FALLBACK_OUT_IMAGES = Path("/run/media/eslam/Data/op16_1702_port/out_images")
DEFAULT_MINI_ZIP = Path("/run/media/eslam/Data/GT2Pro_Mini_Patch.zip")

PHYSICAL_SET = {"boot", "dtbo", "vendor_boot", "recovery", "vbmeta", "vbmeta_system", "vbmeta_vendor"}
LOGICAL_SET = {
    "system", "system_ext", "product", "my_product", "my_stock",
    "my_region", "my_manifest", "my_carrier", "odm", "vendor", "vendor_dlkm",
}

MINI_UPDATE_BINARY = r"""#!/sbin/sh
## GT 2 Pro ColorOS 17 — Mini / Dirty-Flash Patch Installer
## Updates ONLY the included partitions (physical via dd, logical via OrangeFox lptools)

export OUTFD=$2
export ZIPFILE="$3"

bin=/tmp/mini_bin
rm -rf "$bin"
mkdir -p "$bin"
unzip -o "$ZIPFILE" "bin/android/*" -d /tmp >/dev/null 2>&1
[ -d /tmp/bin/android ] && cp -af /tmp/bin/android/* "$bin/"
chmod -R 0755 "$bin"
export PATH="$bin:/sbin:/system/bin:/vendor/bin:$PATH"

ui_print() {
  while [ "$1" ]; do
    echo -e "ui_print $1\nui_print" >> /proc/self/fd/$OUTFD
    shift
  done
}

abort() {
  ui_print " "
  ui_print "ERROR: $1"
  rm -rf "$tmpdir"
  exit 1
}

resolve_bdev() {
  local name="$1"
  for base in /dev/block/bootdevice/by-name /dev/block/by-name /dev/block/platform/soc/1d84000.ufshc/by-name; do
    if [ -e "$base/$name" ]; then
      readlink -f "$base/$name" 2>/dev/null || echo "$base/$name"
      return 0
    fi
  done
  return 1
}

tmpdir=/data/local/tmp/mini_patch
rm -rf "$tmpdir"
mkdir -p "$tmpdir"

ui_print "=========================================="
ui_print " GT 2 Pro ColorOS 17 — Mini Patch Flasher"
ui_print " Partitions: __PARTS_LIST__"
ui_print "=========================================="

ZIP_LIST=$(unzip -l "$ZIPFILE" 2>/dev/null) || abort "Failed reading archive"
SLOT=$(getprop ro.boot.slot_suffix)
[ -z "$SLOT" ] && SLOT="_a"
ui_print "Active slot: $SLOT"

# 1. Flash any included physical partitions (both _a and _b)
for name in boot dtbo vendor_boot recovery vbmeta vbmeta_system vbmeta_vendor; do
  case "$ZIP_LIST" in
    *"images/${name}.img.zst"*)
      ui_print "[PHYSICAL] Extracting & flashing ${name}.img..."
      unzip -o "$ZIPFILE" "images/${name}.img.zst" -d "$tmpdir" >/dev/null || abort "Extract failed: ${name}"
      zstd -d -f "$tmpdir/images/${name}.img.zst" -o "$tmpdir/${name}.img" >/dev/null 2>&1 || abort "Decompress failed: ${name}"
      rm -f "$tmpdir/images/${name}.img.zst"
      for s in a b; do
        target=$(resolve_bdev "${name}_${s}") || abort "Missing block device ${name}_${s}"
        blockdev --setrw "$target" 2>/dev/null || true
        dd if="$tmpdir/${name}.img" of="$target" bs=4194304 conv=fsync 2>/dev/null || abort "dd failed: ${name}_${s}"
      done
      rm -f "$tmpdir/${name}.img"
      ;;
  esac
done

# 2. Flash any included logical partitions in super via lptools
LPTOOLS=$(command -v lptools || command -v lptools_static || echo "")
for name in system system_ext product my_product my_stock my_region my_manifest my_carrier odm vendor vendor_dlkm; do
  case "$ZIP_LIST" in
    *"images/${name}.img.zst"*)
      [ -n "$LPTOOLS" ] || abort "lptools not found in recovery (use OrangeFox R12.1 or fastbootd)"
      ui_print "[LOGICAL] Extracting ${name}.img..."
      unzip -o "$ZIPFILE" "images/${name}.img.zst" -d "$tmpdir" >/dev/null || abort "Extract failed: ${name}"
      zstd -d -f "$tmpdir/images/${name}.img.zst" -o "$tmpdir/${name}.img" >/dev/null 2>&1 || abort "Decompress failed: ${name}"
      rm -f "$tmpdir/images/${name}.img.zst"
      img_sz=$(wc -c < "$tmpdir/${name}.img" | tr -d ' ')
      part_slot="${name}${SLOT}"
      ui_print "[LOGICAL] Resizing & flashing ${part_slot} (${img_sz} B)..."
      "$LPTOOLS" unmap "$part_slot" >/dev/null 2>&1 || true
      "$LPTOOLS" resize "$part_slot" "$img_sz" >/dev/null 2>&1 || abort "lptools resize failed for ${part_slot} (try full ZIP)"
      "$LPTOOLS" map "$part_slot" >/dev/null 2>&1 || abort "lptools map failed for ${part_slot}"
      dev="/dev/block/mapper/${part_slot}"
      [ -e "$dev" ] || abort "Mapped device missing: $dev"
      blockdev --setrw "$dev" 2>/dev/null || true
      dd if="$tmpdir/${name}.img" of="$dev" bs=4194304 conv=fsync 2>/dev/null || abort "dd failed on $dev"
      rm -f "$tmpdir/${name}.img"
      ;;
  esac
done

rm -rf "$tmpdir" /data/system/package_cache/*
sync
ui_print "=========================================="
ui_print " Mini Patch installed successfully!"
ui_print "=========================================="
"""


def _md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_mini_patch_zip(
    partitions: list[str],
    images_dir: str | None = None,
    output_zip: str | None = None,
) -> dict[str, Any]:
    """Assemble a compact Mini/Dirty-Flash ZIP containing only the selected partitions."""
    if not partitions:
        return {"ok": False, "error": "اختر بارتشن واحد على الأقل لبناء Mini Patch ZIP"}

    img_root = Path(images_dir) if images_dir else DEFAULT_OUT_IMAGES
    if not img_root.is_dir():
        img_root = FALLBACK_OUT_IMAGES
    out_path = Path(output_zip) if output_zip else DEFAULT_MINI_ZIP
    zstd_bin = shutil.which("zstd")
    if not zstd_bin:
        return {"ok": False, "error": "zstd not installed"}

    valid_parts: list[tuple[str, Path]] = []
    for p in partitions:
        if p not in PHYSICAL_SET and p not in LOGICAL_SET:
            return {"ok": False, "error": f"Unsupported partition: {p}"}
        cand = img_root / f"{p}.img"
        if not cand.is_file():
            # Fallback to v2/40_out/images for physical/hardware images
            alt = ROM_ROOT / "v2/40_out/images" / f"{p}.img"
            if alt.is_file():
                cand = alt
            else:
                return {"ok": False, "error": f"Image not found: {p}.img in {img_root}"}
        valid_parts.append((p, cand))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = out_path.with_suffix(".zip.tmp")
    if tmp_zip.exists():
        tmp_zip.unlink()

    threads = max(1, os.cpu_count() or 8)
    md5_lines: list[str] = []
    with tempfile.TemporaryDirectory(prefix="mini_zst_") as td:
        td_p = Path(td)
        with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9, allowZip64=True) as zf:
            ub = MINI_UPDATE_BINARY.replace("__PARTS_LIST__", ", ".join(p for p, _ in valid_parts))
            zf.writestr("META-INF/com/google/android/update-binary", ub)
            zf.writestr("META-INF/com/google/android/updater-script", "#FLASHAFTERUPDATEV2\n")
            if (INSTALLER_DIR / "bin/android/zstd").is_file():
                zf.write(INSTALLER_DIR / "bin/android/zstd", "bin/android/zstd")
            for part, src_img in valid_parts:
                zst_p = td_p / f"{part}.img.zst"
                subprocess.run(
                    [zstd_bin, f"-T{threads}", "-19", "-q", "-f", str(src_img), "-o", str(zst_p)],
                    check=True,
                )
                md5_lines.append(f"{_md5_file(zst_p)}  images/{part}.img.zst\n")
                zf.write(zst_p, f"images/{part}.img.zst", compress_type=zipfile.ZIP_STORED)
                zst_p.unlink()
            zf.writestr("MD5SUMS", "".join(md5_lines))

    os.replace(tmp_zip, out_path)
    with zipfile.ZipFile(out_path) as zcheck:
        if zcheck.testzip() is not None:
            return {"ok": False, "error": "Mini ZIP failed integrity check"}

    sz = out_path.stat().st_size
    return {
        "ok": True,
        "output_zip": str(out_path),
        "size_bytes": sz,
        "size_mb": round(sz / (1024 * 1024), 1),
        "partitions": [p for p, _ in valid_parts],
    }


def _scan_apks(tree: Path) -> set[str]:
    apks: set[str] = set()
    for part in ("system_ext", "product", "my_product", "my_stock"):
        for sub in ("app", "priv-app", "del-app"):
            d = tree / part / sub
            if d.is_dir():
                for child in d.iterdir():
                    if child.is_dir():
                        apks.add(f"{part}/{sub}/{child.name}")
    return apks


def _read_props(prop_file: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not prop_file.is_file():
        return out
    for ln in prop_file.read_text(encoding="utf-8", errors="replace").splitlines():
        s = ln.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def generate_donor_diff(
    new_tree_path: str | None = None,
    base_tree_path: str | None = None,
) -> dict[str, Any]:
    """Compare current port tree against baseline v2/30_tree and generate a Markdown changelog."""
    new_t = Path(new_tree_path) if new_tree_path else Path("/run/media/eslam/Data/port_builder_work/tree")
    if not new_t.is_dir():
        new_t = Path("/run/media/eslam/Data/op16_1702_port/tree")
    base_t = Path(base_tree_path) if base_tree_path else (ROM_ROOT / "v2/30_tree")
    if not new_t.is_dir() or not base_t.is_dir():
        return {"ok": False, "error": f"Trees not available for diff (new={new_t.is_dir()}, base={base_t.is_dir()})"}

    new_apks = _scan_apks(new_t)
    base_apks = _scan_apks(base_t)
    added_apks = sorted(new_apks - base_apks)
    removed_apks = sorted(base_apks - new_apks)

    new_props = _read_props(new_t / "my_product/build.prop")
    base_props = _read_props(base_t / "my_product/build.prop")
    added_props = {k: new_props[k] for k in sorted(set(new_props) - set(base_props))}
    changed_props = {
        k: {"old": base_props[k], "new": new_props[k]}
        for k in sorted(set(new_props) & set(base_props))
        if base_props[k] != new_props[k]
    }
    suspicious_props = [
        f"{k}={v}" for k, v in added_props.items()
        if any(tok in k.lower() or tok in v.lower() for tok in ("bap", "le_audio", "25825", "oneplus", "9000"))
    ]

    man_props = _read_props(new_t / "my_manifest/build.prop")
    ota_ver = man_props.get("ro.build.display.ota") or new_props.get("ro.build.display.id") or "Unknown"

    md_lines = [
        f"# Donor Diff & Changelog — `{ota_ver}`",
        f"- Generated: `{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}`",
        f"- New tree: `{new_t}`",
        f"- Baseline: `{base_t}`",
        "",
        f"## Apps Summary (+{len(added_apks)} added / -{len(removed_apks)} removed)",
    ]
    if added_apks:
        md_lines.append("### Added Apps")
        md_lines.extend(f"- `{a}`" for a in added_apks[:40])
    if removed_apks:
        md_lines.append("### Removed Apps")
        md_lines.extend(f"- `{a}`" for a in removed_apks[:40])
    md_lines.append("")
    md_lines.append(f"## my_product/build.prop (+{len(added_props)} added / {len(changed_props)} changed)")
    if suspicious_props:
        md_lines.append("### ⚠️ Suspicious New Props (Review!)")
        md_lines.extend(f"- `{s}`" for s in suspicious_props[:20])
    else:
        md_lines.append("- ✅ No suspicious OP16/LE-Audio/BAP props detected.")

    markdown = "\n".join(md_lines) + "\n"
    report_path = new_t.parent / "DONOR_DIFF_CHANGELOG.md"
    try:
        report_path.write_text(markdown, encoding="utf-8")
    except OSError:
        pass

    return {
        "ok": True,
        "ota_version": ota_ver,
        "added_apps_count": len(added_apks),
        "removed_apps_count": len(removed_apks),
        "added_props_count": len(added_props),
        "changed_props_count": len(changed_props),
        "suspicious_props": suspicious_props,
        "report_path": str(report_path),
        "markdown": markdown,
    }
