"""Va bao mat C1/T8: mot ham quote PowerShell chung, nhan doi ca nhay cong U+2018..U+201B."""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")), "src"))

CONG = "\u2018\u2019\u201a\u201b"


def _bo(s):
    return s


def _khong_thoat(s):
    """Trong chuoi PS nhay don, moi dau nhay (thuong/cong) phai di theo cap."""
    thân = s[1:-1]
    return re.sub("(['" + CONG + "])\\1", "", thân) == re.sub("['" + CONG + "]", "", thân)


def test_ps_chuoi_chung():
    from consolesystem.core.chuoi_ps import ps_chuoi
    for q in "'" + CONG:
        s = ps_chuoi("a" + q + ";calc;" + q)
        assert s[0] == s[-1] == "'" and s.count(q) >= 4 or q == "'"
        assert re.sub("(['" + CONG + "])\\1", "", s[1:-1]) == "a;calc;"
    # ca hop le: dau cach, tieng Viet, nhay thuong
    assert ps_chuoi("C:\\Tai lieu\\Báo cáo.txt") == "'C:\\Tai lieu\\Báo cáo.txt'"
    assert ps_chuoi("it's") == "'it''s'"


def test_moi_cho_dung_ham_chung():
    from consolesystem.integrations import tk_dongco as DC
    from consolesystem.features.uem import uem_sualoi as SL
    from consolesystem.features.deploy_os import un_kiemtra as KT
    for f in (DC._q, SL._q, KT._ps_chuoi):
        assert f("a\u2019b") == "'a\u2019\u2019b'"
        assert f("a'b") == "'a''b'"
        assert f("Tên file có dấu cách.txt") == "'Tên file có dấu cách.txt'"


def test_un_offline_tai_khoan_nhay_cong():
    from consolesystem.features.deploy_os import un_offline as O
    d = {"ul_ten": "ab\u2019;calc;\u2019", "ul_mk": "p\u2018w", "ul_quyen": "Users"}
    lenh = O.sinh_ps_tao_user(d)  # T4: ten + mat khau nam o tao-user.ps1, khong con o dong lenh
    assert "ab\u2019\u2019;calc;\u2019\u2019" in lenh and "p\u2018\u2018w" in lenh
    # ca hop le
    ok = O.sinh_ps_tao_user({"ul_ten": "nguoi dung", "ul_mk": "Mk-1 2", "ul_quyen": "Users"})
    assert "$ten = 'nguoi dung'" in ok and "'Mk-1 2'" in ok


# ---- C2: dau ';' trong query lam lws tach them `arg` ma Python khong thay
def test_c2_cham_phay_trong_query_term_phien():
    from consolesystem.core import phan_quyen as PQ
    from consolesystem.web import auth
    tb = PQ.NguCanh(False, {"thiet-bi-mang": "toan"})
    sa = PQ.NguCanh(True, {})
    for uri in ("/term-phien/?x=1;arg=local", "/term-phien/?arg=abc;arg=local", "/term-phien/?;arg=local"):
        assert not PQ.quyet_dinh_uri(tb, uri)[0], uri
        assert auth._ve_phien_hop_le({"uid": "u", "nc": tb, "ten": "t"}, uri)[0] is False, uri
    assert PQ.quyet_dinh_uri(tb, "/term-phien/?arg=abc")[0]            # hop le van chay
    assert PQ.quyet_dinh_uri(sa, "/term-phien/?arg=local")[0]
    assert auth._ve_phien_hop_le({"uid": "u", "nc": sa, "ten": "t"}, "/term-phien/?arg=local")[0] is True


# ---- C3: ttyd-one.sh (chay root) phai khoa tmux nhu phien-mo.sh, o MOI ket noi (microcom thoat -> ttyd tao lai phien)
def test_c3_ttyd_one_khoa_tmux():
    import re
    import shutil
    import subprocess
    import tempfile
    ma = open(os.path.join(os.path.dirname(__file__), "..", "src", "scripts", "ttyd-one.sh"), encoding="utf-8").read()
    mo = re.search(r"MO_PHIEN='(.*?)'\n", ma, re.S).group(1)
    assert '/bin/bash -c "$MO_PHIEN"' in ma and "new-session -A" not in ma.split("exec /usr/local/bin/ttyd")[1]
    assert "mouse off" not in mo                                     # van cuon duoc lich su bang chuot
    assert mo.index("set-option") < mo.index("exec tmux attach")
    if not shutil.which("tmux"):
        return
    d = tempfile.mkdtemp()
    sock = os.path.join(d, "s")
    # tmux gia: chuyen moi lenh vao socket rieng, thay microcom bang `sleep` va khong attach (khong co terminal)
    gia = os.path.join(d, "bin")
    os.mkdir(gia)
    with open(os.path.join(gia, "tmux"), "w") as f:
        f.write('#!/bin/sh\nif [ "$1" = attach-session ]; then exit 0; fi\nexec /usr/bin/tmux -S %s "$@"\n' % sock)
    os.chmod(os.path.join(gia, "tmux"), 0o755)
    ct = mo.replace("/opt/console-pi/scripts/microcom-khoa.py \"$2\" \"$3\"", "sleep 30").replace("exec tmux attach", "tmux attach")
    env = dict(os.environ, PATH=gia + ":" + os.environ["PATH"])
    try:
        for _ in range(2):                                          # lan 2: phien da co -> van khoa lai
            subprocess.run(["/bin/bash", "-c", ct, "_", "console-ttyUSB9", "9600", "ttyUSB9"], check=True, env=env)
        gt = lambda k: subprocess.run(["/usr/bin/tmux", "-S", sock, "show-options", "-t", "=console-ttyUSB9:", "-v", k], capture_output=True, text=True).stdout.strip()
        assert gt("prefix") == "None" and gt("prefix2") == "None" and gt("default-command") == "/bin/false"
    finally:
        subprocess.run(["/usr/bin/tmux", "-S", sock, "kill-server"])


# ---- F14 bi lach: urlsplit doc khac requests/urllib3
def test_f14_lach_bang_backslash_va_ip_lan_cua_may(monkeypatch):
    from consolesystem.features.deploy_os import khotrungtam as K
    goi = []
    monkeypatch.setattr(K.requests, "get", lambda *a, **k: goi.append(a))
    monkeypatch.setattr(K.requests, "post", lambda *a, **k: goi.append(a))
    for u in ("http://127.0.0.1:8880\\@8.8.8.8", "http://8.8.8.8\\@127.0.0.1:8880", "http://x@127.0.0.1:8880", "http://127.0.0.1:8880#@8.8.8.8", "http://127.0.0.2:8880", "http://[::1]:8880"):
        assert K.ghep_noi(u, "ABC123")[0] is False, u
        assert K.luu_cauhinh(u, "tok")[0] is False, u            # duong nhap token thang cung phai chan
    assert not goi


def test_f14_dia_chi_hop_le_van_chay(monkeypatch, tmp_path):
    from consolesystem.features.deploy_os import khotrungtam as K
    monkeypatch.setattr(K, "FILE_KHO_TRUNGTAM", str(tmp_path / "k.json"))
    monkeypatch.setattr(K, "bao_dam_thu_muc_du_lieu", lambda: None)
    monkeypatch.setattr(K.socket, "getaddrinfo", lambda h, *a, **k: [(2, 1, 6, "", ("93.184.216.34", 0))])
    for u in ("https://kho.example.com", "kho.example.com:8443", "http://203.0.113.7:8880", "https://kho-1.example.com/duong/dan"):
        assert K._dich_noi_bo(K.chuan_hoa_url(u)) is False, u
        ok, msg = K.luu_cauhinh(u, "tok-that")
        assert ok, (u, msg)
    # chua phan giai duoc luc luu token (offline luc cai) van luu duoc
    monkeypatch.setattr(K.socket, "getaddrinfo", lambda *a, **k: (_ for _ in ()).throw(K.socket.gaierror()))
    assert K.luu_cauhinh("https://kho.example.com", "tok")[0] is True


# ---- T1: CSV lich su cai dat chan cong thuc
def test_t1_csv_lich_su_chan_cong_thuc():
    import csv
    import io
    from consolesystem.features.deploy_os import lichsu as L
    b = {"bat_dau": 1700000000, "trang_thai": "xong", "ten_may": "=cmd|' /C calc'!A0", "hang": "+SUM(1)", "model": "@x", "serial": "-2+3", "mac": "\tX",
         "ip": "10.0.0.5", "kichban": "Văn phòng, \"A\"", "os": "Windows 11", "so_xong": 3, "so_loi": 0, "tong": 3, "driver": ["d1"]}
    ra = list(csv.reader(io.StringIO(L.xuat_csv([b]).lstrip("﻿"))))[1]
    for o in ra:
        assert not o.startswith(("=", "+", "-", "@", "\t", "\r")), o
    assert "'=cmd|' /C calc'!A0" in ra
    # ca hop le khong doi
    assert "10.0.0.5" in ra and 'Văn phòng, "A"' in ra and ra[15:18] == ["3", "0", "3"]


def test_f14_ten_mien_unicode_hop_le(monkeypatch):
    from consolesystem.features.deploy_os import khotrungtam as K
    monkeypatch.setattr(K.socket, "getaddrinfo", lambda h, *a, **k: [(2, 1, 6, "", ("93.184.216.34", 0))])
    assert K._dich_noi_bo("https://kho.việtnam.vn") is False
