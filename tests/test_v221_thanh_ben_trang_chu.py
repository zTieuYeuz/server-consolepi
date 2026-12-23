"""2.2.1 muc 4: vao trang chu (/) thanh ben thu gon, khong nhay. Hanh vi that da kiem bang Chromium (anh + log trong bao cao); day giu cac moc ma nguon."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from consolesystem.web import layout as L  # noqa: E402
from test_v2011_rdp_phien import ENV, app, kho  # noqa: E402,F401
from test_v2100_wazuh_chuyen_phien import _dn  # noqa: E402

H = "192.168.1.5"


def test_script_gon_nam_ngay_sau_body_truoc_thanh_ben_va_bo_qua_che_do_cam_ung(app, kho):
    c, _ = _dn(app, "sa.gon", [], H, super_admin=True)
    for duong in ("/", "/he-thong-dich-vu"):
        t = c.get(duong, headers={"Host": H}, environ_overrides=ENV).get_data(as_text=True)
        i = t.index("location.pathname==='/'&&!document.body.classList.contains('cd-cu')")
        assert t.rindex("<body", 0, i) < i < t.index('<div class="wrap">'), duong          # chay truoc khi ve thanh ben: khong nhay
        assert "trangChuGon()" in t and "csDatThanhBen" in t


def test_chuyen_trang_fetch_dat_lai_thanh_ben():
    assert "window.csDatThanhBen" in L._NAV_JS
