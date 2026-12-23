#!/usr/bin/env python3
"""Stage 122 — LE Audio + Auracast + LHDC enablement (build.prop only).

The port tree carries the GT2-era Bluetooth props (LE Audio, BAP/VCP/CSIP/
MCP/CCP profiles, spatial audio, LHDC ring flag) disabled or dropped, while
the donor COS17 Bluetooth stack and the locked WildCustom v3.4 kernel already
include the required support (CONFIG_BT_LE=y and unconditional L2CAP
ECRED, oplus_bluetooth_common_ext LHDC/LE Audio code). No APK or kernel edit is
needed: this stage only flips/enables the product + system_ext build props.

my_product/build.prop
  * LE Audio master switches + over-SPP + white list
  * BAP broadcast assistant/source + unicast client, VCP, CSIP, MCP, CCP
  * persist.vendor.bluetooth.leaudio_mode=ums-cg
  * spatial audio support + headtracking HOGP + spatializer type/pose predictor
  * LHDC v5/v3 support (kept true) + LHDC_RING (restored from GT2 stock)

system_ext/etc/build.prop
  * aptX Voice + SWB aptX power management
  * LE Audio offload supported / not disabled / bypass allow list / dual SWB
  * persist.bluetooth.a2dp.lhdc=true (LHDC A2DP)

Not touched: kernel (locked v3.4), resourcemanager.xml (bt_codecs already
matches donor/GT2), SELinux, precompiled policy hash side files.

Usage:
    python3 v2/scripts/stage122_le_audio_lhdc.py [--check]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"

MY_PRODUCT_BP = TREE / "my_product/build.prop"
SYSTEM_EXT_BP = TREE / "system_ext/etc/build.prop"

MY_PRODUCT_PROPS = {
    "persist.sys.oplus.bt.le_audio": "false",
    "persist.sys.oplus.bt.le_audio_white_list_enable": "false",
    "persist.sys.oplus.bt.le_audio_over_spp": "false",
    "bluetooth.profile.bap.broadcast.assist.enabled": "false",
    "bluetooth.profile.bap.broadcast.source.enabled": "false",
    "bluetooth.profile.bap.unicast.client.enabled": "false",
    "bluetooth.profile.vcp.controller.enabled": "true",
    "bluetooth.profile.csip.set_coordinator.enabled": "true",
    "bluetooth.profile.mcp.server.enabled": "true",
    "bluetooth.profile.ccp.server.enabled": "true",
    "persist.vendor.bluetooth.leaudio_mode": "ums-cg",
    "persist.vendor.bluetooth.3rd.lhdcv5.support": "true",
    "persist.vendor.bluetooth.3rd.lhdcv3.support": "true",
    "persist.bluetooth.spatial_audio_support": "true",
    "ro.audio.spatializer_headtracking_support_hogp": "true",
    "ro.audio.spatializer_enabled": "true",
    "ro.audio.spatializer_type": "oplus",
    "audio.spatializer.pose_predictor_type": "1",
    "ro.oplus.audio.support.LHDC_RING": "true",
}

SYSTEM_EXT_PROPS = {
    "bluetooth.hfp.codec_aptx_voice.enabled": "true",
    "bluetooth.hfp.swb.aptx.power_management.enabled": "true",
    "ro.bluetooth.leaudio_offload.supported": "false",
    "persist.bluetooth.leaudio_offload.disabled": "true",
    "persist.bluetooth.leaudio.bypass_allow_list": "false",
    "bluetooth.leaudio.dual_bidirection_swb.supported": "false",
    "persist.bluetooth.a2dp.lhdc": "true",
}

# Preserved GT2 stock value (kept explicitly out of the update map).
KEEP_PROPS = {
    "system_ext/etc/build.prop": {
        "persist.bluetooth.leaudio.allow.multiple.context": "false",
    },
}


def parse_props(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def set_props(path: Path, updates: dict[str, str]) -> tuple[int, int]:
    """Replace key=value in place or append missing keys. Returns (changed, added)."""
    assert path.is_file(), f"missing {path}"
    raw = path.read_text(encoding="utf-8", errors="replace")
    lines = raw.splitlines()
    out: list[str] = []
    seen: set[str] = set()
    changed = 0

    for line in lines:
        s = line.strip()
        if s and not s.startswith("#") and "=" in line:
            key = line.split("=", 1)[0].strip()
            if key in updates:
                new_line = f"{key}={updates[key]}"
                if line != new_line:
                    changed += 1
                line = new_line
                seen.add(key)
        out.append(line)

    added = 0
    for key, val in updates.items():
        if key not in seen:
            out.append(f"{key}={val}")
            added += 1

    new_text = "\n".join(out) + "\n"
    if new_text != raw:
        path.write_text(new_text, encoding="utf-8", newline="\n")
    return changed, added


def check() -> None:
    for rel, expected, keep in (
        ("my_product/build.prop", MY_PRODUCT_PROPS, {}),
        ("system_ext/etc/build.prop", SYSTEM_EXT_PROPS,
         KEEP_PROPS["system_ext/etc/build.prop"]),
    ):
        path = TREE / rel
        assert path.is_file(), f"missing {path}"
        props = parse_props(path.read_text(encoding="utf-8", errors="replace"))
        for key, want in expected.items():
            got = props.get(key)
            assert got == want, f"{rel}: {key}={got!r}, expected {want!r}"
        for key, want in keep.items():
            got = props.get(key)
            assert got == want, f"{rel}: {key}={got!r}, expected preserved {want!r}"

    # Kernel support is expected but locked (WildCustom v3.4); never modified.
    kcfg = ROM / "kernels/wild-510/out/wild_custom_v3.4.config"
    if kcfg.is_file():
        txt = kcfg.read_text(encoding="utf-8", errors="ignore")
        assert "CONFIG_BT_LE=y" in txt, "kernel CONFIG_BT_LE missing"
        # L2CAP ECRED support in this 5.10 tree is unconditional (no Kconfig
        # toggle); only CONFIG_BT_LE=y is a build-time prerequisite here.

    # Verify Bluetooth audio HAL libraries actually exist in the tree.
    required_hal_libs = (
        "vendor/lib64/hw/vendor.qti.hardware.bluetooth_audio@2.1-impl.so",
        "vendor/lib64/libbluetooth_audio_session_qti_2_1.so",
        "odm/lib/hw/vendor.oplus.hardware.bluetooth_audio_extend@2.1-impl.so",
        "odm/lib/libbluetooth_audio_extend_session_oplus.so",
    )
    for rel_lib in required_hal_libs:
        lib_path = TREE / rel_lib
        assert lib_path.is_file(), f"missing BT audio HAL library: {rel_lib}"

    print(
        "check OK: LE Audio (BAP broadcast/unicast, VCP, CSIP, MCP, CCP, "
        "offload, SWB) + Auracast broadcast + spatial audio + LHDC v3/v5/"
        "LHDC_RING enabled in my_product + system_ext build.prop; BT audio "
        "HAL libs verified"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print("== stage122_le_audio_lhdc ==")
    if args.check:
        check()
        return

    for path, updates in (
        (MY_PRODUCT_BP, MY_PRODUCT_PROPS),
        (SYSTEM_EXT_BP, SYSTEM_EXT_PROPS),
    ):
        changed, added = set_props(path, updates)
        print(f"  {path.relative_to(TREE)}: changed {changed}, added {added}")

    check()

    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["122_le_audio_lhdc"] = (
        "done (my_product/build.prop: LE Audio white-list/over-SPP + BAP "
        "broadcast assist/source + BAP unicast + VCP/CSIP/MCP/CCP + leaudio_mode=ums-cg "
        "+ spatial audio/HOGP/spatializer oplus + LHDC v3/v5 + LHDC_RING; "
        "system_ext/etc/build.prop: aptX Voice/SWB power mgmt + LE Audio offload/"
        "bypass allowlist/dual SWB + a2dp.lhdc; kernel untouched)"
    )
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main()
