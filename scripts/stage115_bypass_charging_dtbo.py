#!/usr/bin/env python3
"""Stage 115 — Permanent Bypass Charging (PLC) DTBO enablement for GT2 Pro (216AC).

Root cause (investigated in oplus_chg.ko + GT2 Pro dtbo.img):
  * `oplus_chg.ko` (`oplus_chg_parse_charger_dt`) checks
    `of_find_property(np, "oplus,plc_support", NULL)` into `chip->plc_support`.
  * `/fragment@42/__overlay__` (the `oplus_chg` node) in GT2 stock and stage60
    `dtbo.img` lacks `oplus,plc_support`, forcing `chip->plc_support == 0`:
    `/sys/class/oplus_chg/common/plc` always returns `status=0` and rejects
    `switch=1|callname=...` writes with `-EINVAL`.
  * Adding the empty boolean property `oplus,plc_support;` to
    `/fragment@42/__overlay__` enables PLC state machine support (`status=1/2/3/4`)
    while preserving all stage60 warm-zone current limits and AVB hash footer.

Usage:
    python3 v2/scripts/stage115_bypass_charging_dtbo.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
PATCHED_DTBO = ROM / "v2/50_patches/dtbo.img"
BACKUP_DTBO = ROM / "v2/50_patches/dtbo.img.pre115"
AVBTOOL = ROM / "tools/bin/avbtool.py"
WORK = ROM / "work"

sys.path.insert(0, str(WORK))
import fix_powerbank_charging_speed as fx  # noqa: E402

TARGET_NODE = "/fragment@42/__overlay__"
TARGET_PROPS = ("oplus,plc_support", "qcom,smart_chg_soh_support")
TARGET_PROP = TARGET_PROPS[0]

DT_TABLE_HEADER_FMT = ">8I"
DT_ENTRY_FMT = ">4I"
FDT_HEADER_FMT = ">10I"


def align4(val: int) -> int:
    return (val + 3) & ~3


def parse_dtbo_table(blob: bytes) -> tuple[tuple[int, ...], list[tuple[int, int, int, int, bytes]]]:
    assert len(blob) >= 32, f"DTBO blob too small: {len(blob)}"
    hdr = struct.unpack_from(DT_TABLE_HEADER_FMT, blob, 0)
    magic, total_size, header_size, dt_entry_size, dt_entry_count, dt_entries_offset, page_size, _ver = hdr
    assert magic == fx.DT_TABLE_MAGIC, f"Bad dt_table magic: {magic:#x}"
    assert header_size == 32, f"Unexpected header_size: {header_size}"
    assert dt_entry_size >= 16, f"Unexpected dt_entry_size: {dt_entry_size}"
    assert dt_entry_count >= 1, f"Expected >=1 DTBO entry, got {dt_entry_count}"
    assert dt_entries_offset == 32, f"Unexpected dt_entries_offset: {dt_entries_offset}"
    assert page_size == 4096, f"Unexpected page_size: {page_size}"
    assert len(blob) >= total_size, f"Truncated DTBO blob: {len(blob)} < {total_size}"

    entries: list[tuple[int, int, int, int, bytes]] = []
    for i in range(dt_entry_count):
        off = dt_entries_offset + i * dt_entry_size
        dt_sz, dt_off, dt_id, dt_rev = struct.unpack_from(DT_ENTRY_FMT, blob, off)
        extra = blob[off + 16 : off + dt_entry_size]
        assert dt_off + dt_sz <= total_size, f"Entry {i} out of bounds: {dt_off}+{dt_sz} > {total_size}"
        entries.append((dt_sz, dt_off, dt_id, dt_rev, extra))
    return hdr, entries


def parse_full_fdt_tree(fdt: bytes) -> tuple[dict[str, dict[str, bytes]], dict[str, int]]:
    """Validate entire FDT structure strictly and return ({node_path: {prop: raw_val}}, info)."""
    hdr = struct.unpack_from(FDT_HEADER_FMT, fdt, 0)
    (
        magic,
        totalsize,
        off_struct,
        off_strings,
        off_rsvmap,
        version,
        last_comp_version,
        _boot_cpuid,
        size_strings,
        size_struct,
    ) = hdr
    assert magic == fx.FDT_MAGIC, f"Bad FDT magic: {magic:#x}"
    assert totalsize == len(fdt), f"FDT totalsize mismatch: {totalsize} != {len(fdt)}"
    assert version >= 17 and last_comp_version <= 17, f"Unsupported FDT version {version}/{last_comp_version}"
    assert off_rsvmap >= 40 and off_struct % 4 == 0 and off_strings % 4 == 0
    assert size_struct % 4 == 0
    assert off_struct + size_struct <= off_strings, "FDT struct overlaps strings"
    assert off_strings + size_strings <= totalsize, "FDT strings exceed totalsize"

    pos = off_struct
    end = off_struct + size_struct
    stack: list[str] = []
    saw_child_stack: list[bool] = []
    tree: dict[str, dict[str, bytes]] = {}
    insert_pos: int | None = None
    saw_end = False

    while pos < end:
        (tok,) = struct.unpack_from(">I", fdt, pos)
        pos += 4
        if tok == fx.FDT_BEGIN_NODE:
            if saw_child_stack:
                saw_child_stack[-1] = True
            nul = fdt.index(b"\x00", pos)
            name = fdt[pos:nul].decode("ascii", "strict")
            pos = align4(nul + 1)
            stack.append(name)
            saw_child_stack.append(False)
            cur_path = "/" + "/".join(p for p in stack if p)
            tree.setdefault(cur_path, {})
            if cur_path == TARGET_NODE:
                insert_pos = pos
        elif tok == fx.FDT_END_NODE:
            assert stack, "Unbalanced FDT_END_NODE"
            stack.pop()
            saw_child_stack.pop()
        elif tok == fx.FDT_PROP:
            assert stack, "FDT_PROP outside node"
            assert not saw_child_stack[-1], (
                f"FDT spec violation: property after child node in /{'/'.join(p for p in stack if p)}"
            )
            plen, nameoff = struct.unpack_from(">II", fdt, pos)
            pos += 8
            assert nameoff < size_strings, f"FDT string offset out of bounds: {nameoff} >= {size_strings}"
            snul = fdt.index(b"\x00", off_strings + nameoff, off_strings + size_strings)
            pname = fdt[off_strings + nameoff : snul].decode("ascii", "strict")
            val = fdt[pos : pos + plen]
            pos = align4(pos + plen)
            cur_path = "/" + "/".join(p for p in stack if p)
            assert pname not in tree[cur_path], f"Duplicate property {pname} in {cur_path}"
            tree[cur_path][pname] = val
            if cur_path == TARGET_NODE:
                insert_pos = pos
        elif tok == fx.FDT_NOP:
            continue
        elif tok == fx.FDT_END:
            assert not stack, f"FDT_END reached with unclosed nodes: {stack}"
            assert pos == end, f"FDT_END at {pos:#x} != end {end:#x}"
            saw_end = True
            break
        else:
            raise AssertionError(f"Unknown FDT token {tok:#x} at {pos - 4:#x}")

    assert saw_end, "Missing FDT_END token"
    info = {
        "totalsize": totalsize,
        "off_struct": off_struct,
        "off_strings": off_strings,
        "size_strings": size_strings,
        "size_struct": size_struct,
        "insert_pos": insert_pos if insert_pos is not None else -1,
    }
    return tree, info


def inject_empty_fdt_prop(fdt: bytes, target_path: str, prop_name: str) -> bytes:
    """Insert an empty boolean FDT_PROP into target_path while preserving all other data."""
    tree, info = parse_full_fdt_tree(fdt)
    assert target_path in tree, f"Target node {target_path} not found in FDT"
    assert prop_name not in tree[target_path], f"{prop_name} already present in {target_path}"
    insert_pos = info["insert_pos"]
    assert insert_pos > 0, f"Invalid insert offset for {target_path}"

    hdr = list(struct.unpack_from(FDT_HEADER_FMT, fdt, 0))
    off_struct = hdr[2]
    off_strings = hdr[3]
    size_strings = hdr[8]
    size_struct = hdr[9]

    name_bytes = prop_name.encode("ascii") + b"\x00"
    nameoff = size_strings
    prop_rec = struct.pack(">III", fx.FDT_PROP, 0, nameoff)  # 12 bytes, 4-byte aligned

    struct_end = off_struct + size_struct
    strings_end = off_strings + size_strings
    assert struct_end == off_strings, f"Unexpected gap between struct ({struct_end}) and strings ({off_strings})"

    new_fdt = bytearray()
    new_fdt.extend(fdt[:insert_pos])
    new_fdt.extend(prop_rec)
    new_fdt.extend(fdt[insert_pos:struct_end])
    new_fdt.extend(fdt[off_strings:strings_end])
    new_fdt.extend(name_bytes)
    new_fdt.extend(fdt[strings_end:])

    hdr[1] += len(prop_rec) + len(name_bytes)  # totalsize
    hdr[3] += len(prop_rec)                    # off_dt_strings
    hdr[8] += len(name_bytes)                  # size_dt_strings
    hdr[9] += len(prop_rec)                    # size_dt_struct
    struct.pack_into(FDT_HEADER_FMT, new_fdt, 0, *hdr)

    result = bytes(new_fdt)
    assert len(result) == hdr[1]
    new_tree, _ = parse_full_fdt_tree(result)
    assert set(new_tree.keys()) == set(tree.keys()), "FDT node set changed unexpectedly"
    for path in tree:
        if path == target_path:
            expected = dict(tree[path])
            expected[prop_name] = b""
            assert new_tree[path] == expected, f"Unexpected property diff in {path}"
        else:
            assert new_tree[path] == tree[path], f"Non-target node {path} modified"
    return result


def rebuild_dtbo_payload(blob: bytes, entry_idx: int, new_fdt: bytes) -> bytes:
    hdr, entries = parse_dtbo_table(blob)
    _magic, total_size, header_size, dt_entry_size, dt_entry_count, dt_entries_offset, page_size, ver = hdr
    old_sz, old_off, _id, _rev, _extra = entries[entry_idx]
    delta = len(new_fdt) - old_sz
    new_total_size = total_size + delta

    out = bytearray(blob[:dt_entries_offset])
    # Update dt_table_header total_size
    struct.pack_into(
        DT_TABLE_HEADER_FMT,
        out,
        0,
        fx.DT_TABLE_MAGIC,
        new_total_size,
        header_size,
        dt_entry_size,
        dt_entry_count,
        dt_entries_offset,
        page_size,
        ver,
    )

    # Write updated entry table
    for i, (sz, off, dt_id, dt_rev, extra) in enumerate(entries):
        new_sz = len(new_fdt) if i == entry_idx else sz
        new_off = off + delta if off > old_off else off
        out.extend(struct.pack(DT_ENTRY_FMT, new_sz, new_off, dt_id, dt_rev))
        out.extend(extra)

    # Pad up to first entry if any header padding exists
    first_off = min(e[1] for e in entries)
    if len(out) < first_off:
        out.extend(blob[len(out):first_off])

    # Emit entry payloads in offset order, preserving every untouched entry byte-for-byte
    for i, (sz, off, _id, _rev, _extra) in sorted(enumerate(entries), key=lambda kv: kv[1][1]):
        target_off = off + delta if off > old_off else off
        assert len(out) == target_off, f"Offset mismatch for entry {i}: {len(out)} != {target_off}"
        out.extend(new_fdt if i == entry_idx else blob[off : off + sz])

    if total_size > len(blob[:total_size]):
        raise AssertionError("Unexpected DTBO size")
    assert len(out) == new_total_size, f"Rebuilt DTBO size mismatch: {len(out)} != {new_total_size}"
    return bytes(out)


def verify_plc_dtbo(img_path: Path) -> tuple[dict[str, int], dict[str, int], int]:
    assert img_path.is_file(), f"Missing DTBO image: {img_path}"
    file_size = os.path.getsize(img_path)
    assert file_size <= fx.DTBO_PARTITION_SIZE, f"DTBO exceeds 24 MiB: {file_size}"

    _info_out, updated_vals, threshold_vals = fx.verify_dtbo_image(img_path)
    raw = img_path.read_bytes()
    hdr, entries = parse_dtbo_table(raw)
    total_size = hdr[1]
    dt_sz, dt_off, _id, _rev, _extra = entries[0]
    fdt = raw[dt_off : dt_off + dt_sz]
    tree, _ = parse_full_fdt_tree(fdt)
    assert TARGET_NODE in tree, f"Missing {TARGET_NODE}"
    for prop_name in TARGET_PROPS:
        assert prop_name in tree[TARGET_NODE], f"Missing {prop_name} in {TARGET_NODE}"
        assert tree[TARGET_NODE][prop_name] == b"", (
            f"{prop_name} must be empty boolean, got {tree[TARGET_NODE][prop_name]!r}"
        )
    return updated_vals, threshold_vals, total_size


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    print("== stage115_bypass_charging_dtbo ==")
    print(f"target: {PATCHED_DTBO}  check={args.check}")

    if args.check:
        try:
            updated_vals, threshold_vals, total_size = verify_plc_dtbo(PATCHED_DTBO)
        except Exception as exc:
            raise SystemExit(f"check failed: {exc}") from exc
        print(
            f"  [OK] {TARGET_PROPS} present (empty boolean) in {TARGET_NODE}; "
            f"dtbo total_size={total_size}; stage60={updated_vals}; "
            f"thresholds={threshold_vals}; AVB verified"
        )
        print("check mode: all assertions passed")
        return

    assert PATCHED_DTBO.is_file(), f"Missing {PATCHED_DTBO}; run stage60_charging.py first"

    # Already patched?
    try:
        updated_vals, threshold_vals, total_size = verify_plc_dtbo(PATCHED_DTBO)
        print(
            f"  dtbo: already patched with {TARGET_PROPS} (total_size={total_size}, "
            f"stage60={updated_vals}, AVB verified)"
        )
        print(" - no changes (already applied)")
        return
    except (AssertionError, subprocess.CalledProcessError, OSError, struct.error):
        pass

    # Verify stage60 baseline before modifying
    _info, _upd, _thr = fx.verify_dtbo_image(PATCHED_DTBO)

    if not BACKUP_DTBO.exists():
        shutil.copyfile(PATCHED_DTBO, BACKUP_DTBO)
        os.chmod(BACKUP_DTBO, 0o644)
        print(f"  backup created: {BACKUP_DTBO.relative_to(ROM)}")

    raw = PATCHED_DTBO.read_bytes()
    hdr, entries = parse_dtbo_table(raw)
    dt_sz, dt_off, _id, _rev, _extra = entries[0]
    old_payload = raw[: hdr[1]]
    cur_fdt = old_payload[dt_off : dt_off + dt_sz]
    cur_tree, _ = parse_full_fdt_tree(cur_fdt)
    injected: list[str] = []
    for prop_name in TARGET_PROPS:
        if prop_name not in cur_tree[TARGET_NODE]:
            cur_fdt = inject_empty_fdt_prop(cur_fdt, TARGET_NODE, prop_name)
            injected.append(prop_name)
    new_payload = rebuild_dtbo_payload(old_payload, 0, cur_fdt)

    with tempfile.TemporaryDirectory(prefix="stage115_dtbo_") as td:
        staged = Path(td) / "dtbo.img"
        staged.write_bytes(new_payload)
        subprocess.run(
            [
                "python3",
                str(AVBTOOL),
                "add_hash_footer",
                "--image",
                str(staged),
                "--partition_name",
                "dtbo",
                "--partition_size",
                str(fx.DTBO_PARTITION_SIZE),
                "--hash_algorithm",
                "sha256",
                "--prop",
                fx.DTBO_FINGERPRINT_PROP,
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        updated_vals, threshold_vals, total_size = verify_plc_dtbo(staged)
        shutil.copyfile(staged, PATCHED_DTBO)

    os.chmod(PATCHED_DTBO, 0o644)
    sha = hashlib.sha256(PATCHED_DTBO.read_bytes()).hexdigest()
    print(
        f" - injected {injected} into {TARGET_NODE} -> {PATCHED_DTBO.relative_to(ROM)} "
        f"(total_size {hdr[1]} -> {total_size}, sha256 {sha[:12]})"
    )
    print(f" - stage60 warm-zone values preserved: {updated_vals}")
    print(f" - unchanged thresholds preserved: {threshold_vals}")


if __name__ == "__main__":
    main()
