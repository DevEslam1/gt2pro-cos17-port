#!/usr/bin/env python3
"""Patch framework.jar to inject per-app device identity spoofing (Gt2AppIdentity).

Adds com.android.internal.util.gt2pro.Gt2AppIdentity into the last classesN.dex of
framework.jar and invokes Gt2AppIdentity.set(context) at the start of both
android.app.Instrumentation.newApplication methods in classes.dex.

Usage:
    python3 patch_framework_propspoof.py <framework.jar in> <framework.jar out>
"""
from __future__ import annotations

import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
ROM = Path("/run/media/eslam/linux/rom")
JDK17 = ROM / "tools/android-build/jdk17/bin"
JAVAC = JDK17 / "javac"
JAVA = JDK17 / "java"
D8 = ROM / "tools/android-build/build-tools/35.0.1/android-15/d8"
ZIPALIGN = ROM / "tools/android-build/build-tools/35.0.1/android-15/zipalign"
ANDROID_JAR = ROM / "tools/android-build/platforms/android-35/android-35/android.jar"
APKTOOL = ROM / "tools/bin/apktool_3.0.3.jar"
JAVA_SRC = HERE / "src/com/android/internal/util/gt2pro/Gt2AppIdentity.java"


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


def _mkjar(out_jar: Path, dex_files: list[Path]) -> None:
    with zipfile.ZipFile(out_jar, "w", compression=zipfile.ZIP_STORED) as zf:
        for df in dex_files:
            zf.write(df, df.name)


def _last_dex_name(jar_path: Path) -> str:
    with zipfile.ZipFile(jar_path, "r") as zf:
        dexes = [i.filename for i in zf.infolist() if i.filename.startswith("classes") and i.filename.endswith(".dex")]
    def _dex_num(name: str) -> int:
        stem = name[:-4].replace("classes", "")
        return 1 if stem == "" else int(stem)
    dexes = sorted(dexes, key=_dex_num)
    assert "classes.dex" in dexes and len(dexes) >= 2, f"Unexpected dex list in {jar_path}: {dexes}"
    return dexes[-1]


def patch_framework_jar(
    jar_path: Path,
    out_path: Path | None = None,
    log_fn: Callable[[str, str], None] | None = None,
) -> bool:
    """Inject Gt2AppIdentity into framework.jar. Modifies jar_path in-place if out_path is None."""
    target_out = out_path or jar_path
    for req in (JAVAC, JAVA, D8, ZIPALIGN, ANDROID_JAR, APKTOOL, JAVA_SRC):
        if not req.is_file():
            raise FileNotFoundError(f"Required tool/source missing: {req}")

    last_dex = _last_dex_name(jar_path)
    last_smali_dir = "smali" if last_dex == "classes.dex" else f"smali_{last_dex[:-4]}"

    with tempfile.TemporaryDirectory(prefix="gt2_propspoof_") as td_s:
        td = Path(td_s)
        cls_dir = td / "cls"
        dex_dir = td / "dex"
        ext_dir = td / "ext"
        cls_dir.mkdir()
        dex_dir.mkdir()
        ext_dir.mkdir()

        # 1. Compile Gt2AppIdentity.java -> DEX -> smali
        _run([
            str(JAVAC), "--release", "17", "-nowarn",
            "-cp", str(ANDROID_JAR), "-d", str(cls_dir), str(JAVA_SRC),
        ])
        class_files = [str(p) for p in sorted((cls_dir / "com/android/internal/util/gt2pro").glob("*.class"))]
        assert class_files, "No compiled class files generated"
        _run([
            str(D8), "--release", "--min-api", "35",
            "--lib", str(ANDROID_JAR), "--output", str(dex_dir), *class_files,
        ])
        new_jar = td / "new.jar"
        _mkjar(new_jar, [dex_dir / "classes.dex"])
        _run([str(JAVA), "-jar", str(APKTOOL), "d", "-q", "-r", "-f", "-j", "1", str(new_jar), "-o", str(td / "new_sm")])
        new_smali = td / "new_sm/smali/com/android/internal/util/gt2pro/Gt2AppIdentity.smali"
        assert new_smali.is_file(), f"Missing disassembled {new_smali}"

        # 2. Extract classes.dex & last classesN.dex from framework.jar and disassemble
        with zipfile.ZipFile(jar_path, "r") as zf:
            for nm in ("classes.dex", last_dex):
                (ext_dir / nm).write_bytes(zf.read(nm))
        two_jar = td / "two.jar"
        _mkjar(two_jar, [ext_dir / "classes.dex", ext_dir / last_dex])
        # Apktool expects classes2.dex when indexing smali_classes2, or if last_dex is classes6.dex, place it cleanly
        sm_dir = td / "sm"
        if last_dex == "classes2.dex":
            _run([str(JAVA), "-jar", str(APKTOOL), "d", "-q", "-r", "-f", "-j", "1", str(two_jar), "-o", str(sm_dir)])
            last_smali_base = sm_dir / "smali_classes2"
        else:
            # Disassemble separately so apktool maps classes.dex -> smali and last_dex -> smali_classes2 cleanly
            c1_jar = td / "c1.jar"
            c2_jar = td / "c2.jar"
            _mkjar(c1_jar, [ext_dir / "classes.dex"])
            shutil.copy2(ext_dir / last_dex, ext_dir / "tmp_last.dex")
            with zipfile.ZipFile(c2_jar, "w", compression=zipfile.ZIP_STORED) as zf:
                zf.write(ext_dir / last_dex, "classes.dex")
            _run([str(JAVA), "-jar", str(APKTOOL), "d", "-q", "-r", "-f", "-j", "1", str(c1_jar), "-o", str(td / "sm1")])
            _run([str(JAVA), "-jar", str(APKTOOL), "d", "-q", "-r", "-f", "-j", "1", str(c2_jar), "-o", str(td / "sm2")])
            sm_dir.mkdir()
            shutil.move(str(td / "sm1/smali"), str(sm_dir / "smali"))
            if (td / "sm1/apktool.yml").is_file():
                shutil.copy2(td / "sm1/apktool.yml", sm_dir / "apktool.yml")
            last_smali_base = sm_dir / last_smali_dir
            shutil.move(str(td / "sm2/smali"), str(last_smali_base))

        ins_smali = sm_dir / "smali/android/app/Instrumentation.smali"
        assert ins_smali.is_file(), f"Missing {ins_smali}"
        ins_text = ins_smali.read_text(encoding="utf-8")
        if "Lcom/android/internal/util/gt2pro/Gt2AppIdentity;->set(" in ins_text:
            _log(log_fn, "info", f"  [PROPSPOOF] {jar_path.name}: Gt2AppIdentity already injected")
            if out_path and out_path != jar_path:
                shutil.copy2(jar_path, out_path)
            return True

        dst_smali = last_smali_base / "com/android/internal/util/gt2pro/Gt2AppIdentity.smali"
        assert not dst_smali.exists(), f"{dst_smali} already exists"
        dst_smali.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(new_smali, dst_smali)

        sites = [
            (".method public static whitelist newApplication(Ljava/lang/Class;Landroid/content/Context;)Landroid/app/Application;", "p1"),
            (".method public whitelist newApplication(Ljava/lang/ClassLoader;Ljava/lang/String;Landroid/content/Context;)Landroid/app/Application;", "p3"),
        ]
        # Fallback if whitelist visibility flag is omitted in newer apktool
        for head, reg in sites:
            actual_head = head
            if f"{actual_head}\n" not in ins_text:
                actual_head = head.replace(" whitelist ", " ")
            assert ins_text.count(f"{actual_head}\n") == 1, f"Instrumentation.newApplication not found once: {head}"
            a = ins_text.index(f"{actual_head}\n")
            b = ins_text.index("\n.end method", a)
            body = ins_text[a:b]
            assert "Gt2AppIdentity" not in body
            if "\n    .line " in body:
                idx = body.index("\n    .line ")
            else:
                # Fallback: inject right after .locals/.registers/.param block before first instruction
                idx = body.index("\n    invoke-")
            call = f"\n    invoke-static {{{reg}}}, Lcom/android/internal/util/gt2pro/Gt2AppIdentity;->set(Landroid/content/Context;)V\n"
            ins_text = ins_text[:a] + body[:idx] + call + body[idx:] + ins_text[b:]

        assert ins_text.count("Gt2AppIdentity;->set(") == 2
        ins_smali.write_text(ins_text, encoding="utf-8")

        # 3. Rebuild DEXes with apktool
        built_jar = td / "built.jar"
        _run([str(JAVA), "-jar", str(APKTOOL), "b", "-q", "-j", "1", str(sm_dir), "-o", str(built_jar)])

        out_dex_dir = td / "built_dex"
        out_dex_dir.mkdir()
        with zipfile.ZipFile(built_jar, "r") as zf:
            for nm in ("classes.dex", last_dex):
                raw_dex = zf.read(nm)
                assert raw_dex[:4] == b"dex\n", f"{nm}: invalid dex magic {raw_dex[:8]!r}"
                m_cnt = struct.unpack_from("<I", raw_dex, 0x58)[0]
                f_cnt = struct.unpack_from("<I", raw_dex, 0x50)[0]
                assert m_cnt <= 65536 and f_cnt <= 65536, f"{nm}: IDs exceed 65536 (m={m_cnt}, f={f_cnt})"
                (out_dex_dir / nm).write_bytes(raw_dex)

        # 4. Repack framework.jar preserving entry order & compression, then zipalign
        tmp_jar = td / "tmp_unaligned.jar"
        aligned_jar = td / "tmp_aligned.jar"
        with zipfile.ZipFile(jar_path, "r") as zi, zipfile.ZipFile(tmp_jar, "w") as zo:
            for e in zi.infolist():
                if e.filename in ("classes.dex", last_dex):
                    data = (out_dex_dir / e.filename).read_bytes()
                else:
                    data = zi.read(e.filename)
                ni = zipfile.ZipInfo(e.filename, date_time=e.date_time)
                ni.compress_type = e.compress_type
                ni.external_attr = e.external_attr
                zo.writestr(ni, data)

        _run([str(ZIPALIGN), "-f", "-p", "4", str(tmp_jar), str(aligned_jar)])
        _run([str(ZIPALIGN), "-c", "-p", "4", str(aligned_jar)])
        shutil.copy2(aligned_jar, target_out)
        target_out.chmod(0o644)

    _log(
        log_fn,
        "info",
        f"  [PROPSPOOF] {target_out.name}: injected Gt2AppIdentity into {last_dex} & Instrumentation.newApplication ({target_out.stat().st_size:,} B)",
    )
    return True


def main() -> None:
    if len(sys.argv) < 2 or len(sys.argv) > 3:
        sys.exit(__doc__)
    src = Path(sys.argv[1]).resolve()
    dst = Path(sys.argv[2]).resolve() if len(sys.argv) == 3 else src
    patch_framework_jar(src, dst)


if __name__ == "__main__":
    main()
