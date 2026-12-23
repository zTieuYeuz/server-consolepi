"""2.2.1 muc 1: Wazuh/Camera/Zabbix vao bang http -> chuyen sang https (khung https tu trang http la khac site, cookie khong toi nginx). Camera/Zabbix: xem test_v213_camera, test_v214_zabbix."""
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))

from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.web import auth as AUTH  # noqa: E402
from test_v2011_rdp_phien import ENV, MK, app, kho  # noqa: E402,F401
from test_v2100_wazuh_chuyen_phien import ENV_S, _dn_mfa, _quyen, phien  # noqa: E402,F401

H = "192.168.1.5"


def _vao(c, env=ENV, **h):
    return c.get("/wazuh-vao", headers={"Host": H, **h}, environ_overrides=env)


def test_http_chuyen_https_cung_host_khong_cong(app, kho, phien):
    c, _ = _dn_mfa(app, "nv.h1", [_quyen()], H)
    r = _vao(c)
    assert r.status_code == 302 and r.headers["Location"] == "https://192.168.1.5/wazuh-vao"


@pytest.mark.parametrize("host,ra", [("192.168.1.5:8080", "192.168.1.5"), ("[fe80::1]:80", "[fe80::1]"), ("console.lan", "console.lan"),
                                     ("a b", "localhost"), ("a_b", "localhost"), ("", "localhost")])
def test_host_dung_cach_kiem_cua_url_khung_host_la_ve_localhost(app, host, ra):
    from consolesystem.core import wazuh as WZ
    from consolesystem.features.settings import wazuh_trang as WT
    assert WZ.host_khung(host) == ra
    with app.test_request_context("/camera", headers={"Host": host} if host else {}):
        r = WT.chuyen_https()
        assert r.status_code == 302 and r.headers["Location"] == "https://%s/camera" % ra


def test_host_co_ky_tu_la_chi_ra_ten_host_sach(app):
    from consolesystem.core import wazuh as WZ
    for x in ("evil.com/@x", "u:p@evil.com", "x\r\nSet-Cookie: a=b", "a.com#b", "a.com?b=c"):
        assert re.fullmatch(r"[A-Za-z0-9.:\[\]-]+", WZ.host_khung(x)), x


def test_https_dung_khung_khong_chuyen(app, kho, phien):
    c, _ = _dn_mfa(app, "nv.h3", [_quyen()], H, https=True)
    r = _vao(c, ENV_S)
    assert r.status_code == 200 and 'src="https://192.168.1.5:8446/' in r.get_data(as_text=True)


def test_cloudflare_khong_chuyen_de_khong_lap_vo_han(app, kho, phien):
    c, _ = _dn_mfa(app, "nv.h4", [_quyen()], H)
    for k in ("Cf-Ray", "Cf-Connecting-Ip"):
        assert _vao(c, **{k: "1"}).headers.get("Location") != "https://192.168.1.5/wazuh-vao"


def test_menu_fetch_nhan_409_khong_phai_302(app, kho, phien):
    c, _ = _dn_mfa(app, "nv.h5", [_quyen()], H)
    assert _vao(c, **{"X-CS-Nav": "1"}).status_code == 409


def test_khong_quyen_van_bao_nhu_cu_khong_chuyen(app, kho, phien):
    c, _ = _dn_mfa(app, "nv.h6", [], H)
    r = _vao(c)
    assert r.status_code != 302 or "https://" not in r.headers["Location"]


def test_chua_dang_nhap_giu_dich_vu_cho_buoc_dang_nhap(app, kho, phien):
    c = app.test_client()
    r = c.get("/wazuh-vao", headers={"Host": H}, environ_overrides=ENV_S)
    assert r.status_code == 302 and r.headers["Location"].endswith("/login?vao=/wazuh-vao")
    assert c.get("/camera", headers={"Host": H}, environ_overrides=ENV_S).headers["Location"].endswith("/login?vao=/camera")
    assert c.get("/tai-khoan", headers={"Host": H}, environ_overrides=ENV_S).headers["Location"].endswith("/login")          # trang khac: khong gan dich
    t = c.get("/login?vao=/zabbix", headers={"Host": H}, environ_overrides=ENV_S).get_data(as_text=True)
    assert AUTH.THONG_BAO_HTTPS in t
    assert AUTH.THONG_BAO_HTTPS not in c.get("/login?vao=http://evil.com", headers={"Host": H}, environ_overrides=ENV_S).get_data(as_text=True)


@pytest.mark.parametrize("vao,ra", [("/wazuh-vao", "/wazuh-vao"), ("/camera", "/camera"), ("/zabbix", "/zabbix"), ("http://evil.com/", "/"), ("//evil.com", "/"), ("/he-thong-dich-vu", "/"), ("", "/")])
def test_dang_nhap_xong_ve_dung_dich_trong_danh_sach(app, kho, vao, ra):
    ND.tao_user("nv.dn", "local", MK, mfa_bat_buoc=False)
    r = app.test_client().post("/login?vao=" + vao, data={"username": "nv.dn", "password": MK}, headers={"Host": H}, environ_overrides=ENV_S)
    assert r.status_code == 302 and r.headers["Location"].endswith(ra) and "evil" not in r.headers["Location"]


def test_dang_nhap_co_mfa_xong_ve_dich_va_dich_la_bi_bo(app, kho, monkeypatch):
    uid = ND.tao_user("nv.mf", "local", MK, mfa_bat_buoc=False)
    ND._sua(lambda d: d["nguoi_dung"][uid]["mfa"].update(da_cai=True, bi_mat="x"))
    monkeypatch.setattr(ND, "kiem_ma_mfa", lambda *a, **k: True)
    for vao, ra in (("/zabbix", "/zabbix"), ("http://evil.com", "/")):
        c = app.test_client()
        r = c.post("/login?vao=" + vao, data={"username": "nv.mf", "password": MK}, headers={"Host": H}, environ_overrides=ENV_S)
        assert r.headers["Location"].endswith("/login/mfa")
        r = c.post("/login/mfa", data={"ma": "123456"}, headers={"Host": H}, environ_overrides=ENV_S)
        assert r.status_code == 302 and r.headers["Location"].endswith(ra) and "evil" not in r.headers["Location"]


def test_buoc_cai_mfa_lan_dau_van_di_qua_cai_mfa(app, kho):
    ND.tao_user("nv.cm", "local", MK, mfa_bat_buoc=True)
    r = app.test_client().post("/login?vao=/camera", data={"username": "nv.cm", "password": MK}, headers={"Host": H}, environ_overrides=ENV_S)
    assert r.headers["Location"].endswith("/tai-khoan/cai-mfa")
