#!/usr/bin/env python3
"""Stage 50 — Region: GT2 EU identity on the assembled tree.

Replaces the *region part only* of the deleted `fix_p1_lockscreen_aod_region.py`
(that patch was removed with the lockscreen/AOD set). Lockscreen/AOD behaviour
is NOT touched here.

What it enforces (idempotent):
  * my_region/build.prop + my_manifest/build.prop:
        ro.oplus.image.my_region.type=EUEX_all
  * my_region/etc/extension/com.oplus.app-features.xml:
        - drop the dead CN key
          com.oplus.lockassistant.region_assistant_server_policy_url
        - ensure com.oplus.lockassistant.region_assistant_server_url
          = https://regionlock-dist-fr.allawnos.com/          (stock GT2 EU)
        - ensure com.oplus.lockassistant.region_batch_unlock_server_url
          = https://eu-phone-service.realme.com/              (stock GT2 EU)
        - ensure com.oplus.lockassistant.support_region_batch_unlock
          (read by the port LockAssistant 17)

Deliberately NOT changed (CHANGELOG P1 "framework traps"): phone/incallui/
telecom `region_cn` keys, deepthinker hosts, `usb_service_for_cta`.
Those are separate region decisions, not this stage.

Usage:
    python3 v2/scripts/stage50_region.py [--tree v2/30_tree] [--dry-run]
"""
from __future__ import annotations

import argparse
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
DEFAULT_TREE = ROM / "v2/30_tree"

EU_ASSISTANT_URL = "https://regionlock-dist-fr.allawnos.com/"
EU_BATCH_UNLOCK_URL = "https://eu-phone-service.realme.com/"
CN_POLICY_KEY = "com.oplus.lockassistant.region_assistant_server_policy_url"
ASSISTANT_KEY = "com.oplus.lockassistant.region_assistant_server_url"
BATCH_URL_KEY = "com.oplus.lockassistant.region_batch_unlock_server_url"
BATCH_FLAG_KEY = "com.oplus.lockassistant.support_region_batch_unlock"


def set_prop(path: Path, key: str, value: str) -> tuple[str, str]:
    """Set `key=value` in a build.prop, de-duplicating existing occurrences."""
    if not path.is_file():
        raise SystemExit(f"missing build.prop: {path}")
    old = path.read_text(encoding="utf-8")
    lines = old.splitlines()
    kept: list[str] = []
    found = False
    for line in lines:
        if line.strip().startswith(key + "="):
            if not found:
                kept.append(f"{key}={value}")
                found = True
            continue
        kept.append(line)
    if not found:
        kept.append(f"{key}={value}")
    new = "\n".join(kept) + "\n"
    return new, ("unchanged" if new == old else "updated")


def drop_key_lines(xml: str, key: str) -> tuple[str, int]:
    out, removed = [], 0
    for line in xml.splitlines(True):
        if "<app_feature" in line and f'name="{key}"' in line:
            removed += 1
            continue
        out.append(line)
    return "".join(out), removed


def ensure_feature(xml: str, key: str, args: str | None) -> tuple[str, str]:
    """Exactly one <app_feature name=key/>; keep the first position, drop dupes."""
    tag = (f'\t<app_feature name="{key}" args="{args}"/>' if args
           else f'\t<app_feature name="{key}"/>')
    lines = xml.splitlines(True)
    existed = any("<app_feature" in l and f'name="{key}"' in l for l in lines)
    out: list[str] = []
    inserted = False
    for line in lines:
        if "<app_feature" in line and f'name="{key}"' in line:
            if not inserted:
                out.append(tag + "\n")
                inserted = True
            continue
        out.append(line)
    if not inserted:
        if "</extend_features>" not in xml:
            raise SystemExit("app-features XML has no </extend_features>")
        text = "".join(out)
        return text.replace("</extend_features>",
                            tag + "\n</extend_features>", 1), "added"
    return "".join(out), ("updated" if existed else "added")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=DEFAULT_TREE)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    tree = args.tree.resolve()

    if not tree.is_dir():
        raise SystemExit(f"tree not found: {tree}\nRun stage 10 (base assembly) first.")

    changes: list[str] = []

    # 1) region type in my_region + my_manifest
    for part in ("my_region", "my_manifest"):
        bp = tree / part / "build.prop"
        new, action = set_prop(bp, "ro.oplus.image.my_region.type", "EUEX_all")
        assert f"ro.oplus.image.my_region.type={'EUEX_all'}" in new
        if action != "unchanged":
            changes.append(f"{part}/build.prop -> EUEX_all")
            if not args.dry_run:
                bp.write_text(new, encoding="utf-8")

    # 2) my_region app-features
    af = tree / "my_region/etc/extension/com.oplus.app-features.xml"
    if not af.is_file():
        raise SystemExit(f"missing {af}")
    xml = af.read_text(encoding="utf-8")
    xml, removed = drop_key_lines(xml, CN_POLICY_KEY)
    if removed:
        changes.append(f"removed CN {CN_POLICY_KEY} ({removed})")
    xml, a1 = ensure_feature(xml, ASSISTANT_KEY, f"String:{EU_ASSISTANT_URL}")
    xml, a2 = ensure_feature(xml, BATCH_URL_KEY, f"String:{EU_BATCH_UNLOCK_URL}")
    xml, a3 = ensure_feature(xml, BATCH_FLAG_KEY, None)
    if "added" in (a1, a2, a3) or removed:
        changes.append(f"EU lockassistant keys ({a1}/{a2}/{a3})")

    # verify
    assert CN_POLICY_KEY not in xml, "CN policy URL survived"
    assert f'name="{ASSISTANT_KEY}" args="String:{EU_ASSISTANT_URL}"' in xml
    assert f'name="{BATCH_URL_KEY}" args="String:{EU_BATCH_UNLOCK_URL}"' in xml
    assert f'name="{BATCH_FLAG_KEY}"' in xml

    if not args.dry_run and xml != af.read_text(encoding="utf-8"):
        af.write_text(xml, encoding="utf-8")

    print("== stage50_region ==")
    print(f"tree: {tree}")
    for c in changes or ["no changes (already EUEX)"]:
        print(" -", c)
    if args.dry_run:
        print("(dry-run: nothing written)")
    print("\nVerify on device after repack/flash:")
    print("  getprop ro.oplus.image.my_region.type   # -> EUEX_all")
    print("  grep -c region_assistant_server_policy_url "
          "/my_region/etc/extension/com.oplus.app-features.xml  # -> 0")


if __name__ == "__main__":
    main()
