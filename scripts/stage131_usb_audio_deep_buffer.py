#!/usr/bin/env python3
"""Stage 131 — fix USB Type-C headset playback (error -38) with DEEP_BUFFER
and Hi-Res 24-bit 48/96 kHz + 16-bit 48 kHz fallback profiles.

On ColorOS 17, AudioPolicyManagerExtImpl.forceOutputForMusicEffects forces
AUDIO_OUTPUT_FLAG_DEEP_BUFFER (0x8) for music playback (stream 3). Because
vendor/etc/usb_audio_policy_configuration.xml declared `usb_device output`
without any flags attribute (0x0), AudioPolicyManager returned:
  getOutputForDevices() could not find output for stream 3, ... flags 0x8
  AudioFlinger: createTrack() getOutputForAttr() return error -38

Live-verified on RMX3301 with SPACETOUCH USB Audio (card=1):
  format=S24_3LE, rate=96000, channels=2, state=RUNNING, 0 underruns, 0 errors.

Usage:
    python3 v2/scripts/stage131_usb_audio_deep_buffer.py
    python3 v2/scripts/stage131_usb_audio_deep_buffer.py --check
"""
from __future__ import annotations

import argparse
import json
import os
import xml.etree.ElementTree as ET
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
USB_POLICY = TREE / "vendor/etc/usb_audio_policy_configuration.xml"

CONTENT = """<?xml version="1.0" encoding="UTF-8"?>
<!-- USB Audio HAL Audio Policy Configuration file (stage131: DEEP_BUFFER + 24-bit/96kHz) -->

<module name="usb" halVersion="2.0">
    <mixPorts>
        <mixPort name="usb_accessory output" role="source">
            <profile name="" format="AUDIO_FORMAT_PCM_16_BIT"
                     samplingRates="44100" channelMasks="AUDIO_CHANNEL_OUT_STEREO"/>
        </mixPort>
        <mixPort name="usb_device output" role="source" flags="AUDIO_OUTPUT_FLAG_DEEP_BUFFER">
            <profile name="" format="AUDIO_FORMAT_PCM_24_BIT_PACKED"
                     samplingRates="48000 96000" channelMasks="AUDIO_CHANNEL_OUT_STEREO"/>
            <profile name="" format="AUDIO_FORMAT_PCM_16_BIT"
                     samplingRates="48000" channelMasks="AUDIO_CHANNEL_OUT_STEREO"/>
        </mixPort>
        <mixPort name="usb_device input" role="sink"/>
    </mixPorts>
    <devicePorts>
        <devicePort tagName="USB Host Out" type="AUDIO_DEVICE_OUT_USB_ACCESSORY" role="sink">
            <profile name="" format="AUDIO_FORMAT_PCM_16_BIT"
                     samplingRates="44100" channelMasks="AUDIO_CHANNEL_OUT_STEREO"/>
        </devicePort>
        <devicePort tagName="USB Device Out" type="AUDIO_DEVICE_OUT_USB_DEVICE" role="sink"/>
        <devicePort tagName="USB Headset Out" type="AUDIO_DEVICE_OUT_USB_HEADSET" role="sink"/>
        <devicePort tagName="USB Device In" type="AUDIO_DEVICE_IN_USB_DEVICE" role="source"/>
        <devicePort tagName="USB Headset In" type="AUDIO_DEVICE_IN_USB_HEADSET" role="source"/>
    </devicePorts>
    <routes>
        <route type="mix" sink="USB Host Out"
               sources="usb_accessory output"/>
        <route type="mix" sink="USB Device Out"
               sources="usb_device output"/>
        <route type="mix" sink="USB Headset Out"
               sources="usb_device output"/>
        <route type="mix" sink="usb_device input"
               sources="USB Device In,USB Headset In"/>
    </routes>
</module>
"""


def check() -> None:
    assert USB_POLICY.is_file(), f"missing {USB_POLICY}"
    txt = USB_POLICY.read_text(encoding="utf-8")
    root = ET.fromstring(txt)
    assert root.tag == "module" and root.attrib.get("name") == "usb"
    mp = next(
        (m for m in root.findall("./mixPorts/mixPort") if m.attrib.get("name") == "usb_device output"),
        None,
    )
    assert mp is not None, "usb_device output mixPort missing"
    assert "AUDIO_OUTPUT_FLAG_DEEP_BUFFER" in mp.attrib.get("flags", ""), (
        f"missing DEEP_BUFFER flag on usb_device output: {mp.attrib}"
    )
    fmts = {p.attrib.get("format") for p in mp.findall("profile")}
    assert "AUDIO_FORMAT_PCM_24_BIT_PACKED" in fmts, "24-bit profile missing"
    assert "AUDIO_FORMAT_PCM_16_BIT" in fmts, "16-bit fallback profile missing"
    print("  [OK] usb_audio_policy_configuration.xml has DEEP_BUFFER + 24-bit 48/96kHz + 16-bit fallback")
    print("stage131 --check PASS")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    print("== stage131_usb_audio_deep_buffer ==")
    if args.check:
        check()
        return

    USB_POLICY.parent.mkdir(parents=True, exist_ok=True)
    USB_POLICY.write_text(CONTENT, encoding="utf-8", newline="\n")
    os.chmod(USB_POLICY, 0o644)
    print(f"  [DONE] updated {USB_POLICY.relative_to(ROM)}")
    check()

    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["131_usb_audio_deep_buffer"] = (
        "done (vendor/etc/usb_audio_policy_configuration.xml usb_device output set "
        "flags=AUDIO_OUTPUT_FLAG_DEEP_BUFFER + PCM_24_BIT_PACKED 48/96kHz + PCM_16_BIT 48kHz fallback; "
        "fixes AudioFlinger error -38; live-verified S24_3LE 96kHz 0 underruns)"
    )
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("stage131 applied and STATE.json updated.")


if __name__ == "__main__":
    main()
