# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""HTTPS cong 443 cho giao dien web (2.0.15). CA RIENG CHO WEB, tach han CA cua agent (uem_pki): nguoi dung cai CA nay vao may ho nen
CA phai that nho:
  * nameConstraints (critical) chi cho dung cac IP (/32) va ten cua chinh Console nay -> ke co khoa CA cung khong gia duoc trang khac.
  * khoa CA 0600 trong thu muc 0700 (root), chi o may nay.
  * Console doi IP ma CA khong con bao trum -> cap CA MOI (khoa cu bi xoa); nguoi dung phai cai lai CA (trang /cai-ca noi ro).
nginx: file nho /etc/nginx/console-pi-web-tls/https.conf duoc `include` tu khoi server cong 80. Loi chung chi/nginx -t -> go file do
(doi duoi .hong), nginx van len cong 80. Cong 80 KHONG bi chuyen huong.
"""
import datetime
import grp
import ipaddress
import json
import os
import re
import socket
import subprocess
import time

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from consolesystem.core import duongdan as DD
from consolesystem.core.nhatky import bo_qua as _bo_qua
from consolesystem.core.store import ghi_nguyen_tu

DIR_SNIPPET = "/etc/nginx/console-pi-web-tls"
FILE_NGINX = DIR_SNIPPET + "/https.conf"
HAN_CA_NGAY = 3650
HAN_LA_NGAY = 800
CON_LAI_TOI_THIEU = datetime.timedelta(days=30)


def _dir_pki():
    return DD.DIR_PKI if DD.BO_CUC_MOI else os.path.join(DD.THU_MUC_DU_LIEU, "trienkhai", "pki")      # cung cho voi CA agent (features/uem/uem_pki.py)


def _dir():
    d = os.path.join(_dir_pki(), "web")
    os.makedirs(d, mode=0o700, exist_ok=True)
    os.chmod(_dir_pki(), 0o700)
    os.chmod(d, 0o700)
    return d


def _p(ten):
    return os.path.join(_dir(), ten)


def _doc(ten):
    with open(_p(ten), "rb") as f:
        return f.read()


def _ghi(ten, data, mode=0o600):
    ghi_nguyen_tu(_p(ten), data, mode)


def _pem_khoa(k):
    return k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def _khoa_moi():
    return ec.generate_private_key(ec.SECP384R1())


def _nhom_nginx():
    """gid cua nhom worker nginx (dong `user` trong nginx.conf, mac dinh www-data) hoac None. Worker doc chung chi LUC BAT TAY khi ssl_certificate dung bien (master root chi doc luc khoi dong)."""
    try:
        with open("/etc/nginx/nginx.conf", encoding="utf-8") as f:
            m = re.search(r"^\s*user\s+([\w.-]+)(?:\s+([\w.-]+))?\s*;", f.read(), re.M)
    except OSError:
        m = None
    for ten in ((m.group(2) or m.group(1)) if m else None, "www-data"):
        try:
            return grp.getgrnam(ten).gr_gid if ten else None
        except KeyError:
            continue
    return None


def ban_sao(nguon, ten):
    """Chep (chung chi|khoa) vao DIR_SNIPPET/certs (root:nhom-nginx 0750, tep 0640) de worker nginx doc duoc khi chon chung chi theo SNI. Chi dung khi co ten-mien.map. Loi -> OSError."""
    gid = _nhom_nginx()
    if gid is None:
        raise OSError("không tìm thấy nhóm của nginx (www-data)")
    d = DIR_SNIPPET + "/certs"
    os.makedirs(d, exist_ok=True)
    os.chmod(d, 0o750)
    os.chown(d, -1, gid)
    with open(nguon, "rb") as f:
        ghi_nguyen_tu(d + "/" + ten, f.read(), 0o640)
    os.chown(d + "/" + ten, -1, gid)


def _ips_may():
    """Moi dia chi IPv4 cua may nay (ip -4 -o addr + ten may)."""
    ra = set()
    try:
        out = subprocess.run(["ip", "-4", "-o", "addr"], capture_output=True, text=True, timeout=5).stdout
        for m in re.finditer(r"^\d+:\s+(\S+)\s+inet (\d+\.\d+\.\d+\.\d+)/", out, re.M):
            if not m.group(1).startswith(("docker", "br-", "veth", "virbr", "cni", "flannel")):     # mang ao cua container hay doi, khong ai vao Console bang no
                ra.add(m.group(2))
    except (OSError, subprocess.SubprocessError) as _loi:
        _bo_qua(_loi)
    try:
        ra |= set(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    return ra


def dia_chi_can_bao_trum():
    """(cac IPv4, cac ten DNS) ma chung chi phai bao trum. IP link-local 169.254.x.x khong tinh (hay doi, khong ai vao bang no)."""
    ips = {i for i in _ips_may() if not i.startswith("169.254.")} | {"127.0.0.1"}
    # KHONG dua "domain" cua agent vao CA: nguoi khong phai Super Admin sua duoc o do (dat "com" la CA gia duoc moi trang .com). Ten may cung chi lay nhan dau.
    ten = (socket.gethostname() or "").split(".")[0] or "console-system"
    dns = {ten, ten + ".local", "console-system.local"}
    return ips, {d for d in dns if re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9._-]{0,251}[A-Za-z0-9])?", d)}


def _het_han(c):
    """not_valid_after co mui gio UTC; cryptography < 42 (Debian 12 / ban i386) chua co thuoc tinh *_utc."""
    d = getattr(c, "not_valid_after_utc", None)
    return d if d is not None else c.not_valid_after.replace(tzinfo=datetime.timezone.utc)


def _ten(cn):
    return x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Console System"), x509.NameAttribute(NameOID.COMMON_NAME, cn)])


def _cho_phep(ca_cert):
    """(set IP, set DNS) CA cho phep, doc tu nameConstraints."""
    try:
        nc = ca_cert.extensions.get_extension_for_class(x509.NameConstraints).value
    except x509.ExtensionNotFound:
        return set(), set()
    ips = {str(s.value.network_address) for s in (nc.permitted_subtrees or []) if isinstance(s, x509.IPAddress) and s.value.prefixlen == 32}
    dns = {s.value for s in (nc.permitted_subtrees or []) if isinstance(s, x509.DNSName)}
    return ips, dns


def _ca_doc_duoc():
    try:
        c = x509.load_pem_x509_certificate(_doc("web-ca.pem"))
        pub = serialization.PublicFormat.SubjectPublicKeyInfo
        k = serialization.load_pem_private_key(_doc("web-ca.key"), None)
        if k.public_key().public_bytes(serialization.Encoding.PEM, pub) != c.public_key().public_bytes(serialization.Encoding.PEM, pub):
            return None                                   # khoa va pem lech (mat dien giua hai lan ghi) -> cap CA moi
        return c
    except (OSError, ValueError):
        return None


def _tao_ca(ips, dns, ly_do=None):
    k = _khoa_moi()
    now = datetime.datetime.now(datetime.timezone.utc)
    ten = socket.gethostname() or "console-system"
    cho = [x509.IPAddress(ipaddress.ip_network(i + "/32")) for i in sorted(ips)] + [x509.DNSName(d) for d in sorted(dns)]
    c = (x509.CertificateBuilder().subject_name(_ten("Console System Web CA (%s)" % ten)).issuer_name(_ten("Console System Web CA (%s)" % ten))
         .public_key(k.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=HAN_CA_NGAY))
         .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
         .add_extension(x509.KeyUsage(digital_signature=False, key_cert_sign=True, crl_sign=True, content_commitment=False, key_encipherment=False,
                                      data_encipherment=False, key_agreement=False, encipher_only=False, decipher_only=False), critical=True)
         .add_extension(x509.NameConstraints(permitted_subtrees=cho, excluded_subtrees=None), critical=True)
         .add_extension(x509.SubjectKeyIdentifier.from_public_key(k.public_key()), critical=False)
         .sign(k, hashes.SHA384()))
    _ghi("web-ca.key", _pem_khoa(k))
    _ghi("web-ca.pem", c.public_bytes(serialization.Encoding.PEM), 0o644)
    _ghi("trang-thai.json", json.dumps({"ca_cap_luc": time.time(), "ly_do": ly_do or "tao lan dau"}).encode(), 0o644)
    return c, k


def ca():
    """(chung_chi, khoa) cua CA web, dam bao CA bao trum dung dia chi hien tai (khong thi cap CA moi). Tra them co `ca_moi`."""
    ips, dns = dia_chi_can_bao_trum()
    c = _ca_doc_duoc()
    if c is not None:
        pi, pd = _cho_phep(c)
        con = _het_han(c) - datetime.datetime.now(datetime.timezone.utc)
        if ips <= pi and dns <= pd and con > CON_LAI_TOI_THIEU * 12:
            return c, serialization.load_pem_private_key(_doc("web-ca.key"), None), False
        ly_do = "IP/ten doi (%s)" % ", ".join(sorted((ips - pi) | (dns - pd))) if (ips - pi) | (dns - pd) else "CA sap het han"
        # CA cu: bo khoa; chi giu phan cong khai de nguoi dung biet cai nao la cu
        try:
            os.replace(_p("web-ca.pem"), _p("web-ca.cu.pem"))
            os.remove(_p("web-ca.key"))
        except OSError as _loi:
            _bo_qua(_loi)
    else:
        ly_do = None
    c, k = _tao_ca(ips, dns, ly_do)
    return c, k, True


def _la_hop_le(ca_c, ips, dns):
    try:
        c = x509.load_pem_x509_certificate(_doc("web.pem"))
        san = c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        co_ip = {str(i) for i in san.get_values_for_type(x509.IPAddress)}
        co_dns = set(san.get_values_for_type(x509.DNSName))
        ca_c.public_key().verify(c.signature, c.tbs_certificate_bytes, ec.ECDSA(c.signature_hash_algorithm))
        pub = serialization.PublicFormat.SubjectPublicKeyInfo
        if serialization.load_pem_private_key(_doc("web.key"), None).public_key().public_bytes(serialization.Encoding.PEM, pub) != c.public_key().public_bytes(serialization.Encoding.PEM, pub):
            return False                                  # khoa va chung chi lech nhau (nginx -t se hong)
        return ips <= co_ip and dns <= co_dns and _het_han(c) - datetime.datetime.now(datetime.timezone.utc) > CON_LAI_TOI_THIEU
    except (OSError, ValueError, TypeError, x509.ExtensionNotFound, InvalidSignature) as _loi:
        _bo_qua(_loi)
        return False


def chung_chi_may_chu():
    """Dam bao CA + chung chi la (leaf) khop dia chi hien tai. Tra True neu vua cap moi cai nao (nginx can nap lai)."""
    ca_c, ca_k, ca_moi = ca()
    ips, dns = dia_chi_can_bao_trum()
    if not ca_moi and os.path.exists(_p("web.key")) and _la_hop_le(ca_c, ips, dns):
        chain = _doc("web.pem") + b"\n" + _doc("web-ca.pem")
        if not os.path.exists(_p("web-chain.pem")) or _doc("web-chain.pem") != chain:        # chain hong/lech (mat dien...) -> ghi lai, nginx -t moi qua
            _ghi("web-chain.pem", chain, 0o644)
        return False
    k = _khoa_moi()
    now = datetime.datetime.now(datetime.timezone.utc)
    ten = sorted(dns)[0]
    san = [x509.IPAddress(ipaddress.ip_address(i)) for i in sorted(ips)] + [x509.DNSName(d) for d in sorted(dns)]
    c = (x509.CertificateBuilder().subject_name(_ten(ten)).issuer_name(ca_c.subject).public_key(k.public_key())
         .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=HAN_LA_NGAY))
         .add_extension(x509.SubjectAlternativeName(san), critical=False)
         .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
         .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=False, crl_sign=False, content_commitment=False, key_encipherment=False,
                                      data_encipherment=False, key_agreement=False, encipher_only=False, decipher_only=False), critical=True)
         .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
         .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_c.public_key()), critical=False)
         .sign(ca_k, hashes.SHA384()))
    _ghi("web.key", _pem_khoa(k))
    _ghi("web.pem", c.public_bytes(serialization.Encoding.PEM), 0o644)
    _ghi("web-chain.pem", c.public_bytes(serialization.Encoding.PEM) + b"\n" + _doc("web-ca.pem"), 0o644)   # chain luon di cung leaf
    return True


def ca_pem():
    """Noi dung CA web (cong khai) de nguoi dung tai ve. Khong tao/doi gi: None neu chua co."""
    try:
        return _doc("web-ca.pem")
    except OSError:
        return None


def ca_sha256():
    p = ca_pem()
    return x509.load_pem_x509_certificate(p).fingerprint(hashes.SHA256()).hex().upper() if p else None


def thong_tin():
    """Cho trang /cai-ca: dau van tay, IP/ten duoc bao trum, han, va co can cai lai CA khong (CA vua duoc cap moi)."""
    p = ca_pem()
    if not p:
        return None
    c = x509.load_pem_x509_certificate(p)
    ips, dns = _cho_phep(c)
    try:
        with open(_p("trang-thai.json"), encoding="utf-8") as f:
            tt = json.load(f)
    except (OSError, ValueError):
        tt = {}
    return {"sha256": c.fingerprint(hashes.SHA256()).hex().upper(), "ips": sorted(ips), "dns": sorted(dns),
            "het_han": _het_han(c).date().isoformat(), "cap_luc": tt.get("ca_cap_luc"), "ly_do": tt.get("ly_do"),
            "da_doi": os.path.exists(_p("web-ca.cu.pem")), "dang_nghe": dang_nghe()}


def ssl_chi_thi():
    """3 dong ssl_certificate/_key/protocols (dung chung cho cong 443 va cac cong HTTPS khac cua Console, vd Giam sat)."""
    d = _dir()
    # ten-mien.map (core/ten_mien.py) co mat -> chon chung chi theo SNI (ten mien that), mac dinh van CA noi bo; khong thi nhu cu
    cert, khoa = ("$cs_ssl_cert", "$cs_ssl_key") if os.path.exists(DIR_SNIPPET + "/ten-mien.map") else (d + "/web-chain.pem", d + "/web.key")
    return f"""ssl_certificate     {cert};
ssl_certificate_key {khoa};
ssl_protocols TLSv1.2 TLSv1.3;"""


def nginx_conf():
    return f"""# Console System - HTTPS cong 443 (2.0.15). Tao tu dong boi core/web_tls.py - KHONG sua tay.
# File nay duoc include tu khoi server cong 80. Loi chung chi -> file bi go (.hong), cong 80 van chay.
listen 443 ssl;
listen [::]:443 ssl;
{ssl_chi_thi()}
ssl_session_cache shared:cs_ssl:2m;
ssl_session_timeout 1h;
"""


def dang_nghe(cong=443):
    try:
        socket.create_connection(("127.0.0.1", cong), timeout=2).close()
        return True
    except OSError:
        return False


def _go_file(ghi_chu=""):
    """Bo file include de nginx tro ve chi cong 80. Tra thong diep."""
    try:
        os.replace(FILE_NGINX, FILE_NGINX + ".hong")
    except OSError as _loi:
        _bo_qua(_loi)
    return ghi_chu


def _nginx_dang_chay():
    return subprocess.run(["systemctl", "is-active", "--quiet", "nginx"], timeout=15).returncode == 0


def bat(ep_nap=False):
    """Tao CA/chung chi neu thieu + ghi include + nginx -t + nap lai. Loi: go include, nginx van len cong 80. Tra (ok, thong diep). Can root."""
    try:
        ep_nap = chung_chi_may_chu() or ep_nap          # chung chi vua doi ma noi dung file giu nguyen: van phai nap lai nginx
        if os.path.exists(DIR_SNIPPET + "/ten-mien.map"):           # chon theo SNI: worker nginx phai doc duoc ban sao cua chung chi noi bo
            ban_sao(_p("web-chain.pem"), "web-chain.pem")
            ban_sao(_p("web.key"), "web.key")
        moi = nginx_conf()
    except Exception as e:
        _go_file()
        return False, f"Không tạo được chứng chỉ HTTPS (cổng 80 vẫn chạy bình thường): {e}"
    cu = None
    try:
        with open(FILE_NGINX, encoding="utf-8") as f:
            cu = f.read()
    except OSError:
        pass
    try:
        os.makedirs(DIR_SNIPPET, exist_ok=True)
        if cu != moi:
            with open(FILE_NGINX, "w", encoding="utf-8") as f:
                f.write(moi)
            os.chmod(FILE_NGINX, 0o644)
    except OSError as e:
        return False, f"Không ghi được {FILE_NGINX} (cần root): {e}"
    t = subprocess.run(["nginx", "-t"], capture_output=True, text=True, timeout=30)
    if t.returncode != 0:
        _go_file()                            # loi thuong do chung chi/khoa chu khong do noi dung file nay -> tra ban cu cung vo ich: go han
        return False, "Cấu hình nginx cho HTTPS bị lỗi, đã gỡ (cổng 80 vẫn chạy): " + (t.stderr or t.stdout)[-300:]
    if not _nginx_dang_chay():
        return True, "Đã ghi cấu hình HTTPS; cổng 443 sẽ mở khi nginx chạy."
    if cu == moi and not ep_nap and dang_nghe():
        return True, "HTTPS cổng 443 đã bật."
    r = subprocess.run(["systemctl", "reload", "nginx"], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        subprocess.run(["nginx", "-s", "reload"], capture_output=True, text=True, timeout=60)
    for _ in range(10):
        if dang_nghe():
            return True, "Đã bật HTTPS cổng 443."
        time.sleep(0.5)
    _go_file()
    subprocess.run(["systemctl", "reload", "nginx"], capture_output=True, text=True, timeout=60)
    return False, "Đã nạp nginx nhưng cổng 443 chưa mở (cổng bị chiếm?). Đã gỡ HTTPS, cổng 80 vẫn chạy."


def _conf_co_include(duong="/etc/nginx/sites-available/console-pi.conf"):
    try:
        with open(duong, encoding="utf-8") as f:
            return "console-pi-web-tls" in f.read()
    except OSError:
        return False


def khoi_dong():
    """Goi luc dashboard khoi dong (ca may cai moi lan may nang cap): co file include -> chi can chung chi con dung dia chi, khong thi bat lai.
    May chua bat HTTPS (khong co file include): bat lan dau. Moi loi deu nuot-va-ghi, khong lam hong dashboard."""
    try:
        if os.geteuid() != 0 or os.environ.get("CONSOLE_PI_DATA") or not _conf_co_include():      # khong phai root / thu muc du lieu thu (test) / nginx chua co dong include (ban cu): khong dung toi /etc
            return
        ok, tb = bat()
        if not ok:
            _bo_qua(RuntimeError(tb), "web_tls")
    except Exception as _loi:
        _bo_qua(_loi)
