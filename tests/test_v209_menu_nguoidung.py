"""2.0.9: muc menu "Nguoi dung" (/nguoi-dung) CHI hien cho Quan tri. Van hanh / Chi xem / man hinh cuc bo Pi (khong dang nhap) khong thay (se gap 403)."""
import os
import runpy
import sys
import tempfile
import threading

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))

MUC = 'href="/nguoi-dung"'


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("CONSOLE_PI_LOG", tempfile.mkdtemp(prefix="cs-test-log-"))
    cu = os.getcwd()
    os.chdir(os.path.join(GOC, "src"))
    goc = threading.Thread.start
    threading.Thread.start = lambda self: None
    try:
        return runpy.run_path(os.path.join(GOC, "src", "app.py"), run_name="dev")["app"]
    finally:
        threading.Thread.start = goc
        os.chdir(cu)


@pytest.fixture
def vai_tro(monkeypatch, tmp_path):
    from consolesystem.core import rbac
    from consolesystem.web import auth
    monkeypatch.setattr(rbac, "FILE", str(tmp_path / "rbac.json"))
    from flask import session

    def _qt(user=None):
        return (user if user is not None else session.get("user")) == "root"
    monkeypatch.setattr(auth, "la_quan_tri", _qt)
    rbac.dat_vai_tro("vh", "van_hanh")
    rbac.dat_vai_tro("cx", "chi_xem")


def _trang(app, user):
    from ui import layout as L
    with app.test_request_context("/"):
        if user:
            from flask import session
            session["user"] = user
        return L.render_page("<p>x</p>", active="/")


def test_quan_tri_thay_muc_nguoi_dung_o_nhom_cai_dat(app, vai_tro):
    h = _trang(app, "root")
    assert h.count(MUC) >= 2                       # thanh ben + menu o to (che do cam ung); them o tim nhanh
    assert "Người dùng" in h
    assert '"/nguoi-dung"' in h                    # o tim nhanh
    assert h.index("/cap-nhat") < h.index(MUC)     # nam ngay sau Cap nhat


@pytest.mark.parametrize("user", ["vh", "cx", None])
def test_khong_phai_quan_tri_khong_thay(app, vai_tro, user):
    h = _trang(app, user)                          # None = man hinh cuc bo Pi, khong dang nhap (Van hanh)
    assert MUC not in h and "/nguoi-dung" not in h


def test_trang_that_qua_http(app, vai_tro):
    env = {"REMOTE_ADDR": "192.168.1.50"}
    for user, co in (("root", True), ("vh", False), ("cx", False)):
        c = app.test_client()
        with c.session_transaction() as s:
            s["user"] = user
        r = c.get("/", environ_overrides=env)
        assert r.status_code == 200
        assert (MUC in r.get_data(as_text=True)) is co, user


def test_icon_va_nav_goc_khong_bi_doi(app):
    from ui import layout as L
    assert L.ICON_MUC["/nguoi-dung"] in L._SVG
    assert any(c[0] == "/nguoi-dung" for m in L.NAV_ITEMS if m[0] == "nhom" for c in m[3])
    loc = L._nav_cho(False)
    assert all(c[0] != "/nguoi-dung" for m in loc if m[0] == "nhom" for c in m[3])
    assert len(L._nav_cho(True)) == len(L.NAV_ITEMS)
