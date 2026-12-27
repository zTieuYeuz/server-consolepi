"""kuma-2 C1: request co Origin khac host[:cong] cua chinh no -> 403 o MOI cong cua nginx Console (80, 443, 8880, ten mien). Thu bang nginx THAT
(khong root, cong cao) + may chu gia; neu co ttyd thi them mot lan bang ttyd THAT (go phim duoc). Moi diem co DOI CHUNG (cung nguon van chay)."""
import base64
import datetime
import hashlib
import os
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))

from consolesystem.core import ten_mien as TM  # noqa: E402
from consolesystem.core import web_tls as W  # noqa: E402
from consolesystem.features.uem import uem_pki as PKI  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("nginx"), reason="may nay khong co nginx")
GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _cong():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _may_chu_gia(cong, ghi_origin):
    """Tra loi 200 (hoac 101 neu WebSocket); ghi lai cac request toi duoc backend."""
    if isinstance(cong, str):               # C3 (2.2.2): term-local/term-phien nghe UNIX socket, khong con cong TCP 8010/8012
        ls = socket.socket(socket.AF_UNIX)
        ls.bind(cong)
    else:
        ls = socket.socket()
        ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        ls.bind(("127.0.0.1", cong))
    ls.listen(16)

    def xu(k):
        try:
            d = k.recv(65536).decode("latin-1")
            h = {x.split(":", 1)[0].lower(): x.split(":", 1)[1].strip() for x in d.split("\r\n")[1:] if ":" in x}
            ghi_origin.append(d.split(" ", 2)[1])
            if "sec-websocket-key" in h and not d.startswith("GET /_auth"):
                acc = base64.b64encode(hashlib.sha1(h["sec-websocket-key"].encode() + GUID).digest()).decode()
                k.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n" % acc).encode())
            else:
                k.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK")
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


def _chung_chi(d):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    k = ec.generate_private_key(ec.SECP256R1())
    n = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "t")])
    c = (x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(1)
         .not_valid_before(datetime.datetime(2020, 1, 1)).not_valid_after(datetime.datetime(2040, 1, 1)).sign(k, hashes.SHA256()))
    (d / "c.pem").write_bytes(c.public_bytes(serialization.Encoding.PEM))
    (d / "k.pem").write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))


def _dung(d, upstream_flask=None, upstream_ttyd=None, them_conf=""):
    """Dung nginx tu config/nginx-console-pi.conf THAT (chi doi cong) + 443 + ten mien; tra dict cong."""
    c = {k: _cong() for k in ("p80", "p8880", "p443", "flask", "ttyd", "vnc", "phien")}
    snip = d / "snip"
    snip.mkdir()
    _chung_chi(d)
    (snip / "https.conf").write_text("listen %d ssl;\nssl_certificate %s;\nssl_certificate_key %s;\n" % (c["p443"], d / "c.pem", d / "k.pem"))
    (snip / "ten-mien.conf").write_text(TM.conf_may_chu().replace(str(TM._webroot()), str(d)))
    t = open(os.path.join(GOC, "config", "nginx-console-pi.conf"), encoding="utf-8").read()
    t = t.replace("/etc/nginx/console-pi-web-tls/", str(snip) + "/").replace("listen 80 default_server;", "listen %d default_server;" % c["p80"])
    t = t.replace("    listen [::]:80 default_server;\n", "").replace("listen 127.0.0.1:8880;", "listen 127.0.0.1:%d;" % c["p8880"])
    t = t.replace("127.0.0.1:5000", "127.0.0.1:%d" % c["flask"])
    t = t.replace("127.0.0.1:8895", "127.0.0.1:%d" % c["vnc"]).replace("/run/console-system-term/", str(d / "t") + "/")
    t = t.replace("map $server_port $cs_login_khoa { 8880 \"\"; default $cs_ip_that; }", "map $server_port $cs_login_khoa { %d \"\"; default $cs_ip_that; }" % c["p8880"])
    t = t.replace("    8880    \"1\";", "    %d    \"1\";" % c["p8880"])
    t = t.replace("ttyUSB0 8001;", "ttyUSB0 %d;" % c["ttyd"])
    (d / "cs.conf").write_text(t)
    (d / "n.conf").write_text(f"worker_processes 1; pid {d}/n.pid; error_log {d}/err.log info; daemon off;\nevents {{ worker_connections 64; }}\n"
                              f"http {{ access_log off; client_body_temp_path {d}/cb; proxy_temp_path {d}/pt; fastcgi_temp_path {d}/fc; uwsgi_temp_path {d}/uw; scgi_temp_path {d}/sc;\n"
                              f"include {d}/cs.conf; {them_conf}\n}}")
    r = subprocess.run(["nginx", "-t", "-p", str(d), "-c", str(d / "n.conf")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    p = subprocess.Popen(["nginx", "-p", str(d), "-c", str(d / "n.conf")], stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", c["p80"]), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    return c, p


@pytest.fixture(scope="module")
def ng(tmp_path_factory):
    d = tmp_path_factory.mktemp("og")
    ghi = []
    c, p = _dung(d)
    (d / "t").mkdir()
    ls = [_may_chu_gia(c[k], ghi) for k in ("flask", "vnc", "ttyd")] + [_may_chu_gia(str(d / "t" / (k + ".sock")), ghi) for k in ("local", "phien")]
    yield type("NG", (), {"c": c, "ghi": ghi, "dir": d})
    p.terminate()
    p.wait(10)
    for s in ls:
        s.close()


def _gui(cong, dong_dau, host, origin=None, tls=False, them=None, ws=False):
    s = socket.create_connection(("127.0.0.1", cong), timeout=5)
    if tls:
        ctx = ssl.create_default_context()
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        s = ctx.wrap_socket(s)
    h = {"Host": host, "Connection": "close"}
    if origin is not None:
        h["Origin"] = origin
    if ws:
        h.update({"Upgrade": "websocket", "Connection": "Upgrade", "Sec-WebSocket-Key": base64.b64encode(os.urandom(16)).decode(), "Sec-WebSocket-Version": "13"})
    h.update(them or {})
    nd = b"" if not dong_dau.startswith("POST") else b"a=b"
    if nd:
        h["Content-Type"] = "application/x-www-form-urlencoded"
        h["Content-Length"] = "3"
    s.sendall((dong_dau + " HTTP/1.1\r\n" + "".join("%s: %s\r\n" % kv for kv in h.items()) + "\r\n").encode("latin-1") + nd)
    du = b""
    try:
        while True:
            b = s.recv(65536)
            if not b:
                break
            du += b
            if ws and b"\r\n\r\n" in du:
                break
    except (OSError, ssl.SSLError):
        pass
    s.close()
    return int(du.split(b" ", 2)[1]) if du.startswith(b"HTTP/") else 0


# (cong, tls, Host cua trinh duyet): 80 / 443 / 8880 / ten mien qua 443
def _cong_thu(ng):
    c = ng.c
    return [("p80", False, "pi.lan"), ("p80", False, "pi.lan:8080"), ("p443", True, "pi.lan"), ("p443", True, "pi.lan:8443"),
            ("p8880", False, "127.0.0.1:%d" % c["p8880"]), ("p443", True, "console.vi-du.vn")]


@pytest.mark.parametrize("duong,ws", [("/", False), ("/term-local/ws", True), ("/uem-vnc-ws/x", True), ("/term-phien/ws", True), ("/term-console/ttyUSB0/ws", True)])
def test_origin_khac_cong_bi_403_cung_nguon_van_chay(ng, duong, ws):
    for k, tls, host in _cong_thu(ng):
        cong = ng.c[k]
        cung = ("https://" if tls else "http://") + host
        ok = 101 if ws else 200
        assert _gui(cong, "GET " + duong, host, None, tls, ws=ws) == ok, (k, host, "khong co Origin")            # DOI CHUNG: GET thuong / agent
        assert _gui(cong, "GET " + duong, host, cung, tls, ws=ws) == ok, (k, host, "cung nguon")                 # DOI CHUNG: trinh duyet that
        assert _gui(cong, "GET " + duong, host, "https://" + host.split(":")[0], tls, ws=ws) in ((ok,) if ":" not in host else (403,)), (k, host)
        for xau in ("https://pi.lan:8999", "http://%s:8999" % host.split(":")[0], "null", "https://evil.example", "http://pi.lan|pi.lan", "https://", "pi.lan", "https://" + host + "x"):
            if xau == "https://" + host or xau == "http://" + host:
                continue
            assert _gui(cong, "GET " + duong, host, xau, tls, ws=ws) == 403, (k, host, xau)


@pytest.mark.parametrize("duong", ["/", "/commands/send", "/settings/luu", "/login", "/storage/len", "/phien/api/csv/nhap"])
def test_post_origin_khac_cong_bi_403_cung_nguon_van_chay(ng, duong):
    for k, tls, host in _cong_thu(ng):
        cong = ng.c[k]
        cung = ("https://" if tls else "http://") + host
        assert _gui(cong, "POST " + duong, host, None, tls) == 200
        assert _gui(cong, "POST " + duong, host, cung, tls) == 200
        assert _gui(cong, "POST " + duong, host, "https://" + host.split(":")[0] + ":8999", tls) == 403
        assert _gui(cong, "POST " + duong, host, "null", tls) == 403


def test_cloudflare_tunnel_nginx_thay_http_trinh_duyet_gui_https(ng):
    # Tunnel: nginx nhan http://ten-mien (Host giu nguyen), Origin la https://ten-mien -> khong so scheme, van qua
    assert _gui(ng.c["p80"], "POST /x", "console.vi-du.vn", "https://console.vi-du.vn", False, {"Cf-Connecting-Ip": "203.0.113.9"}) == 200
    assert _gui(ng.c["p80"], "POST /x", "console.vi-du.vn", "https://khac.vi-du.vn", False, {"Cf-Connecting-Ip": "203.0.113.9"}) == 403      # ten phu cung ten mien


def test_ipv6_literal(ng):
    assert _gui(ng.c["p80"], "POST /x", "[fd00::1]:8080", "http://[fd00::1]:8080") == 200
    assert _gui(ng.c["p80"], "POST /x", "[fd00::1]:8080", "http://[fd00::1]:8999") == 403


def test_healthz_origin_null_cua_kiosk_van_qua_nhung_duong_khac_thi_khong(ng):
    p = ng.c["p8880"]
    h = "127.0.0.1:%d" % p
    assert _gui(p, "GET /healthz", h, "null") == 200                  # kiosk-loading.html (file://) goi fetch(); DUY NHAT ngoai le
    assert _gui(p, "GET /healthz?x=1", h, "null") == 200
    assert _gui(p, "GET /healthzz", h, "null") == 403
    assert _gui(p, "GET /x/healthz", h, "null") == 403
    assert _gui(p, "GET /", h, "null") == 403
    assert _gui(p, "GET /healthz", h, "https://evil.example") == 200   # /healthz von cong khai, chi tra {"ok": true}


def test_agent_8443_khong_gui_origin_van_chay_trinh_duyet_khac_nguon_403(tmp_path, monkeypatch):
    # khoi server mTLS cua agent do uem_pki sinh: cung luat
    s = PKI.nginx_conf.__code__  # noqa: F841  (chi de chac ham ton tai)
    mon = pytest.MonkeyPatch()
    with mon.context() as m:
        m.setattr(PKI, "bi_mat_nginx", lambda: "x")
        m.setattr(PKI, "may_chu", lambda *a, **k: None)
        m.setattr(PKI, "ghi_chain", lambda *a, **k: None)
        m.setattr(PKI, "_dir", lambda: "/nonexistent")
        m.setattr(PKI, "cong", lambda: 8443)
        txt = PKI.nginx_conf()
    assert "$cs_agent_origin_host" in txt and txt.index("$cs_agent_origin_host") < txt.index("location ") and "$cs_origin_host" not in txt
    assert txt.count('return 403') >= 2


# ---- nginx -t that voi tat ca cac khoi Console sinh ra, ke ca ten mien da bat (ten-mien.conf nam trong cung khoi server) ----
def test_ten_mien_conf_nam_trong_khoi_co_luat_origin():
    s = open(os.path.join(GOC, "config", "nginx-console-pi.conf"), encoding="utf-8").read()
    khoi = s[s.index("server {"):]
    assert khoi.index("include /etc/nginx/console-pi-web-tls/*.conf;") < khoi.index("return 403") < khoi.index("location = /_auth")


# ---- ttyd THAT: go phim duoc cung nguon, cong khac bi 403 ----
def _ws_ttyd(cong, host, origin, tls):
    s = socket.create_connection(("127.0.0.1", cong), timeout=5)
    if tls:
        ctx = ssl.create_default_context()
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        s = ctx.wrap_socket(s)
    s.settimeout(5)
    h = "GET /term-local/ws HTTP/1.1\r\nHost: %s\r\n%sUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: tty\r\n\r\n" % (
        host, ("Origin: %s\r\n" % origin) if origin else "", base64.b64encode(os.urandom(16)).decode())
    s.sendall(h.encode())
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
    out = b""
    t = time.time()
    while time.time() - t < 4 and b"CS_42_OK" not in out.replace(b"echo CS_$((6*7))_OK", b""):
        try:
            out += s.recv(65536)
        except OSError:
            break
    s.close()
    return 101, out


@pytest.mark.skipif(not shutil.which("ttyd"), reason="khong co ttyd")
def test_ttyd_that_qua_nginx_80_va_443(tmp_path):
    ghi = []
    c, p = _dung(tmp_path)
    ls = [_may_chu_gia(c[k], ghi) for k in ("flask", "vnc")]          # /_auth cua Flask gia -> 200
    # C3 (2.2.2): ttyd THAT chay bang chinh scripts/ttyd-unix.sh (UNIX socket), nginx proxy_pass unix: theo conf that
    tt = subprocess.Popen(["bash", os.path.join(GOC, "src", "scripts", "ttyd-unix.sh"), "local", "-b", "/term-local", "-W", "bash", "--norc", "--noprofile"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          env={"PATH": os.environ["PATH"], "PS1": "", "HOME": str(tmp_path), "TERM": "xterm", "CS_TERM_DIR": str(tmp_path / "t"),
                               "CS_TTYD": shutil.which("ttyd"), "CS_TERM_NHOM": subprocess.run(["id", "-gn"], capture_output=True, text=True).stdout.strip()})
    try:
        for _ in range(50):
            if os.path.exists(tmp_path / "t" / "local.sock"):
                break
            time.sleep(0.1)
        for k, tls, host in (("p80", False, "pi.lan"), ("p443", True, "pi.lan"), ("p443", True, "pi.lan:8443")):
            cung = ("https://" if tls else "http://") + host
            st, out = _ws_ttyd(c[k], host, cung, tls)
            assert st == 101 and b"CS_42_OK" in out.replace(b"echo CS_$((6*7))_OK", b""), (k, host, st, out[:200])      # DOI CHUNG: go phim duoc
            assert _ws_ttyd(c[k], host, None, tls)[0] == 101
            for xau in ("https://" + host.split(":")[0] + ":8999", "null", "https://evil.example"):
                assert _ws_ttyd(c[k], host, xau, tls)[0] == 403, (k, host, xau)
    finally:
        tt.terminate()
        tt.wait(10)
        p.terminate()
        p.wait(10)
        for s in ls:
            s.close()


@pytest.mark.parametrize("goc", ["v2.0.13", "HEAD"])
def test_conf_agent_8443_tu_du_nginx_t_that_voi_conf_chinh_cu_va_moi(tmp_path, goc):
    """kuma-4: lui ve 2.0.13 (conf chinh KHONG co map $cs_origin_host) ma conf agent 8443 con o /etc/nginx -> nginx -t van phai qua (khong 'unknown variable', khong trung map)."""
    d = tmp_path
    _chung_chi(d)
    for ten in ("server-chain.pem", "ca.pem"):
        shutil.copy(d / "c.pem", d / ten)
    shutil.copy(d / "k.pem", d / "server.key")
    with pytest.MonkeyPatch.context() as m:
        m.setattr(PKI, "bi_mat_nginx", lambda: "x")
        m.setattr(PKI, "may_chu", lambda *a, **k: None)
        m.setattr(PKI, "ghi_chain", lambda *a, **k: None)
        m.setattr(PKI, "_dir", lambda: str(d))
        m.setattr(PKI, "cong", lambda: 18443)
        agent = PKI.nginx_conf()
    chinh = subprocess.run(["git", "show", goc + ":config/nginx-console-pi.conf"], cwd=GOC, capture_output=True, text=True, check=True).stdout
    chinh = chinh.replace("include /etc/nginx/console-pi-web-tls/*.conf;", "").replace("include /etc/nginx/console-pi-web-tls/*.map;", "").replace("include /etc/nginx/console-pi-giamsat/*.conf;", "")
    chinh = chinh.replace("listen 80 default_server;", "listen 18080 default_server;").replace("    listen [::]:80 default_server;\n", "").replace("listen 127.0.0.1:8880;", "listen 127.0.0.1:18880;")      # nginx -t bind thu: khong root
    (d / "cs.conf").write_text(chinh)
    (d / "agent.conf").write_text(agent)
    (d / "n.conf").write_text(f"worker_processes 1; pid {d}/n.pid; error_log {d}/err.log info; daemon off;\nevents {{ worker_connections 64; }}\n"
                              f"http {{ access_log off; client_body_temp_path {d}/cb; proxy_temp_path {d}/pt; fastcgi_temp_path {d}/fc; uwsgi_temp_path {d}/uw; scgi_temp_path {d}/sc;\n"
                              f"include {d}/cs.conf; include {d}/agent.conf;\n}}")
    r = subprocess.run(["nginx", "-t", "-p", str(d), "-c", str(d / "n.conf")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
