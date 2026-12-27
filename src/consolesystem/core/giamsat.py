# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""GIAM SAT (Uptime Kuma 2.5.13 + ban va duong dan con) - NAM TRONG Console, cung nguon, khong cong/ten mien rieng.
Mo hinh: trinh duyet -> nginx (80/443, cung server voi Console) -> /giam-sat (trang Console co khung) -> khung tro /giam-sat/app/ -> auth_request toi Console (/_auth-giamsat)
-> nginx cat tien to -> Kuma 127.0.0.1:3001.
  * Kuma chay bang tai khoan he thong rieng, khong dac quyen (systemd/console-system-kuma.service); du lieu trong thu muc du lieu cua Console (duoc sao luu).
  * Kuma tat dang nhap rieng: Console la cua duy nhat. Cookie Console bi nginx bo truoc khi toi Kuma. Ngoai le DUY NHAT khong can dang nhap: /giam-sat/app/api/push/<ma>.
  * Kuma CUNG NGUON voi Console => nginx ap CSP chat cho moi phan hoi cua Kuma (khong script noi tuyen/eval; tep tai len bi sandbox); ban va Kuma bo chen script (analytics) vao status page.
  * Tuong lua (nft, theo uid): chi root va worker nginx toi duoc 3001; nap luc dich vu khoi dong, khong nap duoc thi dich vu KHONG chay.
Quyen: Super Admin luon vao; nguoi khac chi khi nhom vai tro co chuc nang 'giam-sat' (2 muc; KHONG nam trong nhom tao san) VA da cai 2 lop. Thu quyen -> khoi dong lai Kuma de cat ket noi dang mo."""
import contextlib
import json
import os
import pwd
import re
import stat
import subprocess
import threading
import time

from consolesystem.core import duongdan as DD
from consolesystem.core.nhatky import bo_qua as _bo_qua
from consolesystem.core.store import ghi_nguyen_tu

CONG_NOI_BO = 3001
CONG_CONSOLE = 5000                                  # Flask (nginx auth_request hoi o day)
DICH_VU = "console-system-kuma"
TAI_KHOAN = os.environ.get("CS_KUMA_USER", "console-kuma")      # chi doi khi thu tren may khong cho tai khoan he thong doc ma Kuma (xem bao cao); mac dinh la tai khoan rieng
DIR_CAI = os.environ.get("CS_KUMA_DIR", "/opt/uptime-kuma")      # dat boi systemd/du lich khac; mac dinh noi tools/cai-uptime-kuma.sh cai
DIR_APP = DIR_CAI + "/app"
DIR_NGINX = "/etc/nginx/console-pi-giamsat"          # duoc `include .../*.conf` trong khoi server cua config/nginx-console-pi.conf (rong = khong co gi; khong co dong include = khong anh huong)
FILE_NGINX = DIR_NGINX + "/giamsat.conf"
FILE_NGINX_CU = "/etc/nginx/conf.d/console-pi-giamsat.conf"      # ban chang 1 (cong rieng, chua phat hanh): don neu con
FILE_NGINX_CHINH = "/etc/nginx/sites-available/console-pi.conf"
FLAG_SAN_SANG = os.environ.get("CS_KUMA_FLAG", "/run/console-kuma/san-sang")        # RuntimeDirectory cua dich vu: mat khi dich vu dung; chi ghi SAU khi Kuma da thiet lap xong
BANG_NFT = "console_kuma"
SCRIPT_CAI = os.environ.get("CS_KUMA_SCRIPT", "/opt/console-pi/tools/cai-uptime-kuma.sh")
FILE_UNIT = "/etc/systemd/system/%s.service" % DICH_VU
NGUON_UNIT = ("/opt/console-pi/system/systemd", "/usr/local/share/console-system/systemd", "/opt/console-pi/systemd")      # ban cap nhat OTA / ISO / cai tay
CHUC_NANG = "giam-sat"


def _chay(lenh, **kw):
    """Moi lenh he thong di qua day (test thay the)."""
    return subprocess.run(lenh, capture_output=True, text=True, timeout=kw.pop("timeout", 60), **kw)


def dir_du_lieu():
    return os.path.join(DD.THU_MUC_DU_LIEU, "uptime-kuma")


def _file_bat():
    return os.path.join(DD.THU_MUC_DU_LIEU, "giamsat.bat")


def dang_bat():
    """Admin da bat Giam sat (dau hieu 1 tep, re: goi moi lan ve menu)."""
    return os.path.exists(_file_bat())


def dau_van_tay(pid):
    """starttime (truong 22 cua /proc/<pid>/stat) cua tien trinh, None neu khong con. Chong PID bi dung lai."""
    try:
        with open("/proc/%d/stat" % int(pid), encoding="utf-8") as f:
            return f.read().rsplit(")", 1)[1].split()[19]
    except (OSError, ValueError, IndexError):
        return None


def ghi_san_sang(pid):
    """Co 'san sang' = PID + starttime cua Kuma: hieu luc chi khi dung tien trinh do con song (co cu sot lai khi dich vu chet cung khong mo cong)."""
    ghi_nguyen_tu(FLAG_SAN_SANG, ("%d %s\n" % (pid, dau_van_tay(pid))).encode(), 0o644)


def san_sang():
    """Thu muc co do tai khoan Kuma so huu: khong theo lien ket mem, khong cho FIFO/tep la lam treo (O_NONBLOCK) - chi nhan tep thuong cua chinh nguoi dang doc (root ghi)."""
    try:
        fd = os.open(FLAG_SAN_SANG, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode) or os.fstat(fd).st_uid != os.geteuid():
                return False
            pid, st = os.read(fd, 200).decode("ascii").split()
        finally:
            os.close(fd)
        return dau_van_tay(pid) == st
    except (OSError, ValueError):
        return False


# ------------------------------------------------------------------------------------------------- ai duoc vao
def nguoi_vao_duoc(d):
    """{'uid:ver'} nguoi dang hoat dong co quyen Giam sat theo kho `d`. Doi mat khau/MFA (ver) hay thu quyen/khoa/xoa -> khoa roi khoi tap."""
    from consolesystem.core import nguoidung as ND
    kq = set()
    for uid, u in d["nguoi_dung"].items():
        if u["trang_thai"] != "hoat_dong":
            continue
        if u["super_admin"] or ND.quyen_hieu_luc(uid, d)[0].get(CHUC_NANG) == "toan":
            kq.add("%s:%s" % (uid, u.get("ver")))
    return kq


def sau_khi_doi_nguoi_dung(truoc, sau):
    """Co nguoi mat quyen (hoac bi khoa/xoa/doi khoa phien) -> khoi dong lai Kuma de dut ket noi socket dang mo (nginx chi kiem quyen luc mo ket noi)."""
    if truoc - sau:
        thu_quyen()


def thu_quyen():
    """Khong cho ket noi cu song tiep: restart Kuma (khong chan, loi chi ghi nhat ky). Chi khi dich vu dang chay."""
    try:
        if _chay(["systemctl", "is-active", "--quiet", DICH_VU], timeout=10).returncode == 0:
            subprocess.Popen(["systemctl", "restart", "--no-block", DICH_VU], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        _bo_qua(e, "giamsat.thu_quyen")


def quyet_dinh_cong(n):
    """Ma tra cho nginx auth_request tu `nguoi_hien_tai()` (n). 200 = vao; 401 = chua dang nhap; 403 = khong quyen / chua bat 2 lop; 503 = Kuma chua thiet lap xong. FAIL-CLOSED."""
    if n is None or n.get("cuc_bo"):                 # man hinh Pi khong co dac cach nao o day
        return 401
    if n.get("hong"):
        return 401
    if n.get("cai_mfa"):
        return 403
    nc = n.get("nc")
    if nc is None or not (nc.super_admin or nc.quyen.get(CHUC_NANG) == "toan"):
        return 403
    if not nc.super_admin and not n.get("mfa_da_cai"):        # kuma-2 M2: quyen Giam sat ngang quyen root => nguoi khong phai Super Admin PHAI co 2 lop (du mfa_bat_buoc cua ho dang tat)
        return 403
    return 200 if (dang_bat() and san_sang()) else 503


# ------------------------------------------------------------------------------------------------- tuong lua + nginx
def _uid_nginx():
    """uid worker nginx (dong `user` trong nginx.conf, mac dinh www-data)."""
    ten = "www-data"
    with contextlib.suppress(OSError):
        with open("/etc/nginx/nginx.conf", encoding="utf-8") as f:
            m = re.search(r"^\s*user\s+([\w.-]+)", f.read(), re.M)
        ten = m.group(1) if m else ten
    return pwd.getpwnam(ten).pw_uid


CONG_CONSOLE_NOI_BO = "{ 80, 443, 4822, 5000, 8001-8012, 8880, 8895, 9222 }"      # cong loopback cua Console: tai khoan Kuma khong duoc goi. 80/443: nginx coi loopback la nguon tin cay (Cf-Connecting-Ip); 4822 guacd; 9222 trinh duyet kiosk (CDP); 5000/8880: gia header man hinh cuc bo. Chi TCP.


def nft_luat(uid_nginx, uid_kuma=None):
    """Bang nft RIENG (khong dung luat nao khac): moi ket noi TCP toi 127.0.0.1/::1 cong 3001 tu uid khac root va nginx bi tu choi. Nap nguyen tu (xoa-roi-tao trong 1 giao dich)."""
    uid_nginx = int(uid_nginx)
    cho = "{ 0, %d }" % uid_nginx
    them = ""
    if uid_kuma is not None:
        them = (f"    meta l4proto tcp tcp dport {CONG_CONSOLE_NOI_BO} ip daddr 127.0.0.0/8 meta skuid {int(uid_kuma)} reject with tcp reset\n"
                f"    meta l4proto tcp tcp dport {CONG_CONSOLE_NOI_BO} ip6 daddr ::1 meta skuid {int(uid_kuma)} reject with tcp reset\n")
    return f"""add table inet {BANG_NFT}
delete table inet {BANG_NFT}
table inet {BANG_NFT} {{
  chain output {{
    type filter hook output priority 0; policy accept;
    meta l4proto tcp tcp dport {CONG_NOI_BO} ip daddr 127.0.0.0/8 meta skuid != {cho} reject with tcp reset
    meta l4proto tcp tcp dport {CONG_NOI_BO} ip6 daddr ::1 meta skuid != {cho} reject with tcp reset
{them}  }}
}}
"""


def nap_tuong_lua():
    """Nap luat. Tra (ok, loi). Goi tu ExecStartPre (root): that bai = dich vu khong chay."""
    try:
        r = subprocess.run(["nft", "-f", "-"], input=nft_luat(_uid_nginx(), pwd.getpwnam(TAI_KHOAN).pw_uid), capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError, KeyError) as e:
        return False, str(e)
    return r.returncode == 0, (r.stderr or r.stdout).strip()[-300:]


def go_tuong_lua():
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        subprocess.run(["nft", "delete", "table", "inet", BANG_NFT], capture_output=True, timeout=30)


_TRANG_LOI = ('<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>Uptime Kuma</title></head>'
              '<body style="margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#0b0e14;color:#e3e8ef;font-family:sans-serif;text-align:center">'
              '<div style="padding:16px"><h2 style="color:#38bdf8">%s</h2><p>%s</p></div></body></html>')

# CSP cho MOI phan hoi tu Kuma (nginx dat; CSP/X-Frame-Options cua Kuma bi bo). KHONG unsafe-inline/unsafe-eval cho script: Kuma cung nguon voi Console, script trong trang Kuma = quyen Super Admin.
CSP_KUMA = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; "
            "media-src 'self' data: blob:; manifest-src 'self'; worker-src 'self'; frame-src 'none'; form-action 'none'; base-uri 'self'; object-src 'none'; frame-ancestors 'self'")
CSP_TAI_LEN = "default-src 'none'; style-src 'unsafe-inline'; sandbox"        # tep nguoi dung tai len (/upload/): mo truc tiep cung khong chay duoc gi (opaque origin)
TIEN_TO = "/giam-sat/app"                                                    # PHAI khop CS_BASE trong tools/kuma-ban-va/duong-dan-con.patch (server/cs-base.js)


def _cho_len_kuma(uri_dich, csp, them="", ws=True):
    """Phan chung cua moi location toi Kuma. Khong tin gi tu trinh duyet: bo Cookie/Authorization (Console da xac thuc), bo Set-Cookie/CSP/X-Frame-Options/CORS tu Kuma, dat lai CSP cua Console."""
    return f"""        proxy_pass http://127.0.0.1:{CONG_NOI_BO}{uri_dich};
        proxy_http_version 1.1;
{"        proxy_set_header Upgrade $http_upgrade;" + chr(10) + "        proxy_set_header Connection $connection_upgrade;" if ws else '        proxy_set_header Connection "";'}
        proxy_set_header Host $http_host;
        proxy_set_header Cookie "";
        proxy_set_header Authorization "";
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_hide_header Set-Cookie;           # kuma-2 L1: Kuma (bi chiem) khong ghi de duoc cookie phien Console
        proxy_hide_header Content-Security-Policy;
        proxy_hide_header X-Frame-Options;
        proxy_hide_header X-Content-Type-Options;
        proxy_hide_header Access-Control-Allow-Origin;
        add_header Content-Security-Policy "{csp}" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header X-Frame-Options "SAMEORIGIN" always;
        add_header Referrer-Policy "same-origin" always;
{them}"""


def nginx_conf():
    """Cac location Giam sat, `include` trong khoi server chinh cua Console (80/443/8880/ten mien dung chung): khong con cong rieng. Moi duong duoi /giam-sat/app/ qua auth_request
    (FAIL-CLOSED), tru dung /giam-sat/app/api/push/<ma>. nginx CAT tien to truoc khi toi Kuma (Kuma 3001 thay duong dan goc); ban va duong-dan-con.patch lam Kuma tu sinh URL co tien to."""
    loi = _TRANG_LOI % ("Uptime Kuma chưa sẵn sàng", "Dịch vụ Uptime Kuma hoặc Console chưa trả lời. Tải lại trang sau ít phút; nếu vẫn lỗi hãy báo quản trị viên.")
    cam = _TRANG_LOI % ("Không có quyền", "Tài khoản này chưa được cấp quyền “Uptime Kuma”, hoặc chưa bật xác thực hai lớp. Cách bật: đăng nhập Console, mở /tai-khoan/cai-mfa, quét mã bằng ứng dụng xác thực, rồi đăng nhập lại. Nếu vẫn lỗi, liên hệ Super Admin.")
    tai_ve = '        add_header Content-Disposition "attachment" always;\n'      # ngoai f-string: Python 3.11 cam "\\" trong {...}
    loi_chung = f"""        error_page 401 = @go_login;
        error_page 403 = @cs_gs_cam;
        error_page 500 502 503 504 = @cs_gs_loi;
"""
    return f"""# Console System - Giam sat (Uptime Kuma) duoi {TIEN_TO}/. Tao tu dong boi core/giamsat.py - KHONG sua tay. Duoc include tu khoi server cua config/nginx-console-pi.conf.
# Cac map ($cs_gs_push_ok, $cs_origin_host, $connection_upgrade) va luat chan Origin khac Host nam o config/nginx-console-pi.conf (ap cho ca cac location nay).
location = /_cs_gs_auth {{
    internal;
    proxy_pass              http://127.0.0.1:{CONG_CONSOLE}/_auth-giamsat;
    proxy_pass_request_body off;
    proxy_set_header        Content-Length "";
    proxy_set_header        X-Forwarded-Proto $scheme;
    proxy_set_header        X-Real-IP $remote_addr;
    proxy_set_header        X-Forwarded-For $remote_addr;
    proxy_set_header        X-ConsolePi-Local $cp_man_hinh_tai_cho;
    proxy_set_header        X-Original-URI "";
}}
location @cs_gs_cam {{ default_type "text/html; charset=utf-8"; add_header Cache-Control "no-store" always; return 403 '{cam}'; }}
location @cs_gs_loi {{ default_type "text/html; charset=utf-8"; add_header Cache-Control "no-store" always; return 503 '{loi}'; }}

location = {TIEN_TO} {{ return 302 {TIEN_TO}/; }}

# NGOAI LE DUY NHAT khong can dang nhap. Duong len Kuma duoc DUNG LAI tu ma da khop (khong chuyen URI cua nguoi goi); URI tho khong khop dung dang nay -> 404.
location ~ "^{TIEN_TO}/api/push/(?<cs_gs_ma>[A-Za-z0-9]{{1,64}})$" {{
    limit_except GET POST {{ deny all; }}
    if ($cs_gs_push_ok = 0) {{ return 404; }}
{_cho_len_kuma("/api/push/$cs_gs_ma$is_args$args", "default-src 'none'", ws=False)}        proxy_read_timeout 60s;
}}

# Tep nguoi dung tai len (logo...): qua dang nhap Console, nhung khong bao gio chay duoc (CSP sandbox + nosniff + tai ve).
location ^~ {TIEN_TO}/upload/ {{
    client_max_body_size 1k;
    auth_request /_cs_gs_auth;
{loi_chung}{_cho_len_kuma("/upload/", CSP_TAI_LEN, tai_ve)}        proxy_read_timeout 60s;
}}

# Express (Kuma) khop /upload/ KHONG phan biet hoa/thuong: /Upload/ ... den khop location chung duoi day (mat CSP sandbox + tai ve) -> chan, 404. (nginx khop tren URI da giai ma %XX.)
location ~ "^{TIEN_TO}/(?!upload/)(?i:upload)/" {{ return 404; }}

# Moi duong khac: phai qua Console.
location {TIEN_TO}/ {{                 # KHONG ^~: de location regex push o tren thang duoc
    client_max_body_size 16m;
    auth_request /_cs_gs_auth;
{loi_chung}{_cho_len_kuma("/", CSP_KUMA)}        proxy_read_timeout 3600s;
    proxy_send_timeout 3600s;
    proxy_buffering off;
}}
"""


# ------------------------------------------------------------------------------------------------- bat / tat
def _kuma_co_san():
    """Kuma da cai VA la ban co ban va duong dan con (dist dung base /giam-sat/app/): Kuma goc/chang 1 (dist base /) se hong giao dien trong khung, nen khong coi la 'co san'."""
    try:
        with open(DIR_APP + "/dist/index.html", encoding="utf-8") as f:
            dung_ban_va = (TIEN_TO + "/assets/") in f.read()
    except OSError:
        return False
    return dung_ban_va and os.path.isfile(DIR_APP + "/server/server.js") and os.path.isfile(DIR_APP + "/server/cs-base.js") and os.path.isdir(DIR_APP + "/node_modules")


def dieu_kien():
    """Danh sach ly do chua the bat (rong = bat duoc)."""
    ly = []
    try:
        with open(FILE_NGINX_CHINH, encoding="utf-8") as f:
            if DIR_NGINX not in f.read():
                ly.append("Cấu hình nginx của Console chưa có phần Uptime Kuma (cần bản Console mới: chạy lại install.sh hoặc cập nhật).")
    except OSError:
        ly.append("Không đọc được cấu hình nginx của Console (%s)." % FILE_NGINX_CHINH)
    if not _kuma_co_san() and not os.path.isfile(SCRIPT_CAI):
        ly.append("Chưa có Uptime Kuma trên máy (%s) và thiếu %s để tự cài (cần bản Console mới: chạy lại install.sh hoặc cập nhật)." % (DIR_APP, SCRIPT_CAI))
    if not os.path.exists(FILE_UNIT) and _nguon_unit() is None:
        ly.append("Chưa cài dịch vụ %s và không thấy tệp dịch vụ để cài (chạy lại install.sh)." % DICH_VU)
    return ly


def _tai_khoan():
    try:
        pwd.getpwnam(TAI_KHOAN)
        return True
    except KeyError:
        return False


def bao_dam_thu_muc():
    """Thu muc du lieu cua Kuma (0700, chu = tai khoan Kuma). PHAI co TRUOC khi dich vu chay: ReadWritePaths= tro vao thu muc chua co thi systemd khong dung duoc sandbox (loi 226/NAMESPACE)
    va ExecStartPre khong kip tao. Goi khi bat, sau khoi phuc (khoi phuc thay ca cay data/), luc Console khoi dong."""
    d = dir_du_lieu()
    os.makedirs(d, mode=0o700, exist_ok=True)
    try:
        u = pwd.getpwnam(TAI_KHOAN)
        os.chown(d, u.pw_uid, u.pw_gid)
    except KeyError:
        pass
    os.chmod(d, 0o700)


def _ghi_nginx():
    """Ghi conf + nginx -t + nap lai. Loi -> go conf (Console van chay nhu cu). Tra (ok, tb)."""
    try:
        with open(FILE_NGINX, encoding="utf-8") as f:
            cu = f.read()
    except OSError:
        cu = None
    moi = nginx_conf()
    try:
        os.makedirs(DIR_NGINX, mode=0o755, exist_ok=True)
        if cu != moi:
            ghi_nguyen_tu(FILE_NGINX, moi.encode("utf-8"), 0o644)
    except OSError as e:
        return False, "Không ghi được %s: %s" % (FILE_NGINX, e)
    da_don = _go_nginx_cu()
    t = _chay(["nginx", "-t"])
    if t.returncode != 0:
        _go_nginx()
        _chay(["nginx", "-s", "reload"])
        return False, "Cấu hình nginx cho Uptime Kuma bị lỗi, đã gỡ: " + (t.stderr or t.stdout)[-300:]
    if cu == moi and not da_don:
        return True, ""
    r = _chay(["systemctl", "reload", "nginx"])
    if r.returncode != 0:
        r = _chay(["nginx", "-s", "reload"])
    if r.returncode != 0:
        _go_nginx()
        return False, "nginx không nạp lại được. Đã gỡ cấu hình Uptime Kuma: " + (r.stderr or r.stdout)[-200:]
    return True, ""


def _go_nginx():
    """Xoa conf Giam sat. Tra False neu xoa that bai (khong phai 'khong co tep'): duong vao van con, nguoi goi phai bao."""
    try:
        os.remove(FILE_NGINX)
    except FileNotFoundError:
        pass
    except OSError:
        return False
    return True


def _go_nginx_cu():
    """Don conf cong rieng cua chang 1 (neu may da bat ban do): khong de lai cong mo. Tra True neu vua xoa (nginx can nap lai)."""
    try:
        os.remove(FILE_NGINX_CU)
        return True
    except OSError:
        return False


def _lui(tb):
    """Bat that bai: tra he thong ve nhu truoc (khong con location, dich vu dung, khong danh dau bat)."""
    with contextlib.suppress(OSError):
        os.remove(_file_bat())
    if not _go_nginx():
        tb += " (CẢNH BÁO: không xóa được %s, đường vào Uptime Kuma còn mở.)" % FILE_NGINX
    _chay(["systemctl", "reload", "nginx"])
    _chay(["systemctl", "disable", "--now", DICH_VU])
    return False, tb


def _nguon_unit():
    for d in NGUON_UNIT:
        f = os.path.join(d, DICH_VU + ".service")
        if os.path.isfile(f):
            return f
    return None


def _file_tien_do():
    return os.path.join(DD.THU_MUC_DU_LIEU, "giamsat-cai.json")


def doc_tien_do():
    """Tien do cai Kuma o nen: {'dang': bool, 'buoc': str, 'ok': bool, 'tb': str}. Khong co tep = khong dang cai."""
    try:
        with open(_file_tien_do(), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {"dang": False, "buoc": "", "ok": True, "tb": ""}
    if d.get("dang") and dau_van_tay(d.get("pid", 0)) != d.get("vt"):      # Console khoi dong lai / may tat giua luc cai: luong nen da chet, dung ket o 'dang cai' (an nut Bat mai mai)
        return {"dang": False, "buoc": "Bị gián đoạn", "ok": False, "tb": "Việc cài Uptime Kuma bị gián đoạn (Console hoặc máy khởi động lại giữa chừng). Bấm Bật Uptime Kuma để cài lại."}
    return d


def _ghi_tien_do(buoc, dang=True, ok=True, tb=""):
    ghi_nguyen_tu(_file_tien_do(), json.dumps({"dang": dang, "buoc": buoc, "ok": ok, "tb": tb, "luc": int(time.time()), "pid": os.getpid(), "vt": dau_van_tay(os.getpid())}).encode(), 0o644)


_KHOA_CAI = threading.Lock()


def _cai_unit():
    """OTA khong cai don vi systemd MOI (chi cap nhat don vi da co): lan dau bat thi chep tu ban dang chay."""
    if os.path.exists(FILE_UNIT):
        return True, ""
    nguon = _nguon_unit()
    if nguon is None:
        return False, "Không thấy tệp dịch vụ %s.service để cài." % DICH_VU
    try:
        with open(nguon, "rb") as f:
            ghi_nguyen_tu(FILE_UNIT, f.read(), 0o644)
    except OSError as e:
        return False, "Không cài được dịch vụ %s: %s" % (DICH_VU, e)
    _chay(["systemctl", "daemon-reload"])
    return True, ""


def _cai_kuma():
    """Cai Kuma tren may nay (can Internet, vai phut): goi Node.js/npm/patch qua apt neu thieu, roi tools/cai-uptime-kuma.sh (kiem SHA256 ma nguon, ap ban va duong dan con). Tra (ok, thong bao)."""
    import shutil
    thieu = [c for c in ("node", "npm", "patch", "curl", "tar") if shutil.which(c) is None]
    if thieu:
        _ghi_tien_do("Đang cài Node.js và công cụ cần thiết (%s)…" % ", ".join(thieu))
        r = _chay(["apt-get", "install", "-y", "nodejs", "npm", "patch", "curl", "tar"], timeout=1500, env=dict(os.environ, DEBIAN_FRONTEND="noninteractive"))
        if r.returncode != 0:
            return False, "Không cài được Node.js/npm bằng apt (cần Internet): %s" % (r.stderr or r.stdout)[-300:]
    _ghi_tien_do("Đang tải và dựng Uptime Kuma (vài phút, cần Internet)…")
    r = _chay(["bash", SCRIPT_CAI, DIR_CAI], timeout=2400)
    if r.returncode != 0 or not _kuma_co_san():
        return False, "Không cài được Uptime Kuma: %s" % (r.stderr or r.stdout)[-400:].strip()
    return True, ""


def _cai_nen():
    try:
        ok, tb = _cai_kuma()
        if ok:
            _ghi_tien_do("Đang bật dịch vụ Uptime Kuma…")
            ok, tb = _bat_that()
        _ghi_tien_do("Xong" if ok else "Lỗi", dang=False, ok=ok, tb=tb)
    except Exception as e:          # noqa: BLE001 - luong nen: loi nao cung phai ra tien do, khong de ket "dang cai"
        _bo_qua(e, "giamsat.cai_nen")
        _ghi_tien_do("Lỗi", dang=False, ok=False, tb="Lỗi khi cài Uptime Kuma: %s" % type(e).__name__)
    finally:
        _KHOA_CAI.release()


def bat():
    """Bat Giam sat. Kuma chua co tren may (ISO/OTA khong dong goi san) thi cai o nen roi moi bat; da co thi bat ngay. Can root."""
    if os.geteuid() != 0:
        return False, "Cần chạy bằng root."
    ly = dieu_kien()
    if ly:
        return False, " ".join(ly)
    if _kuma_co_san():
        return _bat_that()
    if not _KHOA_CAI.acquire(blocking=False):
        return False, "Đang cài Uptime Kuma, xem tiến độ bên dưới."
    _ghi_tien_do("Bắt đầu…")
    threading.Thread(target=_cai_nen, daemon=True).start()
    return True, "Đang cài Uptime Kuma ở nền (vài phút, cần Internet). Tải lại trang để xem tiến độ."


def _bat_that():
    """Bat Giam sat. THU TU de khong co luc nao Kuma chua thiet lap ma nguoi ngoai vao duoc: dich vu len + thiet lap xong (ExecStartPost) -> roi moi them location nginx. Can root."""
    if os.geteuid() != 0:
        return False, "Cần chạy bằng root."
    ly = dieu_kien()
    if ly:
        return False, " ".join(ly)
    if not _tai_khoan():
        r = _chay(["useradd", "--system", "--no-create-home", "--home-dir", "/nonexistent", "--shell", "/usr/sbin/nologin", TAI_KHOAN])
        if r.returncode != 0:
            return False, "Không tạo được tài khoản %s: %s" % (TAI_KHOAN, (r.stderr or r.stdout)[-200:])
    try:
        bao_dam_thu_muc()
        ghi_nguyen_tu(_file_bat(), b"1\n", 0o644)
    except OSError as e:
        return False, "Không ghi được trạng thái/thư mục dữ liệu: %s" % e
    ok_u, tb_u = _cai_unit()
    if not ok_u:
        return False, tb_u
    _chay(["systemctl", "daemon-reload"])
    r = _chay(["systemctl", "enable", "--now", DICH_VU], timeout=180)
    if r.returncode != 0 or _chay(["systemctl", "is-active", "--quiet", DICH_VU]).returncode != 0:
        nk = _chay(["journalctl", "-u", DICH_VU, "-n", "5", "--no-pager", "-o", "cat"]).stdout[-300:]
        return _lui("Dịch vụ Uptime Kuma không chạy được (đã tắt lại): " + (nk or r.stderr).strip())
    ok, tb = _ghi_nginx()
    if not ok:
        return _lui(tb)
    return True, "Đã bật Uptime Kuma: mở bằng mục Uptime Kuma trong menu Console."


def tat():
    """Tat: go location nginx, dung + disable dich vu, go luat tuong lua. KHONG xoa du lieu Kuma."""
    if os.geteuid() != 0:
        return False, "Cần chạy bằng root."
    with contextlib.suppress(OSError):
        os.remove(_file_bat())
    go_duoc = _go_nginx()
    _go_nginx_cu()
    _chay(["systemctl", "reload", "nginx"])
    if not go_duoc:
        return False, "Không xóa được %s: đường vào Uptime Kuma VẪN CÒN. Xóa tệp này rồi chạy: sudo systemctl reload nginx." % FILE_NGINX
    ngat = None
    try:
        _chay(["systemctl", "disable", "--now", DICH_VU], timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        ngat = e
    try:
        con_chay = ngat is not None or _chay(["systemctl", "is-active", "--quiet", DICH_VU], timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        con_chay = True                                  # khong xac nhan duoc la da dung -> coi nhu con chay
    if con_chay:                                         # kuma-2 L8: Kuma con chay thi GIU luat tuong lua (khong thi 3001 mo cho moi user)
        return False, "Đã gỡ đường vào Uptime Kuma nhưng dịch vụ này CHƯA dừng được; giữ nguyên luật tường lửa. Chạy: sudo systemctl stop %s rồi tắt lại." % DICH_VU
    go_tuong_lua()
    return True, "Đã tắt Uptime Kuma (dữ liệu giữ nguyên trong %s)." % dir_du_lieu()


def trang_thai():
    return {"bat": dang_bat(), "chay": _chay(["systemctl", "is-active", "--quiet", DICH_VU], timeout=10).returncode == 0,
            "san_sang": san_sang(), "nginx_ok": os.path.isfile(FILE_NGINX), "dieu_kien": dieu_kien(), "du_lieu": dir_du_lieu()}


def khoi_dong():
    """Luc Console khoi dong: dang bat thi conf nginx phai con dung (cap nhat Console co the doi no); don conf cong rieng cu. Moi loi nuot-va-ghi."""
    try:
        if os.geteuid() != 0 or os.environ.get("CONSOLE_PI_DATA"):
            return
        if not dang_bat():
            if _go_nginx_cu():
                _chay(["systemctl", "reload", "nginx"])
            return
        bao_dam_thu_muc()
        ok, tb = _ghi_nginx()
        if not ok:
            _bo_qua(RuntimeError(tb), "giamsat")
    except Exception as e:        # noqa: BLE001
        _bo_qua(e, "giamsat.khoi_dong")


# ------------------------------------------------------------------------------------------------- sao luu / khoi phuc
def truoc_khoi_phuc():
    """Dung Kuma truoc khi thay cay du lieu (dang giu tep DB mo). Tra True neu da dung (de bat lai sau)."""
    try:
        if os.geteuid() == 0 and _chay(["systemctl", "is-active", "--quiet", DICH_VU], timeout=10).returncode == 0:
            _chay(["systemctl", "stop", DICH_VU], timeout=120)
            return True
    except (OSError, subprocess.SubprocessError) as e:
        _bo_qua(e, "giamsat.truoc_khoi_phuc")
    return False


def sau_khoi_phuc(da_dung):
    """Tep khoi phuc thuoc root: tra quyen cho tai khoan Kuma roi bat lai neu truoc do dang chay. Tra thong bao."""
    d = dir_du_lieu()
    tb = []
    try:
        if os.geteuid() == 0 and (da_dung or dang_bat()):
            bao_dam_thu_muc()                                    # khoi phuc thay ca cay data/: goi tu may khong co Kuma thi thu muc mat
        if os.geteuid() == 0 and os.path.isdir(d) and _tai_khoan():
            u = pwd.getpwnam(TAI_KHOAN)
            for g, ds, fs in os.walk(d):
                for x in [g] + [os.path.join(g, f) for f in ds + fs]:
                    os.lchown(x, u.pw_uid, u.pw_gid)
            os.chmod(d, 0o700)
    except (OSError, subprocess.SubprocessError) as e:
        tb.append("Uptime Kuma: lỗi khi trả quyền tệp dữ liệu: %s" % e)
    try:                                                         # luon thu bat lai Kuma, du buoc tren loi
        if da_dung or dang_bat():
            r = _chay(["systemctl", "restart", DICH_VU], timeout=180)
            tb.append("Uptime Kuma: đã nạp lại dữ liệu" if r.returncode == 0
                      else "Uptime Kuma: KHÔNG khởi động lại được Uptime Kuma (mã %s)" % r.returncode)
    except (OSError, subprocess.SubprocessError) as e:
        tb.append("Uptime Kuma: lỗi khi khởi động lại: %s" % e)
    return tb
