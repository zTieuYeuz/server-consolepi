"""2.0.10 GD4+GD5: cong tac that - dang nhap local/linux, MFA 2 buoc + cai bat buoc, phien co ver (chan/xoa/doi mat khau/dat lai MFA co hieu luc NGAY), man hinh cuc bo, /_auth,
trang Tai khoan, API Quan ly nguoi dung (CSRF, nhap lai mat khau, bao ve goc/Super Admin cuoi, XSS), CONSOLE_RBAC_GHI_NHAN khong bo qua dang nhap/MFA. Chay qua Flask client (khong qua giao dien)."""
import json
import os
import runpy
import sys
import tempfile
import threading

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))

from consolesystem.core import chongdoan as CD  # noqa: E402
from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import totp as T  # noqa: E402

ENV = {"REMOTE_ADDR": "192.168.1.50"}
MK = "mat-khau-thu-nghiem"
R = "/quan-ly-nguoi-dung"


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("CONSOLE_PI_LOG", tempfile.mkdtemp(prefix="cs-test-log-"))
    cu = os.getcwd()
    os.chdir(os.path.join(GOC, "src"))
    goc = threading.Thread.start
    threading.Thread.start = lambda self: None
    try:
        return runpy.run_path(os.path.join(GOC, "src", "app.py"), run_name="dev")["app"]
    finally:
        threading.Thread.start = goc
        os.chdir(cu)


@pytest.fixture(autouse=True)
def kho(tmp_path, monkeypatch):
    monkeypatch.setattr(ND, "FILE", str(tmp_path / "data" / "nguoi-dung.json"))
    monkeypatch.setattr(ND, "FILE_KHOA", str(tmp_path / "secrets" / "nguoi-dung.key"))
    ND._CACHE.update(khoa=None, doc=None)
    CD.xoa_het()
    from consolesystem.core import phan_quyen as PQ
    PQ._GHI_NHAN["gan_nhat"].clear()
    # Linux that cua may test: khong ai la sudo tru root (khong phu thuoc may chay test)
    from consolesystem.web import auth
    monkeypatch.setattr(auth, "_linux_quan_tri", lambda ten: ten == "root" or ten.startswith("sudo."))
    # 2.0.15: tai khoan goc (root/sudo) luon bi dan vao cai MFA (test rieng o test_v2015_public_a.py); bo test nay kiem QUYEN nen coi goc nhu da qua MFA
    can_cai_mfa = ND.can_cai_mfa
    monkeypatch.setattr(ND, "can_cai_mfa", lambda u: False if u.get("goc") else can_cai_mfa(u))
    yield
    CD.xoa_het()


def mo(app):
    return app.test_client()


def dang_nhap(c, ten, mk=MK):
    return c.post("/login", data={"username": ten, "password": mk}, environ_overrides=ENV)


def phien_cua(app, ten):
    """Client da dang nhap that qua /login (user local khong MFA)."""
    c = mo(app)
    r = dang_nhap(c, ten)
    assert r.status_code == 302 and r.headers["Location"] == "/", (r.status_code, r.headers.get("Location"))
    return c


def tao(ten="anh.a", nhom=None, mfa=False, **kw):
    return ND.tao_user(ten, "local", MK, mfa_bat_buoc=mfa, nhom_vai_tro=nhom or [], **kw)


def vh():
    return ND.khoi_tao_mac_dinh()["vanhanh"]


def cx():
    return ND.khoi_tao_mac_dinh()["chixem"]


def csrf_cua(c):
    with c.session_transaction() as s:
        return s.get("csrf")


def post_json(c, url, body=None, csrf=True, **ts):
    h = {"X-CSRF-Token": csrf_cua(c)} if csrf else {}
    return c.post(url, json=body or {}, headers=h, environ_overrides=ENV)


def lay_csrf(c):
    c.get("/tai-khoan", environ_overrides=ENV)          # trang khung dat token vao phien
    return csrf_cua(c)


# ================================================================================================ dang nhap
def test_dang_nhap_local_dung_sai_chan_khoa_tam(app):
    uid = tao("anh.a", [vh()])
    c = mo(app)
    assert dang_nhap(c, "anh.a", "sai-mat-khau").status_code == 200 and "Sai tài khoản" in dang_nhap(c, "khong.co", MK).get_data(as_text=True)
    r = dang_nhap(c, "ANH.A")                                  # khong phan biet hoa thuong
    assert r.status_code == 302
    with c.session_transaction() as s:
        assert s["user"] == "anh.a" and s["uid"] == uid and s["mfa_ok"] is True and s["ver"] == ND.doc()["nguoi_dung"][uid]["ver"]
    assert c.get("/nettools", environ_overrides=ENV).status_code == 200                   # Van hanh (2.0.9): vao duoc cong cu mang
    assert c.get("/cap-nhat", environ_overrides=ENV).status_code == 403                    # ... nhung khong vao duoc Cap nhat
    ND.chan(uid)
    c2 = mo(app)
    assert "Sai tài khoản" in dang_nhap(c2, "anh.a").get_data(as_text=True)                # bi chan: nhu sai mat khau (khong lo trang thai)
    CD.xoa_het()
    ND.mo_chan(uid)
    for _ in range(5):
        dang_nhap(mo(app), "anh.a", "sai")
    r = dang_nhap(mo(app), "anh.a")
    assert r.status_code == 200 and "đợi" in r.get_data(as_text=True)                       # 5 lan sai -> khoa tam, ke ca mat khau dung


def test_user_local_khong_bao_gio_roi_xuong_pam(app, monkeypatch):
    from consolesystem.web import auth
    tao("local.a", [vh()])
    monkeypatch.setattr(auth, "_xac_thuc_pam", lambda u, p: (_ for _ in ()).throw(AssertionError("khong duoc goi PAM")))
    assert "Sai tài khoản" in dang_nhap(mo(app), "local.a", "bat-ky-khac").get_data(as_text=True)


def test_dang_nhap_tai_khoan_he_thong_pam_co_ban_ghi_chua_co_va_sudo(app, monkeypatch):
    from consolesystem.web import auth
    monkeypatch.setattr(auth, "_xac_thuc_pam", lambda u, p: (True, "") if p == "pam-dung" else (False, "Sai tài khoản hoặc mật khẩu."))
    ND.khoi_tao_mac_dinh()
    ND.tao_user("pi.vh", "linux", mfa_bat_buoc=False, nhom_vai_tro=[vh()])
    c = mo(app)
    assert dang_nhap(c, "pi.vh", "pam-dung").status_code == 302
    assert c.get("/nettools", environ_overrides=ENV).status_code == 200 and c.get("/cap-nhat", environ_overrides=ENV).status_code == 403
    # chua co ban ghi + khong sudo -> tu choi dang nhap voi thong bao ro; sudo -> vao, tu tao ban ghi goc Super Admin
    r = dang_nhap(mo(app), "nguoi.la", "pam-dung")
    assert r.status_code == 200 and "chưa được cấp quyền" in r.get_data(as_text=True)
    c = mo(app)
    assert dang_nhap(c, "sudo.mot", "pam-dung").status_code == 302
    uid, u = ND.tim_theo_ten("sudo.mot")
    assert u and u["goc"] and u["super_admin"] and u["loai"] == "linux"
    assert c.get("/cap-nhat", environ_overrides=ENV).status_code != 403 and c.get(R + "/users", environ_overrides=ENV).status_code == 200


def test_root_vao_duoc_khi_kho_mat_hoac_hong(app, monkeypatch):
    from consolesystem.web import auth
    monkeypatch.setattr(auth, "_xac_thuc_pam", lambda u, p: (True, ""))
    open(ND.FILE, "w") if os.path.isdir(os.path.dirname(ND.FILE)) else os.makedirs(os.path.dirname(ND.FILE))
    open(ND.FILE, "w").write("{hong")
    ND._CACHE.update(khoa=None, doc=None)
    c = mo(app)
    assert dang_nhap(c, "root", "bat-ky").status_code == 302                                 # kho hong: root van vao (khong tao ban ghi)
    assert c.get("/cap-nhat", environ_overrides=ENV).status_code != 403 and c.get("/", environ_overrides=ENV).status_code == 200
    assert open(ND.FILE).read() == "{hong"                                                    # khong ghi de kho hong
    r = c.post(R + "/api/users", json={"ten": "xx.yy", "loai": "local", "mat_khau": MK}, headers={"X-CSRF-Token": lay_csrf(c)}, environ_overrides=ENV)
    assert r.status_code == 400 and "hỏng" in r.get_json()["loi"]


# ================================================================================================ MFA
def _cai_mfa(c, uid, buoc_lech=0):
    """Di qua API that: cai + xac nhan, tra bi mat."""
    tok = lay_csrf(c)
    ma = ND.cap_ma_ghi_danh(uid)[0] if ND.can_ma_ghi_danh(ND.doc()["nguoi_dung"][uid]) else None
    r = c.post("/tai-khoan/api/mfa/cai", json={"ma_ghi_danh": ma}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV)
    assert r.status_code == 200 and r.get_json()["ok"], r.get_data(as_text=True)
    bm = r.get_json()["bi_mat"]
    ma = T.ma_tai_buoc(bm, T.buoc_hien_tai() + buoc_lech)
    r = c.post("/tai-khoan/api/mfa/xac-nhan", json={"ma": ma}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV)
    return bm, r


def test_mfa_bat_buoc_phai_cai_truoc_khi_dung_gi_khac(app):
    uid = tao("moi.a", [vh()], mfa=True)
    c = mo(app)
    r = dang_nhap(c, "moi.a")
    assert r.status_code == 302 and r.headers["Location"] == "/tai-khoan/cai-mfa"
    for u in ("/", "/nettools", "/uem", "/logs"):
        r = c.get(u, environ_overrides=ENV)
        assert r.status_code == 302 and r.headers["Location"] == "/tai-khoan/cai-mfa", u        # mo thang URL khac van bi chan
    assert c.get("/_auth", headers={"X-Original-URI": "/term-phien/"}, environ_overrides=ENV).status_code == 403
    page = c.get("/tai-khoan/cai-mfa", environ_overrides=ENV)
    assert page.status_code == 200 and 'name="csrf"' in page.get_data(as_text=True) and 'data-trang="cai-mfa"' in page.get_data(as_text=True)
    assert c.get("/tai-khoan/api", environ_overrides=ENV).get_json()["cho_cai_mfa"] is True
    assert c.post("/tai-khoan/api/mfa/cai", json={}, environ_overrides=ENV).status_code == 403    # thieu CSRF
    bm, r = _cai_mfa(c, uid)
    assert r.status_code == 200 and r.get_json()["ok"]
    assert c.get("/nettools", environ_overrides=ENV).status_code == 200                           # cai xong: dung binh thuong, KHONG phai dang nhap lai
    with c.session_transaction() as s:
        assert s["ver"] == ND.doc()["nguoi_dung"][uid]["ver"] and s["mfa_ok"] is True
    # lan dang nhap sau co buoc 2
    c2 = mo(app)
    r = dang_nhap(c2, "moi.a")
    assert r.status_code == 302 and r.headers["Location"] == "/login/mfa"
    with c2.session_transaction() as s:
        assert "user" not in s and s["cho_mfa"]["uid"] == uid
    assert c2.get("/nettools", environ_overrides=ENV).status_code == 302 and c2.get("/nettools", environ_overrides=ENV).headers["Location"] == "/login"
    assert c2.get("/login/mfa", environ_overrides=ENV).status_code == 200
    ma_sai = c2.post("/login/mfa", data={"ma": "000000"}, environ_overrides=ENV)
    assert ma_sai.status_code == 200 and "Mã không đúng" in ma_sai.get_data(as_text=True)
    ma = T.ma_tai_buoc(bm, T.buoc_hien_tai() + 1)                                                  # buoc ke tiep: ma dung de cai (buoc hien tai) da bi dung
    r = c2.post("/login/mfa", data={"ma": ma}, environ_overrides=ENV)
    assert r.status_code == 302 and r.headers["Location"] == "/"
    assert c2.get("/nettools", environ_overrides=ENV).status_code == 200
    c3 = mo(app)
    dang_nhap(c3, "moi.a")
    r = c3.post("/login/mfa", data={"ma": ma}, environ_overrides=ENV)                              # PHAT LAI cung ma -> tu choi
    assert r.status_code == 200 and "Mã không đúng" in r.get_data(as_text=True)


def test_mfa_sai_nhieu_lan_khoa_tam_va_het_han_cho(app):
    uid = tao("khoa.a", [vh()], mfa=True)
    c = mo(app)
    dang_nhap(c, "khoa.a")
    bm, _ = _cai_mfa(c, uid)
    c2 = mo(app)
    dang_nhap(c2, "khoa.a")
    for _ in range(CD.NGUONG_CAP):
        c2.post("/login/mfa", data={"ma": "000000"}, environ_overrides=ENV)
    r = c2.post("/login/mfa", data={"ma": T.ma_tai_buoc(bm, T.buoc_hien_tai() + 1)}, environ_overrides=ENV)
    assert r.status_code == 200 and "thử lại sau" in r.get_data(as_text=True)                       # ma DUNG cung khong qua khi dang khoa
    c4 = mo(app)
    assert c4.get("/login/mfa", environ_overrides=ENV).status_code == 302                          # khong co buoc cho -> ve /login
    with c4.session_transaction() as s:
        s["cho_mfa"] = {"uid": uid, "ten": "khoa.a", "het": 1}
    assert c4.get("/login/mfa", environ_overrides=ENV).headers["Location"] == "/login"             # het han cho


def test_dat_lai_mfa_va_ghi_nhan_khong_bo_qua_dang_nhap_hay_mfa(app, monkeypatch):
    uid = tao("rs.a", [vh()], mfa=True)
    c = mo(app)
    dang_nhap(c, "rs.a")
    _cai_mfa(c, uid)
    ND.dat_lai_mfa(uid)
    assert c.get("/nettools", environ_overrides=ENV).status_code == 302                           # dat lai MFA: phien dang mo het hieu luc NGAY
    monkeypatch.setenv("CONSOLE_RBAC_GHI_NHAN", "1")
    assert mo(app).get("/uem", environ_overrides=ENV).headers["Location"] == "/login"             # cuu ho: KHONG mo cua khong mat khau
    c2 = mo(app)
    assert dang_nhap(c2, "rs.a").headers["Location"] == "/tai-khoan/cai-mfa"
    assert c2.get("/nettools", environ_overrides=ENV).headers["Location"] == "/tai-khoan/cai-mfa"  # va khong bo qua buoc cai MFA bat buoc


# ================================================================================================ phien co ver
@pytest.mark.parametrize("hanh_dong", ["chan", "xoa", "doi_mat_khau", "dat_lai_mfa_da_cai"])
def test_thay_doi_co_hieu_luc_ngay_voi_phien_dang_mo(app, hanh_dong):
    uid = tao("on.a", [vh()])
    c = phien_cua(app, "on.a")
    assert c.get("/nettools", environ_overrides=ENV).status_code == 200
    if hanh_dong == "chan":
        ND.chan(uid)
    elif hanh_dong == "xoa":
        ND.xoa_user(uid)
    elif hanh_dong == "doi_mat_khau":
        ND.dat_mat_khau(uid, "mat-khau-moi-456")
    else:
        ND.bat_dau_cai_mfa(uid)
        bm = ND._giai_ma(uid, ND.doc()["nguoi_dung"][uid]["mfa"]["cho"])
        ND.xac_nhan_cai_mfa(uid, T.ma_tai_buoc(bm, T.buoc_hien_tai()))                          # doi MFA cung tang ver -> dang xuat phien khac
    r = c.get("/nettools", environ_overrides=ENV)
    assert r.status_code == 302 and r.headers["Location"] == "/login"
    with c.session_transaction() as s:
        assert "user" not in s


def test_phien_cu_2_0_9_chi_co_ten(app):
    tao("cu.a", [vh()])
    tao("cu.b", [vh()], mfa=True)
    c = mo(app)
    with c.session_transaction() as s:
        s["user"] = "cu.a"
    assert c.get("/nettools", environ_overrides=ENV).status_code == 200                           # khong MFA: phien cu van dung duoc
    c = mo(app)
    with c.session_transaction() as s:
        s["user"] = "cu.b"
    assert c.get("/nettools", environ_overrides=ENV).headers["Location"] == "/login"             # co/bat buoc MFA: phai dang nhap lai qua luong moi
    c = mo(app)
    with c.session_transaction() as s:
        s["user"] = "nguoi.la.khong.ban.ghi"
    assert c.get("/nettools", environ_overrides=ENV).status_code == 403                          # tai khoan he thong khong sudo, khong co ban ghi: khong quyen gi


def test_local_trung_ten_tai_khoan_linux_khong_duoc_len_sudo(app):
    """User local ten 'sudo.x' (neu ton tai) KHONG duoc thua huong quyen sudo cua tai khoan he thong cung ten."""
    uid = tao("sudo.x", [vh()])
    c = phien_cua(app, "sudo.x")
    assert c.get("/cap-nhat", environ_overrides=ENV).status_code == 403
    assert c.get("/nettools", environ_overrides=ENV).status_code == 200


# ================================================================================================ man hinh cuc bo
def test_man_hinh_cuc_bo_la_nguoi_dung_ao_van_hanh(app):
    h = {"X-ConsolePi-Local": "1"}
    c = mo(app)
    assert c.get("/nettools", headers=h, environ_overrides={"REMOTE_ADDR": "127.0.0.1"}).status_code == 200            # kho trong: quyen mau Van hanh (2.0.9)
    assert c.get("/cap-nhat", headers=h, environ_overrides={"REMOTE_ADDR": "127.0.0.1"}).status_code == 403
    assert c.get(R + "/users", headers=h, environ_overrides={"REMOTE_ADDR": "127.0.0.1"}).status_code == 403
    assert c.get("/_auth", headers={**h, "X-Original-URI": "/term-phien/"}, environ_overrides={"REMOTE_ADDR": "127.0.0.1"}).status_code == 200
    assert c.get("/_auth", headers={**h, "X-Original-URI": "/term-phien/?arg=serial-ttyUSB0"}, environ_overrides={"REMOTE_ADDR": "127.0.0.1"}).status_code == 403
    assert c.get("/_auth", headers={**h, "X-Original-URI": "/term-local/"}, environ_overrides={"REMOTE_ADDR": "127.0.0.1"}).status_code == 403
    # Super Admin sua nhom cua man hinh cuc bo: thu hep -> co hieu luc
    p = ND.khoi_tao_mac_dinh()
    r = ND.tao_nhom_vai_tro("Man hinh Pi", quyen={"thiet-bi-mang": "toan"})
    ND._sua(lambda d: d.__setitem__("cuc_bo", {"nhom_vai_tro": [r]}))
    assert c.get("/nettools", headers=h, environ_overrides={"REMOTE_ADDR": "127.0.0.1"}).status_code == 403
    assert c.get("/phien", headers=h, environ_overrides={"REMOTE_ADDR": "127.0.0.1"}).status_code == 200
    assert p["vanhanh"]


def test_khong_dang_nhap_tu_mang_van_phai_dang_nhap(app):
    assert mo(app).get("/nettools", environ_overrides=ENV).headers["Location"] == "/login"
    assert mo(app).get("/_auth", headers={"X-Original-URI": "/term-phien/"}, environ_overrides=ENV).status_code == 401


# ================================================================================================ API quan ly
def super_client(app, monkeypatch):
    from consolesystem.web import auth
    monkeypatch.setattr(auth, "_xac_thuc_pam", lambda u, p: (True, "") if p == "pam-dung" else (False, "Sai tài khoản hoặc mật khẩu."))
    c = mo(app)
    assert dang_nhap(c, "root", "pam-dung").status_code == 302
    return c, lay_csrf(c)


def test_api_chi_super_admin_va_csrf(app, monkeypatch):
    tao("vh.a", [vh()])
    c = phien_cua(app, "vh.a")
    for u in (R + "/api/users", R + "/api/danh-muc", R + "/api/nhom-vai-tro", R + "/users"):
        assert c.get(u, environ_overrides=ENV).status_code == 403, u
    assert c.post(R + "/api/users", json={}, environ_overrides=ENV).status_code == 403
    assert mo(app).get(R + "/api/users", environ_overrides=ENV).status_code == 302                  # chua dang nhap -> /login
    sc, tok = super_client(app, monkeypatch)
    assert sc.post(R + "/api/users", json={"ten": "x.y.z", "loai": "local", "mat_khau": MK}, environ_overrides=ENV).status_code == 403     # thieu CSRF
    assert sc.post(R + "/api/users", json={"ten": "x.y.z", "loai": "local", "mat_khau": MK}, headers={"X-CSRF-Token": "sai"}, environ_overrides=ENV).status_code == 403
    assert sc.post(R + "/api/users", json={"ten": "x.y.z", "loai": "local", "mat_khau": MK}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV).get_json()["ok"]
    assert sc.get(R + "", environ_overrides=ENV).status_code == 302 and sc.get("/nguoi-dung", environ_overrides=ENV).headers["Location"] == R + "/users"


def test_trang_khung_co_meta_csrf_va_khong_chua_du_lieu_nguoi_dung(app, monkeypatch):
    sc, tok = super_client(app, monkeypatch)
    ND.tao_nhom_nguoi_dung('G <b>x</b> "onload=alert(1)', "mo ta <script>alert(1)</script>")
    for u, trang in ((R + "/users", "users"), (R + "/nhom-nguoi-dung", "nhom-nguoi-dung"), (R + "/nhom-vai-tro", "nhom-vai-tro"), ("/tai-khoan", "tai-khoan")):
        r = sc.get(u, environ_overrides=ENV)
        h = r.get_data(as_text=True)
        assert r.status_code == 200 and 'name="csrf" content="%s"' % csrf_cua(sc) in h and 'data-trang="%s"' % trang in h, u
        assert "G <b>x</b>" not in h and "mo ta <script>" not in h and "{{QL_" not in h and "{{CSRF" not in h and "backend:" not in h, u      # khong the mau con sot, khong nhung du lieu


def test_danh_muc_day_du_va_khop_bang_quyen(app, monkeypatch):
    sc, tok = super_client(app, monkeypatch)
    d = sc.get(R + "/api/danh-muc", environ_overrides=ENV).get_json()
    assert d["ok"] and d["csrf"] == tok
    assert {x["id"] for x in d["chuc_nang"]} == set(ND.CHUC_NANG) and {x["id"]: x["so_muc"] for x in d["chuc_nang"]} == ND.CHUC_NANG
    assert [x["id"] for x in d["tuy_chon"]] == list(ND.TUY_CHON) and d["tuy_chon"][0]["mac_dinh"] is False and "canh_bao" in d["tuy_chon"][0]
    assert {x["cha"] for x in d["chuc_nang"] if x["cha"]} == {"ag"} and len([x for x in d["chuc_nang"] if x["cha"] == "ag"]) == 5


def test_vong_doi_user_qua_api(app, monkeypatch):
    sc, tok = super_client(app, monkeypatch)
    p = ND.khoi_tao_mac_dinh()

    def goi(url, body=None, **kw):
        return sc.post(R + url, json=body or {}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV)
    r = goi("/api/users", {"ten": "long.vd", "loai": "local", "mat_khau": MK, "mfa_bat_buoc": True, "nhom_vai_tro": [p["vanhanh"]]})
    uid = r.get_json()["uid"]
    assert goi("/api/users", {"ten": "LONG.vd", "loai": "local", "mat_khau": MK}).status_code == 409                        # trung ten
    assert goi("/api/users", {"ten": "x.y.z", "loai": "local", "mat_khau": "ngan"}).status_code == 400
    assert goi("/api/users", {"ten": "az.user", "loai": "azure"}).get_json()["loi"].endswith("phiên bản kế tiếp.")
    assert goi("/api/users", {"ten": "li.nux", "loai": "linux"}).status_code == 400
    ds = sc.get(R + "/api/users", environ_overrides=ENV).get_json()["users"]
    u = next(x for x in ds if x["uid"] == uid)
    assert u == {"uid": uid, "ten": "long.vd", "loai": "local", "trang_thai": "hoat_dong", "goc": False, "super_admin": False, "nhom_vai_tro": [p["vanhanh"]], "nhom_nguoi_dung": [],
                 "mfa_bat_buoc": True, "mfa_da_cai": False, "dang_nhap_cuoi": 0, "can_ma_ghi_danh": True, "ma_ghi_danh_con_han": False}
    assert "mat_khau" not in json.dumps(ds) and "scrypt" not in json.dumps(ds) and '"ver"' not in json.dumps(ds)
    q = sc.get(R + "/api/users/%s/quyen" % uid, environ_overrides=ENV).get_json()
    assert q["ok"] and q["quyen"]["may-tram"] == {"muc": "toan", "nguon": ND.TEN_VH} and q["tuy_chon"] == {"thiet-bi-mang.serial": False, "thiet-bi-mang.remote-file": False, "thiet-bi-mang.serial-may-khach": False} and not q["super_admin"]
    assert goi("/api/users/%s/sua" % uid, {"ten": "long.vd2", "mfa_bat_buoc": False}).get_json()["ok"]
    assert ND.doc()["nguoi_dung"][uid]["ten"] == "long.vd2"
    assert goi("/api/users/%s/chan" % uid).get_json()["ok"] and ND.doc()["nguoi_dung"][uid]["trang_thai"] == "chan"
    assert goi("/api/users/%s/mo-chan" % uid).get_json()["ok"]
    # thao tac nhay cam: phai nhap lai mat khau CUA MINH (root: mat khau he thong)
    for hd, body in (("xoa", {}), ("dat-lai-mfa", {}), ("super-admin", {"bat": True}), ("mat-khau", {"mat_khau": "mat-khau-moi-789"})):
        assert goi("/api/users/%s/%s" % (uid, hd), body).status_code == 403
        assert goi("/api/users/%s/%s" % (uid, hd), dict(body, mat_khau_cua_toi="sai")).status_code == 403
    CD.xoa_het()
    assert goi("/api/users/%s/mat-khau" % uid, {"mat_khau": "mat-khau-moi-789", "mat_khau_cua_toi": "pam-dung"}).get_json()["ok"]
    assert ND.xac_thuc("long.vd2", "mat-khau-moi-789") == uid
    assert goi("/api/users/%s/super-admin" % uid, {"bat": True, "mat_khau_cua_toi": "pam-dung"}).get_json()["ok"] and ND.doc()["nguoi_dung"][uid]["super_admin"]
    assert goi("/api/users/%s/super-admin" % uid, {"bat": False, "mat_khau_cua_toi": "pam-dung"}).get_json()["ok"]
    assert goi("/api/users/%s/dat-lai-mfa" % uid, {"mat_khau_cua_toi": "pam-dung"}).get_json()["ok"]
    assert goi("/api/users/khong-co/chan").status_code == 404 and goi("/api/users/%s/lung-tung" % uid).status_code == 404
    assert goi("/api/users/%s/xoa" % uid, {"mat_khau_cua_toi": "pam-dung"}).get_json()["ok"] and uid not in ND.doc()["nguoi_dung"]


def test_bao_ve_goc_super_admin_cuoi_va_tu_huy(app, monkeypatch):
    sc, tok = super_client(app, monkeypatch)                      # root: tai khoan he thong da tu tao ban ghi goc
    rid, rec = ND.tim_theo_ten("root")
    assert rec["goc"] and rec["super_admin"]

    def goi(url, body=None):
        return sc.post(R + url, json=body or {}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV)
    for hd, body in (("chan", {}), ("xoa", {"mat_khau_cua_toi": "pam-dung"}), ("super-admin", {"bat": False, "mat_khau_cua_toi": "pam-dung"})):
        r = goi("/api/users/%s/%s" % (rid, hd), body)
        assert r.status_code == 400 and not r.get_json()["ok"], hd                              # khong tu chan/xoa/ha quyen chinh minh, cung khong dong toi tai khoan goc
    assert ND.doc()["nguoi_dung"][rid]["trang_thai"] == "hoat_dong"
    a = tao("sa.hai", super_admin=True)
    assert goi("/api/users/%s/xoa" % a, {"mat_khau_cua_toi": "pam-dung"}).get_json()["ok"]        # con goc -> xoa Super Admin khac duoc


def test_nhom_nguoi_dung_va_vai_tro_qua_api_va_cong_quyen(app, monkeypatch):
    sc, tok = super_client(app, monkeypatch)

    def goi(url, body=None):
        return sc.post(R + url, json=body or {}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV)
    uid = tao("nv.a")
    uc = phien_cua(app, "nv.a")
    assert uc.get("/nettools", environ_overrides=ENV).status_code == 403                              # chua co quyen
    rid = goi("/api/nhom-vai-tro", {"ten": "Mang", "mo_ta": "cong cu mang", "quyen": {"cong-cu-mang": "toan"}}).get_json()["rid"]
    assert goi("/api/nhom-vai-tro", {"ten": "mang", "quyen": {}}).status_code == 409
    assert goi("/api/nhom-vai-tro", {"ten": "Sai", "quyen": {"thiet-bi-mang": "xem"}}).status_code == 400
    assert goi("/api/nhom-vai-tro", {"ten": "Sai2", "quyen": {"khong-co": "toan"}}).status_code == 400
    assert goi("/api/nhom-vai-tro", {"ten": "Sai3", "quyen": {}, "tuy_chon": {"la": True}}).status_code == 400
    gid = goi("/api/nhom-nguoi-dung", {"ten": "Doi mang", "mo_ta": ""}).get_json()["gid"]
    assert goi("/api/nhom-nguoi-dung/%s/thanh-vien" % gid, {"them": [uid]}).get_json()["ok"]
    assert uc.get("/nettools", environ_overrides=ENV).status_code == 403                              # co nhom nhung nhom chua co vai tro
    assert goi("/api/nhom-nguoi-dung/%s/vai-tro" % gid, {"nhom_vai_tro": [rid]}).get_json()["ok"]
    assert uc.get("/nettools", environ_overrides=ENV).status_code == 200                              # cong quyen qua nhom, co hieu luc NGAY (khong can dang nhap lai)
    assert uc.get("/phien", environ_overrides=ENV).status_code == 403
    assert goi("/api/nhom-vai-tro/%s/luu" % rid, {"quyen": {"cong-cu-mang": "toan", "thiet-bi-mang": "toan"}, "tuy_chon": {"thiet-bi-mang.serial": True}}).get_json()["ok"]
    assert uc.get("/phien", environ_overrides=ENV).status_code == 200
    assert uc.post("/phien/api/serial-ttyUSB0/baud", json={}, environ_overrides=ENV).status_code != 403    # o tick serial BAT -> qua cong
    assert goi("/api/nhom-vai-tro/%s/luu" % rid, {"tuy_chon": {}}).get_json()["ok"]
    assert uc.post("/phien/api/serial-ttyUSB0/baud", json={}, environ_overrides=ENV).status_code == 403
    assert goi("/api/nhom-nguoi-dung/%s/thanh-vien" % gid, {"bot": [uid]}).get_json()["ok"]
    assert uc.get("/phien", environ_overrides=ENV).status_code == 403                                 # bot khoi nhom -> mat quyen ngay
    ls = sc.get(R + "/api/nhom-vai-tro", environ_overrides=ENV).get_json()["nhom"]
    assert [x["tao_san"] for x in ls][:0] == [] and all(set(x["tuy_chon"]) == set(ND.TUY_CHON) for x in ls)
    ND.khoi_tao_mac_dinh()
    tao_san = next(x for x in sc.get(R + "/api/nhom-vai-tro", environ_overrides=ENV).get_json()["nhom"] if x["tao_san"] == "vanhanh")
    assert goi("/api/nhom-vai-tro/%s/xoa" % tao_san["rid"]).status_code == 400                       # nhom tao san khong xoa duoc
    assert goi("/api/nhom-vai-tro/%s/xoa" % rid).get_json()["ok"] and goi("/api/nhom-nguoi-dung/%s/xoa" % gid).get_json()["ok"]
    assert goi("/api/nhom-vai-tro/khong-co/luu").status_code == 404 and goi("/api/nhom-nguoi-dung/khong-co/xoa").status_code == 404


def test_khong_the_tu_cap_quyen_toi_cao_qua_nhom(app, monkeypatch):
    """Nhom vai tro khong co chuc nang nao tro thanh Super Admin; user Van hanh khong goi duoc API quan ly de tu nang quyen."""
    uid = tao("leo.a", [vh()])
    c = phien_cua(app, "leo.a")
    tok = lay_csrf(c)
    for url, body in ((R + "/api/users/%s/super-admin" % uid, {"bat": True, "mat_khau_cua_toi": MK}), (R + "/api/nhom-vai-tro", {"ten": "Full", "quyen": {k: "toan" for k in ND.CHUC_NANG}}),
                      (R + "/api/users/%s/sua" % uid, {"nhom_vai_tro": []})):
        assert c.post(url, json=body, headers={"X-CSRF-Token": tok}, environ_overrides=ENV).status_code == 403, url
    assert not ND.doc()["nguoi_dung"][uid]["super_admin"]
    assert c.get("/cap-nhat", environ_overrides=ENV).status_code == 403


def test_nhat_ky_thao_tac_khong_chua_mat_khau(app, monkeypatch):
    ghi = []
    from consolesystem.core import errlog
    monkeypatch.setattr(errlog, "ghi_thao_tac", lambda *a, **k: ghi.append((a, k)))
    sc, tok = super_client(app, monkeypatch)
    sc.post(R + "/api/users", json={"ten": "nk.user", "loai": "local", "mat_khau": "mat-khau-gia-thu-nghiem"}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV)
    txt = json.dumps(ghi, ensure_ascii=False)
    assert "tạo user" in txt and "nk.user" in txt and "mat-khau-gia-thu-nghiem" not in txt and "pam-dung" not in txt


# ================================================================================================ trang Tai khoan
def test_tai_khoan_doi_mat_khau_va_mfa_cua_chinh_minh(app):
    uid = tao("tk.a", [vh()])
    c = phien_cua(app, "tk.a")
    j = c.get("/tai-khoan/api", environ_overrides=ENV).get_json()
    assert j["ok"] and j["ten"] == "tk.a" and j["doi_mat_khau_duoc"] is True and j["mfa"] == {"da_cai": False, "bat_buoc": False, "cai_luc": 0, "cai_ip": ""} and j["cho_cai_mfa"] is False and j["csrf"]
    tok = j["csrf"]
    kqs = c.post("/tai-khoan/api/mat-khau", json={"cu": MK, "moi": "mat-khau-moi-456"}, environ_overrides=ENV)
    assert kqs.status_code == 403                                                                      # thieu CSRF
    assert c.post("/tai-khoan/api/mat-khau", json={"cu": "sai", "moi": "mat-khau-moi-456"}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV).status_code == 400
    assert c.post("/tai-khoan/api/mat-khau", json={"cu": MK, "moi": "ngan"}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV).status_code == 400
    khac = mo(app)
    dang_nhap(khac, "tk.a")
    assert c.post("/tai-khoan/api/mat-khau", json={"cu": MK, "moi": "mat-khau-moi-456"}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV).get_json()["ok"]
    assert c.get("/nettools", environ_overrides=ENV).status_code == 200                               # phien NAY giu (ver cap nhat)
    assert khac.get("/nettools", environ_overrides=ENV).status_code == 302                            # phien KHAC bi dang xuat
    assert ND.xac_thuc("tk.a", "mat-khau-moi-456") == uid
    # MFA: bat -> doi mat khau can ma MFA
    bm, r = _cai_mfa(c, uid)
    assert r.get_json()["ok"]
    r = c.post("/tai-khoan/api/mat-khau", json={"cu": "mat-khau-moi-456", "moi": "mat-khau-moi-789"}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV)
    assert r.status_code == 400 and "MFA" in r.get_json()["loi"]
    r = c.post("/tai-khoan/api/mfa/doi", json={"ma_hien_tai": "000000"}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV)
    assert r.status_code == 400
    assert c.post("/tai-khoan/api/mfa/cai", json={}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV).status_code == 400      # da bat roi


def test_tai_khoan_he_thong_khong_doi_mat_khau_o_day(app, monkeypatch):
    sc, tok = super_client(app, monkeypatch)
    j = sc.get("/tai-khoan/api", environ_overrides=ENV).get_json()
    assert j["ten"] == "root" and j["loai"] == "linux" and j["doi_mat_khau_duoc"] is False
    r = sc.post("/tai-khoan/api/mat-khau", json={"cu": "a", "moi": "b" * 10}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV)
    assert r.status_code == 400


def test_vh_khong_thay_nhom_menu_quan_ly_nguoi_dung(app, monkeypatch):
    tao("m.vh", [vh()])
    h = phien_cua(app, "m.vh").get("/", environ_overrides=ENV).get_data(as_text=True)
    assert 'href="/quan-ly-nguoi-dung/users"' not in h and 'href="/tai-khoan"' in h and 'href="/nettools"' in h and 'href="/cap-nhat"' not in h
    sc, _ = super_client(app, monkeypatch)
    h = sc.get("/", environ_overrides=ENV).get_data(as_text=True)
    assert 'href="/quan-ly-nguoi-dung/users"' in h and 'href="/quan-ly-nguoi-dung/nhom-vai-tro"' in h


# ================================================================================================ /_auth theo quyen
def test_cong_auth_theo_quyen_va_phien(app):
    p = ND.khoi_tao_mac_dinh()
    tao("tb.a", [p["vanhanh"]])
    tao("cx.a", [p["chixem"]])
    c = phien_cua(app, "tb.a")
    a = lambda cl, uri: cl.get("/_auth", headers={"X-Original-URI": uri}, environ_overrides=ENV).status_code     # noqa: E731
    assert a(c, "/term-phien/") == 200 and a(c, "/uem-vnc-ws/x") == 200 and a(c, "/term-local/") == 403 and a(c, "/term-phien/?arg=serial-x") == 403
    x = phien_cua(app, "cx.a")
    assert a(x, "/term-phien/") == 403 and a(x, "/uem-vnc-ws/x") == 403                         # Chi xem (2.0.9): chuc nang 2 muc -> khong
    uid = ND.tim_theo_ten("tb.a")[0]
    ND.chan(uid)
    assert a(c, "/term-phien/") == 401                                                         # chan: terminal dang mo bi cat ngay o lan kiem tiep theo


# ================================================================================================ rà soát bảo mật T-2: ma ghi danh MFA do admin cap
def test_t2_user_bi_ep_mfa_phai_co_ma_ghi_danh_admin_cap(app):
    uid = tao("gd.a", [vh()], mfa=True)
    c = mo(app)
    assert dang_nhap(c, "gd.a").headers["Location"] == "/tai-khoan/cai-mfa"
    tok = lay_csrf(c)
    post = lambda body: c.post("/tai-khoan/api/mfa/cai", json=body, headers={"X-CSRF-Token": tok}, environ_overrides=ENV)   # noqa: E731
    r = post({})
    assert r.status_code == 400 and r.get_json()["can_ma"] is True                                  # chua co ma: khong cai duoc, khong tinh la lan thu sai
    assert post({"ma_ghi_danh": "AAAA-BBBB"}).status_code == 400                                  # ma sai / chua cap
    ma, het = ND.cap_ma_ghi_danh(uid)
    raw = open(ND.FILE, encoding="utf-8").read()
    assert ma.replace("-", "") not in raw and "scrypt" in raw                                       # chi luu bam
    assert post({"ma_ghi_danh": ma.lower().replace("-", " ")}).get_json()["ok"] is True             # khong phan biet hoa/thuong, dau cach
    bm = ND._giai_ma(uid, ND.doc()["nguoi_dung"][uid]["mfa"]["cho"])
    assert ND.xac_nhan_cai_mfa(uid, T.ma_tai_buoc(bm, T.buoc_hien_tai())) is True
    assert "ghi_danh" not in ND.doc()["nguoi_dung"][uid]["mfa"]                                      # dung mot lan
    ND.dat_lai_mfa(uid)
    with pytest.raises(ND.LoiNguoiDung):
        ND.bat_dau_cai_mfa(uid, ma)                                                                  # ma cu khong dung lai duoc sau khi dat lai


def test_t2_het_han_cap_lai_va_chan_do(app):
    uid = tao("gd.b", [vh()], mfa=True)
    ma, _ = ND.cap_ma_ghi_danh(uid, han=60, bay_gio=1000)
    with pytest.raises(ND.LoiNguoiDung):
        ND.bat_dau_cai_mfa(uid, ma, "1.1.1.1", bay_gio=1000 + 61)                                    # het han
    ma2, _ = ND.cap_ma_ghi_danh(uid)
    with pytest.raises(ND.LoiNguoiDung):
        ND.bat_dau_cai_mfa(uid, ma)                                                                  # cap lai: ma cu mat hieu luc
    for _ in range(12):
        try:
            ND.bat_dau_cai_mfa(uid, "ZZZZZ-ZZZZZ", "2.2.2.2")
        except ND.LoiNguoiDung:
            pass
    with pytest.raises(ND.LoiNguoiDung) as e:
        ND.bat_dau_cai_mfa(uid, ma2, "2.2.2.2")
    assert "sau" in str(e.value) and "giây" in str(e.value)                                           # bi khoa tam, ke ca ma dung


def test_t2_goc_va_user_khong_ep_khong_can_ma(app):
    u = tao("gd.c", [vh()], mfa=False)
    ND.bat_dau_cai_mfa(u)                                                                            # tu nguyen: khong can ma
    with pytest.raises(ND.LoiNguoiDung):
        ND.cap_ma_ghi_danh(u)
    g = ND.tao_user("goc.x", "local", MK, mfa_bat_buoc=True, goc=True)
    ND.bat_dau_cai_mfa(g)                                                                            # tai khoan goc: khong can ma


def test_t2_api_cap_ma_can_nhap_lai_mat_khau_va_khong_ghi_ma_vao_nhat_ky(app):
    ND.tao_user("qt.sa", "local", MK, mfa_bat_buoc=False, super_admin=True)
    uid = tao("gd.d", [vh()], mfa=True)
    c = phien_cua(app, "qt.sa")
    lay_csrf(c)
    url = R + "/api/users/%s/cap-ma-ghi-danh" % uid
    assert post_json(c, url, {}).status_code == 403                                                  # thieu mat khau xac nhan
    r = post_json(c, url, {"mat_khau_cua_toi": MK})
    assert r.status_code == 200 and len(r.get_json()["ma"].replace("-", "")) == 8
    u = [x for x in c.get(R + "/api/users", environ_overrides=ENV).get_json()["users"] if x["uid"] == uid][0]
    assert u["ma_ghi_danh_con_han"] is True and "ma" not in json.dumps(u).lower().replace("ma_ghi_danh", "")
    tao("gd.e", [vh()], mfa=False)
    v = phien_cua(app, "gd.e")
    lay_csrf(v)
    assert post_json(v, url, {"mat_khau_cua_toi": MK}).status_code == 403                            # nguoi thuong khong cap duoc
