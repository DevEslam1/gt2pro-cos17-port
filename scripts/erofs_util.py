#!/usr/bin/env python3
"""Shared EROFS helpers for the v2 pipeline.

`rebuild_erofs_configs` regenerates `*_fs_config` and `*_file_contexts` for a
tree by looking each path up in the donor (OnePlus 16) config first and the
GT2 stock config second, then falling back to sane defaults. This is the
same algorithm the deleted `work/port_odm_vendor.py` used, decoupled from
`work/port` so the v2 tree owns its configs.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

DEFAULT_CTX = {
    "odm": "u:object_r:vendor_file:s0",
    "vendor": "u:object_r:vendor_file:s0",
}


def load_kv_map(path: Path) -> dict[str, str]:
    entries: dict[str, str] = {}
    if not path.is_file():
        return entries
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        key = s.split(None, 1)[0]
        entries.setdefault(key, s)
    return entries


def rebuild_erofs_configs(part: str, root_dir: Path, donor_cfg: Path,
                          gt2_cfg: Path, out_cfg: Path,
                          base_cfg: Path | None = None) -> tuple[int, int]:
    """Write `<out_cfg>/<part>_fs_config` and `_file_contexts` for `root_dir`.

    When `base_cfg` is given its lines are kept verbatim (they carry device
    specific SELinux types such as `hal_charger_oplus_exec`); only paths that
    are missing from it are filled in from the donor / GT2 configs.
    """
    base_fs = load_kv_map(base_cfg / f"{part}_fs_config") if base_cfg else {}
    base_fc = load_kv_map(base_cfg / f"{part}_file_contexts") if base_cfg else {}
    ne_fs = load_kv_map(donor_cfg / f"{part}_fs_config")
    gt_fs = load_kv_map(gt2_cfg / f"{part}_fs_config")
    ne_fc = load_kv_map(donor_cfg / f"{part}_file_contexts")
    gt_fc = load_kv_map(gt2_cfg / f"{part}_file_contexts")

    def esc(p: str) -> str:
        return re.sub(r'([.+*?^$()\[\]{}|\\])', r'\\\1', p)

    default_ctx = DEFAULT_CTX.get(part, "u:object_r:system_file:s0")
    fs_lines = [ne_fs.get("/", gt_fs.get("/", "/ 0 0 0755"))]
    fc_lines = [ne_fc.get("/", gt_fc.get("/", f"/ {default_ctx}"))]
    fs_lines = [base_fs.get("/", fs_lines[0])] + [v for k, v in base_fs.items() if k != "/"]
    fc_lines = [base_fc.get("/", fc_lines[0])] + [v for k, v in base_fc.items() if k != "/"]
    seen_fs = set(base_fs) | {"/"}
    seen_fc = set(base_fc) | {"/"}

    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames.sort()
        filenames.sort()
        rel_dir = os.path.relpath(dirpath, root_dir)
        items: list[tuple[Path, str, bool]] = []
        if rel_dir != ".":
            items.append((Path(dirpath), rel_dir, True))
        for fn in filenames:
            rel = fn if rel_dir == "." else f"{rel_dir}/{fn}"
            items.append((Path(dirpath) / fn, rel, False))

        for fp, rel, is_dir in items:
            fs_key = f"/{rel}"
            fc_key = esc(f"/{rel}")
            if fs_key not in seen_fs:
                seen_fs.add(fs_key)
                if fs_key in ne_fs:
                    fs_lines.append(ne_fs[fs_key])
                elif fs_key in gt_fs:
                    fs_lines.append(gt_fs[fs_key])
                else:
                    if fp.is_symlink():
                        mode = "0777"
                    elif is_dir:
                        mode = "0755"
                    elif os.access(fp, os.X_OK) and ("/bin/" in fs_key or rel.endswith(".sh")):
                        mode = "0755"
                    else:
                        mode = "0644"
                    gid = "2000" if (is_dir or "/bin/" in fs_key) and part in ("vendor", "odm") else "0"
                    fs_lines.append(f"{fs_key} 0 {gid} {mode}")

            if fc_key not in seen_fc:
                seen_fc.add(fc_key)
                if fc_key in ne_fc:
                    fc_lines.append(ne_fc[fc_key])
                elif fc_key in gt_fc:
                    fc_lines.append(gt_fc[fc_key])
                elif f"/{rel}" in ne_fc:
                    fc_lines.append(ne_fc[f"/{rel}"])
                elif f"/{rel}" in gt_fc:
                    fc_lines.append(gt_fc[f"/{rel}"])
                else:
                    ctx = default_ctx
                    if part in ("vendor", "odm"):
                        if "/etc/" in f"/{rel}":
                            ctx = "u:object_r:vendor_configs_file:s0"
                        elif "/firmware/" in f"/{rel}":
                            ctx = "u:object_r:vendor_firmware_file:s0"
                    fc_lines.append(f"{fc_key} {ctx}")

    out_cfg.mkdir(parents=True, exist_ok=True)
    (out_cfg / f"{part}_fs_config").write_text("\n".join(fs_lines) + "\n", encoding="utf-8")
    (out_cfg / f"{part}_file_contexts").write_text("\n".join(fc_lines) + "\n", encoding="utf-8")
    return len(fs_lines), len(fc_lines)
