"""2.0.11: (1) 'Tai khoan' la tab cua nhom 'Quan ly nguoi dung'; (2) che do Chi xem tren giao dien (web/chi_xem.py): trang gan du lieu quyen + JS/CSS chung de MO di nut/bieu mau ghi;
(3) ma nguon/ISO khong tao tai khoan thu (ceo-test...)."""
import json
import os
import re
import subprocess

import pytest

from consolesystem.core import nguoidung as ND
from consolesystem.core import phan_quyen as PQ
from consolesystem.web import chi_xem as CX
from test_v2010_cong_quyen import ENV, app, cx, dang_nhap, kho, mo, phien_cua, tao, vh  # noqa: F401  (fixture app/kho dung chung)

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _du_lieu(html):
    m = re.search(r"window\.CS_QUYEN=(\{.*?\});", html, re.S)
    return json.loads(m.group(1)) if m else None


# ------------------------------------------------------------------ (1) menu
def test_tai_khoan_trong_nhom_quan_ly_nguoi_dung_khong_con_o_cai_dat():
    from consolesystem.web import layout as L
    nhom = {m[1]: [c[0] for c in m[3]] for m in L.NAV_ITEMS if m[0] == "nhom"}
    assert "/tai-khoan" in nhom["Quản lý người dùng"] and nhom["Quản lý người dùng"][-1] == "/tai-khoan"
    assert "/tai-khoan" not in nhom["Cài đặt"]
    assert sum(1 for m in L.NAV_ITEMS if m[0] == "nhom" for c in m[3] if c[0] == "/tai-khoan") == 1


def test_user_thuong_thay_nhom_chi_voi_tab_tai_khoan(app):
    tao("chi.xem", [cx()])
    html = phien_cua(app, "chi.xem").get("/tai-khoan", environ_overrides=ENV).get_data(as_text=True)
    khoi = html[html.index('data-g="Quản lý người dùng"'):]
    khoi = khoi[:khoi.index("</div></div></div>")]
    assert 'href="/tai-khoan"' in khoi and "/quan-ly-nguoi-dung/users" not in khoi
    assert 'data-quan-ly="0"' in html                    # JS chi hien tab Tai khoan
    sa = tao("sa.root", super_admin=True, mfa=False)
    c = phien_cua(app, "sa.root")
    html = c.get("/tai-khoan", environ_overrides=ENV).get_data(as_text=True)
    assert 'data-quan-ly="1"' in html and 'href="/quan-ly-nguoi-dung/users"' in html and sa


# ------------------------------------------------------------------ (2) Chi xem
def test_bang_quyen_ghi_theo_muc():
    nc = PQ.NguCanh(False, {"nhat-ky": "xem", "may-tram": "toan", "ag-kho": "xem"})
    t = {x[0]: x[1] for x in CX.bang_quyen_ghi(nc)}
    assert t["/logs"] == 0 and t["/uem"] == 1 and t["/uem/trien-khai/kho"] == 0 and t["/tai-khoan"] == 1 and t["/cap-nhat"] == 0 and t["/login"] == 1
    assert t["/remote/bat"] == 0 and t["/commands/send"] == 0                      # duong dan Super Admin chinh xac / tien to SUPER
    assert CX.muc_trang(nc, "/logs") == "xem" and CX.muc_trang(nc, "/uem/may") == "" and CX.muc_trang(nc, "/tai-khoan") == ""
    assert CX.muc_trang(nc, "/cap-nhat") == "" and CX.muc_trang(nc, "/khong/co") == ""


def test_trang_chi_xem_duoc_gan_co_che_va_super_admin_khong(app):
    tao("chi.xem", [cx()])
    c = phien_cua(app, "chi.xem")
    h = c.get("/logs", environ_overrides=ENV)
    assert h.status_code == 200
    html = h.get_data(as_text=True)
    d = _du_lieu(html)
    assert d["m"] == "xem" and html.count('id="cs-chi-xem-js"') == 1 and 'id="cs-chi-xem-css"' in html and html.rfind("cs-chi-xem-js") < html.rfind("</body>")
    assert any(x[0] == "/logs" and x[1] == 0 for x in d["t"])
    tao("sa.root", super_admin=True, mfa=False)
    assert "CS_QUYEN" not in phien_cua(app, "sa.root").get("/logs", environ_overrides=ENV).get_data(as_text=True)
    assert "CS_QUYEN" not in mo(app).get("/login", environ_overrides=ENV).get_data(as_text=True)      # chua dang nhap: khong gan
    j = c.get("/api/status", environ_overrides=ENV)
    assert "CS_QUYEN" not in j.get_data(as_text=True)                                              # chi gan cho HTML


def test_van_hanh_toan_quyen_trang_khong_o_che_do_chi_xem(app):
    tao("van.hanh", [vh()])
    d = _du_lieu(phien_cua(app, "van.hanh").get("/uem", environ_overrides=ENV).get_data(as_text=True))
    assert d["m"] == ""                                            # bang quyen van co (chan form sang chuc nang khac), nhung trang khong bi khoa


def test_phu_trang_chinh_chi_xem(app):
    """Liet ke trang chinh: moi trang nguoi Chi xem mo duoc deu phai mang du lieu quyen (m='xem' cho trang chuc nang 3 muc)."""
    tao("chi.xem", [cx()])
    c = phien_cua(app, "chi.xem")
    trang = ["/wifi", "/bluetooth", "/remote", "/phien", "/console", "/remote-desktop", "/uem", "/uem/may", "/uem/phan-mem", "/uem/bao-mat", "/uem/trien-khai", "/rustdesk",
             "/uem/profiles", "/uem/bao-cao", "/uem/quan-tri", "/nettools", "/deployos", "/deployos/trienkhai", "/storage", "/tai-nguyen", "/kho-trung-tam", "/commands",
             "/settings", "/logs", "/tai-khoan", "/gopy", "/docs", "/"]
    chua_phu, khong_mo = [], []
    for p in trang:
        r = c.get(p, environ_overrides=ENV)
        if r.status_code != 200:
            khong_mo.append((p, r.status_code))
            continue
        d = _du_lieu(r.get_data(as_text=True))
        if d is None:
            chua_phu.append(p)                                      # 200 nhung khong phai HTML day du (vd. stream): ghi nhan, khong sua
        elif PQ.chuc_nang_cua(p) in ND.CHUC_NANG and ND.CHUC_NANG[PQ.chuc_nang_cua(p)] == 3:
            assert d["m"] == "xem", p
    assert not chua_phu, chua_phu


def test_nguoi_chi_xem_post_van_bi_chan_backend(app):
    tao("chi.xem", [cx()])
    c = phien_cua(app, "chi.xem")
    assert c.post("/logs/xoa", data={}, environ_overrides=ENV).status_code in (403, 404, 405)
    assert c.post("/uem/trien-khai/chay", data={"hanh_dong": "cai"}, environ_overrides=ENV).status_code == 403


def test_js_css_co_dinh_khong_dung_innerhtml_va_cu_phap_hop_le():
    js = open(os.path.join(GOC, "src/consolesystem/assets/web/chi-xem.js"), encoding="utf-8").read()
    assert "innerHTML" not in js and "eval(" not in js and "data-cho-phep" in js and "MutationObserver" in js
    try:
        r = subprocess.run(["node", "--check", os.path.join(GOC, "src/consolesystem/assets/web/chi-xem.js")], capture_output=True, text=True, timeout=30)
    except FileNotFoundError:
        pytest.skip("khong co node")
    assert r.returncode == 0, r.stderr


# ------------------------------------------------------------------ (3) khong tai khoan thu trong ma nguon / ISO
def test_ma_nguon_va_iso_khong_tao_tai_khoan_thu():
    cam = re.compile(r"ceo[-_ ]?test|tai-khoan-thu|test-account", re.I)
    loi = []
    for goc in ("src", "iso", "tools", "kho-scripts", "packaging", "debian", "scripts"):
        d = os.path.join(GOC, goc)
        for r, _, fs in os.walk(d):
            if "/.git" in r or "node_modules" in r:
                continue
            for f in fs:
                p = os.path.join(r, f)
                try:
                    if os.path.getsize(p) < 3_000_000 and cam.search(open(p, encoding="utf-8", errors="ignore").read()):
                        loi.append(os.path.relpath(p, GOC))
                except OSError:
                    pass
    assert not loi, loi


def test_hanh_vi_js_voi_dom_gia():
    try:
        r = subprocess.run(["node", os.path.join(GOC, "tests/js/chi_xem_thu.js"), os.path.join(GOC, "src/consolesystem/assets/web/chi-xem.js")], capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        pytest.skip("khong co node")
    assert r.returncode == 0 and "OK" in r.stdout, r.stdout + r.stderr
