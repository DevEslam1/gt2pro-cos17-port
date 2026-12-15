#!/usr/bin/env python3
"""Stage 10 — base assembly: lay out the v2 tree and the unmodified images.

The v2 tree (`v2/30_tree`) carries only the partitions that get **repacked**:

    my_product, my_stock, my_region, my_manifest, my_carrier,
    system_ext, product, odm, vendor

Everything else is flashed as a stock image:

  * donor  : `system`, `my_bigball`, `my_engineering`, `my_heytap`
             (`v2/10_donor/images`, extracted from `op16 ota.zip`)
  * target : `vendor_dlkm`, `odm_dlkm`, `vendor_boot`, `dtbo`, `vbmeta*`
             (`v2/20_target/images`, extracted from the GT2 stock OTA)

The tree is seeded from the audited-good port tree (the non-display fixes there
are device-validated); stage30/stage50/stage70 then replace every display,
region and camera decision with fresh stock data.

Usage:
    python3 v2/scripts/stage10_base.py [--seed] [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
PORT = ROM / "work/port"
DONOR_IMGS = ROM / "v2/10_donor/images"
OUT_IMGS = ROM / "v2/40_out/images"
STATE = ROM / "v2/STATE.json"

TREE_PARTS = (
    "my_product", "my_stock", "my_region", "my_manifest", "my_carrier",
    "system_ext", "product", "odm", "vendor",
)
UNMODIFIED_DONOR = ("system", "my_bigball", "my_engineering", "my_heytap")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", action="store_true",
                    help="copy missing partition trees from work/port")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    if not PORT.is_dir():
        raise SystemExit(f"seed source missing: {PORT}")

    missing = [p for p in TREE_PARTS if not (TREE / p).is_dir()]
    if args.seed:
        TREE.mkdir(parents=True, exist_ok=True)
        for part in TREE_PARTS:
            dst = TREE / part
            if dst.is_dir():
                continue
            print(f"  [SEED] {part}")
            shutil.copytree(PORT / part, dst, symlinks=True)
        if not (TREE / "config").is_dir():
            shutil.copytree(PORT / "config", TREE / "config", symlinks=True)
        missing = [p for p in TREE_PARTS if not (TREE / p).is_dir()]

    if missing:
        raise SystemExit(f"tree partitions missing ({', '.join(missing)}); run with --seed")

    if not args.check:
        OUT_IMGS.mkdir(parents=True, exist_ok=True)
        for part in UNMODIFIED_DONOR:
            src = DONOR_IMGS / f"{part}.img"
            if not src.is_file():
                raise SystemExit(f"missing donor image: {src}")
            dst = OUT_IMGS / f"{part}.img"
            if not dst.is_file() or dst.stat().st_size != src.stat().st_size:
                shutil.copy2(src, dst)
                print(f"  [COPY] donor {part}.img")

    print("== stage10_base ==")
    print(f"tree  : {TREE}")
    for part in TREE_PARTS:
        n = sum(1 for _ in (TREE / part).rglob("*"))
        print(f"  {part:<12} {n:>8,} entries")
    print("unmodified donor images:")
    for part in UNMODIFIED_DONOR:
        p = OUT_IMGS / f"{part}.img"
        if p.is_file():
            print(f"  {part:<16} {p.stat().st_size:>13,} B  sha {sha256(p)[:12]}")
        else:
            print(f"  {part:<16} MISSING")

    if not args.check:
        state = json.loads(STATE.read_text(encoding="utf-8"))
        state["stages"]["10_base"] = (
            f"tree_ready (v2/30_tree, {len(TREE_PARTS)} repacked partitions; "
            f"donor images in v2/40_out/images)")
        STATE.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8")


if __name__ == "__main__":
    main()
