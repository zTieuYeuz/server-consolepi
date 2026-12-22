"""2.1.3: Role Management an muc con khi chuc nang chua cap (tick giu nguyen, quyen con vo hieu o MAY CHU) va thu/mo tung nhom lon."""
import os
import sys

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from test_v2011_rdp_phien import ENV, MK, app, dn, kho  # noqa: E402,F401
from test_v2011_rdp_tep import _co_chromium  # noqa: E402

from consolesystem.core import nguoidung as ND  # noqa: E402

OPT = "thiet-bi-mang.serial"
TBM = "thiet-bi-mang"


def test_quyen_con_vo_hieu_khi_nhom_khong_cap_chuc_nang_cha(kho):
    tat = ND.tao_nhom_vai_tro("Da tat", quyen={"cong-cu-mang": "toan"}, tuy_chon={OPT: True})
    khac = ND.tao_nhom_vai_tro("Khong tick", quyen={TBM: "toan"})
    uid = ND.tao_user("anh.x", mat_khau=MK, nhom_vai_tro=[tat, khac])
    assert ND.muc_quyen(uid, TBM) == "toan" and ND.tuy_chon_hieu_luc(uid) == {}    # co chuc nang tu nhom khac van khong duoc thua tick cua nhom da tat
    ND.sua_nhom_vai_tro(tat, quyen={TBM: "toan"})
    assert ND.tuy_chon_hieu_luc(uid) == {OPT: True}                                 # bat lai: tick cu con nguyen
    ND.sua_nhom_vai_tro(tat, quyen={TBM: "khong"})
    assert ND.tuy_chon_hieu_luc(uid) == {} and ND.doc()["nhom_vai_tro"][tat]["tuy_chon"][OPT] is True


@pytest.mark.skipif(not _co_chromium(), reason="khong co playwright/chromium")
def test_trinh_duyet_an_hien_muc_con_va_thu_mo_nhom(app):
    from urllib.parse import urlsplit

    from playwright.sync_api import sync_playwright
    c, _ = dn(app, "sa.root", [], super_admin=True)
    rid = ND.tao_nhom_vai_tro("Thu", quyen={TBM: "toan"}, tuy_chon={OPT: True}, camera=["cong_truoc"])
    loi = []

    def noi(route):
        r = route.request
        u = urlsplit(r.url)
        hd = {k: v for k, v in r.headers.items() if k.lower() in ("content-type", "x-csrf-token", "x-console-pi")}
        k = c.open(u.path + ("?" + u.query if u.query else ""), method=r.method, headers=hd, data=r.post_data_buffer, environ_overrides=ENV)
        route.fulfill(status=k.status_code, headers={"content-type": k.content_type}, body=k.get_data())
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg = br.new_context(viewport={"width": 1366, "height": 900}).new_page()
        pg.on("pageerror", lambda e: loi.append(str(e)))
        pg.route("http://pi.test/**", noi)
        pg.goto("http://pi.test/quan-ly-nguoi-dung/nhom-vai-tro")
        pg.click(".ql-muc:has-text('Thu')")
        con, cam = pg.locator("[data-con-cua='%s']" % TBM), pg.locator("[data-con-cua=camera]")
        muc = lambda ten, m: pg.click("[aria-label^='Mức quyền: %s'] [data-m=%s]" % (ten, m))  # noqa: E731
        nhom = pg.locator("button.ql-nhom-cn:has-text('Kết nối thiết bị')")
        assert con.is_visible() and not cam.is_visible() and "1/1 chức năng được cấp" in nhom.inner_text()
        muc("Kết nối thiết bị", "khong")
        assert not con.is_visible() and "0/1" in nhom.inner_text()
        muc("Kết nối thiết bị", "toan")
        assert con.is_visible() and con.locator("input").first.is_checked()
        muc("Camera", "toan")
        assert cam.is_visible() and cam.locator("input").is_checked()
        muc("Camera", "khong")
        nhom.focus()                                                            # ban phim: Enter thu, Space mo
        pg.keyboard.press("Enter")
        assert nhom.get_attribute("aria-expanded") == "false" and not con.is_visible() and "1/1" in nhom.inner_text()
        pg.keyboard.press("Tab")
        assert pg.evaluate("document.activeElement.classList.contains('ql-nhom-cn')")    # muc ben trong nhom da thu khong nhan focus
        nhom.focus()
        pg.keyboard.press("Space")
        assert con.is_visible()
        muc("Kết nối thiết bị", "khong")
        pg.click("text=Lưu nhóm")
        pg.wait_for_function("document.querySelector('.ql-dirty').hidden")
        if os.environ.get("CS_ANH"):
            pg.screenshot(path=os.environ["CS_ANH"], full_page=True)
        br.close()
    assert not loi, loi
    g = ND.doc()["nhom_vai_tro"][rid]
    assert g["quyen"].get(TBM, "khong") == "khong" and g["tuy_chon"][OPT] is True and g["camera"] == ["cong_truoc"]
