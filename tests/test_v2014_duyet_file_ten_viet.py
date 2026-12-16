"""2.0.14: "Duyet file" (tab may tram): ten file tieng Viet, khoang trang, dau ’ va ' o danh sach, lien ket tai ve va TEN FILE TAI VE (Content-Disposition co filename*=UTF-8'')."""
import json
import os
import runpy
import sys
import tempfile
import threading
import urllib.parse as up

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))

from consolesystem.core import chongdoan as CD  # noqa: E402
from consolesystem.core import nguoidung as ND  # noqa: E402

ENV = {"REMOTE_ADDR": "192.168.1.50"}
TEN = ["Báo cáo tháng 5.docx", "Hợp đồng ’mới’ của An.pdf", "d'an quý 1.xlsx", "Đường Nguyễn Huệ – bản 2 (final).txt", "tệp  hai  dấu cách.txt",
       "Bảo-vệ_ĐƠN#1&2.pdf"]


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


class MayGia:
    loai = "agent"

    def __init__(self):
        self.ps = []

    def execute_ps(self, script):
        if "ConvertTo-Json" in script:                 # danh sach thu muc: dung dinh dang agent that (UTF-8 -> JSON)
            return json.dumps([{"Name": t, "Length": 123, "Dir": False, "Time": "2026-12-01T10:00:00"} for t in TEN], ensure_ascii=False), _L(), False
        return "100", _L(), False                      # Get-Item .Length

    def fetch(self, src, dest, timeout=0):
        open(dest, "wb").write(("noi dung " + src).encode())


class _L:
    error = []


@pytest.fixture
def uem(app, tmp_path, monkeypatch):
    monkeypatch.setattr(ND, "FILE", str(tmp_path / "data" / "nguoi-dung.json"))
    monkeypatch.setattr(ND, "FILE_KHOA", str(tmp_path / "secrets" / "nguoi-dung.key"))
    ND._CACHE.update(khoa=None, doc=None)
    CD.xoa_het()
    from consolesystem.features.uem import uem_trang_b as B
    from consolesystem.web import auth
    monkeypatch.setattr(auth, "_linux_quan_tri", lambda ten: False)
    monkeypatch.setattr(B, "may_theo_id", lambda mid: {"id": mid, "ip": "10.0.0.9"})
    monkeypatch.setattr(B, "_ket_noi_may", lambda m, bat_buoc_winrm=False: (MayGia(), ""))
    monkeypatch.setattr(B.UK, "co_the_ket_noi", lambda m: True)
    monkeypatch.setattr(B.T, "khung_may", lambda m, tab, body: body)
    monkeypatch.setattr(B.UD, "ghi_tac_vu", lambda *a, **k: None)
    ND.tao_user("sa.root", "local", "mat-khau-thu-nghiem", mfa_bat_buoc=False, nhom_vai_tro=[], super_admin=True)
    c = app.test_client()
    assert c.post("/login", data={"username": "sa.root", "password": "mat-khau-thu-nghiem"}, environ_overrides=ENV).status_code == 302
    yield c
    CD.xoa_het()


def test_danh_sach_hien_dung_ten_viet(uem):
    r = uem.get("/uem/may/m1/duyet-file?p=" + up.quote("C:\\Tài liệu"), environ_overrides=ENV)
    assert r.status_code == 200 and "utf-8" in r.headers["Content-Type"].lower()
    html = r.get_data(as_text=True)
    import html as H
    for t in TEN:
        assert H.escape(t) in html or H.escape(t, quote=False) in html, t


@pytest.mark.parametrize("ten", TEN)
def test_tai_ve_ten_file_dung(uem, ten):
    duong = "C:\\Tài liệu\\" + ten
    r = uem.get("/uem/may/m1/duyet-file/tai?p=" + up.quote(duong), environ_overrides=ENV)
    assert r.status_code == 200, r.get_data(as_text=True)[:200]
    cd = r.headers["Content-Disposition"]
    assert cd.startswith("attachment;")
    # ten that nam o filename*=UTF-8'' (RFC 5987), giai ma lai ra dung ten goc
    gan = cd.split("filename*=UTF-8''", 1)
    assert len(gan) == 2, cd
    assert up.unquote(gan[1]) == ten
    assert r.get_data() == ("noi dung " + duong).encode()


def test_lien_ket_tai_ve_trong_danh_sach_di_den_dung_file(uem):
    html = uem.get("/uem/may/m1/duyet-file?p=" + up.quote("C:\\Tài liệu"), environ_overrides=ENV).get_data(as_text=True)
    import html as H
    import re
    ds = [H.unescape(m) for m in re.findall(r'href="[^"]*/duyet-file/tai\?p=([^"]+)"', html)]
    assert len(ds) == len(TEN)
    for h, t in zip(ds, sorted(TEN, key=str.lower)):
        assert up.unquote(h) == "C:\\Tài liệu\\" + t
