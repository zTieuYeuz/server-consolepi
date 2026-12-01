"""2.0.11 (anh Thoai 01/12, NV6 tai hien anh 16): ban phim ao kiosk (#cpvk) KHONG go duoc vao popup Quan ly nguoi dung (<dialog> mo bang showModal() lam
body "inert" -> ban phim gan o body khong bam duoc). Sua theo moPop cua NV6: mo popup thi chuyen #cpvk/#cpvktoggle vao trong popup, dong thi tra ve."""
import os
import sys

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from test_v2010_phien_rieng import ENV, app, dn, kho  # noqa: E402,F401


def _co_chromium():
    try:
        import playwright  # noqa: F401
    except ImportError:
        return False
    return os.path.exists("/usr/bin/chromium")


@pytest.mark.skipif(not _co_chromium(), reason="khong co playwright/chromium")
def test_ban_phim_ao_go_duoc_vao_popup_them_user(app):
    from playwright.sync_api import sync_playwright
    s, _ = dn(app, "sa.root", [], super_admin=True)

    def phuc_vu(route):
        from urllib.parse import urlsplit
        u = urlsplit(route.request.url)
        r = s.open(u.path + ("?" + u.query if u.query else ""), method=route.request.method, data=route.request.post_data_buffer,
                   headers={k: v for k, v in route.request.headers.items() if k.lower() in ("content-type", "x-csrf-token")}, environ_overrides=ENV)
        hd = {"Content-Type": r.headers.get("Content-Type", "text/html")}
        if r.headers.get("Location"):
            hd["Location"] = r.headers["Location"]
        route.fulfill(status=r.status_code, headers=hd, body=r.get_data())
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg = br.new_context(viewport={"width": 1280, "height": 800}).new_page()
        loi = []
        pg.on("pageerror", lambda e: loi.append(str(e)))
        pg.route("http://localhost:8097/**", phuc_vu)
        pg.goto("http://localhost:8097/quan-ly-nguoi-dung/users")                # localhost = man hinh kiosk: ban phim ao bat san
        pg.wait_for_timeout(1200)
        pg.get_by_role("button", name="Thêm user").click()
        pg.wait_for_selector("dialog.ql-pop[open]")
        pg.wait_for_timeout(500)
        o = pg.locator("dialog.ql-pop[open] input[type=text]").first          # o ten user (o dau tien la nut radio loai tai khoan)
        hop_o = o.bounding_box()
        pg.mouse.click(hop_o["x"] + 10, hop_o["y"] + hop_o["height"] / 2)
        pg.wait_for_timeout(300)
        for chu in ("q", "w"):
            phim = pg.locator("#cpvk button", has_text=chu).filter(has_text=chu).first
            hop = phim.bounding_box()
            assert hop, "khong thay phim " + chu
            pg.mouse.click(hop["x"] + hop["width"] / 2, hop["y"] + hop["height"] / 2)   # cu chi that (ton trong inert), khong ep click
            pg.wait_for_timeout(150)
        gia_tri = o.input_value()
        trong_popup = pg.evaluate("!!document.querySelector('dialog.ql-pop[open] #cpvk')")
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(300)
        ve_body = pg.evaluate("document.getElementById('cpvk') && document.getElementById('cpvk').parentNode === document.body")
        br.close()
    assert gia_tri == "qw", gia_tri
    assert trong_popup and ve_body
    assert not loi, loi
