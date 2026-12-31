#!/usr/bin/env python3
"""Patch OplusBatteryService.getDataFromHalByUpdate() in oplus-services.jar.

Instead of letting a single unsupported HAL key ("4294967274", i.e. uint32 -EINVAL)
abort the entire JSON key iteration loop and spam `getBroadcastDataFromHal err:`,
wrap the per-key `handleUpdataInfo(key, value)` call in an inner
try/catch(NumberFormatException) block that skips only the unparseable key and
continues processing all supported keys cleanly.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Callable

ROM = Path("/run/media/eslam/linux/rom")
JAVA = ROM / "tools/android-build/jdk17/bin/java"
APKTOOL = ROM / "tools/bin/apktool_3.0.3.jar"
BATTERY_SMALI_REL = Path("smali/com/android/server/OplusBatteryService.smali")


def _log(log_fn: Callable[[str, str], None] | None, level: str, msg: str) -> None:
    if log_fn:
        log_fn(level, msg)
    else:
        print(msg)


def _run(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed ({res.returncode}): {' '.join(cmd)}\n{res.stdout}\n{res.stderr}")
    return res.stdout


def patch_battery_hal_dex(
    dex: bytes,
    log_fn: Callable[[str, str], None] | None = None,
) -> bytes:
    """Wrap handleUpdataInfo() call inside getDataFromHalByUpdate() in try/catch(NumberFormatException)."""
    for req in (JAVA, APKTOOL):
        if not req.is_file():
            raise FileNotFoundError(f"Required tool missing: {req}")

    with tempfile.TemporaryDirectory(prefix="gt2_batthal_") as td_s:
        td = Path(td_s)
        in_jar = td / "in.jar"
        sm_dir = td / "sm"
        out_jar = td / "out.jar"

        with zipfile.ZipFile(in_jar, "w", compression=zipfile.ZIP_STORED) as zf:
            zf.writestr("classes.dex", dex)

        _run([str(JAVA), "-jar", str(APKTOOL), "d", "-q", "-r", "-f", "-j", "1", str(in_jar), "-o", str(sm_dir)])

        sm_file = sm_dir / BATTERY_SMALI_REL
        if not sm_file.is_file():
            _log(log_fn, "warn", "  [SKIP] battery_hal_loop: OplusBatteryService.smali not found")
            return dex

        txt = sm_file.read_text(encoding="utf-8")
        m_start = re.search(r"^\.method [^\n]* getDataFromHalByUpdate\(\)V\b", txt, flags=re.M)
        if not m_start:
            _log(log_fn, "warn", "  [SKIP] battery_hal_loop: getDataFromHalByUpdate() not found")
            return dex
        m_end_pos = txt.find("\n.end method", m_start.start())
        assert m_end_pos != -1, "Unterminated getDataFromHalByUpdate() method"
        m_end = m_end_pos + len("\n.end method")
        method_body = txt[m_start.start():m_end]

        if "Ljava/lang/NumberFormatException;" in method_body:
            _log(log_fn, "info", "  [PATCH] battery_hal_loop: already patched")
            return dex

        # Find invoke-direct {p0, v4, v5}, Lcom/android/server/OplusBatteryService;->handleUpdataInfo(...)V
        # followed closely by :try_end_0 and .catch Ljava/lang/Exception; {:try_start_0 .. :try_end_0} :catch_0
        pat = re.compile(
            r"(?P<indent>[ \t]*)"
            r"(?P<invoke>invoke-direct \{p0, (?P<r1>v\d+), (?P<r2>v\d+)\}, "
            r"Lcom/android/server/OplusBatteryService;->handleUpdataInfo\(Ljava/lang/String;Ljava/lang/Object;\)V)\n"
            r"(?P<tryend>[ \t]*:try_end_0\n[ \t]*\.catch Ljava/lang/Exception; \{:try_start_0 \.\. :try_end_0\} :catch_0\n)"
            r"(?P<tail>(?:[ \t]*\.(?:line|end local)[^\n]*\n|[ \t]*\n)*)"
            r"[ \t]*goto (?P<loop_lbl>:goto_\w+)",
            flags=re.M,
        )
        m = pat.search(method_body)
        if not m:
            raise RuntimeError("battery_hal_loop: handleUpdataInfo call site pattern not matched in getDataFromHalByUpdate()")

        # Confirm locals count allows using a scratch register for move-exception (method has .locals >= 7; reuse v6 or bump)
        mloc = re.search(r"^\s*\.locals\s+(\d+)", method_body, flags=re.M)
        assert mloc, "No .locals directive in getDataFromHalByUpdate()"
        n_locals = int(mloc.group(1))
        assert n_locals >= 7, f"Expected .locals >= 7, got {n_locals}"
        scratch = "v6"
        assert scratch not in (m.group("r1"), m.group("r2")), "Scratch register collision"

        ind = m.group("indent")
        loop_lbl = m.group("loop_lbl")
        replacement = (
            f"{ind}:try_start_gt2_nfe\n"
            f"{ind}{m.group('invoke')}\n"
            f"{ind}:try_end_gt2_nfe\n"
            f"{ind}.catch Ljava/lang/NumberFormatException; {{:try_start_gt2_nfe .. :try_end_gt2_nfe}} :catch_gt2_nfe\n"
            f"{m.group('tryend')}"
            f"{m.group('tail')}"
            f"{ind}goto {loop_lbl}\n\n"
            f"{ind}:catch_gt2_nfe\n"
            f"{ind}move-exception {scratch}\n"
            f"{ind}goto {loop_lbl}"
        )
        new_method = method_body[:m.start()] + replacement + method_body[m.end():]
        sm_file.write_text(txt[:m_start.start()] + new_method + txt[m_end:], encoding="utf-8")

        _run([str(JAVA), "-jar", str(APKTOOL), "b", "-q", "-f", str(sm_dir), "-o", str(out_jar)])
        with zipfile.ZipFile(out_jar, "r") as zf:
            new_dex = zf.read("classes.dex")

        scripts_dir = ROM / "v2/scripts"
        if str(scripts_dir) not in sys.path:
            sys.path.insert(0, str(scripts_dir))
        import stage92_contextualsearch as s92  # type: ignore

        new_dex = s92.refresh_dex(new_dex)
        if not s92.dex_valid(new_dex):
            raise RuntimeError("battery_hal_loop: rebuilt classes.dex failed dex_valid check")

        _log(
            log_fn,
            "info",
            "  [PATCH] battery_hal_loop: wrapped OplusBatteryService.handleUpdataInfo in try/catch(NumberFormatException)",
        )
        return new_dex


def patch_oplus_services_jar(
    jar_path: Path,
    out_path: Path | None = None,
    log_fn: Callable[[str, str], None] | None = None,
) -> Path:
    """Patch classes.dex inside oplus-services.jar in-place (or to out_path)."""
    target = out_path or jar_path
    with zipfile.ZipFile(jar_path, "r") as zin:
        od1 = patch_battery_hal_dex(zin.read("classes.dex"), log_fn=log_fn)
        with tempfile.NamedTemporaryFile(dir=str(target.parent), delete=False, suffix=".jar") as tf:
            tmp = Path(tf.name)
        try:
            with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zout:
                for info in zin.infolist():
                    data = od1 if info.filename == "classes.dex" else zin.read(info.filename)
                    zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                    zi.compress_type = info.compress_type
                    zi.external_attr = info.external_attr
                    zi.internal_attr = info.internal_attr
                    zi.create_system = info.create_system
                    zout.writestr(zi, data)
            shutil.move(str(tmp), str(target))
        finally:
            if tmp.exists():
                tmp.unlink()
    return target


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <oplus-services.jar> [out.jar]", file=sys.stderr)
        sys.exit(2)
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2]) if len(sys.argv) >= 3 else src
    patch_oplus_services_jar(src, dst)
