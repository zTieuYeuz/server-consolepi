#!/usr/bin/env python3
"""So quyet dinh 2.0.10 (core/phan_quyen + hai nhom tao san) voi dap an goc 2.0.9 (tests/hop-dong/quyet-dinh-209.json) o MOI route x phuong thuc x vai.
Chi liet ke cac cho KHAC; moi cho khac duoc PHAN LOAI (co chu y da duoc anh duyet) hoac danh dau 'khong-giai-thich-duoc' (test do).
  quan_tri -> Super Admin | van_hanh -> 'Van hanh (2.0.9)' (serial TAT) | chi_xem -> 'Chi xem (2.0.9)'
Dung: so-sanh-quyet-dinh-2010.py [file-dau-ra]  -> tests/hop-dong/lech-quyen-2010.json (tat dinh)."""
import json
import os
import re
import sys

GOC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(GOC, "src"))
from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import phan_quyen as PQ  # noqa: E402
from consolesystem.core import rbac as RB  # noqa: E402

BIEN_THE = {                     # route phu thuoc tham so: thu moi gia tri co nghia (2.0.9 khong phan biet tham so)
    "POST /uem/trien-khai/chay": [{"hanh_dong": h} for h in ("cai", "go", "nang", "kho", "ungdung")],
    "GET /uem/trien-khai/goi": [{}, {"kho": "1"}, {"ud": "1"}],
}


def ngu_canh_mau():
    """3 NguCanh mau: Super Admin, 'Van hanh (2.0.9)', 'Chi xem (2.0.9)' - lay NOI DUNG tu ND.quyen_mau (cung nguon voi nhom tao san that)."""
    return {"quan_tri": PQ.NguCanh(True), "van_hanh": PQ.NguCanh(False, ND.quyen_mau("vanhanh")), "chi_xem": PQ.NguCanh(False, ND.quyen_mau("chixem"))}


def _loai_lech(vai, cu, moi, method, path, kieu, cn):
    gain, loss = (not cu and moi), (cu and not moi)
    if vai == "quan_tri":
        return "super-admin-moi-duong" if gain else "KHONG-GIAI-THICH-DUOC"
    if kieu == "dang-nhap":
        return "trang-ca-nhan-moi-user-dang-nhap" if gain else "KHONG-GIAI-THICH-DUOC"
    if vai == "van_hanh" and gain:
        if RB.la_pha_huy(path) or RB.muc_can(method, path) == "quan_tri":
            return "toan-quyen-gom-xoa-va-get-nhay-cam"
    if vai == "chi_xem" and loss and method == "GET" and any(r.match(path) for r in PQ._GET_NC_RE):
        return "get-nhay-cam-can-toan-quyen"
    if vai == "chi_xem" and loss and method == "GET" and ND.CHUC_NANG.get(cn) == 2:
        return "chuc-nang-2-muc-khong-co-chi-xem"
    return "KHONG-GIAI-THICH-DUOC"


def sinh():
    goc = json.load(open(os.path.join(GOC, "tests", "hop-dong", "quyet-dinh-209.json"), encoding="utf-8"))["route"]
    nc = ngu_canh_mau()
    lech, chua_khai, so_sanh = [], [], 0
    for khoa, v209 in goc.items():
        method, rule = khoa.split(" ", 1)
        path = re.sub(r"<[^>]+>", "x", rule)
        for bt in BIEN_THE.get(khoa, [{}]):
            ts = (lambda k, bt=bt: bt.get(k, ""))
            kieu, cn, _can, _tc = PQ.phan_loai(method, path, ts)
            if kieu == "chua-khai":
                chua_khai.append(khoa)
            for vai in ("quan_tri", "van_hanh", "chi_xem"):
                so_sanh += 1
                cu, moi = bool(v209[vai][0]), PQ.quyet_dinh(nc[vai], method, path, ts)[0]
                if cu != moi:
                    lech.append({"route": khoa, "bien_the": bt, "vai": vai, "cu_2_0_9": cu, "moi_2_0_10": moi, "loai": _loai_lech(vai, cu, moi, method, path, kieu, cn), "chuc_nang": cn or kieu})
    lech.sort(key=lambda x: (x["loai"], x["vai"], x["route"], json.dumps(x["bien_the"], sort_keys=True)))
    dem = {}
    for x in lech:
        dem["%s/%s" % (x["vai"], x["loai"])] = dem.get("%s/%s" % (x["vai"], x["loai"]), 0) + 1
    return {"v": 1, "so_phep_so_sanh": so_sanh, "route_chua_khai": sorted(set(chua_khai)), "tong_lech": len(lech), "dem": dict(sorted(dem.items())), "lech": lech}


out = json.dumps(sinh(), ensure_ascii=False, indent=1, sort_keys=True) + "\n"
if len(sys.argv) > 1:
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        f.write(out)
else:
    sys.stdout.write(out)
