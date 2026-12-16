"""2.0.15 phan B: ten mien + Let's Encrypt. Kiem ten chat, nginx THAT (cong 80 cong cong/noi bo, SNI), hoan tac khi loi, ten mien khong vao CA noi bo.
Let's Encrypt that KHONG thu duoc (khong co ten mien/pebble): certbot duoc thay bang script gia."""
import datetime
import os
import shutil
import ssl
import subprocess
import sys
import time
import types
import urllib.error
import urllib.request

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402

from consolesystem.core import ten_mien as T  # noqa: E402
from consolesystem.core import web_tls as W  # noqa: E402
from consolesystem.core import phan_quyen  # noqa: E402,F401
from test_v2011_rdp_phien import ENV, MK, app, csrf, dn, kho  # noqa: E402,F401

TEN = "demo.example.org"


# ------------------------------------------------------------------ kiem ten
@pytest.mark.parametrize("v,ra", [("demo.example.org", "demo.example.org"), ("  Console.Cong-Ty.VN ", "console.cong-ty.vn"), ("a.b.c.vn", "a.b.c.vn"), ("xn--abc.vn", "xn--abc.vn"), ("a.vn\n", "a.vn")])   # xuong dong 2 dau bi cat, ket qua van sach
def test_ten_hop_le(v, ra):
    assert T.chuan_ten(v) == ra


@pytest.mark.parametrize("v", [None, "", "localhost", "pi.local", "nas.lan", "a.internal", "192.168.1.5", "1.2.3.4", "a", "a..vn", "-a.vn", "a-.vn", ".a.vn", "a.vn.", "*.a.vn",
                               "a.vn;}", "a.vn\nserver_name x", "a.vn x", "a.vn$(id)", "a.vn`id`", "a.vn\"", "a'.vn", "a.vn/../x", "a.vn --x", "--help.vn", "tên.vn", "a_b.vn", "a.v", "a" * 64 + ".vn",
                               ("a." * 130) + "vn", "a.vn:80", "a.vn\x00"])
def test_ten_khong_hop_le(v):
    assert T.chuan_ten(v) is None


# ------------------------------------------------------------------ moi truong gia
@pytest.fixture
def mt(tmp_path, monkeypatch):
    snip = tmp_path / "snip"
    live = tmp_path / "live"
    monkeypatch.setattr(W, "_dir_pki", lambda: str(tmp_path / "pki"))
    monkeypatch.setattr(W, "_ips_may", lambda: {"192.0.2.10"})
    monkeypatch.setattr(W, "DIR_SNIPPET", str(snip))
    monkeypatch.setattr(W, "FILE_NGINX", str(snip / "https.conf"))
    monkeypatch.setattr(W, "_nhom_nginx", os.getgid)          # that: nhom www-data cua nginx (can root de chown)
    monkeypatch.setattr(T.DD, "THU_MUC_DU_LIEU", str(tmp_path / "data"))
    os.makedirs(tmp_path / "data")
    monkeypatch.setattr(T, "LIVE", str(live))
    monkeypatch.setattr(T, "HOOK", str(tmp_path / "hook" / "h.sh"))
    return types.SimpleNamespace(tmp=tmp_path, snip=snip, live=live)


def _cert_that(live, ten=TEN, ten_san=None, khoa_khac=False, sao=False):
    k = ec.generate_private_key(ec.SECP256R1())
    now = datetime.datetime.now(datetime.timezone.utc)
    n = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, ten)])
    c = (x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=89))
         .add_extension(x509.SubjectAlternativeName([x509.DNSName(ten_san or ten)]), critical=False).sign(k, hashes.SHA256()))
    d = live / ten
    d.mkdir(parents=True, exist_ok=True)
    (d / "fullchain.pem").write_bytes(c.public_bytes(serialization.Encoding.PEM))
    kk = ec.generate_private_key(ec.SECP256R1()) if khoa_khac else k
    (d / "privkey.pem").write_bytes(kk.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    if sao:                                                           # ban sao cho worker (lay_chung_chi lam viec nay that)
        for f in ("fullchain", "privkey"):
            W.ban_sao(str(d / (f + ".pem")), "%s.%s.pem" % (ten, f))
    return d


def _certbot_gia(tmp_path, monkeypatch, rc=0, tao=True):
    b = tmp_path / "bin"
    b.mkdir(exist_ok=True)
    (b / "certbot").write_text("#!/bin/sh\necho \"$@\" > %s/certbot.args\nexit %d\n" % (tmp_path, rc))
    os.chmod(b / "certbot", 0o755)
    monkeypatch.setenv("PATH", str(b) + os.pathsep + os.environ["PATH"])


def _bat_gia(monkeypatch, mt, ok=True, tb="ok"):
    """W.bat gia: ghi lai file co mat luc moi lan goi."""
    goi = []
    that = subprocess.run
    monkeypatch.setattr(W, "bat", lambda ep_nap=False: (goi.append(sorted(os.listdir(mt.snip)) if mt.snip.exists() else []), (ok, tb))[1])
    monkeypatch.setattr(T.subprocess, "run", lambda cmd, **k: types.SimpleNamespace(returncode=0, stdout="", stderr="") if cmd[0] != "certbot" else that(cmd, **k))
    return goi


# ------------------------------------------------------------------ luong lay chung chi (certbot gia)
def test_thieu_certbot_chi_bao_khong_tao_gi(mt, monkeypatch):
    monkeypatch.setattr(T.shutil, "which", lambda x: None)
    ok, tb = T.lay_chung_chi(TEN)
    assert not ok and "certbot" in tb and not mt.snip.exists()


def test_ten_xau_khong_chay_certbot(mt, monkeypatch):
    _certbot_gia(mt.tmp, monkeypatch)
    ok, tb = T.lay_chung_chi("a.vn;}")
    assert not ok and not (mt.tmp / "certbot.args").exists() and not mt.snip.exists()


def test_thanh_cong_ghi_du_file_dung_thu_tu_va_doi_so_certbot(mt, monkeypatch):
    _certbot_gia(mt.tmp, monkeypatch)
    goi = _bat_gia(monkeypatch, mt)
    _cert_that(mt.live)
    ok, tb = T.lay_chung_chi(TEN)
    assert ok, tb
    assert goi[0] == ["ten-mien.conf"]                                     # buoc 1: chua co map khi cert chua kiem
    assert goi[1] == ["certs", "ten-mien.conf", "ten-mien.map"]
    args = (mt.tmp / "certbot.args").read_text().split()
    assert args[:3] == ["certonly", "--webroot", "-w"] and args[args.index("-d") + 1] == TEN and "--non-interactive" in args
    assert os.access(T.HOOK, os.X_OK) and "systemctl reload nginx" in open(T.HOOK).read()
    tt = T.doc_trang_thai()
    assert tt["bat"] is True and tt["ten"] == TEN and tt["loi"] is None
    assert T.thong_tin()["con_lai"] in (88, 89)


def test_certbot_loi_hoan_tac_het(mt, monkeypatch):
    _certbot_gia(mt.tmp, monkeypatch, rc=1)
    goi = _bat_gia(monkeypatch, mt)
    ok, tb = T.lay_chung_chi(TEN)
    assert not ok and "Let's Encrypt" in tb
    assert os.listdir(mt.snip) == [] and goi[-1] == []                    # file go het, https.conf duoc ghi lai (bat goi sau cung) -> nhu cu
    tt = T.doc_trang_thai()
    assert tt["bat"] is False and tt["loi"]


@pytest.mark.parametrize("kieu", ["khoa_lech", "sai_ten", "khong_co_file"])
def test_chung_chi_sau_khi_lay_hong_thi_hoan_tac(mt, monkeypatch, kieu):
    _certbot_gia(mt.tmp, monkeypatch)
    _bat_gia(monkeypatch, mt)
    if kieu != "khong_co_file":
        _cert_that(mt.live, khoa_khac=kieu == "khoa_lech", ten_san="khac.example.org" if kieu == "sai_ten" else None)
    ok, tb = T.lay_chung_chi(TEN)
    assert not ok and os.listdir(mt.snip) == []
    assert not os.path.exists(T.HOOK)                                      # chua tao hook gia han khi chua co gi de gia han


def test_nginx_loi_o_buoc_1_hoan_tac_va_khong_chay_certbot(mt, monkeypatch):
    _certbot_gia(mt.tmp, monkeypatch)
    _bat_gia(monkeypatch, mt, ok=False, tb="nginx -t loi")
    ok, tb = T.lay_chung_chi(TEN)
    assert not ok and not (mt.tmp / "certbot.args").exists() and os.listdir(mt.snip) == []


def test_tat_go_file_va_xoa_chung_chi(mt, monkeypatch):
    _certbot_gia(mt.tmp, monkeypatch)
    _bat_gia(monkeypatch, mt)
    _cert_that(mt.live)
    assert T.lay_chung_chi(TEN)[0]
    T._luu(cert_cua_ta=True)                                              # (certbot that tao no; o day cert co san nen danh dau tay)
    ok, tb = T.tat()
    assert ok and os.listdir(mt.snip) == [] and T.doc_trang_thai()["bat"] is False
    assert (mt.tmp / "certbot.args").read_text().split()[:2] == ["delete", "--cert-name"]


def test_ten_mien_khong_vao_ca_noi_bo(mt, monkeypatch):
    """Doi chung: IP moi thi CA doi (nameConstraints), con ten mien cho den khi bat xong KHONG bao gio vao danh sach."""
    _certbot_gia(mt.tmp, monkeypatch)
    _bat_gia(monkeypatch, mt)
    _cert_that(mt.live)
    truoc = W.dia_chi_can_bao_trum()
    assert T.lay_chung_chi(TEN)[0]
    assert W.dia_chi_can_bao_trum() == truoc and not any(TEN in d for d in truoc[1])
    monkeypatch.setattr(W, "_ips_may", lambda: {"192.0.2.10", "100.101.102.103"})
    assert "100.101.102.103" in W.dia_chi_can_bao_trum()[0]               # doi chung: IP that su moi thi co vao


def test_https_conf_chon_cert_theo_sni_chi_khi_co_map(mt):
    W.chung_chi_may_chu()
    assert "web-chain.pem" in W.nginx_conf() and "$cs_ssl_cert" not in W.nginx_conf()
    os.makedirs(mt.snip)
    (mt.snip / "ten-mien.map").write_text("x")
    assert "$cs_ssl_cert" in W.nginx_conf() and "web-chain.pem" not in W.nginx_conf()


def test_route_chi_super_admin():
    for p in ("/truy-cap-ngoai", "/truy-cap-ngoai/lay-chung-chi", "/truy-cap-ngoai/tat"):
        assert phan_quyen.phan_loai("POST" if p.count("/") > 1 else "GET", p)[0] == "super", p
    assert phan_quyen.phan_loai("GET", "/cai-ca")[0] == "dang-nhap"        # doi chung: trang CA van cho moi nguoi dang nhap


# ------------------------------------------------------------------ nginx THAT
def _dung_nginx(tmp_path, co_ten_mien):
    ng = shutil.which("nginx")
    if not ng:
        pytest.skip("may nay khong co nginx")
    snip = tmp_path / "snip"
    snip.mkdir(exist_ok=True)
    wr = tmp_path / "wr" / ".well-known" / "acme-challenge"
    wr.mkdir(parents=True)
    (wr / "tok").write_text("tok.key")
    if co_ten_mien:
        T.DD.THU_MUC_DU_LIEU = str(tmp_path)         # _webroot() = tmp/acme-webroot
        shutil.copytree(tmp_path / "wr", tmp_path / "acme-webroot")
        (snip / "ten-mien.conf").write_text(T.conf_may_chu())
        (snip / "ten-mien.map").write_text(T.conf_map(TEN))
    W.chung_chi_may_chu()
    if co_ten_mien:
        W.ban_sao(W._p("web-chain.pem"), "web-chain.pem")
        W.ban_sao(W._p("web.key"), "web.key")
    (snip / "https.conf").write_text(W.nginx_conf().replace("listen 443 ssl;", "listen 18443 ssl;").replace("listen [::]:443 ssl;", "listen [::]:18443 ssl;"))
    c = open(os.path.join(GOC, "config", "nginx-console-pi.conf"), encoding="utf-8").read()
    c = c.replace("/etc/nginx/console-pi-web-tls/", str(snip) + "/").replace("listen 80 default_server", "listen 18080 default_server").replace("listen [::]:80 default_server", "listen [::]:18080 default_server")
    c = c.replace("listen 127.0.0.1:8880", "listen 127.0.0.1:18880")
    (tmp_path / "cs.conf").write_text(c)
    t = str(tmp_path)
    # real_ip: gia nguon (header X-Test-Ip) de thu IP cong cong/noi bo tren may chi co loopback
    (tmp_path / "nginx.conf").write_text("pid %s/n.pid;\nerror_log %s/e.log;\nevents {}\nhttp {\n access_log off;\n set_real_ip_from 127.0.0.1;\n real_ip_header X-Test-Ip;\n client_body_temp_path %s/b; proxy_temp_path %s/p; fastcgi_temp_path %s/f; uwsgi_temp_path %s/u; scgi_temp_path %s/s;\n include %s/cs.conf;\n}\n" % ((t,) * 8))
    r = subprocess.run([ng, "-c", t + "/nginx.conf", "-p", t], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    for _ in range(40):
        if W.dang_nghe(18080) and W.dang_nghe(18443):
            return ng, t
        time.sleep(0.1)
    raise AssertionError("nginx khong len: " + open(t + "/e.log").read()[-500:])


@pytest.fixture
def nginx_that(mt, request):
    co = request.param
    ng, t = _dung_nginx(mt.tmp, co)
    yield mt
    subprocess.run([ng, "-c", t + "/nginx.conf", "-p", t, "-s", "stop"], capture_output=True)


class _KhongDoi(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _get(duong, nguon, host=None):
    rq = urllib.request.Request("http://127.0.0.1:18080" + duong, headers={"X-Test-Ip": nguon, **({"Host": host} if host else {})})
    try:
        r = urllib.request.build_opener(_KhongDoi).open(rq, timeout=5)
        return r.status, r.headers.get("Location"), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location"), e.read()


NOI_BO = ["127.0.0.1", "::1", "10.1.2.3", "172.16.5.5", "172.31.255.1", "192.168.1.50", "100.64.0.1", "100.127.255.254", "169.254.1.1", "fd12:3456::1", "fe80::1", "fc00::5",
          "::ffff:192.168.1.5", "::ffff:100.100.1.1", "::ffff:127.0.0.1"]
CONG_CONG = ["8.8.8.8", "1.1.1.1", "172.32.0.1", "100.63.255.255", "100.128.0.1", "192.169.0.1", "11.0.0.1", "2001:db8::1", "2a00:1450::1", "::ffff:8.8.8.8"]


@pytest.mark.parametrize("nginx_that", [True], indirect=True)
@pytest.mark.parametrize("nguon", CONG_CONG)
def test_cong80_ip_cong_cong_chi_acme_con_lai_chuyen_https(nginx_that, nguon):
    s, loc, _ = _get("/login", nguon, "demo.example.org")
    assert s == 301 and loc == "https://demo.example.org/login", (nguon, s, loc)
    s, loc, _ = _get("/login?u=1&p=2", nguon, "x.test")
    assert s == 301 and loc == "https://x.test/login?u=1&p=2"
    s, _, body = _get("/.well-known/acme-challenge/tok", nguon)
    assert (s, body) == (200, b"tok.key")                                    # HTTP-01 van toi duoc tu Internet
    assert _get("/.well-known/acme-challenge/khong-co", nguon)[0] == 404      # chi file trong webroot, khong lot vao Flask
    assert _get("/.well-known/acme-challenge/../../etc/passwd", nguon)[0] in (301, 400, 404)      # nginx chuan hoa ../ thanh /etc/passwd -> khong phai acme -> chuyen https; khong bao gio 200
    assert _get("/.well-known/acme-challengeX", nguon)[0] == 301              # tien to gan giong khong duoc lot


@pytest.mark.parametrize("nginx_that", [True], indirect=True)
@pytest.mark.parametrize("nguon", NOI_BO)
def test_cong80_noi_bo_van_nhu_cu(nginx_that, nguon):
    for duong in ("/login", "/", "/term-local/", "/api/status"):
        s, loc, _ = _get(duong, nguon)
        assert s != 301 and not (loc or "").startswith("https://"), (nguon, duong, s, loc)    # khong chuyen https; (503 = Flask chua chay trong bo thu, dung nhu cu)


@pytest.mark.parametrize("nginx_that", [False], indirect=True)
@pytest.mark.parametrize("nguon", CONG_CONG[:3])
def test_doi_chung_chua_bat_ten_mien_cong_80_khong_chan_ai(nginx_that, nguon):
    s, loc, _ = _get("/login", nguon, "demo.example.org")
    assert s != 301 and not (loc or "").startswith("https://")


def _cert_cn(host_sni, cong=18443):
    """Lay CN cua chung chi nginx tra ve cho SNI host_sni (openssl s_client, khong tin CA)."""
    cmd = ["openssl", "s_client", "-connect", "127.0.0.1:%d" % cong] + (["-servername", host_sni] if host_sni else ["-noservername"])
    out = subprocess.run(cmd, input="", capture_output=True, text=True, timeout=15).stdout
    pem = out[out.find("-----BEGIN CERTIFICATE-----"):out.find("-----END CERTIFICATE-----") + 25]
    if not pem:
        return None
    return x509.load_pem_x509_certificate(pem.encode()).subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value


@pytest.mark.parametrize("nginx_that", [True], indirect=True)
def test_sni_ten_mien_that_song_song_voi_ca_noi_bo(nginx_that):
    _cert_that(nginx_that.live, sao=True)
    assert _cert_cn(TEN) == TEN
    assert _cert_cn("DEMO.Example.ORG") == TEN                               # SNI khong phan biet hoa thuong
    noi_bo = _cert_cn(None)
    assert noi_bo and noi_bo != TEN                                           # khong SNI (vao bang IP): chung chi noi bo
    assert _cert_cn("khac.example.org") == noi_bo and _cert_cn("192.0.2.10") == noi_bo


@pytest.mark.parametrize("nginx_that", [True], indirect=True)
def test_chung_chi_ten_mien_hong_khong_lam_nginx_chet_va_khong_anh_huong_ip(nginx_that):
    noi_bo = _cert_cn(None)
    assert noi_bo
    assert _cert_cn(TEN) is None                                             # chua co file that: bat tay cho ten do that bai
    os.makedirs(W.DIR_SNIPPET + "/certs", exist_ok=True)
    for f in ("fullchain", "privkey"):
        open("%s/certs/%s.%s.pem" % (W.DIR_SNIPPET, TEN, f), "w").write("rac")
    assert _cert_cn(TEN) is None
    assert W.dang_nghe(18080) and W.dang_nghe(18443)                          # nginx van song
    assert _cert_cn(None) == noi_bo                                          # nguoi vao bang IP khong bi anh huong
    assert _get("/login", "127.0.0.1")[0] != 301                              # cong 80 van chay
    assert subprocess.run(["nginx", "-t", "-c", str(nginx_that.tmp / "nginx.conf"), "-p", str(nginx_that.tmp)], capture_output=True).returncode == 0   # nginx -t khong biet cert hong -> khong ep go file


def test_nginx_t_khong_co_thu_muc_include_van_qua(tmp_path):
    """Nang cap tu ban cu: thu muc console-pi-web-tls khong ton tai -> include glob *.map va *.conf deu rong, nginx -t qua."""
    ng = shutil.which("nginx")
    if not ng:
        pytest.skip("may nay khong co nginx")
    c = open(os.path.join(GOC, "config", "nginx-console-pi.conf"), encoding="utf-8").read()
    c = c.replace("/etc/nginx/console-pi-web-tls/", str(tmp_path / "khong-co") + "/").replace("listen 80 default_server", "listen 18080 default_server").replace("listen [::]:80 default_server", "listen [::]:18080 default_server").replace("listen 127.0.0.1:8880", "listen 127.0.0.1:18880")
    (tmp_path / "cs.conf").write_text(c)
    t = str(tmp_path)
    (tmp_path / "nginx.conf").write_text("pid %s/n.pid;\nerror_log %s/e.log;\nevents {}\nhttp {\n access_log off;\n client_body_temp_path %s/b; proxy_temp_path %s/p; fastcgi_temp_path %s/f; uwsgi_temp_path %s/u; scgi_temp_path %s/s;\n include %s/cs.conf;\n}\n" % ((t,) * 8))
    r = subprocess.run([ng, "-t", "-c", t + "/nginx.conf", "-p", t], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_unit_nginx_go_ca_map_khi_loi():
    s = open(os.path.join(GOC, "systemd", "nginx.service")).read()
    pre = [d for d in s.splitlines() if d.startswith("ExecStartPre=-/bin/sh")][0]
    assert "*.map" in pre and "*.conf" in pre


# ------------------------------------------------------------------ trang web: chi Super Admin, CSRF, thoat HTML
def test_trang_chi_super_admin_vao_duoc(app, kho, mt):
    thuong, _ = dn(app, "nv.thuong", [])
    for m, p in (("get", "/truy-cap-ngoai"), ("post", "/truy-cap-ngoai/lay-chung-chi"), ("post", "/truy-cap-ngoai/tat")):
        assert getattr(thuong, m)(p, environ_overrides=ENV, **({"data": {"ten": TEN, "csrf": csrf(thuong)}} if m == "post" else {})).status_code == 403, p
    sa, _ = dn(app, "super.ad", [], super_admin=True)
    r = sa.get("/truy-cap-ngoai", environ_overrides=ENV)
    t = r.get_data(as_text=True)
    assert r.status_code == 200 and "Cloudflare Tunnel" in t and "Tailscale" in t and "VPN" in t and "Mở cổng modem" in t and "cả 80 và 443" in t and "/cai-ca" in t


def test_post_khong_csrf_bi_chan_va_khong_chay_gi(app, kho, mt, monkeypatch):
    sa, _ = dn(app, "super.ad", [], super_admin=True)
    monkeypatch.setattr(T, "lay_chung_chi", lambda t: pytest.fail("khong duoc chay khi thieu CSRF"))
    monkeypatch.setattr(T, "tat", lambda: pytest.fail("khong duoc chay khi thieu CSRF"))
    sa.get("/truy-cap-ngoai", environ_overrides=ENV)
    assert sa.post("/truy-cap-ngoai/lay-chung-chi", data={"ten": TEN}, environ_overrides=ENV).status_code == 403
    assert sa.post("/truy-cap-ngoai/tat", data={"csrf": "sai"}, environ_overrides=ENV).status_code == 403


def test_trang_thieu_certbot_noi_ro_va_ten_xau_khong_vao_html(app, kho, mt, monkeypatch):
    monkeypatch.setattr(T.shutil, "which", lambda x: None)
    sa, _ = dn(app, "super.ad", [], super_admin=True)
    assert "sudo apt install certbot" in sa.get("/truy-cap-ngoai", environ_overrides=ENV).get_data(as_text=True)
    xau = '"><script>alert(1)</script>'
    T._luu(ten=xau, loi='<img src=x onerror=1>')
    t = sa.get("/truy-cap-ngoai", environ_overrides=ENV).get_data(as_text=True)
    assert "<script>alert(1)" not in t and "<img src=x" not in t


def test_trang_bam_lay_chung_chi_ten_xau_bao_loi(app, kho, mt, monkeypatch):
    _certbot_gia(mt.tmp, monkeypatch)
    sa, _ = dn(app, "super.ad", [], super_admin=True)
    r = sa.post("/truy-cap-ngoai/lay-chung-chi", data={"ten": "a.vn;}", "csrf": csrf(sa)}, environ_overrides=ENV)
    assert r.status_code == 200 and "không hợp lệ" in r.get_data(as_text=True) and not (mt.tmp / "certbot.args").exists()


def test_trang_dang_bat_hien_han_va_con_ngay(app, kho, mt, monkeypatch):
    _cert_that(mt.live)
    T._luu(ten=TEN, bat=True, loi=None)
    monkeypatch.setattr(T.shutil, "which", lambda x: "/usr/bin/" + x)
    monkeypatch.setattr(T.subprocess, "run", lambda *a, **k: types.SimpleNamespace(returncode=0))
    sa, _ = dn(app, "super.ad", [], super_admin=True)
    t = sa.get("/truy-cap-ngoai", environ_overrides=ENV).get_data(as_text=True)
    assert "https://%s/" % TEN in t and "hết hạn" in t and "còn 8" in t and "Tắt và gỡ" in t


# ------------------------------------------------------------------ VPN/Tailscale: IP giao dien duoc CA noi bo bao trum (kiem trong ma that)
def test_ip_giao_dien_tun_wg_tailscale_duoc_ca_bao_trum(mt, monkeypatch):
    ip_a = """1: lo    inet 127.0.0.1/8 scope host lo
2: ens34    inet 192.168.110.31/24 brd 192.168.110.255 scope global ens34
5: tailscale0    inet 100.101.102.103/32 scope global tailscale0
6: wg0    inet 10.8.0.1/24 scope global wg0
7: tun0    inet 10.9.0.6 peer 10.9.0.5/32 scope global tun0
8: docker0    inet 172.17.0.1/16 scope global docker0
"""
    monkeypatch.undo()
    monkeypatch.setattr(W.subprocess, "run", lambda *a, **k: types.SimpleNamespace(stdout=ip_a, returncode=0))
    monkeypatch.setattr(W.socket, "gethostbyname_ex", lambda h: (h, [], []))
    ips = W.dia_chi_can_bao_trum()[0]
    assert {"100.101.102.103", "10.8.0.1", "10.9.0.6", "192.168.110.31"} <= ips      # doi chung: docker0 (mang ao) khong vao
    assert "172.17.0.1" not in ips


def test_cai_dat_va_nang_cap_cai_certbot_thieu_goi_chi_bao():
    for f in ("install.sh", "tools/cap-nhat-pi.sh"):
        t = open(os.path.join(GOC, f), encoding="utf-8").read()
        assert t.count("install -y -qq certbot") >= 1, f
        for dong in [d for d in t.splitlines() if "install -y -qq certbot" in d]:
            assert "||" in dong, (f, dong)                                   # thieu goi/mang: chi canh bao, khong chan cai dat
    for f in ("install.sh", "tools/cap-nhat-pi.sh"):
        assert subprocess.run(["bash", "-n", os.path.join(GOC, f)]).returncode == 0


def test_map_tro_vao_ban_sao_worker_doc_duoc_khong_phai_live(mt):
    m = T.conf_map(TEN)
    assert "/etc/letsencrypt" not in m and mt.live.name not in m and W.DIR_SNIPPET + "/certs/" + TEN + ".privkey.pem" in m


def test_lay_chung_chi_tao_ban_sao_quyen_dung_va_hook_gia_han(mt, monkeypatch):
    _certbot_gia(mt.tmp, monkeypatch)
    _bat_gia(monkeypatch, mt)
    _cert_that(mt.live)
    assert T.lay_chung_chi(TEN)[0]
    for f in ("fullchain", "privkey"):
        p = mt.snip / "certs" / ("%s.%s.pem" % (TEN, f))
        assert p.exists() and oct(p.stat().st_mode & 0o777) == "0o640" and p.read_bytes() == (mt.live / TEN / (f + ".pem")).read_bytes()
    assert oct((mt.snip / "certs").stat().st_mode & 0o777) == "0o750"
    hook = open(T.HOOK).read()
    assert hook.startswith("#!/bin/sh") and '"%s" ] || exit 0' % TEN in hook and subprocess.run(["sh", "-n", T.HOOK]).returncode == 0


def test_hook_gia_han_chep_ban_moi_va_bo_qua_ten_khac(mt, tmp_path):
    (mt.snip / "certs").mkdir(parents=True)
    _cert_that(mt.live)
    hook = tmp_path / "hook.sh"
    hook.write_text(T.hook_gia_han(TEN, os.getgid()).replace("nginx -t -q && systemctl reload nginx", "true"))
    ok = subprocess.run(["sh", str(hook)], env={**os.environ, "RENEWED_LINEAGE": str(mt.live / TEN)}, capture_output=True)
    assert ok.returncode == 0 and (mt.snip / "certs" / (TEN + ".privkey.pem")).read_bytes() == (mt.live / TEN / "privkey.pem").read_bytes()
    khac = _cert_that(mt.live, ten="khac.example.org")
    subprocess.run(["sh", str(hook)], env={**os.environ, "RENEWED_LINEAGE": str(khac)}, capture_output=True)       # doi chung: chung chi ten khac khong bi chep de len
    assert (mt.snip / "certs" / (TEN + ".privkey.pem")).read_bytes() == (mt.live / TEN / "privkey.pem").read_bytes()
    assert not (mt.snip / "certs" / "khac.example.org.privkey.pem").exists()


def test_tat_khong_xoa_chung_chi_co_san_tu_truoc(mt, monkeypatch):
    _certbot_gia(mt.tmp, monkeypatch)
    _bat_gia(monkeypatch, mt)
    _cert_that(mt.live)                                                   # da co (cai tay) truoc khi bat
    assert T.lay_chung_chi(TEN)[0]
    (mt.tmp / "certbot.args").unlink()
    assert T.tat()[0]
    assert not (mt.tmp / "certbot.args").exists()                          # khong goi certbot delete
    assert not (mt.snip / "certs").exists()                                # ban sao khoa da xoa


def test_nhom_nginx_khong_co_thi_bat_loi_va_hoan_tac(mt, monkeypatch):
    _certbot_gia(mt.tmp, monkeypatch)
    _bat_gia(monkeypatch, mt)
    _cert_that(mt.live)
    monkeypatch.setattr(W, "_nhom_nginx", lambda: None)
    ok, tb = T.lay_chung_chi(TEN)
    assert not ok and os.listdir(mt.snip) == []
