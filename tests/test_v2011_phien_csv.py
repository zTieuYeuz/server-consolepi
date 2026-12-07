"""2.0.11 B3: xuat CSV phien da luu (KHONG mat khau, chong chen cong thuc) / nhap CSV (1 MB, 2000 dong, xem truoc tung dong, ma hoa mat khau ngay)."""
import csv
import io
import json
import os
import sys

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from consolesystem.core import rbac as RB  # noqa: E402
from test_v2011_rdp_phien import ENV, MK_RDP, app, dn, kho, luu_rdp, pj, vh, cx  # noqa: E402,F401

TIEU_DE = "ten,nhom,loai,host,port,user,domain,security,ghi_chu,mat_khau\r\n"


def nhap(c, noi_dung, che_do="xem", trung="bo_qua"):
    if isinstance(noi_dung, str):
        noi_dung = noi_dung.encode("utf-8")
    from test_v2011_rdp_phien import csrf
    return c.post("/phien/api/csv/nhap", data={"che_do": che_do, "trung": trung, "tep": (io.BytesIO(noi_dung), "ds.csv")},
                  headers={"X-CSRF-Token": csrf(c)}, content_type="multipart/form-data", environ_overrides=ENV)


def kho_cua(tmp_path, uid):
    f = tmp_path / "data" / "phien" / (uid + ".json")
    return json.load(open(f, encoding="utf-8")) if f.exists() else {"phien": []}


# ---------------------------------------------------------------------------------- xuat
def test_xuat_khong_mat_khau_chong_cong_thuc(app, tmp_path):
    a, _ = dn(app, "anh.a", [vh()])
    b, _ = dn(app, "anh.b", [vh()])
    luu_rdp(a, ten="=HYPERLINK(\"x\")", ghi_chu="+cmd|' /C calc'!A0", nhom="@nhom")
    pj(a, "/phien/api/luu", {"loai": "ssh", "ten": "SW1", "host": "10.0.0.5", "user": "admin", "mat_khau": "ssh-gia-lap", "luu_mat_khau": True})
    pj(a, "/phien/api/nhanh", {"chuoi": "ssh admin@10.0.0.9"})                  # phien tam: khong xuat
    luu_rdp(b, ten="cua-B")
    r = a.get("/phien/api/csv/xuat", environ_overrides=ENV)
    assert r.status_code == 200 and r.mimetype == "text/csv"
    assert "attachment" in r.headers["Content-Disposition"]
    t = r.get_data(as_text=True)
    assert t.startswith("﻿")
    assert MK_RDP not in t and "ssh-gia-lap" not in t and "mat_khau" not in t
    dong = list(csv.reader(io.StringIO(t.lstrip("﻿"))))
    assert dong[0] == ["ten", "nhom", "loai", "host", "port", "user", "domain", "security", "ghi_chu"]
    assert len(dong) == 3 and "cua-B" not in t and "10.0.0.9" not in t
    rdp = next(x for x in dong[1:] if x[2] == "rdp")
    assert rdp[0] == "'=HYPERLINK(\"x\")" and rdp[1] == "'@nhom" and rdp[8].startswith("'+")


def test_xuat_roi_nhap_lai_giu_nguyen(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    luu_rdp(a, ten="=X", ghi_chu="-y")
    t = a.get("/phien/api/csv/xuat", environ_overrides=ENV).get_data()
    b, ub = dn(app, "anh.b", [vh()])
    r = nhap(b, t, "ghi").get_json()
    assert r["ok"] and r["so_da_ghi"] == 1
    p = kho_cua(tmp_path, ub)["phien"][0]
    assert p["ten"] == "=X" and p["ghi_chu"] == "-y" and p["domain"] == "CONGTY" and "mk" not in p


# ---------------------------------------------------------------------------------- nhap
def test_xem_truoc_khong_ghi_va_bao_tung_dong(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    luu_rdp(a, host="10.0.0.33", user="ketoan")
    csvt = (TIEU_DE
            + "May moi,Ke toan,rdp,10.0.0.40,3389,ketoan@congty.local,,nla,,mk-gia-1\r\n"
            + "Trung,,rdp,10.0.0.33,3389,KETOAN,,any,,\r\n"
            + "Hong,,rdp,-x,3389,a,,any,,\r\n"
            + "Loai la,,vnc,10.0.0.41,,a,,,,\r\n"
            + "May moi lap,,rdp,10.0.0.40,3389,ketoan@congty.local,,nla,,\r\n"
            + ",,,,,,,,,\r\n"
            + "SW,,ssh,10.0.0.5,22,admin,,,,\r\n")
    r = nhap(a, csvt)
    j = r.get_json()
    assert r.status_code == 200 and j["ok"]
    tt = {x["dong"]: x["trang_thai"] for x in j["dong"]}
    assert tt == {2: "hop_le", 3: "trung", 4: "loi", 5: "loi", 6: "loi", 8: "hop_le"}
    assert j["dong"][0]["co_mat_khau"] is True and "mk-gia-1" not in r.get_data(as_text=True)
    assert len(kho_cua(tmp_path, ua)["phien"]) == 1                           # xem truoc: khong ghi


def test_ghi_ma_hoa_mat_khau_va_bo_qua_trung(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    ma_cu = luu_rdp(a, host="10.0.0.33", user="ketoan", ten="Cu")
    csvt = (TIEU_DE + "May moi,Ke toan,rdp,10.0.0.40,,ketoan,,nla,,mk-gia-1\r\n"
            + "Doi ten,,rdp,10.0.0.33,3389,ketoan,CONGTY,nla,,\r\n")
    j = nhap(a, csvt, "ghi").get_json()
    assert j["ok"] and j["so_da_ghi"] == 1
    d = kho_cua(tmp_path, ua)
    raw = open(tmp_path / "data" / "phien" / (ua + ".json"), encoding="utf-8").read()
    assert "mk-gia-1" not in raw
    moi = next(x for x in d["phien"] if x["host"] == "10.0.0.40")
    from consolesystem.core import mat_khau_thiet_bi as MKTB
    assert MKTB.giai_ma(ua, moi["ma"], moi["mk"]) == "mk-gia-1" and moi["port"] == 3389 and moi["nhom"] == "Ke toan"
    assert "Ke toan" in d["nhom_rdp_ds"] and "Ke toan" not in d["nhom_ds"]
    cu = next(x for x in d["phien"] if x["ma"] == ma_cu)
    assert cu["ten"] == "Cu" and MKTB.giai_ma(ua, ma_cu, cu["mk"]) == MK_RDP


def test_ghi_de_trung_giu_ma_va_mat_khau_neu_khong_doi_dich(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    ma_cu = luu_rdp(a, host="10.0.0.33", user="ketoan", ten="Cu")
    j = nhap(a, TIEU_DE + "Ten moi,,rdp,10.0.0.33,3389,ketoan,CONGTY,nla,,\r\n", "ghi", "ghi_de").get_json()
    assert j["so_da_ghi"] == 1
    d = kho_cua(tmp_path, ua)["phien"]
    assert len(d) == 1 and d[0]["ma"] == ma_cu and d[0]["ten"] == "Ten moi" and d[0]["security"] == "nla" and "mk" in d[0]
    nhap(a, TIEU_DE + "Ten moi,,rdp,10.0.0.33,3389,ketoan,CONGTY,tls,,\r\n", "ghi", "ghi_de")
    assert "mk" not in kho_cua(tmp_path, ua)["phien"][0]                     # L-3: ha cap bao mat -> bo mat khau
    nhap(a, TIEU_DE + "Ten moi,,rdp,10.0.0.33,3389,ketoan,CONGTY,nla,,mk-lai\r\n", "ghi", "ghi_de")
    nhap(a, TIEU_DE + "Ten moi,,rdp,10.0.0.33,3389,ketoan,KHAC,nla,,\r\n", "ghi", "ghi_de")
    assert "mk" not in kho_cua(tmp_path, ua)["phien"][0]                     # doi domain: mat khau cu khong con dung
    nhap(a, TIEU_DE + "Ten moi,,rdp,10.0.0.33,3389,ketoan,KHAC,nla,,mk-moi\r\n", "ghi", "ghi_de")
    from consolesystem.core import mat_khau_thiet_bi as MKTB
    assert MKTB.giai_ma(ua, ma_cu, kho_cua(tmp_path, ua)["phien"][0]["mk"]) == "mk-moi"


def test_gioi_han_kich_thuoc_so_dong_ma_hoa(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    du = TIEU_DE + "".join("M%d,,rdp,10.1.%d.%d,,u,,,,\r\n" % (i, i // 250, i % 250) for i in range(2000))
    j = nhap(a, du).get_json()
    assert j["ok"] and len(j["dong"]) == 2000
    j = nhap(a, du + "M2001,,rdp,10.9.9.9,,u,,,,\r\n").get_json()
    assert not j["ok"] and "2000" in j["loi"]
    j = nhap(a, TIEU_DE + "x" * (1024 * 1024)).get_json()
    assert not j["ok"] and "1 MB" in j["loi"]
    assert not nhap(a, (TIEU_DE + "Máy,,rdp,10.0.0.1,,u,,,,\r\n").encode("cp1258", "replace")[:-3] + b"\xff\xfe\r\n").get_json()["ok"]
    j = nhap(a, ("﻿" + TIEU_DE + "Máy kế toán,,rdp,10.0.0.1,,u,,,,\r\n").encode("utf-8"), "ghi").get_json()
    assert j["ok"] and kho_cua(tmp_path, ua)["phien"][0]["ten"] == "Máy kế toán"
    j = nhap(a, "a,b\r\n1,2\r\n").get_json()
    assert not j["ok"] and "host" in j["loi"]
    assert not nhap(a, TIEU_DE, trung="xoa-het").get_json()["ok"]


def test_khong_nhap_serial_va_nhieu_cot_hon_tieu_de(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    j = nhap(a, TIEU_DE + "S,,serial,,,,,,,\r\nX,,rdp,10.0.0.2,,u,,,,,thua\r\n").get_json()
    assert [x["trang_thai"] for x in j["dong"]] == ["loi", "loi"]


def test_quyen(app):
    c, _ = dn(app, "chi.xem", [cx()])
    assert c.get("/phien/api/csv/xuat", environ_overrides=ENV).status_code == 403
    assert nhap(c, TIEU_DE).status_code == 403
    assert RB.muc_can("GET", "/phien/api/csv/xuat") == "ghi"                  # 2.0.9: xuat danh sach may = it nhat Van hanh


def test_khong_luu_file_csv_tren_dia(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    nhap(a, TIEU_DE + "Dau-vet-csv,,rdp,10.0.0.77,,u,,,,mk-dau-vet\r\n", "ghi")
    for d, _ds, fs in os.walk(tmp_path):
        for f in fs:
            noi = open(os.path.join(d, f), "rb").read()
            assert b"mk-dau-vet" not in noi, f


def test_o_qua_dai_khong_gay_loi_500(app):
    a, _ = dn(app, "anh.a", [vh()])
    r = nhap(a, TIEU_DE + "A,,rdp,10.0.0.1,,u,,,\"" + "x" * 200000 + "\",\r\n")
    assert r.status_code == 200 and not r.get_json()["ok"] and "hỏng" in r.get_json()["loi"]


def test_ghi_de_thieu_cot_giu_gia_tri_cu_L1(app, tmp_path):
    """L1: ghi de bang CSV chi co cot host,user -> cot VANG giu nguyen (ten, domain, security, ghi_chu, mat khau); o CO MAT ma rong moi la xoa."""
    a, ua = dn(app, "anh.a", [vh()])
    nhap(a, "ten,host,user,domain,security,ghi_chu,mat_khau\r\nGoc,10.3.3.3,ketoan,CONGTY,nla,giu ghi chu,mk-goc-1\r\n", "ghi")
    ma = kho_cua(tmp_path, ua)["phien"][0]["ma"]
    j = nhap(a, "host,user\r\n10.3.3.3,KETOAN\r\n", "ghi", "ghi_de").get_json()
    assert j["so_da_ghi"] == 1
    p = kho_cua(tmp_path, ua)["phien"][0]
    assert (p["ma"], p["ten"], p["domain"], p["security"], p["ghi_chu"], p["user"]) == (ma, "Goc", "CONGTY", "nla", "giu ghi chu", "ketoan")
    from consolesystem.core import mat_khau_thiet_bi as MKTB
    assert MKTB.giai_ma(ua, ma, p["mk"]) == "mk-goc-1"
    nhap(a, "host,user,ghi_chu,mat_khau\r\n10.3.3.3,ketoan,,\r\n", "ghi", "ghi_de")           # o co mat nhung rong: xoa ghi chu; mat_khau rong: giu
    p = kho_cua(tmp_path, ua)["phien"][0]
    assert p["ghi_chu"] == "" and MKTB.giai_ma(ua, ma, p["mk"]) == "mk-goc-1" and p["domain"] == "CONGTY"
    nhap(a, "host,user,domain\r\n10.3.3.3,ketoan,\r\n", "ghi", "ghi_de")                    # domain co mat, rong = doi dich -> mat khau cu bi bo
    p = kho_cua(tmp_path, ua)["phien"][0]
    assert p["domain"] == "" and "mk" not in p


# ---------------------------------------------------------------------------------- (30/11)
def test_T3_ma_moi_khong_trung_nhap_2000_dong_cung_ten(app, tmp_path):
    """T-3: 2000 dong cung ten 'PC' (host khac nhau) -> du 2000 ban ghi, ma khong trung, ma moi 8 hex."""
    a, ua = dn(app, "anh.a", [vh()])
    du = TIEU_DE + "".join("PC,,rdp,10.2.%d.%d,,u,,,,\r\n" % (i // 250, i % 250) for i in range(2000))
    j = nhap(a, du, "ghi").get_json()
    assert j["ok"] and j["so_da_ghi"] == 2000
    ds = kho_cua(tmp_path, ua)["phien"]
    assert len(ds) == 2000 and len({x["ma"] for x in ds}) == 2000
    assert all(len(x["ma"].rsplit("-", 1)[1]) == 8 for x in ds)


def test_T3_ma_moi_lap_toi_khi_khong_trung(monkeypatch):
    from consolesystem.features.terminal import phien as PH
    so = iter(["aaaaaaaa", "aaaaaaaa", "bbbbbbbb"])
    monkeypatch.setattr(PH.secrets, "token_hex", lambda n: next(so))
    assert PH._ma_moi({"ten": "PC", "loai": "rdp"}, {"pc-aaaaaaaa"}) == "pc-bbbbbbbb"


def test_T3_luu_khong_ghi_de_phien_ssh_khi_trung_ma(app, tmp_path, monkeypatch):
    from consolesystem.features.terminal import phien as PH
    a, ua = dn(app, "anh.a", [vh()])
    monkeypatch.setattr(PH.secrets, "token_hex", lambda n: "12345678")
    ma1 = pj(a, "/phien/api/luu", {"loai": "ssh", "ten": "PC", "host": "10.0.0.5", "user": "admin"}).get_json()["ma"]
    so = iter(["12345678", "87654321"])
    monkeypatch.setattr(PH.secrets, "token_hex", lambda n: next(so))
    ma2 = luu_rdp(a, ten="PC", host="10.0.0.6")
    assert ma1 != ma2 and len(kho_cua(tmp_path, ua)["phien"]) == 2


def test_L4_csv_doc_trong_ram_khong_ghi_tam_ra_dia(app, monkeypatch):
    """L-4: file ~900 KB khong duoc werkzeug ghi tam ra dia (SpooledTemporaryFile tran > 500 KB)."""
    import werkzeug.formparser as FP

    class Cam:
        def __init__(self, *a, **k):
            raise AssertionError("werkzeug tao file tam")
    monkeypatch.setattr(FP, "SpooledTemporaryFile", Cam)
    a, _ = dn(app, "anh.a", [vh()])
    du = TIEU_DE + "".join("M%d,,rdp,10.3.%d.%d,,u,,,%s,\r\n" % (i, i // 250, i % 250, "g" * 430) for i in range(1900))
    assert 800 * 1024 < len(du) < 1024 * 1024
    r = nhap(a, du)
    assert r.status_code == 200 and r.get_json()["ok"], r.get_data(as_text=True)[:200]


def test_L4_qua_lon_tu_choi_truoc_khi_doc(app):
    a, _ = dn(app, "anh.a", [vh()])
    j = nhap(a, TIEU_DE + "x" * (3 * 1024 * 1024)).get_json()
    assert not j["ok"] and "1 MB" in j["loi"]


def test_L4_nginx_csv_giu_body_trong_ram():
    import re
    ng = open(os.path.join(GOC, "config", "nginx-console-pi.conf"), encoding="utf-8").read()
    m = re.search(r"location = /phien/api/csv/nhap \{(.*?)\}", ng, re.S)
    assert m, "thieu location rieng cho nhap CSV"
    assert re.search(r"client_body_buffer_size\s+2m;", m.group(1)) and re.search(r"client_max_body_size\s+2m;", m.group(1))
    assert ng.rindex("#BEGIN-208", 0, m.start()) < m.start() < ng.index("#END-208", m.start())   # trong khoi 2.0.8+ (so sanh bo cuc 1.9.5 bo qua)
