"""C3 (2.2.2): ttyd root (term-local, term-phien) nghe UNIX socket trong thu muc khoa, KHONG con cong TCP 8010/8012.
Thu bang ttyd THAT (scripts/ttyd-unix.sh) + nginx THAT dung config/nginx-console-pi.conf (mau: test_v2016_origin.py); nang cap: ap_dung tra nginx cu thi tra ca don vi terminal."""
import base64
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import threading
import time

import pytest

import test_v2016_origin as O
from test_phathanh import Gia, etc_gia, viet

GOC = O.GOC
sys.path.insert(0, os.path.join(GOC, "src"))
from consolesystem.core import phathanh as P  # noqa: E402

SCRIPT = os.path.join(GOC, "src", "scripts", "ttyd-unix.sh")
CAN_TTYD = pytest.mark.skipif(not (shutil.which("ttyd") and shutil.which("nginx")), reason="may nay khong co ttyd/nginx")


def _doc(*rel):
    return open(os.path.join(GOC, *rel), encoding="utf-8").read()


# ------------------------------------------------------------------ tinh: khong con cong TCP 8010/8012 o dau trong ma chay
def test_khong_con_cong_tcp_8010_8012_trong_nginx_unit_script_ma():
    for rel in (("config", "nginx-console-pi.conf"), ("systemd", "console-system-term-local.service"), ("systemd", "console-system-term-phien.service"),
                ("src", "scripts", "ttyd-unix.sh"), ("src", "consolesystem", "features", "terminal", "terminal.py")):
        t = "\n".join(x for x in _doc(*rel).splitlines() if not x.lstrip().startswith("#"))
        assert not re.search(r"127\.0\.0\.1:(8010|8012)\b|-p\s+(8010|8012)\b|PORT=(8010|8012)|LOCAL_PORT", t), rel
    ng = _doc("config", "nginx-console-pi.conf")
    assert "proxy_pass       http://unix:/run/console-system-term/local.sock:/term-local/;" in ng
    assert "proxy_pass       http://unix:/run/console-system-term/phien.sock:/term-phien/;" in ng
    tl = _doc("src", "scripts", "term-launch.sh")
    assert 'if [ "${2:-}" = "--unix" ]; then' in tl and tl.count("PORT=8010") == 1 and "ttyd-unix.sh local" in tl       # 8010 chi con trong nhanh kieu cu (don vi cu tra ve cung nginx cu)
    assert "ttyd-unix.sh phien" in _doc("systemd", "console-system-term-phien.service")
    assert "term-launch.sh local --unix" in _doc("systemd", "console-system-term-local.service")
    assert subprocess.run(["bash", "-n", SCRIPT]).returncode == 0 and subprocess.run(["bash", "-n", os.path.join(GOC, "src", "scripts", "term-launch.sh")]).returncode == 0


# ------------------------------------------------------------------ ttyd that
def _nhom():
    return subprocess.run(["id", "-gn"], capture_output=True, text=True).stdout.strip()


def _chay(d, ten="local", ttyd=None, them=()):
    env = {"PATH": os.environ["PATH"], "HOME": str(d), "TERM": "xterm", "PS1": "", "CS_TERM_DIR": str(d / "t"), "CS_TTYD": ttyd or shutil.which("ttyd"), "CS_TERM_NHOM": _nhom()}
    p = subprocess.Popen(["bash", SCRIPT, ten, "-b", "/term-" + ten, "-W", *them, "bash", "--norc", "--noprofile"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
    s = d / "t" / (ten + ".sock")
    for _ in range(80):
        if s.exists() and p.poll() is None:
            try:
                with socket.socket(socket.AF_UNIX) as k:
                    k.connect(str(s))
                return p, s
            except OSError:
                pass
        time.sleep(0.1)
    p.kill()
    raise AssertionError("ttyd khong len")


@CAN_TTYD
def test_socket_va_thu_muc_khoa_khong_con_cong_tcp(tmp_path):
    p, s = _chay(tmp_path)
    try:
        d = s.parent
        for _ in range(30):         # ttyd-unix.sh doi nhom + quyen ngay sau khi socket hien ra
            if stat.S_IMODE(s.stat().st_mode) == 0o660:
                break
            time.sleep(0.1)
        assert stat.S_IMODE(d.stat().st_mode) == 0o750 and stat.S_IMODE(s.stat().st_mode) == 0o660          # nguoi la (other) khong vao duoc ca thu muc lan socket
        assert s.stat().st_gid == d.stat().st_gid
        tcp = subprocess.run(["ss", "-H", "-ltnp"], capture_output=True, text=True).stdout
        assert "pid=%d," % p.pid not in tcp, tcp            # tien trinh ttyd khong nghe cong TCP nao
    finally:
        p.kill()
        p.wait()


@CAN_TTYD
def test_socket_cu_con_lai_khong_chan_khoi_dong_lai(tmp_path):
    p, s = _chay(tmp_path)
    p.kill()                                                # chet cung: socket cu nam lai tren dia
    p.wait()
    assert s.exists()
    p2, s2 = _chay(tmp_path)
    p2.kill()
    p2.wait()
    (tmp_path / "t").chmod(0o755)                           # thu muc bi ai do mo quyen: lan khoi dong sau khoa lai
    p3, _ = _chay(tmp_path)
    assert stat.S_IMODE((tmp_path / "t").stat().st_mode) == 0o750
    p3.kill()
    p3.wait()


# ------------------------------------------------------------------ qua nginx that: chua dang nhap bi chan, da dang nhap go lenh duoc
def _auth_gia(cong):
    ls = socket.socket()
    ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    ls.bind(("127.0.0.1", cong))
    ls.listen(16)

    def xu(k):
        try:
            d = k.recv(65536).decode("latin-1")
            ok = "cookie: cs=ok" in d.lower() or not d.startswith("GET /_auth")
            k.sendall(("HTTP/1.1 %s\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK" % ("200 OK" if ok else "401 Unauthorized")).encode())
        except OSError:
            pass
        finally:
            k.close()

    def vong():
        while True:
            try:
                k, _ = ls.accept()
            except OSError:
                return
            threading.Thread(target=xu, args=(k,), daemon=True).start()

    threading.Thread(target=vong, daemon=True).start()
    return ls


def _ws(cong, duong, cookie):
    s = socket.create_connection(("127.0.0.1", cong), timeout=5)
    s.settimeout(5)
    s.sendall(("GET %s/ws HTTP/1.1\r\nHost: pi.lan\r\n%sUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: tty\r\n\r\n" % (
        duong, "Cookie: cs=ok\r\n" if cookie else "", base64.b64encode(os.urandom(16)).decode())).encode())
    du = b""
    while b"\r\n\r\n" not in du:
        b = s.recv(4096)
        if not b:
            break
        du += b
    if not du.startswith(b"HTTP/1.1 101"):
        s.close()
        return int(du.split(b" ", 2)[1]) if du else 0, b""

    def khung(nd):
        m = os.urandom(4)
        return bytes([0x81, 0x80 | len(nd)]) + m + bytes(b ^ m[i % 4] for i, b in enumerate(nd))
    s.sendall(khung(b'{"AuthToken":"","columns":80,"rows":24}'))
    time.sleep(0.5)
    s.sendall(khung(b"0echo CS_$((6*7))_OK\n"))
    out, t = b"", time.time()
    while time.time() - t < 4 and b"CS_42_OK" not in out.replace(b"echo CS_$((6*7))_OK", b""):
        try:
            out += s.recv(65536)
        except OSError:
            break
    s.close()
    return 101, out


@CAN_TTYD
@pytest.mark.parametrize("ten", ["local", "phien"])
def test_qua_nginx_that_chua_dang_nhap_bi_chan_da_dang_nhap_go_lenh_duoc(tmp_path, ten):
    c, ng = O._dung(tmp_path)
    ls = [O._may_chu_gia(c[k], []) for k in ("vnc",)] + [_auth_gia(c["flask"])]
    p, _ = _chay(tmp_path, ten)
    try:
        duong = "/term-" + ten
        st, _ = _ws(c["p80"], duong, cookie=False)
        assert st in (401, 302, 403), st                                    # auth_request chan truoc khi toi socket
        st, out = _ws(c["p80"], duong, cookie=True)
        assert st == 101 and b"CS_42_OK" in out.replace(b"echo CS_$((6*7))_OK", b""), (st, out[:200])
        p.kill()                                                            # SIGHUP/reload nginx khi ttyd da len lai van chay
        p.wait()
        p, _ = _chay(tmp_path, ten)
        os.kill(ng.pid, 1)
        time.sleep(0.5)
        st, out = _ws(c["p80"], duong, cookie=True)
        assert st == 101 and b"CS_42_OK" in out.replace(b"echo CS_$((6*7))_OK", b"")
    finally:
        p.kill()
        p.wait()
        ng.terminate()
        ng.wait(10)
        for s in ls:
            s.close()


# ------------------------------------------------------------------ nang cap: nginx -t loi -> tra ca don vi terminal (khong de terminal chet im)
def _nguon_c3(tmp_path):
    s = tmp_path / "nguon"
    viet(str(s / "VERSION"), "2.2.2\n")
    viet(str(s / "src/app.py"), "x")
    viet(str(s / "config/nginx-console-pi.conf"), "nginx-unix")
    viet(str(s / "systemd/console-system-term-local.service"), "term-local-unix")
    viet(str(s / "systemd/console-system-term-phien.service"), "term-phien-unix")
    viet(str(s / "systemd/console-system-tftp.service"), "tftp-khong-doi")
    return str(s)


def _etc_c3(tmp_path):
    e = tmp_path / "etc"
    viet(str(e / "etc/nginx/sites-available/console-pi.conf"), "nginx-tcp")
    viet(str(e / "etc/systemd/system/console-system-term-local.service"), "term-local-tcp")
    viet(str(e / "etc/systemd/system/console-system-term-phien.service"), "term-phien-tcp")
    viet(str(e / "etc/systemd/system/console-system-tftp.service"), "tftp-khong-doi")
    return str(e)


def test_nang_cap_nginx_loi_tra_ca_don_vi_terminal_va_bao_loi(tmp_path):
    opt, e = str(tmp_path / "opt"), _etc_c3(tmp_path)
    ten = P.tao_ban(_nguon_c3(tmp_path), opt)
    bc = P.ap_dung(os.path.join(opt, "releases", ten), str(tmp_path / "bk"), e, Gia(loi={"nginx"}))
    doc = lambda r: open(os.path.join(e, r)).read()                                                     # noqa: E731
    assert doc("etc/nginx/sites-available/console-pi.conf") == "nginx-tcp"
    assert doc("etc/systemd/system/console-system-term-local.service") == "term-local-tcp" and doc("etc/systemd/system/console-system-term-phien.service") == "term-phien-tcp"
    assert bc["unit_doi"] == [] and any("terminal" in x for x in bc["loi"])                             # khong try-restart don vi terminal; loi duoc bao ro


def test_nang_cap_nginx_tot_doi_ca_ba_cung_luc_va_restart_hai_don_vi_terminal(tmp_path):
    opt, e = str(tmp_path / "opt"), _etc_c3(tmp_path)
    ten = P.tao_ban(_nguon_c3(tmp_path), opt)
    ban = os.path.join(opt, "releases", ten)
    gia = Gia()
    bc = P.ap_dung(ban, str(tmp_path / "bk"), e, gia)
    assert open(os.path.join(e, "etc/nginx/sites-available/console-pi.conf")).read() == "nginx-unix" and bc["loi"] == []
    assert sorted(bc["unit_doi"]) == ["console-system-term-local.service", "console-system-term-phien.service"]
    assert gia.lenh.index(["nginx", "-t"]) < gia.lenh.index(["systemctl", "reload", "nginx"]) if ["systemctl", "reload", "nginx"] in gia.lenh else True


def test_ha_cap_ve_ban_cu_dua_ca_ba_ve_kieu_tcp(tmp_path):
    opt, e = str(tmp_path / "opt"), _etc_c3(tmp_path)
    moi = P.tao_ban(_nguon_c3(tmp_path), opt)
    P.ap_dung(os.path.join(opt, "releases", moi), str(tmp_path / "bk"), e, Gia())
    cu = tmp_path / "nguon-cu"
    viet(str(cu / "VERSION"), "2.2.1\n")
    viet(str(cu / "src/app.py"), "x")
    viet(str(cu / "config/nginx-console-pi.conf"), "nginx-tcp")
    viet(str(cu / "systemd/console-system-term-local.service"), "term-local-tcp")
    viet(str(cu / "systemd/console-system-term-phien.service"), "term-phien-tcp")
    ten_cu = P.tao_ban(str(cu), opt)
    bc = P.ap_dung(os.path.join(opt, "releases", ten_cu), str(tmp_path / "bk2"), e, Gia())
    assert open(os.path.join(e, "etc/nginx/sites-available/console-pi.conf")).read() == "nginx-tcp" and bc["loi"] == []
    assert sorted(bc["unit_doi"]) == ["console-system-term-local.service", "console-system-term-phien.service"]


# ------------------------------------------------------------------ suc_khoe sau nang cap: don vi terminal chay ma socket khong ket noi duoc -> hoan tac
def test_suc_khoe_bat_terminal_chay_ma_socket_chet(tmp_path, monkeypatch):
    from consolesystem.features.updates import thuc_te as T

    class R:
        ok = True
        status_code = 200

        def json(self):
            return {"phien_ban": "2.2.2"}
    monkeypatch.setattr(T.requests, "get", lambda *a, **k: R())
    monkeypatch.setattr(T, "chay_lenh", lambda *a, **k: R())          # systemctl/nginx -t: moi thu "ok", moi don vi "dang chay"
    monkeypatch.setattr(T.PH, "GOC_OPT", str(tmp_path))
    viet(str(tmp_path / "releases/2.2.2/VERSION"), "2.2.2\n")
    monkeypatch.setattr(T.PH, "doc_hethong", lambda ban: None)
    viet(str(tmp_path / "releases/2.2.2/system/config/nginx-console-pi.conf"), "proxy_pass http://unix:/run/console-system-term/local.sock:/term-local/;")
    if os.path.exists("/run/console-system-term/local.sock"):
        pytest.skip("may nay dang co socket that")
    ok, ly = T.suc_khoe("2.2.2")
    assert not ok and "socket" in ly and "term-local" in ly, (ok, ly)
    viet(str(tmp_path / "releases/2.2.2/system/config/nginx-console-pi.conf"), "proxy_pass http://127.0.0.1:8012/term-phien/;")       # ban cu (2.2.1): khong doi socket
    assert T.suc_khoe("2.2.2") == (True, "ok")


def test_suc_khoe_bat_socket_ma_nginx_khong_ghi_duoc(tmp_path, monkeypatch):
    """ttyd 1.7.7 that: socket root:root 0755 -> root noi duoc nhung nginx (www-data) khong, terminal chet ma bo nang cap tuong tot."""
    from types import SimpleNamespace as N

    from consolesystem.features.updates import thuc_te as T
    monkeypatch.setattr(T.requests, "get", lambda *a, **k: N(ok=True, status_code=200, json=lambda: {"phien_ban": "2.2.2"}))
    monkeypatch.setattr(T, "chay_lenh", lambda *a, **k: N(ok=True))
    monkeypatch.setattr(T.PH, "GOC_OPT", str(tmp_path))
    monkeypatch.setattr(T.PH, "doc_hethong", lambda ban: None)
    viet(str(tmp_path / "releases/2.2.2/VERSION"), "2.2.2\n")
    viet(str(tmp_path / "releases/2.2.2/system/config/nginx-console-pi.conf"), "proxy_pass http://unix:/run/console-system-term/local.sock:/term-local/;")

    class K:
        def __init__(self, *a):
            pass

        __enter__ = lambda s: s
        __exit__ = lambda s, *a: None
        settimeout = connect = lambda s, *a: None
    that, q = os.stat, {"gid": 0, "mode": 0o140755}
    monkeypatch.setattr(socket, "socket", K)
    monkeypatch.setattr(os, "stat", lambda d, *a, **k: that(d, *a, **k) if not str(d).startswith("/run/console-system-term")
                        else N(st_gid=q["gid"], st_mode=q["mode"]) if str(d).endswith(".sock") else N(st_gid=33, st_mode=0o40750))
    ok, ly = T.suc_khoe("2.2.2")
    assert not ok and "PermissionError" in ly
    q.update(gid=33, mode=0o140660)
    assert T.suc_khoe("2.2.2") == (True, "ok")
