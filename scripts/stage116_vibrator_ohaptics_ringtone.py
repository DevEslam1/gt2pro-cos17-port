#!/usr/bin/env python3
"""Stage 116 — fix O-Haptics RichTap (.he) and incoming call/alarm/notification vibration.

Root causes fixed:
1. O-Haptics preview (`OhapticsPreviewActivity`) & RichTap `.he`:
   COS17 `OplusVibratorManager.isSupportOplusVibrator()` checks
   `DEVICE_INITIAL_SDK_INT > 35 || hasFeature("oplus.hardware.vibrator_oplus_v1")`.
   GT2 Pro has first_api_level=31 and lacked `oplus.hardware.vibrator_oplus_v1`,
   causing `OplusVibratorHalWrapper` to query `IRichtapVibrator` while donor
   `vendor.oplus.hardware.vibrator-service` attaches `IOplusVibrator` (which wraps
   `RichtapVibrator` + `libaacvibrator.so` over GT2's `/dev/awinic_haptic` in
   `qcom-hv-haptics.ko`). Adding `oplus.hardware.vibrator_oplus_v1` makes
   `OplusVibratorHalWrapper` talk `IOplusVibrator` V2 cleanly.
2. Incoming calls silent in Ring and Vibrate modes (`Telecom`):
   With `oplus.software.audio.haptic_channel_support` enabled and default
   `ringtone_vibrate_type=64`, `Telecom` `jc.f()`/`jc.n()` skip motor vibration
   `m2/d.b()` in favor of `ExternalVibration` (`USAGE_NOTIFICATION_RINGTONE`),
   which `VibratorManagerService` drops (`IGNORED_UNSUPPORTED`) because SM8450 lacks
   `CAP_EXTERNAL_CONTROL` and `config_hapticChannelMaxVibrationAmplitude=0.0`.
   Disabling `oplus.software.audio.haptic_channel_support` restores `m2/d.b()`.
3. Unmapped `waveform_id`s in `effect_waveform.xml`:
   280 of 349 entries in `my_product/etc/vibrator/effect_waveform.xml` (including
   `345` `OnePlus_new_feeling` -> `98`, 105 other `RINGTONE`s, all 35 `ALARM`s,
   100 `NOTIFICATION`s, and 39 `TOUCH` entries) reference `waveform_id`s absent
   from `odm/etc/vibrator/vibrator_effect.json` (`8116` has 88 `def_style` IDs),
   causing `IVibrator.perform` to reject them silently. Map every missing entry
   in `my_product/etc/vibrator/effect_waveform_override.xml` to a valid `8116`
   waveform matching its usage and duration tier.

Run:   python3 v2/scripts/stage116_vibrator_ohaptics_ringtone.py
Check: python3 v2/scripts/stage116_vibrator_ohaptics_ringtone.py --check
Then:  python3 v2/scripts/stage90_package.py --skip-zip --parts my_product
"""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

ROM = Path("/run/media/eslam/linux/rom")
TREE_DEFAULT = ROM / "v2/30_tree"

FEAT_ANDROID_REL = "my_product/etc/permissions/oplus.feature.android.xml"
FEAT_MM_REL = "my_product/etc/permissions/oplus.product.feature_multimedia_unique.xml"
WF_XML_REL = "my_product/etc/vibrator/effect_waveform.xml"
WF_OVR_REL = "my_product/etc/vibrator/effect_waveform_override.xml"
VIB_JSON_REL = "odm/etc/vibrator/vibrator_effect.json"

OPLUS_V1_LINE = '    <oplus-feature name="oplus.hardware.vibrator_oplus_v1" />'
HAPTIC_CHAN_ACTIVE = '<oplus-feature name="oplus.software.audio.haptic_channel_support"/>'
HAPTIC_CHAN_DISABLED = (
    '    <!-- disabled stage116: SM8450 lacks CAP_EXTERNAL_CONTROL; '
    'use motor ringtone waveforms -->'
)

# Canonical 8116 durations (ms) matching vibrator_effect.json / effect_waveform.xml
RING_POOL = [
    (44, 6000, "RTP"),  # Remind (default long ringtone pattern)
    (41, 2729, "RTP"),  # Symphonic
    (42, 2081, "RTP"),  # Streak
    (43, 3968, "RTP"),  # Heartbeat
    (45, 4516, "RTP"),  # Rapid
]

NOTIF_POOL = [
    (366, 525, "RTP"),
    (367, 355, "RTP"),
    (368, 424, "RTP"),
    (369, 300, "RTP"),
    (370, 390, "RTP"),
    (100, 198, "RTP"),
    (101, 252, "RTP"),
    (102, 397, "RTP"),
    (103, 574, "RTP"),
    (106, 220, "RTP"),
    (55, 569, "RTP"),
]


def _pick_touch_target(dur_ms: int) -> tuple[int, int, str]:
    """Map an unmapped TOUCH effect by duration to a valid 8116 waveform."""
    if dur_ms <= 20:
        return (110, 20, "RTP")
    if dur_ms <= 38:
        return (1, 35, "RAM")
    if dur_ms <= 65:
        return (2, 45, "RAM")
    if dur_ms <= 140:
        return (3, 110, "RAM")
    if dur_ms <= 380:
        return (47, 350, "RTP")
    if dur_ms <= 700:
        return (46, 480, "RTP")
    return (69, 1020, "RTP")


def _load_valid_8116_ids(tree: Path) -> set[int]:
    """Return all valid effect_id ints in 8116 def_style."""
    data = json.loads((tree / VIB_JSON_REL).read_text(encoding="utf-8"))
    return {int(item["effect_id"]) for item in data["8116"]["def_style"]}


def _has_active_feature(xml_path: Path, feature_name: str) -> bool:
    """Return True if an active (uncommented) oplus-feature matches feature_name."""
    root = ET.parse(xml_path).getroot()
    for elem in root.iter():
        if elem.tag.endswith("oplus-feature") or elem.tag == "feature":
            if elem.attrib.get("name") == feature_name:
                return True
    return False


def _patch_feature_android(path: Path) -> bool:
    """Ensure oplus.hardware.vibrator_oplus_v1 is declared in oplus.feature.android.xml."""
    if _has_active_feature(path, "oplus.hardware.vibrator_oplus_v1"):
        return False
    text = path.read_text(encoding="utf-8")
    anchor = '    <oplus-feature name="oplus.software.vibrator_richctap" />'
    if anchor in text:
        new_text = text.replace(anchor, anchor + "\n" + OPLUS_V1_LINE, 1)
    else:
        new_text = text.replace("</oplus-config>", OPLUS_V1_LINE + "\n</oplus-config>", 1)
    path.write_text(new_text, encoding="utf-8", newline="\n")
    return True


def _patch_feature_multimedia(path: Path) -> bool:
    """Disable oplus.software.audio.haptic_channel_support cleanly."""
    if not _has_active_feature(path, "oplus.software.audio.haptic_channel_support"):
        return False
    lines = path.read_text(encoding="utf-8").splitlines()
    out = []
    changed = False
    for ln in lines:
        if "oplus.software.audio.haptic_channel_support" in ln and "disabled stage116" not in ln:
            out.append(HAPTIC_CHAN_DISABLED)
            changed = True
        else:
            out.append(ln)
    if changed:
        path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    return changed


def _build_override_xml(tree: Path, valid_ids: set[int]) -> tuple[str, int]:
    """Generate clean effect_waveform_override.xml covering all unmapped IDs."""
    wf_root = ET.parse(tree / WF_XML_REL).getroot()
    ovr_root = ET.parse(tree / WF_OVR_REL).getroot()

    # Preserve existing non-stage116 overrides whose waveform_id is valid (157..159).
    preserved: dict[int, dict[str, str]] = {}
    for elem in ovr_root.findall("effect"):
        eid = int(elem.attrib["effect_id"])
        wid = int(elem.attrib["waveform_id"])
        if eid in (157, 158, 159) and wid in valid_ids:
            preserved[eid] = dict(elem.attrib)

    lines = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        "<vibration_effect_map>",
    ]
    for eid in sorted(preserved):
        a = preserved[eid]
        lines.append(
            f'<effect effect_id="{a["effect_id"]}" waveform_id="{a["waveform_id"]}" '
            f'duration="{a["duration"]}" type="{escape(a["type"])}" '
            f'usage="{escape(a["usage"])}" desc="{escape(a.get("desc", ""))}"/>'
        )

    ring_idx = 0
    notif_idx = 0
    added = 0
    for elem in wf_root.findall("effect"):
        eid = int(elem.attrib["effect_id"])
        if eid in preserved:
            continue
        wid = int(elem.attrib["waveform_id"])
        if wid in valid_ids:
            continue

        usage = elem.attrib.get("usage", "UNKNOWN")
        dur = int(elem.attrib.get("duration", "50"))
        desc = elem.attrib.get("desc", "")

        if usage in ("RINGTONE", "ALARM"):
            if eid == 345:
                tgt_wid, tgt_dur, tgt_type = RING_POOL[0]
            else:
                tgt_wid, tgt_dur, tgt_type = RING_POOL[ring_idx % len(RING_POOL)]
                ring_idx += 1
        elif usage == "NOTIFICATION":
            tgt_wid, tgt_dur, tgt_type = NOTIF_POOL[notif_idx % len(NOTIF_POOL)]
            notif_idx += 1
        else:
            tgt_wid, tgt_dur, tgt_type = _pick_touch_target(dur)

        assert tgt_wid in valid_ids, f"target waveform {tgt_wid} not in 8116"
        lines.append(
            f'<effect effect_id="{eid}" waveform_id="{tgt_wid}" '
            f'duration="{tgt_dur}" type="{tgt_type}" '
            f'usage="{escape(usage)}" desc="{escape(desc)}"/>'
        )
        added += 1

    lines.append("</vibration_effect_map>")
    return "\n".join(lines) + "\n", len(preserved) + added


def check(tree: Path) -> None:
    """Verify all Stage 116 invariants."""
    valid_ids = _load_valid_8116_ids(tree)
    feat_android = tree / FEAT_ANDROID_REL
    feat_mm = tree / FEAT_MM_REL
    wf_xml = tree / WF_XML_REL
    wf_ovr = tree / WF_OVR_REL

    assert _has_active_feature(feat_android, "oplus.hardware.vibrator_oplus_v1"), (
        "missing oplus.hardware.vibrator_oplus_v1 in oplus.feature.android.xml"
    )
    assert _has_active_feature(feat_android, "oplus.software.vibrator_richctap"), (
        "missing oplus.software.vibrator_richctap in oplus.feature.android.xml"
    )
    assert _has_active_feature(feat_android, "oplus.software.vibrator_lmvibrator"), (
        "missing oplus.software.vibrator_lmvibrator in oplus.feature.android.xml"
    )
    for p in sorted((tree / "my_product/etc/permissions").glob("*.xml")):
        assert not _has_active_feature(p, "oplus.software.audio.haptic_channel_support"), (
            f"oplus.software.audio.haptic_channel_support still active in {p}"
        )

    merged: dict[int, tuple[int, str]] = {}
    for e in ET.parse(wf_xml).getroot().findall("effect"):
        merged[int(e.attrib["effect_id"])] = (
            int(e.attrib["waveform_id"]),
            e.attrib.get("usage", ""),
        )
    ovr_count = 0
    for e in ET.parse(wf_ovr).getroot().findall("effect"):
        merged[int(e.attrib["effect_id"])] = (
            int(e.attrib["waveform_id"]),
            e.attrib.get("usage", ""),
        )
        ovr_count += 1

    missing = [(eid, wid, u) for eid, (wid, u) in sorted(merged.items()) if wid not in valid_ids]
    assert not missing, f"{len(missing)} unmapped effects remain: {missing[:5]}"
    assert 345 in merged and merged[345][0] in valid_ids, "OnePlus_new_feeling (345) not mapped"
    print(
        f"  [ok  ] features valid; effect_waveform+override covers all "
        f"{len(merged)} effects ({ovr_count} overrides) -> 8116 (0 misses)"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=TREE_DEFAULT)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    tree = args.tree.resolve()
    print("== stage116_vibrator_ohaptics_ringtone ==")
    if args.check:
        check(tree)
        print("check mode: all assertions passed")
        return

    valid_ids = _load_valid_8116_ids(tree)
    c1 = _patch_feature_android(tree / FEAT_ANDROID_REL)
    print(f"  [{'edit' if c1 else 'ok  '}] {FEAT_ANDROID_REL} (oplus.hardware.vibrator_oplus_v1)")

    c2 = _patch_feature_multimedia(tree / FEAT_MM_REL)
    print(f"  [{'edit' if c2 else 'ok  '}] {FEAT_MM_REL} (disable audio.haptic_channel_support)")

    ovr_xml, total_ovr = _build_override_xml(tree, valid_ids)
    (tree / WF_OVR_REL).write_text(ovr_xml, encoding="utf-8", newline="\n")
    print(f"  [edit] {WF_OVR_REL} ({total_ovr} overrides written)")

    check(tree)

    if tree == TREE_DEFAULT.resolve():
        state_path = ROM / "v2/STATE.json"
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state["stages"]["116_vibrator_ohaptics_ringtone"] = (
            "done (added oplus.hardware.vibrator_oplus_v1 in oplus.feature.android.xml so "
            "OplusVibratorHalWrapper uses IOplusVibrator/RichtapVibrator over /dev/awinic_haptic; "
            "disabled oplus.software.audio.haptic_channel_support in feature_multimedia_unique "
            "so Telecom invokes motor ringtone vibration instead of dropped ExternalVibration; "
            f"remapped all unmapped effect_waveform entries [{total_ovr} overrides] in "
            "effect_waveform_override.xml to 8116 waveforms; v2/scripts/stage116_vibrator_ohaptics_ringtone.py)"
        )
        state_path.write_text(
            json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print("  [json] updated v2/STATE.json")


if __name__ == "__main__":
    main()
