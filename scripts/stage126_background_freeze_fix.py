#!/usr/bin/env python3
"""Stage 126 — stop lock-screen background app freezing from ColorOS HANS.

ColorOS 17 `oplus-services.jar` disassembly shows why background apps / music
and foreground-service apps freeze as soon as the screen is locked:

1. `OplusBgSceneManager.setMarketRegion()` reads
   `oplus.software.hans_restriction_exp` into `mExpFeature`.
   `isHansFeatureEnable()` returns `isChinaMode() || isExpRegion()`.
2. `OplusHansManager.initOther()` stores that value through
   `HansConfig.setHansFeatureEnable()`, and `HansConfig.updateHansEnable()`
   computes:
       mHansEnabled = mIsDBConfigValid && mHansRUSEnable &&
                      mHansPropEnable && mAmsInitEnable && mFeatureEnable
   so removing the feature flag forces `mHansEnabled=false` even though
   stock GT2 keeps `persist.vendor.enable.hans=true`.
3. `OplusHansManager.isReady()`, `HansCGroup.sendHansSignal()` and the HANS
   managers gate cgroup freeze/unfreeze on `hansEnabled()`.
   `OplusHansManager.hansDaemonEnable()` also writes `sys.hans.enable=false`,
   which stops the `/system_ext/bin/hans` service via `hans.rc`.
4. `CpnProxyManager.isFeatureEnabled()` uses `hans_restriction_exp` on
   non-China models, and `OGuardManager.bootCompleted()` requires
   `oplus.software.oguard.enable && (hans_restriction || hans_restriction_exp)`;
   removing both restriction flags disables OGuard's freeze path as well.
5. `OplusAppStartupConfig.initFeature()` and
   `OplusAppStartupManager$OplusStartupStrategy.initFeature()` set
   `isExpVersion = !hasFeature("oplus.software.startup_strategy_restrict")`.
   The CN donor flag makes the global/EUEX build use the strict China
   startup/broadcast restriction strategy, so it is removed too to restore the
   stock GT2 global behavior.

Stock Realme GT2 Pro (`work/unpacked/gt2/my_region/etc/extension/
com.oplus.oplus-feature.xml`) has none of these three flags.  The tree gained
`oplus.software.startup_strategy_restrict` from the CN NE2210 donor and
`oplus.software.hans_restriction_exp` from the older `fix_all_modes_pack.py`
"all modes" bake.

This stage edits only `my_region/etc/extension/com.oplus.oplus-feature.xml`:
  - ensures `oplus.software.hans_restriction` is absent
  - removes `oplus.software.hans_restriction_exp`
  - removes `oplus.software.startup_strategy_restrict`
  - keeps every other feature flag (including radio/smart5g, jobscheduler,
    background_start_activity_permission, `pms_app_frozen` and stock
    OGuard/forwardly features)
  - validates XML well-formedness and LF line endings

No kernel, SELinux policy, display/HAL, or precompiled-policy edit is made.
Stage104 intentionally mismatched `.sha256` side files stay untouched.

Usage:
    python3 v2/scripts/stage126_background_freeze_fix.py
    python3 v2/scripts/stage126_background_freeze_fix.py --check
"""
from __future__ import annotations

import argparse
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE_DEFAULT = ROM / "v2/30_tree"

OPLUS_FEATURES_REL = "my_region/etc/extension/com.oplus.oplus-feature.xml"

REMOVED_FEATURES: tuple[str, ...] = (
    "oplus.software.hans_restriction",
    "oplus.software.hans_restriction_exp",
    "oplus.software.startup_strategy_restrict",
)

# Features owned/verified by earlier stages that must remain untouched.
REQUIRED_FEATURES: tuple[str, ...] = (
    "oplus.software.radio.smart5g",
    "oplus.software.radio.smart5g_exp_cfg",
    "oplus.software.radio.dual_sims_smart5g_enabled",
    "oplus.software.power.jobscheduler",
    "oplus.software.background_start_activity_permission",
)

FEATURE_NAME_RE = re.compile(r'name="([^"]+)"')
OPLUS_FEATURE_RE = re.compile(r'<oplus-feature\s+name="([^"]+)"')


def transform(text: str) -> tuple[str, list[str]]:
    """Drop the aggressive HANS/startup-restriction lines, preserve all else."""
    kept: list[str] = []
    removed: list[str] = []
    for line in text.splitlines(keepends=True):
        m = OPLUS_FEATURE_RE.search(line)
        if m and m.group(1) in REMOVED_FEATURES:
            removed.append(m.group(1))
            continue
        kept.append(line)
    return "".join(kept), removed


def validate(text: str) -> None:
    root = ET.fromstring(text)
    if root.tag != "oplus-config":
        raise SystemExit(f"unexpected root tag <{root.tag}> in {OPLUS_FEATURES_REL}")

    present: set[str] = set(OPLUS_FEATURE_RE.findall(text))
    for feat in REMOVED_FEATURES:
        if feat in present:
            raise SystemExit(f"frozen/restrictive feature still enabled: {feat}")
    for feat in REQUIRED_FEATURES:
        if feat not in present:
            raise SystemExit(f"required earlier feature missing: {feat}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=TREE_DEFAULT)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tree = args.tree.resolve()

    path = tree / OPLUS_FEATURES_REL
    if not path.is_file():
        raise SystemExit(f"missing {path}")

    before = path.read_text(encoding="utf-8")
    if "\r\n" in before:
        raise SystemExit(f"CRLF found in {OPLUS_FEATURES_REL}")

    after, removed = transform(before)
    validate(after)

    print("== stage126_background_freeze_fix ==")
    print(f"tree: {tree}  check={args.check}")

    if args.check:
        enabled = set(OPLUS_FEATURE_RE.findall(before))
        pending = [f for f in REMOVED_FEATURES if f in enabled]
        if pending:
            for feat in pending:
                print(f" PENDING: remove {feat}")
            raise SystemExit(
                "check failed: HANS/startup restriction flags still present in my_region XML"
            )
        print(
            " - all checks passed (HANS exp + CN startup restriction disabled; "
            "stock global background behavior restored)"
        )
        return

    if after != before:
        path.write_text(after, encoding="utf-8", newline="\n")
        path.chmod(0o644)
        for feat in removed:
            print(f" - removed {feat}")
    else:
        print(" - no changes (already clean)")

    print(f"[OK] {OPLUS_FEATURES_REL} valid XML, LF preserved")


if __name__ == "__main__":
    main()
