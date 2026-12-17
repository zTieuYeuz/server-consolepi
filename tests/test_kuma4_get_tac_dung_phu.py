"""kuma-4: GET co tac dung phu khong duoc goi tu the img/css/iframe cua trang cung nguon (vd status page Kuma)."""
import os
import sys

import pytest
from flask import Flask

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from consolesystem.web import header_bao_mat as HB  # noqa: E402

DUONG = ["/logout", "/settings/sao-luu?che_do=toanbo", "/uem/may/m1/duyet-file/tai?p=C:%5Cx", "/rustdesk/vnc/tai/64", "/phien/api/csv/xuat", "/deployos/wizard/bat-dau", "/uem/agent/cai/abc.ps1"]
NAV = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}


@pytest.fixture
def c():
    app = Flask(__name__)
    HB.dang_ky(app)
    app.add_url_rule("/<path:p>", "tat_ca", lambda p: "ok")
    return app.test_client()


@pytest.mark.parametrize("d", DUONG)
def test_chan_tu_the_nhung_va_trang_giam_sat(c, d):
    for dest in ("image", "style", "font", "script", "iframe", "empty", "embed"):
        assert c.get(d, headers={"Sec-Fetch-Dest": dest, **NAV}).status_code == 403, dest          # https: trinh duyet gui Sec-Fetch
    for ref in ("http://pi.lan/giam-sat/app/status/x", "https://pi.lan/giam-sat/app/"):
        assert c.get(d, headers={"Referer": ref, **NAV}).status_code == 403, ref                  # http (khong co Sec-Fetch): dua vao Referer
    if "agent" not in d:
        assert c.get(d, headers={"Accept": "image/avif,image/webp,*/*;q=0.8"}).status_code == 403    # http + no-referrer: the img khong xin text/html


@pytest.mark.parametrize("d", DUONG)
def test_dieu_huong_that_van_chay(c, d):
    assert c.get(d, headers={"Sec-Fetch-Dest": "document", "Sec-Fetch-User": "?1", "Sec-Fetch-Site": "same-origin", **NAV}).status_code == 200
    assert c.get(d, headers={"Referer": "http://pi.lan/settings", **NAV}).status_code == 200
    assert c.get(d, headers=NAV).status_code == 200                                                # http LAN, go thang dia chi: khong co Sec-Fetch/Referer


SAFARI = {"Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Site": "same-origin", **NAV}      # Safari/iOS: co Dest/Mode/Site, KHONG co Sec-Fetch-User


@pytest.mark.parametrize("d", DUONG)
def test_safari_khong_co_sec_fetch_user_van_chay(c, d):
    assert c.get(d, headers=SAFARI).status_code == 200
    assert c.get(d, headers={**SAFARI, "Sec-Fetch-Site": "none"}).status_code == 200        # go dia chi / tai ve
    assert c.get(d, headers={**SAFARI, "Referer": "https://pi.lan/giam-sat/app/x"}).status_code == 403      # van chan qua Referer tu Kuma


def test_agent_powershell_khong_co_accept_van_chay(c):
    assert c.get("/uem/agent/cai/abc.ps1").status_code == 200          # Invoke-WebRequest khong gui Accept/Sec-Fetch
    assert c.get("/giam-sat/app/api/push/x", headers={"Sec-Fetch-Dest": "image"}).status_code == 200      # chi cac duong co tac dung phu bi chan
    assert c.post("/logout", headers={"Sec-Fetch-Dest": "image"}).status_code in (200, 405)


def test_khong_co_download_hay_fetch_toi_duong_bi_chot():
    """<a download> (Chromium gui Sec-Fetch-Dest=empty) va fetch/XHR bi chot chan: khong duoc dung cho cac duong nay (server da gui Content-Disposition)."""
    import re
    goc = os.path.join(os.path.dirname(__file__), "..", "src")
    cho = []
    for dp, _, fs in os.walk(goc):
        if "novnc" in dp:
            continue
        for f in fs:
            if not f.endswith((".html", ".js", ".py")) or f == "header_bao_mat.py":
                continue
            for i, dong in enumerate(open(os.path.join(dp, f), encoding="utf-8", errors="ignore"), 1):
                if re.search(r"<a\b[^>]*\bdownload\b[^>]*>", dong) and HB._GET_PHU.search(re.sub(r"^.*?href=\"([^\"?]*).*$", r"\1", dong)):
                    cho.append((f, i, "download"))
                if re.search(r"(fetch|open|XMLHttpRequest|\.src\s*=)[^;\n]*/(logout|settings/sao-luu|phien/api/csv/xuat|rustdesk/vnc/tai|deployos/wizard/bat-dau)\b", dong):
                    cho.append((f, i, "fetch/open"))
    assert not cho, cho
