"""2.0.15 giai doan 1: HTTPS cong 443 (CA web rieng co nameConstraints), cookie Secure khong lam hong dang nhap http, header bao mat,
nginx van len cong 80 khi HTTPS loi."""
import socket
import datetime
import ipaddress
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402

from consolesystem.core import web_tls as W  # noqa: E402
from consolesystem.web import header_bao_mat as HB  # noqa: E402
from test_v2011_rdp_phien import ENV, MK, app, dn, kho  # noqa: E402,F401

HTTPS = {"X-Forwarded-Proto": "https"}


# ------------------------------------------------------------------ web_tls: CA, rang buoc ten, quay vong khi doi IP
@pytest.fixture
def pki(tmp_path, monkeypatch):
    ips = ["192.0.2.10"]
    monkeypatch.setattr(W, "_dir_pki", lambda: str(tmp_path))
    monkeypatch.setattr(W, "_ips_may", lambda: set(ips))
    monkeypatch.setattr(W, "FILE_NGINX", str(tmp_path / "snip" / "https.conf"))
    monkeypatch.setattr(W, "DIR_SNIPPET", str(tmp_path / "snip"))
    return types.SimpleNamespace(ips=ips, dir=tmp_path / "web", tmp=tmp_path)


def _openssl(*args):
    return subprocess.run(["openssl", *args], capture_output=True, text=True)


def test_ca_va_khoa_dung_quyen(pki):
    W.chung_chi_may_chu()
    assert oct(os.stat(pki.dir).st_mode & 0o777) == "0o700"
    for f in ("web-ca.key", "web.key"):
        assert oct(os.stat(pki.dir / f).st_mode & 0o777) == "0o600", f
    c = x509.load_pem_x509_certificate((pki.dir / "web-ca.pem").read_bytes())
    nc = c.extensions.get_extension_for_class(x509.NameConstraints)
    assert nc.critical
    ips = {str(s.value) for s in nc.value.permitted_subtrees if isinstance(s, x509.IPAddress)}
    assert {"192.0.2.10/32", "127.0.0.1/32"} <= ips
    assert c.extensions.get_extension_for_class(x509.BasicConstraints).value.ca is True
    assert not (pki.dir / "web-ca.key").read_bytes().startswith(b"-----BEGIN ENCRYPTED")


def test_ca_web_tach_khoi_ca_agent(pki):
    W.chung_chi_may_chu()
    assert not (pki.tmp / "ca.pem").exists() and not (pki.tmp / "ca.key").exists()     # khong dung/khong tao CA cua agent


def test_chung_chi_xac_thuc_dung_ip_va_ten(pki):
    W.chung_chi_may_chu()
    ca, leaf = str(pki.dir / "web-ca.pem"), str(pki.dir / "web.pem")
    assert _openssl("verify", "-CAfile", ca, "-verify_ip", "192.0.2.10", leaf).returncode == 0
    assert _openssl("verify", "-CAfile", ca, "-verify_hostname", "console-system.local", leaf).returncode == 0
    assert _openssl("verify", "-CAfile", ca, "-verify_ip", "192.0.2.99", leaf).returncode != 0
    assert (pki.dir / "web-chain.pem").read_bytes().count(b"BEGIN CERTIFICATE") == 2


def _ky_la(pki, ips, dns):
    """Ke co khoa CA ky chung chi cho ten/IP bat ky (dung de chung minh nameConstraints chan)."""
    ca = x509.load_pem_x509_certificate((pki.dir / "web-ca.pem").read_bytes())
    khoa = serialization.load_pem_private_key((pki.dir / "web-ca.key").read_bytes(), None)
    k = ec.generate_private_key(ec.SECP384R1())
    now = datetime.datetime.now(datetime.timezone.utc)
    ten = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "x")])
    san = [x509.IPAddress(ipaddress.ip_address(i)) for i in ips] + [x509.DNSName(d) for d in dns]
    c = (x509.CertificateBuilder().subject_name(ten).issuer_name(ca.subject).public_key(k.public_key()).serial_number(1)
         .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=30))
         .add_extension(x509.SubjectAlternativeName(san), critical=False).sign(khoa, hashes.SHA384()))
    p = pki.tmp / "gia.pem"
    p.write_bytes(c.public_bytes(serialization.Encoding.PEM))
    return str(p)


@pytest.mark.parametrize("ips,dns", [(["8.8.8.8"], []), ([], ["example.com"]), (["192.0.2.10", "10.9.9.9"], []), ([], ["console-system.local.evil.com"])])
def test_lo_khoa_ca_khong_gia_duoc_trang_khac(pki, ips, dns):
    W.chung_chi_may_chu()
    r = _openssl("verify", "-CAfile", str(pki.dir / "web-ca.pem"), _ky_la(pki, ips, dns))
    assert r.returncode != 0 and "permitted subtree violation" in (r.stdout + r.stderr), r.stdout + r.stderr


def test_khong_doi_thi_khong_cap_lai(pki):
    assert W.chung_chi_may_chu() is True
    van_tay = W.ca_sha256()
    assert W.chung_chi_may_chu() is False
    assert W.ca_sha256() == van_tay and not (pki.dir / "web-ca.cu.pem").exists()
    assert W.thong_tin()["da_doi"] is False


def test_doi_ip_cap_ca_moi_va_xoa_khoa_cu(pki):
    W.chung_chi_may_chu()
    cu = W.ca_sha256()
    pki.ips[:] = ["192.0.2.10", "198.51.100.7"]            # them mot IP ma CA cu khong bao trum
    assert W.chung_chi_may_chu() is True
    assert W.ca_sha256() != cu
    assert (pki.dir / "web-ca.cu.pem").exists() and not (pki.dir / "web-ca.cu.key").exists()
    tt = W.thong_tin()
    assert tt["da_doi"] and "198.51.100.7" in tt["ly_do"] and "198.51.100.7" in tt["ips"]
    assert _openssl("verify", "-CAfile", str(pki.dir / "web-ca.pem"), "-verify_ip", "198.51.100.7", str(pki.dir / "web.pem")).returncode == 0
    # chung chi la (leaf) cu khong con duoc CA moi ky -> chain luon cung leaf
    assert _openssl("verify", "-CAfile", str(pki.dir / "web-ca.pem"), "-untrusted", str(pki.dir / "web-chain.pem"), str(pki.dir / "web.pem")).returncode == 0


def test_ip_link_local_khong_gay_cap_lai_ca(pki):
    W.chung_chi_may_chu()
    pki.ips[:] = ["192.0.2.10", "169.254.3.4"]
    assert W.chung_chi_may_chu() is False


def test_ip_bot_di_khong_cap_lai(pki):
    pki.ips[:] = ["192.0.2.10", "192.0.2.11"]
    W.chung_chi_may_chu()
    pki.ips[:] = ["192.0.2.10"]                            # bot IP: CA van bao trum, khong bat nguoi dung cai lai
    assert W.chung_chi_may_chu() is False


def test_cryptography_cu_khong_co_not_valid_after_utc():
    class Cu:
        not_valid_after = datetime.datetime(2030, 1, 1)
    assert W._het_han(Cu()).tzinfo is not None


# ------------------------------------------------------------------ bat(): loi thi go include, nginx van len cong 80
def _gia_lenh(monkeypatch, nginx_t=0, active=False, reload_rc=0):
    goi = []

    def run(cmd, **kw):
        goi.append(cmd)
        rc = nginx_t if cmd[:2] == ["nginx", "-t"] else (0 if cmd[:2] == ["systemctl", "is-active"] and active else 3 if cmd[:2] == ["systemctl", "is-active"] else reload_rc)
        return types.SimpleNamespace(returncode=rc, stdout="", stderr="loi gia lap")
    monkeypatch.setattr(W, "subprocess", types.SimpleNamespace(run=run))
    return goi


def test_bat_nginx_t_loi_thi_go_include(pki, monkeypatch):
    _gia_lenh(monkeypatch, nginx_t=1)
    ok, tb = W.bat()
    assert not ok and "cổng 80 vẫn chạy" in tb
    assert not os.path.exists(W.FILE_NGINX) and os.path.exists(W.FILE_NGINX + ".hong")


def test_bat_nginx_t_loi_ke_ca_khi_file_khong_doi_cung_go(pki, monkeypatch):
    _gia_lenh(monkeypatch, nginx_t=0)
    assert W.bat()[0]
    _gia_lenh(monkeypatch, nginx_t=1)                      # lan sau: file giong het nhung nginx -t hong (vd. khoa/chung chi hong) -> van phai go
    ok, tb = W.bat()
    assert not ok and not os.path.exists(W.FILE_NGINX) and os.path.exists(W.FILE_NGINX + ".hong")


def test_khoa_lech_chung_chi_thi_cap_lai(pki):
    W.chung_chi_may_chu()
    (pki.dir / "web.key").write_bytes(W._pem_khoa(W._khoa_moi()))        # khoa khong khop chung chi
    assert W.chung_chi_may_chu() is True
    assert _openssl("pkey", "-in", str(pki.dir / "web.key"), "-pubout").stdout == _openssl("x509", "-in", str(pki.dir / "web.pem"), "-noout", "-pubkey").stdout


def test_chain_hong_duoc_ghi_lai(pki):
    W.chung_chi_may_chu()
    (pki.dir / "web-chain.pem").write_text("rac")
    assert W.chung_chi_may_chu() is False
    assert (pki.dir / "web-chain.pem").read_bytes().count(b"BEGIN CERTIFICATE") == 2


def test_bat_khong_tao_duoc_chung_chi_thi_go_include(pki, monkeypatch):
    os.makedirs(W.DIR_SNIPPET)
    open(W.FILE_NGINX, "w").write("x")
    monkeypatch.setattr(W, "chung_chi_may_chu", lambda: (_ for _ in ()).throw(ValueError("hong")))
    ok, tb = W.bat()
    assert not ok and "cổng 80 vẫn chạy" in tb and not os.path.exists(W.FILE_NGINX)


def test_bat_nginx_chua_chay_ghi_file_va_ok(pki, monkeypatch):
    goi = _gia_lenh(monkeypatch, active=False)
    ok, tb = W.bat()
    assert ok and os.path.exists(W.FILE_NGINX) and ["systemctl", "reload", "nginx"] not in goi
    t = open(W.FILE_NGINX).read()
    assert "listen 443 ssl;" in t and str(pki.dir / "web-chain.pem") in t and str(pki.dir / "web.key") in t


def test_bat_cong_443_khong_mo_thi_go_va_nap_lai(pki, monkeypatch):
    goi = _gia_lenh(monkeypatch, active=True)
    monkeypatch.setattr(W, "dang_nghe", lambda cong=443: False)
    monkeypatch.setattr(W.time, "sleep", lambda s: None)
    ok, tb = W.bat()
    assert not ok and os.path.exists(W.FILE_NGINX + ".hong") and not os.path.exists(W.FILE_NGINX)
    assert goi.count(["systemctl", "reload", "nginx"]) >= 2           # nap de bat HTTPS, roi nap lai sau khi go


def test_khoi_dong_khong_dung_toi_he_thong_khi_khong_phai_root(pki, monkeypatch):
    monkeypatch.setattr(W, "bat", lambda: pytest.fail("khong duoc bat khi khong phai root"))
    if os.geteuid() != 0:
        W.khoi_dong()
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(W, "_conf_co_include", lambda *a: False)       # nginx ban cu chua co dong include
    W.khoi_dong()


def test_khoi_dong_bo_qua_khi_dang_thu_voi_du_lieu_tam(pki, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(W, "_conf_co_include", lambda *a: True)
    monkeypatch.setenv("CONSOLE_PI_DATA", "/tmp/x")
    monkeypatch.setattr(W, "bat", lambda: pytest.fail("test/dev khong duoc dung toi /etc/nginx"))
    W.khoi_dong()


def test_khoi_dong_bat_lan_dau_va_ghi_loi_khong_nem(pki, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(W, "_conf_co_include", lambda *a: True)
    monkeypatch.setattr(W, "bat", lambda: (False, "that bai"))
    W.khoi_dong()                                                      # khong nem loi


# ------------------------------------------------------------------ cau hinh nginx that
def test_nginx_conf_cong_80_van_nhu_cu_va_co_include():
    s = open(os.path.join(GOC, "config", "nginx-console-pi.conf"), encoding="utf-8").read()
    khoi = s[s.index("server {"):]
    assert "include /etc/nginx/console-pi-web-tls/*.conf;" in khoi
    assert "listen 80 default_server;" in khoi and "listen 127.0.0.1:8880;" in khoi
    assert "return 301" not in s and "return 307" not in s and "rewrite ^ https" not in s       # KHONG ep chuyen huong
    auth = khoi[khoi.index("location = /_auth"):khoi.index("error_page 401")]
    assert "X-Forwarded-Proto $scheme" in auth                         # Flask can de chon dung cookie phien khi /term-*, VNC qua https


def _nginx_t(tmp_path, snippet=None):
    """nginx -t that tren ban sao cau hinh repo, doi cong >1024 va thu muc include sang thu muc tam (khong dung toi /etc, khong can root)."""
    ng = shutil.which("nginx")
    if not ng:
        pytest.skip("may nay khong co nginx: chua kiem -t that")
    snip = tmp_path / "snip"
    snip.mkdir(exist_ok=True)
    if snippet is not None:
        (snip / "https.conf").write_text(snippet)
    c = open(os.path.join(GOC, "config", "nginx-console-pi.conf"), encoding="utf-8").read()
    c = c.replace("/etc/nginx/console-pi-web-tls/", str(snip) + "/").replace("listen 80 default_server", "listen 18080 default_server").replace("listen [::]:80 default_server", "listen [::]:18080 default_server")
    c = c.replace("listen 127.0.0.1:8880", "listen 127.0.0.1:18880")
    (tmp_path / "cs.conf").write_text(c)
    t = str(tmp_path)
    (tmp_path / "nginx.conf").write_text("pid %s/n.pid;\nerror_log %s/e.log;\nevents {}\nhttp {\n access_log off;\n client_body_temp_path %s/b; proxy_temp_path %s/p; fastcgi_temp_path %s/f; uwsgi_temp_path %s/u; scgi_temp_path %s/s;\n include %s/cs.conf;\n}\n" % ((t,) * 8))
    return subprocess.run([ng, "-t", "-c", t + "/nginx.conf", "-p", t], capture_output=True, text=True)


def test_nginx_t_that_khong_co_file_https_van_hop_le(tmp_path):
    r = _nginx_t(tmp_path)
    assert r.returncode == 0 and "test is successful" in r.stderr, r.stderr


def test_nginx_t_that_voi_file_https_do_web_tls_sinh_ra(tmp_path, pki):
    W.chung_chi_may_chu()
    r = _nginx_t(tmp_path, W.nginx_conf().replace("listen 443 ssl;", "listen 18443 ssl;").replace("listen [::]:443 ssl;", "listen [::]:18443 ssl;"))
    assert r.returncode == 0 and "test is successful" in r.stderr, r.stderr


def test_nginx_t_that_chung_chi_hong_la_loi_vi_vay_phai_co_co_che_go_include(tmp_path, pki):
    W.chung_chi_may_chu()
    (pki.dir / "web-chain.pem").write_text("khong phai chung chi")
    r = _nginx_t(tmp_path, W.nginx_conf().replace("listen 443 ssl;", "listen 18443 ssl;").replace("listen [::]:443 ssl;", "listen [::]:18443 ssl;"))
    assert r.returncode != 0
    (tmp_path / "snip" / "https.conf").rename(tmp_path / "snip" / "https.conf.hong")           # co che cua bat()/unit: go file -> nginx -t qua lai
    assert subprocess.run([shutil.which("nginx"), "-t", "-c", str(tmp_path / "nginx.conf"), "-p", str(tmp_path)], capture_output=True, text=True).returncode == 0


def test_unit_nginx_go_include_khi_nginx_t_loi_luc_khoi_dong():
    s = open(os.path.join(GOC, "systemd", "nginx.service")).read()
    pre = [d for d in s.splitlines() if d.startswith("ExecStartPre=")]
    assert pre[0].startswith("ExecStartPre=-/bin/sh -c") and "console-pi-web-tls" in pre[0] and ".hong" in pre[0]
    assert pre[1].startswith("ExecStartPre=/usr/sbin/nginx -t -q")      # van kiem that sau khi go


def test_cai_dat_va_nang_cap_goi_cai_web_tls():
    for f in ("install.sh", "tools/cap-nhat-pi.sh"):
        assert "cai-web-tls.sh" in open(os.path.join(GOC, f), encoding="utf-8").read(), f
    sh = os.path.join(GOC, "tools", "cai-web-tls.sh")
    assert subprocess.run(["bash", "-n", sh]).returncode == 0 and os.access(sh, os.X_OK)
    inst = open(os.path.join(GOC, "install.sh"), encoding="utf-8").read()
    assert "|| warn" in inst[inst.index("cai-web-tls.sh"):inst.index("cai-web-tls.sh") + 400]     # loi HTTPS chi canh bao, khong chan cai dat


# ------------------------------------------------------------------ cookie phien theo giao thuc, header bao mat
def _set_cookie(r, ten):
    return [c for c in r.headers.getlist("Set-Cookie") if c.startswith(ten + "=")]


def test_cookie_http_nhu_cu_khong_secure(app, kho):
    from consolesystem.core import nguoidung as ND
    ND.tao_user("sa.root", "local", MK, mfa_bat_buoc=False, super_admin=True)
    r = app.test_client().post("/login", data={"username": "sa.root", "password": MK}, environ_overrides=ENV)
    (c,) = _set_cookie(r, "session")
    assert "Secure" not in c and "HttpOnly" in c and "SameSite=Lax" in c
    assert not _set_cookie(r, HB.TEN_COOKIE_HTTPS)


def test_cookie_https_ten_rieng_secure_host(app, kho):
    from consolesystem.core import nguoidung as ND
    ND.tao_user("sa.root", "local", MK, mfa_bat_buoc=False, super_admin=True)
    r = app.test_client().post("/login", data={"username": "sa.root", "password": MK}, environ_overrides=ENV, headers=HTTPS)
    (c,) = _set_cookie(r, "__Host-cs-session")
    assert "Secure" in c and "HttpOnly" in c and "Path=/" in c and "Domain" not in c
    assert not _set_cookie(r, "session")                                 # khong ghi cookie ten cu tu https


def test_dang_nhap_http_van_chay_sau_khi_da_vao_https(app, kho):
    """Loi thuc te cua cookie Secure: trinh duyet khong cho http ghi de cookie Secure cung ten -> http cung dia chi het dang nhap duoc. Hai ten rieng => khong dung nhau."""
    from consolesystem.core import nguoidung as ND
    ND.tao_user("sa.root", "local", MK, mfa_bat_buoc=False, super_admin=True)
    c = app.test_client()
    assert c.post("/login", data={"username": "sa.root", "password": MK}, environ_overrides=ENV, headers=HTTPS).status_code == 302
    r = c.post("/login", data={"username": "sa.root", "password": MK}, environ_overrides=ENV)        # http, cung trinh duyet (cung jar)
    assert r.status_code == 302 and _set_cookie(r, "session") and not _set_cookie(r, "__Host-cs-session")
    assert c.get("/", environ_overrides=ENV).status_code == 200                                      # http dung cookie http
    assert c.get("/", environ_overrides=ENV, headers=HTTPS).status_code == 200                       # https dung cookie https
    assert c.get("/_auth", environ_overrides=ENV, headers=HTTPS).status_code == 200                  # nginx /_auth gui X-Forwarded-Proto


def test_https_khong_nhan_cookie_http_va_nguoc_lai(app, kho):
    from consolesystem.core import nguoidung as ND
    ND.tao_user("sa.root", "local", MK, mfa_bat_buoc=False, super_admin=True)
    c = app.test_client()
    c.post("/login", data={"username": "sa.root", "password": MK}, environ_overrides=ENV)           # chi co cookie http
    assert c.get("/_auth", environ_overrides=ENV).status_code == 200
    assert c.get("/_auth", environ_overrides=ENV, headers=HTTPS).status_code == 401                  # https khong tin cookie khong-Secure
    assert c.get("/", environ_overrides=ENV, headers=HTTPS).status_code == 302


def test_auth_khong_co_x_forwarded_proto_thi_coi_la_http(app, kho):
    from consolesystem.core import nguoidung as ND
    ND.tao_user("sa.root", "local", MK, mfa_bat_buoc=False, super_admin=True)
    c = app.test_client()
    c.post("/login", data={"username": "sa.root", "password": MK}, environ_overrides=ENV, headers=HTTPS)   # chi co cookie https
    assert c.get("/_auth", environ_overrides=ENV).status_code == 401


def test_header_bao_mat_tren_moi_phan_hoi(app, kho):
    for h in (None, HTTPS):
        r = app.test_client().get("/login", environ_overrides=ENV, headers=h)
        assert r.headers["X-Content-Type-Options"] == "nosniff"
        assert r.headers["X-Frame-Options"] == "SAMEORIGIN"
        assert r.headers["Referrer-Policy"] == "same-origin"
        assert r.headers["Permissions-Policy"] == "serial=()"
        csp = r.headers["Content-Security-Policy"]
        assert "frame-ancestors 'self'" in csp and "object-src 'none'" in csp and "script-src" not in csp and "default-src" not in csp
        assert "Strict-Transport-Security" not in r.headers          # khong HSTS: cong 80 phai tiep tuc dung duoc
    assert app.test_client().get("/nonexistent-xyz", environ_overrides=ENV).headers["X-Frame-Options"] == "SAMEORIGIN"     # ca phan hoi loi


def test_header_rieng_cua_trang_duoc_giu():
    import flask
    a = flask.Flask("t")
    HB.dang_ky(a)
    a.add_url_rule("/", "i", lambda: flask.Response("x", headers={"Permissions-Policy": "serial=(self)", "Referrer-Policy": "no-referrer"}))
    r = a.test_client().get("/")
    assert r.headers["Permissions-Policy"] == "serial=(self)" and r.headers["Referrer-Policy"] == "no-referrer"
    assert r.headers["X-Content-Type-Options"] == "nosniff"


# ------------------------------------------------------------------ trang tai CA
def test_trang_cai_ca_can_dang_nhap_va_tai_duoc(app, kho, monkeypatch, pki):
    W.chung_chi_may_chu()
    monkeypatch.setattr(W, "dang_nghe", lambda cong=443: True)
    c = app.test_client()
    assert c.get("/cai-ca", environ_overrides=ENV).status_code == 302
    assert c.get("/cai-ca/ca.crt", environ_overrides=ENV).status_code == 302
    from consolesystem.core import nguoidung as ND
    ND.tao_user("nv.thuong", "local", MK, mfa_bat_buoc=False)                 # khong nhom quyen nao: van vao duoc trang CA
    c.post("/login", data={"username": "nv.thuong", "password": MK}, environ_overrides=ENV)
    r = c.get("/cai-ca", environ_overrides=ENV)
    t = r.get_data(as_text=True)
    assert r.status_code == 200 and W.ca_sha256() in t and "192.0.2.10" in t and "certutil" in t and "update-ca-certificates" in t and "Always Trust" in t
    d = c.get("/cai-ca/ca.crt", environ_overrides=ENV)
    assert d.status_code == 200 and d.mimetype == "application/x-x509-ca-cert" and d.data == W.ca_pem() and b"PRIVATE" not in d.data
    assert "attachment" in d.headers["Content-Disposition"]


def test_trang_cai_ca_bao_khi_ca_vua_doi(app, kho, monkeypatch, pki):
    W.chung_chi_may_chu()
    pki.ips[:] = ["192.0.2.10", "198.51.100.7"]
    W.chung_chi_may_chu()
    monkeypatch.setattr(W, "dang_nghe", lambda cong=443: True)
    from consolesystem.core import nguoidung as ND
    ND.tao_user("sa.root", "local", MK, mfa_bat_buoc=False, super_admin=True)
    c = app.test_client()
    c.post("/login", data={"username": "sa.root", "password": MK}, environ_overrides=ENV)
    assert "cấp MỚI" in c.get("/cai-ca", environ_overrides=ENV).get_data(as_text=True)


def test_trang_cai_ca_chua_co_chung_chi(app, kho, monkeypatch):
    monkeypatch.setattr(W, "ca_pem", lambda: None)
    monkeypatch.setattr(W, "thong_tin", lambda: None)
    from consolesystem.core import nguoidung as ND
    ND.tao_user("sa.root", "local", MK, mfa_bat_buoc=False, super_admin=True)
    c = app.test_client()
    c.post("/login", data={"username": "sa.root", "password": MK}, environ_overrides=ENV)
    assert "chưa được bật" in c.get("/cai-ca", environ_overrides=ENV).get_data(as_text=True)
    assert c.get("/cai-ca/ca.crt", environ_overrides=ENV).status_code == 404


def test_bat_nap_lai_khi_chung_chi_doi_du_file_khong_doi(pki, monkeypatch):
    goi = _gia_lenh(monkeypatch, active=True)
    monkeypatch.setattr(W, "dang_nghe", lambda cong=443: True)
    W.bat()
    goi.clear()
    pki.ips[:] = ["192.0.2.10", "198.51.100.7"]            # IP doi -> CA/leaf moi, https.conf giu nguyen
    assert W.bat()[0] and ["systemctl", "reload", "nginx"] in goi
    goi.clear()
    assert W.bat()[0] and ["systemctl", "reload", "nginx"] not in goi      # khong doi gi -> khong nap


def test_ca_khoa_lech_pem_thi_cap_ca_moi(pki):
    W.chung_chi_may_chu()
    cu = W.ca_sha256()
    (pki.dir / "web-ca.key").write_bytes(W._pem_khoa(W._khoa_moi()))
    assert W.chung_chi_may_chu() is True and W.ca_sha256() != cu


def test_mang_ao_container_khong_tinh_vao_ip(monkeypatch):
    out = ("1: lo    inet 127.0.0.1/8 scope host lo\n2: eth0    inet 192.0.2.5/24 brd x scope global eth0\n"
           "3: docker0    inet 172.17.0.1/16 brd x scope global docker0\n4: tailscale0    inet 100.64.0.9/32 scope global tailscale0\n")
    monkeypatch.setattr(W, "subprocess", types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(stdout=out), SubprocessError=Exception))
    monkeypatch.setattr(W.socket, "gethostbyname_ex", lambda h: (h, [], []))
    ips = W._ips_may()
    assert "192.0.2.5" in ips and "100.64.0.9" in ips and "172.17.0.1" not in ips


def test_domain_agent_va_ten_may_khong_noi_rong_pham_vi_ca(pki, monkeypatch):
    (pki.tmp / "cai-dat.json").write_text('{"domain": "com"}')
    monkeypatch.setattr(socket, "gethostname", lambda: "pi.congty.vn")
    _, dns = W.dia_chi_can_bao_trum()
    assert dns == {"pi", "pi.local", "console-system.local"}


def test_sao_luu_khong_mang_khoa_ca_va_nhat_ky_serial():
    from consolesystem.features.backup import saoluu as SL
    assert {"pki/web", "data/serial-may-khach"} <= set(SL.LOAI_TRU)
