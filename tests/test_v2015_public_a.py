"""2.0.15 truoc khi public: A1 tai khoan goc (root/sudo tu tao) bat buoc MFA - ca ban ghi cu, khong khoa ngoai; A2 chong doan luu xuong dia; A3 het han khi khong thao tac."""
import os
import sys
import time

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


# ------------------------------------------------------------------------------------------------ A2 chong doan luu xuong dia
def _khoi_dong_lai():
    """Gia lap dich vu khoi dong lai: bo nho sach, chua nap tep."""
    from consolesystem.core import chongdoan as CD
    CD._ds.clear()
    CD._quen.clear()
    CD._mtime[0] = "chua-nap"


def _khoa_cap(CD, ten="ke.tan.cong", ip="198.51.100.7", t0=1_800_000_000):
    for _ in range(CD.NGUONG_CAP):
        CD.thu(ten, ip, t0)
    return t0


def test_a2_khoa_con_sau_khoi_dong_lai_va_tep_0600():
    from consolesystem.core import chongdoan as CD
    t0 = _khoa_cap(CD)
    assert CD.thu("ke.tan.cong", "198.51.100.7", t0 + 1)[0] > 0
    assert (os.stat(CD.FILE).st_mode & 0o777) == 0o600
    _khoi_dong_lai()
    cho, the = CD.thu("ke.tan.cong", "198.51.100.7", t0 + 2)
    assert cho > 0 and the is None                                           # van bi khoa
    assert CD.thu("nguoi.khac", "198.51.100.8", t0 + 2)[0] == 0              # doi chung: nguoi khac khong bi anh huong


def test_a2_doi_chung_khong_luu_thi_mat_khi_khoi_dong_lai(monkeypatch):
    from consolesystem.core import chongdoan as CD
    monkeypatch.setattr(CD, "_luu", lambda ngay: None)                       # hanh vi CU (chi bo nho)
    t0 = _khoa_cap(CD)
    _khoi_dong_lai()
    assert CD.thu("ke.tan.cong", "198.51.100.7", t0 + 2)[0] == 0


def test_a2_nho_cap_da_dang_nhap_dung_cung_con_sau_khoi_dong_lai():
    from consolesystem.core import chongdoan as CD
    t0 = 1_800_000_000
    CD.xong(CD.thu("chu", "203.0.113.5", t0)[1], "dung", t0)
    CD._ghi_cuoi[0] = 0.0
    CD._luu(True)
    _khoi_dong_lai()
    CD.thu("nguoi.khac", "203.0.113.9", t0 + 5)                              # yeu cau dau tien sau khoi dong nap tep
    assert CD._tin("chu", "203.0.113.5", t0 + 10)


def test_a2_gioi_han_kich_thuoc_tep_lon_bi_bo_qua_va_dang_nhap_van_chay():
    from consolesystem.core import chongdoan as CD
    with open(CD.FILE, "w") as f:
        f.write('{"ds": {"p:x|1.1.1.1": [99, 1799999999, 1900000000]}, "pad": "%s"}' % ("a" * (CD.TOI_DA_TEP + 10)))
    assert CD.thu("x", "1.1.1.1", 1_800_000_000)[0] == 0                     # tep qua lon: khong nap, khong khoa


@pytest.mark.parametrize("noi_dung", ["khong phai json", "[1,2,3]", '{"ds": 5}', '{"ds": {"k": "xau"}}', '{"ds": {"k": [1]}, "quen": [[1,2]]}', "", '{"ds": {"p:a|1.1.1.1": [NaN, 1, 2]}}'])
def test_a2_tep_hong_hoac_la_thi_bo_qua_khong_nem_loi(noi_dung):
    from consolesystem.core import chongdoan as CD
    with open(CD.FILE, "w") as f:
        f.write(noi_dung)
    assert CD.thu("a", "1.1.1.1", 1_800_000_000)[0] == 0


def test_a2_tep_bi_sua_khoa_qua_dai_bi_ep_ve_toi_da():
    from consolesystem.core import chongdoan as CD
    t0 = 1_800_000_000
    with open(CD.FILE, "w") as f:
        f.write('{"ds": {"p:a|1.1.1.1": [9, %d, %d]}}' % (t0, t0 + 10 ** 9))          # khoa "30 nam" do tep bi sua / dong ho nhay
    cho = CD.thu("a", "1.1.1.1", t0 + 1)[0]
    assert 0 < cho <= CD.KHOA_TOI_DA + 1
    assert CD.thu("a", "1.1.1.1", t0 + CD.KHOA_TOI_DA + 5)[0] == 0


def test_a2_loi_ghi_khong_lam_hong_dang_nhap(monkeypatch, app, kho):
    from consolesystem.core import chongdoan as CD
    from consolesystem.web import auth

    def hong(*a, **k):
        raise OSError("het cho")
    monkeypatch.setattr(CD, "ghi_json", hong)
    monkeypatch.setattr(auth, "_xac_thuc_pam", lambda ten, mk: (mk == "dung", "" if mk == "dung" else "Sai tài khoản hoặc mật khẩu."))
    monkeypatch.setattr(auth, "_linux_quan_tri", lambda ten: True)
    c = app.test_client()
    for _ in range(CD.NGUONG_CAP):
        assert c.post("/login", data={"username": "u1", "password": "sai"}, environ_overrides=ENV).status_code in (200, 401, 403)
    r = c.post("/login", data={"username": "u2", "password": "dung"}, environ_overrides=ENV)           # nguoi khac van vao duoc du khong ghi duoc tep
    assert r.status_code == 302


def test_a2_ghi_giam_tai_nhung_ghi_ngay_khi_khoa_bat_dau(monkeypatch):
    from consolesystem.core import chongdoan as CD
    n = []
    ghi_that = CD.ghi_json
    monkeypatch.setattr(CD, "ghi_json", lambda *a, **k: (n.append(1), ghi_that(*a, **k))[1])
    t0 = 1_800_000_000
    for i in range(CD.NGUONG_CAP - 1):
        CD.thu("a", "1.1.1.1", t0 + i)
    assert len(n) == 1                                                       # 4 lan sai duoi nguong: chi 1 lan ghi (giam mon the SD)
    CD.thu("a", "1.1.1.1", t0 + 10)                                          # lan thu 5: khoa bat dau -> ghi NGAY
    assert len(n) == 2


def test_a2_quan_tri_go_khoa_tai_may_dich_vu_dang_chay_thay_ngay(tmp_path, monkeypatch):
    import subprocess
    from consolesystem.core import chongdoan as CD
    root = tmp_path / "goc"
    (root / "data").mkdir(parents=True)
    (root / ".bo-cuc-moi").write_text("")
    monkeypatch.setattr(CD, "FILE", str(root / "data" / "chong-doan.json"))
    CD._mtime[0] = "chua-nap"
    t0 = _khoa_cap(CD, t0=__import__("time").time())
    assert os.path.exists(CD.FILE) and CD.thu("ke.tan.cong", "198.51.100.7", t0 + 1)[0] > 0
    r = subprocess.run([sys.executable, os.path.join(GOC, "src", "scripts", "nguoidung-cuu-ho.py"), "--thu-muc", str(root), "--mo-khoa-dang-nhap"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and not os.path.exists(CD.FILE), r.stdout + r.stderr
    assert "mo-khoa-dang-nhap" in (root / "migrate.log").read_text()
    assert CD.thu("ke.tan.cong", "198.51.100.7", t0 + 2)[0] == 0              # dich vu KHONG khoi dong lai van thay khoa da go (khong ghi de lai tu bo nho)
    assert CD.thu("ke.tan.cong", "198.51.100.7", t0 + 3)[0] == 0


def test_a2_tep_ghi_ra_luon_nho_hon_gioi_han_doc_va_giu_khoa_dang_co():
    """Ten toan ky tu 4 byte (the JSON dai nhat): 5000 muc van phai ghi duoc, khong vuot gioi han doc, va muc DANG KHOA khong bi cat."""
    from consolesystem.core import chongdoan as CD
    t0 = time.time()
    ten = "\U0001F600" * 64
    with CD._khoa_lock:
        for i in range(CD.TOI_DA_MUC):
            CD._ds["p:%s%04d|2001:db8::1" % (ten[:60], i)] = [1, t0 - 100 - i, 0]
            CD._quen[(ten, "2001:db8::%x" % i)] = t0 - i
        CD._ds["p:bi.khoa|1.2.3.4"] = [9, t0 - 800, t0 + 200]                 # cu nhat nhung DANG KHOA
    CD._luu(True)
    assert os.path.getsize(CD.FILE) <= CD.GHI_TOI_DA < CD.TOI_DA_TEP
    _khoi_dong_lai()
    assert CD.thu("bi.khoa", "1.2.3.4", t0)[0] > 0                           # khoa van con sau khoi dong lai


def test_a2_muc_hong_bi_bo_rieng_muc_con_lai_van_nap():
    from consolesystem.core import chongdoan as CD
    t0 = time.time()
    with open(CD.FILE, "w") as f:
        f.write('{"ds": {"p:xau|1.1.1.1": ["a"], "p:tot|1.1.1.1": [9, %d, %d]}, "quen": [[1], ["t", "9.9.9.9", %d]]}' % (t0, t0 + 100, t0))
    assert CD.thu("tot", "1.1.1.1", t0 + 1)[0] > 0 and CD._tin("t", "9.9.9.9", t0 + 2)


def test_a2_cat_bot_khong_bao_gio_cat_muc_dang_khoa(monkeypatch):
    from consolesystem.core import chongdoan as CD
    monkeypatch.setattr(CD, "GHI_TOI_DA", 20_000)                            # ep gioi han nho de buoc phai cat
    t0 = time.time()
    with CD._khoa_lock:
        for i in range(400):
            CD._ds["p:chua.khoa%04d|1.1.1.1" % i] = [1, t0 - 10 - i, 0]
            CD._quen[("nguoi%04d" % i, "2.2.2.2")] = t0 - i
        for i in range(30):
            CD._ds["p:khoa%02d|3.3.3.3" % i] = [9, t0 - 900 - i, t0 + 250]
    CD._luu(True)
    assert os.path.getsize(CD.FILE) <= 20_000
    _khoi_dong_lai()
    assert all(CD.thu("khoa%02d" % i, "3.3.3.3", t0)[0] > 0 for i in range(30))          # ca 30 khoa con nguyen


# ---- A3: het han khi khong thao tac 8 gio ----
def _cu(c, truoc):
    with c.session_transaction() as s:
        s["hoat_dong"] = time.time() - truoc


def test_a3_nhan_roi_qua_8_gio_bi_dang_xuat_nhung_chua_8_gio_van_vao(app):
    c, _ = dn(app, "nv.nhanroi", [])
    assert c.get("/tai-khoan", environ_overrides=ENV).status_code == 200
    _cu(c, 7 * 3600)                                                   # doi chung: 7 gio van song
    assert c.get("/tai-khoan", environ_overrides=ENV).status_code == 200
    _cu(c, 8 * 3600 + 5)
    r = c.get("/tai-khoan", environ_overrides=ENV)
    assert r.status_code == 302 and "/login" in r.headers["Location"]
    with c.session_transaction() as s:
        assert not s.get("user")


def test_a3_poll_nen_khong_tinh_la_thao_tac_nhung_chuyen_trang_va_post_thi_co(app):
    c, _ = dn(app, "nv.nhanroi", [])
    _cu(c, 3600)
    c.get("/healthz", environ_overrides=ENV)
    c.get("/tai-khoan", headers={"Accept": "*/*"}, environ_overrides=ENV)   # fetch chay nen
    with c.session_transaction() as s:
        assert time.time() - s["hoat_dong"] > 3500
    c.get("/tai-khoan", headers={"Accept": "text/html"}, environ_overrides=ENV)
    with c.session_transaction() as s:
        assert time.time() - s["hoat_dong"] < 60
    _cu(c, 3600)
    c.get("/tai-khoan", headers={"Accept": "*/*", "X-CS-Nav": "1"}, environ_overrides=ENV)
    with c.session_transaction() as s:
        assert time.time() - s["hoat_dong"] < 60


def test_a3_phien_cu_khong_co_moc_khong_bi_da_ra_va_nhan_moc(app):
    c, _ = dn(app, "nv.nhanroi", [])
    with c.session_transaction() as s:
        s.pop("hoat_dong", None)
    assert c.get("/tai-khoan", environ_overrides=ENV).status_code == 200
    with c.session_transaction() as s:
        assert s["hoat_dong"] > time.time() - 60


def test_a3_nginx_auth_khong_kiem_nhan_roi_de_terminal_dang_go_khong_dut(app):
    c, _ = dn(app, "nv.nhanroi", [])
    _cu(c, 9 * 3600)
    assert c.get("/_auth", environ_overrides=ENV).status_code == 200
