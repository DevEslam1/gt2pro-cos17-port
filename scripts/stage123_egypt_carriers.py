#!/usr/bin/env python3
"""Stage 123 — Egyptian carrier profiles (Orange, Vodafone, Etisalat, WE).

Adds/repairs per-carrier carrierReady XMLs under
my_region/global/etc/extension/<carrier>/carrierReady/ for the four Egyptian
MCC/MNC pairs in oplus_carrier_list.xml:

  1308_Orange-EG    60201
  1551_Vodafone-EG  60202  (previously had volte_visible=0, no feature XML)
  1257_Etisalat     60203  (keep disable_vowifi_on_airplaneon_dynamic)
  1258_WE           60204  (directory was missing)

Each carrier gets a full VoLTE + VoWiFi + 5G SA + VoNR + IMS profile:
  * oplus_carrier_config.xml: volte/vowifi status+visible=1, preferred mode 1,
    fiveg_visible=1, vo5g_visible=1, smart5g on, IMS call transfer + show IMS
    APN, HD audio/plus icons, SUPL Google defaults.
  * com.oplus.app-features.xml: network list show, 5G/4G/3G modes, SA switch
    settings entry, VoNR/Vo5G/HD icons, VoWiFi control-center tile/help.

Also adds Egypt operator blocks (mccmnc + GPS/IMS/5G keys) to the main
my_region/etc/oplus_carrier_config.xml (between stage123 markers) and ensures
my_region_fs_config / my_region_file_contexts entries for every new path.

Existing complete Egypt APNs in my_product/etc/apns-conf.xml are preserved and
verified (default + IMS for all four; MMS for Orange/Etisalat/WE; XCAP for
Vodafone).

Usage:
    python3 v2/scripts/stage123_egypt_carriers.py [--check]
"""
from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"

EXT_ROOT = TREE / "my_region/global/etc/extension"
MAIN_CFG = TREE / "my_region/etc/oplus_carrier_config.xml"
APNS = TREE / "my_product/etc/apns-conf.xml"
FS_CFG = TREE / "config/my_region_fs_config"
FC_CFG = TREE / "config/my_region_file_contexts"

BEGIN_MARK = "    <!-- BEGIN stage123 Egypt carriers -->"
END_MARK = "    <!-- END stage123 Egypt carriers -->"

CARRIERS = [
    {
        "id": "1308_Orange-EG",
        "operator": "EG-Orange",
        "name": "Orange EG",
        "mccmnc": "60201",
        "apn_mnc": "01",
        "features_extra": [],
    },
    {
        "id": "1551_Vodafone-EG",
        "operator": "EG-Vodafone",
        "name": "Vodafone EG",
        "mccmnc": "60202",
        "apn_mnc": "02",
        "features_extra": [],
    },
    {
        "id": "1257_Etisalat",
        "operator": "EG-Etisalat",
        "name": "Etisalat EG",
        "mccmnc": "60203",
        "apn_mnc": "03",
        "features_extra": [
            "com.android.phone.simsettings.disable_vowifi_on_airplaneon_dynamic",
        ],
    },
    {
        "id": "1258_WE",
        "operator": "EG-WE",
        "name": "WE EG",
        "mccmnc": "60204",
        "apn_mnc": "04",
        "features_extra": [],
    },
]

CARRIER_CONFIG_KEYS = {
    "volte_status": ("int", "1"),
    "volte_visible": ("int", "1"),
    "vowifi_status": ("int", "1"),
    "vowifi_visible": ("int", "1"),
    "vowifi_preferred_mode": ("int", "1"),
    "vowifi_roaming_preferred_mode": ("int", "1"),
    "fiveg_visible": ("int", "1"),
    "vo5g_visible": ("int", "1"),
    "smart5g_status": ("int", "1"),
    "smart5g_visible": ("int", "1"),
    "show_network_mode": ("boolean", "true"),
    "carrier_allow_transfer_ims_call_bool": ("boolean", "true"),
    "carrier_allow_transfer_cs_call_bool": ("boolean", "true"),
    "hide_ims_apn_bool": ("boolean", "false"),
    "display_hd_audio_property_bool": ("boolean", "true"),
    "display_hd_plus_icon_bool": ("boolean", "true"),
    "allow2G_visible": ("int", "1"),
    "allow2G_status": ("int", "1"),
}

CARRIER_CONFIG_STRINGS = {
    "gps.supl_host": "supl.google.com",
    "gps.supl_port": "7275",
    "gps.supl_ver": "0x20004",
    "gps.supl_mode": "1",
    "gps.supl_es": "0",
    "gps.es_extension_sec": "0",
    "gps.lpp_profile": "15",
    "gps.use_emergency_pdn_for_emergency_supl": "1",
    "gps.a_glonass_pos_protocol_select": "0",
    "gps.gps_lock": "0",
    "gps.nfw_proxy_apps": "com.oplus.locationproxy",
}

# Main oplus_carrier_config.xml blocks use int/string entries (schema-compatible
# with the existing file); boolean-only keys live in the per-carrier extension.
MAIN_BLOCK_INTS = [
    "volte_status", "volte_visible", "vowifi_status", "vowifi_visible",
    "vowifi_preferred_mode", "vowifi_roaming_preferred_mode",
    "fiveg_visible", "vo5g_visible", "smart5g_status", "smart5g_visible",
    "allow2G_visible", "allow2G_status",
]


def carrier_config_xml(carrier: dict) -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<carrier_config>"]
    for key, (tag, val) in CARRIER_CONFIG_KEYS.items():
        lines.append(f'\t<{tag} name="{key}" value="{val}"/>')
    for key, val in CARRIER_CONFIG_STRINGS.items():
        lines.append(f'\t<string name="{key}">{val}</string>')
    lines.append("</carrier_config>")
    lines.append("<!-- stage123 Egypt carrier profile -->")
    return "\n".join(lines) + "\n"


def app_features_xml(carrier: dict) -> str:
    extra = list(carrier["features_extra"])
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<extend_features>",
        '\t<app_feature name="com.android.phone.network_list_visible_dynamic" args="String:show"/>',
        '\t<app_feature name="com.android.phone.network_list_visible_5G_dynamic" args="String:show"/>',
        '\t<app_feature name="com.android.phone.customize_network_name_list_5g_dynamic" args="StringList:type">',
        '\t\t<StringList name="type" args="oplus_5g_4g_3g_auto;oplus_4g_3g_auto;oplus_3g_auto"/>',
        "\t</app_feature>",
        '\t<app_feature name="com.android.phone.customize_network_name_list_dynamic" args="StringList:type">',
        '\t\t<StringList name="type" args="oplus_4g_3g_auto;oplus_3g_auto"/>',
        "\t</app_feature>",
        '\t<app_feature name="com.android.phone.customize_network_value_list_5g_dynamic" args="StringList:type">',
        '\t\t<StringList name="type" args="33;9;0"/>',
        "\t</app_feature>",
        '\t<app_feature name="com.android.phone.customize_network_value_list_dynamic" args="StringList:type">',
        '\t\t<StringList name="type" args="9;0"/>',
        "\t</app_feature>",
        '\t<app_feature name="com.android.phone.network_mode_customize_5G_4G_3G_2G" args="String:oplus_5g_4g_3g_auto"/>',
        '\t<app_feature name="com.android.phone.network_mode_customize_4G_3G_2G" args="String:oplus_4g_3g_auto"/>',
        '\t<app_feature name="com.android.phone.network_mode_customize_3G_2G" args="String:oplus_3g_auto"/>',
        '\t<app_feature name="com.android.phone.network_mode_cust_hide_list">',
        '\t\t<StringList args="oplus_2g_only_auto:hide"/>',
        "\t</app_feature>",
        '\t<app_feature name="com.android.phone.simsettings.customize_sa_switch_dynamic">',
        '\t\t<StringList args="key_sa_switch_title;oplus_5g_sa_switch"/>',
        '\t\t<StringList args="key_sa_switch_summary;oplus_5g_sa_summary"/>',
        "\t</app_feature>",
        '\t<app_feature name="com.android.systemui.show_vonr" args="boolean:true"/>',
        '\t<app_feature name="com.android.systemui.show_vo5g" args="boolean:true"/>',
        '\t<app_feature name="com.android.systemui.show_volte_for_vo5g" args="boolean:true"/>',
        '\t<app_feature name="com.oplus.call.display_custom_vo5g_icon" args="boolean:true"/>',
        '\t<app_feature name="com.android.phone.display_vo5g_custom_title" args="boolean:true"/>',
        '\t<app_feature name="com.android.phone.simsettings.show_vowifi_tile_in_control_center_dynamic"/>',
        '\t<app_feature name="com.android.phone.simsettings.click_control_center_vowifi_intent_dynamic"/>',
        '\t<app_feature name="com.android.phone.simsettings.show_vowifi_help_menu_dynamic"/>',
        '\t<app_feature name="com.android.phone.simsettings.show_guide_to_vowifi_help_dynamic"/>',
    ]
    for feat in extra:
        lines.append(f'\t<app_feature name="{feat}"/>')
    lines.append("</extend_features>")
    lines.append("<!-- stage123 Egypt carrier profile -->")
    return "\n".join(lines) + "\n"


def main_egypt_block() -> str:
    out = [BEGIN_MARK]
    for c in CARRIERS:
        out.append(f"    <!--Egypt {c['name']} ({c['mccmnc']})-->")
        out.append(f'    <carrier_config operator="{c["operator"]}">')
        out.append('        <string-array name="mccmnc" num="1">')
        out.append(f'            <item value="{c["mccmnc"]}" />')
        out.append("        </string-array>")
        for key, val in CARRIER_CONFIG_STRINGS.items():
            out.append(f'        <string name="{key}">{val}</string>')
        for key in MAIN_BLOCK_INTS:
            tag, val = CARRIER_CONFIG_KEYS[key]
            out.append(f'        <{tag} name="{key}" value="{val}" />')
        out.append("    </carrier_config>")
    out.append(END_MARK)
    return "\n".join(out)


def update_main_carrier_config() -> str:
    assert MAIN_CFG.is_file(), f"missing {MAIN_CFG}"
    text = MAIN_CFG.read_text(encoding="utf-8")
    block = main_egypt_block()
    if BEGIN_MARK in text or END_MARK in text:
        start = text.find(BEGIN_MARK)
        end = text.find(END_MARK)
        assert start != -1 and end != -1 and end > start, \
            "broken stage123 markers in my_region/etc/oplus_carrier_config.xml"
        end += len(END_MARK)
        new_text = text[:start] + block + text[end:]
        action = "updated"
    else:
        close = "</carrier_config_list>"
        assert close in text, f"missing {close} in {MAIN_CFG}"
        idx = text.rfind(close)
        new_text = text[:idx] + block + "\n" + text[idx:]
        action = "added"
    ET.fromstring(new_text)  # validate full XML
    if new_text != text:
        MAIN_CFG.write_text(new_text, encoding="utf-8", newline="\n")
        return action
    return "unchanged"


def ensure_fs_lines(path: Path, lines: list[str]) -> int:
    assert path.is_file(), f"missing {path}"
    txt = path.read_text(encoding="utf-8")
    existing = set(txt.splitlines())
    missing = [ln for ln in lines if ln not in existing]
    if missing:
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(missing) + "\n")
    return len(missing)


def check_apns() -> None:
    assert APNS.is_file(), f"missing {APNS}"
    root = ET.parse(APNS).getroot()
    entries = [a.attrib for a in root.findall("apn")
               if a.attrib.get("mcc") == "602"]
    for c in CARRIERS:
        mnc = c["apn_mnc"]
        apns = [a for a in entries if a.get("mnc") == mnc]
        assert apns, f"no Egypt APNs for mcc=602 mnc={mnc}"
        types = set()
        for a in apns:
            types.update(t.strip() for t in a.get("type", "").split(",") if t.strip())
        assert "default" in types, f"602{mnc}: missing default APN"
        assert "ims" in types, f"602{mnc}: missing ims APN"
        if mnc in ("01", "03", "04"):
            assert "mms" in types, f"602{mnc}: missing mms APN"
        if mnc == "02":
            assert "xcap" in types, f"602{mnc}: missing xcap APN"


def check() -> None:
    # Carrier list must still map the four IDs to the four Egypt MCC/MNCs.
    carrier_list = TREE / "my_region/global/oplus_carrier_list.xml"
    cl_text = carrier_list.read_text(encoding="utf-8", errors="replace")
    for c in CARRIERS:
        assert f'carrier_id="{c["id"]}"' in cl_text, f"{c['id']} missing from carrier list"

    for c in CARRIERS:
        base = EXT_ROOT / c["id"] / "carrierReady"
        cfg_path = base / "oplus_carrier_config.xml"
        feat_path = base / "com.oplus.app-features.xml"
        assert cfg_path.is_file(), f"missing {cfg_path}"
        assert feat_path.is_file(), f"missing {feat_path}"

        cfg = ET.parse(cfg_path).getroot()
        assert cfg.tag == "carrier_config", f"bad root in {cfg_path}"
        vals = {}
        for el in cfg:
            name = el.attrib.get("name")
            if name:
                val = (el.text or "").strip() if el.tag == "string" else el.attrib.get("value")
                vals[name] = (el.tag, val)
        for key, want in CARRIER_CONFIG_KEYS.items():
            got = vals.get(key)
            assert got == want, f"{c['id']}: {key}={got!r}, expected {want!r}"
        for key, want in CARRIER_CONFIG_STRINGS.items():
            got = vals.get(key)
            assert got is not None and got[1] == want, \
                f"{c['id']}: {key}={got!r}, expected {want!r}"

        feat = ET.parse(feat_path).getroot()
        assert feat.tag == "extend_features", f"bad root in {feat_path}"
        feats = {el.attrib.get("name") for el in feat if el.tag == "app_feature"}
        required = {
            "com.android.phone.network_list_visible_dynamic",
            "com.android.phone.network_list_visible_5G_dynamic",
            "com.android.phone.simsettings.customize_sa_switch_dynamic",
            "com.android.phone.network_mode_customize_5G_4G_3G_2G",
            "com.android.systemui.show_vonr",
            "com.android.systemui.show_vo5g",
            "com.android.systemui.show_volte_for_vo5g",
            "com.oplus.call.display_custom_vo5g_icon",
            "com.android.phone.display_vo5g_custom_title",
            "com.android.phone.simsettings.show_vowifi_tile_in_control_center_dynamic",
        }
        required.update(c["features_extra"])
        missing = required - feats
        assert not missing, f"{c['id']}: missing features {sorted(missing)}"

    # Main my_region/etc/oplus_carrier_config.xml: all four blocks + values.
    assert MAIN_CFG.is_file(), f"missing {MAIN_CFG}"
    main_text = MAIN_CFG.read_text(encoding="utf-8")
    assert BEGIN_MARK in main_text and END_MARK in main_text, "stage123 markers missing"
    main_root = ET.parse(MAIN_CFG).getroot()
    blocks = {b.attrib.get("operator"): b for b in main_root.findall("carrier_config")}
    for c in CARRIERS:
        block = blocks.get(c["operator"])
        assert block is not None, f"main config missing operator {c['operator']}"
        arr = block.find("string-array[@name='mccmnc']")
        assert arr is not None, f"{c['operator']}: missing mccmnc"
        items = [it.attrib.get("value") for it in arr.findall("item")]
        assert items == [c["mccmnc"]], f"{c['operator']}: mccmnc={items}"
        names = {el.attrib.get("name"): el for el in block if el.attrib.get("name")}
        for key in MAIN_BLOCK_INTS:
            want = CARRIER_CONFIG_KEYS[key][1]
            got = names.get(key)
            assert got is not None and got.attrib.get("value") == want, \
                f"{c['operator']}: {key} missing/wrong in main config"

    # fs_config + file_contexts entries for new dirs/files.
    fs_lines = set(FS_CFG.read_text(encoding="utf-8").splitlines())
    fc_lines = set(FC_CFG.read_text(encoding="utf-8").splitlines())
    for c in CARRIERS:
        d = f"/global/etc/extension/{c['id']}"
        need_fs = {
            f"{d} 0 0 0755",
            f"{d}/carrierReady 0 0 0755",
            f"{d}/carrierReady/com.oplus.app-features.xml 0 0 0644",
            f"{d}/carrierReady/oplus_carrier_config.xml 0 0 0644",
        }
        need_fc = {
            f"{d} u:object_r:system_file:s0",
            f"{d}/carrierReady u:object_r:system_file:s0",
            rf"{d}/carrierReady/com\.oplus\.app-features\.xml u:object_r:system_file:s0",
            rf"{d}/carrierReady/oplus_carrier_config\.xml u:object_r:system_file:s0",
        }
        assert need_fs <= fs_lines, f"fs_config missing: {sorted(need_fs - fs_lines)}"
        assert need_fc <= fc_lines, f"file_contexts missing: {sorted(need_fc - fc_lines)}"

    check_apns()
    print(
        "check OK: Orange/Vodafone/Etisalat/WE carrierReady configs + features "
        "(VoLTE/VoWiFi/5G SA/VoNR/IMS), main Egypt operator blocks, fs entries, "
        "and complete default+IMS APNs verified"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage123_egypt_carriers ==")
    if args.check:
        check()
        return

    fs_to_add: list[str] = []
    fc_to_add: list[str] = []
    for c in CARRIERS:
        base = EXT_ROOT / c["id"] / "carrierReady"
        base.mkdir(parents=True, exist_ok=True)
        cfg_path = base / "oplus_carrier_config.xml"
        feat_path = base / "com.oplus.app-features.xml"
        cfg_data = carrier_config_xml(c)
        feat_data = app_features_xml(c)
        for path, data in ((cfg_path, cfg_data), (feat_path, feat_data)):
            old = path.read_text(encoding="utf-8") if path.is_file() else None
            if old != data:
                path.write_text(data, encoding="utf-8", newline="\n")
            path.chmod(0o644)
        cfg_path.parent.chmod(0o755)
        cfg_path.parent.parent.chmod(0o755)
        print(f"  [{c['id']}] config+features written ({c['mccmnc']})")

        d = f"/global/etc/extension/{c['id']}"
        fs_to_add += [
            f"{d} 0 0 0755",
            f"{d}/carrierReady 0 0 0755",
            f"{d}/carrierReady/com.oplus.app-features.xml 0 0 0644",
            f"{d}/carrierReady/oplus_carrier_config.xml 0 0 0644",
        ]
        fc_to_add += [
            f"{d} u:object_r:system_file:s0",
            f"{d}/carrierReady u:object_r:system_file:s0",
            rf"{d}/carrierReady/com\.oplus\.app-features\.xml u:object_r:system_file:s0",
            rf"{d}/carrierReady/oplus_carrier_config\.xml u:object_r:system_file:s0",
        ]

    main_action = update_main_carrier_config()
    print(f"  main my_region/etc/oplus_carrier_config.xml: {main_action}")

    n_fs = ensure_fs_lines(FS_CFG, fs_to_add)
    n_fc = ensure_fs_lines(FC_CFG, fc_to_add)
    print(f"  fs_config +{n_fs}, file_contexts +{n_fc}")

    check()

    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["123_egypt_carriers"] = (
        "done (Orange 60201 / Vodafone 60202 / Etisalat 60203 / WE 60204: "
        "carrierReady oplus_carrier_config + app-features for VoLTE/VoWiFi/"
        "5G SA/VoNR/IMS; Vodafone volte_visible fixed 1; Etisalat keeps "
        "disable_vowifi_on_airplaneon; main my_region carrier config Egypt "
        "operator blocks; fs_config/file_contexts entries; existing Egypt APNs "
        "preserved+verified)"
    )
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main()
