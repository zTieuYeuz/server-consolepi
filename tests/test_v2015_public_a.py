"""2.0.15 truoc khi public: A1 tai khoan goc (root/sudo tu tao) bat buoc MFA - ca ban ghi cu, khong khoa ngoai; A2 chong doan luu xuong dia; A3 het han khi khong thao tac."""
import os
import sys

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import totp as TOTP  # noqa: E402
from test_v2011_rdp_phien import ENV, MK, app, dn, kho  # noqa: E402,F401

CAI = "/tai-khoan/cai-mfa"


def _csrf(c):
    c.get("/tai-khoan", environ_overrides=ENV)
    with c.session_transaction() as s:
        return {"X-CSRF-Token": s["csrf"]}


def _cai_mfa(c, uid):
    """Cai MFA tu dau den cuoi KHONG co ma ghi danh. Tra bi mat TOTP."""
    h = _csrf(c)
    r = c.post("/tai-khoan/api/mfa/cai", json={}, headers=h, environ_overrides=ENV).get_json()
    assert r["ok"], r
    ma = TOTP.ma_tai_buoc(r["bi_mat"], TOTP.buoc_hien_tai())
    assert c.post("/tai-khoan/api/mfa/xac-nhan", json={"ma": ma}, headers=h, environ_overrides=ENV).get_json()["ok"]
    assert ND.doc()["nguoi_dung"][uid]["mfa"]["da_cai"]
    return r["bi_mat"]


def _pam(monkeypatch):
    from consolesystem.web import auth
    monkeypatch.setattr(auth, "_xac_thuc_pam", lambda ten, mk: (ten == "root" and mk == MK, ""))


# ------------------------------------------------------------------------------------------------ A1
def test_a1_root_tu_tao_bi_ep_mfa_va_cai_duoc_khong_can_ma_ghi_danh(app, monkeypatch):
    _pam(monkeypatch)
    c = app.test_client()
    r = c.post("/login", data={"username": "root", "password": MK}, environ_overrides=ENV)
    assert r.status_code == 302 and r.headers["Location"].endswith(CAI)
    uid, u = ND.tim_theo_ten("root")
    assert u["goc"] and u["mfa"]["bat_buoc"] is True                         # ban ghi MOI tao da la bat buoc (khong chi nho co "goc")
    assert c.get("/", environ_overrides=ENV).headers["Location"].endswith(CAI)         # chua cai: chua dung duoc gi khac
    assert c.get("/tai-khoan", environ_overrides=ENV).status_code == 200                 # trang cai van mo (khong khoa ngoai)
    _cai_mfa(c, uid)                                                         # khong ma ghi danh
    assert c.get("/", environ_overrides=ENV).status_code == 200
    c2 = app.test_client()                                                   # lan sau: pass + ma TOTP
    r = c2.post("/login", data={"username": "root", "password": MK}, environ_overrides=ENV)
    assert r.status_code == 302 and r.headers["Location"].endswith("/login/mfa")


def test_a1_ban_ghi_goc_cu_bat_buoc_false_van_bi_ep_o_lan_dang_nhap_sau(app, monkeypatch):
    _pam(monkeypatch)
    ND.khoi_tao_mac_dinh()
    uid = ND.tao_user("root", "linux", mfa_bat_buoc=False, goc=True, super_admin=True)          # ban ghi tao boi ban cu
    assert ND.doc()["nguoi_dung"][uid]["mfa"]["bat_buoc"] is False
    c = app.test_client()
    r = c.post("/login", data={"username": "root", "password": MK}, environ_overrides=ENV)
    assert r.headers["Location"].endswith(CAI)
    assert ND.mo_ta_cong_khai(uid)["mfa_bat_buoc"] is True
    _cai_mfa(c, uid)
    assert c.get("/", environ_overrides=ENV).status_code == 200


def test_a1_doi_chung_nguoi_khong_phai_goc_khong_bi_ep(app):
    c, uid = dn(app, "nv.thuong", [])                                        # mfa_bat_buoc=False, khong goc
    assert c.get("/", environ_overrides=ENV).status_code == 200
    assert ND.can_cai_mfa(ND.doc()["nguoi_dung"][uid]) is False


def test_a1_quan_tri_khong_tat_duoc_mfa_cua_goc_nhung_tat_duoc_cua_nguoi_khac(kho):
    g = ND.tao_user("root", "linux", mfa_bat_buoc=True, goc=True, super_admin=True)
    n = ND.tao_user("nv.a", "local", MK, mfa_bat_buoc=True)
    with pytest.raises(ND.LoiNguoiDung):
        ND.sua_user(g, mfa_bat_buoc=False)
    ND.sua_user(n, mfa_bat_buoc=False)
    assert ND.doc()["nguoi_dung"][n]["mfa"]["bat_buoc"] is False and ND.doc()["nguoi_dung"][g]["mfa"]["bat_buoc"] is True


def test_a1_nguoi_khong_goc_van_can_ma_ghi_danh(kho):
    n = ND.tao_user("nv.a", "local", MK, mfa_bat_buoc=True)
    with pytest.raises(ND.LoiNguoiDung):
        ND.bat_dau_cai_mfa(n, None)                                          # doi chung: chi tai khoan goc duoc mien ma


def test_a1_chuyen_nguoidung_tao_goc_bat_buoc(tmp_path, monkeypatch):
    from consolesystem.core import chuyen_nguoidung as CN
    monkeypatch.setattr(CN, "nguoi_he_thong", lambda: ("pi", []))
    root = str(tmp_path)
    os.makedirs(os.path.join(root, "data"), exist_ok=True)
    open(os.path.join(root, ".bo-cuc-moi"), "w").close()
    with ND.kho_tai(*CN.duong_kho(root)):
        CN.chuyen(root)
        d = ND.doc()["nguoi_dung"]
        assert d and all(u["mfa"]["bat_buoc"] for u in d.values() if u["goc"])


def test_a1_cuu_ho_tat_mfa_goc_khong_khoa_ngoai_va_nguoi_khac_tat_that(app, monkeypatch, tmp_path):
    import subprocess
    _pam(monkeypatch)
    c = app.test_client()
    c.post("/login", data={"username": "root", "password": MK}, environ_overrides=ENV)
    uid, _ = ND.tim_theo_ten("root")
    _cai_mfa(c, uid)
    n = ND.tao_user("nv.a", "local", MK, mfa_bat_buoc=True)
    ma = ND.cap_ma_ghi_danh(n)[0]
    bm, _ = ND.bat_dau_cai_mfa(n, ma)
    ND.xac_nhan_cai_mfa(n, TOTP.ma_tai_buoc(bm, TOTP.buoc_hien_tai()), "", None)
    root = str(tmp_path / "goc")                                              # chay script tren BAN SAO kho hien tai
    os.makedirs(os.path.join(root, "data"))
    open(os.path.join(root, ".bo-cuc-moi"), "w").close()
    import shutil
    shutil.copy(ND.FILE, os.path.join(root, "data", "nguoi-dung.json"))
    os.makedirs(os.path.join(root, "secrets"), exist_ok=True)
    shutil.copy(ND.FILE_KHOA, os.path.join(root, "secrets", "nguoi-dung.key"))

    def cuu(*a):
        return subprocess.run([sys.executable, os.path.join(GOC, "src", "scripts", "nguoidung-cuu-ho.py"), "--thu-muc", root, *a], capture_output=True, text=True, timeout=60)
    r = cuu("--tat-mfa", "root")
    assert r.returncode == 0 and "luon bat buoc" in r.stdout
    r = cuu("--tat-mfa", "nv.a")
    assert r.returncode == 0 and "luon bat buoc" not in r.stdout
    ls = cuu("--liet-ke").stdout
    assert [x for x in ls.splitlines() if x.startswith("root")][0].endswith("mfa=bat-buoc-chua-cai")           # goc: van bat buoc
    assert [x for x in ls.splitlines() if x.startswith("nv.a")][0].endswith("mfa=khong")                       # nguoi khac: tat that
    shutil.copy(os.path.join(root, "data", "nguoi-dung.json"), ND.FILE)
    ND._CACHE.update(khoa=None, doc=None)
    c2 = app.test_client()                                                    # root dat lai MFA -> dang nhap bang mat khau, duoc dan cai lai (khong khoa ngoai)
    r = c2.post("/login", data={"username": "root", "password": MK}, environ_overrides=ENV)
    assert r.headers["Location"].endswith(CAI)
    _cai_mfa(c2, uid)


def test_a1_man_hinh_kiosk_va_cuu_ho_rbac_reset_van_dung_duoc(app, monkeypatch, tmp_path):
    h = {"X-ConsolePi-Local": "1"}
    L = {"REMOTE_ADDR": "127.0.0.1"}
    assert app.test_client().get("/nettools", headers=h, environ_overrides=L).status_code == 200          # kiosk khong cookie: nhu cu
    import subprocess
    root = tmp_path / "g"
    (root / "data").mkdir(parents=True)
    (root / "data" / "nguoi-dung.json").write_text("{}")
    (root / ".bo-cuc-moi").write_text("")
    r = subprocess.run([sys.executable, os.path.join(GOC, "src", "scripts", "rbac-reset.py")], capture_output=True, text=True, timeout=60, env=dict(os.environ, CONSOLE_PI_DATA=str(root)))
    assert r.returncode == 0 and not (root / "data" / "nguoi-dung.json").exists()
    _pam(monkeypatch)                                                         # sau reset: root tu tao lai, bi ep MFA nhung vao duoc trang cai
    c = app.test_client()
    assert c.post("/login", data={"username": "root", "password": MK}, environ_overrides=ENV).headers["Location"].endswith(CAI)


def test_a1_kiosk_co_cookie_phien_goc_cu_bi_dan_vao_cai_mfa(app, monkeypatch):
    """Vi tri biet truoc: phien goc (mfa_ok sai) di qua cong kiosk: nhanh phien chay truoc -> trang cai MFA (khong the vao dashboard)."""
    _pam(monkeypatch)
    c = app.test_client()
    c.post("/login", data={"username": "root", "password": MK}, environ_overrides=ENV)
    r = c.get("/nettools", headers={"X-ConsolePi-Local": "1"}, environ_overrides={"REMOTE_ADDR": "127.0.0.1"})
    assert r.status_code == 302 and r.headers["Location"].endswith(CAI)
