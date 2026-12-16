#!/usr/bin/env python3
# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""
Console System - chay 1 PHIEN KET NOI ben trong tmux (goi tu phien-mo.sh).

Doc dinh nghia phien tu <du lieu>/phien/<chu>.json (danh sach thiet bi RIENG cua nguoi dung, do trang "Phien ket noi" ghi, xem ui/phien.py) roi chay dung chuong trinh bang DANH SACH DOI SO - khong qua
shell, nen host/user la gi di nua cung khong chen lenh duoc.

Ket noi rot / thiet bi khoi dong lai -> KHONG dong phien: hien thong bao va
cho bam Enter de ket noi lai (giong nut "R" cua MobaXterm), q de dong.

Telnet: Debian khong cai san lenh telnet, va quy tac du an la khong them goi
he thong khi tu lam duoc -> tu viet 1 trinh telnet nho (du cho switch/router:
tra loi thuong luong IAC, dat che do ky tu tung phim).
"""
import json
import os
import re
import select
import socket
import subprocess
import sys
import termios
import time
import tty

def _thu_muc_du_lieu():
    """Cung quy tac voi ui/duongdan.py (tien trinh doc lap nen khong nap ui): dau .bo-cuc-moi -> <goc>/data."""
    goc = os.environ.get("CONSOLE_PI_DATA")
    if not goc:
        moi = "/var/lib/console-system"
        goc = moi if os.path.exists(os.path.join(moi, ".bo-cuc-moi")) else "/var/lib/console-pi"
    return os.path.join(goc, "data") if os.path.exists(os.path.join(goc, ".bo-cuc-moi")) else goc


DU_LIEU = _thu_muc_du_lieu()
THU_MUC_PHIEN = os.path.join(DU_LIEU, "phien")          # 2.0.10: danh sach thiet bi RIENG TUNG USER: phien/<chu>.json
MAU = {"xanh": "\033[1;32m", "vang": "\033[1;33m", "do": "\033[1;31m", "xam": "\033[0;37m",
       "het": "\033[0m"}


def doc_phien(ma, chu=None):
    """Dinh nghia phien: cong serial -> baud mac dinh (doi baud do dashboard respawn); thiet bi mang -> danh sach cua CHINH `chu` (khong tra theo ma toan cuc)."""
    if ma.startswith("serial-"):
        cong = ma[len("serial-"):]
        return {"ma": ma, "loai": "serial", "cong": cong, "baud": 9600, "ten": cong}
    if not chu or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", chu):
        return None
    try:
        for p in json.load(open(os.path.join(THU_MUC_PHIEN, chu + ".json"), encoding="utf-8")).get("phien", []):
            if p.get("ma") == ma:
                return p
    except (OSError, ValueError):
        pass
    return None


def in_ra(s, mau="xam"):
    sys.stdout.write(f"{MAU[mau]}{s}{MAU['het']}\r\n")
    sys.stdout.flush()


# ------------------------------------------------------------ telnet
IAC, DONT, DO, WONT, WILL, SB, SE = 255, 254, 253, 252, 251, 250, 240
ECHO, SGA, NAWS, TTYPE = 1, 3, 31, 24


def telnet(host, cong):
    """Trinh telnet toi gian: dong y ECHO/SGA cua may kia, tu choi cac tuy chon khac."""
    s = socket.create_connection((host, cong), timeout=10)
    s.settimeout(None)
    fd = sys.stdin.fileno()
    cu = termios.tcgetattr(fd)
    tty.setraw(fd)
    try:
        dem = b""
        while True:
            r, _, _ = select.select([s, fd], [], [])
            if s in r:
                du = s.recv(4096)
                if not du:
                    break
                dem += du
                ra = bytearray()
                i = 0
                while i < len(dem):
                    b = dem[i]
                    if b != IAC:
                        ra.append(b); i += 1; continue
                    if i + 1 >= len(dem):
                        break
                    lenh = dem[i + 1]
                    if lenh == IAC:
                        ra.append(IAC); i += 2; continue
                    if lenh in (DO, DONT, WILL, WONT):
                        if i + 2 >= len(dem):
                            break
                        opt = dem[i + 2]
                        if lenh == WILL:
                            s.sendall(bytes([IAC, DO if opt in (ECHO, SGA) else DONT, opt]))
                        elif lenh == DO:
                            s.sendall(bytes([IAC, WILL if opt == SGA else WONT, opt]))
                        i += 3; continue
                    if lenh == SB:
                        j = dem.find(bytes([IAC, SE]), i)
                        if j < 0:
                            break
                        i = j + 2; continue
                    i += 2
                dem = dem[i:]
                os.write(sys.stdout.fileno(), bytes(ra))
            if fd in r:
                du = os.read(fd, 1024)
                if not du:
                    break
                if b"\x1d" in du:          # Ctrl+] = thoat telnet (nhu telnet chuan)
                    break
                s.sendall(du.replace(bytes([IAC]), bytes([IAC, IAC])))
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, cu)
        s.close()


# ------------------------------------------------------------ chay
# Thiet bi mang doi cu (Cisco 2960/3750 IOS cu...) chi biet thuat toan SSH da bi OpenSSH moi tat mac dinh -> tu bat them khi thiet bi bao "no matching ..."
SSH_CU = ["-o", "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1,diffie-hellman-group-exchange-sha1",
          "-o", "HostKeyAlgorithms=+ssh-rsa", "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
          "-o", "Ciphers=+aes128-cbc,aes192-cbc,aes256-cbc,3des-cbc", "-o", "MACs=+hmac-sha1"]


def can_che_do_cu(argv):
    """Thu ket noi KHONG tuong tac (BatchMode) de xem thiet bi co bao 'no matching key exchange/host key/cipher/mac' khong."""
    thu = (tien_to_ha_quyen() or []) + argv[:1] + ["-o", "BatchMode=yes", "-o", "ConnectTimeout=8"] + argv[1:] + ["true"]
    try:
        r = subprocess.run(thu, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return bool(re.search(r"no matching (key exchange|host key type|cipher|MAC)", r.stderr or "", re.I))


HOME_SSH = "/var/lib/console-ssh"
RE_HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:\-]{0,254}")
RE_USER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-\\]{0,63}")
# rà soát bảo mật M-1: ssh chay duoi user khong dac quyen `console-ssh` (khong co khoa/known_hosts/agent cua root), khong doc ~/.ssh/config, tat escape `~C` (khong mo duoc -L/-R/-D),
# khong chuyen tiep agent/X11/cong, khong chay lenh cuc bo. Bat buoc co ten dang nhap (khong tu thanh root@thiet-bi).
CO_AN_TOAN = ["-F", "/dev/null", "-e", "none", "-o", "PermitLocalCommand=no", "-o", "ClearAllForwardings=yes", "-o", "ForwardAgent=no", "-o", "ForwardX11=no",
              "-o", "PubkeyAuthentication=no", "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=30"]


def dia_chi_cua_may():
    """Moi dia chi IP cua chinh Pi (de chan phien SSH/Telnet quay lai chinh no)."""
    import ipaddress
    ds = set()
    try:
        ra = subprocess.run(["ip", "-j", "addr"], capture_output=True, text=True, timeout=3).stdout
        for nic in json.loads(ra or "[]"):
            for a in nic.get("addr_info", []):
                if a.get("local"):
                    ds.add(ipaddress.ip_address(a["local"].split("%")[0]))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return ds


def chon_dich(host, cua_may=None):
    """rà soát bảo mật N-1: phan giai DNS MOT lan, tu choi neu BAT KY dia chi nao la loopback/chua dinh tuyen/link-local/multicast/dia chi cua chinh Pi (khong cho phien thiet bi
    mang thanh cong go vao Flask :5000 va cac dich vu noi bo). Tra (ip, None) hoac (None, ly_do). Ket noi dung IP da kiem (chong DNS doi giua chung)."""
    import ipaddress
    try:
        kq = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return None, "Không phân giải được địa chỉ thiết bị."
    cua_may = dia_chi_cua_may() if cua_may is None else cua_may
    chon = None
    for ai in kq:
        try:
            ip = ipaddress.ip_address(ai[4][0].split("%")[0])
        except ValueError:
            return None, "Địa chỉ thiết bị không hợp lệ."
        if getattr(ip, "ipv4_mapped", None):
            ip = ip.ipv4_mapped
        if ip.is_loopback or ip.is_unspecified or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip in cua_may:
            return None, "Không cho kết nối tới chính máy Console (loopback/địa chỉ của Pi) hoặc địa chỉ đặc biệt."
        chon = chon or ip
    return (str(chon), None) if chon else (None, "Không phân giải được địa chỉ thiết bị.")


def tien_to_ha_quyen():
    """Lenh ha quyen xuong console-ssh; None neu he thong khong co user nay (FAIL CLOSED: khong chay ssh bang root)."""
    try:
        import pwd
        pwd.getpwnam("console-ssh")
    except (ImportError, KeyError):
        return None
    return ["setpriv", "--reuid=console-ssh", "--regid=console-ssh", "--init-groups", "env", "HOME=" + HOME_SSH, "USER=console-ssh", "LOGNAME=console-ssh"]


def lenh_cua(p, chu=None, ip=None):
    loai = p.get("loai")
    if loai == "ssh":
        host, user = p.get("host", ""), p.get("user", "")
        if not (RE_HOST.fullmatch(host or "") and RE_USER.fullmatch(user or "")):
            return None
        cong = str(int(p.get("port") or 22))
        kh = os.path.join(HOME_SSH, "known_hosts-" + re.sub(r"[^a-z0-9-]", "", (chu or "chung").lower())[:40])
        dich = ip or host                                  # IP da kiem tra (chon_dich); HostKeyAlias giu known_hosts theo ten thiet bi
        return ["ssh"] + CO_AN_TOAN + ["-o", "UserKnownHostsFile=" + kh, "-o", "HostKeyAlias=" + host, "-p", cong, "--", f"{user}@{dich}"]
    if loai == "serial":
        return ["/opt/console-pi/scripts/microcom-khoa.py", str(int(p.get("baud") or 9600)), p["cong"]]
    return None


def mot_lan(p, chu=None):
    loai = p.get("loai")
    ten = p.get("ten") or p.get("host") or p.get("cong")
    if chu and loai == "serial":      # ve phien rieng khong qua khoa cong: ban ghi SSH bi sua sang serial khong duoc mo cong (cong serial chi mo qua serial-<cong>)
        in_ra("Cổng console chỉ mở từ mục Cổng console (tên cổng), không mở bằng phiên này.", "do")
        return
    if loai == "telnet":
        cong = int(p.get("port") or 23)
        in_ra(f"== Telnet {p['host']}:{cong}  ({ten}) ==", "xanh")
        in_ra("Thoát telnet: Ctrl+]", "xam")
        ip, ly = chon_dich(p["host"])
        hq = tien_to_ha_quyen()
        if ip is None or hq is None:
            in_ra(ly or "Máy chưa có tài khoản console-ssh: không mở Telnet (không chạy bằng root).", "do")
            return
        # telnet chay trong tien trinh CON duoi console-ssh (khong root), dung IP da kiem tra
        subprocess.call(hq + [sys.executable, os.path.abspath(__file__), "--telnet-con", ip, str(cong)])
        return
    ip_ssh = None
    if loai == "ssh":
        ip_ssh, ly = chon_dich(p.get("host", ""))
        if ip_ssh is None:
            in_ra(ly, "do")
            return
    argv = lenh_cua(p, chu, ip_ssh)
    if loai == "ssh":
        hq = tien_to_ha_quyen()
        if argv is None or hq is None:
            in_ra("Thiết bị thiếu tên đăng nhập/địa chỉ hợp lệ, hoặc máy chưa có tài khoản console-ssh: không mở SSH (không chạy bằng root).", "do")
            return
    if loai == "ssh" and can_che_do_cu(argv):
        argv = argv[:1] + SSH_CU + argv[1:]
        in_ra("Thiết bị dùng thuật toán SSH đời cũ: tự bật chế độ tương thích (kém an toàn hơn, chỉ dùng trong mạng quản trị).", "vang")
    if loai == "ssh":
        in_ra(f"== SSH {argv[-1]} cổng {argv[argv.index('-p') + 1]}  ({ten}) ==", "xanh")
    else:
        in_ra(f"== Cổng console /dev/{p['cong']} · {p.get('baud', 9600)} baud  ({ten}) ==", "xanh")
        in_ra("Ctrl+] = gửi BREAK. Thoát: dùng nút đóng phiên.", "xam")
    subprocess.call(hq + argv if loai == "ssh" else argv)


def main():
    args = sys.argv[1:]
    if len(args) == 3 and args[0] == "--telnet-con":              # tien trinh con (da ha quyen) cho Telnet
        try:
            telnet(args[1], int(args[2]))
        except (OSError, ValueError) as e:
            in_ra(f"Không kết nối được: {e}", "do")
        return
    chu = None
    if len(args) >= 2 and args[0] == "--chu":
        chu, args = args[1], args[2:]
    ma = args[0] if args else ""
    if not re.fullmatch(r"[a-z0-9][a-zA-Z0-9-]{0,47}", ma):
        in_ra("Mã phiên không hợp lệ.", "do"); time.sleep(5); return
    while True:
        p = doc_phien(ma, chu)
        if not p:
            in_ra("Phiên này không còn (đã bị xoá?).", "do"); time.sleep(8); return
        mot_lan(p, chu)
        in_ra("")
        in_ra("Phiên đã kết thúc.  Enter = kết nối lại   ·   q = đóng phiên", "vang")
        try:
            chon = sys.stdin.readline().strip().lower()
        except KeyboardInterrupt:
            return
        if chon == "q":
            return


if __name__ == "__main__":
    main()
