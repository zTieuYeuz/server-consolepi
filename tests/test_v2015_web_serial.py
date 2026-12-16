"""2.0.15 giai doan 2: Console may khach (Web Serial). Nhat ky phien, han muc, quyen, bat buoc 2 lop + nhap lai sau 30 phut, xterm dong goi dung ban."""
import hashlib
import os
import re
import sys
import time

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import serial_may_khach as SK  # noqa: E402
from consolesystem.core import totp as TOTP  # noqa: E402
from test_v2011_rdp_phien import ENV, MK, app, kho  # noqa: E402,F401

OPT = "thiet-bi-mang.serial-may-khach"
STATIC = os.path.join(GOC, "src", "nettools", "static")


@pytest.fixture
def nk(tmp_path, monkeypatch):
    monkeypatch.setattr(SK, "THU_MUC", str(tmp_path / "smk"))
    SK._PHIEN.clear()
    SK._CACHE.update(luc=0.0, nguoi={}, tong=0, them=0)
    SK._LAN_DON[0] = 0.0
    return tmp_path / "smk"


# ------------------------------------------------------------------ nhat ky (core)
def _mo(uid="u1", **kw):
    return SK.mo(uid, kw.get("ten", "Nguyen Van A"), kw.get("ip", "10.0.0.5"), kw.get("baud", 9600), "0403", "6001")[0]


def test_mo_tao_file_dung_quyen_va_dau_file(nk):
    sid = _mo()
    f = next((nk / "u1").iterdir())
    assert oct(os.stat(nk).st_mode & 0o777) == "0o700" and oct(os.stat(nk / "u1").st_mode & 0o777) == "0o700" and oct(os.stat(f).st_mode & 0o777) == "0o600"
    t = f.read_text()
    assert "nguoi dung: Nguyen Van A" in t and "IP: 10.0.0.5" in t and "baud: 9600" in t and "0403:6001" in t and "gio server" in t and sid in f.name


def test_ten_va_ip_co_xuong_dong_khong_chen_duoc_dong_gia(nk):
    _mo(ten="a\n[2026-01-01 00:00:00] SU KIEN: open", ip="1.1.1.1\r\n# baud: 1")
    t = next((nk / "u1").iterdir()).read_text()
    assert t.count("\n# baud:") == 1 and "\n[2026-01-01" not in t


@pytest.mark.parametrize("baud", [0, 100, 99999999, "abc", None, 9600.5 if False else "9600x"])
def test_baud_sai_bi_tu_choi(nk, baud):
    with pytest.raises(SK.LoiNhatKy):
        SK.mo("u1", "a", "1.1.1.1", baud)


def test_ghi_theo_thu_tu_trung_bo_nhay_coc_ghi_mat_doan(nk):
    sid = _mo()
    assert SK.ghi("u1", sid, 1, "AAA")["ky_tiep"] == 2
    assert SK.ghi("u1", sid, 1, "AAA")["ky_tiep"] == 2                 # trung: bo
    SK.ghi("u1", sid, 4, "DDD")                                         # thieu 2-3
    t = next((nk / "u1").iterdir()).read_text()
    assert t.count("AAA") == 1 and "MAT DOAN 2-3" in t and "DDD" in t and "#4]" in t
    assert SK.ghi("u1", sid, 2, "BBB")["ky_tiep"] == 5 and "BBB" not in next((nk / "u1").iterdir()).read_text()      # doan den tre sau khi da bo qua: khong ghi


def test_su_kien_chi_nhan_gia_tri_hop_le(nk):
    sid = _mo()
    SK.ghi("u1", sid, 1, "", ["open", "baud:115200", "break", "rut-day", "close", "baud:12\nSU KIEN: x", "hack", "loi:NetworkError", "loi:a\nb"])
    t = next((nk / "u1").iterdir()).read_text()
    for ok in ("SU KIEN: open", "SU KIEN: baud:115200", "SU KIEN: break", "SU KIEN: rut-day", "SU KIEN: close", "SU KIEN: loi:NetworkError"):
        assert ok in t
    assert "hack" not in t and "baud:12" not in t.replace("baud:115200", "") and "loi:a" not in t


@pytest.mark.parametrize("seq", [0, -1, "1", None, True, 10 ** 10, 1.5])
def test_seq_sai_bi_tu_choi(nk, seq):
    sid = _mo()
    with pytest.raises(SK.LoiNhatKy):
        SK.ghi("u1", sid, seq, "x")


def test_doan_qua_lon_bi_tu_choi(nk):
    sid = _mo()
    with pytest.raises(SK.LoiNhatKy):
        SK.ghi("u1", sid, 1, "x" * (SK.TOI_DA_DOAN + 1))


def test_nguoi_khac_khong_ghi_duoc_vao_phien_cua_nguoi_dung_kia(nk):
    sid = _mo("u1")
    with pytest.raises(SK.LoiNhatKy):
        SK.ghi("u2", sid, 1, "x")
    with pytest.raises(SK.LoiNhatKy):
        SK.dong("u2", sid)


def test_han_muc_5mb_moi_phien_ghi_do_dang_roi_dung(nk, monkeypatch):
    monkeypatch.setattr(SK, "HAN_PHIEN", 2000)
    sid = _mo()
    r = SK.ghi("u1", sid, 1, "x" * 5000)
    f = next((nk / "u1").iterdir())
    assert r["dung"] == "phien" and f.stat().st_size < 2000 + 200 and "DA DAT HAN MUC" in f.read_text()
    size = f.stat().st_size
    SK.ghi("u1", sid, 2, "y" * 100)
    assert f.stat().st_size == size and SK.ghi("u1", sid, 3, "z")["dung"] == "phien"          # da dung: khong ghi them


def test_han_muc_moi_nguoi_va_tong(nk, monkeypatch):
    monkeypatch.setattr(SK, "HAN_NGUOI", 1500)
    s1 = _mo()
    SK.ghi("u1", s1, 1, "a" * 2000)
    SK._CACHE["luc"] = 0.0
    s2, canh_bao = SK.mo("u1", "a", "1.1.1.1", 9600)
    assert "100 MB" in canh_bao and SK.ghi("u1", s2, 1, "b")["dung"] == "nguoi"
    s3 = SK.mo("u2", "b", "1.1.1.1", 9600)[0]                                              # nguoi khac van ghi duoc
    assert SK.ghi("u2", s3, 1, "ok")["dung"] is None
    monkeypatch.setattr(SK, "HAN_TONG", 10)
    SK._CACHE["luc"] = 0.0
    assert SK.ghi("u2", s3, 2, "x")["dung"] == "tong"


def test_toi_da_phien_dang_mo_va_phien_bo_roi_het_han(nk, monkeypatch):
    for _ in range(SK.TOI_DA_PHIEN_MO):
        _mo()
    with pytest.raises(SK.LoiNhatKy):
        _mo()
    for p in SK._PHIEN.values():
        p["luc"] -= 700                                                                     # tab dong khong bao: 10 phut -> giai phong
    assert _mo()


def test_don_dep_30_ngay_chi_xoa_file_nhat_ky_cu(nk):
    sid = _mo()
    f = next((nk / "u1").iterdir())
    cu = time.time() - 31 * 86400
    os.utime(f, (cu, cu))
    (nk / "u1" / "khong-phai-nhat-ky.txt").write_text("giu")
    assert SK.don_dep() == 1 and not f.exists() and (nk / "u1" / "khong-phai-nhat-ky.txt").exists()
    gan = nk / "u1" / ("20261201-000000-" + "a" * 16 + ".log")
    gan.write_text("x")
    os.utime(gan, (time.time() - 29 * 86400,) * 2)
    assert SK.don_dep() == 0 and gan.exists()
    assert SK.don_dep() == 0                                                                 # khong co thu muc van khong loi
    assert sid


def test_don_dep_khong_xoa_thu_muc_vua_tao(nk):
    _mo("moi")
    assert (nk / "moi").is_dir() and len(list((nk / "moi").iterdir())) == 1


def test_doc_chi_nhan_ten_hop_le_khong_di_ra_ngoai(nk):
    sid = _mo()
    tep = next((nk / "u1").iterdir()).name
    assert "SU KIEN" not in SK.doc("u1", tep) and "baud" in SK.doc("u1", tep)
    (nk / "secret.log").write_text("bi mat")
    for uid, t in (("../", tep), ("u1", "../../secret.log"), ("u1", "x.log"), ("", tep), ("u1", tep + "/"), ("u1/../u1", tep)):
        with pytest.raises(SK.LoiNhatKy):
            SK.doc(uid, t)
    link = nk / "u1" / ("20261201-000000-" + "b" * 16 + ".log")
    os.symlink(nk / "secret.log", link)
    with pytest.raises(SK.LoiNhatKy):
        SK.doc("u1", link.name)
    assert sid


# ------------------------------------------------------------------ xterm dong goi
def test_xterm_dong_goi_dung_ban_va_sha256():
    d = os.path.join(STATIC, "xterm")
    readme = open(os.path.join(d, "README.md"), encoding="utf-8").read()
    assert "@xterm/xterm | 6.0.0" in readme and "@xterm/addon-fit | 0.11.0" in readme and "MIT" in readme
    for ten in ("xterm.js", "xterm.css", "addon-fit.js", "LICENSE", "LICENSE-addon-fit"):
        h = hashlib.sha256(open(os.path.join(d, ten), "rb").read()).hexdigest()
        assert "`%s`: %s" % (ten, h) in readme, ten
    assert b"Permission is hereby granted" in open(os.path.join(d, "LICENSE"), "rb").read()


def test_khong_tai_tu_cdn():
    for f in ("serial-may-khach.js",):
        t = open(os.path.join(STATIC, f), encoding="utf-8").read()
        assert not re.search(r"""(src|href|import|fetch\()\s*[=(]?\s*['"]https?://""", t), f
    p = open(os.path.join(GOC, "src", "consolesystem", "features", "terminal", "serial_may_khach.py"), encoding="utf-8").read()
    assert "cdn" not in p.lower() and "unpkg" not in p and "jsdelivr" not in p


# ------------------------------------------------------------------ route: quyen, 2 lop, het han 30 phut
def _phien(app, ten, tuy_chon=True, super_admin=False, mfa=True, tuoi=0):
    """Tao user + dat phien truc tiep (bo qua buoc nhap ma luc dang nhap). tuoi = so giay ke tu lan xac thuc gan nhat."""
    nhom = []
    if tuy_chon:
        nhom = [ND.tao_nhom_vai_tro("nhom-" + ten, quyen={"thiet-bi-mang": "toan"}, tuy_chon={OPT: True})]
    uid = ND.tao_user(ten, "local", MK, mfa_bat_buoc=False, nhom_vai_tro=nhom, super_admin=super_admin)
    bm = None
    if mfa:
        bm, _ = ND.bat_dau_cai_mfa(uid)
        t0 = time.time() - 300
        assert ND.xac_nhan_cai_mfa(uid, TOTP.ma_tai_buoc(bm, TOTP.buoc_hien_tai(t0)), bay_gio=t0)
    c = app.test_client()
    rec = ND.doc()["nguoi_dung"][uid]
    with c.session_transaction() as s:
        s.update(user=ten, uid=uid, ver=rec["ver"], mfa_ok=True, xac_thuc_luc=time.time() - tuoi, csrf="tok-csrf")
    return c, uid, bm


def _post(c, url, body=None, csrf="tok-csrf"):
    return c.post(url, json=body or {}, headers={"X-CSRF-Token": csrf} if csrf else {}, environ_overrides=ENV)


def test_quyen_mac_dinh_tat_va_phai_dang_nhap(app, kho):
    assert app.test_client().get("/serial-may-khach", environ_overrides=ENV).status_code == 302
    c, _, _ = _phien(app, "nv.khong.opt", tuy_chon=False)
    assert c.get("/serial-may-khach", environ_overrides=ENV).status_code == 403
    assert _post(c, "/serial-may-khach/phien/mo", {"baud": 9600}).status_code == 403
    c2, _, _ = _phien(app, "nv.co.opt")
    assert c2.get("/serial-may-khach", environ_overrides=ENV).status_code == 200


def test_trang_co_permissions_policy_serial_self_va_xterm_khong_cdn(app, kho):
    c, _, _ = _phien(app, "nv.a")
    r = c.get("/serial-may-khach", environ_overrides=ENV)
    t = r.get_data(as_text=True)
    assert r.headers["Permissions-Policy"] == "serial=(self)"
    assert "/serial-may-khach/tinh/xterm/xterm.js" in t and "Không thấy cổng?" in t and "067b" in t and "dialout" in t and 'data-csrf="tok-csrf"' in t
    assert c.get("/", environ_overrides=ENV).headers["Permissions-Policy"] == "serial=()"          # trang khac van khoa serial


def test_bat_buoc_hai_lop_ke_ca_super_admin(app, kho):
    for ten, sa in (("nv.khong.mfa", False), ("sa.khong.mfa", True)):
        c, _, _ = _phien(app, ten, super_admin=sa, mfa=False)
        r = c.get("/serial-may-khach", environ_overrides=ENV)
        assert r.status_code == 403 and "xác thực 2 lớp" in r.get_data(as_text=True)
        j = _post(c, "/serial-may-khach/phien/mo", {"baud": 9600})
        assert j.status_code == 403 and j.get_json()["can"] == "can-cai-mfa"


def test_het_han_30_phut_chan_api_va_nhap_lai_ma(app, kho, nk):
    c, uid, bm = _phien(app, "nv.b", tuoi=29 * 60)
    assert _post(c, "/serial-may-khach/phien/mo", {"baud": 9600}).status_code == 200            # 29 phut: con hieu luc
    c, uid, bm = _phien(app, "nv.c", tuoi=31 * 60)
    r = _post(c, "/serial-may-khach/phien/mo", {"baud": 9600})
    assert r.status_code == 401 and r.get_json()["can"] == "het-han"
    p = c.get("/serial-may-khach", environ_overrides=ENV)
    assert p.status_code == 200 and 'data-het-han="1"' in p.get_data(as_text=True)            # trang van vao de nhap lai ma
    assert _post(c, "/serial-may-khach/xac-thuc", {"ma": "000000"}).status_code == 403
    assert _post(c, "/serial-may-khach/xac-thuc", {"ma": TOTP.ma_tai_buoc(bm, TOTP.buoc_hien_tai())}).get_json()["ok"] is True
    assert _post(c, "/serial-may-khach/phien/mo", {"baud": 9600}).status_code == 200


def test_phien_cu_khong_co_moc_xac_thuc_phai_nhap_lai(app, kho):
    c, _, _ = _phien(app, "nv.d")
    with c.session_transaction() as s:
        s.pop("xac_thuc_luc")
    assert _post(c, "/serial-may-khach/phien/mo", {"baud": 9600}).status_code == 401


def test_dang_nhap_dat_moc_xac_thuc(app, kho):
    ND.tao_user("nv.e", "local", MK, mfa_bat_buoc=False)
    c = app.test_client()
    c.post("/login", data={"username": "nv.e", "password": MK}, environ_overrides=ENV)
    with c.session_transaction() as s:
        assert time.time() - s["xac_thuc_luc"] < 5


def test_api_can_csrf(app, kho, nk):
    c, _, _ = _phien(app, "nv.f")
    assert _post(c, "/serial-may-khach/phien/mo", {"baud": 9600}, csrf=None).status_code == 403
    assert _post(c, "/serial-may-khach/phien/mo", {"baud": 9600}, csrf="sai").status_code == 403
    assert _post(c, "/serial-may-khach/xac-thuc", {"ma": "1"}, csrf=None).status_code == 403
    assert _post(c, "/serial-may-khach/phien/mo", {"baud": 9600}).status_code == 200


def test_luong_mo_ghi_dong_va_khong_ghi_phim(app, kho, nk):
    c, uid, _ = _phien(app, "nv.g")
    j = _post(c, "/serial-may-khach/phien/mo", {"baud": 9600, "vid": "0403", "pid": "6001"}).get_json()
    sid = j["sid"]
    assert _post(c, "/serial-may-khach/phien/%s/ghi" % sid, {"seq": 1, "d": "Router#", "ev": ["open"]}).get_json()["ky_tiep"] == 2
    assert _post(c, "/serial-may-khach/phien/%s/ghi" % sid, {"seq": "x"}).status_code == 400
    assert _post(c, "/serial-may-khach/phien/khong-co/ghi", {"seq": 1}).status_code == 404
    assert _post(c, "/serial-may-khach/phien/%s/dong" % sid).get_json()["ok"]
    t = next((nk / uid).iterdir()).read_text()
    assert "nguoi dung: nv.g" in t and "Router#" in t and "DONG PHIEN" in t


def test_nguoi_khac_khong_ghi_vao_phien_cua_nguoi_khac_qua_api(app, kho, nk):
    c1, _, _ = _phien(app, "nv.h1")
    c2, _, _ = _phien(app, "nv.h2")
    sid = _post(c1, "/serial-may-khach/phien/mo", {"baud": 9600}).get_json()["sid"]
    assert _post(c2, "/serial-may-khach/phien/%s/ghi" % sid, {"seq": 1, "d": "x"}).status_code == 404


def test_nhat_ky_chi_super_admin_xem_va_thoat_html(app, kho, nk):
    c, uid, _ = _phien(app, "nv.i")
    sid = _post(c, "/serial-may-khach/phien/mo", {"baud": 9600}).get_json()["sid"]
    _post(c, "/serial-may-khach/phien/%s/ghi" % sid, {"seq": 1, "d": "<script>alert(1)</script>\x1b[31m"})
    tep = next((nk / uid).iterdir()).name
    assert c.get("/serial-may-khach/nhat-ky", environ_overrides=ENV).status_code == 403             # co tuy chon van khong xem duoc
    assert c.get("/serial-may-khach/nhat-ky/%s/%s" % (uid, tep), environ_overrides=ENV).status_code == 403
    sa, _, _ = _phien(app, "sa.xem", tuy_chon=False, super_admin=True)
    ds = sa.get_data if False else sa.get("/serial-may-khach/nhat-ky", environ_overrides=ENV)
    assert ds.status_code == 200 and "nv.i" in ds.get_data(as_text=True)
    r = sa.get("/serial-may-khach/nhat-ky/%s/%s" % (uid, tep), environ_overrides=ENV)
    t = r.get_data(as_text=True)
    assert r.status_code == 200 and "&lt;script&gt;alert(1)&lt;/script&gt;" in t and "<script>alert(1)" not in t and "\\x1b[31m" in t
    assert r.headers["Cache-Control"] == "no-store"
    assert sa.get("/serial-may-khach/nhat-ky/%s/..%%2F..%%2Fetc%%2Fpasswd" % uid, environ_overrides=ENV).status_code == 404


def test_tep_tinh_chi_phuc_vu_danh_sach_cho_phep(app, kho):
    c, _, _ = _phien(app, "nv.j")
    for ten in ("xterm/xterm.js", "xterm/addon-fit.js", "xterm/xterm.css", "serial-may-khach.js"):
        r = c.get("/serial-may-khach/tinh/" + ten, environ_overrides=ENV)
        assert r.status_code == 200 and r.headers["X-Content-Type-Options"] == "nosniff", ten
    for ten in ("xterm/README.md", "xterm/LICENSE", "../vkeyboard.js", "novnc/core/rfb.js", "xterm/../serial-may-khach.js"):
        assert c.get("/serial-may-khach/tinh/" + ten, environ_overrides=ENV).status_code in (404, 308), ten
    assert app.test_client().get("/serial-may-khach/tinh/xterm/xterm.js", environ_overrides=ENV).status_code == 302          # can dang nhap


def test_man_hinh_cuc_bo_khong_dung_duoc(app, kho):
    r = app.test_client().get("/serial-may-khach", environ_overrides=ENV, headers={"X-ConsolePi-Local": "1"})
    assert r.status_code in (302, 403)


def test_tuy_chon_khai_bao_day_du():
    from consolesystem.core import phan_quyen as PQ
    from consolesystem.features.rbac import quanly
    assert OPT in ND.TUY_CHON and PQ.SERIAL_MAY_KHACH == OPT and OPT in quanly.HIEN_THI_TUY_CHON
    ok, ly = PQ.quyet_dinh(PQ.NguCanh(False, {"thiet-bi-mang": "toan"}, {}), "GET", "/serial-may-khach")
    assert not ok and ly == "thieu-tuy-chon:" + OPT
    assert PQ.quyet_dinh(PQ.NguCanh(False, {"thiet-bi-mang": "toan"}, {OPT: True}), "GET", "/serial-may-khach")[0]
    assert not PQ.quyet_dinh(PQ.NguCanh(False, {"thiet-bi-mang": "toan"}, {OPT: True}), "GET", "/serial-may-khach/nhat-ky")[0]
    assert PQ.quyet_dinh(PQ.NguCanh(True), "GET", "/serial-may-khach/nhat-ky")[0]


def test_gioi_han_so_file_moi_nguoi(nk, monkeypatch):
    monkeypatch.setattr(SK, "TOI_DA_FILE", 3)
    for _ in range(3):
        sid = _mo()
        SK.dong("u1", sid)
    with pytest.raises(SK.LoiNhatKy):
        _mo()
    assert _mo("u2")


def test_js_chia_doan_theo_ky_tu_va_gui_mot_yeu_cau_khi_dong_tab():
    t = open(os.path.join(STATIC, "serial-may-khach.js"), encoding="utf-8").read()
    assert 16000 * 3 < SK.TOI_DA_DOAN                       # 3 byte/ky tu UTF-8 toi da van nho hon gioi han server
    assert "d.seq = ++seq" in t and "guiHet" in t
