# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""
Remote Desktop (RDP) ngay trong trinh duyet, qua guacd (Apache Guacamole) chay bang Docker tren chinh may Console System.

  trinh duyet (guacamole-common-js) --WebSocket /uem-vnc-ws/<ma>--> Console System --TCP 127.0.0.1:4822--> guacd --RDP 3389--> may Windows
  * guacd chay --network host va chi nghe 127.0.0.1 (-b 127.0.0.1; khong lo ra mang). Duong WebSocket dung chung cau noi da co (core/ws_cau): phai dang nhap moi vao duoc.
  * Mat khau RDP chi nam trong bo nho cua phien (khong ghi dia), ma phien chi dung de mo ket noi trong 2 phut.
  * Quản trị viên chon Docker guacd (28/10/2026) vi Debian 13 khong con goi guacd; can Internet luc cai lan dau.
"""
from consolesystem.web.khung_mk import o_mat_khau
import base64
import hashlib
import re
import secrets
import socket
import subprocess
import threading
import time
import uuid

from flask import Response, jsonify, request

from consolesystem.core import kho_phien as KP
from consolesystem.core import ws_cau as WS
from consolesystem.core import taisan as _taisan
from consolesystem.core.esc import esc_html as _esc
from consolesystem.core.nhatky import bo_qua as _bo_qua
from consolesystem.features.network import rdp_tep as RT

GUACD = ("127.0.0.1", 4822)
ANH_GUACD = "guacamole/guacd:1.5.5"
TEN_CONTAINER = "cs-guacd"
LOG_CAI = "/var/log/console-system-guacd.log"
_CAI = {"dang": False}
_JS = _taisan.doc("vendor/guacamole-common-1.5.0.min.js")
_TEP_JS = _taisan.doc("features/network/rdp-tep.js")      # 2.0.11 B6: gui/nhan file tren trang xem
_TEP_CSS = _taisan.doc("features/network/rdp-tep.css")
_MAU_MA = re.compile(r"[a-z0-9][a-zA-Z0-9-]{0,47}")          # ma phien da luu (giong features/terminal/phien.MAU_MA)


def _nguoi():
    """(n, chu): danh tinh yeu cau va id chu kho phien (web.auth)."""
    from consolesystem.web.auth import chu_phien, nguoi_hien_tai
    n = nguoi_hien_tai()
    return n, chu_phien(n)


def _ghi_nhat_ky(n, viec, chi_tiet=""):
    """Nhat ky thao tac: KHONG bao gio kem mat khau hay than yeu cau."""
    try:
        from consolesystem.core.errlog import ghi_thao_tac
        ghi_thao_tac(viec, chi_tiet, nguoi=(n or {}).get("ten") or "-")
    except Exception as e:                                    # noqa: BLE001
        print("[rdp] khong ghi duoc nhat ky: %s" % type(e).__name__, flush=True)


# ------------------------------------------------------------------ guacd
def guacd_san_sang():
    try:
        with socket.create_connection(GUACD, timeout=1.5):
            return True
    except OSError:
        return False


def trang_thai():
    co_docker = bool(subprocess.run(["sh", "-c", "command -v docker"], capture_output=True, timeout=5).stdout.strip())
    tail = ""
    try:
        with open(LOG_CAI, encoding="utf-8", errors="replace") as f:
            tail = f.read()[-1500:]
    except OSError:
        pass
    kq = {"guacd": guacd_san_sang(), "docker": co_docker, "dang_cai": _CAI["dang"], "log": tail}
    if kq["guacd"] and co_docker:
        kq["guacd_user_rieng"] = RT.guacd_user_rieng()    # T-2: True chi khi dung uid:gid cua cs-guacd; 'guacd'/'1000:1000'/'' = lui ve (a)
    return kq


_SCRIPT_CAI = r"""set -e
echo "== $(date '+%d/%m/%Y %H:%M:%S') Bat dau cai guacd"
if ! command -v docker >/dev/null 2>&1; then
  echo "Cai Docker (docker.io)..."; export DEBIAN_FRONTEND=noninteractive
  apt-get update -q && apt-get install -y -q docker.io
fi
systemctl enable --now docker
docker rm -f {ten} >/dev/null 2>&1 || true
# 2.0.11: o dia ao truyen file - thu muc tam theo phien, gan vao container o CUNG duong dan (drive-path giong nhau ben trong va ngoai)
mkdir -p {thu} && chmod 0711 {thu}
# 2.0.11 T-2 (chot 01/12): guacd chay bang USER HE THONG RIENG - khong trung tai khoan nguoi that tren Pi (uid 1000 = administrator, user kiosk).
# Thu muc phien chown theo uid nay (Console doc bang docker exec id). Khong chay duoc -> LUI VE user mac dinh cua image (uid 1000), ghi ro trong log.
if ! id -u {user_rieng} >/dev/null 2>&1; then useradd --system --no-create-home --shell /usr/sbin/nologin {user_rieng} || true; fi
# R-3: cong mo chua du (cong co the dang do tien trinh khac giu / guacd da chet) -> bat tay "select" va doi guacd tra "args".
bat_tay() {{ ( exec 3<>/dev/tcp/127.0.0.1/{cong} || exit 1; printf '6.select,3.rdp;' >&3; IFS= read -r -t 5 -d ';' r <&3; case "$r" in 4.args,*) exit 0;; esac; exit 1 ) 2>/dev/null; }}
cho_cong() {{ for i in $(seq 1 {cho}); do bat_tay && return 0; sleep 1; done; return 1; }}
# 2.1.2: --network host (khong -p): Wazuh tat iptables/cau mang cua Docker nen -p khong con nghe. guacd bi ep chi nghe loopback bang '-b 127.0.0.1' (khong lo ra LAN).
chay() {{ docker rm -f {ten} >/dev/null 2>&1 || true; docker run -d --name {ten} --restart unless-stopped --network host -v {thu}:{thu} "$@" {anh} /opt/guacamole/sbin/guacd -b 127.0.0.1 -L info -f; }}
echo "Tai va chay {anh}..."
if id -u {user_rieng} >/dev/null 2>&1; then
  GU=$(id -u {user_rieng}); GG=$(id -g {user_rieng})
  if chay --user "$GU:$GG" -e HOME=/tmp --cap-drop ALL --security-opt no-new-privileges && cho_cong; then
    echo "XONG: guacd dang chay (127.0.0.1:4822) bang user rieng {user_rieng} ($GU:$GG)"; exit 0; fi
  echo "CANH BAO: guacd khong chay voi --cap-drop ALL; thu lai bang user rieng, khong cap-drop..."
  if chay --user "$GU:$GG" -e HOME=/tmp --security-opt no-new-privileges && cho_cong; then
    echo "XONG: guacd dang chay (127.0.0.1:4822) bang user rieng {user_rieng} ($GU:$GG), khong cap-drop"; exit 0; fi
fi
echo "CANH BAO - LUI VE (a): guacd khong chay duoc bang user rieng {user_rieng}; chay bang user mac dinh cua image (uid 1000, co the trung tai khoan nguoi that tren Pi). Xem ghi chu phat hanh 2.0.12."
# R-1: duong lui CHI doi user - van giu --cap-drop ALL va no-new-privileges (hai co nay khong phu thuoc uid)
if chay --cap-drop ALL --security-opt no-new-privileges && cho_cong; then echo "XONG: guacd dang chay (127.0.0.1:4822) bang user mac dinh cua image (LUI VE)"; exit 0; fi
echo "LOI: guacd chua mo cong 4822"; exit 1
"""
USER_GUACD = RT.USER_RIENG       # user he thong rieng cho container guacd (T-2)


def _chay_script_cai(f):
    return subprocess.run(["bash", "-c", _SCRIPT_CAI.format(ten=TEN_CONTAINER, anh=ANH_GUACD, thu=RT.THU_MUC, user_rieng=USER_GUACD, cho=30, cong=GUACD[1])], stdout=f, stderr=subprocess.STDOUT, timeout=1800)


def chuyen_guacd_sang_host():
    """Wazuh tat cau mang Docker: cs-guacd kieu cu (cau mang + -p) se khong con nghe cong 4822. Co container cu -> tao lai kieu host. Tra (ok, loi); khong co container / da host -> (True, "")."""
    try:
        r = subprocess.run(["docker", "inspect", "--format", "{{.HostConfig.NetworkMode}}", TEN_CONTAINER], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        return False, "không chạy được docker inspect %s: %s" % (TEN_CONTAINER, e)
    if r.returncode != 0:
        return (True, "") if "no such" in r.stderr.lower() else (False, "docker inspect %s lỗi: %s" % (TEN_CONTAINER, r.stderr.strip()[-200:]))      # khong co container la binh thuong
    if r.stdout.strip() == "host":
        return True, ""
    try:
        with open(LOG_CAI, "w", encoding="utf-8") as f:
            ok = _chay_script_cai(f).returncode == 0
    except (OSError, subprocess.SubprocessError) as e:
        return False, "tạo lại %s lỗi: %s" % (TEN_CONTAINER, e)
    RT.xoa_cache_guacd()
    return (True, "") if ok else (False, "tạo lại %s (RDP) theo kiểu mạng host lỗi, xem %s" % (TEN_CONTAINER, LOG_CAI))


from consolesystem.core import wazuh as _wazuh   # noqa: E402  (khong import nguoc o core: R1)
_wazuh.HOOK_RDP_GUACD = chuyen_guacd_sang_host


def cai_guacd(n=None):
    """Cai Docker (neu chua co) + chay container guacd, chay nen, ghi log. Lui ve user mac dinh cua image -> ghi nhat ky thao tac (R-1)."""
    if _CAI["dang"]:
        return False

    def viec():
        _CAI["dang"] = True
        try:
            with open(LOG_CAI, "w", encoding="utf-8") as f:
                _chay_script_cai(f)
            with open(LOG_CAI, encoding="utf-8", errors="replace") as f:
                if "(LUI VE)" in f.read():                 # dong XONG cua duong lui (a) - khong ghi khi lui ve cung that bai (LOI)
                    _ghi_nhat_ky(n, "Remote Desktop: guacd lùi về user mặc định của image",
                                 "không chạy được bằng user riêng %s; vẫn giữ --cap-drop ALL, no-new-privileges. Xem %s" % (USER_GUACD, LOG_CAI))
        except Exception as e:
            _bo_qua(e)
        finally:
            _CAI["dang"] = False
            RT.xoa_cache_guacd()                           # container moi: doc lai mount + uid ngay (Thap 1)
    threading.Thread(target=viec, daemon=True, name="cai-guacd").start()
    return True


# ------------------------------------------------------------------ giao thuc Guacamole
def _ma(*phan):
    """Ma hoa 1 lenh Guacamole: do dai tinh theo ky tu (code point), khong phai byte."""
    return ",".join(f"{len(str(p))}.{p}" for p in phan) + ";"


def _tach(buf):
    """Tach cac lenh hoan chinh o dau `buf`. Tra (danh_sach_lenh_tho, phan_con_lai). Moi lenh: (chuoi_tho, [phan...])."""
    ra, i, n = [], 0, len(buf)
    while i < n:
        j, phan = i, []
        while True:
            dot = buf.find(".", j)
            if dot < 0:
                return ra, buf[i:]
            try:
                dai = int(buf[j:dot])
            except ValueError:
                raise ValueError("lenh Guacamole hong")
            k = dot + 1 + dai
            if k >= n:
                return ra, buf[i:]
            phan.append(buf[dot + 1:k])
            if buf[k] == ";":
                ra.append((buf[i:k + 1], phan))
                i = k + 1
                break
            if buf[k] != ",":
                raise ValueError("lenh Guacamole hong")
            j = k + 1
    return ra, ""


# Thu vien trinh duyet (guacamole-common-js) dem do dai theo don vi UTF-16, guacd dem theo ky tu: voi ky tu ngoai BMP (emoji) hai
# cach lech nhau va ten file do may remote dat se bi trinh duyet doc thanh lenh moi. Cau noi doi do dai o ca hai chieu.
def _co_ngoai_bmp(txt):
    return not txt.isascii() and max(txt) > "\uffff"


def _sang_web(txt):
    """Khung (do dai theo ky tu) -> khung cho trinh duyet (do dai theo UTF-16)."""
    if not _co_ngoai_bmp(txt):
        return txt
    ds, du = _tach(txt)
    return "".join(",".join(f"{len(p) + sum(c > chr(0xFFFF) for c in p)}.{p}" for p in phan) + ";" for _, phan in ds) + du


def _tach_web(buf):
    """Nhu _tach nhung cho khung TU trinh duyet (do dai theo UTF-16); chuoi tho tra ra da ma lai theo ky tu cho guacd."""
    if not _co_ngoai_bmp(buf):
        return _tach(buf)

    def ghep(t):
        return t.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    don_vi = buf.encode("utf-16-le", "surrogatepass")
    ds, du = _tach("".join(chr(don_vi[i] | don_vi[i + 1] << 8) for i in range(0, len(don_vi), 2)))
    ra = []
    for _, phan in ds:
        phan = [ghep(p) for p in phan]
        ra.append((_ma(*phan), phan))
    return ra, ghep(du)


class _Doc:
    """Doc lenh tu socket guacd (giai ma UTF-8 tung khuc, khong cat ngang ky tu)."""
    def __init__(self, s):
        import codecs
        self.s, self.buf, self.dec = s, "", codecs.getincrementaldecoder("utf-8")()

    def them(self):
        d = self.s.recv(65536)
        if not d:
            raise ConnectionError
        self.buf += self.dec.decode(d)

    def mot_lenh(self):
        while True:
            ds, du = _tach(self.buf)
            if ds:
                self.buf = self.buf[len(ds[0][0]):]
                return ds[0][1]
            self.them()


def _bat_tay_guacd(s, ts):
    """select rdp -> args -> size/audio/video/image/timezone -> connect -> ready. Tra id ket noi."""
    d = _Doc(s)
    s.sendall(_ma("select", "rdp").encode())
    lenh = d.mot_lenh()
    if not lenh or lenh[0] != "args":
        raise RuntimeError("guacd trả lời lạ: " + str(lenh[:1]))
    ten_ts = lenh[1:]
    s.sendall((_ma("size", ts["w"], ts["h"], ts["dpi"]) + _ma("audio", "audio/L16") + _ma("video")
               + _ma("image", "image/png", "image/jpeg", "image/webp") + _ma("timezone", "Asia/Ho_Chi_Minh")).encode())
    gia_tri = {
        "hostname": ts["host"], "port": str(ts["port"]), "username": ts["user"], "password": ts["mk"], "domain": ts["domain"],
        "security": ts["security"], "ignore-cert": "true", "resize-method": "display-update", "server-layout": "en-us-qwerty",
        "enable-wallpaper": "false", "enable-font-smoothing": "true", "enable-full-window-drag": "false",
        "enable-desktop-composition": "false", "enable-menu-animations": "false", "disable-audio": "false",
        "color-depth": "24", "client-name": "Console System",
    }
    o = ts.get("drive")                                    # 2.0.11 B5: o dia ao "Console" chi khi nguoi mo co quyen remote-file (thu muc rieng phien)
    gia_tri.update({"enable-drive": "true" if o else "false", "drive-name": "Console", "drive-path": o or "", "create-drive-path": "false",
                    "disable-download": "false" if o else "true", "disable-upload": "false" if o else "true"})
    if ten_ts and ten_ts[0].startswith("VERSION_"):         # guacd 1.1+: phan dau la phien ban giao thuc, phai gui lai y nguyen
        vals = [ten_ts[0]] + [gia_tri.get(t, "") for t in ten_ts[1:]]
    else:
        vals = [gia_tri.get(t, "") for t in ten_ts]
    s.sendall(_ma("connect", *vals).encode())
    lenh = d.mot_lenh()
    if not lenh or lenh[0] != "ready":
        raise RuntimeError("guacd không sẵn sàng: " + " ".join(lenh[:3]))
    return lenh[1] if len(lenh) > 1 else "", d


# L-D (01/12): socket phia trinh duyet KHONG duoc treo vo han. Trinh duyet song luon gui ping/sync (guacamole-common-js ~0,5 s);
# trinh duyet treo/rot mang -> recv het han hoac sendall ket (khong ai doc) het han -> cau noi dong -> finally xoa file tam cua phien.
HAN_WS_TRINH_DUYET = 30


def _tra_101(cs, hdr, key):
    acc = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode(), usedforsecurity=False).digest()).decode()
    sub = "\r\nSec-WebSocket-Protocol: guacamole" if "guacamole" in (hdr.get("sec-websocket-protocol") or "") else ""
    cs.sendall(f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {acc}{sub}\r\n\r\n".encode())
    cs.settimeout(HAN_WS_TRINH_DUYET)


def _xu_ly_ws(ts):
    """Ham xu ly WebSocket cho 1 phien (dang ky voi core/ws_cau)."""
    def ham(cs, hdr, key, doc_khung, khung):
        g = None
        xong = threading.Event()
        td = ts.get("theo_doi")
        try:
            _tra_101(cs, hdr, key)
            gui_web = threading.Lock()

            def ra_web(txt):
                with gui_web:
                    cs.sendall(khung(1, _sang_web(txt).encode("utf-8")))
            try:
                g = socket.create_connection(GUACD, timeout=8)
                g.settimeout(30)
                _id, d = _bat_tay_guacd(g, ts)
                g.settimeout(None)
            except Exception as e:
                ra_web(_ma("error", "Không kết nối được: " + str(e)[:200], "519"))
                return
            ra_web(_ma("", str(uuid.uuid4())))          # lenh noi bo dau tien: trinh duyet chuyen tunnel sang OPEN
            if ts.get("drive"):
                RT.da_noi(ts["drive"])

                def canh_dia():
                    # May remote ghi vao o ao = ghi len dia Console (guacd ghi thang, cau noi khong thay). Dia < 10% trong: bao va ngat phien
                    # (thu muc phien bi xoa ngay khi ngat -> giai phong cho). Khong co cach chan rieng tung lan ghi cua may remote.
                    while not xong.wait(5):
                        if RT.dia_sap_day() and RT.co_du_lieu(ts["drive"]):
                            ra_web(_ma("error", RT.TB_DAY_DIA + " Phiên đã được ngắt để bảo vệ Console; file tạm của phiên đã xóa.", "513"))
                            xong.set()
                            try:
                                cs.shutdown(socket.SHUT_RDWR)
                            except OSError:
                                pass
                threading.Thread(target=canh_dia, daemon=True, name="rdp-canh-dia").start()

            def guacd_den_web():
                try:
                    while not xong.is_set():
                        ds, du = _tach(d.buf)
                        if ds:
                            d.buf = du
                            ra = ds
                            if td:                     # TheoDoi: False = nuot lenh; chuoi = thay lenh (vd ten file ve da loc)
                                ra = []
                                for x in ds:
                                    kq = td.tu_guacd(x[1])
                                    if kq is not False:
                                        ra.append(kq if isinstance(kq, str) else x[0])
                            if ra:
                                ra_web("".join(ra))
                        else:
                            d.them()
                except (OSError, ConnectionError, ValueError):
                    pass
                finally:
                    xong.set()
                    try:
                        cs.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
            threading.Thread(target=guacd_den_web, daemon=True).start()
            con = ""
            while not xong.is_set():
                _fin, op, data = doc_khung(cs)
                if op == 8:
                    break
                if op == 9:
                    cs.sendall(khung(10, data))
                    continue
                if op not in (0, 1, 2):
                    continue
                con += data.decode("utf-8", "replace")
                ds, con = _tach_web(con)
                gui = []
                for tho, phan in ds:
                    if phan and phan[0] == "":                  # lenh noi bo cua tunnel (ping) -> tra lai y nguyen, khong gui guacd
                        if len(phan) > 1 and phan[1] == "ping":
                            ra_web(tho)
                        continue
                    if td:
                        cho, tra = td.tu_web(phan)
                        for x in tra:
                            ra_web(x)
                        gui.extend(td.lay_gui_guacd())
                        if not cho:
                            continue
                    gui.append(tho)
                if gui:
                    g.sendall("".join(gui).encode("utf-8"))
        except (OSError, ConnectionError, ValueError):
            pass
        finally:
            xong.set()
            for s in (g, cs):
                if s is not None:
                    try:
                        s.close()
                    except OSError:
                        pass
            if td:
                td.ket_thuc_phien()
            RT.xoa_thu_muc(ts.get("drive"))                # duong 1: dong phien -> xoa file tam tren Console (sau khi dong socket guacd)
    return ham


def mo_phien(host, port, user, mk, domain, security, w, h, dpi, drive=None, theo_doi=None, chu=None):
    if not re.fullmatch(r"[A-Za-z0-9.\-:\[\]_]{1,253}", host or ""):
        return None, "Địa chỉ máy không hợp lệ."
    if not guacd_san_sang():
        return None, "guacd chưa chạy: bấm \"Cài / bật guacd\" ở trên."
    if not WS.dam_bao_chay():
        return None, "Cầu nối WebSocket chưa sẵn sàng."
    ts = {"host": host, "port": max(1, min(65535, int(port or 3389))), "user": user or "", "mk": mk or "", "domain": domain or "",
          "security": security if security in ("any", "nla", "tls", "rdp") else "any",
          "w": max(640, min(3840, int(w or 1280))), "h": max(480, min(2160, int(h or 720))), "dpi": max(72, min(192, int(dpi or 96))),
          "drive": drive, "theo_doi": theo_doi}
    tok = secrets.token_urlsafe(24)
    WS.dang_ky(tok, _xu_ly_ws(ts), giay=120, chu=chu, chuc_nang="thiet-bi-mang")   # T-1: ma gan nguoi tao; quyen = Thiet bi mang (khong phai UEM)
    return tok, ""


# ------------------------------------------------------------------ giao dien
CSS = """<style>
.rdp-luoi{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px 14px;}
.rdp-luoi label{display:block;font-size:13px;color:var(--chu-mo);margin-bottom:4px;}
.rdp-luoi input,.rdp-luoi select{width:100%;margin:0;}
.rdp-tt{display:inline-flex;align-items:center;gap:8px;font-weight:600;}
.rdp-tt i{width:9px;height:9px;border-radius:50%;background:var(--do);display:inline-block;}
.rdp-tt.ok i{background:var(--xanh);}
#rdp-log{background:#0f1114;color:#cfd6df;padding:10px;border-radius:8px;max-height:220px;overflow:auto;white-space:pre-wrap;font-size:12.5px;margin-top:10px;}
</style>"""

TRANG = """<div class="card" style="padding:12px 16px;"><div class="tk-hang" style="gap:12px;align-items:center;"><span class="rdp-tt" id="rdp-tt"><i></i><span>Đang kiểm tra...</span></span>
<span id="rdp-hop" hidden><button class="tk-nut" type="button" id="rdp-cai">Cài / bật guacd</button></span></div>
<div id="rdp-cho" hidden><p class="tk-ghi" style="margin:8px 0 0;">guacd chạy bằng Docker trên chính Console System, chỉ nghe 127.0.0.1. Lần cài đầu cần Internet để tải Docker và image (vài phút).</p>
<pre id="rdp-log" hidden></pre></div></div>
<div class="card"><h3>Kết nối Remote Desktop</h3>
<form id="rdp-f" autocomplete="off"><div class="rdp-luoi">
<div><label>Máy (IP hoặc tên)</label><input name="host" required placeholder="192.0.2.33"></div>
<div><label>Cổng</label><input name="port" value="3389" inputmode="numeric"></div>
<div><label>Tài khoản</label><input name="user" placeholder="Administrator"></div>
<div>@@MK@@</div>
<div><label>Domain (nếu có)</label><input name="domain"></div>
<div><label>Bảo mật</label><select name="security"><option value="any">Tự chọn</option><option value="nla">NLA</option><option value="tls">TLS</option><option value="rdp">RDP cũ</option></select></div>
</div>
<div class="tk-hang" style="margin-top:14px;gap:10px;"><button class="tk-nut chinh" type="submit">Kết nối</button>
<label style="display:flex;gap:6px;align-items:center;margin:0;"><input type="checkbox" name="tab_moi" checked> Mở trong tab mới</label>
<label style="display:flex;gap:6px;align-items:center;margin:0;"><input type="checkbox" name="luu"> Lưu vào danh sách</label>
<label style="display:flex;gap:6px;align-items:center;margin:0;"><input type="checkbox" name="luu_mk"> Lưu cả mật khẩu (mã hóa, chỉ bạn dùng)</label><span class="tk-ghi" id="rdp-tb"></span></div></form>
<p class="tk-ghi" style="margin-top:8px;">Không tích "Lưu cả mật khẩu" thì mật khẩu chỉ dùng cho lần kết nối này. Mật khẩu đã lưu được mã hóa trên Console System, không bao giờ hiện lại hay gửi về trình duyệt. Máy Windows cần bật Remote Desktop (cổng 3389).</p></div>
<div class="card"><h3>Máy đã lưu</h3><p class="tk-ghi" style="margin:0 0 8px;">Danh sách riêng của bạn. Bấm tên máy để kết nối; máy chưa lưu mật khẩu sẽ dùng mật khẩu đang nhập ở ô trên. Sửa, xóa, nhóm ở trang Phiên kết nối.</p>
<div id="rdp-ds"><span class="tk-ghi">Đang tải...</span></div></div>
<script>(function(){var $=function(i){return document.getElementById(i);};
function e_(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return '&#'+c.charCodeAt(0)+';';});}
function kt(){var sc=window.screen||{}; return {w:Math.min(innerWidth,sc.availWidth||innerWidth),h:Math.min(innerHeight,sc.availHeight||innerHeight),dpi:Math.round(96*(window.devicePixelRatio||1))};}
function moXem(tok,ten,w,k){var u='/remote-desktop/xem?tok='+encodeURIComponent(tok)+'&ten='+encodeURIComponent(ten)+(k&&k.tep?'&tep=1':(k&&k.tep_ma?'&tep='+encodeURIComponent(k.tep_ma):'')); if(w)w.location=u; else location.href=u;}
function veDs(){fetch('/remote-desktop/phien').then(function(r){return r.json();}).then(function(d){var ds=d.phien||[];
 $('rdp-ds').innerHTML=ds.length?ds.map(function(x){return '<button type="button" class="tk-nut" data-ma="'+e_(x.ma)+'" data-ten="'+e_(x.ten)+'" style="margin:0 6px 6px 0;" title="'+e_((x.user?x.user+'@':'')+x.host+(x.nhom?' · '+x.nhom:''))+'">'+e_(x.ten)+(x.co_mat_khau?'':' (chưa lưu mật khẩu)')+'</button>';}).join(''):'<span class="tk-ghi">Chưa có máy nào. Tích "Lưu vào danh sách" khi kết nối để lưu.</span>';}).catch(function(){$('rdp-ds').textContent='Không tải được danh sách.';});}
$('rdp-ds').onclick=function(e){var b=e.target.closest('button[data-ma]'); if(!b)return; var f=$('rdp-f'), d=kt(), w=f.tab_moi.checked?window.open('about:blank','_blank'):null;
 if(f.mk.value)d.mk=f.mk.value; $('rdp-tb').textContent='Đang chuẩn bị...';
 fetch('/remote-desktop/phien/'+encodeURIComponent(b.dataset.ma)+'/mo',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)}).then(function(r){return r.json();}).then(function(k){
  if(!k.tok){$('rdp-tb').textContent=k.tb||k.loi||'Không mở được.'; if(w)w.close(); return;} f.mk.value=''; $('rdp-tb').textContent=''; moXem(k.tok,b.dataset.ten,w,k);
 }).catch(function(){$('rdp-tb').textContent='Không gọi được máy chủ.'; if(w)w.close();});};
function tt(){fetch('/remote-desktop/trang-thai').then(function(r){return r.json();}).then(function(d){
 var e=$('rdp-tt'); e.className='rdp-tt'+(d.guacd?' ok':''); e.querySelector('span').textContent=d.guacd?'guacd đang kết nối được':(d.dang_cai?'Đang cài guacd...':'guacd chưa chạy');
 $('rdp-hop').hidden=!!d.guacd; $('rdp-cho').hidden=!!d.guacd; $('rdp-cai').disabled=!!d.dang_cai;
 if(!d.guacd&&d.log){$('rdp-log').hidden=false;$('rdp-log').textContent=d.log;$('rdp-log').scrollTop=1e9;}
 if(d.guacd_user_rieng===false){$('rdp-hop').hidden=false; $('rdp-cho').hidden=false; $('rdp-cho').querySelector('p').textContent='Cảnh báo: guacd đang chạy bằng user mặc định của image (uid 1000, có thể trùng tài khoản người thật trên Console). Bấm "Cài / bật guacd" để chạy lại bằng user hệ thống riêng; nếu vẫn hiện cảnh báo này, xem log bên dưới và ghi chú phát hành 2.0.12.';}
 if(d.dang_cai)setTimeout(tt,3000);});}
$('rdp-cai').onclick=function(){if(!confirm('Cài Docker (nếu chưa có) và chạy guacd trên Console System? Cần Internet, mất vài phút.'))return;
 fetch('/remote-desktop/cai',{method:'POST'}).then(function(){setTimeout(tt,800);});};
$('rdp-f').onsubmit=function(e){e.preventDefault(); var f=e.target, k0=kt();
 var d={host:f.host.value.trim(),port:f.port.value,user:f.user.value,mk:f.mk.value,domain:f.domain.value,security:f.security.value,w:k0.w,h:k0.h,dpi:k0.dpi};
 if(f.luu.checked){fetch('/phien/api/luu',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({loai:'rdp',host:d.host,port:d.port,user:d.user,domain:d.domain,security:d.security,
  mat_khau:f.luu_mk.checked?d.mk:'',luu_mat_khau:f.luu_mk.checked})}).then(function(r){return r.json();}).then(function(x){if(!x.ok)$('rdp-tb').textContent='Không lưu được: '+(x.loi||''); veDs();});}
 $('rdp-tb').textContent='Đang chuẩn bị...';
 var w=f.tab_moi.checked?window.open('about:blank','_blank'):null;
 fetch('/remote-desktop/ket-noi',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)}).then(function(r){return r.json();}).then(function(k){
  if(!k.tok){$('rdp-tb').textContent=k.tb||'Không mở được.'; if(w)w.close(); return;}
  f.mk.value=''; $('rdp-tb').textContent=''; moXem(k.tok,d.host,w,k);
 }).catch(function(){$('rdp-tb').textContent='Không gọi được máy chủ.'; if(w)w.close();});};
veDs(); tt();})();</script>"""

XEM = """<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TEN__ - Remote Desktop</title><style>
html,body{margin:0;height:100%;background:#000;overflow:hidden;font-family:system-ui,sans-serif;}
#man{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;}
#man>div{cursor:none;} #thanh{position:fixed;top:0;left:50%;transform:translate(-50%,-34px);transition:transform .2s;z-index:5;display:flex;gap:6px;
background:rgba(20,26,35,.94);border:1px solid #2b3746;border-top:0;border-radius:0 0 10px 10px;padding:6px 10px 8px;color:#e3e8ef;font-size:13px;align-items:center;}
#thanh:hover,#thanh.mo{transform:translate(-50%,0);} #thanh b{margin-right:6px;} #thanh button{background:#222b38;color:#e3e8ef;border:1px solid #33404f;border-radius:7px;padding:5px 10px;cursor:pointer;font-size:12.5px;}
#thanh button:hover{background:#2d3949;} #tb{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;color:#cfd6df;font-size:15px;text-align:center;padding:20px;z-index:4;}
</style><style>__TEP_CSS__</style></head><body><div id="man"></div><div id="tb">Đang kết nối tới __TEN__...</div>
<div id="thanh"><b>__TEN__</b><button id="b-cad" title="Gửi Ctrl+Alt+Del">Ctrl+Alt+Del</button><button id="b-win" title="Gửi phím Windows">Phím Win</button>
<button id="b-full">Toàn màn hình</button><button id="b-dong">Ngắt kết nối</button></div>
<script>__JS__</script>
<script>__TEP_JS__</script>
<script>(function(){var qs=new URLSearchParams(location.search), tok=qs.get('tok'), man=document.getElementById('man'), tb=document.getElementById('tb');
try{history.replaceState(null,'',location.pathname+'?ten='+encodeURIComponent(qs.get('ten')||''));}catch(e){}
var tun=new Guacamole.WebSocketTunnel('/uem-vnc-ws/'+tok), c=new Guacamole.Client(tun), disp=c.getDisplay(), el=disp.getElement();
man.appendChild(el);
function vua(){var dw=disp.getWidth(), dh=disp.getHeight(); if(!dw||!dh)return; disp.scale(Math.min(innerWidth/dw, innerHeight/dh, 1.5));}
disp.onresize=vua; var hen=null; window.addEventListener('resize',function(){clearTimeout(hen); hen=setTimeout(function(){c.sendSize(innerWidth,innerHeight); vua();},300);});
var TT={0:'',1:'Đang kết nối...',2:'Đang chờ máy trả lời...',3:'',4:'',5:'Đã ngắt kết nối. Nếu chưa vào được màn hình máy: kiểm tra tài khoản, mật khẩu và chế độ Bảo mật (máy Windows mới thường cần NLA kèm tài khoản).'}, daVao=false;
c.onstatechange=function(s){if(s===5&&daVao)TT[5]='Đã ngắt kết nối.'; if(s===3){daVao=true; tb.style.display='none'; document.getElementById('thanh').classList.add('mo'); setTimeout(function(){document.getElementById('thanh').classList.remove('mo');},2500);}
 else if(TT[s]){tb.style.display='flex'; if(s!==5||!tb.dataset.loi)tb.textContent=TT[s];}};
c.onerror=function(st){tb.style.display='flex'; tb.dataset.loi=1; tb.textContent='Lỗi: '+(st.message||'không rõ')+(st.code===519||st.code===769?' (kiểm tra máy đã bật Remote Desktop, tài khoản / mật khẩu)':'');};
tun.onerror=function(st){if(!tb.dataset.loi){tb.style.display='flex'; tb.textContent=st&&st.message?'Mất kết nối: '+st.message:'Không mở được kết nối tới Console. Lý do thường gặp: mã phiên đã dùng hoặc đã hết hạn (2 phút), tài khoản không đủ quyền Remote Desktop, hoặc phiên đăng nhập Console đã hết. Đóng tab này và mở lại từ trang Remote Desktop.';}};
var tep_=qs.get('tep')||'';
if(window.CSRdpTep)CSRdpTep.gan(c,{ten:qs.get('ten')||'',tep:/^(1|cai|day|loi)$/.test(tep_)?tep_:''});
c.connect('');
var m=new Guacamole.Mouse(el); m.onEach(['mousedown','mouseup','mousemove'],function(e){c.sendMouseState(e.state,true);});
var t=new Guacamole.Mouse.Touchscreen(el); t.onEach(['mousedown','mouseup','mousemove'],function(e){c.sendMouseState(e.state,true);});
var k=new Guacamole.Keyboard(document), giu_=function(){return !!(window.CSRdpTep&&CSRdpTep.giuPhim());};
k.onkeydown=function(s){if(giu_())return true; c.sendKeyEvent(1,s);}; k.onkeyup=function(s){if(giu_())return; c.sendKeyEvent(0,s);};
function phim(ds){ds.forEach(function(s){c.sendKeyEvent(1,s);}); ds.slice().reverse().forEach(function(s){c.sendKeyEvent(0,s);});}
document.getElementById('b-cad').onclick=function(){phim([0xFFE3,0xFFE9,0xFFFF]);};
document.getElementById('b-win').onclick=function(){phim([0xFFEB]);};
document.getElementById('b-full').onclick=function(){if(document.fullscreenElement)document.exitFullscreen(); else document.documentElement.requestFullscreen();};
document.getElementById('b-dong').onclick=function(){c.disconnect();};
c.onclipboard=function(st,mt){if(mt!=='text/plain')return; var r=new Guacamole.StringReader(st), s=''; r.ontext=function(x){s+=x;}; r.onend=function(){try{navigator.clipboard.writeText(s);}catch(e){}};};
window.addEventListener('paste',function(e){var s=(e.clipboardData||{}).getData&&e.clipboardData.getData('text/plain'); if(!s)return; var st=c.createClipboardStream('text/plain'), w=new Guacamole.StringWriter(st); w.sendText(s); w.sendEnd();});
window.onbeforeunload=function(){try{c.disconnect();}catch(e){}};
})();</script></body></html>"""


def _mo_kem_tep(n, chu, host, *ts):
    """Goi mo_phien kem o dia ao neu nguoi mo co quyen remote-file. Tra dict JSON {tok, tb, tep, tep_tb}. Mo that bai -> xoa thu muc vua tao."""
    nc = (n or {}).get("nc")
    try:
        drive, tep_tb = RT.chuan_bi(nc, chu)
    except (OSError, ValueError) as e:
        drive, tep_tb = None, "Không tạo được thư mục tạm truyền file (%s)." % type(e).__name__
    td = RT.TheoDoi(nguoi=(n or {}).get("ten") or "-", may=str(host)[:80], cho_phep=bool(drive))
    try:
        tok, tb = mo_phien(host, *ts, drive=drive, theo_doi=td, chu=chu)
    except (TypeError, ValueError):
        tok, tb = None, "Thông số không hợp lệ."
    if not tok:
        RT.xoa_thu_muc(drive)
    # tep_ma (B6): ly do tat truyen file -> trang xem hien huong dan co dinh (khong dua chu tu do len URL). "" = khong quyen remote-file
    tep_ma = "" if (drive or not tep_tb or not tok) else ("day" if tep_tb.startswith(RT.TB_DAY_DIA) else ("cai" if "Cài / bật guacd" in tep_tb else "loi"))
    return {"tok": tok, "tb": tb, "tep": bool(tok and drive), "tep_tb": tep_tb, "tep_ma": tep_ma}


def register_rdp(app):
    from ui import render_page
    RT.chay_nen()                                          # don thu muc truyen file: luc khoi dong + moi 10 phut

    @app.route("/remote-desktop")
    def rdp_trang():
        return render_page(CSS + TRANG.replace("@@MK@@", o_mat_khau("mk", "Mật khẩu")), active="/phien?tab=rdp", title="Remote Desktop",
                           subtitle="Điều khiển máy Windows qua RDP ngay trong trình duyệt (guacd)")

    @app.route("/remote-desktop/trang-thai")
    def rdp_trang_thai():
        return jsonify(trang_thai())

    @app.route("/remote-desktop/cai", methods=["POST"])
    def rdp_cai():
        return jsonify({"ok": cai_guacd(_nguoi()[0])})

    @app.route("/remote-desktop/ket-noi", methods=["POST"])
    def rdp_ket_noi():
        j = request.get_json(silent=True) or {}
        n, chu = _nguoi()
        return jsonify(_mo_kem_tep(n, chu, str(j.get("host", "")).strip(), j.get("port"), str(j.get("user", "")), str(j.get("mk", "")),
                                   str(j.get("domain", "")), str(j.get("security", "any")), j.get("w"), j.get("h"), j.get("dpi")))

    # ---- 2.0.11 B1: phien RDP da luu (kho rieng tung user, features/terminal/phien.py). Mat khau giai ma O MAY CHU, khong bao gio ra trinh duyet.
    @app.route("/remote-desktop/phien")
    def rdp_phien_ds():
        n, chu = _nguoi()
        if not chu:
            return jsonify({"ok": False, "loi": "Không xác định được tài khoản.", "phien": []}), 403
        ds = [x for x in KP.doc(chu)["phien"] if x.get("loai") == "rdp" and not x.get("tam")]
        ds.sort(key=lambda x: ((x.get("nhom") or "~").lower(), str(x.get("ten", "")).lower()))
        return jsonify({"ok": True, "phien": [KP.cong_khai(x) for x in ds]})

    @app.route("/remote-desktop/phien/<ma>/mo", methods=["POST"])
    def rdp_phien_mo(ma):
        from consolesystem.core import mat_khau_thiet_bi as MKTB
        n, chu = _nguoi()
        if not chu or not _MAU_MA.fullmatch(ma or ""):
            return jsonify({"tok": None, "tb": "Mã phiên không hợp lệ."}), 400
        p = KP.tim(chu, ma, "rdp")
        if not p:
            return jsonify({"tok": None, "tb": "Không có máy này trong danh sách của bạn."}), 404
        j = request.get_json(silent=True) or {}
        mk = str(j.get("mk") or "") or MKTB.giai_ma(chu, ma, p.get("mk", ""))
        kq = _mo_kem_tep(n, chu, p.get("host", ""), p.get("port") or 3389, p.get("user", ""), mk, p.get("domain", ""), p.get("security", "any"),
                         j.get("w"), j.get("h"), j.get("dpi"))
        mk = ""
        if kq["tok"]:
            _ghi_nhat_ky(n, "Remote Desktop: mở phiên đã lưu", "ma=%s host=%s user=%s" % (ma, p.get("host", ""), str(p.get("user", ""))[:64]))
        return jsonify(kq)

    @app.route("/remote-desktop/xem")
    def rdp_xem():
        ten = _esc((request.args.get("ten") or "Remote Desktop")[:80])
        html = (XEM.replace("__TEN__", ten).replace("__TEP_CSS__", _TEP_CSS.replace("</style", "<\\/style"))
                .replace("__TEP_JS__", _TEP_JS.replace("</script", "<\\/script")).replace("__JS__", _JS.replace("</script", "<\\/script")))
        return Response(html, mimetype="text/html", headers={"Referrer-Policy": "no-referrer"})   # T-1: ma phien tren URL khong lot qua Referer
