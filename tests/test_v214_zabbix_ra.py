"""Ra soat bao mat Zabbix GD1: nginx THAT cong 8448 (conf do core/zabbix.nginx_conf sinh) -> 'web Zabbix' la nginx mo phong anh that (index index.php, .php tra ve thong tin PHP se thay) + auth gia.
Khong can Docker/root. Bo qua neu thieu nginx/openssl."""
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from consolesystem.core import zabbix as Z  # noqa: E402
from test_v214_zabbix import HOST, _cookie, _nhom, app, kho, zb  # noqa: E402,F401
from test_v2011_rdp_phien import ENV  # noqa: E402,F401
from test_v2100_wazuh_chuyen_phien import _dn_mfa  # noqa: E402

pytestmark = pytest.mark.skipif(not (shutil.which("nginx") and shutil.which("openssl")), reason="can nginx + openssl")


def _cong():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _Auth(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    che_do = {"ma": "200"}

    def log_message(self, *a):
        pass

    def do_GET(self):
        ma = int(self.che_do["ma"])
        self.send_response(ma)
        self.send_header("Content-Length", "0")
        if ma == 200:          # giong /_auth-zabbix: khop = cookie nginx dinh chuyen co dung nguoi khong (o day: chua 'BAD' la sai nguoi)
            self.send_header("X-CS-Zb-User", "cs-bob")
            self.send_header("X-CS-Zb-Khop", "0" if "BAD" in self.headers.get("X-CS-Zb-Cookie", "") else "1")
        self.end_headers()


@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    d = str(tmp_path_factory.mktemp("zrig"))
    p_ra, p_auth, p_trong = _cong(), _cong(), _cong()
    os.makedirs(d + "/root/assets")
    for f in ("index.php", "zabbix.php", "api_jsonrpc.php", "setup.php"):
        open(f"{d}/root/{f}", "w").close()
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", d + "/k.pem", "-out", d + "/c.pem", "-days", "1", "-subj", "/CN=x"], check=True, capture_output=True)
    ma = "ab" * 32
    c = Z.nginx_conf(["ssl_certificate %s/c.pem;" % d, "ssl_certificate_key %s/k.pem;" % d], ma)
    c = c.replace("listen 8448 ssl", "listen %d ssl" % p_ra).replace("listen [::]:8448 ssl;\n", "").replace("127.0.0.1:5000", "127.0.0.1:%d" % p_auth).replace("127.0.0.1:%d" % Z.CONG_GOC, "127.0.0.1:%d" % p_trong)
    tam = "".join("%s_temp_path %s/t_%s;\n" % (k, d, k) for k in ("client_body", "proxy", "fastcgi", "uwsgi", "scgi"))
    for k in ("client_body", "proxy", "fastcgi", "uwsgi", "scgi"):
        os.makedirs("%s/t_%s" % (d, k))
    open(d + "/o.conf", "w").write("pid %s/o.pid; error_log %s/o.err; daemon on;\nevents {}\nhttp {\naccess_log off;\n%smap $http_upgrade $connection_upgrade { default upgrade; '' close; }\n"
                                   'map $http_origin $cs_origin_host { default "-"; "" ""; "~^[A-Za-z][A-Za-z0-9+.-]*://(?<h>[^/|]+)$" $h; }\n%s\n}' % (d, d, tam, c))
    # nginx trong anh Zabbix (mo phong): "/" -> index.php; .php -> bao PHP se thay gi
    open(d + "/i.conf", "w").write("""pid %s/i.pid; error_log %s/i.err; daemon on;
events {}
http { access_log off;
%s
server { listen 127.0.0.1:%d; root %s/root; index index.php; set $gate_secret "%s";
  if ($http_x_gate_secret != $gate_secret) { return 403 "no-secret"; }
  location / { try_files $uri $uri/ =404; }
  location ~ [^/]\\.php(/|$) { default_type text/plain; return 200 "PHP script=$uri method=$request_method args=$args user=[$http_x_remote_user] cookie=[$http_cookie] auth=[$http_authorization]"; }
}}""" % (d, d, tam, p_trong, d, ma))
    srv = ThreadingHTTPServer(("127.0.0.1", p_auth), _Auth)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for n in ("i", "o"):
        subprocess.run(["nginx", "-p", d, "-c", "%s/%s.conf" % (d, n)], check=True, capture_output=True)
    time.sleep(0.5)
    yield p_ra
    srv.shutdown()
    for n in ("o", "i"):
        subprocess.run(["nginx", "-p", d, "-c", "%s/%s.conf" % (d, n), "-s", "stop"], capture_output=True)


def _gui(cong, dong, tieu_de=(), than=b"", host="h"):
    s = socket.create_connection(("127.0.0.1", cong), timeout=10)
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    s = ctx.wrap_socket(s)
    h = ["Host: " + host, "Connection: close"] + list(tieu_de) + (["Content-Length: %d" % len(than)] if than else [])
    s.sendall((dong + "\r\n" + "\r\n".join(h) + "\r\n\r\n").encode("latin1") + than)
    buf = b""
    while (x := s.recv(65536)):
        buf += x
    r = buf.decode("latin1")
    return int(re.match(r"HTTP/\S+ (\d+)", r).group(1)), r.partition("\r\n\r\n")[2]


DANG_NHAP = [("GET", "/?name=a&password=b&enter=Sign+in", b""), ("POST", "/", b"name=a&password=b&enter=Sign+in"), ("GET", "//?name=a&password=b&enter=x", b""), ("GET", "/./?enter=guest", b""),
             ("GET", "/x/..?name=a", b""), ("PUT", "/", b""), ("POST", "/index.php", b"name=a"), ("GET", "/index.php?name=a&password=b", b""), ("GET", "//index.php?enter=guest", b""),
             ("GET", "/%69ndex.php?enter=guest", b""), ("GET", "/a/..%2findex.php?enter=guest", b""), ("GET", "/index.php/x.php", b""), ("GET", "/index.php;x", b""),
             ("POST", "/api_jsonrpc.php", b"{}"), ("POST", "//api_jsonrpc.php", b"{}"), ("POST", "/API_JSONRPC.php", b"{}"), ("GET", "/api_jsonrpc.php/x", b""), ("GET", "/a/../api_jsonrpc.php", b""),
             ("GET", "/setup.php", b""), ("GET", "/Setup.php", b""), ("GET", "/conf/zabbix.conf.php", b""), ("GET", "/CONF/zabbix.conf.php", b""), ("GET", "//conf/zabbix.conf.php", b"")]


@pytest.mark.parametrize("pt,duong,than", DANG_NHAP)
def test_moi_cach_viet_duong_dan_vao_dang_nhap_mat_khau_api_setup_deu_bi_chan(rig, pt, duong, than):
    ma, nd = _gui(rig, "%s %s HTTP/1.1" % (pt, duong), ["Content-Type: application/x-www-form-urlencoded"] if than else [], than)
    assert ma == 403 and "PHP script" not in nd, (pt, duong, ma, nd[:80])


def test_duong_vao_hop_le_van_toi_duoc_zabbix_va_url_tuyet_doi_cung_bi_chan(rig):
    for duong in ("/", "/?request=zabbix.php%3Faction%3Ddashboard.view", "/index.php", "/zabbix.php?action=dashboard.view", "/assets/"):
        ma, nd = _gui(rig, "GET %s HTTP/1.1" % duong)
        assert ma in (200, 403, 404) and (ma != 200 or "PHP script" in nd)
    assert _gui(rig, "GET / HTTP/1.1")[0] == 200 and _gui(rig, "GET /zabbix.php?action=x HTTP/1.1")[0] == 200
    assert _gui(rig, "GET https://x/?name=a&password=b HTTP/1.1")[0] == 403          # URL tuyet doi cung vao /


def test_header_gia_bi_ghi_de_va_chi_chuyen_dung_mot_cookie_zbx_session(rig):
    ma, nd = _gui(rig, "GET /zabbix.php HTTP/1.1", ["X-Remote-User: Admin", "x-remote-user: Admin", "X_Remote_User: Admin", "X-Gate-Secret: x", "Authorization: Basic QWRtaW46eA==",
                                                    "Cookie: __Host-cs-session=BI-MAT-CONSOLE; zbx_session=abc"])
    assert ma == 200 and "user=[cs-bob]" in nd and "auth=[]" in nd
    assert "cookie=[zbx_session=abc]" in nd and "CONSOLE" not in nd          # cookie phien Console KHONG duoc chuyen cho Zabbix
    nd = _gui(rig, "GET /zabbix.php HTTP/1.1", ["Cookie: zbx_session=DAU; zbx_session=NGUOI-KHAC"])[1]
    assert "cookie=[zbx_session=DAU]" in nd          # PHP lay cai CUOI: chi chuyen cai Console da kiem
    assert "cookie=[]" in _gui(rig, "GET /zabbix.php HTTP/1.1", ["Cookie: zbx_session=BAD1; x=1"])[1]          # sai nguoi -> bo
    assert "cookie=[]" in _gui(rig, "GET /zabbix.php HTTP/1.1", ["Cookie: a=1; xzbx_session=z"])[1]


def test_auth_loi_bat_ky_deu_dong_cua(rig):
    for ma_auth, mong in (("401", 401), ("403", 403), ("500", 503), ("404", 503), ("302", 503), ("204", 200)):
        _Auth.che_do["ma"] = ma_auth
        assert _gui(rig, "GET /zabbix.php HTTP/1.1")[0] == mong, ma_auth
    _Auth.che_do["ma"] = "200"
    for dong in ("GET /zabbix.php HTTP/1.0", ):
        assert _gui(rig, dong, host="")[0] == 400
    assert _gui(rig, "POST /zabbix.php HTTP/1.1", ["Origin: https://evil.example"], b"a=1")[0] == 403


def test_cong_doc_cookie_do_nginx_chuyen_chu_khong_doc_cookie_goc(app, kho, zb):
    """Flask kiem DUNG cookie nginx se chuyen (X-CS-Zb-Cookie), khong doc Cookie goc: tranh lech first/last-wins."""
    c, _ = _dn_mfa(app, "nv.a", [_nhom(["11"])], HOST)
    s1, s2 = "a" * 32, "b" * 32
    zb.phien[s1], zb.phien[s2] = "cs-nv.a", "cs-nv.khac"

    def hoi(hdr, cookie_goc=""):
        h = {"Host": HOST}
        if hdr is not None:
            h["X-CS-Zb-Cookie"] = hdr
        if cookie_goc:
            c.set_cookie("zbx_session", cookie_goc, domain=HOST)
        return c.get("/_auth-zabbix", headers=h, environ_overrides=ENV).headers.get("X-CS-Zb-Khop")
    assert hoi("zbx_session=" + _cookie(s1)) == "1" and hoi("zbx_session=" + _cookie(s2)) == "0"
    assert hoi("zbx_session=" + _cookie(s2), cookie_goc=_cookie(s1)) == "0"          # Cookie goc hop le cung khong cuu duoc cookie nginx chuyen
    assert hoi("") == "1" and hoi(None) == "1"


def test_lui_ban_thanh_cong_xoa_dump_truoc_nang_cap_khong_de_lot_vao_goi_sao_luu(tmp_path, monkeypatch):
    """data/zabbix/truoc-nang-cap.dump la ban sao CA CSDL: lui ban xong ma de lai thi moi goi sao luu sau do (chup ca data/) chep them mot ban nua."""
    from consolesystem.core import zabbix_quyen as ZQ
    monkeypatch.setattr(Z.DD, "THU_MUC_DU_LIEU", str(tmp_path / "data"))
    monkeypatch.setattr(Z.DD, "GOC", str(tmp_path))
    os.makedirs(tmp_path / "data" / "zabbix" / "web")
    os.makedirs(tmp_path / "zabbix-du-lieu" / "pg")
    (tmp_path / "zabbix-du-lieu" / "pg" / "x").write_text("1")
    for ten in ("_keo_anh", "_ghi_tep_web"):
        monkeypatch.setattr(Z, ten, lambda: (True, ""))
    monkeypatch.setattr(Z.shutil, "which", lambda x: "/usr/bin/" + x)
    monkeypatch.setattr(Z, "_dang_chay", lambda k="web": True)
    monkeypatch.setattr(Z, "_cho_db", lambda han=120: True)
    monkeypatch.setattr(Z, "_dung_container", lambda: None)
    monkeypatch.setattr(Z, "_dat_san_sang", lambda c: None)
    monkeypatch.setattr(Z, "_dump", lambda ra: (open(ra, "w").write("CSDL") and False) or (True, ""))
    monkeypatch.setattr(Z, "_nap_dump", lambda tep: (True, ""))
    monkeypatch.setattr(Z, "_compose_chay", lambda *a, han=1800: type("R", (), {"returncode": 0, "stdout": "", "stderr": ""}))
    Z.ghi_nguyen_tu(Z._tep_compose(), b"compose-cu\n", 0o600)
    kq = iter([(False, "moi khong len"), (True, "")])
    monkeypatch.setattr(ZQ, "cho_va_dong_bo", lambda han: next(kq))
    ok, tb = Z._nang_cap()
    assert not ok and "trả lại bản cũ" in tb
    assert not os.path.exists(os.path.join(Z.dir_du_lieu_lon(), "truoc-nang-cap.dump"))


def test_postgres_doi_mat_khau_ca_tren_loopback_vi_host_network(monkeypatch):
    """initdb mac dinh de 127.0.0.1 = trust; host network thi moi nguoi dung cua may vao duoc CSDL neu nft mat."""
    assert "--auth-host=scram-sha-256" in Z.compose()


def test_pg_cu_con_sot_thi_khong_tu_len_de_khong_xoa_nham_du_lieu_song(tmp_path, monkeypatch):
    monkeypatch.setattr(Z.DD, "THU_MUC_DU_LIEU", str(tmp_path / "data"))
    monkeypatch.setattr(Z.DD, "GOC", str(tmp_path))
    os.makedirs(tmp_path / "data" / "zabbix")
    os.makedirs(tmp_path / "zabbix-du-lieu" / "pg.cu")
    monkeypatch.setattr(Z.shutil, "which", lambda x: "/usr/bin/" + x)
    monkeypatch.setattr(Z, "_keo_anh", lambda: (True, ""))
    monkeypatch.setattr(Z, "_dat_san_sang", lambda c: None)
    monkeypatch.setattr(Z, "_tat_ca_chay", lambda: False)
    monkeypatch.setattr(Z, "_compose_chay", lambda *a, han=1800: pytest.fail("khong duoc chay compose"))
    ok, tb = Z._len()
    assert not ok and "pg.cu" in tb
