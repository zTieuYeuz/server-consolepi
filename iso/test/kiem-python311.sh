#!/bin/bash
# CHI DE TEST (may build): bien dich TOAN BO file .py trong repo bang Python 3.11 cua chroot i386 (Debian 12).
# Ban i386 chay Python 3.11 - cu phap moi cua Python 3.12+ (f-string long nhau cung loai dau nhay, ...)
# lam dich vu dashboard chet khi khoi dong (da gap that o 1.9.0, chi lo ra o ban i386).
# Dung: bash iso/test/kiem-python311.sh      -> in "loi 3.11: 0" la dat
# Khong can chroot neu co trinh thong dich 3.11: PY311=/duong/dan/python3.11 (hoac python3.11 tren PATH).
P="${PY311:-$(command -v python3.11 || true)}"
if [ -n "$P" ]; then exec "$P" -I -B - "$(cd "$(dirname "$0")/../.." && pwd)" <<'PY'
import pathlib, sys
n = bad = 0
for f in sorted(pathlib.Path(sys.argv[1]).rglob("*.py")):
    n += 1
    try: compile(f.read_bytes(), str(f), "exec")
    except SyntaxError as e: bad += 1; print(f, e.lineno, e.msg)
print('file', n, 'loi 3.11:', bad)
PY
fi
CH=/build/console-system-i386/chroot; D=$CH/tmp/repo-py311
mkdir -p "$D" && rsync -a --delete --include='*/' --include='*.py' --exclude='*' "$(dirname "$0")/../../" "$D/"
chroot "$CH" /usr/bin/python3.11 -c "
import py_compile,glob
bad=0;n=0
for f in sorted(glob.glob('/tmp/repo-py311/**/*.py',recursive=True)):
    n+=1
    try: py_compile.compile(f,doraise=True,cfile='/tmp/x.pyc')
    except Exception as e: bad+=1; print(f, str(e)[:200])
print('file',n,'loi 3.11:',bad)"
