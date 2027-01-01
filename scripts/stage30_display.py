#!/usr/bin/env python3
"""Stage 30 — Display: GT2 panel calibration on the assembled tree.

Replaces every display decision made by the deleted port
(`port_155_display_camera.py`, `rebase_1701_my_product.py`,
`fix_slider_min8.py`) with the Realme GT2 Pro stock data. The GT2 panel
(qdcm / LTM / irissoft / vendor HAL) is the source of truth; donor files
only exist to be replaced where they leaked into `my_product`.

See `v2/docs/DISPLAY_AUDIT.md` for the evidence and the gamma root cause.

What it enforces (idempotent):

  1. my_product/vendor/etc display set == GT2 stock set
     (removes donor AA688/P_3 panel files, restores
     display_brightness_config_samsung1024.xml min="4",
     multimedia_display_feature_config.xml with globalLTM + <mode>LTM</mode>,
     display_apollo_list / curve_map / dc_pcc_para / perf_list / app_list).
  2. system_ext/etc/display_brightness_config_common.xml: donor COS17
     version KEPT (GT2 A15 file compresses the % slider curve on the
     COS17 framework — measured on device; panel levels still GT2 via
     samsung1024 + curve_map).
  3. EyeProtect data == GT2 odm data, relocated to the COS17 path.
  4. build.prop display keys: Apollo on, no 827/20 floor, GT2 ys curves,
     min_settings.rm, CWB/region-sampling flags; drops donor-only
     uhdr / new.animation / normal_min_brightness / apollo.usehwc;
     keeps the COS17 refresh-director props at their donor values
     (minifps.normalize=true, vrr.pdfr, vrr.high.load.refresh.rate,
     sys.oplus.display.refreshrate_thread); restores GT2 vendor
     SurfaceFlinger keys (predict_hwc_composition_strategy=0,
     game_default_frame_rate_override=60).
  5. oplus_vrr_config.json: COS17 schema kept, values re-tuned to GT2
     (timeout 4000, threshold 60, hw_nit_limit 30), every fps <= 120,
     sa_backlight 30 lux floor. NOTE: histogram/partial-refresh keys
     must NOT be dropped — the COS17 parser leaves null Vectors for
     missing keys and setRefreshInfoRecord() then NPEs (bootloop,
     verified on device 2026-12-12 via dexdump of oplus-services).
  6. refresh_rate_config.xml: every rate id 4/5/6/7/8 (144/165/185 Hz)
     mapped to 3 (120 Hz).
  7. Color mode flags: colormode_standard_support on,
     dual_sensor_support off.
  8. Resolution: keep ro.oplus.resolution.high/low (GT2 geometry) and
     smart resolution default ON (decision D1).

The slider minimum stays at 8/8191 in the framework RRO
(`Gt2FpFrameworkOverlay`); with the restored table min="4" that no longer
creates a dead zone.

Usage:
    python3 v2/scripts/stage30_display.py [--tree v2/30_tree] [--dry-run] [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
DEFAULT_TREE = ROM / "v2/30_tree"
DEFAULT_GT2 = ROM / "work/unpacked/gt2"

DISPLAY_PREFIXES = ("display_", "multimedia_display_", "multimedia_app_")
# COS17 display configs kept in my_product/vendor/etc even though GT2 A15 stock lacked them
KEEP_EXTRA = ("multimedia_display_visual_comfort_curve.xml",)
# donor-only files outside the prefixes that still carry OP16 panel tuning
PRUNE_EXTRA = ("dynamic_brightness_range_config.xml",)


def restore_pairs(gt2: Path) -> list[tuple[str, str]]:
    """Every GT2 display asset, as (tree rel path, gt2 rel path)."""
    pairs: list[tuple[str, str]] = []
    etc = gt2 / "my_product/vendor/etc"
    for p in sorted(etc.iterdir()):
        if p.is_file() and p.name.startswith(DISPLAY_PREFIXES):
            rel = f"my_product/vendor/etc/{p.name}"
            pairs.append((rel, rel))
    for name in ("display_brightness_config_default.xml",):
        rel = f"system_ext/etc/{name}"
        pairs.append((rel, rel))
    # NOTE: display_brightness_config_common.xml intentionally NOT restored
    # from GT2: the donor COS17 version drives the framework percentage
    # curve + lux tables; the GT2 A15 file compresses the slider range
    # (measured 50% -> raw 686/8191 on device). Panel levels stay GT2
    # via samsung1024 + curve_map above.
    return pairs

# COS17 EyeProtect path -> GT2 odm source (D4: vivid_standard = default)
EYEPROTECT_MAP = {
    "samsung1024_s6e3hc3_eyeprotect_data.xml": "samsung1024_s6e3hc3_eyeprotect_data.xml",
    "samsung1024_s6e3hc3_cinema_eyeprotect_data.xml": "samsung1024_s6e3hc3_cinema_eyeprotect_data.xml",
    "samsung1024_s6e3hc3_colorful_eyeprotect_data.xml": "samsung1024_s6e3hc3_colorful_eyeprotect_data.xml",
    "samsung1024_s6e3hc3_srgb_eyeprotect_data.xml": "samsung1024_s6e3hc3_srgb_eyeprotect_data.xml",
    "samsung1024_s6e3hc3_cm2_standard_eyeprotect_data.xml": "samsung1024_s6e3hc3_srgb_eyeprotect_data.xml",
    "samsung1024_s6e3hc3_cm2_vivid_standard_eyeprotect_data.xml": "samsung1024_s6e3hc3_eyeprotect_data.xml",
    "samsung1024_s6e3hc3_cm2_vivid_enhance_eyeprotect_data.xml": "samsung1024_s6e3hc3_colorful_eyeprotect_data.xml",
    "samsung1024_s6e3hc3_adapt_eyeprotect_data.xml": "samsung1024_s6e3hc3_srgb_eyeprotect_data.xml",
}

# build.prop keys restored to GT2 (value read from the GT2 file at run time)
PROP_KEYS = (
    "persist.brightness.apollo",
    "ro.oplus.display.brightness.min_settings.rm",
    "ro.oplus.display.brightness.ys",
    "ro.oplus.display.brightness.apollo.ys",
    "persist.oplus.display.surfaceflinger.screenshot.cwb",
    "persist.oplus.display.cwb.debug",
    "persist.vendor.oplus.display.cwb.debug",
    "persist.vendor.oplus.display.cwb.dump",
    "persist.oplus.display.regionsampling.animation",
    "persist.oplus.display.surfaceflinger.regionsampling.cwb",
)
PROP_DROP = (
    "persist.brightness.apollo.usehwc",
    "ro.oplus.display.brightness.normal_min_brightness",
    "persist.sys.feature.uhdr.support",
    "ro.display.brightness.new.animation",
)
# COS17 display props that have no GT2 counterpart: keep the donor value so the
# refresh-rate director behaves exactly as on the OnePlus 16 build.
# (port had minifps.normalize=false, a 155 leftover; donor ships true)
DONOR_PROPS = {
    "persist.oplus.display.minifps.normalize": "true",
    "persist.oplus.display.vrr.high.load.refresh.rate": "1",
    "persist.oplus.display.vrr.pdfr": "1",
    "sys.oplus.display.refreshrate_thread": "true",
}

# vendor/build.prop surfacelinger keys: the assembled tree's vendor partition is
# GT2 stock, so these are enforced only to undo leftovers from the old port
# (it had predict_hwc=1 and game_default_frame_rate_override=120).
VENDOR_PROP_KEYS = (
    "debug.sf.predict_hwc_composition_strategy",
    "ro.surface_flinger.game_default_frame_rate_override",
)

ADD_FEATURE = "oplus.software.display.colormode_standard_support"
DROP_FEATURE = "oplus.software.display.dual_sensor_support"
# Must stay OFF on GT2 (stock doesn't declare it): with it on,
# OplusFeatureColorMode's default resolves to mode 11 -> intent 303,
# unsupported by the GT2 composer -> system_server bootloop.
WCG2_FEATURE = "oplus.software.display.wcg_2.0_support"

# VRR re-tuning for the GT2 panel (D2 = COS17 schema, GT2 values)
VRR_NUM = {
    "timeout": 4000,
    "content_threshold": 60,
    "content_gap_ms": 200,
    "hw_nit_limit": 30,
}
# Keys the COS17 VRR parser REQUIRES: for absent keys optJSONArray()
# returns null, the bean setter is skipped, and
# OPlusSurfaceFlingerController.setRefreshInfoRecord() NPEs on
# Vector.size() (partial_refresh_ratios) -> system_server bootloop.
# Values are donor/old-port ones (GT2 A15 schema lacks these keys);
# anchor = a key of the flat item that must hold the restored key.
VRR_REQUIRED: dict[str, tuple[str, object]] = {
    "content_gap_loop_percent": ("touch_idle", 25),
    "histogram_enable": ("touch_idle", True),
    "hist_data_enable": ("touch_idle", False),
    "hist_sampler_interval": ("touch_idle", 2000),
    "hw_nit_lower_limit_dark": ("touch_idle", [30, 2000]),
    "hist_low_gray_ratio_dark": ("touch_idle", [1]),
    "hist_max_gray_ratio_dark": ("touch_idle", [1]),
    "hist_calc_low_bit_dark": ("touch_idle", [0]),
    "hist_calc_high_bit_dark": ("touch_idle", [0]),
    "hw_nit_limit_pwm": ("touch_idle", 30),
    "partial_refresh_ratios": ("vrr_info_record", ["30", "50", "70", "90", "99", "100"]),
    "game_dynamic_te_enable": ("", True),
}
VRR_RANGE_KEYS = {"sf_framerate_ranges", "frtc_framerate_ranges"}
SA_STRATEGY = [
    {"fps": 120, "list": ["30:120", "200:10", "300:5", "800:1"]},
    {"fps": 60, "list": ["30:60", "200:10", "300:5", "800:1"]},
]
RATE_RE = re.compile(r'((?:default)?rateId=")([0-9]+(?:-[0-9]+)*)(")')
STRATEGY_RE = re.compile(r"^(\d+):(\d+)$")


def sha8(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def copy_bytes(src: Path, dst: Path) -> str:
    if not src.is_file():
        raise SystemExit(f"missing source: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    old = dst.read_bytes() if dst.is_file() else None
    new = src.read_bytes()
    if old == new:
        return "unchanged"
    dst.write_bytes(new)
    dst.chmod(0o644)
    return "updated"


def parse_props(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            k, v = s.split("=", 1)
            out.setdefault(k, v)
    return out


def set_prop(text: str, key: str, value: str) -> tuple[str, str]:
    lines = text.splitlines()
    kept: list[str] = []
    found = False
    for line in lines:
        if line.strip().startswith(key + "="):
            if not found:
                kept.append(f"{key}={value}")
                found = True
            continue
        kept.append(line)
    if not found:
        kept.append(f"{key}={value}")
        return "\n".join(kept) + "\n", "added"
    new = "\n".join(kept) + "\n"
    return new, ("unchanged" if new == text else "updated")


def drop_prop(text: str, key: str) -> tuple[str, int]:
    out, n = [], 0
    for line in text.splitlines(True):
        if line.strip().startswith(key + "="):
            n += 1
            continue
        out.append(line)
    return "".join(out), n


def ensure_feature(text: str, key: str) -> tuple[str, str]:
    lines = text.splitlines(True)
    if any("oplus-feature" in l and f'name="{key}"' in l for l in lines):
        return text, "present"
    tag = f'    <oplus-feature name="{key}"/>\n'
    anchor = next(
        (l for l in lines if "oplus-feature" in l and "colormode_support" in l),
        None,
    )
    if anchor is None:
        raise SystemExit("display_features: no colormode_support anchor")
    return text.replace(anchor, anchor + tag if anchor.endswith("\n") else anchor + "\n" + tag, 1), "added"


def drop_feature(text: str, key: str) -> tuple[str, int]:
    out, n = [], 0
    for line in text.splitlines(True):
        if "oplus-feature" in line and f'name="{key}"' in line:
            n += 1
            continue
        out.append(line)
    return "".join(out), n


def prune_display_files(tree: Path, gt2: Path, dry: bool = False) -> list[str]:
    src = gt2 / "my_product/vendor/etc"
    keep = {p.name for p in src.iterdir()
            if p.is_file() and p.name.startswith(DISPLAY_PREFIXES)} | set(KEEP_EXTRA)
    dst = tree / "my_product/vendor/etc"
    removed = []
    if not dst.is_dir():
        return removed
    for f in sorted(dst.iterdir()):
        if not f.is_file():
            continue
        stale = (f.name.startswith(DISPLAY_PREFIXES) and f.name not in keep) or f.name in PRUNE_EXTRA
        if stale:
            if not dry:
                f.unlink()
            removed.append(f.name)
    return removed


def map_rate(m: re.Match[str]) -> str:
    parts = ["3" if p in {"4", "5", "6", "7", "8"} else p
             for p in m.group(2).split("-")]
    return m.group(1) + "-".join(parts) + m.group(3)


def rewrite_refresh(text: str) -> tuple[str, int]:
    count = 0

    def sub(m: re.Match[str]) -> str:
        nonlocal count
        new = map_rate(m)
        if new != m.group(0):
            count += 1
        return new

    return RATE_RE.sub(sub, text), count


def clamp_fps(obj: object) -> None:
    """Any scalar named Fps above the GT2 panel maximum becomes 120."""
    if isinstance(obj, dict):
        fps = obj.get("Fps")
        if isinstance(fps, int) and fps > 120:
            obj["Fps"] = 120
        for v in obj.values():
            clamp_fps(v)
    elif isinstance(obj, list):
        for v in obj:
            clamp_fps(v)


def fix_game_list(obj: object) -> None:
    """Clamp GameListV2 params and drop duplicate Fps values."""
    if isinstance(obj, dict):
        games = obj.get("GameListV2")
        if isinstance(games, list):
            for game in games:
                params = game.get("Param") if isinstance(game, dict) else None
                if not isinstance(params, list):
                    continue
                seen: set[int] = set()
                kept: list[dict] = []
                for p in params:
                    if not isinstance(p, dict):
                        continue
                    fps = p.get("Fps")
                    if isinstance(fps, int) and fps > 120:
                        p["Fps"] = 120
                    key = p.get("Fps")
                    if isinstance(key, int):
                        if key in seen:
                            continue
                        seen.add(key)
                    kept.append(p)
                game["Param"] = kept
        for v in obj.values():
            fix_game_list(v)
    elif isinstance(obj, list):
        for v in obj:
            fix_game_list(v)


def fix_strategies(obj: object) -> None:
    """Raise 120/30 Hz lu thresholds to the GT2 30-lux floor."""
    if isinstance(obj, dict):
        for k, v in list(obj.items()):
            if k == "backlight_strategy" and isinstance(v, list):
                for item in v:
                    if not isinstance(item, dict):
                        continue
                    lst = item.get("list")
                    if not isinstance(lst, list):
                        continue
                    fixed = []
                    for s in lst:
                        if not isinstance(s, str):
                            continue
                        m = STRATEGY_RE.match(s)
                        if m and int(m.group(1)) < 30 and m.group(2) in ("120", "30"):
                            s = f"30:{m.group(2)}"
                        fixed.append(s)
                    item["list"] = fixed
            else:
                fix_strategies(v)
    elif isinstance(obj, list):
        for v in obj:
            fix_strategies(v)


def fix_vrr(doc: list) -> tuple[list, list[str]]:
    changes: list[str] = []
    for item in doc:
        if not isinstance(item, dict):
            continue
        for key in list(item):
            if key in VRR_NUM and item[key] != VRR_NUM[key]:
                changes.append(f"{key} {item[key]} -> {VRR_NUM[key]}")
                item[key] = VRR_NUM[key]
            elif key == "sa_backlight_strategy" and item[key] != SA_STRATEGY:
                item[key] = json.loads(json.dumps(SA_STRATEGY))
                changes.append("sa_backlight_strategy -> GT2 (30 lux)")
    for key, (anchor, value) in VRR_REQUIRED.items():
        if any(isinstance(it, dict) and key in it for it in doc):
            continue
        target = None
        if anchor:
            target = next((it for it in doc
                           if isinstance(it, dict) and anchor in it), None)
        if target is None:
            doc.append({key: json.loads(json.dumps(value))})
        else:
            target[key] = json.loads(json.dumps(value))
        changes.append(f"restore required {key}")
    fix_game_list(doc)
    fix_strategies(doc)
    clamp_fps(doc)
    for item in doc:
        if isinstance(item, dict):
            for key in VRR_RANGE_KEYS:
                lst = item.get(key)
                if isinstance(lst, list):
                    out, seen = [], set()
                    for v in lst:
                        try:
                            n = int(v)
                        except (TypeError, ValueError):
                            out.append(v)
                            continue
                        n = min(n, 120)
                        if n in seen:
                            continue
                        seen.add(n)
                        out.append(str(n))
                    if out != lst:
                        item[key] = out
                        changes.append(f"{key} -> <=120")
    return doc, changes


def verify_tree(tree: Path, gt2: Path) -> None:
    """Assert the staged tree carries GT2 display data end to end."""
    for rel, src_rel in restore_pairs(gt2):
        if rel == "my_product/vendor/etc/display_brightness_config_samsung1024.xml":
            continue  # range attrs patched below; level rows compared separately
        if rel == "my_product/vendor/etc/display_apollo_list.xml":
            # stage97 deliberately patches PCC coefficients (Direct Backlight);
            # stage97 --check owns this file's correctness from here on.
            if (ROM / "v2/50_patches/display_apollo_list.xml.pre97").is_file():
                continue
        if (tree / rel).read_bytes() != (gt2 / src_rel).read_bytes():
            raise SystemExit(f"verify failed: {rel} != GT2 stock")
    _sam_rel = "my_product/vendor/etc/display_brightness_config_samsung1024.xml"
    _sam = (tree / _sam_rel).read_text(encoding="utf-8")
    _gt = (gt2 / _sam_rel).read_text(encoding="utf-8")
    if '<brightness_table max="10239" min="8">' not in _sam:
        raise SystemExit("verify failed: samsung1024 range attrs != min8/max10239")
    if re.findall(r"<level>[^<]+</level>", _sam) != re.findall(r"<level>[^<]+</level>", _gt):
        raise SystemExit("verify failed: samsung1024 level rows != GT2")

    props = parse_props(tree / "my_product/build.prop")
    gt2_props = parse_props(gt2 / "my_product/build.prop")
    for key in PROP_KEYS:
        if props.get(key) != gt2_props[key]:
            raise SystemExit(f"verify failed: {key}={props.get(key)!r} != {gt2_props[key]!r}")
    for key in PROP_DROP:
        if key in props:
            raise SystemExit(f"verify failed: {key} survived")
    for key, value in DONOR_PROPS.items():
        if props.get(key) != value:
            raise SystemExit(f"verify failed: {key}={props.get(key)!r} != donor {value!r}")

    vbp = tree / "vendor/build.prop"
    if vbp.is_file():
        vprops = parse_props(vbp)
        src = parse_props(gt2 / "vendor/build.prop")
        for key in VENDOR_PROP_KEYS:
            if key in src and vprops.get(key) != src[key]:
                raise SystemExit(f"verify failed: vendor {key}={vprops.get(key)!r} != {src[key]!r}")

    fx = (tree / "my_product/etc/permissions/oplus.product.display_features.xml").read_text(
        encoding="utf-8")
    if f'name="{ADD_FEATURE}"' not in fx:
        raise SystemExit(f"verify failed: {ADD_FEATURE} missing")
    if f'name="{DROP_FEATURE}"' in fx:
        raise SystemExit(f"verify failed: {DROP_FEATURE} still present")
    sfx = tree / "my_product/etc/permissions/oplus.product.display_system_features.xml"
    if sfx.is_file() and WCG2_FEATURE in sfx.read_text(encoding="utf-8"):
        raise SystemExit(f"verify failed: {WCG2_FEATURE} still present")

    doc = json.loads((tree / "my_product/etc/oplus_vrr_config.json").read_text(encoding="utf-8"))
    wrong = [v for v in re.findall(r'"Fps":\s*(\d+)', json.dumps(doc)) if int(v) > 120]
    if wrong:
        raise SystemExit(f"verify failed: vrr fps >120: {sorted(set(wrong))}")
    present = {k for it in doc if isinstance(it, dict) for k in it}
    for key in VRR_REQUIRED:
        if key not in present:
            raise SystemExit(f"verify failed: required vrr key missing: {key}")
    for item in doc:
        if isinstance(item, dict) and "sa_backlight_strategy" in item:
            if item["sa_backlight_strategy"] != SA_STRATEGY:
                raise SystemExit("verify failed: sa_backlight_strategy is not GT2")

    rr = (tree / "my_product/etc/refresh_rate_config.xml").read_text(encoding="utf-8")
    items = re.findall(r'<item [^>]*rateId="([0-9-]+)"', rr)
    bad = [x for x in items if any(f in {"4", "5", "6", "7", "8"} for f in x.split("-"))]
    if bad:
        raise SystemExit(f"verify failed: refresh ids >120 remain: {bad[:5]}")

    ext = tree / "my_product/etc/extension/config_product_com.android.providers.settings.xml"
    if ext.is_file() and 'oplus_customize_screen_resolution_adjust" value="1"' not in ext.read_text(
            encoding="utf-8"):
        raise SystemExit("verify failed: smart resolution default is not 1")

    ep = tree / "my_product/vendor/etc/EyeProtect"
    for dst_name, src_name in EYEPROTECT_MAP.items():
        if (ep / dst_name).read_bytes() != (gt2 / "odm/etc" / src_name).read_bytes():
            raise SystemExit(f"verify failed: EyeProtect {dst_name} != {src_name}")

    dst_etc = tree / "my_product/vendor/etc"
    keep = {p.name for p in (gt2 / "my_product/vendor/etc").iterdir()
            if p.is_file() and p.name.startswith(DISPLAY_PREFIXES)} | set(KEEP_EXTRA)
    stale = [f.name for f in dst_etc.iterdir()
             if f.is_file() and ((f.name.startswith(DISPLAY_PREFIXES) and f.name not in keep)
                                 or f.name in PRUNE_EXTRA)]
    if stale:
        raise SystemExit(f"verify failed: donor panel files remain: {stale[:5]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", type=Path, default=DEFAULT_TREE)
    ap.add_argument("--gt2", type=Path, default=DEFAULT_GT2)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true",
                    help="verify an already-staged tree, never write")
    args = ap.parse_args()
    tree = args.tree.resolve()
    gt2 = args.gt2.resolve()
    dry = args.dry_run or args.check

    if not tree.is_dir():
        raise SystemExit(f"tree not found: {tree}\nRun stage 10 (base assembly) first.")
    if not gt2.is_dir():
        raise SystemExit(f"GT2 stock tree not found: {gt2}")

    changes: list[str] = []

    # 1) panel files: prune donor leftovers, restore GT2 bytes
    for name in prune_display_files(tree, gt2, dry):
        changes.append(f"removed donor panel file {name}")
    for rel, src_rel in restore_pairs(gt2):
        src = gt2 / src_rel
        dst = tree / rel
        if dry:
            same = dst.is_file() and dst.read_bytes() == src.read_bytes()
            if not same:
                changes.append(f"{rel} <- GT2 ({'missing' if not dst.is_file() else 'differs'})")
            continue
        action = copy_bytes(src, dst)
        if action != "unchanged":
            changes.append(f"{rel} <- GT2 ({action})")

    # 1b) slider range on the GT2 panel table: min level 8 (visible floor,
    # validated on device), manual max extended to the HBM top level
    # 10239 (789 nits; was capped at 8191/501 nits). Level->nit rows stay
    # byte-identical to GT2 (gamma preserved).
    sam = tree / "my_product/vendor/etc/display_brightness_config_samsung1024.xml"
    if sam.is_file():
        txt = sam.read_text(encoding="utf-8")
        new = txt.replace('<brightness_table max="8191" min="4">',
                          '<brightness_table max="10239" min="8">')
        if new != txt:
            changes.append("samsung1024 brightness_table min=8 max=10239")
            if not dry:
                sam.write_text(new, encoding="utf-8")

    # 2) EyeProtect: GT2 data on the COS17 path
    ep_dst = tree / "my_product/vendor/etc/EyeProtect"
    want = set(EYEPROTECT_MAP)
    if ep_dst.is_dir():
        for f in sorted(ep_dst.iterdir()):
            if f.is_file() and f.name.endswith("eyeprotect_data.xml") and f.name not in want:
                if not dry:
                    f.unlink()
                changes.append(f"removed stale EyeProtect {f.name}")
    for dst_name, src_name in EYEPROTECT_MAP.items():
        src = gt2 / "odm/etc" / src_name
        dst = ep_dst / dst_name
        if args.check:
            if not dst.is_file() or dst.read_bytes() != src.read_bytes():
                raise SystemExit(f"check failed: EyeProtect {dst_name}")
            continue
        if dry:
            if not dst.is_file() or dst.read_bytes() != src.read_bytes():
                changes.append(f"EyeProtect {dst_name} <- {src_name}"
                               f" ({'missing' if not dst.is_file() else 'differs'})")
            continue
        action = copy_bytes(src, dst)
        if action != "unchanged":
            changes.append(f"EyeProtect {dst_name} <- {src_name}")

    # 3) props
    bp = tree / "my_product/build.prop"
    if not bp.is_file():
        raise SystemExit(f"missing {bp}")
    gt2_props = parse_props(gt2 / "my_product/build.prop")
    text = bp.read_text(encoding="utf-8")
    for key in PROP_KEYS:
        if key not in gt2_props:
            raise SystemExit(f"GT2 build.prop has no {key}")
        new, action = set_prop(text, key, gt2_props[key])
        if action != "unchanged":
            changes.append(f"prop {key}={gt2_props[key]} ({action})")
            text = new
    for key in PROP_DROP:
        new, n = drop_prop(text, key)
        if n:
            changes.append(f"prop -{key} ({n})")
            text = new
    for key, value in DONOR_PROPS.items():
        new, action = set_prop(text, key, value)
        if action != "unchanged":
            changes.append(f"prop {key}={value} (donor, {action})")
            text = new
    if not args.check and text != bp.read_text(encoding="utf-8") and not dry:
        bp.write_text(text, encoding="utf-8")

    # 3b) vendor/build.prop SurfaceFlinger keys (GT2 stock value)
    vbp = tree / "vendor/build.prop"
    if vbp.is_file():
        vprops = parse_props(vbp)
        src = parse_props(gt2 / "vendor/build.prop")
        vtext = vbp.read_text(encoding="utf-8")
        for key in VENDOR_PROP_KEYS:
            if key not in src:
                continue
            if vprops.get(key) == src[key]:
                continue
            vtext, _ = set_prop(vtext, key, src[key])
            changes.append(f"vendor prop {key}={src[key]} (GT2)")
        if not args.check and not dry and vtext != vbp.read_text(encoding="utf-8"):
            vbp.write_text(vtext, encoding="utf-8")

    # 4) VRR config (COS17 schema, GT2 values)
    vrr = tree / "my_product/etc/oplus_vrr_config.json"
    if not vrr.is_file():
        raise SystemExit(f"missing {vrr}")
    raw = vrr.read_text(encoding="utf-8")
    doc = json.loads(raw)
    doc, vrr_changes = fix_vrr(doc)
    pretty = json.dumps(doc, indent=4, ensure_ascii=False) + "\n"
    if vrr_changes or pretty != raw:
        changes.extend(f"vrr: {c}" for c in vrr_changes or ["formatting"])
        if not args.check and not dry:
            vrr.write_text(pretty, encoding="utf-8")

    # 5) refresh rate ids
    rr = tree / "my_product/etc/refresh_rate_config.xml"
    if not rr.is_file():
        raise SystemExit(f"missing {rr}")
    rr_raw = rr.read_text(encoding="utf-8")
    rr_new, n = rewrite_refresh(rr_raw)
    if n:
        changes.append(f"refresh_rate_config: {n} rate ids >120 -> 120")
        if not args.check and not dry:
            rr.write_text(rr_new, encoding="utf-8")

    # 6) color mode flags
    fx = tree / "my_product/etc/permissions/oplus.product.display_features.xml"
    if not fx.is_file():
        raise SystemExit(f"missing {fx}")
    fx_raw = fx.read_text(encoding="utf-8")
    fx_new, added = ensure_feature(fx_raw, ADD_FEATURE)
    if added == "added":
        changes.append(f"feature +{ADD_FEATURE}")
    fx_new, removed = drop_feature(fx_new, DROP_FEATURE)
    if removed:
        changes.append(f"feature -{DROP_FEATURE} ({removed})")
    if not args.check and not dry and fx_new != fx_raw:
        fx.write_text(fx_new, encoding="utf-8")

    # 6b) wcg_2.0_support OFF (see WCG2_FEATURE note above)
    sfx = tree / "my_product/etc/permissions/oplus.product.display_system_features.xml"
    if sfx.is_file():
        sfx_raw = sfx.read_text(encoding="utf-8")
        sfx_new = "".join(l for l in sfx_raw.splitlines(True) if WCG2_FEATURE not in l)
        if sfx_new != sfx_raw:
            changes.append(f"feature -{WCG2_FEATURE} (default color-mode branch)")
            if not args.check and not dry:
                sfx.write_text(sfx_new, encoding="utf-8")

    # 7) resolution: GT2 geometry + smart resolution default ON (D1)
    ext = tree / "my_product/etc/extension/config_product_com.android.providers.settings.xml"
    if ext.is_file():
        ext_raw = ext.read_text(encoding="utf-8")
        ext_new = re.sub(
            r'(<settings_item name="oplus_customize_screen_resolution_adjust" value=")(\d+)(")',
            r"\g<1>1\g<3>",
            ext_raw,
        )
        if ext_new != ext_raw:
            changes.append("smart resolution default -> 1")
            if not args.check and not dry:
                ext.write_text(ext_new, encoding="utf-8")

    # ---- verification -----------------------------------------------------
    if args.check or not dry:
        verify_tree(tree, gt2)

    print("== stage30_display ==")
    print(f"tree: {tree}")
    print(f"gt2 : {gt2}")
    for c in changes or ["no changes (already GT2-aligned)"]:
        print(" -", c)
    print("\nreference hashes (GT2 stock):")
    print(f"  samsung1024 {sha8(gt2 / 'my_product/vendor/etc/display_brightness_config_samsung1024.xml')}"
          f" · multimedia {sha8(gt2 / 'my_product/vendor/etc/multimedia_display_feature_config.xml')}"
          f" · common {sha8(gt2 / 'system_ext/etc/display_brightness_config_common.xml')}")
    if dry:
        print("(dry-run: nothing written)")
    print("\nVerify on device after repack/flash:")
    print("  dumpsys SurfaceFlinger | grep -i 'refresh\\|mode'   # 60/90/120 only")
    print("  settings get secure oplus_customize_screen_resolution_adjust  # -> 1")
    print("  getprop persist.brightness.apollo                    # -> 1")
    print("  grep -c 'min=\"827\"' /my_product/vendor/etc/"
          "display_brightness_config_samsung1024.xml         # -> 0")


if __name__ == "__main__":
    main()
