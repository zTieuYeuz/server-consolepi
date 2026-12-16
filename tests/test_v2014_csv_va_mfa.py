"""2.0.14: (1) o chuoi trong CSV bao cao may tram khong chay thanh cong thuc Excel, so van la so; (2) trang Tai khoan canh bao khi tai khoan goc chua bat MFA (chi canh bao)."""
import csv
import io
import json
import os
import sys

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import totp as TOTP  # noqa: E402
from consolesystem.core.esc import o_csv  # noqa: E402
from test_v2011_rdp_phien import ENV, MK, app, dn, kho  # noqa: E402,F401
from test_v2013_bao_cao import may, o  # noqa: E402

CT = '=HYPERLINK("http://x.invalid","bấm")'
DAU = ("=", "+", "-", "@", "\t", "\r")

XAU = may("MAY-XAU", ngay_truoc=3, disks=[o("=O", 95, "Unencrypted")], av={"name": "@virus", "is_active": False, "is_updated": False},
          fw=[{"ten": "Công cộng", "bat": False}], smb1="Enabled", ip="10.0.0.9", bi_danh="=1+1")
XAU["bao_cao"].update(
    applications=[{"name": CT, "version": "-2.0", "publisher": "Công ty Đầu Tư", "install_date": "+84"},
                  {"name": "Phần mềm Kế Toán", "version": "1.0", "publisher": "@sum", "install_date": ""}],
    printers=[{"name": "\t=may in", "port": "USB001", "is_default": True, "is_network": False, "is_shared": -1}],
    pending_updates=[{"title": "+cmd|' /C calc'!A0", "kb": "KB1"}],
    networkadapters=[{"name": "-card", "mac_address": "AA", "addresses": "10.0.0.9", "default_gateway": "", "dns_servers": "", "dhcp_enabled": False}])

# dong tieu de va dung mot dong du lieu dau tien cua tung mau (None = khong so, vi phu thuoc gio chay)
MAU = {
    "may": ["Tên", "IP", "MAC", "Hệ điều hành", "Phiên bản", "Hãng", "Model", "Serial", "CPU", "RAM", "Người dùng", "Báo cáo lúc"],
    "phan-mem": ["Máy", "IP", "Phần mềm", "Phiên bản", "Nhà sản xuất", "Ngày cài"],
    "o-dia": ["Máy", "Ổ", "Hệ tập tin", "Dung lượng", "Còn trống", "Mức dùng %", "BitLocker"],
    "bao-mat": ["Máy", "Diệt virus", "Đang bật", "CSDL mới", "Tường lửa tắt", "SMB1", "Tự động cập nhật"],
    "cap-nhat": ["Máy", "Tiêu đề", "KB"],
    "may-in": ["Máy", "Máy in", "Cổng", "Mặc định", "Mạng", "Chia sẻ"],
    "mang": ["Máy", "Card", "MAC", "IP", "Cổng mặc định", "DNS", "DHCP"],
    "lau-khong-bao-cao": ["Máy", "IP", "Báo cáo lần cuối", "Số ngày chưa báo cáo"],
    "o-gan-day": ["Máy", "Ổ", "Dung lượng", "Còn trống", "Mức dùng %"],
    "van-de-bao-mat": ["Máy", "IP", "Vấn đề", "Báo cáo lúc"],
    "chua-bitlocker": ["Máy", "Ổ", "Dung lượng", "Báo cáo lúc"],
}


@pytest.fixture
def qt(app, monkeypatch):
    from ui import tk_dulieu as DL
    xau = dict(XAU, kiem_ke={"phan_mem": [{"ten": CT, "pb": "-1", "nsx": "Công ty Đầu Tư"}, {"ten": "Bộ gõ tiếng Việt", "pb": "4.3", "nsx": None}]})
    monkeypatch.setattr(DL.MAY, "doc", lambda: [dict(xau)])
    return dn(app, "sa.csv", [], super_admin=True)[0]


def tai(c, url):
    r = c.get(url, environ_overrides=ENV)
    assert r.status_code == 200 and r.mimetype == "text/csv", url
    chu = r.get_data().decode("utf-8")
    assert chu.startswith("﻿") and not chu.startswith("﻿﻿")
    return list(csv.reader(io.StringIO(chu[1:], newline="")))


def test_o_csv_chi_doi_chuoi():
    assert [o_csv(x) for x in ("=a", "+a", "-a", "@a", "\ta", "\ra")] == ["'=a", "'+a", "'-a", "'@a", "'\ta", "'\ra"]
    assert [o_csv(x) for x in (-5, 0, 1.5, True, None, "", "Máy 1", "a=b")] == [-5, 0, 1.5, True, None, "", "Máy 1", "a=b"]


def test_du_cac_mau_bao_cao():
    from consolesystem.features.uem.uem_trang_b import BAO_CAO
    assert set(BAO_CAO) == set(MAU)


@pytest.mark.parametrize("loai", sorted(MAU))
def test_moi_mau_dung_tieu_de_va_khong_con_o_cong_thuc(qt, loai):
    dong = tai(qt, "/uem/bao-cao/%s.csv" % loai)
    assert dong[0] == MAU[loai] and len(dong) >= 2
    assert dong[1][0] == "'=1+1"
    assert not [x for d in dong[1:] for x in d if x.startswith(DAU) and x != "-1"]          # "-1" o may-in la so that (kiem rieng ben duoi)


def test_noi_dung_giu_nguyen_so_va_tieng_viet(qt):
    pm = tai(qt, "/uem/bao-cao/phan-mem.csv")
    assert pm[1][2:] == ["'" + CT, "'-2.0", "Công ty Đầu Tư", "'+84"]
    assert pm[2][2:] == ["Phần mềm Kế Toán", "1.0", "'@sum", ""]
    assert tai(qt, "/uem/bao-cao/may-in.csv")[1][1:] == ["'\t=may in", "USB001", "True", "False", "-1"]          # so am kieu SO khong bi them '
    assert tai(qt, "/uem/bao-cao/o-gan-day.csv")[1][1:] == ["'=O", "100 GB", "5 GB", "95"]
    assert tai(qt, "/uem/bao-cao/lau-khong-bao-cao.csv")[1][3] == "3"
    assert "Diệt virus đang tắt" in tai(qt, "/uem/bao-cao/van-de-bao-mat.csv")[1][2]


def test_phan_mem_cua_mot_may_va_kiem_ke(qt):
    mot = tai(qt, "/uem/may/MAY-XAU/phan-mem.csv")
    assert mot[0] == ["Tên", "Phiên bản", "Nhà sản xuất", "Ngày cài"] and "'" + CT in [d[0] for d in mot[1:]]
    kk = tai(qt, "/deployos/trienkhai/may/MAY-XAU/kiemke.csv")
    assert kk == [["phan_mem", "phien_ban", "nha_san_xuat"], ["'" + CT, "'-1", "Công ty Đầu Tư"], ["Bộ gõ tiếng Việt", "4.3", ""]]


# ---------------------------------------------------------------- canh bao tai khoan goc
CANH = 'id="ql-canh-goc"'


def _vao(app, ten, goc):
    uid = ND.tao_user(ten, "local", MK, mfa_bat_buoc=False, goc=goc, super_admin=True)
    c = app.test_client()
    r = c.post("/login", data={"username": ten, "password": MK}, environ_overrides=ENV)
    assert r.status_code == 302 and "/login/mfa" not in r.headers["Location"]
    assert r.headers["Location"].endswith("/tai-khoan/cai-mfa") is goc          # 2.0.15: tai khoan goc luon bi dan vao cai MFA (khong khoa ngoai)
    return c, uid


def _trang(c):
    r = c.get("/tai-khoan", environ_overrides=ENV)
    assert r.status_code == 200
    return r.get_data(as_text=True)


def test_goc_chua_mfa_thay_canh_bao_va_khong_bi_chan(app):
    c, uid = _vao(app, "goc.thu", True)
    t = _trang(c)
    than = t.split('<div id="ql-app"')[0]
    assert CANH in than and "chưa bật xác thực hai bước" in than
    assert c.get("/", environ_overrides=ENV).headers["Location"].endswith("/tai-khoan/cai-mfa")          # 2.0.15: chua cai MFA thi chua dung duoc gi khac
    j = c.get("/tai-khoan/api", environ_overrides=ENV).get_json()
    assert j["ok"] and j["cho_cai_mfa"] is True and j["mfa"]["da_cai"] is False
    c.set_cookie("cs-lang", "en")
    en = _trang(c)
    assert "This root account does not have two-step verification" in en and "Tài khoản gốc này chưa bật" not in en


def test_bat_mfa_xong_het_canh_bao(app):
    c, uid = _vao(app, "goc.thu", True)
    assert CANH in _trang(c)
    with c.session_transaction() as s:
        h = {"X-CSRF-Token": s["csrf"]}
    r = c.post("/tai-khoan/api/mfa/cai", json={}, headers=h, environ_overrides=ENV).get_json()
    assert r["ok"], r
    ma = TOTP.ma_tai_buoc(r["bi_mat"], TOTP.buoc_hien_tai())
    assert c.post("/tai-khoan/api/mfa/xac-nhan", json={"ma": ma}, headers=h, environ_overrides=ENV).get_json()["ok"]
    assert ND.doc()["nguoi_dung"][uid]["mfa"]["da_cai"] and CANH not in _trang(c)


def test_nguoi_khong_phai_goc_khong_thay(app):
    assert CANH not in _trang(_vao(app, "nguoi.thuong", False)[0])


def test_loi_khi_kiem_canh_bao_trang_van_mo(app, monkeypatch):
    c, _ = _vao(app, "goc.thu", True)
    from consolesystem.features.rbac import taikhoan as TK
    monkeypatch.setattr(TK, "_toi", lambda: 1 / 0)
    assert CANH not in _trang(c)


def test_goc_tai_khoan_he_dieu_hanh_dang_nhap_nhu_cu_va_thay_canh_bao(app, monkeypatch):
    """Truong hop that: root dang nhap bang mat khau he dieu hanh, ban ghi goc tu tao luc dang nhap dau."""
    from consolesystem.web import auth
    monkeypatch.setattr(auth, "_xac_thuc_pam", lambda ten, mk: (ten == "root" and mk == MK, ""))
    c = app.test_client()
    r = c.post("/login", data={"username": "root", "password": MK}, environ_overrides=ENV)
    assert r.status_code == 302 and r.headers["Location"].endswith("/tai-khoan/cai-mfa")
    assert CANH in _trang(c)


def test_trinh_duyet_that_trang_ve_binh_thuong_va_an_canh_bao_khi_da_bat(app):
    """Chromium that: trang Tai khoan van ve du the, khong loi JS; dong canh bao hien khi chua bat va an khi API bao da bat."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("khong co playwright")
    if not os.path.exists("/usr/bin/chromium"):
        pytest.skip("khong co chromium")
    c, _ = _vao(app, "goc.thu", True)
    html = _trang(c)
    api = c.get("/tai-khoan/api", environ_overrides=ENV).get_json()
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        for da_cai in (False, True):
            pg = br.new_context().new_page()
            loi = []
            pg.on("pageerror", lambda e: loi.append(str(e)))

            tra = dict(api, mfa=dict(api["mfa"], da_cai=da_cai))

            def phuc_vu(route):
                u = route.request.url
                if u.endswith("/tai-khoan"):
                    route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html)
                elif u.endswith("/tai-khoan/api"):
                    route.fulfill(status=200, content_type="application/json", body=json.dumps(tra))
                else:
                    route.fulfill(status=404, body="")
            pg.route("http://pi.test/**", phuc_vu)
            pg.goto("http://pi.test/tai-khoan")
            pg.wait_for_selector(".ql-the-tk")
            assert pg.locator(".ql-the-tk").count() == 3
            assert pg.locator("#ql-canh-goc").is_visible() is (not da_cai)
            assert not loi, loi
        br.close()
