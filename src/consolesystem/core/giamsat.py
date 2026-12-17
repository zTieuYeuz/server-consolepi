# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""GIAM SAT (Uptime Kuma NGUYEN BAN) - chang 1: chi cong ngoai HTTPS, chua co ten phu / chuyen phien (chang 2).
Mo hinh: trinh duyet -> nginx :CONG_NGOAI (HTTPS, chung chi cua web_tls) -> auth_request toi Console (/_auth-giamsat) -> Kuma 127.0.0.1:3001.
  * Kuma chay bang tai khoan he thong rieng, khong dac quyen (systemd/console-system-kuma.service); du lieu trong thu muc du lieu cua Console (duoc sao luu).
  * Kuma tat dang nhap rieng: Console la cua duy nhat. Cookie Console bi nginx bo truoc khi toi Kuma. Ngoai le DUY NHAT khong can dang nhap: /api/push/<ma>.
  * Tuong lua (nft, theo uid): chi root va worker nginx toi duoc 3001; nap luc dich vu khoi dong, khong nap duoc thi dich vu KHONG chay.
  * CONG_NGOAI = 8444 chu khong phai 8443: 8443 da la cong mTLS cua agent Windows (uem_pki.CONG_TLS) - hai ben khong dung chung duoc.
Quyen: Super Admin luon vao; nguoi khac chi khi nhom vai tro co chuc nang 'giam-sat' (2 muc; KHONG nam trong nhom tao san). Thu quyen -> khoi dong lai Kuma de cat ket noi dang mo."""
import contextlib
import os
import pwd
import re
import stat
import subprocess
import time

from consolesystem.core import duongdan as DD
from consolesystem.core import web_tls
from consolesystem.core.nhatky import bo_qua as _bo_qua
from consolesystem.core.store import ghi_nguyen_tu

CONG_NGOAI = 8444
CONG_NOI_BO = 3001
CONG_CONSOLE = 5000                                  # Flask (nginx auth_request hoi o day)
DICH_VU = "console-system-kuma"
TAI_KHOAN = os.environ.get("CS_KUMA_USER", "console-kuma")      # chi doi khi thu tren may khong cho tai khoan he thong doc ma Kuma (xem bao cao); mac dinh la tai khoan rieng
DIR_CAI = os.environ.get("CS_KUMA_DIR", "/opt/uptime-kuma")      # dat boi systemd/du lich khac; mac dinh noi tools/cai-uptime-kuma.sh cai
DIR_APP = DIR_CAI + "/app"
FILE_NGINX = "/etc/nginx/conf.d/console-pi-giamsat.conf"
FLAG_SAN_SANG = "/run/console-kuma/san-sang"        # RuntimeDirectory cua dich vu: mat khi dich vu dung; chi ghi SAU khi Kuma da thiet lap xong
BANG_NFT = "console_kuma"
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


CONG_CONSOLE_NOI_BO = "{ 80, 443, 4822, 5000, 8001-8012, 8444, 8880, 8895, 9222 }"      # cong loopback cua Console: tai khoan Kuma khong duoc goi. 80/443/8444: nginx coi loopback la nguon tin cay (Cf-Connecting-Ip); 4822 guacd; 9222 trinh duyet kiosk (CDP); 5000/8880: gia header man hinh cuc bo. Chi TCP.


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


_TRANG_LOI = ('<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>Giám sát</title></head>'
              '<body style="margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#0b0e14;color:#e3e8ef;font-family:sans-serif;text-align:center">'
              '<div><h2 style="color:#38bdf8">%s</h2><p>%s</p></div></body></html>')


def nginx_conf():
    """Khoi server cong ngoai. Moi duong deu qua auth_request (mac dinh) tru dung /api/push/<ma>."""
    ssl = web_tls.ssl_chi_thi()
    loi = _TRANG_LOI % ("Giám sát chưa sẵn sàng", "Dịch vụ giám sát hoặc Console chưa trả lời. Tải lại trang sau ít phút; nếu vẫn lỗi hãy báo quản trị viên.")
    cam = _TRANG_LOI % ("Không có quyền", "Tài khoản này chưa được cấp quyền “Giám sát”, hoặc chưa bật xác thực hai lớp. Cách bật: đăng nhập Console, mở /tai-khoan/cai-mfa, quét mã bằng ứng dụng xác thực, rồi đăng nhập lại. Nếu vẫn lỗi, liên hệ Super Admin.")
    return f"""# Console System - Giam sat (Uptime Kuma), cong {CONG_NGOAI}. Tao tu dong boi core/giamsat.py - KHONG sua tay.
map $http_upgrade $cs_gs_conn {{ default upgrade; '' close; }}
# Origin (neu co) phai chinh la https://<Host>: chan trang la goi socket/POST bang phien Console cua nguoi dung (them lop nua ben canh SameSite=Lax va kiem Origin cua Kuma).
map "$http_origin|$http_host" $cs_gs_origin {{
    default 0;
    "~^\\|" 1;
    "~^https://(?<h>[^|]+)\\|(?P=h)$" 1;
}}
# /api/push/<ma>: chi dung dang nay tren URI THO (khong %2f, ../, //, dau cham...). Khac -> 404, KHONG roi xuong luong dang nhap.
map $request_uri $cs_gs_push_ok {{
    default 0;
    "~^/api/push/[A-Za-z0-9]{{1,64}}(\\?[^#]*)?$" 1;
}}
server {{
    listen {CONG_NGOAI} ssl;
    listen [::]:{CONG_NGOAI} ssl;
    server_name _;
{ssl}
    client_max_body_size 16m;

    location = /_cs_auth {{
        internal;
        proxy_pass              http://127.0.0.1:{CONG_CONSOLE}/_auth-giamsat;
        proxy_pass_request_body off;
        proxy_set_header        Content-Length "";
        proxy_set_header        X-Forwarded-Proto $scheme;
        proxy_set_header        X-Real-IP $remote_addr;
        proxy_set_header        X-Forwarded-For $remote_addr;
        proxy_set_header        X-ConsolePi-Local "";
        proxy_set_header        X-Original-URI "";
    }}

    # Chua dang nhap -> trang dang nhap cua Console (443). Loi/khong tra loi cua Console -> trang tinh, KHONG tu tai lai (khong lap vo han).
    error_page 401 = @cs_gs_dang_nhap;
    location @cs_gs_dang_nhap {{ return 302 https://$host/login; }}
    error_page 403 = @cs_gs_cam;
    location @cs_gs_cam {{ default_type "text/html; charset=utf-8"; add_header Cache-Control "no-store" always; return 403 '{cam}'; }}
    error_page 500 502 503 504 = @cs_gs_loi;
    location @cs_gs_loi {{ default_type "text/html; charset=utf-8"; add_header Cache-Control "no-store" always; return 503 '{loi}'; }}

    # NGOAI LE DUY NHAT khong can dang nhap. Duong len Kuma duoc DUNG LAI tu ma da khop (khong chuyen URI cua nguoi goi).
    location ~ "^/api/push/(?<cs_gs_ma>[A-Za-z0-9]{{1,64}})$" {{
        limit_except GET POST {{ deny all; }}
        if ($cs_gs_push_ok = 0) {{ return 404; }}
        proxy_pass http://127.0.0.1:{CONG_NOI_BO}/api/push/$cs_gs_ma$is_args$args;
        proxy_http_version 1.1;
        proxy_set_header Host $http_host;
        proxy_set_header Cookie "";
        proxy_set_header Authorization "";
        proxy_hide_header Set-Cookie;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 60s;
    }}

    # Moi duong khac: phai qua Console.
    location / {{
        if ($cs_gs_origin = 0) {{ return 403; }}
        auth_request /_cs_auth;
        proxy_pass http://127.0.0.1:{CONG_NOI_BO};
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $cs_gs_conn;
        proxy_set_header Host $http_host;
        proxy_set_header Cookie "";
        proxy_set_header Authorization "";
        proxy_hide_header Set-Cookie;           # kuma-2 L1: Kuma (bi chiem) khong ghi de duoc cookie phien Console
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
        proxy_buffering off;
    }}
}}
"""


# ------------------------------------------------------------------------------------------------- bat / tat
def _kuma_co_san():
    return os.path.isfile(DIR_APP + "/server/server.js") and os.path.isdir(DIR_APP + "/node_modules") and os.path.isfile(DIR_APP + "/dist/index.html")


cong_agent = None        # app.py gan = uem_pki.cong (core khong duoc import features)


def dieu_kien():
    """Danh sach ly do chua the bat (rong = bat duoc)."""
    ly = []
    if not (os.path.exists(web_tls.FILE_NGINX) and web_tls.dang_nghe(443)):
        ly.append("HTTPS (cổng 443) chưa bật. Bật HTTPS cho Console trước (trang Cài CA / chứng chỉ).")
    if not _kuma_co_san():
        ly.append("Chưa có Uptime Kuma trên máy (%s). Chạy: sudo tools/cai-uptime-kuma.sh" % DIR_APP)
    try:
        if cong_agent is not None and int(cong_agent()) == CONG_NGOAI:
            ly.append("Cổng %d đang dành cho cổng mTLS của agent Windows." % CONG_NGOAI)
    except Exception as e:        # noqa: BLE001 - khong doc duoc cai dat agent: khong chan, nginx -t se bat xung dot that
        _bo_qua(e, "giamsat.dieu_kien")
    if not os.path.exists("/etc/systemd/system/%s.service" % DICH_VU):
        ly.append("Chưa cài dịch vụ %s (chạy lại install.sh)." % DICH_VU)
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
    """Ghi conf + nginx -t + nap lai. Loi -> go conf. Tra (ok, tb)."""
    try:
        with open(FILE_NGINX, encoding="utf-8") as f:
            cu = f.read()
    except OSError:
        cu = None
    moi = nginx_conf()
    try:
        if cu != moi:
            ghi_nguyen_tu(FILE_NGINX, moi.encode("utf-8"), 0o644)
    except OSError as e:
        return False, "Không ghi được %s: %s" % (FILE_NGINX, e)
    t = _chay(["nginx", "-t"])
    if t.returncode != 0:
        _go_nginx()
        return False, "Cấu hình nginx cho Giám sát bị lỗi, đã gỡ: " + (t.stderr or t.stdout)[-300:]
    if cu == moi and web_tls.dang_nghe(CONG_NGOAI):
        return True, ""
    r = _chay(["systemctl", "reload", "nginx"])
    if r.returncode != 0:
        _chay(["nginx", "-s", "reload"])
    for _ in range(10):
        if web_tls.dang_nghe(CONG_NGOAI):
            return True, ""
        time.sleep(0.5)
    _go_nginx()
    _chay(["systemctl", "reload", "nginx"])
    return False, "nginx đã nạp nhưng cổng %d chưa mở (bị chiếm?). Đã gỡ cấu hình Giám sát." % CONG_NGOAI


def _go_nginx():
    with contextlib.suppress(OSError):
        os.remove(FILE_NGINX)


def _lui(tb):
    """Bat that bai: tra he thong ve nhu truoc (cong dong, dich vu dung, khong danh dau bat)."""
    with contextlib.suppress(OSError):
        os.remove(_file_bat())
    _go_nginx()
    _chay(["systemctl", "reload", "nginx"])
    _chay(["systemctl", "disable", "--now", DICH_VU])
    return False, tb


def bat():
    """Bat Giam sat. THU TU de khong co luc nao Kuma chua thiet lap ma nguoi ngoai vao duoc: dich vu len + thiet lap xong (ExecStartPost) -> roi moi mo cong ngoai. Can root."""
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
    _chay(["systemctl", "daemon-reload"])
    r = _chay(["systemctl", "enable", "--now", DICH_VU], timeout=180)
    if r.returncode != 0 or _chay(["systemctl", "is-active", "--quiet", DICH_VU]).returncode != 0:
        nk = _chay(["journalctl", "-u", DICH_VU, "-n", "5", "--no-pager", "-o", "cat"]).stdout[-300:]
        return _lui("Dịch vụ giám sát không chạy được (đã tắt lại): " + (nk or r.stderr).strip())
    ok, tb = _ghi_nginx()
    if not ok:
        return _lui(tb)
    return True, "Đã bật Giám sát: cổng %d (HTTPS)." % CONG_NGOAI


def tat():
    """Tat: dong cong 8444, dung + disable dich vu, go luat tuong lua. KHONG xoa du lieu Kuma."""
    if os.geteuid() != 0:
        return False, "Cần chạy bằng root."
    with contextlib.suppress(OSError):
        os.remove(_file_bat())
    _go_nginx()
    _chay(["systemctl", "reload", "nginx"])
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
        return False, "Đã đóng cổng ngoài nhưng dịch vụ Uptime Kuma CHƯA dừng được; giữ nguyên luật tường lửa. Chạy: sudo systemctl stop %s rồi tắt lại." % DICH_VU
    go_tuong_lua()
    return True, "Đã tắt Giám sát (dữ liệu giữ nguyên trong %s)." % dir_du_lieu()


def trang_thai():
    return {"bat": dang_bat(), "chay": _chay(["systemctl", "is-active", "--quiet", DICH_VU], timeout=10).returncode == 0,
            "san_sang": san_sang(), "dieu_kien": dieu_kien(), "cong": CONG_NGOAI, "du_lieu": dir_du_lieu()}


def khoi_dong():
    """Luc Console khoi dong: dang bat thi chi can conf nginx con dung (chung chi doi...). Moi loi nuot-va-ghi."""
    try:
        if os.geteuid() != 0 or os.environ.get("CONSOLE_PI_DATA") or not dang_bat():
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
        tb.append("Giám sát: lỗi khi trả quyền tệp dữ liệu: %s" % e)
    try:                                                         # luon thu bat lai Kuma, du buoc tren loi
        if da_dung or dang_bat():
            r = _chay(["systemctl", "restart", DICH_VU], timeout=180)
            tb.append("Giám sát: đã nạp lại dữ liệu Uptime Kuma" if r.returncode == 0
                      else "Giám sát: KHÔNG khởi động lại được Uptime Kuma (mã %s)" % r.returncode)
    except (OSError, subprocess.SubprocessError) as e:
        tb.append("Giám sát: lỗi khi khởi động lại: %s" % e)
    return tb
