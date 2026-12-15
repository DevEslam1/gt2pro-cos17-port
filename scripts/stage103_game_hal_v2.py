#!/usr/bin/env python3
"""Stage 103 — game HAL V2 + gameinference + OPlus vibrator transplant.

Fixes the COS17 battery/game feature breakage on the GT2 Pro port:

  * vendor.oplus.hardware.gameopt : V1 -> V2 service (+ V2/hummingbird/
    performance-V1 client libs, libosensenativeproxy_client, libtinyxml2).
    The donor framework gates every notifyCommon*/registerCallback call
    behind checkVersionAtLeast(2) (REMOTE_VER_V2), so with the V1 service
    those features were silently skipped.
  * vendor.oplus.hardware.performance : service binary -> V5
    (performance-V1..V5 NDK libs planted), manifest version 1 -> 5.
  * vendor.oplus.hardware.gameinference : donor service planted (was
    missing entirely). Without it ColorX SR / frame interpolation fails
    ("get gameinference service failed"). Requires the new SELinux types
    in vendor_sepolicy (hal_gameinference_default etc.) — appended below.
  * vendor.oplus.hardware.vibrator (AIDL): donor service planted as the
    sole android.hardware.vibrator IVibrator/default provider (the GT2
    vendor.qti vibrator service is disabled to avoid a duplicate
    IVibrator/default registration). Richtap V2 / oplusvibrator V2 libs,
    vibrator_effect.json + 8116 effect bins, vibrator-default.rc/manifest.

Battery/charger needs NO change: the planted charger V12 HAL is healthy,
smart/AI charge stays off (GT2 kernel lacks ai_cv_curve/ai_cv_fc_thresh)
and wireless charging stays off (no such hardware).

Also repairs a pre-existing SELinux inconsistency: the shipped
odm/etc/selinux/precompiled_sepolicy (+ its .sha256 side files) did NOT
match the plat/system_ext/product CILs in the tree (GT2-era hashes), so
the precompiled policy was silently rejected at boot and secpolicyd had
to recompile from CIL. This stage rebuilds precompiled_sepolicy{,_debug}
from the tree CILs with secilc and rewrites every hash file using the
real Android algorithm, sha256(cil || mapping/202604.cil):

  plat        : plat_sepolicy.cil          + system mapping/202604.cil
  system_ext  : system_ext_sepolicy.cil    + own mapping/202604.cil
  product     : product_sepolicy.cil       + own mapping/202604.cil
(debug variants use the *_debug.cil files with the same recipe.)

Inputs (donor extracts already on this machine):
  /tmp/opencode/donor_odm/*            service binaries
  /tmp/opencode/donor_libs{,2}/*       NDK/client libs
  /tmp/opencode/op16_odm/odm.img       donor odm (manifests, rc, vibrator fx)
  v2/10_donor/images/system.img        donor plat_sepolicy.cil + mapping
  /tmp/opencode/secilc_pkg/usr/bin/secilc   (or $SECILC / PATH secilc)

Run:  python3 v2/scripts/stage103_game_hal_v2.py
Then: python3 v2/scripts/stage90_package.py --parts odm,vendor,system_ext,product
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
TREE = ROM / "v2/30_tree"
ODM = TREE / "odm"
VENDOR = TREE / "vendor"
DUMP = ROM / "tools/bin/dump.erofs"
DONOR_ODM_IMG = Path("/tmp/opencode/op16_odm/odm.img")
DONOR_SYS_IMG = ROM / "v2/10_donor/images/system.img"
DONOR_BIN = Path("/tmp/opencode/donor_odm")
DONOR_LIBS = [Path("/tmp/opencode/donor_libs"), Path("/tmp/opencode/donor_libs2")]
SECILC = os.environ.get("SECILC") or str(Path("/tmp/opencode/secilc_pkg/usr/bin/secilc")) \
    if Path("/tmp/opencode/secilc_pkg/usr/bin/secilc").exists() else shutil.which("secilc")


def run(cmd: list[str]) -> Path:
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode != 0:
        sys.stderr.write(res.stderr.decode(errors="ignore")[-4000:])
        raise SystemExit(f"command failed ({res.returncode}): {' '.join(cmd)}")
    return Path(cmd[-1]) if False else Path()


def extract(img: Path, erofs_path: str, dst: Path) -> Path:
    """dump.erofs --cat <path> <img> > dst"""
    res = subprocess.run([str(DUMP), "--cat", f"--path={erofs_path}", str(img)],
                         capture_output=True)
    if res.returncode != 0 or not res.stdout:
        raise SystemExit(f"cannot extract {erofs_path} from {img}: rc={res.returncode} out={len(res.stdout)}B")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(res.stdout)
    return dst


def ls_names(img: Path, erofs_dir: str) -> list[str]:
    res = subprocess.run([str(DUMP), "--ls", f"--path={erofs_dir}", str(img)],
                         capture_output=True, text=True)
    names = []
    for line in res.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0].isdigit() and parts[1] == "1":
            names.append(parts[-1])
    return names


def copy_lib(name: str, dest_dir: Path) -> Path:
    for d in DONOR_LIBS:
        src = d / name
        if src.is_file() and src.stat().st_size > 0:
            shutil.copy2(src, dest_dir / name)
            return dest_dir / name
    raise SystemExit(f"donor lib missing: {name}")


def append_once(path: Path, marker: str, lines: list[str]) -> None:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if marker in text:
        print(f"  [skip] {path.name} already has {marker}")
        return
    with path.open("a", encoding="utf-8") as fh:
        fh.write("\n" + "\n".join(lines) + "\n")
    print(f"  [add ] {len(lines)} lines -> {path.relative_to(ROM)}")


def put_config(part: str, entries: dict[str, str], fname: str) -> None:
    """entries: key -> full line. Upsert into v2/30_tree/config/<part>_<fname>."""
    cfg = TREE / "config" / f"{part}_{fname}"
    existing = {}
    order: list[str] = []
    if cfg.is_file():
        for line in cfg.read_text(encoding="utf-8", errors="ignore").splitlines():
            key = line.split(None, 1)[0] if line.strip() and not line.startswith("#") else None
            if key:
                existing[key] = line
                order.append(key)
    changed = False
    for key, line in entries.items():
        if existing.get(key) != line:
            existing[key] = line
            if key not in order:
                order.append(key)
            changed = True
    if changed:
        cfg.write_text("\n".join(existing[k] for k in order) + "\n", encoding="utf-8")
        print(f"  [cfg ] {cfg.name}: upserted {len(entries)} entries")


def drop_config_lines(part: str, fname: str, needle: str) -> None:
    cfg = TREE / "config" / f"{part}_{fname}"
    if not cfg.is_file():
        return
    lines = cfg.read_text(encoding="utf-8", errors="ignore").splitlines()
    kept = [ln for ln in lines if needle not in ln]
    if len(kept) != len(lines):
        cfg.write_text("\n".join(kept) + "\n", encoding="utf-8")
        print(f"  [cfg ] {cfg.name}: dropped {len(lines)-len(kept)} lines matching {needle}")


def esc(p: str) -> str:
    import re
    return re.sub(r"([.+*?^$()\[\]{}|\\])", r"\\\1", p)


GAMEINFERENCE_BLOCK = r"""
;; BEGIN stage103 gameinference (donor hal_gameinference_default.te, _32_0)
(type hal_gameinference_service)
(roletype object_r hal_gameinference_service)
(type hal_gameinference_default)
(roletype object_r hal_gameinference_default)
(type hal_gameinference_default_exec)
(roletype object_r hal_gameinference_default_exec)
(typeattributeset hal_gameinference (hal_gameinference_default))
(typeattributeset hal_gameinference_server (hal_gameinference_default))
(typeattributeset domain (hal_gameinference_default))
(typeattributeset file_type (hal_gameinference_default_exec))
(typeattributeset exec_type (hal_gameinference_default_exec))
(typeattributeset halserverdomain (hal_gameinference_default))
(typeattributeset halclientdomain (hal_gameinference_default))
(typeattributeset hal_graphics_allocator_client (hal_gameinference_default))
(typeattributeset vendor_hal_perf_client (hal_gameinference_default))
(typeattributeset service_manager_type (hal_gameinference_service))
(typeattributeset hal_service_type (hal_gameinference_service))
(allow init_32_0 hal_gameinference_default_exec (file (read getattr map execute open)))
(allow init_32_0 hal_gameinference_default (process (transition)))
(allow hal_gameinference_default hal_gameinference_default_exec (file (read getattr map execute open entrypoint)))
(dontaudit init_32_0 hal_gameinference_default (process (noatsecure)))
(allow init_32_0 hal_gameinference_default (process (siginh rlimitinh)))
(typetransition init_32_0 hal_gameinference_default_exec process hal_gameinference_default)
(allow hal_gameinference_client hal_gameinference_service (service_manager (find)))
(allow hal_gameinference_server hal_gameinference_service (service_manager (add find)))
(allow hal_gameinference_client hal_gameinference_server (binder (call transfer)))
(allow hal_gameinference_server hal_gameinference_client (binder (transfer)))
(allow hal_gameinference_client hal_gameinference_server (fd (use)))
(allow hal_gameinference_server hal_gameinference_client (binder (call transfer)))
(allow hal_gameinference_client hal_gameinference_server (binder (transfer)))
(allow hal_gameinference_server hal_gameinference_client (fd (use)))
(allow hal_gameinference_server servicemanager_32_0 (binder (call transfer)))
(allow servicemanager_32_0 hal_gameinference_server (binder (transfer)))
(allow hal_gameinference_server servicemanager_32_0 (fd (use)))
(allow hal_gameinference_server untrusted_app_all (binder (call transfer)))
(allow untrusted_app_all hal_gameinference_server (binder (transfer)))
(allow hal_gameinference_server untrusted_app_all (fd (use)))
(allow untrusted_app_all hal_gameinference_service (service_manager (find)))
(allow hal_gameinference_server system_server_32_0 (binder (call transfer)))
(allow system_server_32_0 hal_gameinference_server (binder (transfer)))
(allow hal_gameinference_server system_server_32_0 (fd (use)))
(allow hal_gameinference_default hal_graphics_allocator (memfd_file (read write getattr map)))
(allow hal_graphics_allocator hal_gameinference_default (memfd_file (read write getattr map)))
(allow hal_gameinference_default vendor_hal_perf (memfd_file (read write getattr map)))
(allow vendor_hal_perf hal_gameinference_default (memfd_file (read write getattr map)))
(allow hal_gameinference_server gpu_device_32_0 (chr_file (ioctl read write getattr lock append map open watch watch_reads)))
(allow hal_gameinference_server gpu_device_32_0 (dir (ioctl read getattr lock open watch watch_reads search)))
(allow hal_gameinference_server graphics_device_32_0 (dir (search)))
(allow hal_gameinference_server graphics_device_32_0 (chr_file (ioctl read write getattr lock append map open watch watch_reads)))
(allow hal_gameinference_server hal_graphics_allocator (fd (use)))
(allow hal_gameinference_server hal_graphics_composer_default (fd (use)))
(allow hal_gameinference_server surfaceflinger_32_0 (fd (use)))
(allow hal_gameinference_default dmabuf_system_heap_device_32_0 (chr_file (ioctl read open)))
(allow hal_gameinference_default vendor_xdsp_device (chr_file (ioctl read open)))
(allow hal_gameinference_default vendor_adsprpc_prop (file (read)))
(allow hal_graphics_composer_default hal_gameinference_default (fd (use)))
(allow surfaceflinger_32_0 hal_gameinference_default (fd (use)))
;; END stage103 gameinference
;; BEGIN stage103 gameopt-V2/vibrator donor allows (filtered to existing types)
(allow hal_gameopt_oplus untrusted_app_32_0 (dir (read getattr open search)))
(allow hal_gameopt_oplus_aidl vendor_data_file_32_0 (file (read write create getattr map unlink rename open)))
(allow hal_gameopt_oplus_aidl vendor_data_file_32_0 (dir (read write create open add_name remove_name search)))
(allow hal_gameopt_oplus_aidl vendor_sysfs_kgsl (lnk_file (read write open)))
(allow hal_gameopt_oplus_aidl vendor_sysfs_kgsl (file (read write open)))
(allow hal_gameopt_oplus_aidl vendor_sysfs_kgsl (file (getattr)))
(allow hal_gameopt_oplus_aidl vendor_sysfs_kgsl_gpuclk (file (read open)))
(allow hal_gameopt_oplus_aidl vendor_sysfs_kgsl_gpuclk (file (getattr)))
(allow hal_gameopt_oplus_aidl vendor_sysfs_kgsl_shell (file (write open)))
(allow hal_gameopt_oplus_aidl vendor_sysfs_devfreq (dir (search)))
(allow hal_gameopt_oplus_aidl vendor_sysfs_scsi_host (file (ioctl read write getattr lock append map open watch watch_reads)))
(allow hal_gameopt_oplus_aidl vendor_sysfs_scsi_host (dir (ioctl read getattr lock open watch watch_reads search)))
(allow hal_gameopt_oplus_aidl cgroup_v2_32_0 (dir (read getattr open search)))
(allow hal_gameopt_oplus_aidl cgroup_v2_32_0 (file (read write getattr open)))
(allow hal_gameopt_oplus_aidl fwk_stats_service_32_0 (service_manager (find)))
(allow hal_gameopt_oplus_aidl oplus_power_proc (file (read write open)))
(allow hal_gameopt_oplus_aidl sysfs_32_0 (file (read write open)))
(allow hal_gameopt_oplus_aidl sysfs_32_0 (dir (read open search)))
(allow hal_gameopt_oplus_aidl proc_fbg_sysctl (file (read write getattr open)))
(allow hal_gameopt_oplus_aidl proc_fbg_sysctl (dir (search)))
(allow hal_gameopt_oplus_aidl proc_stat_32_0 (file (read write getattr open)))
(allow hal_gameopt_oplus_aidl proc_stat_32_0 (dir (ioctl read getattr lock open watch watch_reads search)))
(allow hal_gameopt_oplus_aidl proc_version_32_0 (file (read getattr open)))
(allow hal_gameopt_oplus_aidl proc_sysrq_32_0 (file (read write getattr open)))
(allow hal_gameopt_oplus_aidl self (perf_event (open cpu kernel read write)))
(allow hal_gameopt_oplus_aidl self (capability (sys_admin)))
(allow hal_gameopt_oplus_aidl hal_thermal_default (binder (call transfer)))
(allow hal_gameopt_oplus_aidl hal_thermal_default (fd (use)))
(allow hal_gameopt_oplus_aidl hal_thermal_hwservice_32_0 (hwservice_manager (find)))
(allow hal_gameopt_oplus_aidl hal_urcc (memfd_file (read write getattr map)))
(allow hal_gameopt_oplus_aidl hal_oplus_performance (memfd_file (read write getattr map)))
(allow hal_gameopt_oplus_aidl hal_osense (memfd_file (read write getattr map)))
(allow hal_gameopt_oplus_aidl init_32_0 (unix_stream_socket (connectto)))
(allow hal_gameopt_oplus_aidl property_socket_32_0 (sock_file (write)))
(allow hal_gameopt_oplus_aidl vendor_oplus_prop (property_service (set)))
(allow hal_gameopt_oplus_aidl vendor_oplus_prop (file (read getattr map open)))
(allow hal_gameopt_oplus_aidl shell_32_0 (file (read write getattr open)))
(allow hal_gameopt_oplus_aidl shell_32_0 (dir (read open search)))
(allow hal_gameopt_oplus_aidl gpu_device_32_0 (chr_file (ioctl read open)))
(allow hal_gameopt_oplus_aidl dmabuf_system_heap_device_32_0 (chr_file (ioctl read open)))
(allow hal_gameopt_oplus_aidl configfs_32_0 (file (ioctl read write create getattr setattr lock append map unlink rename open watch watch_reads)))
(allow hal_gameopt_oplus_aidl configfs_32_0 (dir (ioctl read write create getattr setattr lock append mounton open watch watch_reads add_name remove_name search rmdir)))
(allow hal_gameopt_oplus_aidl vendor_qdsp_device (chr_file (ioctl read open)))
(allow hal_gameopt_oplus_aidl vendor_xdsp_device (chr_file (ioctl read open)))
(allow hal_gameopt_oplus_aidl vendor_hal_qesdhal (memfd_file (read write getattr map)))
(allow hal_gameopt_oplus_aidl vendor_hal_perf_default (binder (call transfer)))
(allow hal_gameopt_oplus_aidl vendor_hal_perf_default (binder (transfer)))
(allow hal_gameopt_oplus_aidl vendor_hal_perf_default (fd (use)))
(allow hal_vibrator_default self (capability2 (block_suspend)))
(allow hal_vibrator_default self (cap2_userns (block_suspend)))
(allow hal_vibrator_default system_suspend_server (binder (call transfer)))
(allow hal_vibrator_default system_suspend_server (fd (use)))
(allow hal_vibrator_default system_suspend_hwservice_32_0 (hwservice_manager (find)))
(allow hal_vibrator_default hwservicemanager_32_0 (binder (call transfer)))
(allow hal_vibrator_default servicemanager_32_0 (binder (call transfer)))
(allow hal_vibrator_default vendor_audio_prop (file (read getattr map open)))
(allow hal_vibrator_default input_device_32_0 (dir (ioctl read open search)))
(allow hal_vibrator_default input_device_32_0 (chr_file (ioctl read write getattr map open)))
(allow hal_vibrator_default block_device_32_0 (dir (read open search)))
(allow hal_vibrator_default sysfs_wake_lock_32_0 (file (ioctl read write getattr lock append map open watch watch_reads)))
(allow hal_vibrator_default hwservicemanager_prop_32_0 (file (read getattr map open)))
(allow hal_vibrator_default hidl_manager_hwservice_32_0 (hwservice_manager (find)))
(allow hal_vibrator_default hal_audio (memfd_file (read write getattr map)))
(allow hal_vibrator_default proc_devinfo_file_32_0 (file (read open)))
(allow hal_vibrator_default proc_devinfo_file_32_0 (dir (read open search)))
(allow hal_vibrator_default oppo_block_device_32_0 (blk_file (read write getattr open)))
(allow hal_vibrator_default vendor_configs_file (file (read getattr open)))
(allow hal_vibrator_default vendor_configs_file (dir (search)))
;; END stage103 gameopt-V2/vibrator allows
""".strip()


def plant_binaries() -> None:
    hw = ODM / "bin/hw"
    lib64 = ODM / "lib64"
    hw.mkdir(parents=True, exist_ok=True)
    lib64.mkdir(parents=True, exist_ok=True)

    bins = {
        "vendor.oplus.hardware.gameopt-service": DONOR_BIN / "vendor.oplus.hardware.gameopt-service",
        "vendor.oplus.hardware.gameinference-service": DONOR_BIN / "vendor.oplus.hardware.gameinference-service",
        "vendor-oplus-hardware-performance-V1-service": DONOR_BIN / "vendor-oplus-hardware-performance-V1-service",
        "vendor.oplus.hardware.vibrator-service": DONOR_BIN / "vibrator-service",
    }
    for name, src in bins.items():
        if not src.is_file():
            raise SystemExit(f"missing donor binary {src}")
        shutil.copy2(src, hw / name)
        os.chmod(hw / name, 0o755)
        print(f"  [bin ] {name} ({(hw/name).stat().st_size:,} B)")

    libs = [
        # gameopt V2
        "vendor.oplus.hardware.gameopt-V2-ndk.so",
        "vendor.oplus.hardware.hummingbird-V1-ndk.so",
        "vendor.oplus.hardware.performance-V1-ndk.so",
        "libosensenativeproxy_client.so",
        "libtinyxml2.so",
        # performance V5 service
        "vendor.oplus.hardware.performance-V2-ndk.so",
        "vendor.oplus.hardware.performance-V3-ndk.so",
        "vendor.oplus.hardware.performance-V4-ndk.so",
        "vendor.oplus.hardware.performance-V5-ndk.so",
        # gameinference
        "vendor.oplus.hardware.gameinference-V1-ndk.so",
        # vibrator (AIDL oplus)
        "android.hardware.vibrator-V2-ndk.so",
        "vendor.aac.hardware.richtap.vibrator-V2-ndk.so",
        "vendor.oplus.hardware.vibrator-V1-ndk.so",
        "vendor.oplus.hardware.oplusvibrator-V2-ndk.so",
        "liboplusvibratoreffect.so",
        "libaacvibrator.so",
        "libsivibrator.so",
    ]
    for name in libs:
        p = copy_lib(name, lib64)
        os.chmod(p, 0o644)
        print(f"  [lib ] {name} ({p.stat().st_size:,} B)")

    # gameinference links libui.so; the odm search path hits the GT2-era
    # odm/lib64/libui.so first, whose dep
    # android.hardware.graphics.common-V2-ndk_platform.so exists neither
    # in the port nor in donor images (A17 moved to V7). Replace it with
    # the donor odm libui and plant its V7 graphics deps into vendor.
    extract(DONOR_ODM_IMG, "/lib64/libui.so", lib64 / "libui.so")
    os.chmod(lib64 / "libui.so", 0o644)
    print(f"  [lib ] libui.so (donor odm, {(lib64/'libui.so').stat().st_size:,} B)")
    vendor_lib64 = VENDOR / "lib64"
    for name in ("android.hardware.graphics.common-V7-ndk.so",
                 "android.hardware.graphics.allocator-V2-ndk.so",
                 "libaconfig_storage_read_api_cc.so"):
        extract(Path("/tmp/opencode/op16_extra/vendor.img"), f"/lib64/{name}",
                vendor_lib64 / name)
        os.chmod(vendor_lib64 / name, 0o644)
        print(f"  [lib ] vendor/{name}")


def plant_configs() -> None:
    init_dir = ODM / "etc/init"
    manifest_dir = ODM / "etc/vintf/manifest"

    # gameinference + vibrator rc: donor verbatim
    for rc in ("vendor.oplus.hardware.gameinference.rc", "vibrator-default.rc"):
        extract(DONOR_ODM_IMG, f"/etc/init/{rc}", init_dir / rc)
        print(f"  [rc  ] {rc}")

    # gameopt rc: donor service stanza (root + SYS_ADMIN) but auto-start
    # like the port's V1 rc (donor ships disabled+oneshot, started on
    # demand by donor init triggers that do not exist here) + keep the
    # port's GT2 /proc/game_opt + cpu/kgsl chmod block.
    old_rc = (init_dir / "vendor.oplus.hardware.gameopt-service.rc").read_text(encoding="utf-8")
    tail = old_rc[old_rc.index("\non property:"):] if "\non property:" in old_rc else ""
    merged = (
        "service gameopt_hal_service-1-0 /odm/bin/hw/vendor.oplus.hardware.gameopt-service\n"
        "    class hal\n"
        "    user root\n"
        "    group system readproc root\n"
        "    capabilities SYS_NICE SYS_ADMIN\n"
        "    interface aidl vendor.oplus.hardware.gameopt.IGameOptHalService/default\n"
        + tail + "\n"
    )
    (init_dir / "vendor.oplus.hardware.gameopt-service.rc").write_text(merged, encoding="utf-8")
    print("  [rc  ] vendor.oplus.hardware.gameopt-service.rc (merged)")

    # manifests: donor verbatim (gameopt v2, performance v5, gameinference, vibrator)
    for mf in ("manifest_oplus_gameopt.xml", "manifest_performance_aidl.xml",
               "vendor.oplus.hardware.gameinference.xml", "vibrator-default.xml"):
        extract(DONOR_ODM_IMG, f"/etc/vintf/manifest/{mf}", manifest_dir / mf)
        print(f"  [mf  ] {mf}")

    # vibrator effect data: donor /etc/vibrator/** (vibrator_effect.json + 8116 bins)
    vib_root = ODM / "etc/vibrator"
    extract(DONOR_ODM_IMG, "/etc/vibrator/vibrator_effect.json", vib_root / "vibrator_effect.json")
    n = 0
    for sub in ("def", "soft"):
        for name in ls_names(DONOR_ODM_IMG, f"/etc/vibrator/8116/{sub}"):
            if name.startswith("effect_"):
                extract(DONOR_ODM_IMG, f"/etc/vibrator/8116/{sub}/{name}",
                        vib_root / "8116" / sub / name)
                n += 1
    print(f"  [vib ] vibrator_effect.json + {n} effect bins")

    # disable GT2 qti vibrator service (duplicate IVibrator/default):
    qti_rc = VENDOR / "etc/init/vendor.qti.hardware.vibrator.service.rc"
    qti_manifest = VENDOR / "etc/vintf/manifest/vendor.qti.hardware.vibrator.service.xml"
    if qti_rc.is_file():
        text = qti_rc.read_text(encoding="utf-8")
        kept = []
        skip = False
        for line in text.splitlines():
            if line.startswith("service vendor.qti.vibrator"):
                skip = True
                continue
            if skip and (line.startswith("    ") or line.startswith("\t")):
                continue
            skip = False
            kept.append(line)
        new = "\n".join(kept).strip() + "\n"
        if "service vendor.qti.vibrator" not in new:
            qti_rc.write_text(new, encoding="utf-8")
            print("  [vib ] qti vibrator service stanza removed (triggers kept)")
    if qti_manifest.is_file():
        qti_manifest.unlink()
        print("  [vib ] vendor.qti vibrator manifest removed")
    drop_config_lines("vendor", "fs_config", "vendor.qti.hardware.vibrator.service.xml")
    drop_config_lines("vendor", "file_contexts", "vendor.qti.hardware.vibrator.service.xml")


def patch_contexts_and_configs() -> None:
    # runtime vendor_file_contexts: gameinference exec label
    append_once(VENDOR / "etc/selinux/vendor_file_contexts",
                "hal_gameinference_default_exec",
                ["/(vendor|odm)/bin/hw/vendor.oplus.hardware.gameinference-service    u:object_r:hal_gameinference_default_exec:s0"])
    # runtime odm precompiled_file_contexts: same line (format used there)
    append_once(ODM / "etc/selinux/precompiled_file_contexts",
                "hal_gameinference_default_exec",
                ["/(vendor|odm)/bin/hw/vendor.oplus.hardware.gameinference-service    u:object_r:hal_gameinference_default_exec:s0"])

    svc_lines = [
        "vendor.oplus.hardware.gameinference.IGameinferenceService/default       u:object_r:hal_gameinference_service:s0",
        "vendor.oplus.hardware.oplusvibrator.IOplusVibrator/default          u:object_r:hal_vibrator_service:s0",
    ]
    append_once(VENDOR / "etc/selinux/vendor_service_contexts",
                "IGameinferenceService", svc_lines)
    append_once(VENDOR / "etc/selinux/vendor_service_contexts",
                "IOplusVibrator", svc_lines)
    append_once(ODM / "etc/selinux/precompiled_service_contexts",
                "IGameinferenceService", svc_lines)
    append_once(ODM / "etc/selinux/precompiled_service_contexts",
                "IOplusVibrator", svc_lines)

    # build-time labels/perms for the rebuilt odm image
    fc: dict[str, str] = {}
    fs: dict[str, str] = {}
    for name in ("vendor.oplus.hardware.gameopt-service",
                 "vendor-oplus-hardware-performance-V1-service"):
        pass  # already present in odm configs
    fc["/bin/hw/vendor\\.oplus\\.hardware\\.gameinference-service"] = \
        "/bin/hw/vendor\\.oplus\\.hardware\\.gameinference-service u:object_r:hal_gameinference_default_exec:s0"
    fs["/bin/hw/vendor.oplus.hardware.gameinference-service"] = \
        "/bin/hw/vendor.oplus.hardware.gameinference-service 0 2000 0755"
    fc["/bin/hw/vendor\\.oplus\\.hardware\\.vibrator-service"] = \
        "/bin/hw/vendor\\.oplus\\.hardware\\.vibrator-service u:object_r:hal_vibrator_default_exec:s0"
    fs["/bin/hw/vendor.oplus.hardware.vibrator-service"] = \
        "/bin/hw/vendor.oplus.hardware.vibrator-service 0 2000 0755"
    for lib in ("vendor.oplus.hardware.gameopt-V2-ndk.so",
                "vendor.oplus.hardware.hummingbird-V1-ndk.so",
                "vendor.oplus.hardware.performance-V1-ndk.so",
                "vendor.oplus.hardware.performance-V2-ndk.so",
                "vendor.oplus.hardware.performance-V3-ndk.so",
                "vendor.oplus.hardware.performance-V4-ndk.so",
                "vendor.oplus.hardware.performance-V5-ndk.so",
                "vendor.oplus.hardware.gameinference-V1-ndk.so",
                "android.hardware.vibrator-V2-ndk.so",
                "vendor.aac.hardware.richtap.vibrator-V2-ndk.so",
                "vendor.oplus.hardware.vibrator-V1-ndk.so",
                "vendor.oplus.hardware.oplusvibrator-V2-ndk.so",
                "libosensenativeproxy_client.so",
                "libtinyxml2.so",
                "liboplusvibratoreffect.so",
                "libsivibrator.so"):
        fc[f"/lib64/{esc(lib)}"] = f"/lib64/{esc(lib)} u:object_r:vendor_file:s0"
        fs[f"/lib64/{lib}"] = f"/lib64/{lib} 0 0 0644"
    # libaacvibrator already in odm configs (GT2 entry, same label) - keep.
    for rc in ("vendor.oplus.hardware.gameinference.rc", "vibrator-default.rc"):
        fc[f"/etc/init/{esc(rc)}"] = f"/etc/init/{esc(rc)} u:object_r:vendor_configs_file:s0"
        fs[f"/etc/init/{rc}"] = f"/etc/init/{rc} 0 0 0644"
    for mf in ("vendor.oplus.hardware.gameinference.xml", "vibrator-default.xml"):
        fc[f"/etc/vintf/manifest/{esc(mf)}"] = \
            f"/etc/vintf/manifest/{esc(mf)} u:object_r:vendor_configs_file:s0"
        fs[f"/etc/vintf/manifest/{mf}"] = f"/etc/vintf/manifest/{mf} 0 0 0644"
    put_config("odm", fc, "file_contexts")
    put_config("odm", fs, "fs_config")

    # vendor graphics deps planted for donor libui (gameinference)
    vfc: dict[str, str] = {}
    vfs: dict[str, str] = {}
    for lib in ("android.hardware.graphics.common-V7-ndk.so",
                "android.hardware.graphics.allocator-V2-ndk.so",
                "libaconfig_storage_read_api_cc.so"):
        vfc[f"/lib64/{esc(lib)}"] = f"/lib64/{esc(lib)} u:object_r:vendor_file:s0"
        vfs[f"/lib64/{lib}"] = f"/lib64/{lib} 0 0 0644"
    put_config("vendor", vfc, "file_contexts")
    put_config("vendor", vfs, "fs_config")


def patch_policy() -> None:
    block_lines = GAMEINFERENCE_BLOCK.splitlines()
    for name in ("vendor_sepolicy.cil", "vendor_sepolicy_debug.cil"):
        append_once(VENDOR / f"etc/selinux/{name}", "BEGIN stage103", block_lines)


def sha256_concat(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(p.read_bytes())
    return h.hexdigest()


def build_precompiled(tmp: Path) -> None:
    if not SECILC or not Path(SECILC).exists():
        raise SystemExit(f"secilc not found (looked at {SECILC}); set SECILC env")
    plat_bytes = subprocess.run(
        [str(DUMP), "--cat", "--path=/system/etc/selinux/plat_sepolicy.cil", str(DONOR_SYS_IMG)],
        capture_output=True).stdout
    if not plat_bytes:
        raise SystemExit("cannot extract plat_sepolicy.cil from donor system.img")
    sys_map = subprocess.run(
        [str(DUMP), "--cat", "--path=/system/etc/selinux/mapping/202604.cil", str(DONOR_SYS_IMG)],
        capture_output=True).stdout
    if not sys_map:
        raise SystemExit("cannot extract mapping/202604.cil from donor system.img")
    (tmp / "plat_sepolicy.cil").write_bytes(plat_bytes)
    (tmp / "mapping-202604-system.cil").write_bytes(sys_map)

    def nocap(src_bytes: bytes, name: str) -> Path:
        lines = [ln for ln in src_bytes.decode().splitlines()
                 if "(policycap functionfs_seclabel)" not in ln]
        p = tmp / name
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return p

    plat_nc = nocap(plat_bytes, "plat_nocap.cil")
    plat_dbg_src = (TREE / "system_ext/etc/selinux/plat_sepolicy_debug.cil").read_bytes()
    plat_dbg_nc = nocap(plat_dbg_src, "plat_debug_nocap.cil")

    selinux_out = ODM / "etc/selinux"

    def compile_policy(inputs: list[Path], out_name: str) -> Path:
        out = selinux_out / out_name
        cmd = [SECILC, "-m", "-M", "true", "-G", "-N", "-c", "30",
               "-o", str(out)] + [str(p) for p in inputs]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            sys.stderr.write((res.stdout + res.stderr)[-6000:])
            raise SystemExit(f"secilc failed for {out_name}")
        print(f"  [sec ] {out_name} ({out.stat().st_size:,} B)")
        return out

    compile_policy([
        plat_nc,
        VENDOR / "etc/selinux/plat_pub_versioned.cil",
        TREE / "system_ext/etc/selinux/system_ext_sepolicy.cil",
        TREE / "product/etc/selinux/product_sepolicy.cil",
        VENDOR / "etc/selinux/vendor_sepolicy.cil",
    ], "precompiled_sepolicy")
    compile_policy([
        plat_dbg_nc,
        VENDOR / "etc/selinux/plat_pub_versioned_debug.cil",
        TREE / "system_ext/etc/selinux/system_ext_sepolicy_debug.cil",
        TREE / "product/etc/selinux/product_sepolicy_debug.cil",
        VENDOR / "etc/selinux/vendor_sepolicy_debug.cil",
    ], "precompiled_sepolicy_debug")

    # Correct runtime hashes: sha256(cil || own mapping/202604.cil),
    # plat uses the *system* mapping file.
    sys_map_path = tmp / "mapping-202604-system.cil"
    hashes = {
        "plat": sha256_concat([tmp / "plat_sepolicy.cil", sys_map_path]),
        "system_ext": sha256_concat([
            TREE / "system_ext/etc/selinux/system_ext_sepolicy.cil",
            TREE / "system_ext/etc/selinux/mapping/202604.cil"]),
        "product": sha256_concat([
            TREE / "product/etc/selinux/product_sepolicy.cil",
            TREE / "product/etc/selinux/mapping/202604.cil"]),
    }
    hashes_dbg = {
        "plat": sha256_concat([TREE / "system_ext/etc/selinux/plat_sepolicy_debug.cil", sys_map_path]),
        "system_ext": sha256_concat([
            TREE / "system_ext/etc/selinux/system_ext_sepolicy_debug.cil",
            TREE / "system_ext/etc/selinux/mapping/202604.cil"]),
        "product": sha256_concat([
            TREE / "product/etc/selinux/product_sepolicy_debug.cil",
            TREE / "product/etc/selinux/mapping/202604.cil"]),
    }
    for prefix, table in (("precompiled_sepolicy", hashes), ("precompiled_sepolicy_debug", hashes_dbg)):
        for part, digest in table.items():
            f = selinux_out / f"{prefix}.{part}_sepolicy_and_mapping.sha256"
            f.write_text(digest + "\n", encoding="utf-8")
            print(f"  [sha ] {f.name} = {digest[:12]}...")
    # keep partition side files consistent too (source trees)
    (TREE / "system_ext/etc/selinux/system_ext_sepolicy_and_mapping.sha256").write_text(hashes["system_ext"] + "\n")
    (TREE / "system_ext/etc/selinux/system_ext_sepolicy_and_mapping_debug.sha256").write_text(hashes_dbg["system_ext"] + "\n")
    (TREE / "product/etc/selinux/product_sepolicy_and_mapping.sha256").write_text(hashes["product"] + "\n")
    (TREE / "product/etc/selinux/product_sepolicy_and_mapping_debug.sha256").write_text(hashes_dbg["product"] + "\n")
    print("  [sha ] partition side files updated (system_ext/product)")


def main() -> None:
    print("== stage103_game_hal_v2 ==")
    print("-- binaries/libs")
    plant_binaries()
    print("-- rc / manifests / vibrator fx / qti-vibrator disable")
    plant_configs()
    print("-- service/file contexts + build configs")
    patch_contexts_and_configs()
    print("-- vendor policy (gameinference + V2 allows)")
    patch_policy()
    print("-- rebuild precompiled_sepolicy{,_debug} + hashes")
    with tempfile.TemporaryDirectory(prefix="stage103_") as td:
        build_precompiled(Path(td))
    print("\ndone. Next: python3 v2/scripts/stage90_package.py --parts odm,vendor,system_ext,product")


if __name__ == "__main__":
    main()
