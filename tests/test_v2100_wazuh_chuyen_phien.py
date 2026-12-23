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


H = "wazuh.example.com"
NR = 8 * 3600        # = web.auth.NHAN_ROI_GIAY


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
    ma = WP.tao_ma("u1", "an", 1, True, "sid1", H, bay_gio=1000)
    assert WP.doi_ma(ma, H, NR, bay_gio=1010) is not None and WP.doi_ma(ma, H, NR, bay_gio=1011) is None          # lan 2: het
    m2 = WP.tao_ma("u1", "an", 1, True, "sid1", H, bay_gio=1000)
    assert WP.doi_ma(m2, H, NR, bay_gio=1000 + WP.HAN_MA + 1) is None                                       # qua 60 giay
    m3 = WP.tao_ma("u1", "an", 1, True, "sid1", H)
    assert ma not in open(WP._tep(), encoding="utf-8").read() and m3 not in open(WP._tep(), encoding="utf-8").read()      # khong luu ma goc
    for xau in ("", "x" * 64, "A" * 64, None, "ab" * 33, "../etc/passwd"):
        assert WP.doi_ma(xau, H, NR) is None


def test_ma_doi_dong_thoi_chi_mot_nguoi_thang(phien):
    import threading
    ma = WP.tao_ma("u1", "an", 1, True, "s", H)
    kq = []
    ts = [threading.Thread(target=lambda: kq.append(WP.doi_ma(ma, H, NR))) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sum(1 for k in kq if k) == 1


def test_phien_het_han_va_thu_hoi(phien):
    t = time.time()
    ck, giay = WP.doi_ma(WP.tao_ma("u1", "an", 3, True, "s1", H, bay_gio=t), H, NR, bay_gio=t)
    assert giay == WP.HAN_TUYET_DOI and WP.tra_phien(ck, H, NR, bay_gio=t + 1) == {"uid": "u1", "ten": "an", "ver": 3, "mfa_ok": True, "sid": "s1"}
    ck2, _ = WP.doi_ma(WP.tao_ma("u2", "bo", 1, True, "s2", H), H, NR)
    assert WP.thu_hoi_sid("s1") >= 1 and WP.tra_phien(ck, H, NR, bay_gio=t + 1) is None and WP.tra_phien(ck2, H, NR) is not None       # chi phien Console do
    assert WP.thu_hoi_uid("u2") >= 1 and WP.tra_phien(ck2, H, NR) is None
    assert WP.thu_hoi_sid(None) == 0


B = 10**6      # bay_gio=0 bi coi la 'khong co'


def test_cookie_song_theo_nhan_roi_cua_phien_console_khong_co_dinh_8_gio(phien):
    ck, _ = WP.doi_ma(WP.tao_ma("u1", "an", 1, True, "s1", H, bay_gio=B), H, 100, bay_gio=B)
    assert WP.tra_phien(ck, H, 100, bay_gio=B + 100) is not None and WP.tra_phien(ck, H, 100, bay_gio=B + 101) is None           # nhan roi 100 giay: het o giay 101
    ck, _ = WP.doi_ma(WP.tao_ma("u1", "an", 1, True, "s1", H, bay_gio=B), H, 100, bay_gio=B)
    for t in (90, 180, 270):                                                                                          # Console bao hoat dong -> keo dai
        WP.ghi_hoat_dong("s1", bay_gio=B + t)
        assert WP.tra_phien(ck, H, 100, bay_gio=B + t + 50) is not None
    assert WP.tra_phien(ck, H, 100, bay_gio=B + 270 + 101) is None                                                        # roi lai 100 giay -> het
    WP.ghi_hoat_dong("khac", bay_gio=B + 400)                                                                             # phien Console khac khong keo dai ho
    assert WP.tra_phien(ck, H, 100, bay_gio=B + 372) is None
    ck, _ = WP.doi_ma(WP.tao_ma("u1", "an", 1, True, "s1", H, bay_gio=B + 1000), H, 10**9, bay_gio=B + 1000)
    assert WP.tra_phien(ck, H, 10**9, bay_gio=B + 1000 + WP.HAN_TUYET_DOI - 1) is not None and WP.tra_phien(ck, H, 10**9, bay_gio=B + 1000 + WP.HAN_TUYET_DOI + 1) is None      # tran cung


def test_ma_doi_phien_console_da_nhan_roi_bi_tu_choi(phien):
    ma = WP.tao_ma("u1", "an", 1, True, "s1", H, bay_gio=B)
    assert WP.doi_ma(ma, H, 30, bay_gio=B + 31) is None                                   # ma con han 60 giay nhung phien Console da nhan roi 31 > 30 giay


def test_ma_va_cookie_gan_dung_ten_phu(phien):
    ma = WP.tao_ma("u1", "an", 1, True, "s1", H)
    assert WP.doi_ma(ma, "evil.example.com", NR) is None and WP.doi_ma(ma, None, NR) is None and WP.doi_ma(ma, H, NR) is None      # sai host: ma BI HUY (khong dung lai duoc)
    ck, _ = WP.doi_ma(WP.tao_ma("u1", "an", 1, True, "s1", H), H, NR)
    assert WP.tra_phien(ck, H, NR) is not None
    assert WP.tra_phien(ck, "evil.example.com", NR) is None and WP.tra_phien(ck, None, NR) is None


def test_ten_phu_cua_host_chi_khop_chinh_xac(phien):
    assert W.ten_phu_cua_host(H) is None                                              # chua dat ten phu
    W.dat_ten_phu(H, "console.example.com")
    for ok in (H, "WAZUH.example.com", H + ":443", H + ":8446"):
        assert W.ten_phu_cua_host(ok) == H, ok
    for sai in ("evil.example.com", "x." + H, H + ".evil.com", "wazuhXexample.com", H + ":9999", H + ":", H + "\n", "", None, "console.example.com", "192.168.1.5:8446", H + "@evil.com", H + ":443:1"):
        assert W.ten_phu_cua_host(sai) is None, sai


def test_kho_hong_thi_rong_khong_loi(phien):
    os.makedirs(os.path.dirname(WP._tep()), exist_ok=True)
    open(WP._tep(), "w").write("{hong")
    assert WP.tra_phien("ab" * 32, H, NR) is None and WP.tao_ma("u", "a", 1, True, "s", H)


# ------------------------------------------------------------------------------------------------- Flask that
def _quyen(muc="xem"):
    return ND.tao_nhom_vai_tro("Wazuh %s %s" % (muc, time.time_ns()), quyen={"wazuh": muc})


ENV_S = {**ENV, "wsgi.url_scheme": "https"}      # 2.2.1: khung Wazuh/Camera/Zabbix chi dung tren https (http bi chuyen sang https)


def _dn(app, ten, nhom, host="console.example.com", super_admin=False, https=False):
    """Dang nhap voi Host that (cookie test client theo Host): tra (client, uid). https=True: dang nhap bang https (cookie phien https rieng)."""
    from test_v2011_rdp_phien import MK
    uid = ND.tao_user(ten, "local", MK, mfa_bat_buoc=False, nhom_vai_tro=nhom, super_admin=super_admin)
    c = app.test_client()
    assert c.post("/login", data={"username": ten, "password": MK}, headers={"Host": host}, environ_overrides=ENV_S if https else ENV).status_code == 302
    return c, uid


def _dn_mfa(app, ten, nhom, host="console.example.com", https=False):
    c, uid = _dn(app, ten, nhom, host, https=https)
    ND._sua(lambda d: d["nguoi_dung"][uid]["mfa"].update(da_cai=True, bi_mat="x"))
    with c.session_transaction(**({"base_url": "https://" + host} if https else {})) as s:
        s["mfa_ok"] = True
    return c, uid


def _doi(app, ma, host=H):
    c = app.test_client()
    return c, c.get("/_auth-wazuh-doi", headers={"X-CS-Wz-Uri": "/_cs/chuyen?ma=" + ma, "X-CS-Wz-Host": host}, environ_overrides=ENV)


def _hoi(app, ck, host=H, **kw):
    c = app.test_client()
    if ck:
        c.set_cookie("__Host-cs-wz", ck)
    return c.get("/_auth-wazuh", headers={"X-CS-Wz-Host": host}, environ_overrides=ENV, **kw)


def _ma_tu_khung(html):
    import re
    m = re.search(r'src="https://wazuh\.example\.com/_cs/chuyen\?ma=([0-9a-f]{64})"', html)
    assert m, html[-600:]
    return m.group(1)


def test_khung_lan_cung_may_tro_cong_8446_va_csp_chi_cho_nguon_do(app, kho, phien):
    c, _ = _dn_mfa(app, "nv.wz1", [_quyen()], "192.168.1.5", https=True)
    r = c.get("/wazuh-vao", headers={"Host": "192.168.1.5"}, environ_overrides=ENV_S)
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
    assert d.status_code == 200 and d.headers["X-CS-Wz-Giay"] == str(WP.HAN_TUYET_DOI) and d.headers["Cache-Control"] == "no-store"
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
    m = [WP.tao_ma("u1", "an", 1, True, "s%d" % i, H) for i in range(WP.TOI_DA_MA_UID + 3)]
    d = {k: v for k, v in __import__("json").load(open(WP._tep())).items()}
    assert sum(1 for v in d["ma"].values() if v["uid"] == "u1") == WP.TOI_DA_MA_UID
    assert WP.doi_ma(m[-1], H, NR) is not None and WP.doi_ma(m[0], H, NR) is None                      # bo cai CU, giu cai MOI
    kia = WP.tao_ma("u2", "bo", 1, True, "x", H)
    assert kia and WP.doi_ma(kia, H, NR)
    a = WP.tao_ma("u3", "c", 1, True, "same", H)
    b = WP.tao_ma("u3", "c", 1, True, "same", H)                                              # cung phien Console xin lai -> ma cu mat
    assert WP.doi_ma(a, H, NR) is None and WP.doi_ma(b, H, NR) is not None
    for i in range(25):
        WP.doi_ma(WP.tao_ma("u4", "d", 1, True, "t%d" % i, H), H, NR)
    assert sum(1 for v in __import__("json").load(open(WP._tep()))["phien"].values() if v["uid"] == "u4") == 20


def test_khung_khong_cap_ma_cho_nguoi_chua_du_dieu_kien(app, kho, phien):
    W.dat_ten_phu("wazuh.example.com", "console.example.com")
    c, uid = _dn(app, "nv.wz10", [_quyen()])                        # co quyen, KHONG phai Super Admin, chua cai 2 lop
    r = c.get("/wazuh-vao", headers={"Host": "console.example.com", "Cf-Ray": "1"}, environ_overrides=ENV)
    assert r.status_code == 403 and "_cs/chuyen" not in r.get_data(as_text=True)
    assert not __import__("json").load(open(WP._tep()))["ma"] if os.path.exists(WP._tep()) else True


def test_ten_phu_khac_hoac_ip_lan_khong_doi_duoc_ma_va_cookie_khong_dung_o_host_khac(app, kho, phien):
    W.dat_ten_phu(H, "console.example.com")
    c, _ = _dn_mfa(app, "nv.wz11", [_quyen()])
    ma = _ma_tu_khung(c.get("/wazuh-vao", headers={"Host": "console.example.com", "Cf-Ray": "1"}, environ_overrides=ENV).get_data(as_text=True))
    assert _doi(app, ma, "evil.example.com")[1].status_code == 403 and _doi(app, ma, "192.168.1.5:8446")[1].status_code == 403       # host sai bi tu choi truoc khi cham kho ma
    ck = _doi(app, ma)[1].headers["X-CS-Wz-Cookie"]
    assert _hoi(app, ck).status_code == 200
    assert _hoi(app, ck, "evil.example.com").status_code == 401 and _hoi(app, ck, "192.168.1.5:8446").status_code == 401
    assert _doi(app, "0" * 64, H)[1].status_code == 403


def test_phien_console_nhan_roi_cat_cookie_wazuh_o_request_ke_tiep(app, kho, phien, monkeypatch):
    from consolesystem.web import auth as A
    monkeypatch.setattr(A, "NHAN_ROI_GIAY", 3)
    W.dat_ten_phu(H, "console.example.com")
    c, _ = _dn_mfa(app, "nv.wz12", [_quyen()])
    ma = _ma_tu_khung(c.get("/wazuh-vao", headers={"Host": "console.example.com", "Cf-Ray": "1"}, environ_overrides=ENV).get_data(as_text=True))
    ck = _doi(app, ma)[1].headers["X-CS-Wz-Cookie"]
    assert _hoi(app, ck).status_code == 200
    time.sleep(3.2)
    assert _hoi(app, ck).status_code == 401                                          # Console nhan roi qua 3 giay -> cookie Wazuh vo hieu o request ke tiep
    c2, _ = _dn_mfa(app, "nv.wz13", [_quyen()])
    ma = _ma_tu_khung(c2.get("/wazuh-vao", headers={"Host": "console.example.com", "Cf-Ray": "1"}, environ_overrides=ENV).get_data(as_text=True))
    ck2 = _doi(app, ma)[1].headers["X-CS-Wz-Cookie"]
    monkeypatch.setattr(A, "GHI_MOC_GIAY", 0)                                       # ghi moc moi thao tac that (mac dinh 1 phut)
    time.sleep(2)
    c2.post("/api/khong-co", headers={"Host": "console.example.com"}, environ_overrides=ENV)      # thao tac that tren Console -> moc moi, bao cho Wazuh
    time.sleep(1.5)
    assert _hoi(app, ck2).status_code == 200                                         # 3,5 giay tu luc cap nhung Console vua hoat dong 1,5 giay truoc -> con song
    time.sleep(3.2)
    c2.get("/", headers={"Host": "console.example.com", "Accept": "text/html"}, environ_overrides=ENV)      # Console tu thay minh het han -> thu hoi ngay
    assert _hoi(app, ck2).status_code == 401


def test_nginx_chuyen_chi_nhan_dung_ten_phu_va_chuyen_host_cho_console(phien):
    ssl = ["ssl_certificate /a.crt;", "ssl_certificate_key /a.key;"]
    t = W.nginx_conf(ssl, H, "console.example.com")
    assert 'map $http_host $cs_wz_la_phu' in t and '"~*^wazuh\\.example\\.com(:[0-9]+)?$" 1;' in t and "if ($cs_wz_la_phu = 0) { return 403; }" in t
    assert t.count("proxy_set_header        X-CS-Wz-Host $http_host;") == 2 and "Domain=" not in t         # cookie host-only (khong Domain), Console nhan Host that
    assert "/_cs/chuyen" not in W.nginx_conf(ssl) and "cs_wz_la_phu" in W.nginx_conf(ssl)


def _csrf(c):
    c.get("/tai-khoan", headers={"Host": "192.168.1.5"}, environ_overrides=ENV)
    with c.session_transaction(base_url="http://192.168.1.5") as s:
        return s["csrf"]


# ------------------------------------------------------------------------------------------------- dang xuat co thong bao sau khi bat xong
@pytest.mark.parametrize("trang", ["/he-thong-dich-vu", "/wazuh-vao"])
def test_bat_xong_thi_dang_xuat_kem_thong_bao_chi_phien_da_bam_bat(app, kho, phien, monkeypatch, trang):
    td = {"buoc": "x", "pct": 5, "xong": False, "ok": True, "tb": ""}
    monkeypatch.setattr(W, "bat", lambda: (True, "Đang bật."))
    monkeypatch.setattr(W, "doc_tien_do", lambda: dict(td))
    goi = lambda c, **h: c.get(trang, headers={"Host": "192.168.1.5", **h}, environ_overrides=ENV)      # noqa: E731
    c, _ = _dn(app, "sa.bat", [], "192.168.1.5", super_admin=True)
    khac, _ = _dn(app, "sa.khac", [], "192.168.1.5", super_admin=True)
    r = c.post("/he-thong-dich-vu/wazuh/bat", data={"csrf": _csrf(c)}, headers={"Host": "192.168.1.5"}, environ_overrides=ENV)
    assert "tự đăng xuất" in r.get_data(as_text=True)
    dung = 302 if trang == "/wazuh-vao" else 200                        # /wazuh-vao qua http toi buoc dung khung thi chuyen sang https (khong dang xuat)
    assert goi(c).status_code == dung                                   # con dang cai: chua dang xuat
    td.update(xong=True)
    assert goi(khac).status_code == dung                                # doi chung: nguoi khac khong bi dang xuat
    assert goi(c, **{"X-CS-Nav": "1"}).status_code == 409               # chuyen trang bang fetch: chua dang xuat, buoc tai ca trang
    r = goi(c)
    assert r.status_code == 302 and r.headers["Location"].endswith("/login?tb=wazuh-xong")
    t = c.get(r.headers["Location"], headers={"Host": "192.168.1.5"}, environ_overrides=ENV).get_data(as_text=True)
    assert "Wazuh đã cài đặt xong" in t and goi(c).headers["Location"].split("?")[0].endswith("/login")          # /wazuh-vao nho dich de ve dung trang sau khi dang nhap lai
    assert "class=\"ok\"" not in c.get("/login?tb=<b>la", headers={"Host": "192.168.1.5"}, environ_overrides=ENV).get_data(as_text=True)


def test_bat_loi_thi_khong_dang_xuat(app, kho, phien, monkeypatch):
    monkeypatch.setattr(W, "bat", lambda: (True, "Đang bật."))
    monkeypatch.setattr(W, "doc_tien_do", lambda: {"buoc": "x", "pct": 5, "xong": True, "ok": False, "tb": "hong"})
    c, _ = _dn(app, "sa.loi", [], "192.168.1.5", super_admin=True)
    c.post("/he-thong-dich-vu/wazuh/bat", data={"csrf": _csrf(c)}, headers={"Host": "192.168.1.5"}, environ_overrides=ENV)
    r = c.get("/he-thong-dich-vu", headers={"Host": "192.168.1.5"}, environ_overrides=ENV)
    assert r.status_code == 200 and "hong" in r.get_data(as_text=True)
