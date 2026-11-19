#!/usr/bin/env python3
"""Sinh tests/hop-dong/quyet-dinh-209.json = QUYET DINH PHAN QUYEN 2.0.9 cua MOI route x phuong thuc x 3 vai (Quan tri/Van hanh/Chi xem), dung core.rbac.cho_phep.
Day la "dap an goc" de 2.0.10 chung minh hai nhom quyen tao san ("Van hanh (2.0.9)", "Chi xem (2.0.9)") cho ket qua Y HET (giai doan 2).
Ket qua tat dinh (sap xep), chay 2 lan phai giong het. Dung: xuat-quyet-dinh-209.py [file-dau-ra]  (khong doi so = in ra stdout)."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import app  # noqa: E402
from consolesystem.core import rbac as RB  # noqa: E402

VAI = ("quan_tri", "van_hanh", "chi_xem")
PHUONG_THUC = ("GET", "POST", "PUT", "PATCH", "DELETE")
# Cong vao ttyd/nginx KHONG phai route Flask: quyet qua muc_cong_vao (nang_muc) -> cung phai giu y het
CONG_VAO_MAU = ("/term-local", "/term-ssh", "/term-console", "/term-phien", "/term-phien?arg=local", "/term-phien?arg=serial-1", "/term-phien?arg=abc", "/uem-vnc-ws")


def _kq(vai, method, path, nang=None):
    ok, ly = RB.cho_phep(vai, method, path, nang)
    return [int(bool(ok)), ly]


def sinh():
    muc = {}
    for r in app.app.url_map.iter_rules():
        p = re.sub(r"<[^>]+>", "x", r.rule)
        for m in sorted(set(r.methods) & set(PHUONG_THUC)):
            muc["%s %s" % (m, r.rule)] = {v: _kq(v, m, p) for v in VAI}
    cong = {}
    for u in CONG_VAO_MAU:
        nang = RB.muc_cong_vao(u)
        duong = RB.chuan_uri(u)[0]
        cong["GET " + u] = {"nang_muc": nang, **{v: _kq(v, "GET", duong, nang) for v in VAI}}
    return {"v": 1, "ghi_chu": "quyet dinh 2.0.9 (core.rbac.cho_phep); [1=cho phep, ly do]", "route": dict(sorted(muc.items())), "cong_vao": cong}


out = json.dumps(sinh(), ensure_ascii=False, indent=1, sort_keys=True) + "\n"
if len(sys.argv) > 1:
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        f.write(out)
else:
    sys.stdout.write(out)
