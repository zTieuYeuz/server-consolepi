"""2.0.11 B1: kho phien RDP (loai "rdp" trong data/phien/<chu>.json), mo 1 cu nhap tu phien da luu (giai ma o may chu, mat khau khong ra trinh duyet),
bo danh sach "Gan day" trong localStorage cua trang Remote Desktop."""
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
from consolesystem.core import kho_phien as KP  # noqa: E402
from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import phan_quyen as PQ  # noqa: E402
from consolesystem.core import phien_co_chu as PV  # noqa: E402
from consolesystem.core import rbac as RB  # noqa: E402

ENV = {"REMOTE_ADDR": "192.168.1.50"}
MK = "mat-khau-thu-nghiem"
MK_RDP = "rdp-gia-lap-456"          # gia lap, khong phai mat khau that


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


GOI = []          # cac lan goi rdp.mo_phien (gia lap guacd)
NHAT_KY = []      # cac lan ghi_thao_tac
CHU = []          # chu (uid) ma rdp.mo_phien gan vao tok


@pytest.fixture(autouse=True)
def kho(tmp_path, monkeypatch):
    monkeypatch.setattr(ND, "FILE", str(tmp_path / "data" / "nguoi-dung.json"))
    monkeypatch.setattr(ND, "FILE_KHOA", str(tmp_path / "secrets" / "nguoi-dung.key"))
    ND._CACHE.update(khoa=None, doc=None)
    CD.xoa_het()
    from consolesystem.core import errlog
    from consolesystem.features.network import rdp as RDP
    from consolesystem.features.terminal import phien as PH
    from consolesystem.web import auth
    monkeypatch.setattr(KP, "THU_MUC", str(tmp_path / "data" / "phien"))
    monkeypatch.setattr(PV, "_file", lambda: str(tmp_path / "data" / "phien-dang-mo.json"))
    monkeypatch.setattr(auth, "_linux_quan_tri", lambda ten: ten == "root")
    GOI.clear()
    NHAT_KY.clear()
    CHU.clear()

    def mo_gia(host, port, user, mk, domain, security, w, h, dpi, drive=None, theo_doi=None, chu=None):
        GOI.append({"host": host, "port": port, "user": user, "mk": mk, "domain": domain, "security": security, "drive": drive})
        CHU.append(chu)
        return "tok-gia-lap", ""
    monkeypatch.setattr(RDP, "mo_phien", mo_gia)
    monkeypatch.setattr(errlog, "ghi_thao_tac", lambda viec, chi_tiet="", **kw: NHAT_KY.append("%s | %s" % (viec, chi_tiet)))
    yield
    CD.xoa_het()


def vh():
    return ND.khoi_tao_mac_dinh()["vanhanh"]


def cx():
    return ND.khoi_tao_mac_dinh()["chixem"]


def dn(app, ten, nhom, super_admin=False):
    uid = ND.tao_user(ten, "local", MK, mfa_bat_buoc=False, nhom_vai_tro=nhom, super_admin=super_admin)
    c = app.test_client()
    r = c.post("/login", data={"username": ten, "password": MK}, environ_overrides=ENV)
    assert r.status_code == 302
    return c, uid


def csrf(c):
    c.get("/tai-khoan", environ_overrides=ENV)
    with c.session_transaction() as s:
        return s["csrf"]


def pj(c, url, body=None):
    return c.post(url, json=body or {}, headers={"X-CSRF-Token": csrf(c)}, environ_overrides=ENV)


def luu_rdp(c, ten="PC-KT-01", host="10.0.0.33", **kw):
    j = {"loai": "rdp", "ten": ten, "host": host, "port": 3389, "user": "ketoan", "domain": "CONGTY", "security": "nla",
         "mat_khau": MK_RDP, "luu_mat_khau": True}
    j.update(kw)
    r = pj(c, "/phien/api/luu", j)
    assert r.get_json()["ok"], r.get_json()
    return r.get_json()["ma"]


def doc_kho(tmp_path, uid):
    return json.load(open(tmp_path / "data" / "phien" / (uid + ".json"), encoding="utf-8"))


# ---------------------------------------------------------------------------------- kiem tra du lieu
def test_kiem_tra_rdp_hop_le():
    from consolesystem.features.terminal import phien as PH
    loi, p = PH.kiem_tra({"loai": "rdp", "host": "10.0.0.33", "user": "ketoan", "domain": "congty.local", "security": "nla"})
    assert loi is None and p["loai"] == "rdp" and p["port"] == 3389 and p["user"] == "ketoan"
    assert p["domain"] == "congty.local" and p["security"] == "nla" and p["ten"] == "ketoan@10.0.0.33"
    for user in ("ketoan@congty.local", "CONGTY\\ketoan", "Nguyen Van A", "admin.it-01", ""):
        loi, p = PH.kiem_tra({"loai": "rdp", "host": "pc01", "user": user})
        assert loi is None, (user, loi)
        assert p["security"] == "any"


@pytest.mark.parametrize("sai", [
    {"user": "-oProxyCommand=x"}, {"user": "a\nb"}, {"user": "a@b@c"}, {"user": "<script>"},
    {"domain": "cong ty"}, {"domain": "-x"}, {"domain": "a;b"},
    {"security": "khong-biet"}, {"host": "-h"}, {"port": "99999"}, {"port": "abc"},
])
def test_kiem_tra_rdp_tu_choi(sai):
    from consolesystem.features.terminal import phien as PH
    f = {"loai": "rdp", "host": "10.0.0.33", "user": "ketoan", "domain": "", "security": "any"}
    f.update(sai)
    loi, p = PH.kiem_tra(f)
    assert loi and p is None, sai


def test_ssh_van_chan_upn():
    from consolesystem.features.terminal import phien as PH
    loi, _ = PH.kiem_tra({"loai": "ssh", "host": "10.0.0.1", "user": "a@b"})
    assert loi


# ---------------------------------------------------------------------------------- luu + khong lo mat khau
def test_luu_rdp_ma_hoa_khong_tra_mat_khau(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    ma = luu_rdp(a)
    raw = open(tmp_path / "data" / "phien" / (ua + ".json"), encoding="utf-8").read()
    assert MK_RDP not in raw and '"mk"' in raw
    p = doc_kho(tmp_path, ua)["phien"][0]
    assert p["loai"] == "rdp" and p["domain"] == "CONGTY" and p["security"] == "nla"
    from consolesystem.core import mat_khau_thiet_bi as MKTB
    assert MKTB.giai_ma(ua, ma, p["mk"]) == MK_RDP
    for u in ("/phien/api/ds", "/remote-desktop/phien", "/remote-desktop"):
        r = a.get(u, environ_overrides=ENV)
        assert r.status_code == 200, u
        t = r.get_data(as_text=True)
        assert MK_RDP not in t, u
        if u != "/remote-desktop":                                                 # trang HTML co o nhap name="mk" (rong)
            assert '"mk"' not in t, u
    ds = a.get("/remote-desktop/phien", environ_overrides=ENV).get_json()["phien"]
    assert [x["ma"] for x in ds] == [ma] and ds[0]["co_mat_khau"] is True and ds[0]["domain"] == "CONGTY"


def test_danh_sach_rdp_chi_co_rdp_va_rieng_tung_nguoi(app):
    a, _ = dn(app, "anh.a", [vh()])
    b, _ = dn(app, "anh.b", [vh()])
    s, _ = dn(app, "sa.root", [], super_admin=True)
    ma = luu_rdp(a)
    pj(a, "/phien/api/luu", {"loai": "ssh", "ten": "SW1", "host": "10.0.0.5", "user": "admin"})
    assert [x["ma"] for x in a.get("/remote-desktop/phien", environ_overrides=ENV).get_json()["phien"]] == [ma]
    assert b.get("/remote-desktop/phien", environ_overrides=ENV).get_json()["phien"] == []
    assert s.get("/remote-desktop/phien", environ_overrides=ENV).get_json()["phien"] == []


def test_doi_domain_xoa_mat_khau(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    ma = luu_rdp(a)
    pj(a, "/phien/api/luu", {"ma": ma, "loai": "rdp", "ten": "PC-KT-01", "host": "10.0.0.33", "port": 3389, "user": "ketoan",
                             "domain": "KHAC", "security": "nla"})
    assert "mk" not in doc_kho(tmp_path, ua)["phien"][0]


def test_sua_khong_doi_dich_giu_mat_khau_va_xoa_theo_tick(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    ma = luu_rdp(a)
    co = {"ma": ma, "loai": "rdp", "ten": "Ten moi", "host": "10.0.0.33", "port": 3389, "user": "ketoan", "domain": "CONGTY", "security": "nla"}
    pj(a, "/phien/api/luu", co)
    assert "mk" in doc_kho(tmp_path, ua)["phien"][0]
    pj(a, "/phien/api/luu", dict(co, xoa_mat_khau=True))
    assert "mk" not in doc_kho(tmp_path, ua)["phien"][0]


# ---------------------------------------------------------------------------------- mo 1 cu nhap
def test_mo_tu_phien_da_luu_giai_ma_o_may_chu(app):
    a, _ = dn(app, "anh.a", [vh()])
    ma = luu_rdp(a)
    r = pj(a, "/remote-desktop/phien/%s/mo" % ma, {"w": 1280, "h": 720, "dpi": 96})
    t = r.get_data(as_text=True)
    assert r.status_code == 200 and r.get_json()["tok"] == "tok-gia-lap"
    assert MK_RDP not in t
    assert GOI == [{"host": "10.0.0.33", "port": 3389, "user": "ketoan", "mk": MK_RDP, "domain": "CONGTY", "security": "nla", "drive": None}]
    assert NHAT_KY and all(MK_RDP not in x for x in NHAT_KY)
    assert any(ma in x and "10.0.0.33" in x for x in NHAT_KY)


def test_mo_khong_luu_mat_khau_dung_mat_khau_vua_nhap(app):
    a, _ = dn(app, "anh.a", [vh()])
    ma = luu_rdp(a, mat_khau="", luu_mat_khau=False)
    pj(a, "/remote-desktop/phien/%s/mo" % ma, {"mk": "nhap-tay-1"})
    assert GOI[-1]["mk"] == "nhap-tay-1"
    pj(a, "/remote-desktop/phien/%s/mo" % ma, {})
    assert GOI[-1]["mk"] == ""


def test_nguoi_khac_khong_mo_duoc(app):
    a, _ = dn(app, "anh.a", [vh()])
    b, _ = dn(app, "anh.b", [vh()])
    s, _ = dn(app, "sa.root", [], super_admin=True)
    ma = luu_rdp(a)
    assert pj(b, "/remote-desktop/phien/%s/mo" % ma).status_code == 404
    assert pj(s, "/remote-desktop/phien/%s/mo" % ma).status_code == 404
    assert GOI == []


def test_khong_mo_phien_ssh_qua_route_rdp_va_nguoc_lai(app):
    a, _ = dn(app, "anh.a", [vh()])
    ma_ssh = pj(a, "/phien/api/luu", {"loai": "ssh", "ten": "SW1", "host": "10.0.0.5", "user": "admin"}).get_json()["ma"]
    assert pj(a, "/remote-desktop/phien/%s/mo" % ma_ssh).status_code == 404
    assert pj(a, "/remote-desktop/phien/..%2f..%2fx/mo").status_code in (400, 404)
    ma = luu_rdp(a)
    r = pj(a, "/phien/api/%s/mo" % ma)
    assert r.status_code == 400 and "Remote Desktop" in r.get_json()["loi"]
    assert GOI == []


def test_chi_xem_khong_dung_duoc(app):
    c, _ = dn(app, "chi.xem", [cx()])
    assert c.get("/remote-desktop/phien", environ_overrides=ENV).status_code == 403
    assert pj(c, "/remote-desktop/phien/abc-1234/mo").status_code == 403


# ---------------------------------------------------------------------------------- phan quyen + trang
def test_bang_quyen_route_moi():
    assert PQ.chuc_nang_cua("/remote-desktop/phien/abc/mo") == "thiet-bi-mang"
    assert PQ.phan_loai("POST", "/remote-desktop/phien/abc/mo")[2] == "toan"
    assert PQ.phan_loai("GET", "/remote-desktop/phien")[2] == "toan"
    assert RB.dich_vu_cua("/remote-desktop/phien/abc/mo") == "remote"


def test_trang_khong_con_localstorage(app):
    a, _ = dn(app, "anh.a", [vh()])
    t = a.get("/remote-desktop", environ_overrides=ENV).get_data(as_text=True)
    from consolesystem.features.network import rdp as RDP
    assert "localStorage" not in RDP.TRANG and "cs-rdp-gan" not in t          # khung chung (menu) van dung localStorage cho viec khac
    assert "/remote-desktop/phien" in t


# ---------------------------------------------------------------------------------- sau ra soat ma (truoc khi giao ban thu)
def test_sua_tu_form_khong_co_truong_rdp_khong_mat_domain_va_mat_khau(app, tmp_path):
    """Form trang Phien (chua co o Domain/Bao mat) gui loai rdp khong kem domain/security: GIU gia tri cu, khong xoa mat khau."""
    a, ua = dn(app, "anh.a", [vh()])
    ma = luu_rdp(a)
    pj(a, "/phien/api/luu", {"ma": ma, "loai": "rdp", "ten": "Doi ten", "nhom": "Nhom moi", "host": "10.0.0.33", "port": 3389, "user": "ketoan"})
    p = doc_kho(tmp_path, ua)["phien"][0]
    assert p["ten"] == "Doi ten" and p["domain"] == "CONGTY" and p["security"] == "nla" and "mk" in p


def test_luu_lai_cung_may_tu_trang_rdp_khong_tao_ban_trung(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    ma = luu_rdp(a)
    r = pj(a, "/phien/api/luu", {"loai": "rdp", "host": "10.0.0.33", "port": 3389, "user": "KETOAN", "domain": "CONGTY", "security": "nla"})
    assert r.get_json()["ma"] == ma
    d = doc_kho(tmp_path, ua)["phien"]
    assert len(d) == 1 and "mk" in d[0] and d[0]["ten"] == "PC-KT-01"


def test_ten_dang_nhap_dang_nfd_duoc_chuan_hoa():
    import unicodedata
    from consolesystem.features.terminal import phien as PH
    loi, p = PH.kiem_tra({"loai": "rdp", "host": "pc01", "user": unicodedata.normalize("NFD", "Nguyễn Văn A")})
    assert loi is None and p["user"] == "Nguyễn Văn A"


# ---------------------------------------------------------------------------------- giao dien (tab Remote Desktop trong trang Phien)
def test_trang_phien_co_tab_rdp_va_khong_lo_mat_khau(app):
    a, _ = dn(app, "anh.a", [vh()])
    luu_rdp(a)
    t = a.get("/phien", environ_overrides=ENV).get_data(as_text=True)
    assert 'id="pt-term"' in t and 'id="pt-rdp"' in t and "@@PT_TERM@@" not in t
    assert t.index('id="pt-t-term"') < t.index('id="pt-term"') < t.index('id="pt-rdp"')
    assert MK_RDP not in t


def test_trang_phien_trinh_duyet_that(app):
    """Chromium that: trang Phien + tab RDP chay khong loi JS, nhan RDP (khong 'undefined'), tab RDP liet ke may; API la ma that (qua test client)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("khong co playwright")
    if not os.path.exists("/usr/bin/chromium"):
        pytest.skip("khong co chromium")
    a, _ = dn(app, "anh.a", [vh()])
    luu_rdp(a, ten="PC Ke toan")
    pj(a, "/phien/api/luu", {"loai": "ssh", "ten": "SW1", "host": "10.0.0.5", "user": "admin"})

    def phuc_vu(route):
        from urllib.parse import urlsplit
        u = urlsplit(route.request.url)
        duong = u.path + ("?" + u.query if u.query else "")
        if not (u.path.startswith("/phien") or u.path.startswith("/remote-desktop/trang-thai") or u.path == "/remote-desktop/phien"):
            return route.fulfill(status=204, body="")
        r = a.open(duong, method=route.request.method, data=route.request.post_data_buffer,
                   headers={"Content-Type": route.request.headers.get("content-type", "")}, environ_overrides=ENV)
        route.fulfill(status=r.status_code, content_type=r.headers.get("Content-Type", "text/html"), body=r.get_data())
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg = br.new_context().new_page()
        loi = []
        pg.on("pageerror", lambda e: loi.append(str(e)))
        pg.route("http://pi.test/**", phuc_vu)
        pg.goto("http://pi.test/phien")
        pg.wait_for_timeout(800)
        trai = pg.inner_text("body")
        assert "SW1" in trai and "PC Ke toan" not in trai and "undefined" not in trai    # 2.1.3: tab Terminal khong con may RDP
        pg.click("#pt-t-rdp")
        pg.wait_for_timeout(500)
        assert pg.is_visible("#pt-rdp") and not pg.is_visible("#pt-term")
        assert "PC Ke toan" in pg.inner_text("#pt-rdp")
        assert MK_RDP not in pg.content()
        assert not loi, loi
        br.close()


def test_L3_ha_cap_bao_mat_bo_mat_khau_nang_cap_giu(app, tmp_path):
    """L-3: doi security sang che do YEU hon (nla -> tls/any/rdp) thi bo mat khau da luu; manh hon hoac giu nguyen thi giu."""
    a, ua = dn(app, "anh.a", [vh()])
    co = {"loai": "rdp", "ten": "PC", "host": "10.0.0.33", "port": 3389, "user": "ketoan", "domain": "CONGTY"}
    ma = luu_rdp(a, security="tls")
    pj(a, "/phien/api/luu", dict(co, ma=ma, security="nla"))
    assert "mk" in doc_kho(tmp_path, ua)["phien"][0]
    pj(a, "/phien/api/luu", dict(co, ma=ma, security="rdp"))
    assert "mk" not in doc_kho(tmp_path, ua)["phien"][0]


# ---------------------------------------------------------------------------------- chot 01/12: menu "Remote Desktop" -> /phien?tab=rdp
def test_menu_remote_desktop_tro_tab_rdp():
    from consolesystem.web import layout as L
    ds = [c for m in L.NAV_ITEMS if m[0] == "nhom" for c in m[3]]
    rd = [c for c in ds if c[1] == "Remote Desktop"]
    assert rd and rd[0][0] == "/phien?tab=rdp"
    assert not any(c[0] == "/remote-desktop" for c in ds)


def test_menu_hien_cho_nguoi_co_thiet_bi_mang_va_sang_dung_muc(app):
    from consolesystem.core import phan_quyen as PQ
    from consolesystem.web import layout as L
    nav = L._nav_cho(PQ.NguCanh(False, {"thiet-bi-mang": "toan"}, {}))
    assert "/phien?tab=rdp" in [c[0] for m in nav if m[0] == "nhom" for c in m[3]]
    nav = L._nav_cho(PQ.NguCanh(False, {"ho-tro-tu-xa": "toan"}, {}))
    assert "/phien?tab=rdp" not in [c[0] for m in nav if m[0] == "nhom" for c in m[3]]
    a, _ = dn(app, "anh.a", [vh()])
    import re
    t = a.get("/phien?tab=rdp", environ_overrides=ENV).get_data(as_text=True)
    sang = re.findall(r'<a href="([^"]+)" class="active"', t)
    assert "/phien?tab=rdp" in sang and "/phien" not in sang, sang
    t = a.get("/phien", environ_overrides=ENV).get_data(as_text=True)
    sang = re.findall(r'<a href="([^"]+)" class="active"', t)
    assert "/phien" in sang and "/phien?tab=rdp" not in sang, sang
    t = a.get("/remote-desktop", environ_overrides=ENV).get_data(as_text=True)          # trang cu giu nguyen, menu sang muc Remote Desktop
    assert a.get("/remote-desktop", environ_overrides=ENV).status_code == 200 and "/phien?tab=rdp" in re.findall(r'<a href="([^"]+)" class="active"', t)


def test_tab_rdp_co_lien_ket_trang_cu():
    from consolesystem.features.terminal import phien as PH
    assert 'href="/remote-desktop"' in PH.TRANG_DAY_DU


def test_vao_tu_menu_mo_dung_tab_rdp(app):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("khong co playwright")
    if not os.path.exists("/usr/bin/chromium"):
        pytest.skip("khong co chromium")
    a, _ = dn(app, "anh.a", [vh()])
    luu_rdp(a, ten="PC Ke toan")

    def phuc_vu(route):
        from urllib.parse import urlsplit
        u = urlsplit(route.request.url)
        r = a.open(u.path + ("?" + u.query if u.query else ""), method=route.request.method, data=route.request.post_data_buffer,
                   headers={"Content-Type": route.request.headers.get("content-type", "")}, environ_overrides=ENV)
        route.fulfill(status=r.status_code, content_type=r.headers.get("Content-Type", "text/html"), body=r.get_data())
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg = br.new_context().new_page()
        loi = []
        pg.on("pageerror", lambda e: loi.append(str(e)))
        pg.route("http://pi.test/**", phuc_vu)
        pg.goto("http://pi.test/phien")
        pg.wait_for_timeout(600)
        pg.click('.side .nav a[href="/phien?tab=rdp"]')                  # bam menu that
        pg.wait_for_timeout(900)
        tab_rdp = pg.is_visible("#pt-rdp") and not pg.is_visible("#pt-term")
        chon = pg.get_attribute("#pt-t-rdp", "aria-selected")
        co_may = "PC Ke toan" in pg.inner_text("#pt-rdp")
        br.close()
    assert tab_rdp and chon == "true" and co_may
    assert not loi, loi


# ---------------------------------------------------------------------------------- R-2: tab RDP (menu tro toi) hien canh bao duong lui uid 1000 + nut "Cai / bat guacd"
@pytest.mark.parametrize("user_rieng", [False, True])
def test_R2_tab_rdp_canh_bao_lui_ve_user_mac_dinh(app, user_rieng):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("khong co playwright")
    if not os.path.exists("/usr/bin/chromium"):
        pytest.skip("khong co chromium")
    import json
    a, _ = dn(app, "anh.a", [vh()])

    def phuc_vu(route):
        from urllib.parse import urlsplit
        u = urlsplit(route.request.url)
        if u.path == "/remote-desktop/trang-thai":
            return route.fulfill(status=200, content_type="application/json",
                                 body=json.dumps({"guacd": True, "dang_cai": False, "guacd_user_rieng": user_rieng}))
        r = a.open(u.path + ("?" + u.query if u.query else ""), method=route.request.method, data=route.request.post_data_buffer,
                   headers={"Content-Type": route.request.headers.get("content-type", "")}, environ_overrides=ENV)
        route.fulfill(status=r.status_code, content_type=r.headers.get("Content-Type", "text/html"), body=r.get_data())
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg = br.new_context().new_page()
        loi = []
        pg.on("pageerror", lambda e: loi.append(str(e)))
        pg.route("http://pi.test/**", phuc_vu)
        pg.goto("http://pi.test/phien?tab=rdp")
        pg.wait_for_timeout(900)
        canh = pg.locator("#rd-canh")
        thay = canh.count() == 1 and canh.is_visible()
        chu = canh.inner_text() if thay else ""
        nut = pg.is_visible("#rd-cai")
        br.close()
    assert not loi, loi
    if user_rieng:
        assert not thay and not nut
    else:
        assert thay and "uid 1000" in chu and "Cài / bật guacd" in chu, chu
        assert nut
