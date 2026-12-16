# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Ten mien + chung chi Let's Encrypt (2.0.15, public qua modem chi mo 443). Chi Super Admin (route mac dinh-tu-choi, xem core/phan_quyen.py).
  * Dung goi Debian `certbot` (webroot HTTP-01). Thieu goi -> chi bao, khong hong gi.
  * nginx: `ten-mien.map` (http) chon chung chi theo SNI, mac dinh van la CA noi bo theo IP; `ten-mien.conf` (server) phuc vu acme-challenge
    va, chi khi nguon la IP CONG CONG, chuyen cong 80 sang https (mat khau khong di dang ro tu Internet). LAN/VPN/Tailscale/loopback dung cong 80 nhu cu.
  * Ten mien KHONG bao gio vao CA noi bo (web_tls.dia_chi_can_bao_trum khong doc file nay).
  * Loi o bat ky buoc nao -> go het file cua tinh nang nay va ve dung trang thai truoc (cong 80 mo nhu cu, HTTPS noi bo van chay)."""
import datetime
import json
import os
import re
import shutil
import subprocess
import threading

from cryptography import x509
from cryptography.hazmat.primitives import serialization

from consolesystem.core import duongdan as DD
from consolesystem.core import web_tls as W
from consolesystem.core.nhatky import bo_qua as _bo_qua
from consolesystem.core.store import ghi_nguyen_tu

LIVE = "/etc/letsencrypt/live"
HOOK = "/etc/letsencrypt/renewal-hooks/deploy/console-system-nginx.sh"
_KHOA = threading.Lock()
_DUOI_CAM = {"local", "localhost", "lan", "internal", "home", "arpa", "test", "invalid", "onion", "example", "corp", "intranet"}
_TEN = re.compile(r"(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")


def chuan_ten(s):
    """Ten mien da kiem chat (chu thuong, khong dau cham cuoi) hoac None. Chi [a-z0-9.-], nhan khong bat/ket bang '-', duoi chu cai: khong chen duoc vao nginx/lenh."""
    s = (s or "").strip().lower()
    if not _TEN.fullmatch(s) or s.rsplit(".", 1)[1] in _DUOI_CAM:
        return None
    return s


def _webroot():
    return os.path.join(DD.THU_MUC_DU_LIEU, "acme-webroot")


def _f(ten):
    return os.path.join(W.DIR_SNIPPET, ten)


def _trang_thai_file():
    return os.path.join(DD.THU_MUC_DU_LIEU, "ten-mien.json")


def doc_trang_thai():
    try:
        with open(_trang_thai_file(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _luu(**kv):
    d = doc_trang_thai()
    d.update(kv)
    ghi_nguyen_tu(_trang_thai_file(), json.dumps(d).encode(), 0o644)


def conf_may_chu():
    """Khoi trong server nginx: acme-challenge + chan cong 80 tu IP cong cong ($cs_nguon_cong_cong tu geo trong config/nginx-console-pi.conf)."""
    return f"""# Console System - ten mien (core/ten_mien.py) - tao tu dong, KHONG sua tay.
location ^~ /.well-known/acme-challenge/ {{ root {_webroot()}; default_type text/plain; }}
set $cs_chan "$scheme$cs_nguon_cong_cong";
if ($uri ~ "^/\\.well-known/acme-challenge/") {{ set $cs_chan ok; }}
if ($cs_chan = http1) {{ return 301 https://$host$request_uri; }}
"""


def conf_map(ten):
    d = W.DIR_SNIPPET + "/certs"            # ban sao worker nginx doc duoc (xem web_tls.ban_sao); KHONG tro vao /etc/letsencrypt/live (root 0700)
    return f"""# Console System - chon chung chi theo SNI (core/ten_mien.py) - tao tu dong, KHONG sua tay.
map $ssl_server_name $cs_ssl_cert {{ hostnames; default {d}/web-chain.pem; {ten} {d}/{ten}.fullchain.pem; }}
map $ssl_server_name $cs_ssl_key  {{ hostnames; default {d}/web.key;       {ten} {d}/{ten}.privkey.pem; }}
"""


def hook_gia_han(ten, gid):
    """Script certbot goi sau moi lan gia han: chep lai ban sao cho worker nginx roi nap lai. Chi tac dong len dung chung chi cua ten mien nay (ten da kiem chat)."""
    d = W.DIR_SNIPPET + "/certs"
    return f"""#!/bin/sh
# Console System (core/ten_mien.py) - tao tu dong
[ "$(basename "$RENEWED_LINEAGE")" = "{ten}" ] || exit 0
for f in fullchain privkey; do
  cp "$RENEWED_LINEAGE/$f.pem" "{d}/{ten}.$f.pem.moi" && chgrp {gid} "{d}/{ten}.$f.pem.moi" && chmod 640 "{d}/{ten}.$f.pem.moi" && mv -f "{d}/{ten}.$f.pem.moi" "{d}/{ten}.$f.pem" || exit 1
done
nginx -t -q && systemctl reload nginx
"""


def _ghi_file(duong, nd):
    os.makedirs(os.path.dirname(duong), exist_ok=True)
    with open(duong, "w", encoding="utf-8") as f:
        f.write(nd)
    os.chmod(duong, 0o644)


def _go():
    shutil.rmtree(W.DIR_SNIPPET + "/certs", ignore_errors=True)     # ban sao khoa
    for t in ("ten-mien.conf", "ten-mien.map"):
        try:
            os.remove(_f(t))
        except FileNotFoundError:
            pass


def _file_du():
    """Ca ten-mien.conf lẫn ten-mien.map con tren dia (nginx.service co the doi chung thanh .hong khi nginx -t loi luc khoi dong)."""
    return all(os.path.exists(_f(t)) for t in ("ten-mien.conf", "ten-mien.map"))


def _hoan_tac(ly_do):
    _go()
    ok, tb = W.bat(ep_nap=True)
    _luu(bat=False, loi=ly_do + ("" if ok else " (và HTTPS nội bộ chưa nạp lại được: %s)" % tb))
    return False, ly_do


def _doc_cert(ten):
    """(not_after, loi) cua chung chi that, kiem khop khoa va ten."""
    try:
        with open(os.path.join(LIVE, ten, "fullchain.pem"), "rb") as f:
            c = x509.load_pem_x509_certificate(f.read())
        with open(os.path.join(LIVE, ten, "privkey.pem"), "rb") as f:
            k = serialization.load_pem_private_key(f.read(), None)
        pub = serialization.PublicFormat.SubjectPublicKeyInfo
        if k.public_key().public_bytes(serialization.Encoding.PEM, pub) != c.public_key().public_bytes(serialization.Encoding.PEM, pub):
            return None, "khóa và chứng chỉ không khớp"
        if ten not in c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName):
            return None, "chứng chỉ không có tên " + ten
        return W._het_han(c), None
    except (OSError, ValueError, TypeError, x509.ExtensionNotFound) as e:
        return None, "không đọc được chứng chỉ: %s" % type(e).__name__


def lay_chung_chi(ten_nhap):
    """Bat tinh nang + xin chung chi. Tra (ok, thong diep). Can root. Loi -> hoan tac het."""
    ten = chuan_ten(ten_nhap)
    if not ten:
        return False, "Tên miền không hợp lệ (chỉ chữ thường a-z, số, dấu - và dấu chấm; ví dụ console.congty.vn)."
    if not shutil.which("certbot"):
        return False, "Chưa cài gói certbot. Chạy: sudo apt install certbot (máy cần Internet), rồi thử lại."
    if not _KHOA.acquire(blocking=False):
        return False, "Đang có một lần lấy chứng chỉ chạy, đợi xong rồi thử lại."
    dang_chay = False

    def that_bai(ly):
        """Dang chay tot thi GIU NGUYEN cau hinh (chi ghi loi); chua chay/da hong thi hoan tac het."""
        if not dang_chay:
            return _hoan_tac(ly)
        _luu(loi=ly)
        return False, ly
    try:
        cu = doc_trang_thai()
        dang_chay = bool(cu.get("bat")) and _file_du()
        if dang_chay and cu.get("ten") != ten:
            return False, "Đang bật cho tên miền %s. Muốn đổi sang tên khác, bấm \"Tắt và gỡ chứng chỉ\" trước." % cu.get("ten")
        os.makedirs(_webroot(), mode=0o755, exist_ok=True)
        os.chmod(_webroot(), 0o755)
        if not dang_chay:
            _luu(ten=ten, loi=None)
            _go()
            _ghi_file(_f("ten-mien.conf"), conf_may_chu())          # buoc 1: chi acme + chan cong 80 cong cong (chua co map)
            ok, tb = W.bat(ep_nap=True)
            if not ok:
                return _hoan_tac("Không nạp được cấu hình nginx: " + tb)
            # chung chi cung ten da co tu truoc (cai tay) thi tat() KHONG xoa; chay lai sau lan loi/lan truoc cua chinh ta thi van la cua ta
            _luu(cert_cua_ta=not os.path.isdir(os.path.join(LIVE, ten)) or (cu.get("ten") == ten and bool(cu.get("cert_cua_ta"))))
        try:
            r = subprocess.run(["certbot", "certonly", "--webroot", "-w", _webroot(), "-d", ten, "--cert-name", ten, "--non-interactive", "--agree-tos",
                                "--register-unsafely-without-email", "--keep-until-expiring"], capture_output=True, text=True, timeout=240)
        except (OSError, subprocess.SubprocessError) as e:
            return that_bai("Không chạy được certbot: %s" % type(e).__name__)
        if r.returncode != 0:
            return that_bai("Let's Encrypt từ chối hoặc không tới được máy này (cổng 80 phải mở từ Internet và tên miền phải trỏ về modem): "
                             + (r.stdout + r.stderr).strip()[-400:])
        han, loi = _doc_cert(ten)
        if loi:
            return that_bai("Chứng chỉ vừa lấy không dùng được: " + loi)
        _ghi_file(_f("ten-mien.map"), conf_map(ten))                # buoc 2: chi sau khi chung chi that da kiem moi cho SNI
        for f in ("fullchain", "privkey"):
            W.ban_sao(os.path.join(LIVE, ten, f + ".pem"), "%s.%s.pem" % (ten, f))
        _ghi_file(HOOK, hook_gia_han(ten, W._nhom_nginx()))
        os.chmod(HOOK, 0o755)
        ok, tb = W.bat(ep_nap=True)
        if not ok:
            return that_bai("Không nạp được HTTPS theo tên miền: " + tb)
        subprocess.run(["systemctl", "enable", "--now", "certbot.timer"], capture_output=True, text=True, timeout=60)      # Debian da bat san; lenh nay chi de chac
        _luu(bat=True, loi=None)
        return True, "Đã bật https://%s/ (chứng chỉ hết hạn %s, tự gia hạn)." % (ten, han.date().isoformat())
    except Exception as e:                     # moi loi bat ngo deu hoan tac (tru khi dang chay tot: giu nguyen), khong de nginx o nua chung
        _bo_qua(e)
        return that_bai("Lỗi bất ngờ: %s" % type(e).__name__)
    finally:
        _KHOA.release()


def tat():
    """Tat: go file nginx (cong 80 mo lai nhu cu), xoa chung chi (certbot delete) de khong gia han nua. Tra (ok, thong diep)."""
    with _KHOA:
        ten = chuan_ten(doc_trang_thai().get("ten"))
        _go()
        ok, tb = W.bat(ep_nap=True)
        _luu(bat=False, loi=None)
        if ten and shutil.which("certbot") and doc_trang_thai().get("cert_cua_ta"):
            subprocess.run(["certbot", "delete", "--cert-name", ten, "--non-interactive"], capture_output=True, text=True, timeout=120)
        return ok, "Đã tắt tên miền; cổng 80 như cũ." if ok else "Đã tắt nhưng nginx báo: " + tb


def thong_tin():
    """Cho trang: ten, bat, han chung chi, loi, co certbot/timer khong."""
    tt = doc_trang_thai()
    ten = chuan_ten(tt.get("ten"))
    hong = bool(tt.get("bat")) and not _file_du()           # nginx.service da go ten-mien.conf/map (.hong): trang thai ghi "bat" nhung thuc te tat
    han, loi_cert = _doc_cert(ten) if ten and tt.get("bat") and not hong else (None, None)
    timer = subprocess.run(["systemctl", "is-active", "--quiet", "certbot.timer"], timeout=15).returncode == 0 if shutil.which("systemctl") else False
    loi_hong = "Tên miền ĐANG TẮT: nginx đã gỡ cấu hình tên miền (nginx báo lỗi lúc khởi động). Bấm \"Lấy chứng chỉ\" để bật lại." if hong else None
    return {"ten": ten or "", "bat": bool(tt.get("bat")) and not hong, "hong": hong, "loi": loi_hong or tt.get("loi") or loi_cert, "certbot": bool(shutil.which("certbot")), "timer": timer,
            "het_han": han.date().isoformat() if han else None,
            "con_lai": (han - datetime.datetime.now(datetime.timezone.utc)).days if han else None}
