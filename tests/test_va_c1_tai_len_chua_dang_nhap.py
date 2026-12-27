"""C1 (2.2.2): chua dang nhap / thieu quyen KHONG duoc ghi gi ra dia qua cac duong tai len (multipart THAT qua app that, thu muc deploy tam).
Truoc va: RequestTaiLenThang mo <ten>.part ngay khi phan tich than yeu cau (do after_request doc request.form), con tep tam mac dinh cua Werkzeug cung ra /tmp."""
import io
import os
import tempfile

import pytest

import test_v2010_cong_quyen as T

ENV, MK = T.ENV, T.MK
ND = T.ND
app = T.app                      # fixture module: chay app.py that
kho = T.kho
LON = 2 * 1024 * 1024            # > 500 KB: vuot nguong SpooledTemporaryFile -> tep tam that tren dia
DUOI = {"os": ".wim", "drivers": ".inf", "ungdung": ".zip"}
DUONG = [("/deployos/os/x1/len", ".wim"), ("/deployos/os/x1/len-iso", ".iso"), ("/deployos/drivers/x1/len", ".inf"), ("/deployos/ungdung/x1/len", ".zip"),
         ("/deployos/font/x1/len", ".ttf"), ("/deployos/console/file/len", ".txt"), ("/deployos/console/apps/len", ".zip"),
         ("/deployos/console/scripts/len", ".ps1"), ("/storage/len", ".bin")]


@pytest.fixture
def cach(tmp_path, monkeypatch):
    tmp_path = tmp_path / "vung"          # rieng, khong lan voi du lieu nguoi dung cua fixture kho
    tmp_path.mkdir()
    from consolesystem.features.deploy_os import dos_chung as DC
    for ten in ("DEPLOY_DIR", "BOOT_DIR", "APPS_DIR", "SCRIPTS_DIR", "KICHBAN_DIR", "OS_DIR", "DRIVERS_DIR", "UNGDUNG_DIR", "FONTS_DIR"):
        monkeypatch.setattr(DC, ten, str(tmp_path / "deploy" / ten))
    from consolesystem.features.deploy_os import dosui_chung as DU
    monkeypatch.setattr(DU, "_con_trong_gb", lambda: 100)
    tam = tmp_path / "tmp"
    tam.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tam))
    from consolesystem.features.files import storage as S
    monkeypatch.setattr(S, "LOCAL_DIR", str(tmp_path / "storage"))
    monkeypatch.setattr(S, "_usb_dir", lambda: None)
    return tmp_path


def _tat_ca_tep(goc):
    return sorted(os.path.join(d, f) for d, _, fs in os.walk(goc) for f in fs)


def _gui(c, url, duoi, noi_dung, csrf=None):
    h = {"X-CSRF-Token": csrf} if csrf else {}
    return c.post(url, data={"file": (io.BytesIO(noi_dung), "thu" + duoi), "ten": "x"}, content_type="multipart/form-data", headers=h, environ_overrides=ENV)


@pytest.mark.parametrize("url,duoi", DUONG)
def test_chua_dang_nhap_khong_ghi_gi(app, cach, url, duoi):
    r = _gui(app.test_client(), url, duoi, os.urandom(LON))
    assert r.status_code in (302, 401, 403), r.status_code
    assert _tat_ca_tep(cach) == [], _tat_ca_tep(cach)


@pytest.mark.parametrize("url,duoi", DUONG)
def test_thieu_quyen_khong_ghi_gi(app, cach, url, duoi):
    T.tao("xem.a", [T.cx()])
    c = T.phien_cua(app, "xem.a")
    r = _gui(c, url, duoi, os.urandom(LON), csrf=T.lay_csrf(c))
    assert r.status_code in (302, 403), r.status_code
    assert _tat_ca_tep(cach) == [], _tat_ca_tep(cach)


def test_du_quyen_ghi_dung_noi_dung(app, cach, monkeypatch):
    c, tok = T.super_client(app, monkeypatch)
    nd = os.urandom(LON)
    for url, duoi in (("/deployos/os/x1/len", ".wim"), ("/deployos/drivers/x1/len", ".inf"), ("/storage/len", ".bin")):
        r = _gui(c, url, duoi, nd, csrf=tok)
        assert r.status_code in (200, 302), (url, r.status_code)
    co = [p for p in _tat_ca_tep(cach / "deploy") + _tat_ca_tep(cach / "storage") if open(p, "rb").read() == nd]
    assert len(co) == 3, co


def test_nhat_ky_thao_tac_van_ghi_cho_thao_tac_hop_le(app, cach, monkeypatch):
    from consolesystem.core import errlog
    c, tok = T.super_client(app, monkeypatch)
    ghi = []
    monkeypatch.setattr(errlog, "ghi_thao_tac", lambda hd, ct="", **kw: ghi.append(hd))
    c.post("/deployos/kichban/xoa", data={"ten": "abc"}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV)
    assert "POST /deployos/kichban/xoa" in ghi, ghi
    ghi.clear()
    T.mo(app).post("/deployos/kichban/xoa", data={"ten": "abc"}, environ_overrides=ENV)
    assert ghi == []


def test_man_hinh_tai_cho_van_tai_len_duoc(app, cach):
    nd = os.urandom(LON)
    r = app.test_client().post("/deployos/os/x1/len", data={"file": (io.BytesIO(nd), "thu.wim")}, content_type="multipart/form-data",
                               headers={"X-ConsolePi-Local": "1"}, environ_overrides={"REMOTE_ADDR": "127.0.0.1"})
    assert r.status_code in (200, 302), r.status_code
    assert [p for p in _tat_ca_tep(cach) if open(p, "rb").read() == nd]
