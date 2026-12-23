"""2.2.1 muc 3: trang Tong quan dich vu chia 4 tab (?tab=), moi tab chi hien dich vu cua no."""
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from consolesystem.core import frigate as FG  # noqa: E402
from consolesystem.core import wazuh as WZ  # noqa: E402
from test_v2011_rdp_phien import ENV, app, kho  # noqa: E402,F401
from test_v2100_wazuh_chuyen_phien import _dn, phien  # noqa: E402,F401

H = "192.168.1.5"
# dau hieu rieng cua tung tab (tieu de the)
DAU = {"uptime-kuma": "Uptime Kuma · chỉ Super Admin", "wazuh": "Wazuh (an ninh, SIEM) · chỉ Super Admin", "camera": "Camera (Frigate) · chỉ Super Admin", "zabbix": "Zabbix · chỉ Super Admin"}


def _xem(c, q=""):
    return c.get("/he-thong-dich-vu" + q, headers={"Host": H}, environ_overrides=ENV).get_data(as_text=True)


@pytest.fixture
def sa(app, kho, phien):
    return _dn(app, "sa.tab", [], H, super_admin=True)[0]


@pytest.mark.parametrize("q,tab", [("", "uptime-kuma"), ("?tab=uptime-kuma", "uptime-kuma"), ("?tab=wazuh", "wazuh"), ("?tab=camera", "camera"), ("?tab=zabbix", "zabbix"),
                                   ("?tab=la", "uptime-kuma"), ("?tab=", "uptime-kuma"), ("?tab=wazuh&tab=camera", "wazuh"), ("?tab=%3Cscript%3E", "uptime-kuma")])
def test_chi_hien_tab_duoc_chon_gia_tri_la_ve_tab_dau(sa, q, tab):
    t = _xem(sa, q)
    for ma, dau in DAU.items():
        assert (dau in t) == (ma == tab), (q, ma)
    assert t.count('aria-current="page"') == 1 and re.search(r'class="dep-tab on" aria-current="page">%s' % {"uptime-kuma": "Uptime Kuma", "wazuh": "Wazuh", "camera": "Camera", "zabbix": "Zabbix"}[tab], t)


def test_moi_tab_co_chu_bat_tat_khong_chi_dua_vao_mau(sa):
    t = _xem(sa)
    assert len(re.findall(r'<a href="/he-thong-dich-vu\?tab=[a-z-]+" class="dep-tab[^>]*>[^<]+ <small[^>]*>· (Bật|Tắt|Lỗi|Đang cài)</small></a>', t)) == 4


def test_syslog_va_khoi_phu_nam_trong_tab_wazuh(sa, monkeypatch):
    monkeypatch.setattr(WZ, "dang_bat", lambda: True)
    assert "Truy cập Wazuh qua Cloudflare" in _xem(sa, "?tab=wazuh") and "Truy cập Wazuh qua Cloudflare" not in _xem(sa, "?tab=camera")


def test_bam_nut_xong_van_o_tab_do_va_co_thong_bao(sa, monkeypatch):
    monkeypatch.setattr(FG, "tat", lambda: (True, "Đã tắt Camera thử."))
    sa.get("/tai-khoan", headers={"Host": H}, environ_overrides=ENV)
    with sa.session_transaction(base_url="http://" + H) as s:
        tok = s["csrf"]
    r = sa.post("/he-thong-dich-vu/camera/tat", data={"csrf": tok}, headers={"Host": H}, environ_overrides=ENV)
    t = r.get_data(as_text=True)
    assert "Đã tắt Camera thử." in t and DAU["camera"] in t and DAU["wazuh"] not in t and 'class="dep-tab on" aria-current="page">Camera' in t


def test_dich_vu_loi_hien_dau_loi_tren_tab_cua_no(sa, monkeypatch):
    monkeypatch.setattr(WZ, "doc_tien_do", lambda: {"buoc": "Tải ảnh", "pct": 10, "xong": True, "ok": False, "tb": "mạng lỗi"})
    t = _xem(sa)                                                         # dang o tab Kuma, van thay Wazuh loi
    assert re.search(r'tab=wazuh" class="dep-tab">Wazuh <small[^>]*>· Lỗi</small>', t)
    assert "mạng lỗi" in _xem(sa, "?tab=wazuh") and "mạng lỗi" not in t


def test_meta_refresh_giu_tab(sa, monkeypatch):
    monkeypatch.setattr(FG, "doc_tien_do", lambda: {"buoc": "x", "pct": 5, "xong": False, "ok": True, "tb": ""})
    assert 'content="5;url=/he-thong-dich-vu?tab=camera"' in _xem(sa, "?tab=camera")
