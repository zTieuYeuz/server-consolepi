"""2.0.13: bang truyen file Remote Desktop hai cot (Gui file | Lay file). Cot "Lay file" liet ke O CONSOLE (khong phai ca o may remote);
ten nguy hiem hien da loc va KHONG xin duoc. Chromium that + guacd gia (cho ack tung khuc nhu guacd 1.5.5)."""
import base64
import json
import os
import re
import sys

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from test_v2011_rdp_tep import ENV, _co_chromium, _ma, app, dn, kho  # noqa: E402,F401

pytestmark = pytest.mark.skipif(not _co_chromium(), reason="khong co playwright/chromium")

CHI_MUC = "application/vnd.glyptodon.guacamole.stream-index+json"
TEN_XAU = "‮gpj.exe"
O_CONSOLE = {
    "/": {"\\Download": CHI_MUC, "\\bao cao.txt": "application/octet-stream", "\\Thu muc": CHI_MUC, "\\" + TEN_XAU: "application/octet-stream",
          "\\<img src=x onerror=window.__xss=1>.txt": "application/octet-stream"},
    "\\Thu muc": {"\\Thu muc\\ben-trong.bin": "application/octet-stream"},
}
TEP = {"\\bao cao.txt": b"hello", "\\Thu muc\\ben-trong.bin": b"abc"}


def _tach(chuoi):
    """Cac lenh Guacamole trong mot thong diep -> danh sach [op, tham so...]."""
    ra, lenh, i = [], [], 0
    while i < len(chuoi):
        cham = chuoi.index(".", i)
        n = int(chuoi[i:cham])
        lenh.append(chuoi[cham + 1:cham + 1 + n])
        sau = chuoi[cham + 1 + n]
        i = cham + 2 + n
        if sau == ";":
            ra.append(lenh)
            lenh = []
    return ra


def _chay(app, hanh_dong, tep="1", rong=1280, co_o=True, ai="sa.root", lo=(), cao=800):
    from playwright.sync_api import sync_playwright
    s, _ = dn(app, ai, [], super_admin=True)
    html = s.get("/remote-desktop/xem?tok=t1&ten=PC&tep=" + tep, environ_overrides=ENV).get_data(as_text=True)
    nk = {"get": [], "len": [], "luong": {}, "so": 10}
    lo = list(lo)                       # duong dan guacd "quen" tra loi MOT lan (thu muc da bi xoa: guacd 1.5.5 khong bao loi)

    def guacd_gia(ws):
        ws.send(_ma("", "0f0e0d0c-0b0a-4908-8706-050403020100") + _ma("ready", "$id") + _ma("size", "0", "800", "600"))
        if co_o:
            ws.send(_ma("filesystem", "0", "Console"))

        def nhan(m):
            for p in _tach(m):
                if p[0] == "get":
                    duong = p[2]
                    nk["get"].append(duong)
                    if duong in lo:
                        lo.remove(duong)
                        continue
                    nk["so"] += 1
                    idx = str(nk["so"])
                    if duong in O_CONSOLE:
                        du, kieu = json.dumps(O_CONSOLE[duong]).encode(), CHI_MUC
                    else:
                        du, kieu = TEP[duong], "application/octet-stream"
                    nk["luong"][idx] = [du, False]
                    ws.send(_ma("body", "0", idx, kieu, duong))
                elif p[0] == "ack" and p[1] in nk["luong"] and p[3] == "0":
                    du, da = nk["luong"][p[1]]
                    if not da:
                        nk["luong"][p[1]][1] = True
                        ws.send(_ma("blob", p[1], base64.b64encode(du).decode()) + _ma("end", p[1]))
                elif p[0] == "file":
                    nk["len"].append(p[3])
                    ws.send(_ma("ack", p[1], "OK", "0"))
                elif p[0] == "blob":
                    ws.send(_ma("ack", p[1], "OK", "0"))
        ws.on_message(nhan)
    loi = []
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg = br.new_context(viewport={"width": rong, "height": cao}).new_page()
        pg.on("pageerror", lambda e: loi.append(str(e)))
        pg.route("http://pi.test/**", lambda r: r.fulfill(status=200, content_type="text/html", body=html) if "/remote-desktop/xem" in r.request.url
                 else r.fulfill(status=204, body=""))
        pg.route_web_socket(re.compile(r".*/uem-vnc-ws/.*"), guacd_gia)
        pg.goto("http://pi.test/remote-desktop/xem?tok=t1&ten=PC&tep=" + tep)
        pg.wait_for_timeout(1200)
        pg.evaluate("document.getElementById('b-tep').click()")
        pg.wait_for_timeout(700)
        kq = hanh_dong(pg)
        br.close()
    assert not loi, loi
    return kq, nk


def _muc(pg, ten):
    return pg.locator("#tep-o li", has_text=ten)


def test_hai_cot_canh_nhau_va_xep_chong_man_hep(app):
    def do(pg):
        return pg.locator("#tep-cot-len").bounding_box(), pg.locator("#tep-cot-ve").bounding_box()
    (trai, phai), _ = _chay(app, do)
    assert phai["x"] >= trai["x"] + trai["width"] - 1 and abs(phai["y"] - trai["y"]) < 5
    (tren, duoi), _ = _chay(app, do, rong=420, ai="sa.hep")
    assert duoi["y"] >= tren["y"] + tren["height"] - 1 and tren["width"] > 300


def test_cot_lay_file_liet_ke_o_console_va_lay_duoc(app):
    def lam(pg):
        ds = pg.inner_text("#tep-o")
        _muc(pg, "bao cao.txt").locator("button").click()
        pg.wait_for_timeout(900)
        return ds, pg.inner_text("#tep-ds-ve"), pg.evaluate("[...document.querySelectorAll('#tep-ds-ve a.tep-luu')].map(a => a.getAttribute('download'))")
    (ds, ve, luu), nk = _chay(app, lam)
    assert "bao cao.txt" in ds and "Thu muc" in ds and "Download" in ds
    assert "Nhận xong · 5 B" in ve and luu == ["bao cao.txt"]
    assert nk["get"] == ["/", "\\bao cao.txt"]


def test_ten_nguy_hiem_hien_da_loc_va_khong_xin_duoc(app):
    def lam(pg):
        m = _muc(pg, "_gpj.exe")
        return pg.inner_text("#tep-o"), m.locator("button").is_disabled(), pg.evaluate("window.__xss || 0"), pg.evaluate("document.querySelectorAll('#tep-o img').length")
    (ds, khoa, xss, so_img), nk = _chay(app, lam)
    assert "‮" not in ds and khoa and "Tên bị chặn" in ds
    assert xss == 0 and so_img == 0 and "<img src=x" in ds
    assert nk["get"] == ["/"]


def test_vao_thu_muc_roi_quay_len(app):
    def lam(pg):
        _muc(pg, "Thu muc").locator("button").click()
        pg.wait_for_timeout(700)
        trong, duong = pg.inner_text("#tep-o"), pg.inner_text("#tep-duong")
        pg.click("#tep-len-tren")
        pg.wait_for_timeout(700)
        return trong, duong, pg.inner_text("#tep-o"), pg.is_disabled("#tep-len-tren")
    (trong, duong, ngoai, khoa), nk = _chay(app, lam)
    assert "ben-trong.bin" in trong and "Thu muc" in duong and "bao cao.txt" in ngoai and khoa
    assert nk["get"] == ["/", "\\Thu muc", "/"]


def test_cot_gui_file_va_lam_moi_danh_sach_sau_khi_gui(app):
    def lam(pg):
        pg.set_input_files("#tep-chon", files=[{"name": "gui.txt", "mimeType": "text/plain", "buffer": b"xin chao"}])
        pg.wait_for_timeout(1500)
        return pg.inner_text("#tep-ds"), pg.inner_text("#tep-ds-ve")
    (len_, ve), nk = _chay(app, lam)
    assert "gui.txt" in len_ and "Đã gửi vào ổ Console" in len_ and "gui.txt" not in ve
    assert nk["len"] == ["gui.txt"] and nk["get"].count("/") >= 2


def test_truyen_file_tat_thi_khong_co_hai_cot(app):
    kq, nk = _chay(app, lambda pg: (pg.inner_text("#tep-khung"), pg.locator("#tep-cot-ve").count()), tep="cai", co_o=False)
    assert "Truyền file đang tắt" in kq[0] and kq[1] == 0 and not nk["get"]


def test_guacd_khong_tra_loi_mot_lan_thi_bao_va_vao_lai_van_duoc(app):
    def lam(pg):
        pg.evaluate("window.CS_TEP_CHO_LIET_KE = 800")
        _muc(pg, "Thu muc").locator("button").click()
        pg.wait_for_timeout(1500)
        bao = pg.inner_text("#tep-o-tt")
        pg.click("#tep-lai")
        pg.wait_for_timeout(900)
        return bao, pg.inner_text("#tep-o"), pg.is_visible("#tep-o-tt")
    (bao, sau, con_bao), _ = _chay(app, lam, lo=["\\Thu muc"])
    assert "Không đọc được thư mục" in bao
    assert "ben-trong.bin" in sau and not con_bao


def _trong_bang(pg):
    return pg.evaluate("!!(document.activeElement && document.activeElement.closest('#tep-khung')) && window.CSRdpTep.giuPhim()")


def test_ban_phim_o_cot_lay_file_khong_roi_ra_man_remote(app):
    """Danh sach bi ve lai thi focus phai o lai trong bang: roi ra body la phim go tiep bi gui sang may remote."""
    def lam(pg):
        ra = []
        _muc(pg, "Thu muc").locator("button").focus()
        pg.keyboard.press("Enter")
        pg.wait_for_timeout(700)
        ra.append((_trong_bang(pg), pg.evaluate("document.activeElement.getAttribute('aria-label')")))
        pg.locator("#tep-len-tren").focus()
        pg.keyboard.press("Enter")
        pg.wait_for_timeout(700)
        ra.append((_trong_bang(pg), pg.evaluate("document.activeElement.getAttribute('aria-label')")))
        # tu doc lai (sau khi gui file xong): van dung dung muc cu
        _muc(pg, "bao cao.txt").locator("button").focus()
        pg.set_input_files("#tep-chon", files=[{"name": "moi.txt", "mimeType": "text/plain", "buffer": b"x"}])
        pg.wait_for_timeout(1500)
        ra.append((_trong_bang(pg), pg.evaluate("document.activeElement.getAttribute('aria-label')")))
        return ra
    (mo, len_, tu_doc), _ = _chay(app, lam, ai="sa.phim")
    assert mo == (True, "Lấy file ben-trong.bin")
    assert len_[0] is True and len_[1]
    assert tu_doc == (True, "Lấy file bao cao.txt")


@pytest.mark.parametrize("rong,cao", [(360, 740), (740, 360)])
def test_dien_thoai_mo_bang_la_thay_nut_gui(app, rong, cao):
    def lam(pg):
        return pg.evaluate("""(() => { const k = document.getElementById('tep-khung').getBoundingClientRect(), n = document.getElementById('tep-them').getBoundingClientRect(),
            v = document.querySelector('.tep-cot2').getBoundingClientRect();
            const o = document.elementFromPoint(n.x + n.width / 2, n.y + n.height / 2);
            return {mo: document.getElementById('tep-hd').open, thay: !!o && o.id === 'tep-them' && n.bottom <= k.bottom + 1, vung: v.height}; })()""")
    kq, _ = _chay(app, lam, rong=rong, cao=cao, ai="sa.dt%d" % rong)
    assert kq["mo"] is False and kq["thay"] is True and kq["vung"] >= 60, kq


def test_ngat_phien_khong_bao_nham_va_lay_file_im_lang_thi_bao(app):
    def lam(pg):
        pg.evaluate("window.CS_TEP_CHO_LIET_KE = 600")
        _muc(pg, "bao cao.txt").locator("button").click()      # guacd "quen" tra loi
        pg.wait_for_timeout(1200)
        bao = pg.inner_text("#tep-o-tt")
        pg.locator("#tep-lai").click()
        pg.wait_for_timeout(300)
        return bao
    bao, _ = _chay(app, lam, ai="sa.im", lo=("\\bao cao.txt",))
    assert "Không lấy được" in bao and "bao cao.txt" in bao
