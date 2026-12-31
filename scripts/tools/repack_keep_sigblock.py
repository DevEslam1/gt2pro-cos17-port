#!/usr/bin/env python3
"""Rebuild a system APK with replaced entries and keep the vendor's APK Signing Block.

Android reads only the signer certificate of an APK on a read-only system partition (no digest check; see
themestore/patch_region.py, 7z, 2p), so the original signing block can stay when entries change size. This tool:
copies every entry in order (same compression), replaces the named ones, zipaligns (4, .so 16 KiB pages), then puts
the original 'APK Sig Block 42' between the last entry and the central directory and fixes the EOCD offset.
Usage: repack_keep_sigblock.py IN.apk OUT.apk ENTRY=FILE [ENTRY=FILE ...]
"""
import os, shutil, struct, subprocess, sys, tempfile, zipfile
from pathlib import Path


def sigblock(b):
    e = b.rfind(b'PK\x05\x06')
    cd = struct.unpack_from('<I', b, e + 16)[0]
    if b[cd - 16:cd] != b'APK Sig Block 42':
        sys.exit('no APK signing block before the central directory')
    size = struct.unpack_from('<Q', b, cd - 24)[0]
    start = cd - size - 8
    assert struct.unpack_from('<Q', b, start)[0] == size
    return b[start:cd]


def find_zipalign():
    local_bt = Path('/run/media/eslam/linux/rom/tools/android-build/build-tools')
    if local_bt.is_dir():
        for cand in sorted(local_bt.rglob('zipalign'), reverse=True):
            if cand.is_file() and os.access(cand, os.X_OK):
                return str(cand)
    sdk = Path(os.environ.get('ANDROID_HOME', os.path.expanduser('~/Android/Sdk'))) / 'build-tools'
    if sdk.is_dir():
        for cand in sorted(sdk.rglob('zipalign'), reverse=True):
            if cand.is_file() and os.access(cand, os.X_OK):
                return str(cand)
    path_bin = shutil.which('zipalign')
    if path_bin:
        return path_bin
    sys.exit('zipalign not found (checked local tools/android-build, ANDROID_HOME, PATH)')


def main(src, dst, repl):
    orig = open(src, 'rb').read()
    blk = sigblock(orig)
    zin = zipfile.ZipFile(src)
    names = {i.filename for i in zin.infolist()}
    for k in repl:
        if k not in names:
            sys.exit(f'{k}: not in {src}')
    tmp = tempfile.mkdtemp()
    try:
        raw = os.path.join(tmp, 'raw.apk')
        with zipfile.ZipFile(raw, 'w') as zout:
            for i in zin.infolist():
                data = open(repl[i.filename], 'rb').read() if i.filename in repl else zin.read(i.filename)
                zi = zipfile.ZipInfo(i.filename, date_time=i.date_time)
                zi.compress_type = i.compress_type
                zi.external_attr = i.external_attr
                zout.writestr(zi, data)
        al = os.path.join(tmp, 'aligned.apk')
        subprocess.run([find_zipalign(), '-P', '16', '-f', '4', raw, al], check=True)
        b = bytearray(open(al, 'rb').read())
        e = b.rfind(b'PK\x05\x06')
        cd = struct.unpack_from('<I', b, e + 16)[0]
        out = b[:cd] + blk + b[cd:]
        e2 = out.rfind(b'PK\x05\x06')
        struct.pack_into('<I', out, e2 + 16, cd + len(blk))
        open(dst, 'wb').write(out)
    finally:
        shutil.rmtree(tmp)
    assert sigblock(open(dst, 'rb').read()) == blk
    zipfile.ZipFile(dst).testzip()
    print(f'{dst}: {len(repl)} entries replaced, signing block kept ({len(blk)} bytes)')


if __name__ == '__main__':
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], dict(a.split('=', 1) for a in sys.argv[3:]))
