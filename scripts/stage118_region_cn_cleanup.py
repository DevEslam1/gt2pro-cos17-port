#!/usr/bin/env python3
"""Stage 118 — Clean safe CN leftovers in my_region extension XMLs for EUEX.

Cleans non-protected CN-only URLs and UI/feature flags in:
  - my_region/etc/extension/com.oplus.app-features.xml
  - my_region/etc/extension/com.oplus.oplus-feature.xml

Strictly preserves all framework-trap / protected keys per stage50_region.py:
  - Any key containing `deepthinker`
  - `com.android.phone.*` / `com.android.incallui.*` / `com.android.server.telecom.*`
  - `com.android.systemui.usb_service_for_cta`
  - `oplus.software.radio.*` and `com.oplus.simsettings.region_cn`
  - `com.oplus.lockassistant.*` (owned by stage50_region.py)

Run:   python3 v2/scripts/stage118_region_cn_cleanup.py
Check: python3 v2/scripts/stage118_region_cn_cleanup.py --check
Then:  python3 v2/scripts/stage90_package.py --skip-zip --parts my_region
"""
from __future__ import annotations

import argparse
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE_DEFAULT = ROM / "v2/30_tree"

APP_FEATURES_REL = "my_region/etc/extension/com.oplus.app-features.xml"
OPLUS_FEATURES_REL = "my_region/etc/extension/com.oplus.oplus-feature.xml"

PROTECTED_SUBSTRINGS = (
    "deepthinker",
    "com.android.phone.",
    "com.android.incallui.",
    "com.android.server.telecom.",
    "usb_service_for_cta",
    "oplus.software.radio.",
    "com.oplus.simsettings.region_cn",
    "com.oplus.lockassistant.",
)

APP_FEATURE_UPDATES: dict[str, str] = {
    "com.android.launcher.REGION_NAME": "String:EUEX",
    "com.oplus.heysynergy.agreement_url_12.0": "String:https://connect.oppo.com/en-GB/agreement",
    "com.oplus.padconnect.QR_url": "String:https://pc-assistant-eu.allawnofs.com/h5/index.html?param=",
}

APP_FEATURE_DROPS: tuple[str, ...] = (
    "com.android.launcher.CN_VERSION",
    "com.android.systemui.cn_signal_ui",
    "com.android.systemui.gesture_exclusion_white_list_cn",
    "com.android.systemui.go_to_after_service_in_cn",
    "com.oplus.wirelesssettings.connect_help_address",
    "com.oplus.wirelesssettings.region_cn",
    "com.oplus.securitypermission.recommend_url",
    "com.oplus.securitypermission.recommend_domain_name",
    "com.oplus.securitypermission.recommend_base_url",
    "com.oplus.camera.skin_detect_base_url",
    "com.oplus.note.cloud_url_host",
    "com.oplus.dcs.storage.url",
    "com.oplus.dcs.eap.url",
    "com.oplus.smartsidebar.survey_url",
    "com.oplus.uxdesign.uxicon.host",
    "com.android.settings.ai_settings_search_config",
    "com.oplus.note.ai_privacy_policy_url_domain",
    "com.oplus.aiwriter.main_host_address",
    "andes.oplus.documentsreader.ai_privacy_policy_url_domain",
    "com.oplus.euicc.decryption_server_url",
    "com.oplus.aipaint.area",
    "com.oplus.wallpapers.image_to_text.host",
    "com.android.settings.new_settings_upload_url",
)

OPLUS_FEATURE_DROPS: tuple[str, ...] = (
    "oplus.software.connectivity.region_CN",
    "oplus.software.bt.help.region_CN",
    "oplus.software.inputmethod.cn",
    "oplus.software.speech_assist_for_breeno",
)


def _assert_not_protected(keys: tuple[str, ...] | dict[str, str]) -> None:
    for k in keys:
        for p in PROTECTED_SUBSTRINGS:
            if p in k:
                raise AssertionError(f"Refusing to touch protected key {k!r} (matched {p!r})")


def _transform_app_features(text: str) -> tuple[str, list[str]]:
    changes: list[str] = []
    out = text

    for key in APP_FEATURE_DROPS:
        # Match either self-closing <app_feature .../> or multi-line <app_feature ...>...</app_feature>
        pat_block = re.compile(
            rf'[ \t]*<app_feature\s+name="{re.escape(key)}"[^>/]*>\s*\r?\n(?:.*?\r?\n)*?[ \t]*</app_feature>\r?\n?',
        )
        out, n_blk = pat_block.subn("", out)
        pat_self = re.compile(
            rf'[ \t]*<app_feature\s+name="{re.escape(key)}"[^>]*/\s*>\r?\n?',
        )
        out, n_self = pat_self.subn("", out)
        if n_blk + n_self:
            changes.append(f"app-features: dropped {key} ({n_blk + n_self})")

    for key, new_args in APP_FEATURE_UPDATES.items():
        pat = re.compile(
            rf'(<app_feature\s+name="{re.escape(key)}"\s+args=")([^"]*)("/>)'
        )
        m = pat.search(out)
        if not m:
            raise SystemExit(f"expected key {key!r} not found in {APP_FEATURES_REL}")
        if m.group(2) != new_args:
            out = pat.sub(rf"\g<1>{new_args}\g<3>", out, count=1)
            changes.append(f"app-features: {key} {m.group(2)!r} -> {new_args!r}")

    return out, changes


def _transform_oplus_features(text: str) -> tuple[str, list[str]]:
    changes: list[str] = []
    out = text
    for key in OPLUS_FEATURE_DROPS:
        pat = re.compile(rf'[ \t]*<oplus-feature\s+name="{re.escape(key)}"\s*/>\r?\n?')
        out, n = pat.subn("", out)
        if n:
            changes.append(f"oplus-feature: dropped {key} ({n})")
    return out, changes


def _verify_protected_preserved(before: str, after: str, label: str) -> None:
    for p in PROTECTED_SUBSTRINGS:
        before_lines = [ln.strip() for ln in before.splitlines() if p in ln]
        after_lines = [ln.strip() for ln in after.splitlines() if p in ln]
        if before_lines != after_lines:
            raise SystemExit(
                f"protected entries matching {p!r} changed in {label}: "
                f"{len(before_lines)} -> {len(after_lines)}"
            )


def main() -> None:
    _assert_not_protected(APP_FEATURE_DROPS)
    _assert_not_protected(APP_FEATURE_UPDATES)
    _assert_not_protected(OPLUS_FEATURE_DROPS)

    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=TREE_DEFAULT)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tree = args.tree.resolve()

    af_path = tree / APP_FEATURES_REL
    of_path = tree / OPLUS_FEATURES_REL
    if not af_path.is_file() or not of_path.is_file():
        raise SystemExit(f"missing region XMLs under {tree}")

    af_before = af_path.read_text(encoding="utf-8")
    of_before = of_path.read_text(encoding="utf-8")

    af_after, af_changes = _transform_app_features(af_before)
    of_after, of_changes = _transform_oplus_features(of_before)

    ET.fromstring(af_after)
    ET.fromstring(of_after)
    _verify_protected_preserved(af_before, af_after, APP_FEATURES_REL)
    _verify_protected_preserved(of_before, of_after, OPLUS_FEATURES_REL)

    all_changes = af_changes + of_changes
    print("== stage118_region_cn_cleanup ==")
    print(f"tree: {tree}  check={args.check}")

    if args.check:
        if all_changes:
            for c in all_changes:
                print(" PENDING:", c)
            raise SystemExit("check failed: CN leftovers still present in my_region XMLs")
        print(" - all checks passed (EUEX clean, protected keys intact)")
        return

    if af_after != af_before:
        af_path.write_text(af_after, encoding="utf-8", newline="\n")
    if of_after != of_before:
        of_path.write_text(of_after, encoding="utf-8", newline="\n")

    for c in all_changes or ["no changes (already clean)"]:
        print(" -", c)


if __name__ == "__main__":
    main()
