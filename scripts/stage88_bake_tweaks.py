#!/usr/bin/env python3
"""Stage 88 — bake the GT2Pro tweaks (ex-KSU-module v1.46) into the ROM.

Replaces the tweaks KernelSU module at boot time (slow post-fs-data
mounts, pm-install at boot, LSPosed hook init) with ROM-owned pieces:

 1. WLAN/BT-coex: WCNSS_qcom_cfg.ini normalization (5GHz indoor SoftAP
    + BT coex keys) baked into the vendor qca6490 ini copies. The etc/
    copy already carries the keys; the firmware/ copy gets them too.
    (Existing devices keep the one-time persist-ini patch from the
    slim module's post-fs-data.sh.)
 2. gt2pro_flashd (dual PM8350C flash daemon): binary +
    system_ext/etc/init/gt2pro_flashd.rc init service.
 3. Gemini corner-swipe + super-size sync + carrier cleanup + scheduler
    tweaks: system_ext/bin/gt2pro_runtime.sh oneshot init service.
 4. DPI persist watcher + reboot relay: the slim module service.sh
    loop as system_ext/bin/gt2pro_dpi_watch.sh init service
    (flashd/Audiox launches removed - ROM init owns them now).
 5. GT2ProTweaks.apk (LSPosed app, FP hooks removed at source):
    priv-app in system_ext. Enable its scopes in LSPosed manually;
    Dolby DAX redirection (AudioEffectCenter) runs through it because
    the effectcenter apk is android.uid.system-signed and therefore
    cannot be re-signed/dex-patched in the ROM.
 6. my_region oplus_carrier_config.xml (empty carrier config).
 7. Props from the module's system.prop: appended only where missing
    (density/Dalvik/brand/series already present in the ROM tree;
    ro.product.authentication deliberately kept at the ROM cert value).

Fingerprint/overlay machinery from the module is NOT baked (stage87/
stage89 own FP policy in-ROM; overlay config files already match the
ROM tree except the two additive files above).

Usage:
    python3 v2/scripts/stage88_bake_tweaks.py [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
BAKE_SRC = ROM / "v2/50_patches/bake_src"
MODULE = ROM / "work/gt2pro_tweaks_ksu/module"
BT = ROM / "tools/android-build/build-tools/35.0.1/android-15"
APKSIGNER = BT / "apksigner"

INI_TARGETS = [
    TREE / "odm/vendor/etc/wifi/WCNSS_qcom_cfg.ini",
    TREE / "vendor/etc/wifi/qca6490/WCNSS_qcom_cfg.ini",
    TREE / "vendor/firmware/wlan/qca_cld/qca6490/WCNSS_qcom_cfg.ini",
]
INI_VERSION_HDR = "#OplusVersion=2099123103"
INI_DROP_KEYS = {
    "gChannelBondingMode24GHz",
    "gindoor_channel_support",
    "g_mark_sap_indoor_as_disable",
    "sta_sap_scc_on_indoor_chan",
    "gSapPreferredChanLocation",
    "gSapAllowAllChannel",
    "etsi13_srd_chan_in_master_mode",
    "gRuntimePM",
    "gRuntimePMDelay",
    "gEnableModulatedDTIM",
    "gMaxLIModulatedDTIM",
    "enable_mod_dtim_on_system_suspend",
    "bcast_twt",
    "enable_twt",
    "gNeighborLookupThreshold",
    "gper_roam_enabled",
    "gper_roam_low_rate_th",
    "gEnableNUDTracking",
}
INI_APPEND = [
    "gChannelBondingMode24GHz=0",
    "gindoor_channel_support=1",
    "g_mark_sap_indoor_as_disable=0",
    "sta_sap_scc_on_indoor_chan=1",
    "gSapPreferredChanLocation=0",
    "gSapAllowAllChannel=1",
    "etsi13_srd_chan_in_master_mode=7",
    "gRuntimePM=2",
    "gRuntimePMDelay=5000",
    "gEnableModulatedDTIM=1",
    "gMaxLIModulatedDTIM=1",
    "enable_mod_dtim_on_system_suspend=0",
    "bcast_twt=0",
    "enable_twt=0",
    "gNeighborLookupThreshold=82",
    "gper_roam_enabled=0",
    "gper_roam_low_rate_th=50",
    "gEnableNUDTracking=0",
    "END",
]

FS_LINES = [
    "/bin/gt2pro_flashd 0 2000 0755",
    "/bin/gt2pro_flashd.sh 0 2000 0755",
    "/bin/gt2pro_runtime.sh 0 2000 0755",
    "/bin/gt2pro_dpi_watch.sh 0 2000 0755",
    "/etc/init/gt2pro_flashd.rc 0 0 0644",
    "/etc/init/gt2pro_runtime.rc 0 0 0644",
    "/etc/init/gt2pro_dpi_watch.rc 0 0 0644",
    "/priv-app/GT2ProTweaks 0 0 0755",
    "/priv-app/GT2ProTweaks/GT2ProTweaks.apk 0 0 0644",
]
FC_LINES = [
    "/bin/gt2pro_flashd u:object_r:system_file:s0",
    "/bin/gt2pro_flashd\\.sh u:object_r:system_file:s0",
    "/bin/gt2pro_runtime\\.sh u:object_r:system_file:s0",
    "/bin/gt2pro_dpi_watch\\.sh u:object_r:system_file:s0",
    "/etc/init/gt2pro_flashd\\.rc u:object_r:system_file:s0",
    "/etc/init/gt2pro_runtime\\.rc u:object_r:system_file:s0",
    "/etc/init/gt2pro_dpi_watch\\.rc u:object_r:system_file:s0",
    "/priv-app/GT2ProTweaks u:object_r:system_file:s0",
    "/priv-app/GT2ProTweaks/GT2ProTweaks\\.apk u:object_r:system_file:s0",
]

# module system.prop key -> ROM build.prop that should carry it
PROP_TARGETS = {
    "ro.density.screenzoom.fdh": "my_product/build.prop",
    "ro.density.screenzoom.qdh": "my_product/build.prop",
    "ro.oplus.display.density.screenzoom.fdh": "my_product/build.prop",
    "ro.oplus.display.density.screenzoom.qdh": "my_product/build.prop",
    "ro.oplus.product.series": "my_product/build.prop",
    "ro.oplus.image.system_ext.brand": "system_ext/etc/build.prop",
}
PROP_SKIP = {"ro.product.authentication"}  # ROM cert value kept on purpose


def _drop_ini_line(ln: str) -> bool:
    s = ln.strip()
    if s.startswith("#OplusVersion=") or s == "END":
        return True
    if "=" in s and not s.startswith("#"):
        return s.split("=", 1)[0].strip() in INI_DROP_KEYS
    return False


def patch_ini(path: Path) -> str:
    if not path.is_file():
        return "missing (skipped)"
    raw = path.read_bytes().decode("utf-8", "replace")
    lines = [ln.rstrip("\r") for ln in raw.splitlines()]
    kept = [ln for ln in lines if not _drop_ini_line(ln)]
    out = f"{INI_VERSION_HDR}\n" + "\n".join(kept + INI_APPEND) + "\n"
    if out == raw.replace("\r\n", "\n") or out == raw:
        return "already patched"
    path.write_text(out, encoding="utf-8")
    return "patched"


def ini_ok(path: Path) -> bool:
    if not path.is_file():
        return False
    txt = path.read_text(encoding="utf-8", errors="replace")
    lines = {ln.strip() for ln in txt.splitlines()}
    return INI_VERSION_HDR in lines and all(k in lines for k in INI_APPEND)


def derive_dpi_watch() -> str:
    src = (MODULE / "service.sh").read_text(encoding="utf-8")
    flashd_block = '''FLASHD_BIN="$MODDIR/system_ext/bin/gt2pro_flashd"
chmod 0755 "$FLASHD_BIN" >/dev/null 2>&1 || true
if [ -x "$FLASHD_BIN" ] && ! pidof gt2pro_flashd >/dev/null 2>&1; then
    "$FLASHD_BIN" </dev/null >/dev/null 2>&1 &
fi
am startservice -n com.oplus.audio.effectcenter/.service.AudioxService >/dev/null 2>&1 || true
'''
    assert flashd_block in src, "service.sh flashd block changed - review derive logic"
    src = src.replace(flashd_block,
                      "# gt2pro_flashd + AudioxService are ROM init services (stage88).\n")
    header = ("# GT2Pro ROM DPI-persist watcher (init service, stage88 bake).\n"
              "# Derived from the slim v1.46 module service.sh: same DPI/reboot\n"
              "# relay loop, minus module-era flashd/Audiox launches.\n")
    return header + src


def ensure_lines(path: Path, lines: list[str]) -> list[str]:
    txt = path.read_text(encoding="utf-8") if path.is_file() else ""
    have = txt.splitlines()
    added = []
    for ln in lines:
        key = ln.split(" ")[0]
        if not any(h.startswith(key + " ") or h == key for h in have):
            have.append(ln)
            added.append(ln)
    if added:
        path.write_text("\n".join(have) + "\n", encoding="utf-8")
    return added


def bake_props() -> list[str]:
    notes = []
    mod_props = {}
    for ln in (MODULE / "system.prop").read_text(encoding="utf-8").splitlines():
        ln = ln.strip()
        if ln and not ln.startswith("#") and "=" in ln:
            k, v = ln.split("=", 1)
            mod_props[k.strip()] = v.strip()
    for key, val in mod_props.items():
        if key in PROP_SKIP:
            notes.append(f"skip {key} (ROM value kept intentionally)")
            continue
        if key.startswith("dalvik.vm.") or key.startswith("vendor.oplus.dalvik.vm."):
            target = TREE / "vendor/build.prop"
        elif key in PROP_TARGETS:
            target = TREE / PROP_TARGETS[key]
        else:
            notes.append(f"unmapped prop {key} (skipped)")
            continue
        txt = target.read_text(encoding="utf-8", errors="replace") \
            if target.is_file() else ""
        if any(ln.startswith(f"{key}=") for ln in txt.splitlines()):
            notes.append(f"present {key} in {target.relative_to(TREE)}")
        else:
            with target.open("a", encoding="utf-8") as fh:
                fh.write(f"{key}={val}\n")
            notes.append(f"added {key}={val} to {target.relative_to(TREE)}")
    return notes


RC_FLASHD = """service gt2pro_flashd /system/bin/sh /system_ext/bin/gt2pro_flashd.sh
    class core
    user root
    group root
    seclabel u:r:shell:s0
    disabled

on property:sys.boot_completed=1
    start gt2pro_flashd
"""
RC_RUNTIME = """service gt2pro_runtime /system/bin/sh /system_ext/bin/gt2pro_runtime.sh
    class core
    user root
    group root
    seclabel u:r:shell:s0
    disabled
    oneshot

on property:sys.boot_completed=1
    start gt2pro_runtime
"""
RC_DPI = """service gt2pro_dpi_watch /system/bin/sh /system_ext/bin/gt2pro_dpi_watch.sh
    class core
    user root
    group root
    seclabel u:r:shell:s0
    disabled

on property:sys.boot_completed=1
    start gt2pro_dpi_watch
"""


def write_if_changed(path: Path, data: bytes, mode: int) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.read_bytes() == data:
        return "unchanged"
    path.write_bytes(data)
    os.chmod(path, mode)
    return "written"


def build() -> None:
    print("== WCNSS ini (network/BT coex) ==")
    for ini in INI_TARGETS:
        print(f"  {ini.relative_to(ROM)}: {patch_ini(ini)}")

    print("== binaries / scripts / configs ==")
    flashd_src = BAKE_SRC / "gt2pro_flashd"
    assert flashd_src.is_file(), f"missing {flashd_src}"
    print("  flashd:", write_if_changed(
        TREE / "system_ext/bin/gt2pro_flashd", flashd_src.read_bytes(), 0o755))
    # init cannot execv the binary directly (system_file has no shell
    # entrypoint; dmesg: cannot execv ... Permission denied). The sh
    # wrapper (shell_exec entrypoint, supersize.rc pattern) execs it
    # from inside the shell domain, which manual launch proved works.
    print("  gt2pro_flashd.sh:", write_if_changed(
        TREE / "system_ext/bin/gt2pro_flashd.sh",
        b"#!/system/bin/sh\nexec /system_ext/bin/gt2pro_flashd\n", 0o755))

    carrier_src = BAKE_SRC / "oplus_carrier_config.xml"
    assert carrier_src.is_file(), f"missing {carrier_src}"
    print("  carrier_config:", write_if_changed(
        TREE / "my_region/etc/extension/oplus_carrier_config.xml",
        carrier_src.read_bytes(), 0o644))

    tweaks_apk = MODULE / "GT2ProTweaks.apk"
    assert tweaks_apk.is_file(), f"missing {tweaks_apk} - run build.sh first"
    print("  priv-app GT2ProTweaks.apk:", write_if_changed(
        TREE / "system_ext/priv-app/GT2ProTweaks/GT2ProTweaks.apk",
        tweaks_apk.read_bytes(), 0o644))

    runtime_src = BAKE_SRC / "gt2pro_runtime.sh"
    assert runtime_src.is_file(), f"missing {runtime_src}"
    print("  gt2pro_runtime.sh:", write_if_changed(
        TREE / "system_ext/bin/gt2pro_runtime.sh",
        runtime_src.read_bytes(), 0o755))
    print("  gt2pro_dpi_watch.sh:", write_if_changed(
        TREE / "system_ext/bin/gt2pro_dpi_watch.sh",
        derive_dpi_watch().encode(), 0o755))

    for name, content in (("gt2pro_flashd.rc", RC_FLASHD),
                          ("gt2pro_runtime.rc", RC_RUNTIME),
                          ("gt2pro_dpi_watch.rc", RC_DPI)):
        print(f"  {name}:", write_if_changed(
            TREE / f"system_ext/etc/init/{name}", content.encode(), 0o644))

    print("== fs_config / file_contexts entries ==")
    for rel, lines in (("system_ext_fs_config", FS_LINES),
                       ("system_ext_file_contexts", FC_LINES)):
        cfg = TREE / "config" / rel
        added = ensure_lines(cfg, lines)
        print(f"  {rel}: +{len(added)} entries")

    print("== props ==")
    for note in bake_props():
        print(f"  {note}")


def check_ini() -> None:
    for ini in INI_TARGETS:
        if ini.is_file():
            assert ini_ok(ini), f"WCNSS ini not fully patched: {ini}"


def check(ini_only: bool = False) -> None:
    check_ini()
    if ini_only:
        print("check OK: WCNSS inis patched and verified (--ini-only)")
        return
    flashd = TREE / "system_ext/bin/gt2pro_flashd"
    assert flashd.is_file() and flashd.read_bytes() == \
        (BAKE_SRC / "gt2pro_flashd").read_bytes(), "flashd mismatch"
    assert (TREE / "my_region/etc/extension/oplus_carrier_config.xml").is_file()
    assert (TREE / "system_ext/bin/gt2pro_runtime.sh").is_file()
    assert (TREE / "system_ext/bin/gt2pro_dpi_watch.sh").is_file()
    for rc in ("gt2pro_flashd.rc", "gt2pro_runtime.rc", "gt2pro_dpi_watch.rc"):
        assert (TREE / f"system_ext/etc/init/{rc}").is_file(), rc
    apk = TREE / "system_ext/priv-app/GT2ProTweaks/GT2ProTweaks.apk"
    if apk.is_file():
        assert hashlib.sha256(apk.read_bytes()).digest() == \
            hashlib.sha256((MODULE / "GT2ProTweaks.apk").read_bytes()).digest(), \
            "priv-app apk differs from built module apk"
        res = subprocess.run([str(APKSIGNER), "verify", str(apk)],
                             capture_output=True, text=True)
        assert res.returncode == 0, "priv-app tweaks apk signature invalid"
    else:
        # stage117 deliberately removed the GT2ProTweaks priv-app (superseded
        # by the ColorLab hub); its --check owns the removal correctness.
        assert not (TREE / "system_ext/priv-app/GT2ProTweaks").exists(), \
            "priv-app dir exists without apk — clean it up or rerun stage88"
        print("note: GT2ProTweaks priv-app intentionally absent (superseded "
              "by ColorLab, see stage117)")
    for rel, lines in (("system_ext_fs_config", FS_LINES),
                       ("system_ext_file_contexts", FC_LINES)):
        txt = (TREE / "config" / rel).read_text(encoding="utf-8")
        for ln in lines:
            head = ln.split(" ")[0]
            if "GT2ProTweaks" in head and not apk.is_file():
                continue  # stage117 removed the priv-app and its config lines
            assert head in txt, f"{rel} missing {ln}"
    print("check OK: ini patched, flashd/carrier/runtime/dpi-watch/rcs baked, "
          + ("priv-app apk present+signed" if apk.is_file()
             else "priv-app absent (superseded by ColorLab)") + ", fs entries present")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--ini-only", action="store_true",
                    help="only patch/check WCNSS_qcom_cfg.ini (preserves stage117)")
    args = ap.parse_args()
    print("== stage88_bake_tweaks ==")
    if args.check:
        check(ini_only=args.ini_only)
        return
    if args.ini_only:
        for ini in INI_TARGETS:
            print(f"  ini {ini.relative_to(ROM)}: {patch_ini(ini)}")
        check(ini_only=True)
        return
    build()
    check()
    state_path = ROM / "v2/STATE.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["stages"]["88_bake_tweaks"] = (
        "done (WCNSS ini 5G/BT-coex keys baked in vendor qca6490 inis; "
        "gt2pro_flashd + init rc; gt2pro_runtime oneshot (Gemini/super/"
        "carrier/sched) + gt2pro_dpi_watch long-running init services; "
        "GT2ProTweaks.apk priv-app (slim, FP-free) + carrier_config; "
        "fs_config/file_contexts entries; module props verified present)")
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


if __name__ == "__main__":
    main()
