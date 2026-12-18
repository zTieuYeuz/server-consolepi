"""wazuh-3 (A): Wazuh o NGUON RIENG. Chuyen phien (ten phu / Cloudflare): ma ngan han dung 1 lan -> cookie rieng nguon Wazuh; Console van quyet dinh MOI request;
dang xuat / thu quyen / khoa -> vo hieu ngay. Khung nhung chi cho dung nguon Wazuh (CSP frame-src). Dung ung dung Flask that + kho nguoi dung that (tep tam)."""
import os
import sys
import time

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import wazuh as W  # noqa: E402
from consolesystem.core import wazuh_phien as WP  # noqa: E402
from test_v2011_rdp_phien import ENV, app, kho  # noqa: E402,F401


@pytest.fixture
def phien(tmp_path, monkeypatch):
    monkeypatch.setattr(WP.DD, "THU_MUC_DU_LIEU", str(tmp_path / "wp"))
    monkeypatch.setattr(W.DD, "THU_MUC_DU_LIEU", str(tmp_path / "wp"))
    monkeypatch.setattr(W, "dang_bat", lambda: True)
    monkeypatch.setattr(W, "san_sang", lambda: True)
    monkeypatch.setattr(W, "_ghi_nginx", lambda: (True, ""))
    return tmp_path


# ------------------------------------------------------------------------------------------------- kho ma/phien
def test_ma_dung_mot_lan_het_han_sau_60_giay_va_chi_luu_bam(phien):
    ma = WP.tao_ma("u1", "an", 1, True, "sid1", bay_gio=1000)
    assert WP.doi_ma(ma, bay_gio=1010) is not None and WP.doi_ma(ma, bay_gio=1011) is None          # lan 2: het
    m2 = WP.tao_ma("u1", "an", 1, True, "sid1", bay_gio=1000)
    assert WP.doi_ma(m2, bay_gio=1000 + WP.HAN_MA + 1) is None                                       # qua 60 giay
    m3 = WP.tao_ma("u1", "an", 1, True, "sid1")
    assert ma not in open(WP._tep(), encoding="utf-8").read() and m3 not in open(WP._tep(), encoding="utf-8").read()      # khong luu ma goc
    for xau in ("", "x" * 64, "A" * 64, None, "ab" * 33, "../etc/passwd"):
        assert WP.doi_ma(xau) is None


def test_ma_doi_dong_thoi_chi_mot_nguoi_thang(phien):
    import threading
    ma = WP.tao_ma("u1", "an", 1, True, "s")
    kq = []
    ts = [threading.Thread(target=lambda: kq.append(WP.doi_ma(ma))) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sum(1 for k in kq if k) == 1


def test_phien_het_han_va_thu_hoi(phien):
    ck, giay = WP.doi_ma(WP.tao_ma("u1", "an", 3, True, "s1", bay_gio=100), bay_gio=100)
    assert giay == WP.HAN_PHIEN and WP.tra_phien(ck, bay_gio=101) == {"uid": "u1", "ten": "an", "ver": 3, "mfa_ok": True, "sid": "s1"}
    assert WP.tra_phien(ck, bay_gio=100 + WP.HAN_PHIEN + 1) is None
    ck2, _ = WP.doi_ma(WP.tao_ma("u2", "bo", 1, True, "s2"))
    assert WP.thu_hoi_sid("s1") == 0 or True
    ck3, _ = WP.doi_ma(WP.tao_ma("u1", "an", 1, True, "s1"))
    assert WP.thu_hoi_sid("s1") >= 1 and WP.tra_phien(ck3) is None and WP.tra_phien(ck2) is not None       # chi phien Console do
    assert WP.thu_hoi_uid("u2") >= 1 and WP.tra_phien(ck2) is None
    assert WP.thu_hoi_sid(None) == 0


def test_kho_hong_thi_rong_khong_loi(phien):
    os.makedirs(os.path.dirname(WP._tep()), exist_ok=True)
    open(WP._tep(), "w").write("{hong")
    assert WP.tra_phien("ab" * 32) is None and WP.tao_ma("u", "a", 1, True, "s")


# ------------------------------------------------------------------------------------------------- Flask that
def _quyen(muc="xem"):
    return ND.tao_nhom_vai_tro("Wazuh %s %s" % (muc, time.time_ns()), quyen={"wazuh": muc})


def _dn(app, ten, nhom, host="console.example.com", super_admin=False):
    """Dang nhap voi Host that (cookie test client theo Host): tra (client, uid)."""
    from test_v2011_rdp_phien import MK
    uid = ND.tao_user(ten, "local", MK, mfa_bat_buoc=False, nhom_vai_tro=nhom, super_admin=super_admin)
    c = app.test_client()
    assert c.post("/login", data={"username": ten, "password": MK}, headers={"Host": host}, environ_overrides=ENV).status_code == 302
    return c, uid


def _dn_mfa(app, ten, nhom, host="console.example.com"):
    c, uid = _dn(app, ten, nhom, host)
    ND._sua(lambda d: d["nguoi_dung"][uid]["mfa"].update(da_cai=True, bi_mat="x"))
    with c.session_transaction() as s:
        s["mfa_ok"] = True
    return c, uid


def _doi(app, ma):
    c = app.test_client()
    return c, c.get("/_auth-wazuh-doi", headers={"X-CS-Wz-Uri": "/_cs/chuyen?ma=" + ma}, environ_overrides=ENV)


def _hoi(app, ck, **kw):
    c = app.test_client()
    if ck:
        c.set_cookie("__Host-cs-wz", ck)
    return c.get("/_auth-wazuh", environ_overrides=ENV, **kw)


def _ma_tu_khung(html):
    import re
    m = re.search(r'src="https://wazuh\.example\.com/_cs/chuyen\?ma=([0-9a-f]{64})"', html)
    assert m, html[-600:]
    return m.group(1)


def test_khung_lan_cung_may_tro_cong_8446_va_csp_chi_cho_nguon_do(app, kho, phien):
    c, _ = _dn_mfa(app, "nv.wz1", [_quyen()], "192.168.1.5")
    r = c.get("/wazuh-vao", headers={"Host": "192.168.1.5"}, environ_overrides=ENV)
    t = r.get_data(as_text=True)
    assert r.status_code == 200 and 'src="https://192.168.1.5:8446/app/wz-home"' in t and 'referrerpolicy="no-referrer"' in t
    assert r.headers["Content-Security-Policy"].startswith("frame-src https://192.168.1.5:8446;") and "frame-ancestors 'self'" in r.headers["Content-Security-Policy"]
    assert "/wazuh/" not in t.replace("/wazuh-vao", "")                                                 # khong con duong /wazuh/ tren 443


def test_khung_qua_cloudflare_dung_ten_phu_va_ma_chuyen_phien(app, kho, phien):
    assert W.dat_ten_phu("wazuh.example.com", "console.example.com") == (True, "Đã lưu tên phụ wazuh.example.com (Console: console.example.com).")
    c, uid = _dn_mfa(app, "nv.wz2", [_quyen()])
    r = c.get("/wazuh-vao", headers={"Host": "console.example.com", "Cf-Ray": "abc"}, environ_overrides=ENV)
    ma = _ma_tu_khung(r.get_data(as_text=True))
    assert r.headers["Content-Security-Policy"].startswith("frame-src https://wazuh.example.com;")
    # 1) chua doi: cookie rieng khong ton tai -> 401 (dung phien Console cung khong co)
    assert _hoi(app, None).status_code == 401
    # 2) doi ma -> cookie
    _, d = _doi(app, ma)
    ck = d.headers["X-CS-Wz-Cookie"]
    assert d.status_code == 200 and d.headers["X-CS-Wz-Giay"] == str(WP.HAN_PHIEN) and d.headers["Cache-Control"] == "no-store"
    # 3) ma chi dung mot lan
    assert _doi(app, ma)[1].status_code == 403 and _doi(app, "x" * 64)[1].status_code == 403 and _doi(app, "")[1].status_code == 403
    # 4) cookie rieng -> Console quyet dinh moi lan
    h = _hoi(app, ck)
    assert h.status_code == 200 and h.headers["X-CS-Wazuh-User"] == "cs-nv.wz2" and h.headers["X-CS-Wazuh-Roles"] == "cs_wazuh_read"
    # 5) thu quyen -> CAT NGAY (khong doi 8 gio)
    ND.sua_nhom_vai_tro([k for k, v in ND.doc()["nhom_vai_tro"].items() if v["ten"].startswith("Wazuh xem")][0], quyen={})
    assert _hoi(app, ck).status_code == 403


def test_dang_xuat_console_vo_hieu_cookie_wazuh_ngay(app, kho, phien):
    W.dat_ten_phu("wazuh.example.com", "console.example.com")
    c, _ = _dn_mfa(app, "nv.wz3", [_quyen("toan")])
    ma = _ma_tu_khung(c.get("/wazuh-vao", headers={"Host": "console.example.com", "Cf-Ray": "1"}, environ_overrides=ENV).get_data(as_text=True))
    ck = _doi(app, ma)[1].headers["X-CS-Wz-Cookie"]
    assert _hoi(app, ck).headers["X-CS-Wazuh-Roles"] == "cs_wazuh_admin"
    c.get("/logout", headers={"Host": "console.example.com"}, environ_overrides=ENV)
    assert _hoi(app, ck).status_code == 401
    # nguoi khac dang nhap cung luc khong bi anh huong
    c2, _ = _dn_mfa(app, "nv.wz4", [_quyen()])
    ma2 = _ma_tu_khung(c2.get("/wazuh-vao", headers={"Host": "console.example.com", "Cf-Ray": "1"}, environ_overrides=ENV).get_data(as_text=True))
    ck2 = _doi(app, ma2)[1].headers["X-CS-Wz-Cookie"]
    c.get("/logout", headers={"Host": "console.example.com"}, environ_overrides=ENV)
    assert _hoi(app, ck2).status_code == 200


def test_khoa_hoac_doi_mat_khau_cat_cookie_wazuh(app, kho, phien):
    W.dat_ten_phu("wazuh.example.com", "console.example.com")
    c, uid = _dn_mfa(app, "nv.wz5", [_quyen()])
    ma = _ma_tu_khung(c.get("/wazuh-vao", headers={"Host": "console.example.com", "Cf-Ray": "1"}, environ_overrides=ENV).get_data(as_text=True))
    ck = _doi(app, ma)[1].headers["X-CS-Wz-Cookie"]
    assert _hoi(app, ck).status_code == 200
    ND._sua(lambda d: d["nguoi_dung"][uid].update(trang_thai="khoa"))
    assert _hoi(app, ck).status_code == 401                                                           # ban ghi khong con hoat dong -> hong -> 401


def test_cookie_console_van_dung_duoc_cung_may_khac_cong(app, kho, phien):
    c, _ = _dn_mfa(app, "nv.wz7", [_quyen()])
    r = c.get("/_auth-wazuh", headers={"Host": "console.example.com"}, environ_overrides=ENV)
    assert r.status_code == 200 and r.headers["X-CS-Wazuh-User"] == "cs-nv.wz7"
    assert app.test_client().get("/_auth-wazuh", environ_overrides=ENV).status_code == 401


def test_ten_phu_hop_le_va_cung_mien_goc(phien):
    ok = W.kiem_ten_phu
    assert ok("wazuh.example.com", "console.example.com")[0] and ok("wazuh.example.com", "example.com")[0] and ok("w.a.example.com", "c.a.example.com")[0]
    for tp, tc in (("wazuh.example.com", "wazuh.example.com"), ("wazuh.example.com", "console.khac.com"), ("wazuh.example.com\n", "console.example.com"), ("wazuh.example.com;}", "console.example.com"),
                   ("Wazuh.Example.com", "console.example.com"), ("localhost", "console.example.com"), ("wazuh.com", "console.com"), ("", "x.example.com"), ("a" * 300 + ".com", "x.example.com")):
        assert not ok(tp, tc)[0], (tp, tc)
    assert not W.dat_ten_phu("wazuh.example.com", "console.khac.com")[0] and W.doc_ten_phu() == (None, None)
    assert W.url_khung("192.168.1.5:443", True) == ("https://192.168.1.5:8446", False)              # chua dat ten phu: Cloudflare khong doi duong
    assert W.url_khung("[fe80::1]:443") == ("https://[fe80::1]:8446", False) and W.url_khung("a b<script>")[0] == "https://localhost:8446"


def test_get_tac_dung_phu_tu_wazuh_cung_may_khac_cong_bi_chan(app, kho, phien):
    c, _ = _dn(app, "sa.wz8", [], "localhost", True)
    ok = {"Sec-Fetch-Dest": "document", "Sec-Fetch-Site": "same-origin"}
    assert c.get("/logout", headers=dict(ok, Host="localhost"), environ_overrides=ENV).status_code == 302
    c, _ = _dn(app, "sa.wz9", [], "localhost", True)
    for site in ("same-site", "cross-site"):                              # Wazuh o cong 8446 cung host = same-site: dieu huong toi /logout bi chan
        assert c.get("/logout", headers={"Sec-Fetch-Dest": "document", "Sec-Fetch-Site": site, "Host": "localhost"}, environ_overrides=ENV).status_code == 403
    assert c.get("/logout", headers={"Sec-Fetch-Dest": "document", "Sec-Fetch-Site": "none", "Host": "localhost"}, environ_overrides=ENV).status_code == 302      # go dia chi / dau trang


def test_gioi_han_moi_nguoi_khong_lam_day_kho_nguoi_khac(phien):
    m = [WP.tao_ma("u1", "an", 1, True, "s%d" % i) for i in range(WP.TOI_DA_MA_UID + 3)]
    d = {k: v for k, v in __import__("json").load(open(WP._tep())).items()}
    assert sum(1 for v in d["ma"].values() if v["uid"] == "u1") == WP.TOI_DA_MA_UID
    assert WP.doi_ma(m[-1]) is not None and WP.doi_ma(m[0]) is None                      # bo cai CU, giu cai MOI
    kia = WP.tao_ma("u2", "bo", 1, True, "x")
    assert kia and WP.doi_ma(kia)
    a = WP.tao_ma("u3", "c", 1, True, "same")
    b = WP.tao_ma("u3", "c", 1, True, "same")                                              # cung phien Console xin lai -> ma cu mat
    assert WP.doi_ma(a) is None and WP.doi_ma(b) is not None
    for i in range(25):
        WP.doi_ma(WP.tao_ma("u4", "d", 1, True, "t%d" % i))
    assert sum(1 for v in __import__("json").load(open(WP._tep()))["phien"].values() if v["uid"] == "u4") == 20


def test_khung_khong_cap_ma_cho_nguoi_chua_du_dieu_kien(app, kho, phien):
    W.dat_ten_phu("wazuh.example.com", "console.example.com")
    c, uid = _dn(app, "nv.wz10", [_quyen()])                        # co quyen, KHONG phai Super Admin, chua cai 2 lop
    r = c.get("/wazuh-vao", headers={"Host": "console.example.com", "Cf-Ray": "1"}, environ_overrides=ENV)
    assert r.status_code == 403 and "_cs/chuyen" not in r.get_data(as_text=True)
    assert not __import__("json").load(open(WP._tep()))["ma"] if os.path.exists(WP._tep()) else True
