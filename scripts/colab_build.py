#!/usr/bin/env python3
"""Headless CLI runner for PortBuilderJob (byte-identical parity between Linux PC and Google Colab).

Runs the exact same `v2/port_builder_app/engine.py` pipeline used by the GUI app,
producing deterministic EROFS images and a deterministic flashable ZIP + SHA256SUMS.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="Run GT2 Pro ColorOS 17 Port Builder headlessly")
    ap.add_argument("--rom-root", required=True, help="Root workspace directory (e.g. /content/rom)")
    ap.add_argument("--donor", required=True, help="Donor OTA ZIP or extracted images dir")
    ap.add_argument("--stock", default="", help="Stock GT2 Pro unpacked dir or OTA ZIP (optional if base pack used)")
    ap.add_argument("--base-pack", default="", help="Path to gt2pro_base_pack.tar.zst")
    ap.add_argument("--kernel", required=True, help="Path to boot_*.img")
    ap.add_argument("--recovery", required=True, help="Path to OrangeFox recovery .img/.zip")
    ap.add_argument("--camera-libs", required=True, help="Path to GT2Pro_Cam1702_Libs_KSU.zip")
    ap.add_argument("--camera-apk", default="", help="Path to OplusCamera_17.0.2.apk")
    ap.add_argument("--colorlab", default="", help="Path to ColorLab APK")
    ap.add_argument("--pui-installer", default="", help="Path to PUIInstaller ZIP")
    ap.add_argument("--work-dir", required=True, help="Working directory for build temp files")
    ap.add_argument("--output-zip", required=True, help="Output flashable ZIP path")
    ap.add_argument("--options-json", default="", help="Optional JSON overrides for DEFAULT_OPTIONS")
    args = ap.parse_args()

    rom_root = Path(args.rom_root).resolve()
    os.environ["ROM_ROOT"] = str(rom_root)
    os.environ["PORT_WORK_DIR"] = str(Path(args.work_dir).resolve())
    os.environ["PORT_OUTPUT_ZIP"] = str(Path(args.output_zip).resolve())
    if args.base_pack:
        os.environ["GT2PRO_BASE_PACK"] = str(Path(args.base_pack).resolve())

    pb_dir = rom_root / "v2/port_builder_app"
    sys.path.insert(0, str(pb_dir))
    import engine  # noqa: E402

    opts = dict(engine.DEFAULT_OPTIONS)
    if args.options_json:
        opts.update(json.loads(args.options_json))

    last_step_state: dict[str, str] = {}

    def on_log(level: str, message: str) -> None:
        print(f"[{level.upper()}] {message}", flush=True)

    def on_status(snap: dict) -> None:
        for s in snap.get("steps", []):
            sid, st = s.get("id", ""), s.get("status", "")
            if last_step_state.get(sid) != st and st in ("running", "done", "error", "cancelled"):
                last_step_state[sid] = st
                print(f"==> [{sid}] {st} ({snap.get('percent', 0)}%)", flush=True)

    job = engine.PortBuilderJob(
        stock_path=args.stock or str(rom_root / "work/unpacked/gt2"),
        donor_path=args.donor,
        base_port_path=str(rom_root / "v2"),
        work_dir=args.work_dir,
        output_zip=args.output_zip,
        options=opts,
        on_log=on_log,
        on_status=on_status,
        kernel_path=args.kernel,
        recovery_path=args.recovery,
        colorlab_path=args.colorlab,
        pui_installer_path=args.pui_installer,
        camera_libs_zip=args.camera_libs,
        camera_apk_path=args.camera_apk,
    )
    result = job.run()
    err = result.get("error")
    out_zip = Path(args.output_zip)
    work_dir = Path(args.work_dir)
    if not err:
        raw_imgs = sorted((work_dir / "out_images").glob("*.img"))
        sys_img = work_dir / "patches" / "system.img"
        if sys_img.is_file():
            raw_imgs.append(sys_img)
        if raw_imgs:
            raw_sha_file = work_dir / "raw_images.sha256"
            lines = []
            print("\n=== RAW PARTITION SHA256 ===", flush=True)
            for p in raw_imgs:
                h = sha256_file(p)
                line = f"{h}  {p.name}"
                lines.append(line)
                print(line, flush=True)
            raw_sha_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        if out_zip.is_file():
            digest = sha256_file(out_zip)
            sha_file = out_zip.with_suffix(".zip.sha256")
            sha_file.write_text(f"{digest}  {out_zip.name}\n", encoding="utf-8")
            print(f"\nSHA256: {digest}  {out_zip.name}", flush=True)
        return 0
    print(f"\nBUILD FAILED: {err}", file=sys.stderr, flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
