#!/usr/bin/env python3
"""Stage 86 — vendor compatibility alignment (targeted restores).

Full vendor audit (v2/docs/VENDOR_AUDIT.md): the port vendor tree is a
GT2-based stack with a transplanted, device-proven graphics/camera/
audio HAL ecosystem (NE2210-derived binaries) plus deliberate author
fixes. 3803 GT2 files: 0 missing, 5 harmless permission duplicates,
210 differing — most proven on-device. Only hardware-mismatched
*configuration* values are restored to GT2 stock here:

  * etc/display/thermallevel_to_fps.xml — author raised FPS caps at
    thermal levels 5-9 (90 as 120, 60 as 90), fighting the odm thermal
    gear protection on this panel/cooler. Stock values restored.
  * etc/media_codecs{,_taro,_cape}.xml — donor limits inflated beyond
    GT2 venus capability (e.g. blocks-per-second 20480 -> 2073600,
    frame-rate up to 960). Codec name sets already identical; limits
    restored to GT2 stock.
  * etc/media_cape/video_system_specs.json — restored with the above.
  * etc/public.libraries.txt — dangling libaiboost{,_llm}.so entries
    (libraries absent from the image) removed by restoring stock file.

Deliberately NOT touched (device-proven on the old port): display
allocator/composer + mapper, EGL/Vulkan ICDs, camera.qcom/chi nodes,
audio.primary, GPU zap firmwares, wpa_supplicant, author init-rc
disables, SELinux additions, build.prop perf/display decisions.

Usage:
    python3 v2/scripts/stage86_vendor.py [--tree v2/30_tree] [--gt2 ...] [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
DEFAULT_TREE = ROM / "v2/30_tree"
DEFAULT_GT2 = ROM / "work/unpacked/gt2"

RESTORE = (
    "vendor/etc/display/thermallevel_to_fps.xml",
    "vendor/etc/public.libraries.txt",
    "vendor/etc/media_codecs.xml",
    "vendor/etc/media_codecs_taro.xml",
    "vendor/etc/media_codecs_cape.xml",
    "vendor/etc/media_cape/video_system_specs.json",
)


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=DEFAULT_TREE)
    ap.add_argument("--gt2", type=Path, default=DEFAULT_GT2)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tree, gt2 = args.tree.resolve(), args.gt2.resolve()

    changes: list[str] = []
    print("== stage86_vendor ==")
    print(f"tree: {tree}  check={args.check}")
    for rel in RESTORE:
        src, dst = gt2 / rel, tree / rel
        if not src.is_file():
            raise SystemExit(f"GT2 stock file missing: {src}")
        same = dst.is_file() and sha256(dst) == sha256(src)
        if args.check:
            if not same:
                raise SystemExit(f"check failed: {rel} != GT2 stock")
            continue
        if not same:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            os.chmod(dst, 0o644)
            changes.append(f"restored {rel}")

    # invariants: proven-stack decisions must survive
    props = (tree / "vendor/build.prop").read_text(errors="ignore")
    assert "ro.hwui.use_vulkan=false" in props, "skiagl decision lost"
    assert "debug.sf.disable_backpressure=1" in props, "stage85 decision lost"
    vintf_g = gt2 / "vendor/etc/vintf/manifest"
    vintf_p = tree / "vendor/etc/vintf/manifest"
    for f in vintf_g.iterdir():
        if f.name == "vendor.qti.hardware.vibrator.service.xml":
            # stage103 replaces the GT2 qti vibrator with the donor AIDL
            # vibrator (odm/bin/hw/vendor.oplus.hardware.vibrator-service +
            # odm/etc/init/vibrator-default.rc + odm vintf manifest);
            # the qti manifest is intentionally absent.
            aidl_vibrator = ROM / "v2/30_tree/odm/bin/hw/vendor.oplus.hardware.vibrator-service"
            if not aidl_vibrator.is_file():
                raise SystemExit(
                    "vintf: qti vibrator manifest gone but stage103 AIDL "
                    "vibrator service missing — rerun stage103")
            continue
        assert (vintf_p / f.name).is_file() and sha256(vintf_p / f.name) == sha256(f), \
            f"vintf manifest drift: {f.name}"

    for c in changes or ["no changes (already applied)"]:
        print(" -", c)
    if args.check:
        print("check mode: all assertions passed")
        return
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["86_vendor"] = (
        "done (thermallevel/codecs/public.libraries restored to GT2 stock; "
        "proven NE2210-derived HAL stack kept; 0 GT2 files missing; "
        "v2/docs/VENDOR_AUDIT.md)")
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main()
