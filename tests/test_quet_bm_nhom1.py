"""Quet bao mat F8 (RustDesk Content-Length am), F12 (ESC trong lenh dan vao tmux), F13 (dau nhay thong minh trong PowerShell)."""
import io
import os
import sys

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))


def test_rustdesk_tu_choi_content_length_am():
    from consolesystem.integrations import rustdesk_giam_sat as R
    h = R._XuLy.__new__(R._XuLy)
    h.headers = {"Content-Length": "-1"}
    h.rfile = io.BytesIO(b"{}")
    h.path = "/api/heartbeat"
    h.client_address = ("10.0.0.9", 1)
    ma = []
    h._tra = lambda m, *a, **k: ma.append(m)
    h.do_POST()
    assert ma == [400]
    assert h.rfile.tell() == 0          # khong doc than yeu cau


def test_rustdesk_co_timeout_socket():
    from consolesystem.integrations import rustdesk_giam_sat as R
    assert R._XuLy.timeout and R._XuLy.timeout <= 60


def test_tmux_bo_esc_khoi_van_ban_dan(monkeypatch):
    from consolesystem.features.terminal import commands as C
    thay = {}

    class R:
        returncode = 0

    def gia(cmd, **k):
        if cmd[1] == "load-buffer":
            thay["nd"] = open(cmd[-1], encoding="utf-8").read()
        return R()
    monkeypatch.setattr(C.subprocess, "run", gia)
    ok, _ = C.send_to_tmux("s", "show version\x1b[201~\nrm -rf /\x1b[200~")
    assert ok and "\x1b" not in thay["nd"]
    assert "show version" in thay["nd"] and "rm -rf /" in thay["nd"]
    assert "\n" in thay["nd"]        # xuong dong van giu


def test_ps_chuoi_nhan_doi_dau_nhay_thong_minh():
    from consolesystem.features.uem import uem_rustdesk as U
    for q in "‘’‚‛":
        s = U._ps_chuoi("x" + q + ";calc;" + q)
        assert s == "'x" + q + q + ";calc;" + q + q + "'"
    assert U._ps_chuoi("a'b") == "'a''b'"


def test_rustdesk_tu_choi_content_length_khong_phai_so():
    from consolesystem.integrations import rustdesk_giam_sat as R
    h = R._XuLy.__new__(R._XuLy)
    h.headers, h.rfile, h.path, h.client_address = {"Content-Length": "abc"}, io.BytesIO(b"{}"), "/api/heartbeat", ("10.0.0.9", 1)
    ma = []
    h._tra = lambda m, *a, **k: ma.append(m)
    h.do_POST()
    assert ma == [400]
