#!/usr/bin/env python3
"""Stage 97 — Permanent fix for zero/black brightness on boot and FP wake.

Root cause (proven on live RMX3301 + libsdmcore.so disassembly):
- ApolloService in vendor/lib64/libsdmcore.so parses
  /my_product/vendor/etc/display_apollo_list.xml (isOpen=1, range=8191).
- For levels 5..2848 (panel bl 5..199), the 6 PCC color-transform
  coefficients are < 1.00000. ApolloService::NeedSyncBrightness() sees
  non-1.0 coefficients and returns true, routing backlight updates to
  DisplayBuiltIn::ApplyPendingBacklight() -> ApolloService::Commit() ->
  HWPeripheralDRM::CommitSyncBrightness() instead of the direct sysfs
  HWPeripheralDRM::SetPanelBrightness() path.
- In the COS17 donor SF + GT2 vendor SDM + WildCustom 5.10 stack,
  CommitSyncBrightness never applies backlight, so 100% of brightness
  commits in levels 5..2848 (~0-45% slider, dim-room boots, and
  post-FP wakes) are silently lost and panel brightness stays 0 or 1.

Permanent fix:
1. Keep <isOpen>1</isOpen>, range="8191", and every (level, src_bl, real_bl)
   triplet in my_product/vendor/etc/display_apollo_list.xml identical to
   stock GT2 Pro, and set all 6 trailing PCC coefficients to 1.00000.
   ApolloService::NeedSyncBrightness() then returns false across all 8,192
   levels and BrightnessQueueConsumer() always uses direct sysfs writes.
2. Remove the stage94 bright_watchdog band-aid from
   system_ext/bin/gt2pro_dpi_watch.sh while keeping the shell-writable
   STATE_DIR="/data/local/tmp/gt2pro_tweaks" fix.

Usage:
    python3 v2/scripts/stage97_apollo_direct_bl.py [--check]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
APOLLO_XML = ROM / "v2/30_tree/my_product/vendor/etc/display_apollo_list.xml"
APOLLO_BACKUP = ROM / "v2/50_patches/display_apollo_list.xml.pre97"
WATCH = ROM / "v2/30_tree/system_ext/bin/gt2pro_dpi_watch.sh"
STATE_JSON = ROM / "v2/STATE.json"

S94_MARKER = "# stage94: stuck-black panel watchdog"
S94_END_ANCHORS = ("set_user_density_prop() {", "DPI_TICK=0")
EXPECTED_COEFFS = ("1.00000", "1.00000", "1.00000", "1.00000", "1.00000", "1.00000")
LEVEL_RE = re.compile(r"^(\s*<Level>)([^<]+)(</Level>\r?\n?)$")


def parse_apollo_rows(text: str) -> list[tuple[str, str, str, tuple[str, ...]]]:
    root = ET.fromstring(text)
    is_open = root.findtext("isOpen")
    if is_open is None or is_open.strip() != "1":
        raise ValueError(f"unexpected <isOpen>: {is_open!r}")
    levels_el = root.find("Levels")
    if levels_el is None or levels_el.attrib.get("range") != "8191":
        raise ValueError(f"unexpected <Levels> attrs: {None if levels_el is None else levels_el.attrib}")
    rows: list[tuple[str, str, str, tuple[str, ...]]] = []
    for el in levels_el.findall("Level"):
        parts = [p.strip() for p in (el.text or "").split(",")]
        if len(parts) != 9:
            raise ValueError(f"expected 9 comma fields in <Level>, got {parts!r}")
        rows.append((parts[0], parts[1], parts[2], tuple(parts[3:])))
    if len(rows) != 8192:
        raise ValueError(f"expected 8192 <Level> rows, got {len(rows)}")
    return rows


def rewrite_apollo_xml(text: str) -> tuple[str, int]:
    newline = "\r\n" if "\r\n" in text else "\n"
    out_lines: list[str] = []
    changed = 0
    for line in text.splitlines(keepends=True):
        m = LEVEL_RE.match(line)
        if not m:
            out_lines.append(line)
            continue
        prefix, body, suffix = m.groups()
        # Preserve original comma spacing on the first 3 fields by splitting only at comma 3.
        parts = body.split(",")
        if len(parts) != 9:
            raise ValueError(f"malformed <Level> line: {line!r}")
        head = ",".join(parts[:3])
        tail_coeffs = tuple(p.strip() for p in parts[3:])
        if tail_coeffs != EXPECTED_COEFFS:
            changed += 1
        end_nl = newline if suffix.endswith("\n") else ""
        out_lines.append(f"{prefix}{head},{','.join(EXPECTED_COEFFS)}</Level>{end_nl}")
    return "".join(out_lines), changed


def strip_watchdog(text: str) -> str:
    if S94_MARKER in text:
        start = text.index(S94_MARKER)
        ends = [text.find(a, start) for a in S94_END_ANCHORS]
        ends = [e for e in ends if e > start]
        if not ends:
            raise ValueError("stage94 block end anchor not found in gt2pro_dpi_watch.sh")
        text = text[:start] + text[min(ends):]
    lines = [
        line for line in text.splitlines(keepends=True)
        if line.strip() != "bright_watchdog"
    ]
    return "".join(lines)


def check_state() -> tuple[bool, list[str]]:
    issues: list[str] = []
    if not APOLLO_XML.is_file():
        issues.append(f"missing {APOLLO_XML}")
        return False, issues
    apollo_txt = APOLLO_XML.read_text(encoding="utf-8")
    try:
        rows = parse_apollo_rows(apollo_txt)
    except ValueError as exc:
        issues.append(f"apollo xml invalid: {exc}")
        rows = []

    non_one = sum(1 for _, _, _, c in rows if tuple(f"{float(x):.5f}" for x in c) != EXPECTED_COEFFS)
    if non_one:
        issues.append(f"apollo xml still has {non_one} rows with non-1.00000 coefficients")

    if APOLLO_BACKUP.is_file() and rows:
        bak_rows = parse_apollo_rows(APOLLO_BACKUP.read_text(encoding="utf-8"))
        if [(a, b, c) for a, b, c, _ in rows] != [(a, b, c) for a, b, c, _ in bak_rows]:
            issues.append("apollo (level, src_bl, real_bl) triplets differ from backup")

    if not WATCH.is_file():
        issues.append(f"missing {WATCH}")
    else:
        wtxt = WATCH.read_text(encoding="utf-8")
        if "bright_watchdog" in wtxt or S94_MARKER in wtxt or "bw_heal" in wtxt:
            issues.append("gt2pro_dpi_watch.sh still contains stage94 watchdog code")
        if 'STATE_DIR="/data/local/tmp/gt2pro_tweaks"' not in wtxt:
            issues.append("gt2pro_dpi_watch.sh lost STATE_DIR=/data/local/tmp/gt2pro_tweaks")
        res = subprocess.run(["bash", "-n", str(WATCH)], capture_output=True, text=True)
        if res.returncode != 0:
            issues.append(f"gt2pro_dpi_watch.sh bash -n failed: {res.stderr.strip()}")

    return not issues, issues


def update_state_json() -> None:
    state = json.loads(STATE_JSON.read_text(encoding="utf-8"))
    state["stages"]["94_bright_watchdog"] = (
        "superseded by stage97 (DPI STATE_DIR -> /data/local/tmp/gt2pro_tweaks kept in "
        "gt2pro_dpi_watch.sh; bright_watchdog band-aid removed because stage97 fixes the "
        "ApolloService NeedSyncBrightness/CommitSyncBrightness root cause)"
    )
    state["stages"]["97_apollo_direct_bl"] = (
        "done (display_apollo_list.xml PCC coefficients 5..2848 set to 1.00000 while keeping "
        "isOpen=1, range=8191, and stock GT2 level/src_bl/real_bl LUT intact; "
        "ApolloService::NeedSyncBrightness returns false for all 8192 levels so "
        "BrightnessQueueConsumer always uses direct HWPeripheralDRM::SetPanelBrightness; "
        "stage94 bright_watchdog removed from gt2pro_dpi_watch.sh; backup "
        "display_apollo_list.xml.pre97 in v2/50_patches)"
    )
    STATE_JSON.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    ok, issues = check_state()
    if args.check:
        if ok:
            print("stage97_apollo_direct_bl check: OK (8192 levels direct-bl, watchdog removed)")
            sys.exit(0)
        print("stage97_apollo_direct_bl check: FAIL")
        for msg in issues:
            print(f"  - {msg}")
        sys.exit(1)

    if ok and APOLLO_BACKUP.is_file():
        print("stage97_apollo_direct_bl already applied.")
        update_state_json()
        return

    assert APOLLO_XML.is_file(), f"missing {APOLLO_XML}"
    assert WATCH.is_file(), f"missing {WATCH}"

    if not APOLLO_BACKUP.is_file():
        APOLLO_BACKUP.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(APOLLO_XML, APOLLO_BACKUP)
        print(f"backup: {APOLLO_BACKUP}")

    orig_apollo = APOLLO_XML.read_text(encoding="utf-8")
    parse_apollo_rows(orig_apollo)
    new_apollo, changed = rewrite_apollo_xml(orig_apollo)
    parse_apollo_rows(new_apollo)
    if changed:
        APOLLO_XML.write_text(new_apollo, encoding="utf-8")
        print(f"updated {APOLLO_XML} ({changed} rows -> 1.00000)")
    else:
        print(f"apollo xml already normalized: {APOLLO_XML}")

    orig_watch = WATCH.read_text(encoding="utf-8")
    new_watch = strip_watchdog(orig_watch)
    if new_watch != orig_watch:
        WATCH.write_text(new_watch, encoding="utf-8")
        print(f"removed stage94 watchdog from {WATCH}")
    else:
        print(f"watchdog already absent in {WATCH}")

    ok, issues = check_state()
    if not ok:
        raise SystemExit("post-patch check failed:\n" + "\n".join(issues))

    update_state_json()
    print("stage97_apollo_direct_bl: applied and verified.")


if __name__ == "__main__":
    main()
