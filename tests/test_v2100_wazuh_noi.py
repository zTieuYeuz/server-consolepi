"""wazuh-1 (giai doan 2): NOI Wazuh vao Console (khong can sudo/Docker): RBAC, /_auth-wazuh, menu, nginx THAT, bat/tat/cap nhat (lenh he thong gia), sao luu. Moi diem co doi chung."""
import http.client
import http.server
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import phan_quyen as PQ  # noqa: E402
from consolesystem.core import wazuh as W  # noqa: E402


# ------------------------------------------------------------------------------------------------- RBAC
def test_wazuh_la_chuc_nang_3_muc_khong_mac_dinh_ke_ca_nhom_chi_xem():
    assert ND.CHUC_NANG["wazuh"] == 3 and "wazuh" in ND.KHONG_MAC_DINH
    assert "wazuh" not in ND.quyen_mau("vanhanh")
    assert "wazuh" not in ND.quyen_mau("chixem")          # doi chung: log nhay cam khong tu nhien vao nhom 'Chi xem' tao san
    assert "may-tram" in ND.quyen_mau("chixem")           # (nhom van dung cho chuc nang khac)


def test_bang_quyen_menu_vao_can_wazuh_bat_tat_la_super():
    cho = lambda nc, pt, d: PQ.quyet_dinh(nc, pt, d)[0]      # noqa: E731
    cx, tq, khong = PQ.NguCanh(False, {"wazuh": "xem"}), PQ.NguCanh(False, {"wazuh": "toan"}), PQ.NguCanh(False, {"giam-sat": "toan"})
    assert cho(cx, "GET", "/wazuh-vao") and cho(tq, "GET", "/wazuh-vao") and not cho(khong, "GET", "/wazuh-vao")
    for nc in (cx, tq, khong):                              # bat/tat/cap nhat/lenh agent: chi Super Admin
        for ac in ("bat", "tat", "cap-nhat", "syslog-bat", "lenh-agent"):
            assert not cho(nc, "POST", "/he-thong-dich-vu/wazuh/" + ac)
    assert cho(PQ.NguCanh(True), "POST", "/he-thong-dich-vu/wazuh/bat")


# ------------------------------------------------------------------------------------------------- cua /wazuh/
def _n(quyen=None, super_admin=False, **kw):
    return dict({"nc": PQ.NguCanh(super_admin, quyen or {}), "ten": "an.nguyen", "mfa_da_cai": True}, **kw)


@pytest.fixture()
def san_sang(monkeypatch):
    monkeypatch.setattr(W, "dang_bat", lambda: True)
    monkeypatch.setattr(W, "san_sang", lambda: True)


def test_cua_wazuh_ma_tra_ve(san_sang):
    q = W.quyet_dinh_cong
    assert q(None)[0] == 401 and q(_n(cuc_bo=True))[0] == 401 and q(_n(hong=True))[0] == 401
    assert q(_n({"wazuh": "xem"})) == (200, "cs-an.nguyen", "cs_wazuh_read")          # ten co tien to cs-: khong trung user noi bo cua Wazuh
    assert q(_n({"wazuh": "toan"})) == (200, "cs-an.nguyen", "cs_wazuh_admin")
    assert q(_n({}, True)) == (200, "cs-an.nguyen", "cs_wazuh_admin")
    assert q(_n({"wazuh": "xem"}, ten="kibanaserver"))[1] == "cs-kibanaserver"
    assert q(_n({"giam-sat": "toan"}))[0] == 403                        # co quyen chuc nang khac: khong
    assert q(_n({"wazuh": "xem"}, mfa_da_cai=False))[0] == 403         # khong phai Super Admin PHAI co 2 lop, ke ca chi xem
    assert q(_n({"wazuh": "toan"}, cai_mfa=True))[0] == 403
    assert q(_n({}, True, mfa_da_cai=False))[0] == 200                  # Super Admin khong bat buoc


@pytest.mark.parametrize("ten", ["a b", "a\r\nX-Proxy-Roles: all_access", "a;b", "", "x" * 65])
def test_ten_la_khong_di_vao_header(san_sang, ten):
    assert W.quyet_dinh_cong(_n({"wazuh": "toan"}, ten=ten))[0] == 403


def test_chua_bat_hoac_chua_san_sang_thi_503(monkeypatch):
    monkeypatch.setattr(W, "dang_bat", lambda: False)
    assert W.quyet_dinh_cong(_n({"wazuh": "toan"}))[0] == 503
    monkeypatch.setattr(W, "dang_bat", lambda: True)
    monkeypatch.setattr(W, "san_sang", lambda: False)
    assert W.quyet_dinh_cong(_n({"wazuh": "toan"}))[0] == 503


def test_menu_wazuh_chi_hien_khi_bat(monkeypatch):
    from consolesystem.web import layout as L
    nc = PQ.NguCanh(False, {"wazuh": "xem"})
    tim = lambda: [c[0] for m in L._nav_cho(nc) if m[0] == "nhom" for c in m[3]]      # noqa: E731
    monkeypatch.setattr(W, "dang_bat", lambda: False)
    assert "/wazuh-vao" not in tim()
    monkeypatch.setattr(W, "dang_bat", lambda: True)
    assert "/wazuh-vao" in tim()


def test_nguoi_vao_duoc_doi_quyen_thi_mat_khoi_tap():
    d = {"nguoi_dung": {"u1": {"trang_thai": "hoat_dong", "super_admin": True, "ver": 1}, "u2": {"trang_thai": "khoa", "super_admin": True, "ver": 1}}}
    kq = W.nguoi_vao_duoc(d)
    assert kq == {"u1:1:toan"}


# ------------------------------------------------------------------------------------------------- nginx THAT (nguon rieng cua Wazuh)
MA_HOP_LE = "ab" * 32
CK_CHUYEN = "cd" * 32


class _May(http.server.ThreadingHTTPServer):
    daemon_threads = True


def _chay(handler):
    s = _May(("127.0.0.1", 0), handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


class _Console(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        ck = self.headers.get("Cookie", "")
        ket = []
        if self.path.startswith("/_auth-wazuh-doi"):
            if "?ma=" + MA_HOP_LE in self.headers.get("X-CS-Wz-Uri", ""):
                self.send_response(200)
                self.send_header("X-CS-Wz-Cookie", CK_CHUYEN)
                self.send_header("X-CS-Wz-Giay", "28800")
            else:
                self.send_response(403)
        elif self.path.startswith("/_auth-wazuh"):
            self.server.thay.append(self.headers.get("X-ConsolePi-Local"))
            if "cs=ok" in ck or "cs=admin" in ck or "__Host-cs-wz=" + CK_CHUYEN in ck:
                self.send_response(200)
                self.send_header("X-CS-Wazuh-User", "alice")
                self.send_header("X-CS-Wazuh-Roles", "cs_wazuh_admin" if "cs=admin" in ck else "cs_wazuh_read")
            else:
                self.send_response(403 if "cs=cam" in ck else 401)
        else:
            self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()


class _Dashboard(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        b = json.dumps({"path": self.path, "h": {k.lower(): v for k, v in self.headers.items()}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Set-Cookie", "security_authentication=x; Path=/")
        self.send_header("Content-Security-Policy", "default-src *")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))          # khong doc het than -> dong ket noi som -> nginx 502 that thuong
        self.do_GET()


def _chung_chi(d):
    import datetime
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    k = ec.generate_private_key(ec.SECP256R1())
    ten = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "pi.lan")])
    now = datetime.datetime.now(datetime.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(ten).issuer_name(ten).public_key(k.public_key()).serial_number(1).not_valid_before(now - datetime.timedelta(days=1))
         .not_valid_after(now + datetime.timedelta(days=2)).sign(k, hashes.SHA256()))
    (d / "c.pem").write_bytes(c.public_bytes(serialization.Encoding.PEM))
    (d / "k.pem").write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))


def _cong_trong():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture(scope="module")
def ng(tmp_path_factory):
    """nginx THAT: conf THAT cua repo (config/nginx-console-pi.conf: maps, Origin) + file .http do W.nginx_conf() sinh (CO ten phu), doi cong; Console va Dashboard gia."""
    if not shutil.which("nginx"):
        pytest.skip("khong co nginx")
    d = tmp_path_factory.mktemp("ngwz")
    con, dash = _chay(_Console), _chay(_Dashboard)
    con.thay = []
    p80, pwz = _cong_trong(), _cong_trong()
    for x in ("snip", "gs", "wz"):
        (d / x).mkdir()
    _chung_chi(d)
    ssl = ["ssl_certificate %s/c.pem;" % d, "ssl_certificate_key %s/k.pem;" % d, "ssl_protocols TLSv1.2 TLSv1.3;"]
    snippet = (W.nginx_conf(ssl, "wazuh.example.com", "console.example.com").replace("127.0.0.1:5000", "127.0.0.1:%d" % con.server_port).replace("127.0.0.1:%d" % W.CONG_DASHBOARD, "127.0.0.1:%d" % dash.server_port)
               .replace("listen %d ssl;" % W.CONG_WAZUH_WEB, "listen %d ssl;" % pwz).replace("    listen [::]:%d ssl;\n" % W.CONG_WAZUH_WEB, ""))
    (d / "wz" / "wazuh-nguon.http").write_text(snippet)
    t = open(os.path.join(GOC, "config", "nginx-console-pi.conf"), encoding="utf-8").read()
    t = t.replace("/etc/nginx/console-pi-web-tls/", str(d / "snip") + "/").replace("/etc/nginx/console-pi-giamsat/", str(d / "gs") + "/").replace("/etc/nginx/console-pi-wazuh/", str(d / "wz") + "/")
    t = t.replace("listen 80 default_server;", "listen %d default_server;" % p80).replace("    listen [::]:80 default_server;\n", "").replace("listen 127.0.0.1:8880;", "").replace("127.0.0.1:5000", "127.0.0.1:%d" % con.server_port)
    (d / "cs.conf").write_text(t)
    (d / "n.conf").write_text(f"""{"user root;" if os.geteuid() == 0 else ""} worker_processes 1; pid {d}/n.pid; error_log {d}/err.log info; daemon off;
events {{ worker_connections 64; }}
http {{ access_log off; client_body_temp_path {d}/cb; proxy_temp_path {d}/pt; fastcgi_temp_path {d}/fc; uwsgi_temp_path {d}/uw; scgi_temp_path {d}/sc;
include {d}/cs.conf;
}}""")
    r = subprocess.run(["nginx", "-t", "-p", str(d), "-c", str(d / "n.conf")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr                          # doi chung: conf that cua repo + file .http nap duoc o muc http
    p = subprocess.Popen(["nginx", "-p", str(d), "-c", str(d / "n.conf")], stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", pwz), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield type("NG", (), {"p": pwz, "p80": p80, "con": con})
    p.terminate()
    p.wait(10)
    con.shutdown()
    dash.shutdown()


def _get(ng, path, headers=None, host=None, method="GET", cong=None):
    import ssl as _ssl
    c = http.client.HTTPSConnection("127.0.0.1", cong or ng.p, timeout=5, context=_ssl._create_unverified_context())
    h = {"Host": host or "pi.lan:%d" % ng.p}
    h.update(headers or {})
    c.request(method, path, headers=h)
    r = c.getresponse()
    return r.status, {k.lower(): v for k, v in r.getheaders()}, r.read().decode()


def test_nginx_chua_dang_nhap_thi_trang_dang_nhap_trong_khung_khong_toi_wazuh(ng):
    st, h, b = _get(ng, "/app/home")
    assert st == 401 and 'target="_top"' not in b and "F5" in b and h["cache-control"] == "no-store"      # khung (sandbox) khong bam duoc lien ket sang Console: chi huong dan tai lai trang
    assert h["content-security-policy"] == "frame-ancestors https://pi.lan http://pi.lan"                      # trang loi cung chi duoc nhung boi Console


def test_nginx_khong_quyen_403(ng):
    st, _, b = _get(ng, "/", {"Cookie": "cs=cam"})
    assert st == 403 and "quyền" in b


def test_nginx_ghi_de_header_nguoi_dung_va_cat_cookie_console(ng):
    st, h, b = _get(ng, "/app/home?x=1", {"Cookie": "cs=ok; session=PHIEN-CONSOLE; __Host-cs-session=PHIEN-HTTPS; session=lap; other=1; security_authentication=SA; wz-token=T1; wz-user=u%2Fx; wz-api=default; wz-evil=1; xwz-token=2; __Host-cs-wz=" + CK_CHUYEN,
                                          "x-proxy-user": "admin", "x-proxy-roles": "all_access", "X_Proxy_Roles": "all_access", "Authorization": "Basic YWRtaW46YWRtaW4="})
    assert st == 200
    r = json.loads(b)
    assert r["path"] == "/app/home?x=1"                                    # o goc cua nguon rieng: khong con basePath /wazuh
    assert r["h"]["x-proxy-user"] == "alice" and r["h"]["x-proxy-roles"] == "cs_wazuh_read"      # header client gui bi ghi de
    assert "x_proxy_roles" not in r["h"]
    qua = sorted(x.strip() for x in r["h"].get("cookie", "").split(";") if x)
    assert qua == sorted(["security_authentication=SA", "wz-token=T1", "wz-user=u%2Fx", "wz-api=default"])      # cookie phien Console + cookie chuyen phien KHONG toi Wazuh
    assert "authorization" not in r["h"] or r["h"]["authorization"] == ""
    assert h["set-cookie"] == "security_authentication=x; Path=/"          # cookie cua Wazuh giu nguyen
    csp = h["content-security-policy"]
    assert "default-src 'self'" in csp and "'unsafe-eval'" in csp and "*" not in csp.replace("'self'", "")
    assert "frame-ancestors https://pi.lan http://pi.lan" in csp           # chi dung nguon Console (cung host), khong 'self' cua Wazuh, khong *
    assert "x-frame-options" not in h and h["x-content-type-options"] == "nosniff"


def test_nginx_chi_khung_iframe_cung_mien_goc_duoc_khai_bao_same_origin_cho_dashboard(ng):
    """Dashboard 5.0 chan Sec-Fetch-Site same-site/cross-site (tru navigate+document): chi dieu huong IFRAME same-site tu Console duoc sua thanh same-origin; moi thu khac giu nguyen."""
    ok = {"Cookie": "cs=ok"}
    sfs = lambda h: json.loads(_get(ng, "/", dict(ok, **h))[2])["h"].get("sec-fetch-site")      # noqa: E731
    assert sfs({"Sec-Fetch-Dest": "iframe", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Site": "same-site"}) == "same-origin"
    assert sfs({"Sec-Fetch-Dest": "iframe", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Site": "cross-site"}) == "cross-site"      # trang cua mien khac nhung Wazuh: van bi Dashboard chan
    assert sfs({"Sec-Fetch-Dest": "image", "Sec-Fetch-Mode": "no-cors", "Sec-Fetch-Site": "same-site"}) == "same-site"      # <img>/script/fetch tu cong khac cung may: van bi Dashboard chan
    assert sfs({"Sec-Fetch-Dest": "empty", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Site": "same-site"}) == "same-site"
    assert sfs({"Sec-Fetch-Dest": "iframe", "Sec-Fetch-Mode": "nested-navigate", "Sec-Fetch-Site": "same-site"}) == "same-site"
    assert sfs({}) is None


def test_nginx_khong_bao_gio_bao_console_la_man_hinh_cuc_bo(ng):
    ng.con.thay.clear()
    _get(ng, "/", {"Cookie": "cs=ok", "X-ConsolePi-Local": "1"})
    assert ng.con.thay and set(ng.con.thay) <= {None, ""}                  # header do client gui khong toi Console; nginx dat rong


def test_nginx_origin_khac_host_cong_bi_chan(ng):
    ok = {"Cookie": "cs=ok"}
    assert _get(ng, "/", dict(ok, Origin="https://pi.lan:%d" % ng.p))[0] == 200            # dung host:cong (Origin co ca cong: so voi $http_host, khong phai $host)
    assert _get(ng, "/", dict(ok, Origin="https://pi.lan"))[0] == 403                      # cung host KHAC cong (chinh trang Console cong 443)
    assert _get(ng, "/", dict(ok, Origin="null"))[0] == 403
    assert _get(ng, "/x", dict(ok, Origin="https://evil.example"), method="POST")[0] == 403


def test_nginx_header_client_van_bi_xoa_khi_con_cookie_sai(ng):
    st, _, _ = _get(ng, "/", {"Cookie": "cs=no", "x-proxy-user": "admin", "x-proxy-roles": "all_access"})
    assert st != 200                                                       # khong qua cua thi khong toi Wazuh


def test_nginx_chuyen_phien_ten_phu_doi_ma_lay_cookie_rieng(ng):
    ten = "wazuh.example.com:%d" % ng.p
    khung = {"Sec-Fetch-Dest": "iframe", "Sec-Fetch-Site": "same-site"}
    for sai in ({}, {"Sec-Fetch-Dest": "document", "Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Dest": "document", "Sec-Fetch-Site": "none"},      # lien ket / go dia chi
                {"Sec-Fetch-Dest": "iframe", "Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Dest": "iframe", "Sec-Fetch-Site": "same-origin"}):
        assert _get(ng, "/_cs/chuyen?ma=" + MA_HOP_LE, sai, host=ten)[0] == 403, sai          # chong 'dang nhap ho': ma khong dung duoc ngoai khung Console
    st, h, _ = _get(ng, "/_cs/chuyen?ma=" + MA_HOP_LE, khung, host=ten)
    assert st == 302 and h["location"] == "/app/wz-home"          # tuong doi: qua Cloudflare khong duoc them :8446
    ck = h["set-cookie"]
    assert ck.startswith("__Host-cs-wz=" + CK_CHUYEN) and all(x in ck for x in ("Path=/", "Secure", "HttpOnly", "SameSite=Lax", "Max-Age=28800")) and "Domain" not in ck
    assert _get(ng, "/_cs/chuyen?ma=sai", khung, host=ten)[0] == 403 and _get(ng, "/_cs/chuyen", khung, host=ten)[0] == 403
    st, h, b = _get(ng, "/app/x", {"Cookie": "__Host-cs-wz=" + CK_CHUYEN}, host=ten)          # co cookie chuyen: auth_request cua Console van hoi MOI lan
    assert st == 200 and "__Host-cs-wz" not in json.loads(b)["h"].get("cookie", "")
    assert "frame-ancestors https://console.example.com;" in h["content-security-policy"] + ";" and "pi.lan" not in h["content-security-policy"]
    assert _get(ng, "/app/x", {"Cookie": "__Host-cs-wz=" + "00" * 32}, host=ten)[0] == 401
    st, _, b = _get(ng, "/", host=ten)
    assert st == 401 and "<a " not in b and "F5" in b          # het phien -> huong dan tai lai trang Console (lien ket trong khung khong bam duoc)


def test_nginx_khong_co_ten_phu_thi_khong_co_duong_chuyen_phien():
    c = W.nginx_conf(["ssl_certificate /x/c.pem;"])
    assert "_cs/chuyen" not in c and "_cs_wz_doi" not in c and "listen 8446 ssl;" in c and "listen [::]:8446 ssl;" in c
    for dong in ("ssl_certificate /x; include /etc/passwd;", "ssl_certificate /x }", ""):
        with pytest.raises(ValueError):
            W.nginx_conf([dong])
    with pytest.raises(ValueError):
        W.nginx_conf(["ssl_certificate /x/c.pem;"], "wazuh.example.com\" { }", "console.example.com")


# ------------------------------------------------------------------------------------------------- bat / tat / cap nhat (lenh he thong gia)
@pytest.fixture()
def may(tmp_path, monkeypatch):
    """Thu muc du lieu gia + _chay ghi lai. Khong dung root/Docker/nft that."""
    monkeypatch.setattr(W.DD, "THU_MUC_DU_LIEU", str(tmp_path / "data"))
    monkeypatch.setattr(W.DD, "GOC", str(tmp_path))
    monkeypatch.setattr(W.DD, "BO_CUC_MOI", True)
    os.makedirs(tmp_path / "data")
    log = []

    class R:
        returncode, stdout, stderr = 0, "", ""

    def chay(lenh, **kw):
        log.append(list(lenh))
        r = R()
        if "ps" in lenh and "--format" in lenh:
            r.stdout = "\n".join(json.dumps({"Service": s, "Health": "healthy"}) for s in ("a", "b", "c"))
        return r
    monkeypatch.setattr(W, "_chay", chay)
    monkeypatch.setattr(W, "FILE_NGINX", str(tmp_path / "wazuh-nguon.http"))
    monkeypatch.setattr(W, "FILE_NGINX_CU", str(tmp_path / "wazuh.conf"))
    monkeypatch.setattr(W, "DIR_NGINX", str(tmp_path))
    monkeypatch.setattr(W, "ssl_cua_console", lambda duong=None: ["ssl_certificate /x/c.pem;", "ssl_certificate_key /x/k.pem;"])
    monkeypatch.setattr(W, "_cong_nghe", lambda cong, cho=8.0: True)
    monkeypatch.setattr(W.time, "sleep", lambda s: None)
    monkeypatch.setattr(W, "nap_tuong_lua", lambda *a, **k: (True, ""))
    monkeypatch.setattr(W, "ap_dang_nhap_mot_lan", lambda: (True, ""))
    monkeypatch.setattr(W, "ap_luat_api", lambda: (True, ""))
    monkeypatch.setattr(W, "go_tuong_lua", lambda: (log.append(["nft-go"]), (True, ""))[1])
    monkeypatch.setattr(W, "_lenh_compose", lambda a: ["dc"] + list(a))
    monkeypatch.setattr(W.os, "geteuid", lambda: 0)
    return tmp_path, log


def test_daemon_json_tat_iptables_va_di_truoc_khi_cai_docker():
    d = json.loads(W.docker_json())
    assert d["iptables"] is False and d["ip6tables"] is False and d["ip-masq"] is False and d["ip-forward"] is False and d["bridge"] == "none"
    nhan = [n for n, _ in W._buoc_bat()]
    assert nhan.index("Ghi cấu hình Docker (không đụng tường lửa)") < nhan.index("Cài Docker") < nhan.index("Khởi động Wazuh")
    assert nhan.index("Nạp luật tường lửa riêng của Wazuh") < nhan.index("Khởi động Wazuh")      # nft + slice truoc khi chay container
    assert nhan.index("Cấu hình máy (sysctl, slice)") < nhan.index("Nạp luật tường lửa riêng của Wazuh")


@pytest.mark.parametrize("co,can", [({"docker-cli"}, ["docker.io", "docker-compose", "docker-cli"]), ({"docker-compose-v2"}, ["docker.io", "docker-compose-v2"])])
def test_cai_docker_tren_may_sach_chua_co_lenh_docker(may, monkeypatch, co, can):
    """Debian 13 (docker-cli la goi rieng) va Ubuntu. May sach: khong duoc goi lenh docker (FileNotFoundError)."""
    from types import SimpleNamespace as NS
    cai = []

    def chay(lenh, **kw):
        if lenh[0] == "docker":
            raise FileNotFoundError("docker")
        if lenh[0] == "apt-cache":
            return NS(returncode=0, stderr="", stdout="%s:\n  Installed: (none)\n  Candidate: %s\n" % (lenh[2], "1.0" if lenh[2] in co else "(none)"))
        cai.append(lenh)
        return NS(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(W, "_chay", chay)
    monkeypatch.setattr(W.shutil, "which", lambda t: None)
    buoc = dict(W._buoc_bat())
    assert buoc["Cài Docker"]() == (True, "") and cai[0] == ["apt-get", "update"] and cai[1][cai[1].index("--no-install-recommends") + 1:] == can


def test_trang_dang_xu_ly_tu_tai_lai_ve_trang_tong_quan(may):
    """Trang nay tra loi POST /he-thong-dich-vu/wazuh/<viec>: refresh khong co url= se GET dung duong POST do -> chuyen huong vong."""
    from consolesystem.features.settings import wazuh_trang as WT
    W._ghi_tien_do("Syslog: x", 40)
    assert 'content="5;url=/he-thong-dich-vu?tab=wazuh"' in WT.the()


def test_bat_nen_loi_o_buoc_nao_dung_ngay_va_bao_ro(may):
    tmp, log = may
    ds = [("b1", lambda: (True, "")), ("b2", lambda: (False, "hong roi")), ("b3", lambda: (log.append("KHONG DUOC CHAY"), (True, ""))[1])]
    assert not W.bat_nen(ds)
    td = W.doc_tien_do()
    assert td["xong"] and not td["ok"] and td["buoc"] == "b2" and "hong roi" in td["tb"]
    assert "KHONG DUOC CHAY" not in log and not W.dang_bat()
    assert not os.path.exists(W.FILE_NGINX)                                # chua len nginx khi chua khoe


def test_bat_nen_xong_thi_ghi_nginx_va_co_bat(may):
    tmp, log = may
    assert W.bat_nen([("b1", lambda: (True, ""))])
    assert W.dang_bat() and os.path.isfile(W.FILE_NGINX) and W.doc_tien_do()["ok"]
    assert ["nginx", "-t"] in log


def test_nginx_t_hong_thi_go_conf_va_khong_bat(may, monkeypatch):
    tmp, log = may
    goc = W._chay

    def chay(lenh, **kw):
        r = goc(lenh, **kw)
        if lenh == ["nginx", "-t"]:
            r.returncode, r.stderr = 1, "loi cu phap"
        return r
    monkeypatch.setattr(W, "_chay", chay)
    assert not W.bat_nen([("b1", lambda: (True, ""))])
    assert not os.path.exists(W.FILE_NGINX) and not W.dang_bat()


def test_tat_dung_han_khong_xoa_du_lieu(may):
    tmp, log = may
    W.bat_nen([("b1", lambda: (True, ""))])
    os.makedirs(W.dir_du_lieu(), exist_ok=True)
    (tmp / "data" / "wazuh" / "docker-compose.yml").write_text("x")
    keep = tmp / "data" / "wazuh" / "volumes" / "etc"
    keep.mkdir(parents=True)
    (keep / "client.keys").write_text("khoa-agent")
    ok, tb = W.tat()
    assert ok and not W.dang_bat() and not os.path.exists(W.FILE_NGINX)
    assert ["dc", "down"] in log and not any("-v" in c or "--volumes" in c for c in log if c and c[0] == "dc")      # khong bao gio xoa volume
    assert (keep / "client.keys").read_text() == "khoa-agent" and ["nft-go"] in log


def test_tat_container_khong_dung_duoc_thi_giu_luat_tuong_lua(may, monkeypatch):
    tmp, log = may
    os.makedirs(W.dir_du_lieu(), exist_ok=True)
    (tmp / "data" / "wazuh" / "docker-compose.yml").write_text("x")
    goc = W._chay
    monkeypatch.setattr(W, "_chay", lambda l, **k: (lambda r: (setattr(r, "returncode", 1), r)[1] if l[:2] == ["dc", "down"] else r)(goc(l, **k)))
    ok, tb = W.tat()
    assert not ok and ["nft-go"] not in log


# ------------------------------------------------------------------------------------------------- cap nhat
def _rel(*ban, pre=()):
    return json.dumps([{"tag_name": "v" + b, "prerelease": b in pre} for b in ban])


def test_ban_moi_nhat_chi_on_dinh_cung_major_va_lon_hon():
    assert W.ban_moi_nhat(_rel("5.0.1", "5.1.0", "5.2.0-rc1" if False else "5.1.2", "4.14.11", "6.0.0", pre=("5.1.2",)), "5.0.0") == "5.1.0"
    assert W.ban_moi_nhat(_rel("4.14.11", "5.0.0"), "4.13.0") == "4.14.11"          # 4.x khong bi keo len 5.x (khong ho tro nang tai cho)
    assert W.ban_moi_nhat(_rel("5.0.0"), "5.0.0") is None and W.ban_moi_nhat("rac", "5.0.0") is None and W.ban_moi_nhat(_rel("5.0.1"), "x") is None


def _cu(may, ban="5.0.0"):
    tmp, log = may
    os.makedirs(W.dir_du_lieu(), exist_ok=True)
    (tmp / "data" / "wazuh" / "docker-compose.yml").write_text(W.compose(ban))
    return log


def test_cap_nhat_thanh_cong_doi_ca_3_khoi(may):
    log = _cu(may)
    ok, tb = W.cap_nhat("5.0.1", ghi_sao=lambda: log.append(["sao"]))
    c = open(os.path.join(W.dir_du_lieu(), "docker-compose.yml")).read()
    assert ok and W.ban_dang_chay() == "5.0.1" and W.san_sang()          # co san-sang duoc ghi lai sau cap nhat (khong thi /wazuh/ 503 mai)
    for khoi in ("manager", "indexer", "dashboard"):
        assert "wazuh/wazuh-%s:5.0.1" % khoi in c and ":5.0.0" not in c
    assert log.index(["sao"]) < log.index(["dc", "down"]) and ["dc", "up", "-d"] in log      # luu cau hinh TRUOC khi doi
    assert not any("-v" in x for x in log if x and x[0] == "dc")


def test_cap_nhat_khong_khoe_thi_quay_ve_ban_cu_giu_du_lieu(may, monkeypatch):
    log = _cu(may)
    goc = W._chay

    def chay(lenh, **kw):
        r = goc(lenh, **kw)
        if "ps" in lenh and "5.0.1" in open(os.path.join(W.dir_du_lieu(), "docker-compose.yml")).read():
            r.stdout = json.dumps({"Service": "a", "Health": "unhealthy"})
        return r
    monkeypatch.setattr(W, "_chay", chay)
    monkeypatch.setattr(W.time, "time", iter(range(0, 10_000, 400)).__next__)       # het han 15 phut nhanh
    ok, tb = W.cap_nhat("5.0.1", ghi_sao=lambda: None)
    assert not ok and "quay về 5.0.0" in tb and W.ban_dang_chay() == "5.0.0"
    assert log[-1] == ["dc", "up", "-d"]


def test_cap_nhat_tu_choi_nhay_major_va_ban_la(may):
    _cu(may, "4.14.11")
    assert not W.cap_nhat("5.0.0")[0] and not W.cap_nhat("5.0.0; rm")[0]


# ------------------------------------------------------------------------------------------------- syslog, token, sao luu
def test_syslog_dai_xau_bi_tu_choi_truoc_khi_cham_nft(may, monkeypatch):
    called = []
    monkeypatch.setattr(W, "nap_tuong_lua", lambda *a: called.append(a) or (True, ""))
    assert not W.dat_syslog(True, "0.0.0.0/0")[0] and not W.dat_syslog(True, "x; flush ruleset")[0] and not called
    assert W.doc_syslog() == (False, None)


def test_syslog_bat_luu_va_nap_nft_loi_thi_khong_luu(may, monkeypatch):
    W.bat_nen([("b", lambda: (True, ""))])
    monkeypatch.setattr(W, "_syslog_nen", lambda bat: None)
    assert W.dat_syslog(True, "10.1.0.0/16")[0] and W.doc_syslog() == (True, "10.1.0.0/16")
    monkeypatch.setattr(W, "nap_tuong_lua", lambda *a: (False, "nft hong"))
    assert not W.dat_syslog(False)[0] and W.doc_syslog() == (True, "10.1.0.0/16")     # nap loi: trang thai cu giu nguyen
    open(W._file_syslog(), "w").write('{"bat": true, "dai_ip": "0.0.0.0/0"}')
    assert W.doc_syslog() == (False, None)                                          # tep sua tay thanh dai nguy hiem -> tat


def test_token_agent_hoi_manager_qua_ca_cua_may_va_kiem_ten(may, tmp_path):
    if not shutil.which("openssl"):
        pytest.skip("khong co openssl")
    os.makedirs(W.dir_bi_mat() + "/certs", exist_ok=True)
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(tmp_path / "k"), "-out", W.dir_bi_mat() + "/certs/root-ca.pem", "-subj", "/CN=ca", "-days", "2"],
                   check=True, capture_output=True)
    goi = []

    class P:
        def __init__(s, b):
            s.b = b

        def read(s):
            return s.b

    def mo(req, timeout, context):
        goi.append((req.full_url, context.check_hostname, context.verify_mode))
        return P(b"JWT" if "authenticate" in req.full_url else json.dumps({"data": {"token": "T" * 40}}).encode())
    assert W.tao_token_agent("192.168.1.10", "mk", mo) == ("T" * 40, "")
    assert all(u.startswith("https://127.0.0.1:55000/") and ch and vm.name == "CERT_REQUIRED" for u, ch, vm in goi)      # kiem chuoi CA va ten: khong tat kiem tra TLS
    assert W.tao_token_agent("khong-phai-ip", "mk", mo)[0] is None


def test_sao_luu_gom_cau_hinh_khong_gom_indexer(may):
    from consolesystem.features.backup import saoluu as SL
    tmp, _ = may
    for p in ("data/wazuh/volumes/etc", "secrets/wazuh", "wazuh-du-lieu/indexer"):
        os.makedirs(tmp / p)
    (tmp / "data/wazuh/volumes/etc/client.keys").write_text("k")
    (tmp / "secrets/wazuh/bi-mat.json").write_text("{}")
    (tmp / "wazuh-du-lieu/indexer/chi-muc").write_text("rat-lon")
    files, _ = SL.liet_ke(str(tmp), "cauhinh")
    assert "data/wazuh/volumes/etc/client.keys" in files and "secrets/wazuh/bi-mat.json" in files
    assert not any("wazuh-du-lieu" in k for k in files)


def test_console_khong_con_chot_referer_wazuh_va_duong_wazuh_tren_443():
    """W1/W10: Wazuh o nguon rieng -> bo chot Referer (vuot duoc bang no-referrer) va loi 403 trong khung; khong con location /wazuh/ trong server 443."""
    from consolesystem.web import header_bao_mat as HB
    from flask import Flask
    a = Flask(__name__)
    HB.dang_ky(a)
    a.add_url_rule("/x", "x", lambda: "ok", methods=["GET", "POST"])
    c = a.test_client()
    assert c.get("/x", headers={"Referer": "https://pi.lan/wazuh/app/home"}).status_code == 200 and c.get("/login", headers={"Referer": "https://pi.lan/wazuh/app/home"}).status_code != 403
    assert not hasattr(HB, "_chan_tu_trang_wazuh")
    chinh = open(os.path.join(GOC, "config", "nginx-console-pi.conf"), encoding="utf-8").read()
    assert "location /wazuh/" not in chinh and "console-pi-wazuh/*.conf" not in chinh and "console-pi-wazuh/*.http;" in chinh
    assert chinh.index("console-pi-wazuh/*.http;") < chinh.index("\nserver {")          # include o muc http, TRUOC khoi server 443
    assert "/wazuh/" not in W.nginx_conf(["ssl_certificate /x/c.pem;"]).replace("# Console System - Wazuh", "")


def test_sysctl_hong_thi_buoc_cau_hinh_may_bao_loi(may, monkeypatch):
    goc = W._chay

    def chay(lenh, **kw):
        r = goc(lenh, **kw)
        if lenh[0] == "sysctl":
            r.returncode, r.stderr = 1, "khong ghi duoc"
        return r
    monkeypatch.setattr(W, "_chay", chay)
    monkeypatch.setattr(W, "FILE_SYSCTL", str(may[0] / "s.conf"))
    monkeypatch.setattr(W, "DICH_VU_SLICE_FILE", str(may[0] / "x.slice"))
    monkeypatch.setattr(W, "DIR_UU_TIEN", str(may[0]) + "/uutien-%s.d")
    nhan = dict((n, f) for n, f in W._buoc_bat())
    ok, tb = nhan["Cấu hình máy (sysctl, slice)"]()
    assert not ok and "sysctl" in tb


def test_tat_nginx_reload_hong_thi_khong_bao_da_tat(may, monkeypatch):
    goc = W._chay
    monkeypatch.setattr(W, "_chay", lambda l, **k: (lambda r: (setattr(r, "returncode", 1), r)[1] if l[:3] == ["systemctl", "reload", "nginx"] else r)(goc(l, **k)))
    ok, tb = W.tat()
    assert not ok and "nginx" in tb


def test_ngoai_le_ngoai_vong_buoc_van_ghi_tien_do_loi(may, monkeypatch):
    monkeypatch.setattr(W, "_ghi_nginx", lambda: 1 / 0)
    assert not W.bat_nen([("b", lambda: (True, ""))])
    td = W.doc_tien_do()
    assert td["xong"] and not td["ok"] and not W.dang_bat()


def test_cap_nhat_down_hong_thi_giu_nguyen_va_bo_co_san_sang(may, monkeypatch):
    log = _cu(may)
    open(os.path.join(W.DD.THU_MUC_DU_LIEU, "wazuh.san-sang"), "w").write("1")
    goc = W._chay
    monkeypatch.setattr(W, "_chay", lambda l, **k: (lambda r: (setattr(r, "returncode", 1), r)[1] if l[:2] == ["dc", "down"] else r)(goc(l, **k)))
    ok, tb = W.cap_nhat("5.0.1", ghi_sao=lambda: None)
    assert not ok and W.ban_dang_chay() == "5.0.0" and not W.san_sang()


def test_tat_khi_dang_bat_nen_thi_tu_choi(may):
    assert W._KHOA_JOB.acquire(blocking=False)
    try:
        ok, tb = W.tat()
    finally:
        W._KHOA_JOB.release()
    assert not ok and "đợi" in tb


def test_cap_nhat_het_gio_o_pull_van_quay_ve_ban_cu(may, monkeypatch):
    _cu(may)
    goc = W._chay

    def chay(lenh, **kw):
        if "pull" in lenh:
            raise subprocess.TimeoutExpired(lenh, 1)
        return goc(lenh, **kw)
    monkeypatch.setattr(W, "_chay", chay)
    ok, tb = W.cap_nhat("5.0.1", ghi_sao=lambda: None)
    assert not ok and W.ban_dang_chay() == "5.0.0"


def test_khoi_phuc_khi_wazuh_tat_khong_tu_bat_container(may):
    tmp, log = may
    _cu(may)
    assert not W.dang_bat()
    assert W.sau_khoi_phuc(True) == [] and ["dc", "up", "-d"] not in log


@pytest.mark.parametrize("ck,mong", [("cs=ok; wz-token=T1", "wz-token=T1"), ("cs=ok; session=S", None), ("cs=ok; wz-api=a; wz-user=b", "wz-user=b; wz-api=a")])
def test_nginx_noi_cookie_wazuh_sach(ng, ck, mong):
    st, _, b = _get(ng, "/wazuh/app/home", {"Cookie": ck})
    assert st == 200 and json.loads(b)["h"].get("cookie") == mong


# ------------------------------------------------------------------------------------------------- syslog switch: rsyslog + agent cuc bo (wazuh-2)
def test_syslog_conf_rsyslog_va_ossec():
    from consolesystem.core import wazuh_syslog as SL
    r, o = SL.rsyslog_conf(), SL.ossec_conf()
    assert 'type="imudp" port="514"' in r and 'type="imtcp" port="514"' in r and "%fromhost-ip%" in r and 'net.enableDNS="off"' in r
    assert "switch-%$year%-%$month%-%$day%.log" in r and "<%PRI%>" in r                      # ten tep khop localfile cua agent
    assert "CHANGE_AGENT_NAME" in o and "CHANGE_MANAGER_ENDPOINT" in o                       # entrypoint cua anh agent dien tu token
    assert "<log_format>syslog</log_format>" in o and "/var/syslog-in/switch-%Y-%m-%d.log" in o and "syscheck" not in o


def test_compose_co_2_dich_vu_syslog_profile_va_han_che():
    c = W.compose("5.0.0", "1g", {"agent": "sha256:" + "e" * 64, "rsyslog": "sha256:" + "f" * 64})
    assert c.count('profiles: ["syslog"]') == 2
    assert "rsyslog/rsyslog-collector:2026-10@sha256:" + "f" * 64 in c and "wazuh/wazuh-agent:5.0.0@sha256:" + "e" * 64 in c
    rx = c.split("  syslog.rsyslog:")[1].split("  syslog.agent:")[0]
    assert "network_mode: host" in rx and "cgroup_parent: " + W.SLICE in rx and "cap_drop: [ALL]" in rx and "no-new-privileges" in rx and "read_only: true" in rx
    assert "/etc/rsyslog.conf:ro" in rx and "ports:" not in c
    ag = c.split("  syslog.agent:")[1].split("\nsecrets:")[0]
    assert "cgroup_parent: " + W.SLICE in ag and "required: false" in ag and "/var/syslog-in:ro" in ag and "WAZUH_AGENT_NAME=console-syslog" in ag
    # tmpfs phu data_tmp lam anh agent mat internal_options.conf -> wazuh-execd thoat ngay (loi that tren may .33, tai hien tren .31)
    assert "/var/ossec/data_tmp" not in [t.split(":")[0] for t in ag.split("tmpfs: [")[1].split("]")[0].replace('"', "").split(", ")]
    assert W._tat_ca_khoe("\n".join(json.dumps(x) for x in ({"Service": "wazuh.manager", "Health": "healthy"}, {"Service": "wazuh.indexer", "Health": "healthy"},
                                                              {"Service": "wazuh.dashboard", "Health": "healthy"}, {"Service": "syslog.rsyslog", "Health": ""})))      # syslog khong lam hong "khoe"
    try:
        import yaml
    except ImportError:
        return
    d = yaml.safe_load(c)
    assert set(d["services"]) == {"wazuh.manager", "wazuh.indexer", "wazuh.dashboard", "syslog.rsyslog", "syslog.agent"}


def test_lenh_compose_down_luon_kem_profile_syslog_up_thi_khong():
    d = W._lenh_compose(["down"])
    assert d[-3:] == ["--profile", "syslog", "down"]
    assert "--profile" not in W._lenh_compose(["up", "-d"]) and "--profile" in W._lenh_compose(["up", "-d", "syslog.agent"], syslog=True)


def _sl_fake(monkeypatch, tmp_path, log, loi_o=None):
    from consolesystem.core import wazuh_syslog as SL
    monkeypatch.setattr(W, "ban_dang_chay", lambda: "5.0.0")
    monkeypatch.setattr(W, "ghi_compose", lambda *a, **k: log.append(["ghi_compose"]))
    monkeypatch.setattr(W, "ghim_digest", lambda v: {})
    monkeypatch.setattr(W, "_lenh_compose", lambda a, syslog=False: ["dc"] + list(a) + (["+syslog"] if syslog else []))
    monkeypatch.setattr(W, "tao_token_agent", lambda ip, pw, han="24h": ("T" * 40, ""))
    monkeypatch.setattr(W, "tao_nhom_agent", lambda ten, pw: (True, ""))
    monkeypatch.setattr(W, "bao_dam_bi_mat", lambda: {"WAZUH_MANAGER_API_PASSWORD": "x"})
    monkeypatch.setattr(SL, "cho_agent_ket_noi", lambda han=180: loi_o != "ket_noi")

    class R:
        returncode, stdout, stderr = 0, "", ""

    def chay(l, **k):
        log.append(list(l))
        r = R()
        if loi_o and loi_o in l:
            r.returncode = 1
        return r
    monkeypatch.setattr(W, "_chay", chay)
    monkeypatch.setattr(W, "_ghi_tien_do", lambda *a, **k: None)
    return SL


def test_bat_bo_nhan_thu_tu_va_token_600(may, monkeypatch):
    tmp, _ = may
    log = []
    SL = _sl_fake(monkeypatch, tmp, log)
    ok, tb = SL.bat_bo_nhan()
    assert ok, tb
    lenh = [x for x in log if x and x[0] == "dc"]
    assert lenh[0][:2] == ["dc", "pull"] and lenh[1][:3] == ["dc", "up", "-d"] and "syslog.agent" in lenh[1] and "+syslog" in lenh[1]
    assert (os.stat(SL.tep_token()).st_mode & 0o777) == 0o600 and open(SL.tep_token()).read().startswith("WAZUH_ENROLLMENT_TOKEN=TTTT")
    assert os.path.exists(os.path.join(SL.dir_cau_hinh(), "rsyslog.conf")) and os.path.exists(os.path.join(SL.dir_cau_hinh(), "ossec.conf"))


@pytest.mark.parametrize("loi_o", ["pull", "up", "ket_noi"])
def test_bat_bo_nhan_loi_thi_bao_buoc_nao(may, monkeypatch, loi_o):
    tmp, _ = may
    SL = _sl_fake(monkeypatch, tmp, [], loi_o)
    ok, tb = SL.bat_bo_nhan()
    assert not ok and ("Chờ agent" in tb if loi_o == "ket_noi" else ("Tải ảnh" in tb if loi_o == "pull" else "Khởi động" in tb))


def test_syslog_nen_that_bai_thi_thu_hoi_cong_514(may, monkeypatch):
    from consolesystem.core import wazuh_syslog as SL
    log = []
    monkeypatch.setattr(SL, "bat_bo_nhan", lambda: (False, "hong"))
    monkeypatch.setattr(SL, "tat_bo_nhan", lambda: (log.append("tat"), (True, ""))[1])
    monkeypatch.setattr(W, "nap_tuong_lua", lambda *a: (log.append(("nft",) + a), (True, ""))[1])
    ghi = []
    monkeypatch.setattr(W, "_ghi_tien_do", lambda *a, **k: ghi.append((a, k)))
    ghi_nguyen_tu = W.ghi_nguyen_tu
    ghi_nguyen_tu(W._file_syslog(), b'{"bat": true, "dai_ip": "10.1.0.0/16"}', 0o644)
    W._syslog_nen(True)
    assert W.doc_syslog() == (False, None) and "tat" in log and ("nft", False, None) in log
    assert ghi[-1][1]["ok"] is False and "hong" in ghi[-1][1]["tb"]


def test_agent_khong_ket_noi_thi_giu_log_che_token(may, monkeypatch):
    from types import SimpleNamespace as NS
    from consolesystem.core import wazuh_syslog as SL
    os.makedirs(W.dir_bi_mat(), exist_ok=True)
    os.makedirs(W.dir_du_lieu_lon(), exist_ok=True)
    with open(SL.tep_token(), "w") as f:
        f.write("WAZUH_ENROLLMENT_TOKEN=abc==\n")
    monkeypatch.setattr(SL, "cho_agent_ket_noi", lambda: False)
    monkeypatch.setattr(W, "_chay", lambda *a, **k: NS(returncode=0, stdout="dung abc== de ghi danh\n", stderr="loi TLS\n"))
    ok, tb = SL._cho()
    assert not ok and SL.tep_log_loi() in tb
    assert open(SL.tep_log_loi()).read() == "dung *** de ghi danh\nloi TLS\n" and os.stat(SL.tep_log_loi()).st_mode & 0o777 == 0o600
    monkeypatch.setattr(W, "_chay", lambda *a, **k: (_ for _ in ()).throw(OSError("khong co docker")))
    assert SL._cho()[0] is False                                    # khong luu duoc log van bao loi binh thuong


def test_don_cu_chi_xoa_tep_switch_cu(tmp_path):
    from consolesystem.core import wazuh_syslog as SL
    cu, moi, la = tmp_path / "switch-2026-01-01.log", tmp_path / "switch-2026-12-17.log", tmp_path / "khac.log"
    for f in (cu, moi, la):
        f.write_text("x")
    t = time.time() - 30 * 86400
    os.utime(cu, (t, t)); os.utime(la, (t, t))
    assert SL.don_cu(14, str(tmp_path)) == 1 and not cu.exists() and moi.exists() and la.exists()


def test_giu_tep_ngay_tao_hom_nay_va_ngay_mai(tmp_path):
    from consolesystem.core import wazuh_syslog as SL
    SL.giu_tep_ngay(str(tmp_path))
    ten = sorted(os.listdir(tmp_path))
    assert len(ten) == 2 and all(__import__("re").fullmatch(r"switch-\d{4}-\d{2}-\d{2}\.log", t) for t in ten)
    SL.giu_tep_ngay(str(tmp_path))                                  # chay lai khong loi / khong doi
    assert sorted(os.listdir(tmp_path)) == ten


def test_trang_thai_agent_hoi_api_theo_ten(may):
    class Rsp:
        def __init__(self, b): self.b = b
        def read(self): return self.b
    os.makedirs(W.dir_bi_mat() + "/certs", exist_ok=True)
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "/dev/null", "-out", W.dir_bi_mat() + "/certs/root-ca.pem", "-subj", "/CN=ca", "-days", "2"], capture_output=True)
    goi = []

    def mo(req, timeout=0, context=None):
        goi.append(req.full_url)
        return Rsp(b"JWT" if "authenticate" in req.full_url else json.dumps({"data": {"affected_items": [{"status": "active"}]}}).encode())
    assert W.trang_thai_agent("console-syslog", "pw", mo) == "active" and "name=console-syslog" in goi[-1]
    assert W.trang_thai_agent("x&y", "pw", lambda *a, **k: Rsp(b"{}")) is None


def _post(ng, body, cookie, path="/api/request", extra=None):
    import ssl as _ssl
    c = http.client.HTTPSConnection("127.0.0.1", ng.p, timeout=5, context=_ssl._create_unverified_context())
    c.request("POST", path, body=body, headers={"Host": "pi.lan:%d" % ng.p, "Cookie": cookie, "Content-Type": "application/json", **(extra or {})})
    r = c.getresponse()
    return r.status, r.read().decode()


_KHOA = ['{"method":"GET","path":"/agents/002/key","body":{},"id":"default"}', '{"method":"GET","path":"/agents/002/key?pretty=true","id":"d"}',
         '{"path":"\\/agents\\/002\\/key"}', '{"path":"/agents/002/ke\\u0079"}', '{"path":"/agents/002/%6bey"}',
         '{"pad":"' + " " * 40000 + '","path":"/agents/002/key"}', '{\n"path":\n"/agents/002/key"}', '{"path":"/agents/002/KEY"}']


@pytest.mark.parametrize("body", _KHOA)
def test_v27_vai_chi_xem_khong_doc_duoc_khoa_agent_qua_api_request(ng, body):
    st, b = _post(ng, body, "cs=ok")
    assert st == 200 and json.loads(b)["h"]["x-proxy-roles"] == "cs_wazuh_chan"   # vai gui sang Wazuh bi doi thanh vai khong quyen
    st2, b2 = _post(ng, body, "cs=admin")                                         # doi chung: quan tri giu nguyen vai
    assert st2 == 200 and json.loads(b2)["h"]["x-proxy-roles"] == "cs_wazuh_admin"


def test_v27_vai_chi_xem_van_goi_api_doc_thuong_va_body_qua_to_bi_tu_choi(ng):
    st, b = _post(ng, '{"method":"GET","path":"/agents?limit=5","body":{"params":{"limit":5}},"id":"default"}', "cs=ok")
    assert st == 200 and json.loads(b)["h"]["x-proxy-roles"] == "cs_wazuh_read"
    st, _ = _post(ng, '{"pad":"' + "x" * (2 * 1024 * 1024) + '"}', "cs=ok")
    assert st == 413                                                              # to hon bo dem 1m: khong de body xuong tep tam (neu khong $request_body rong va bo loc bi vuot)
    st, b = _post(ng, '{"path":"/agents/002/key"}', "cs=ok", "/api/other")
    assert json.loads(b)["h"]["x-proxy-roles"] == "cs_wazuh_read"                # chi cua /api/request bi loc (khong dung vao cac duong khac)


@pytest.mark.parametrize("path", ["/api/request/", "/API/Request", "/api//request", "/api/request//", "/api/%72equest"])
def test_v27_loc_khong_bi_vuot_bang_bien_the_duong_dan(ng, path):
    st, b = _post(ng, '{"path":"/agents/002/key"}', "cs=ok", path)
    assert st == 200 and json.loads(b)["h"]["x-proxy-roles"] == "cs_wazuh_chan"


@pytest.mark.parametrize("co", [1_040_000, 1_046_000, 1_047_500, 1_048_200])
@pytest.mark.parametrize("khuc", [1024, 4096])
def test_v31_body_chunked_lon_khong_vuot_loc(ng, co, khuc):
    goi = b'{"path":"/agents/002/key","method":"GET"' + b" " * (co - 41) + b"}"
    for ck, vai in (("cs=ok", "cs_wazuh_chan"), ("cs=admin", "cs_wazuh_admin")):
        st, b = _post(ng, (goi[i:i + khuc] for i in range(0, len(goi), khuc)), ck)
        assert st == 200 and json.loads(b)["h"]["x-proxy-roles"] == vai


def test_v32_api_csv_cung_bi_loc(ng):
    assert json.loads(_post(ng, '{"path":"/agents/002/key"}', "cs=ok", "/api/csv")[1])["h"]["x-proxy-roles"] == "cs_wazuh_chan"
    assert json.loads(_post(ng, '{"path":"/agents"}', "cs=ok", "/api/csv")[1])["h"]["x-proxy-roles"] == "cs_wazuh_read"


def test_v27_co_content_encoding_thi_vai_xem_bi_doi_vai(ng):
    import gzip
    st, b = _post(ng, gzip.compress(b'{"path":"/agents/002/ke" "y"}'), "cs=ok", extra={"Content-Encoding": "gzip"})
    assert json.loads(b)["h"]["x-proxy-roles"] == "cs_wazuh_chan"
    st, b = _post(ng, b'{"path":"/agents"}', "cs=admin", extra={"Content-Encoding": "gzip"})
    assert json.loads(b)["h"]["x-proxy-roles"] == "cs_wazuh_admin"            # chi vai xem bi doi


def test_v23_tep_ngay_la_lien_ket_khong_bi_theo(tmp_path):
    from consolesystem.core import wazuh_syslog as SL
    muc = tmp_path / "bi-mat.txt"
    muc.write_text("x")
    muc.chmod(0o600)
    import time as _t
    (tmp_path / _t.strftime("switch-%Y-%m-%d.log", _t.gmtime())).symlink_to(muc)
    SL.giu_tep_ngay(str(tmp_path))
    assert oct(muc.stat().st_mode & 0o777) == "0o600"                        # khong chmod tep dich cua lien ket


def test_khung_nhung_giai_het_be_ngang_khi_thu_gon_thanh_ben():
    """Loi anh Thoai thay 20/12: thu nho thanh trai thi khung Wazuh/Giam sat van dung o 1500px (.content co max-width)."""
    from consolesystem.features.settings import giam_sat as GS, wazuh_trang as WT
    for css in (WT._CSS, GS._CSS):
        assert ".content:has(.gs-khung)" in css and "max-width:none!important" in css


def test_mau_rsyslog_luon_co_dau_hai_cham_va_dau_cach_giua_tag_va_noi_dung():
    """NV4 20/12: log RFC5424 ra 'sshdFailed password...' -> Wazuh khong nhan chuong trinh. Da thu that tren rsyslog 8.2610: 4 kieu dong deu ra 'tag: noi dung'."""
    from consolesystem.core import wazuh_syslog as SL
    c = SL.rsyslog_conf()
    assert "%$.cs_tag%%msg:::sp-if-no-1st-sp%%msg%" in c and 'set $.cs_tag = $syslogtag & ":"' in c and "%syslogtag%%msg%" not in c


def test_buoc_rdp_guacd_sau_khi_docker_an_toan_va_goi_ham_chung(monkeypatch):
    nhan = [n for n, _ in W._buoc_bat()]
    assert nhan.index("Kiểm Docker không dùng tường lửa") < nhan.index("Chuyển RDP (guacd) sang mạng host") < nhan.index("Khởi động Wazuh")
    from consolesystem.features.network import rdp
    monkeypatch.setattr(W, "docker_chay", lambda: True)
    assert W.HOOK_RDP_GUACD is rdp.chuyen_guacd_sang_host      # rdp.py gan ham khi nap
    monkeypatch.setattr(W, "HOOK_RDP_GUACD", lambda: (False, "loi gia"))
    assert dict(W._buoc_bat())["Chuyển RDP (guacd) sang mạng host"]() == (False, "loi gia")
    monkeypatch.setattr(W, "docker_chay", lambda: False)
    assert dict(W._buoc_bat())["Chuyển RDP (guacd) sang mạng host"]() == (True, "")
    monkeypatch.setattr(W, "docker_chay", lambda: True)
    monkeypatch.setattr(W, "HOOK_RDP_GUACD", None)
    assert dict(W._buoc_bat())["Chuyển RDP (guacd) sang mạng host"]()[0] is False       # khong nap duoc = bao loi, khong bo qua im lang


def _may_docker_chay(monkeypatch, co_compose, apt_loi=False):
    from types import SimpleNamespace as NS
    lenh_da = []

    def chay(lenh, **kw):
        lenh_da.append(lenh)
        if lenh[:2] == ["docker", "compose"]:
            return NS(returncode=0 if co_compose else 1, stdout="", stderr="")
        if lenh[0] == "apt-cache":
            return NS(returncode=0, stderr="", stdout="Candidate: 1.0\n" if lenh[2] == "docker-compose-v2" else "Candidate: (none)\n")
        if lenh[0] == "apt-get" and lenh[1] == "install" and apt_loi:
            return NS(returncode=100, stdout="", stderr="E: khong cai duoc")
        return NS(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(W, "_chay", chay)
    monkeypatch.setattr(W, "docker_chay", lambda: True)
    monkeypatch.setattr(W.shutil, "which", lambda t: None)
    return lenh_da


def test_cai_docker_da_chay_va_co_compose_khong_goi_apt(may, monkeypatch):
    da = _may_docker_chay(monkeypatch, co_compose=True)
    assert dict(W._buoc_bat())["Cài Docker"]() == (True, "") and not [l for l in da if l[0].startswith("apt")]


def test_cai_docker_da_chay_thieu_compose_chi_cai_goi_compose(may, monkeypatch):
    da = _may_docker_chay(monkeypatch, co_compose=False)
    assert dict(W._buoc_bat())["Cài Docker"]() == (True, "")
    cai = [l for l in da if l[:2] == ["apt-get", "install"]]
    assert da[1] == ["apt-get", "update"] and len(cai) == 1 and cai[0][cai[0].index("--no-install-recommends") + 1:] == ["docker-compose-v2"]


def test_cai_docker_da_chay_thieu_compose_apt_loi_bao_loi(may, monkeypatch):
    _may_docker_chay(monkeypatch, co_compose=False, apt_loi=True)
    ok, ly = dict(W._buoc_bat())["Cài Docker"]()
    assert not ok and "khong cai duoc" in ly


def test_docker_an_toan_loi_bao_khoi_dong_lai_may_khong_phai_restart_docker(may, monkeypatch):
    monkeypatch.setattr(W, "docker_chay", lambda: True)
    monkeypatch.setattr(W, "docker_khong_dung_tuong_lua", lambda *a, **k: (False, "Co chuoi DOCKER."))
    ok, ly = dict(W._buoc_bat())["Kiểm Docker không dùng tường lửa"]()
    assert not ok and "KHỞI ĐỘNG LẠI MÁY" in ly and "systemctl restart docker" not in ly
