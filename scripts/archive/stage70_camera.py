#!/usr/bin/env python3
"""Stage 70 — camera: GT2 stock camera on the ColorOS 17 tree.

Decision (v2/STATE.json): the port ships the **Realme GT2 Pro stock**
`OplusCamera 5.020.849` (SDK 35) with the GT2 camera blobs/configs, not the
donor ColorOS 17 camera (7.006.123) and not the donor camera APEXes.

What it enforces (idempotent):

  1. `my_product/app/OplusCamera/` == GT2 stock (apk + oat + prof).
  2. Every GT2 `my_product/lib[64]` camera library (APS/ArcSoft/Anc/...) is
     restored byte-for-byte, so no ColorOS 17 camera JNI is left behind.
  3. `my_product/etc/camera/engineer_camera_config` == GT2 stock.
  4. `odm/apex/` donor camera APEXes are removed.
  5. GT2 `odm/etc/camera/config/oplus_camera_config` and the
     `cameraextension` service libs are restored from GT2 stock.
  6. Files under `odm/etc/camera/` that exist only in the port (ColorOS 17 /
     COS16 camera data) are removed, so GT2's camera data set is exact.

Usage:
    python3 v2/scripts/stage70_camera.py [--tree v2/30_tree] [--gt2 ...] [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
DEFAULT_TREE = ROM / "v2/30_tree"
DEFAULT_GT2 = ROM / "work/unpacked/gt2"

CAMERA_LIB_PREFIXES = (
    "libAPSClient", "libAps", "libAnc", "libarcsoft_", "libAvatarEngine",
    "libCombineLut", "libextendfile", "libFileExtender", "libHdrTransform",
    "libjni", "liblivephoto", "libmpbase", "libMsEffectSdk", "libOplusBlur",
    "libOplusString", "libPalette", "libsingle_camera", "libst_",
    "libSuperText", "libXDoc", "libYTCommon",
)

# liberal "does this file belong to the camera app" test used for the
# same-name restore inside my_product/lib[64]
def is_camera_lib(name: str) -> bool:
    return any(name.startswith(p) for p in CAMERA_LIB_PREFIXES)


def sha8(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:8]


def copy_file(src: Path, dst: Path, changes: list[str], label: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    new = src.read_bytes()
    if dst.is_file() and dst.read_bytes() == new:
        return
    dst.write_bytes(new)
    dst.chmod(0o644)
    changes.append(f"{label} <- {src.name}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=DEFAULT_TREE)
    ap.add_argument("--gt2", type=Path, default=DEFAULT_GT2)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tree = args.tree.resolve()
    gt2 = args.gt2.resolve()
    if not tree.is_dir():
        raise SystemExit(f"tree not found: {tree}")
    if not (gt2 / "my_product/app/OplusCamera").is_dir():
        raise SystemExit(f"GT2 camera not found under {gt2}")

    changes: list[str] = []
    chk = args.check

    # 1) camera app
    src_app = gt2 / "my_product/app/OplusCamera"
    dst_app = tree / "my_product/app/OplusCamera"
    for src in sorted(src_app.rglob("*")):
        rel = src.relative_to(src_app)
        dst = dst_app / rel
        if src.is_dir():
            if not chk:
                dst.mkdir(parents=True, exist_ok=True)
            elif not dst.is_dir():
                raise SystemExit(f"check failed: missing dir {dst}")
            continue
        if chk:
            if not dst.is_file() or dst.read_bytes() != src.read_bytes():
                raise SystemExit(f"check failed: camera file {rel}")
            continue
        copy_file(src, dst, changes, f"camera app/{rel}")

    # 2) same-name camera libs in my_product/lib[64]
    for libdir in ("lib", "lib64"):
        src_dir = gt2 / "my_product" / libdir
        if not src_dir.is_dir():
            continue
        for src in sorted(src_dir.iterdir()):
            if not src.is_file() or not is_camera_lib(src.name):
                continue
            dst = tree / "my_product" / libdir / src.name
            if chk:
                if not dst.is_file() or dst.read_bytes() != src.read_bytes():
                    raise SystemExit(f"check failed: {libdir}/{src.name}")
                continue
            copy_file(src, dst, changes, f"{libdir}/{src.name}")

    # 3) my_product/etc/camera: GT2 file wins, stale COS17 json dropped
    for name in ("engineer_camera_config",):
        src = gt2 / "my_product/etc/camera" / name
        if src.is_file():
            dst = tree / "my_product/etc/camera" / name
            if chk:
                if not dst.is_file() or dst.read_bytes() != src.read_bytes():
                    raise SystemExit(f"check failed: etc/camera/{name}")
            else:
                copy_file(src, dst, changes, f"etc/camera/{name}")
    stale_json = tree / "my_product/etc/camera/engineer_camera_config.json"
    if stale_json.is_file():
        if chk:
            raise SystemExit("check failed: stale engineer_camera_config.json")
        stale_json.unlink()
        changes.append("removed my_product/etc/camera/engineer_camera_config.json")

    # 4) donor camera APEXes must not ship
    apex = tree / "odm/apex"
    if apex.is_dir():
        for d in sorted(apex.iterdir()):
            if chk:
                raise SystemExit(f"check failed: donor camera apex present {d.name}")
            if d.is_dir():
                shutil.rmtree(d)
            else:
                d.unlink()
            changes.append(f"removed odm/apex/{d.name}")
        try:
            apex.rmdir()
        except OSError:
            pass

    # 5) GT2 odm camera files that the port overwrote
    for rel in (
        "etc/camera/config/oplus_camera_config",
        "lib/vendor.oplus.hardware.cameraextension-V1-service-impl.so",
        "lib64/vendor.oplus.hardware.cameraextension-V1-service-impl.so",
    ):
        src = gt2 / "odm" / rel
        if not src.is_file():
            continue
        dst = tree / "odm" / rel
        if chk:
            if not dst.is_file() or dst.read_bytes() != src.read_bytes():
                raise SystemExit(f"check failed: odm/{rel}")
        else:
            copy_file(src, dst, changes, f"odm/{rel}")

    # 6) drop port-only files from odm/etc/camera (exact GT2 data set)
    src_cam = gt2 / "odm/etc/camera"
    dst_cam = tree / "odm/etc/camera"
    if src_cam.is_dir() and dst_cam.is_dir():
        have = {p.relative_to(src_cam) for p in src_cam.rglob("*") if p.is_file()}
        for p in sorted(dst_cam.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(dst_cam)
            if rel in have:
                continue
            if chk:
                raise SystemExit(f"check failed: stale odm camera file {rel}")
            p.unlink()
            changes.append(f"removed odm/etc/camera/{rel}")

    print("== stage70_camera ==")
    print(f"tree: {tree}")
    for c in changes or ["no changes (already GT2 camera)"]:
        print(" -", c)
    print("\nGT2 camera reference:")
    print(f"  apk {sha8(gt2 / 'my_product/app/OplusCamera/OplusCamera.apk')} "
          f"({(gt2 / 'my_product/app/OplusCamera/OplusCamera.apk').stat().st_size:,} B)")
    print(f"  odm config {sha8(gt2 / 'odm/etc/camera/config/oplus_camera_config')}")
    if chk:
        print("(check mode: all assertions passed)")


if __name__ == "__main__":
    main()
