#!/usr/bin/env python3
"""Build patched system.img for OnePlus 16 17.0.2.302 (PYB110) port.

Applies by dynamic method lookup / exact verified patterns:
  services.jar:
    - classes2: ContextualSearchManagerService.enforcePermission -> return-void (stage92)
    - classes2: AutomaticBrightnessController$ShortTermModel.set -> return-void + nop (stage93)
    - classes3: AppIdPermissionPolicy.shouldGrantPermissionBySignature -> return true (stage121)
    - classes4: WindowContainer.computeScreenLayout -> const/16 v3, #0x22 (stage98)
    - classes4: DisplayContent.setForcedDensity -> nop const/4 v5, #0 (stage114)
    - classes4: WindowState.isSecureLocked -> return false (stage127)
  oplus-services.jar:
    - classes:  OplusFeatureColorMode intents 303/307 -> 256, keep 301 (stage31)
    - classes3: OplusResolutionSwitchImpl.getDensityForResolution -> return v4 (stage114)
    - classes3: OplusResolutionSwitchImpl.adjustDensityForUser -> return v12 (stage114)
    - classes3: DisplayContentExtImpl.setForcedDisplayInfoForWmSize -> nop const/4 v5, #0 (stage114)

Refreshes DEX SHA-1/Adler32, regenerates fs-verity .fsv_meta for both jars,
drops stale oat, and repacks EROFS preserving donor UUID and configs.
"""
from __future__ import annotations

import importlib.util
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROM = Path("/run/media/eslam/linux/rom")
DONOR_SYS = Path("/run/media/eslam/Data/op16_1702_images/system.img")
OUT_SYS = Path("/run/media/eslam/Data/op16_1702_port/patches/system.img")


def load_mod(name: str, fname: str):
    spec = importlib.util.spec_from_file_location(name, ROM / "v2/scripts" / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def patch_method_head(dx_cls, dex: bytes, cls_desc: str, meth_name: str,
                      insns: tuple[int, ...], label: str,
                      expect_first_opcode: int | None = None,
                      expect_head_units: int | None = None) -> bytes:
    """Replace the first instruction(s) of a method with `insns`.

    IMPORTANT: `len(insns)` MUST match the exact code-unit length of the
    overwritten instruction(s) (e.g. 3 units for invoke-virtual 35c, 2 units
    for iget/iput/move-object/from16). Partial overwrites leave trailing
    garbage words and cause ART VerifyError at boot (e.g. stage92 bug).
    """
    dx = dx_cls(dex)
    hits = [coff for n, coff in dx.class_methods(cls_desc) if n == meth_name]
    assert len(hits) == 1, f"{label}: expected 1 hit for {cls_desc}->{meth_name}, got {len(hits)}"
    coff = hits[0]
    w = dx.insns(coff)
    if expect_first_opcode is not None:
        assert (w[0] & 0xFF) == expect_first_opcode, (
            f"{label}: unexpected first opcode {w[0] & 0xFF:#x} (expected {expect_first_opcode:#x})"
        )
    if expect_head_units is not None:
        assert len(insns) == expect_head_units, (
            f"{label}: patch len {len(insns)} != expected instruction width {expect_head_units}"
        )
    b = bytearray(dex)
    struct.pack_into(f"<{len(insns)}H", b, coff + 16, *insns)
    print(f"  [PATCH] {label}: {cls_desc}->{meth_name} @ {coff + 16:#x} ({len(insns)} units)")
    return bytes(b)


def patch_method_uoff(dx_cls, dex: bytes, cls_desc: str, meth_name: str,
                      exp_len: int, uoff: int, old_w: tuple[int, ...],
                      new_w: tuple[int, ...], label: str,
                      wildcard_last: bool = False) -> bytes:
    dx = dx_cls(dex)
    hits = [coff for n, coff in dx.class_methods(cls_desc) if n == meth_name]
    assert len(hits) == 1, f"{label}: expected 1 hit for {cls_desc}->{meth_name}, got {len(hits)}"
    coff = hits[0]
    w = tuple(dx.insns(coff))
    assert len(w) == exp_len, f"{label}: len {len(w)} != {exp_len}"
    cur = w[uoff:uoff + len(old_w)]
    if wildcard_last:
        assert cur[:-1] == old_w[:-1], f"{label}: unexpected insns {[hex(x) for x in cur]}"
    else:
        assert cur == old_w, f"{label}: unexpected insns {[hex(x) for x in cur]} != {[hex(x) for x in old_w]}"
    b = bytearray(dex)
    off = coff + 16 + uoff * 2
    struct.pack_into(f"<{len(new_w)}H", b, off, *new_w)
    print(f"  [PATCH] {label}: {cls_desc}->{meth_name} @ {off:#x} ({[hex(x) for x in cur]} -> {[hex(x) for x in new_w]})")
    return bytes(b)


def patch_color_mode(dex: bytes) -> bytes:
    # Unique verified sites in PYB110 17.0.2.302 oplus-services.jar classes.dex
    b = bytearray(dex)
    sites = [
        ("301 keep", bytes.fromhex("13042d01"), None),
        ("303->256", bytes.fromhex("13032f01"), 256),
        ("307->256", bytes.fromhex("13013301"), 256),
    ]
    for label, pat, new_val in sites:
        i = b.find(pat)
        assert i != -1 and b.find(pat, i + 1) == -1, f"stage31: {label} not unique"
        if new_val is not None:
            b[i + 2:i + 4] = struct.pack("<H", new_val)
        print(f"  [PATCH] stage31: colorMode {label} @ {i:#x}")
    return bytes(b)


def silence_battery_hal_err_log(dx_cls, dex: bytes) -> bytes:
    """Silence spurious OplusBatteryService 'getBroadcastDataFromHal err: ' Slog.e (-22 uint32)."""
    dx = dx_cls(dex)
    hits = [coff for nm, coff in dx.class_methods("Lcom/android/server/OplusBatteryService;") if nm == "getDataFromHalByUpdate"]
    if not hits:
        print("  [SKIP] battery_hal_log: OplusBatteryService.getDataFromHalByUpdate not found")
        return dex
    str_cnt = struct.unpack_from("<I", dex, 56)[0]
    meth_cnt = struct.unpack_from("<I", dex, 88)[0]
    s_err_idx = next((i for i in range(str_cnt) if dx.get_str(i) == "getBroadcastDataFromHal err: "), None)
    if s_err_idx is None:
        print("  [SKIP] battery_hal_log: error string not found in dex")
        return dex
    b = bytearray(dex)
    patched = 0
    for coff in hits:
        w = dx.insns(coff)
        for k in range(len(w) - 3):
            op = w[k] & 0xFF
            if op == 0x1A:
                s_idx = w[k + 1]
            elif op == 0x1B and k + 2 < len(w):
                s_idx = w[k + 1] | (w[k + 2] << 16)
            else:
                continue
            if s_idx != s_err_idx:
                continue
            for j in range(k + 2, min(len(w) - 3, k + 28)):
                if (w[j] & 0xFF) == 0x71 and w[j + 3] == 0x000E:
                    mid = w[j + 1]
                    if mid >= meth_cnt:
                        continue
                    mc, _, mn = struct.unpack_from("<HHI", dex, dx.meth_off + 8 * mid)
                    if dx.get_type(mc) == "Landroid/util/Slog;" and dx.get_str(mn) == "e":
                        off = coff + 16 + j * 2
                        struct.pack_into("<3H", b, off, 0x0000, 0x0000, 0x0000)
                        patched += 1
                        print(f"  [PATCH] battery_hal_log: silenced Slog.e in getDataFromHalByUpdate @ {off:#x}")
                        break
            break
    if not patched:
        print("  [SKIP] battery_hal_log: Slog.e site not matched uniquely; left untouched")
    return bytes(b)


def write_zip_with_replacements(src_jar: Path, dst_jar: Path, repl: dict[str, bytes]) -> None:
    with zipfile.ZipFile(src_jar, "r") as zin, zipfile.ZipFile(dst_jar, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = repl.get(info.filename, zin.read(info.filename))
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.internal_attr = info.internal_attr
            zi.create_system = info.create_system
            zout.writestr(zi, data)


def main() -> None:
    print("== build_1702_system.py ==")
    s31 = load_mod("s31", "stage31_system_patch.py")
    s92 = load_mod("s92", "stage92_contextualsearch.py")

    dump_out = subprocess.run([str(ROM / "tools/bin/dump.erofs"), "-s", str(DONOR_SYS)], capture_output=True, text=True, check=True).stdout
    m = re.search(r"Filesystem UUID:\s+([0-9a-f-]+)", dump_out)
    assert m, "cannot read UUID from donor system.img"
    uuid = m.group(1)
    print(f"  donor system.img UUID: {uuid}")

    OUT_SYS.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sys1702_", dir="/run/media/eslam/Data/op16_1702_port") as td_s:
        td = Path(td_s)
        tree = td / "tree"
        tree.mkdir()
        s31.run([str(s31.EXTRACT), "-i", str(DONOR_SYS), "-x", "-o", str(tree)])
        src_root = tree / "system" if (tree / "system/system/framework").is_dir() else tree
        fw = src_root / "framework" if (src_root / "framework").is_dir() else src_root / "system/framework"
        cfg = tree / "config"

        # 1. Patch services.jar
        s_jar = fw / "services.jar"
        assert s_jar.is_file(), f"services.jar not found under {fw}"
        with zipfile.ZipFile(s_jar, "r") as zf:
            d2 = zf.read("classes2.dex")
            d2 = patch_method_head(
                s92.Dex, d2,
                "Lcom/android/server/contextualsearch/ContextualSearchManagerService;",
                "enforcePermission", (0x000E, 0x0000, 0x0000), "stage92",
                expect_first_opcode=0x6E, expect_head_units=3,
            )
            d2 = patch_method_head(
                s92.Dex, d2,
                "Lcom/android/server/display/AutomaticBrightnessController$ShortTermModel;",
                "set", (0x000E, 0x0000), "stage93",
                expect_first_opcode=0x59, expect_head_units=2,
            )
            d3 = patch_method_head(
                s92.Dex, zf.read("classes3.dex"),
                "Lcom/android/server/permission/access/permission/AppIdPermissionPolicy;",
                "shouldGrantPermissionBySignature", (0x1012, 0x000F), "stage121",
                expect_first_opcode=0x08, expect_head_units=2,
            )
            d4 = zf.read("classes4.dex")
            d4 = patch_method_uoff(
                s92.Dex, d4,
                "Lcom/android/server/wm/WindowContainer;",
                "computeScreenLayout", 15, 0x00, (0x03DD, 0x3F03), (0x0313, 0x0022), "stage98",
            )
            d4 = patch_method_uoff(
                s92.Dex, d4,
                "Lcom/android/server/wm/DisplayContent;",
                "setForcedDensity", 134, 0x77,
                (0x0533, 0x0003, 0x0512), (0x0533, 0x0003, 0x0000), "stage114-svc",
            )
            d4 = patch_method_head(
                s92.Dex, d4,
                "Lcom/android/server/wm/WindowState;",
                "isSecureLocked", (0x0012, 0x000F), "stage127",
                expect_first_opcode=0x54, expect_head_units=2,
            )

        d2 = s92.refresh_dex(d2); assert s92.dex_valid(d2)
        d3 = s92.refresh_dex(d3); assert s92.dex_valid(d3)
        d4 = s92.refresh_dex(d4); assert s92.dex_valid(d4)

        patched_s = td / "services_patched.jar"
        write_zip_with_replacements(s_jar, patched_s, {
            "classes2.dex": d2,
            "classes3.dex": d3,
            "classes4.dex": d4,
        })
        shutil.copyfile(patched_s, s_jar)
        (fw / "services.jar.fsv_meta").write_bytes(s31.build_meta(s_jar.read_bytes()))

        # 2. Patch oplus-services.jar
        o_jar = fw / "oplus-services.jar"
        assert o_jar.is_file(), f"oplus-services.jar not found under {fw}"
        with zipfile.ZipFile(o_jar, "r") as zf:
            od1 = patch_color_mode(zf.read("classes.dex"))
            bhl_mod = load_mod("bhl_mod", "tools/patch_battery_hal_loop.py")
            od1 = bhl_mod.patch_battery_hal_dex(od1)
            od3 = zf.read("classes3.dex")
            od3 = patch_method_uoff(
                s92.Dex, od3,
                "Lcom/android/server/wm/OplusResolutionSwitchImpl;",
                "getDensityForResolution", 66, 0x00,
                (0x0438, 0x0041), (0x040F, 0x0000), "stage114-ops1",
            )
            od3 = patch_method_uoff(
                s92.Dex, od3,
                "Lcom/android/server/wm/OplusResolutionSwitchImpl;",
                "adjustDensityForUser", 297, 0xA0,
                (0x0C0A, 0xB252, 0x0000), (0x0C0A, 0x0C0F, 0x0000), "stage114-ops2",
                wildcard_last=True,
            )
            od3 = patch_method_uoff(
                s92.Dex, od3,
                "Lcom/android/server/wm/DisplayContentExtImpl;",
                "setForcedDisplayInfoForWmSize", 96, 0x4C,
                (0x0533, 0x0003, 0x0512), (0x0533, 0x0003, 0x0000), "stage114-ops3",
            )

        od1 = s92.refresh_dex(od1); assert s92.dex_valid(od1)
        od3 = s92.refresh_dex(od3); assert s92.dex_valid(od3)

        patched_o = td / "oplus-services_patched.jar"
        write_zip_with_replacements(o_jar, patched_o, {
            "classes.dex": od1,
            "classes3.dex": od3,
        })
        shutil.copyfile(patched_o, o_jar)
        (fw / "oplus-services.jar.fsv_meta").write_bytes(s31.build_meta(o_jar.read_bytes()))

        # 3. Patch framework.jar (Per-App Device Identity: Google Photos Pixel XL, Games, Netflix)
        fw_jar = fw / "framework.jar"
        if fw_jar.is_file():
            ps_mod = load_mod("patch_framework_propspoof", "tools/propspoof/patch_framework_propspoof.py")
            ps_mod.patch_framework_jar(fw_jar)
            (fw / "framework.jar.fsv_meta").write_bytes(s31.build_meta(fw_jar.read_bytes()))

        # 4. Patch subsystem-framework.jar (silence infinite ISubsysRadio waitForService retry spam)
        sf_jar = fw / "subsystem-framework.jar"
        if sf_jar.is_file():
            with zipfile.ZipFile(sf_jar, "r") as zf:
                sf_d1 = patch_method_head(
                    s92.Dex, zf.read("classes.dex"),
                    "Lcom/oplus/internal/ClientMessengerHelper$1;",
                    "run", (0x000E, 0x0000), "subsys_radio_nospam",
                    expect_first_opcode=0x54, expect_head_units=2,
                )
            sf_d1 = s92.refresh_dex(sf_d1); assert s92.dex_valid(sf_d1)
            patched_sf = td / "subsystem-framework_patched.jar"
            write_zip_with_replacements(sf_jar, patched_sf, {"classes.dex": sf_d1})
            shutil.copyfile(patched_sf, sf_jar)
            if (fw / "subsystem-framework.jar.fsv_meta").is_file():
                (fw / "subsystem-framework.jar.fsv_meta").write_bytes(s31.build_meta(sf_jar.read_bytes()))

        for arch_oat in (fw / "oat/arm64", fw / "oat/arm"):
            if arch_oat.is_dir():
                for pat in ("services.*", "oplus-services.*", "framework.*", "subsystem-framework.*"):
                    for f in list(arch_oat.glob(pat)):
                        f.unlink()

        tmp_img = td / "system_new.img"
        s31.run([
            str(s31.MKFS), "-d2", "-zlz4hc,12", "-C", "16384", "-T", s31.SYSTEM_TS,
            "-U", uuid,
            f"--fs-config-file={cfg / 'system_fs_config'}",
            f"--file-contexts={cfg / 'system_file_contexts'}",
            str(tmp_img), str(src_root),
        ])
        s31.run([str(s31.FSCK), str(tmp_img)])
        shutil.move(str(tmp_img), str(OUT_SYS))
        print(f"  [DONE] {OUT_SYS} ({OUT_SYS.stat().st_size:,} B, fsck PASS)")


if __name__ == "__main__":
    main()
