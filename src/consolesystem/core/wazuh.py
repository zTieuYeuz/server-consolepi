# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""WAZUH chay ngay tren may Console (Docker, 3 khoi: manager + indexer + dashboard), dua tren wazuh-docker v5.0.0 (single-node).
Quyet dinh thiet ke (CHUA kiem tren may that: chua co Docker/nft, xem TIEN-DO): Docker iptables=false; container dung network_mode host + cgroup_parent cswazuh.slice
-> giu dung IP nguon syslog (khong NAT/docker-proxy), chan loopback Console bang nft theo cgroup (bang console_wazuh).
Moi lenh he thong qua _chay (test thay the). KHONG co gi o day tu goi Docker/nft khi import."""
import contextlib
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import stat
import subprocess
import threading
import time
import urllib.request

from consolesystem.core import duongdan as DD
from consolesystem.core.nhatky import bo_qua as _bo_qua
from consolesystem.core.store import ghi_nguyen_tu

BANG_NFT = "console_wazuh"
SLICE = "cswazuh.slice"             # KHONG dung dau "-": systemd coi "a-b.slice" la con cua a.slice (cgroup long 2 cap), nft "level 1" se khong khop
PHIEN_BAN = "5.0.0"                       # ban on dinh moi nhat (wazuh-docker v5.0.0, 15/12/2026). Chua ghim digest: ghim sau khi pull that (ghim_digest)
CHUC_NANG = "wazuh"
CONG_LOOPBACK = (9200, 5601, 55000)       # Indexer, Dashboard, API: 5601 root + nginx; 9200 va 55000 chi root + container Wazuh (nft)
CONG_NOI_BO_KHAC = (9300, 9600, 1516)     # indexer transport, performance analyzer, cluster manager: host network se mo ra moi giao dien neu khong chan
CONG_AUTHD = 1515                         # W3: authd nghe 0.0.0.0 nhung 5.0 ghi danh bang token qua 1517: DONG tu LAN (nft), manager van nghe de container dung noi bo
VAO_WAZUH = "/app/wz-home"                # trang vao khung: Dashboard mac dinh (/) tra "Application Not Found" cho nguoi dung moi chua co route mac dinh
CONG_WAZUH_WEB = 8446                     # nguon rieng cua Wazuh Dashboard (nginx HTTPS, auth_request toi Console): mo ra LAN khi Wazuh bat
CONG_CONTAINER_CHO_PHEP = (9200, 9300, 9600, 5601, 55000, 1514, 1516, 1517)      # cong LOCAL ma container Wazuh duoc noi toi (them DNS toi resolver, xem nft_luat)
CONG_AGENT = (1514, 1517)                 # 5.0: agent ghi danh + gui du lieu qua HTTPS 1517 (khong con 1515 / mat khau ghi danh); 1514 remoted. Mo cho ca LAN
CONG_DASHBOARD = 5601
RAM_TOI_THIEU_KB = 7_300_000              # "8 GB": may 8 GB that bao MemTotal ~7.9 GB
# W6: ban DA DUYET -> ghim sha256 (chi so manifest da kiem 18/12/2026, tren Docker Hub) + sha256 cua script chung chi. Ban chua co o day (cap nhat len ban moi) = ghim LAN DAU sau khi keo.
PIN_ANH = {"5.0.0": {"manager": "sha256:ae653083a01e0cd7c442e21e903e1f55184a331ef9269ecbbafee8866ad4c171", "indexer": "sha256:1be5e14fe24ad87935f8f7fd1b8a801ccb3829dac61ad7d2299ca508fd34d61e",
                     "dashboard": "sha256:8cada682eeda00c522f2926ee7e4a944db0a8e145c72d4021f251da09fea2db1", "agent": "sha256:d87b12ff626ac3719fa6a6d3b5773fa7120788b24f76b1c3c862a9eeab1d5ef6",
                     "rsyslog": "sha256:d94de0a13a02bd243423808bdc85ba256814ee0edaace4b0fb1498ca70966341"}}
PIN_SCRIPT_CHUNG_CHI = {"5.0.0": "087ad70b9a5e5801c9958e525f1a6b2b44b1f4d8b24ef291c4dc37426612de8a"}
DON_VI_UU_TIEN = ("nginx.service", "console-system-dashboard.service")     # W5: OOM killer uu tien giu (OOMScoreAdjust thap); Wazuh bi gioi han MemoryMax rieng
DIR_UU_TIEN = "/etc/systemd/system/%s.d"
FILE_UU_TIEN = "cs-wazuh-oom.conf"
GIU_RAM_CHO_MAY = 2 * 1024 ** 3           # W5: MemoryMax cua cswazuh.slice = RAM - 2 GB
ID_CONTAINER = 101                        # W7: uid/gid ma 3 container Wazuh dung (tep trong thu muc du lieu mang so nay)
GIU_BAN_SAO = 3                           # W9: so ban luu truoc cap nhat giu lai
KY_TU_DAC_BIET = "._+=~-"                 # tap con cua bo ky tu Wazuh cho phep (A-Za-z0-9 . , _ + : @ % ^ = ~ -), an toan cho YAML/shell/URL
_HEAP = re.compile(r"[1-9][0-9]{0,2}[mg]")
_VER = re.compile(r"[0-9]{1,2}\.[0-9]{1,2}\.[0-9]{1,3}")
DICH_VU_SLICE_FILE = "/etc/systemd/system/" + SLICE
FILE_NGINX = "/etc/nginx/console-pi-wazuh/wazuh-nguon.http"          # include o muc HTTP (server rieng cong CONG_WAZUH_WEB); duoi .http de ban Console cu (include *.conf trong server 443) bo qua
FILE_NGINX_CU = "/etc/nginx/console-pi-wazuh/wazuh.conf"          # wazuh-1/2: /wazuh/ cung nguon tren 443 (DA BO) - don khi gap
FILE_NGINX_CHINH = "/etc/nginx/sites-available/console-pi.conf"
DIR_NGINX = "/etc/nginx/console-pi-wazuh"
FILE_DOCKER_JSON = "/etc/docker/daemon.json"
FILE_SYSCTL = "/etc/sysctl.d/99-console-wazuh.conf"
RSYSLOG_ANH = "rsyslog/rsyslog-collector:2026-10"      # rsyslog CHINH THUC cua du an rsyslog (Ubuntu 24.04, rsyslog 8.2610); anh 'syslog_appliance_alpine' bi bo vi la ban 2018
TEN_AGENT_SYSLOG = "console-syslog"
NHOM_AGENT_SYSLOG = "console-syslog-nhom"      # nhom rieng, khong co cau hinh dung chung
SERVICES_SYSLOG = ("syslog.rsyslog", "syslog.agent")
TEN_TIEN_TO = "cs-"                       # tien to ten nguoi dung chuyen sang Wazuh: khong bao gio trung user noi bo (admin, kibanaserver...) trong rolesmapping theo ten
_KHOA_JOB = threading.Lock()
HAN_KHOE = 900                            # giay cho 3 container khoe (bat va cap nhat)


def _chay(lenh, **kw):
    return subprocess.run(lenh, capture_output=True, text=True, timeout=kw.pop("timeout", 120), **kw)


# ------------------------------------------------------------------------------------------------- duong dan
def dir_bi_mat():
    return os.path.join(DD.GOC, "secrets", "wazuh") if DD.BO_CUC_MOI else os.path.join(DD.GOC, "wazuh-secrets")


def dir_du_lieu():
    """Cau hinh + du lieu NHO cua Wazuh (compose, volume manager/dashboard): nam trong data/ => co trong sao luu Console, song qua tat/bat, cap nhat, lui ban."""
    return os.path.join(DD.THU_MUC_DU_LIEU, "wazuh")


def dir_du_lieu_lon():
    """Du lieu LON (Indexer, nhat ky/hang doi manager): ngoai data/ -> KHONG vao sao luu va khoi phuc khong xoa no."""
    return os.path.join(DD.GOC, "wazuh-du-lieu")


def _file_bat():
    return os.path.join(DD.THU_MUC_DU_LIEU, "wazuh.bat")


def _file_tien_do():
    return os.path.join(DD.THU_MUC_DU_LIEU, "wazuh-tien-do.json")


def dang_bat():
    return os.path.exists(_file_bat())


# ------------------------------------------------------------------------------------------------- RAM, bi mat
def slice_unit(meminfo):
    """W5: slice Wazuh co tran bo nho (RAM - 2 GB, toi thieu 1 GB): Wazuh tran thi bi OOM RIENG trong slice, khong keo nginx/Console."""
    m = re.search(r"^MemTotal:\s+(\d+)\s*kB", meminfo, re.M)
    tran = max(1024 ** 3, int(m.group(1)) * 1024 - GIU_RAM_CHO_MAY) if m else 1024 ** 3
    return "[Unit]\nDescription=Console System Wazuh containers\n[Slice]\nMemoryAccounting=yes\nMemoryMax=%d\n" % tran


def kiem_id_container(nhom=None, nguoi=None, bo_qua_netdev=False):
    """W7: uid/gid 101 cua container phai khong trung NHOM co thanh vien / nguoi dung dang nhap duoc tren may (tep Wazuh mang so nay, nhom do doc/ghi duoc khoa agent, cau hinh Manager).
    Tra danh sach ly do (rong = on). `nhom`/`nguoi` de test thay the grp/pwd."""
    import grp
    import pwd
    ly = []
    try:
        g = (nhom or grp.getgrgid)(ID_CONTAINER)
        if g.gr_mem and not (bo_qua_netdev and g.gr_name == "netdev"):
            ly.append("Nhóm số %d trên máy này là “%s” và có thành viên (%s); Wazuh dùng số này cho tệp dữ liệu nên các thành viên đó đọc/ghi được khóa và cấu hình Wazuh. Gỡ thành viên khỏi nhóm hoặc đổi số nhóm rồi bật lại." % (ID_CONTAINER, g.gr_name, ", ".join(g.gr_mem)))
    except KeyError:
        pass
    try:
        u = (nguoi or pwd.getpwuid)(ID_CONTAINER)
        if not u.pw_shell.endswith(("nologin", "false")):
            ly.append("Người dùng số %d trên máy này là “%s” (đăng nhập được); Wazuh dùng số này cho tệp dữ liệu. Đổi số người dùng đó rồi bật lại." % (ID_CONTAINER, u.pw_name))
    except KeyError:
        pass
    return ly


def kiem_ram(meminfo):
    m = re.search(r"^MemTotal:\s+(\d+)\s*kB", meminfo, re.M)
    if not m:
        return False, "Không đọc được dung lượng RAM của máy: không bật Wazuh."
    kb = int(m.group(1))
    if kb < RAM_TOI_THIEU_KB:
        return False, "Máy chỉ có %.1f GB RAM. Wazuh cần tối thiểu 8 GB (khuyên 16 GB): không cho bật." % (kb / 1048576)
    return True, ""


def _meminfo():
    with open("/proc/meminfo", encoding="utf-8") as f:
        return f.read()


def heap_cho(meminfo):
    """Heap Indexer theo RAM may: 1/4 RAM, toi thieu 1g, toi da 31g (Console + may tram dung chung RAM)."""
    m = re.search(r"^MemTotal:\s+(\d+)\s*kB", meminfo, re.M)
    gb = int(m.group(1)) // 1048576 if m else 0
    return "%dg" % max(1, min(31, gb // 4))


def _mat_khau():
    kho = ("abcdefghijkmnopqrstuvwxyz", "ABCDEFGHJKLMNPQRSTUVWXYZ", "23456789", KY_TU_DAC_BIET)
    c = [secrets.choice(k) for k in kho] + [secrets.choice("".join(kho)) for _ in range(28)]
    secrets.SystemRandom().shuffle(c)
    return "".join(c)                                   # 32 ky tu, du 4 loai: dung luat mat khau cua Wazuh (12-64, co hoa/thuong/so/ky hieu)


MAT_KHAU_TEN = ("WAZUH_INDEXER_ADMIN_PASSWORD", "WAZUH_INDEXER_KIBANASERVER_PASSWORD", "WAZUH_INDEXER_MANAGER_PASSWORD", "WAZUH_MANAGER_API_PASSWORD", "WAZUH_MANAGER_WUI_PASSWORD")
# tep -> khoa (dung nhu tools/utils/deployment/credentials-conf.sh cua wazuh-docker v5.0.0: moi container chi nhan tep cua minh)
TEP_BI_MAT = {"indexer": MAT_KHAU_TEN[:3], "manager": (MAT_KHAU_TEN[2], MAT_KHAU_TEN[3], MAT_KHAU_TEN[4]), "dashboard": (MAT_KHAU_TEN[1], MAT_KHAU_TEN[4])}


def sinh_bi_mat():
    return {k: _mat_khau() for k in MAT_KHAU_TEN}


def bao_dam_bi_mat(duong=None):
    """Tao 1 lan: bi-mat.json + credentials/{indexer,manager,dashboard}.env (600, thu muc 700). Co roi thi doc lai (Indexer da khoi tao bang mat khau cu: doi la hong)."""
    tep_bm = duong or os.path.join(dir_bi_mat(), "bi-mat.json")
    try:
        with open(tep_bm, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        pass
    thu_muc = os.path.dirname(tep_bm)
    os.makedirs(os.path.join(thu_muc, "credentials"), mode=0o700, exist_ok=True)
    for d in (thu_muc, os.path.join(thu_muc, "credentials")):
        os.chmod(d, 0o700)
    b = sinh_bi_mat()
    for ten, khoa in TEP_BI_MAT.items():
        ghi_nguyen_tu(os.path.join(thu_muc, "credentials", ten + ".env"), "".join("%s=%s\n" % (k, b[k]) for k in khoa).encode(), 0o600)
    ghi_nguyen_tu(tep_bm, json.dumps(b).encode(), 0o600)
    return b


# ------------------------------------------------------------------------------------------------- quyen vao Wazuh
def vai_tro_cho(nc):
    """Vai tro Wazuh cho nguoi da qua cua: Super Admin / 'toan' -> admin; 'xem' -> chi doc. Khong co quyen -> None."""
    if nc is None:
        return None
    if nc.super_admin or nc.quyen.get(CHUC_NANG) == "toan":
        return "cs_wazuh_admin"
    return "cs_wazuh_read" if nc.quyen.get(CHUC_NANG) == "xem" else None


def quyet_dinh_cong(n):
    """Tra (ma, ten_nguoi_dung, vai_tro). 200 = vao; 401 = chua dang nhap; 403 = khong quyen/chua 2 lop; 503 = Wazuh chua san sang. FAIL-CLOSED.
    Wazuh toan quyen = ngang quyen quan tri may (xoa agent, chay lenh tren agent): nguoi KHONG phai Super Admin PHAI co 2 lop, ke ca 'chi xem' (log nhay cam)."""
    khong = (None, "", "")
    if n is None or n.get("cuc_bo") or n.get("hong"):
        return (401,) + khong[1:]
    if n.get("cai_mfa"):
        return (403,) + khong[1:]
    nc = n.get("nc")
    vt = vai_tro_cho(nc)
    if vt is None or (not nc.super_admin and not n.get("mfa_da_cai")):
        return (403,) + khong[1:]
    ten = str(n.get("ten") or "")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@-]{0,63}", ten):
        return (403,) + khong[1:]                      # ten la di vao header proxy: chi nhan ky tu an toan
    return (200 if (dang_bat() and san_sang()) else 503), TEN_TIEN_TO + ten, vt      # quyen chi theo vai tro (x-proxy-roles), khong theo ten


def san_sang():
    """Dashboard dang tra loi tren loopback (nginx se goi). Doc co 'san sang' do job bat ghi; mat khi tat."""
    return os.path.exists(os.path.join(DD.THU_MUC_DU_LIEU, "wazuh.san-sang"))


def nguoi_vao_duoc(d):
    """{'uid:ver:vai_tro'}: doi quyen/khoa/xoa/doi mat khau -> khac di -> Console cat phien Wazuh dang mo (khoi dong lai dashboard)."""
    from consolesystem.core import nguoidung as ND
    kq = set()
    for uid, u in d["nguoi_dung"].items():
        if u["trang_thai"] != "hoat_dong":
            continue
        m = "toan" if u["super_admin"] else ND.quyen_hieu_luc(uid, d)[0].get(CHUC_NANG)
        if m in ("xem", "toan"):
            kq.add("%s:%s:%s" % (uid, u.get("ver"), m))
    return kq


def sau_khi_doi_nguoi_dung(truoc, sau):
    if truoc - sau:
        thu_quyen()


def thu_quyen():
    """Cat phien dashboard dang mo (nginx chi kiem quyen luc mo ket noi): khoi dong lai container dashboard. Chi khi dang bat. Loi chi ghi nhat ky."""
    try:
        if dang_bat():
            subprocess.Popen(_lenh_compose(["restart", "wazuh.dashboard"]), cwd=dir_du_lieu(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            thu_het_token_api()
    except (OSError, subprocess.SubprocessError) as e:
        _bo_qua(e, "wazuh.thu_quyen")


def thu_het_token_api():
    """Thu MOI token API Wazuh (cookie wz-token cua trinh duyet song toi 15 phut, mang quyen luc cap): doi quyen/khoa/xoa -> trinh duyet tu xin token moi dung quyen moi. Tra True neu API tra loi 'error: 0'."""
    kich = ('. /run/secrets/wazuh-credentials; A=https://127.0.0.1:55000; '
            'T=$(curl -sk -K <(printf \'user = "wazuh:%s"\\n\' "$WAZUH_MANAGER_API_PASSWORD") -X POST "$A/security/user/authenticate?raw=true"); [ -n "$T" ] || exit 1; '
            'curl -sk -X PUT -H "Authorization: Bearer $T" "$A/security/user/revoke" | grep -q \'"error": 0\'')
    r = _chay(["docker", "exec", MANAGER, "bash", "-c", kich], timeout=60)
    if r.returncode != 0:
        _bo_qua(RuntimeError((r.stderr or r.stdout or "revoke that bai")[-200:]), "wazuh.thu_het_token_api")
    return r.returncode == 0


# ------------------------------------------------------------------------------------------------- syslog + tuong lua
SYSLOG_TOI_DA = 32


def dai_syslog_hop_le(xau):
    """Mot IP hoac dai CIDR cu the (IPv4 tu /8, IPv6 tu /32: 'nua Internet' nhu 0.0.0.0/1 khong duoc). Moi xau la bi cam: gia tri nay di vao luat nft."""
    if not isinstance(xau, str) or len(xau) > 50 or xau.strip() != xau or not all(c in "0123456789abcdefABCDEF.:/" for c in xau):
        return False
    try:
        mang = ipaddress.ip_network(xau, strict=False)
        return mang.prefixlen >= (8 if mang.version == 4 else 32)
    except ValueError:
        return False


def chuan_ds_syslog(xau):
    """O nhap nhieu IP/dai (cach nhau boi phay, cham phay, dau cach hoac xuong dong) -> 'a, b, c' da bo trung, None neu rong/qua SYSLOG_TOI_DA/co bat ky phan nao sai (khong lang le bo phan sai)."""
    ds = list(dict.fromkeys(x for x in re.split(r"[,;\s]+", xau) if x)) if isinstance(xau, str) else []
    return ", ".join(ds) if 0 < len(ds) <= SYSLOG_TOI_DA and all(map(dai_syslog_hop_le, ds)) else None


def resolver_cuc_bo(duong="/etc/resolv.conf"):
    """Cac nameserver trong resolv.conf (container host-network dung chung): DNS cua Wazuh (nguon tin CTI) toi dia chi LOCAL (vd 127.0.0.53 cua systemd-resolved) la ngoai le DUY NHAT cua danh sach cho phep."""
    kq = []
    try:
        with open(duong, encoding="utf-8") as f:
            for dong in f:
                t = dong.split()
                if len(t) >= 2 and t[0] == "nameserver":
                    with contextlib.suppress(ValueError):
                        a = ipaddress.ip_address(t[1].split("%")[0])
                        if str(a) not in kq:
                            kq.append(str(a))
    except OSError:
        pass
    return kq[:4]


def nft_luat(uid_nginx, syslog=False, dai_ip=None, resolvers=None):
    """Bang rieng console_wazuh, nap nguyen tu (xoa-roi-tao). Khong dung luat/bang khac. KHONG ap dung o day.
    Container Wazuh (cgroup cswazuh.slice, host network): DANH SACH CHO PHEP cho dich LOCAL (TCP+UDP, IPv4+IPv6): chi cong Wazuh can (CONG_CONTAINER_CHO_PHEP) + DNS toi resolver cua may; moi cong local khac (SSH, 8443, Console...) bi tu choi.
    Chi luat 'ct state new': goi tra loi cua ket noi nginx->5601, agent->1514... (cong dich la cong tam) van di.
    Luu y: 'socket cgroupv2' can slice cswazuh.slice DA TON TAI luc nap (unit .slice chay truoc)."""
    uid = int(str(uid_nginx)) if str(uid_nginx).isdigit() else None
    if uid is None:
        raise ValueError("uid nginx khong hop le")
    dai_ip = chuan_ds_syslog(dai_ip) if syslog else None
    if syslog and not dai_ip:
        raise ValueError("dai IP syslog khong hop le")
    ds = lambda ps: ", ".join(str(p) for p in ps)      # noqa: E731
    chan_vao = ds(CONG_LOOPBACK + CONG_NOI_BO_KHAC + (CONG_AUTHD,))
    chi_root = ds((9200, 55000) + CONG_NOI_BO_KHAC + (CONG_AUTHD,))      # Indexer, API, transport, cum, authd: root + container; Dashboard (5601) them nginx
    cho_phep = ds(CONG_CONTAINER_CHO_PHEP)
    if syslog:
        syslog_in = ("".join(f"    {'ip6' if ':' in d else 'ip'} saddr {d} meta l4proto {{ udp, tcp }} th dport 514 accept\n" for d in dai_ip.split(", ")) +
                     "    meta l4proto { udp, tcp } th dport 514 drop\n")
    else:
        syslog_in = "    meta l4proto { udp, tcp } th dport 514 drop\n"
    dns = "".join(f'    socket cgroupv2 level 1 "{SLICE}" fib daddr type local {"ip6" if ":" in a else "ip"} daddr {a} meta l4proto {{ udp, tcp }} th dport 53 accept\n'
                  for a in (resolver_cuc_bo() if resolvers is None else resolvers) if ipaddress.ip_address(a))
    return f"""add table inet {BANG_NFT}
delete table inet {BANG_NFT}
table inet {BANG_NFT} {{
  chain input {{
    type filter hook input priority 0; policy accept;
    iifname != "lo" meta l4proto tcp tcp dport {{ {chan_vao} }} drop
    iifname != "lo" meta l4proto udp udp dport {{ {chan_vao} }} drop
    meta l4proto tcp tcp dport {CONG_WAZUH_WEB} accept
{syslog_in}  }}
  chain output {{
    type filter hook output priority 0; policy accept;
    socket cgroupv2 level 1 "{SLICE}" fib daddr type {{ broadcast, multicast }} drop
{dns}    socket cgroupv2 level 1 "{SLICE}" fib daddr type local ct state new meta l4proto tcp th dport != {{ {cho_phep} }} reject with tcp reset
    socket cgroupv2 level 1 "{SLICE}" fib daddr type local ct state new meta l4proto udp th dport != {{ {cho_phep} }} reject
    meta l4proto tcp tcp dport {CONG_DASHBOARD} fib daddr type local meta skuid != {{ 0, {uid} }} socket cgroupv2 level 1 != "{SLICE}" reject with tcp reset
    meta l4proto tcp tcp dport {{ {chi_root} }} fib daddr type local meta skuid != 0 socket cgroupv2 level 1 != "{SLICE}" reject with tcp reset
  }}
}}
"""


def _uid_nginx():
    from consolesystem.core.giamsat import _uid_nginx as u
    return u()


def _file_syslog():
    return os.path.join(DD.THU_MUC_DU_LIEU, "wazuh-syslog.json")


def _file_tu_tat():
    return os.path.join(DD.THU_MUC_DU_LIEU, "wazuh-syslog-tu-tat.json")


def doc_tu_tat():
    """V2-2: ly do Console TU TAT bo nhan syslog (o day...), '' neu khong co."""
    try:
        with open(_file_tu_tat(), encoding="utf-8") as f:
            return str(json.load(f).get("ly_do", ""))[:300]
    except (OSError, ValueError, AttributeError):
        return ""


def ghi_tu_tat(ly_do):
    ghi_nguyen_tu(_file_tu_tat(), json.dumps({"ly_do": ly_do, "luc": int(time.time())}).encode(), 0o644)


def doc_syslog():
    """(bat, 'dai, dai...') da luu; mac dinh TAT. Dai hong/la -> TAT (an toan)."""
    try:
        with open(_file_syslog(), encoding="utf-8") as f:
            d = json.load(f)
        ds = chuan_ds_syslog(d.get("dai_ip")) if d.get("bat") else None
        return (True, ds) if ds else (False, None)
    except (OSError, ValueError, KeyError, AttributeError):
        return False, None


def dat_syslog(bat, dai_ip=None):
    """Bat/tat nhan syslog: 514 udp/tcp tu dai IP + bo nhan (rsyslog + agent cuc bo, chay nen). Nap nft truoc, ghi trang thai sau (nap loi -> khong ghi). Tra (ok, tb).
    Bo nhan chay o nen (tai anh, xin token, cho ket noi): that bai -> TU THU HOI (tat cong 514, tat bo nhan) va ghi loi vao tien do."""
    dai_ip = chuan_ds_syslog(dai_ip) if bat else None
    if bat and not dai_ip:
        return False, "Danh sách IP không hợp lệ: nhập IP hoặc dải CIDR cụ thể, cách nhau bằng dấu phẩy, tối đa %d mục (IPv4 từ /8, IPv6 từ /32; không cho cả mạng hay nửa Internet)." % SYSLOG_TOI_DA
    if bat:
        from consolesystem.core import wazuh_syslog as SL
        if SL.dung_luong_loi():
            return False, "Không bật syslog được: " + SL.dung_luong_loi() + " Dọn ổ đĩa rồi bật lại."
    if dang_bat():
        if os.geteuid() != 0:
            return False, "Cần chạy bằng root."
        if _KHOA_JOB.locked():
            return False, "Đang bật/cập nhật Wazuh hoặc bộ nhận syslog: đợi xong rồi thử lại."
        ok, tb = nap_tuong_lua(bool(bat), dai_ip)
        if not ok:
            return False, "Không nạp được luật tường lửa: " + tb
    ghi_nguyen_tu(_file_syslog(), json.dumps({"bat": bool(bat), "dai_ip": dai_ip if bat else None}).encode(), 0o644)
    with contextlib.suppress(OSError):
        os.remove(_file_tu_tat())          # bat/tat thu cong xoa thong bao "tu tat"; vong kiem dung luong ghi lai sau khi tat thanh cong
    if dang_bat():
        _ghi_tien_do("Syslog: bắt đầu", 0)
        threading.Thread(target=_syslog_nen, args=(bool(bat),), daemon=True).start()
    return True, "Đã %s nhận syslog (cổng 514)%s.%s" % ("bật" if bat else "tắt", " từ " + dai_ip if bat else "", " Bộ nhận (rsyslog + agent) đang chạy ở nền, xem tiến độ bên dưới." if bat and dang_bat() else "")


def _syslog_nen(bat):
    from consolesystem.core import wazuh_syslog as SL
    with _KHOA_JOB:
        try:
            ok, tb = SL.bat_bo_nhan() if bat else SL.tat_bo_nhan()
        except Exception as e:        # noqa: BLE001 - luong nen: ghi loi vao tien do, khong de chet im
            ok, tb = False, "%s: %s" % (type(e).__name__, e)
        if not ok and bat:        # that bai: thu hoi de khong de cong 514 mo ma khong co gi nhan
            try:
                ghi_nguyen_tu(_file_syslog(), json.dumps({"bat": False, "dai_ip": None}).encode(), 0o644)
                SL.tat_bo_nhan()
                ok2, tb2 = nap_tuong_lua(False, None)
                tb += "" if ok2 else " (KHÔNG đóng được cổng 514: %s)" % tb2
            except Exception as e:        # noqa: BLE001
                tb += " (thu hồi cũng lỗi: %s)" % e
        _ghi_tien_do("Syslog: " + ("sẵn sàng" if ok else "LỖI"), 100, xong=True, ok=ok, tb=tb)


def nap_tuong_lua(syslog=None, dai_ip=None):
    """Nap luat (root). Tra (ok, loi). That bai = khong khoi dong container. syslog=None: theo trang thai da luu."""
    if syslog is None:
        syslog, dai_ip = doc_syslog()
    try:
        r = subprocess.run(["nft", "-f", "-"], input=nft_luat(_uid_nginx(), syslog, dai_ip), capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError, KeyError, ValueError) as e:
        return False, str(e)
    return r.returncode == 0, (r.stderr or r.stdout).strip()[-300:]


def go_tuong_lua():
    """Xoa bang console_wazuh. Tra (ok, loi): bang khong con = ok (khong coi 'khong ton tai' la loi)."""
    try:
        r = subprocess.run(["nft", "delete", "table", "inet", BANG_NFT], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    return (r.returncode == 0 or "No such file" in (r.stderr or "")), (r.stderr or "").strip()[-150:]


# ------------------------------------------------------------------------------------------------- docker
def docker_json():
    """Docker KHONG duoc dung tuong lua/mang cua may (Console tu quan bang nft): ghi TRUOC khi cai Docker (apt khoi dong dockerd ngay sau cai)."""
    return json.dumps({"iptables": False, "ip6tables": False, "ip-forward": False, "ip-masq": False, "bridge": "none", "log-driver": "json-file",
                       "log-opts": {"max-size": "50m", "max-file": "5"}, "live-restore": True}, indent=2) + "\n"


def hop_nhat_daemon(cu_text):
    """W8: daemon.json co san -> GIU moi khoa cua may (data-root, mirror...), chi dat/ghi de cac khoa tuong lua/mang cua Console. Tra (json moi, khoa cu bi doi). Hong/khong phai object -> ValueError."""
    moi = json.loads(docker_json())
    cu = json.loads(cu_text) if cu_text.strip() else {}
    if not isinstance(cu, dict):
        raise ValueError("daemon.json không phải đối tượng JSON")
    doi = sorted(k for k in ("iptables", "ip6tables", "ip-forward", "ip-masq", "bridge", "live-restore") if k in cu and cu[k] != moi[k])
    hop = dict(cu)
    for k in ("iptables", "ip6tables", "ip-forward", "ip-masq", "bridge", "live-restore"):
        hop[k] = moi[k]
    for k in ("log-driver", "log-opts"):
        hop.setdefault(k, moi[k])
    return json.dumps(hop, indent=2) + "\n", doi


def docker_khong_dung_tuong_lua(dir_net="/sys/class/net", iptables_save=None):
    """W8: bang chung Docker DANG CHAY khong dung tuong lua (docker info khong liet ke iptables): khong co cau docker0 va khong co chuoi DOCKER trong iptables/nft. Tra (ok, ly do)."""
    if os.path.exists(os.path.join(dir_net, "docker0")):
        return False, "Máy có cầu mạng docker0: Docker đang chạy với iptables bật."
    if iptables_save:
        ra = iptables_save()
    else:
        ra = ""
        for lenh in (["iptables-save"], ["nft", "list", "ruleset"]):      # khong doc duoc bang luat = khong chung minh duoc: DUNG (fail-closed)
            try:
                r = _chay(lenh, timeout=30)
            except (OSError, subprocess.SubprocessError) as e:
                return False, "Không chạy được %s: %s" % (lenh[0], e)
            if r.returncode != 0:
                return False, "%s lỗi (mã %s): không kiểm được tường lửa." % (lenh[0], r.returncode)
            ra += r.stdout or ""
    if re.search(r"^\s*(:DOCKER\b|chain DOCKER\b)", ra, re.M):
        return False, "Tường lửa đang có chuỗi DOCKER: Docker đang chạy với iptables bật."
    return True, ""


# V2-1: moi container bo het quyen (cap_drop ALL, khong co NET_RAW: socket AF_PACKET qua duoc luat nft theo cgroup) roi chi them cai can; no-new-privileges. Do bang thu khoi dong that.
CAP_CON = {"manager": ("CHOWN", "DAC_OVERRIDE", "FOWNER", "SETUID", "SETGID", "KILL", "SYS_CHROOT"),
           "indexer": ("CHOWN", "DAC_OVERRIDE", "FOWNER", "SETUID", "SETGID"),
           "dashboard": ("CHOWN", "DAC_OVERRIDE", "FOWNER", "SETUID", "SETGID"),
           "agent": ("CHOWN", "DAC_OVERRIDE", "DAC_READ_SEARCH", "FOWNER", "SETUID", "SETGID", "KILL", "SYS_CHROOT"),
           "rsyslog": ("NET_BIND_SERVICE", "SETUID", "SETGID", "CHOWN", "DAC_OVERRIDE", "FOWNER")}


def _han_che(ten):
    return f"""    cap_drop: [ALL]
    cap_add: [{", ".join(CAP_CON[ten])}]
    security_opt: ["no-new-privileges:true"]"""


def _sha_conf(ten):
    """Doi noi dung tep cau hinh bind-mount (rsyslog.conf/ossec.conf) -> bien moi truong doi -> compose TAO LAI container (up -d khong tu doc lai tep doi). Khong co no thi cap nhat Console khong ap ma cau hinh moi."""
    from consolesystem.core import wazuh_syslog as SL
    return hashlib.sha256(getattr(SL, ten)().encode()).hexdigest()[:16]


def compose(phien_ban, heap="1g", digest=None):
    """docker-compose.yml (host network) THEO wazuh-docker v5.0.0 single-node: moi duong dan container giu nguyen, volume dat ten tro vao thu muc duoi data/wazuh va wazuh-du-lieu.
    Ten may wazuh.indexer/manager/dashboard -> 127.0.0.1 (extra_hosts) de chung chi chinh thuc dung nguyen. KHONG co 'ports:' (host network). Mat khau chi qua secrets (tep 600)."""
    if not _VER.fullmatch(phien_ban) or not _HEAP.fullmatch(heap):
        raise ValueError("phien ban hoac heap khong hop le")
    digest = digest or PIN_ANH.get(phien_ban)
    d = lambda ten: f"@{digest[ten]}" if digest and ten in digest else ""      # noqa: E731
    chung = f"""    network_mode: host
    cgroup_parent: {SLICE}
    restart: "no"          # KHONG tu chay khi Docker/may khoi dong: Console moi (khoi_dong) nap nft TRUOC roi moi 'up -d'. Lui ve Console cu (khong biet Wazuh) -> khoi dong lai may thi Wazuh KHONG chay, khong co cong 55000 tran ra LAN
    extra_hosts: ["wazuh.indexer:127.0.0.1", "wazuh.manager:127.0.0.1", "wazuh.dashboard:127.0.0.1"]
    logging: {{driver: json-file, options: {{max-size: "50m", max-file: "5"}}}}"""
    cc = "${CS_WAZUH_CC}"                 # = <bi mat>/certs (docker compose doc tu .env do Console ghi)
    return f"""# Console System - Wazuh {phien_ban}. Tao tu dong boi core/wazuh.py, KHONG sua tay.
services:
  wazuh.manager:
    image: wazuh/wazuh-manager:{phien_ban}{d("manager")}
{chung}
{_han_che("manager")}
    depends_on: {{wazuh.indexer: {{condition: service_healthy}}}}
    healthcheck: {{test: ["CMD", "/var/wazuh-manager/bin/wazuh-manager-control", "status"], interval: 15s, timeout: 5s, retries: 5, start_period: 60s}}
    ulimits: {{memlock: {{soft: -1, hard: -1}}, nofile: {{soft: 655360, hard: 655360}}}}
    secrets: [{{source: manager_credentials, target: wazuh-credentials}}]
    environment:
      - WAZUH_INDEXER_HOSTS=wazuh.indexer:9200
      - WAZUH_NODE_NAME=manager
      - WAZUH_CLUSTER_NODES=wazuh.manager
      - WAZUH_CLUSTER_BIND_ADDR=127.0.0.1
    volumes:
      - wazuh_api_configuration:/var/wazuh-manager/api/configuration
      - wazuh_etc:/etc/wazuh-manager
      - wazuh_logs:/var/wazuh-manager/logs
      - wazuh_queue:/var/wazuh-manager/queue
      - wazuh_var_multigroups:/var/wazuh-manager/var/multigroups
      - wazuh_data:/var/wazuh-manager/data
      - {cc}/root-ca.pem:/etc/wazuh-manager/ca/root-ca.pem
      - {cc}/root-ca.pem:/etc/wazuh-manager/certs/root-ca.pem
      - {cc}/root-ca.pem:/etc/wazuh-manager/certs/indexer-ca.pem
      - {cc}/wazuh.manager-remoted.pem:/etc/wazuh-manager/certs/remoted.pem
      - {cc}/wazuh.manager-remoted-key.pem:/etc/wazuh-manager/certs/remoted-key.pem
      - {cc}/wazuh.manager-apid.pem:/etc/wazuh-manager/certs/apid.pem
      - {cc}/wazuh.manager-apid-key.pem:/etc/wazuh-manager/certs/apid-key.pem
  wazuh.indexer:
    image: wazuh/wazuh-indexer:{phien_ban}{d("indexer")}
{chung}
{_han_che("indexer")}
    secrets: [{{source: indexer_credentials, target: wazuh-credentials}}]
    environment:
      - "OPENSEARCH_JAVA_OPTS=-Xms{heap} -Xmx{heap}"
      - bootstrap.memory_lock=true
      - network.host=127.0.0.1
      - node.name=wazuh.indexer
      - cluster.initial_cluster_manager_nodes=wazuh.indexer
      - discovery.seed_hosts=wazuh.indexer
      - node.max_local_storage_nodes=1
      - plugins.security.allow_default_init_securityindex=true
      - NODES_DN=CN=wazuh.indexer,OU=Wazuh,O=Wazuh,L=California,C=US
    ulimits: {{memlock: {{soft: -1, hard: -1}}, nofile: {{soft: 65536, hard: 65536}}}}
    healthcheck: {{test: ["CMD-SHELL", "curl -fks https://localhost:9200/_plugins/_security/health | grep -q '\\"status\\":\\"UP\\"'"], interval: 30s, timeout: 10s, retries: 5, start_period: 60s}}
    volumes:
      - wazuh-indexer-data:/var/lib/wazuh-indexer
      - {cc}/root-ca.pem:/usr/share/wazuh-indexer/config/certs/root-ca.pem
      - {cc}/wazuh.indexer-key.pem:/usr/share/wazuh-indexer/config/certs/indexer-key.pem
      - {cc}/wazuh.indexer.pem:/usr/share/wazuh-indexer/config/certs/indexer.pem
      - {cc}/admin.pem:/usr/share/wazuh-indexer/config/certs/admin.pem
      - {cc}/admin-key.pem:/usr/share/wazuh-indexer/config/certs/admin-key.pem
  wazuh.dashboard:
    image: wazuh/wazuh-dashboard:{phien_ban}{d("dashboard")}
{chung}
{_han_che("dashboard")}
    depends_on: {{wazuh.indexer: {{condition: service_healthy}}, wazuh.manager: {{condition: service_healthy}}}}
    healthcheck: {{test: ["CMD-SHELL", "curl -s -o /dev/null -w '%{{http_code}}' http://127.0.0.1:{CONG_DASHBOARD}/api/status | grep -qE '^(200|30[0-9]|401)$'"], interval: 30s, timeout: 10s, retries: 3, start_period: 30s}}      # 401 = dang song, chi chua dang nhap (proxy auth)
    secrets: [{{source: dashboard_credentials, target: wazuh-credentials}}]
    environment:
      - SERVER_HOST=127.0.0.1
      - SERVER_PORT={CONG_DASHBOARD}
      - SERVER_SSL_ENABLED=false
      - OPENSEARCH_HOSTS=https://wazuh.indexer:9200
      - WAZUH_API_URL=https://wazuh.manager
      - OPENSEARCH_SSL_CERTIFICATE_AUTHORITIES=/usr/share/wazuh-dashboard/config/certs/indexer-ca.pem
      - WAZUH_API_CA=/usr/share/wazuh-dashboard/config/certs/manager-ca.pem
      - OPENSEARCH_REQUEST_HEADERS_ALLOWLIST=["securitytenant","Authorization","x-proxy-user","x-proxy-roles","x-forwarded-for"]
    volumes:
      - {cc}/wazuh.dashboard.pem:/usr/share/wazuh-dashboard/config/certs/dashboard.pem
      - {cc}/wazuh.dashboard-key.pem:/usr/share/wazuh-dashboard/config/certs/dashboard-key.pem
      - {cc}/root-ca.pem:/usr/share/wazuh-dashboard/config/certs/indexer-ca.pem
      - {cc}/root-ca.pem:/usr/share/wazuh-dashboard/config/certs/manager-ca.pem
      - wazuh-dashboard-config:/usr/share/wazuh-dashboard/config
      - wazuh-dashboard-custom:/usr/share/wazuh-dashboard/plugins/wazuh/public/assets/custom
  # --- syslog switch (profile "syslog": chi chay khi bam "Bat syslog"). Wazuh 5.0 manager KHONG nhan syslog truc tiep: rsyslog ghi tep, agent cuc bo doc tep gui ve manager.
  syslog.rsyslog:
    image: {RSYSLOG_ANH}{d("rsyslog")}
    profiles: ["syslog"]
{chung}
{_han_che("rsyslog")}
    read_only: true
    tmpfs: ["/var/spool/rsyslog", "/run", "/tmp"]
    mem_limit: 256m
    pids_limit: 256
    environment:
      - CS_CONF_SHA={_sha_conf("rsyslog_conf")}
    volumes:
      - ${{CS_WAZUH_DIR}}/syslog/rsyslog.conf:/etc/rsyslog.conf:ro
      - ${{CS_WAZUH_LON}}/syslog:/var/syslog-in
  syslog.agent:
    image: wazuh/wazuh-agent:{phien_ban}{d("agent")}
    profiles: ["syslog"]
{chung}
{_han_che("agent")}
    read_only: true
    # KHONG che /var/ossec/data_tmp bang tmpfs: anh agent lay internal_options.conf + ossec.conf mac dinh tu do (che di -> execd.debug thieu, agent thoat sau 2 giay)
    tmpfs: ["/tmp:size=32m", "/run:size=8m", "/var/ossec/logs:size=64m", "/var/ossec/tmp:size=32m", "/var/ossec/backup:size=16m", "/var/ossec/var:size=32m"]
    entrypoint: ["/bin/bash", "-c", "mkdir -p /var/ossec/var/run /var/ossec/var/upgrade /var/ossec/var/incoming /var/ossec/var/wodles /var/ossec/var/audit && chmod 750 /var/ossec/var && chmod 770 /var/ossec/var/run /var/ossec/var/incoming /var/ossec/var/wodles && chgrp -R wazuh /var/ossec/var && exec /usr/local/bin/tini -- /entrypoint.sh"]      # tmpfs che var/ cua anh: dung lai thu muc con
    depends_on: [syslog.rsyslog]
    mem_limit: 512m
    pids_limit: 512
    env_file: [{{path: "${{CS_WAZUH_BM}}/syslog-agent.env", required: false}}]
    environment:
      - WAZUH_AGENT_NAME={TEN_AGENT_SYSLOG}
      - CS_CONF_SHA={_sha_conf("ossec_conf")}
    volumes:
      - wazuh-syslog-agent-etc:/var/ossec/etc
      - wazuh-syslog-agent-queue:/var/ossec/queue
      - ${{CS_WAZUH_DIR}}/syslog/ossec.conf:/wazuh-config-mount/etc/ossec.conf:ro
      - ${{CS_WAZUH_LON}}/syslog:/var/syslog-in:ro
secrets:
  indexer_credentials: {{file: "${{CS_WAZUH_BM}}/credentials/indexer.env"}}
  manager_credentials: {{file: "${{CS_WAZUH_BM}}/credentials/manager.env"}}
  dashboard_credentials: {{file: "${{CS_WAZUH_BM}}/credentials/dashboard.env"}}
volumes:
{chr(10).join(_vol(t, p) for t, p in VOLUME.items())}
"""


# ten volume -> (goc: 'nho' duoi data/wazuh | 'lon' duoi wazuh-du-lieu, thu muc con)
VOLUME = {"wazuh_api_configuration": ("nho", "api-configuration"), "wazuh_etc": ("nho", "etc"), "wazuh_logs": ("lon", "logs"), "wazuh_queue": ("lon", "queue"),
          "wazuh_var_multigroups": ("nho", "var-multigroups"), "wazuh_data": ("nho", "data"), "wazuh-indexer-data": ("lon", "indexer"),
          "wazuh-dashboard-config": ("nho", "dashboard-config"), "wazuh-dashboard-custom": ("nho", "dashboard-custom"),
          "wazuh-syslog-agent-etc": ("nho", "syslog-agent-etc"), "wazuh-syslog-agent-queue": ("nho", "syslog-agent-queue")}


def _vol(ten, nguon):
    g, con = nguon
    return f"  {ten}: {{driver: local, driver_opts: {{type: none, o: bind, device: \"${{CS_WAZUH_{'NHO' if g == 'nho' else 'LON'}}}/{con}\"}}}}"


def env_compose():
    """.env cho docker compose: CHI duong dan (khong bi mat)."""
    return "CS_WAZUH_NHO=%s\nCS_WAZUH_LON=%s\nCS_WAZUH_BM=%s\nCS_WAZUH_CC=%s\nCS_WAZUH_DIR=%s\n" % (dir_du_lieu() + "/volumes", dir_du_lieu_lon(), dir_bi_mat(), dir_bi_mat() + "/certs", dir_du_lieu())


def ghim_digest(ver):
    """digest (sha256:...) cua 3 anh vua keo (docker image inspect). Thieu 1 cai -> {} (khong ghim nua chung, compose giu tag).
    Them 'agent' + 'rsyslog' (cho syslog) NEU da co tren may; thieu thi bo qua (giu tag). Ban da duyet (PIN_ANH): tra thang ban ghim (khong tin ket qua keo theo the)."""
    if ver in PIN_ANH:
        return dict(PIN_ANH[ver])
    kq = {}
    for ten, anh, bat_buoc in (("manager", "wazuh/wazuh-manager:" + ver, True), ("indexer", "wazuh/wazuh-indexer:" + ver, True), ("dashboard", "wazuh/wazuh-dashboard:" + ver, True),
                               ("agent", "wazuh/wazuh-agent:" + ver, False), ("rsyslog", RSYSLOG_ANH, False)):
        r = _chay(["docker", "image", "inspect", "--format", "{{index .RepoDigests 0}}", anh], timeout=60)
        m = re.search(r"@(sha256:[0-9a-f]{64})\s*$", r.stdout or "") if r.returncode == 0 else None
        if m:
            kq[ten] = m.group(1)
        elif bat_buoc:
            return {}
    return kq


def heap_dang_dung(compose_txt):
    m = re.search(r"-Xms([1-9][0-9]{0,2}[mg])\b", compose_txt or "")
    return m.group(1) if m else None


def ghi_compose(ver, heap=None, digest=None):
    """Ghi docker-compose.yml: heap giu nguyen neu da co (khong doi am tham khi cap nhat), digest ghim neu co."""
    f = os.path.join(dir_du_lieu(), "docker-compose.yml")
    if heap is None:
        try:
            with open(f, encoding="utf-8") as fh:
                heap = heap_dang_dung(fh.read())
        except OSError:
            heap = None
    ghi_nguyen_tu(f, compose(ver, heap or heap_cho(_meminfo()), digest).encode(), 0o644)


def _lenh_compose(args, syslog=False):
    """Debian: goi docker-compose (v2, lenh doc lap) hoac plugin 'docker compose'. Kiem luc chay.
    'down' LUON kem profile syslog (dung ca bo nhan syslog neu dang chay); 'up'/'pull' chi kem khi syslog=True."""
    base = ["docker", "compose"] if not shutil.which("docker-compose") else ["docker-compose"]
    pf = ["--profile", "syslog"] if (syslog or list(args)[:1] == ["down"]) else []
    return base + ["-p", "console-wazuh", "-f", os.path.join(dir_du_lieu(), "docker-compose.yml"), "--env-file", os.path.join(dir_du_lieu(), ".env")] + pf + list(args)


# ------------------------------------------------------------------------------------------------- dang nhap mot lan (proxy auth)
IDX = "console-wazuh-wazuh.indexer-1"
DASH = "console-wazuh-wazuh.dashboard-1"
MANAGER = "console-wazuh-wazuh.manager-1"
_DIR_SEC = "/usr/share/wazuh-indexer/config/wazuh-indexer-security/"
_DASH_YML = "/usr/share/wazuh-dashboard/config/opensearch_dashboards.yml"
_DANH_DAU = "# --- Console System: dang nhap mot lan"
DASH_KHOI = _DANH_DAU + """ (tu dong ghi, dung sua tay)
opensearch_security.auth.type: "proxy"
opensearch_security.proxycache.user_header: "x-proxy-user"
opensearch_security.proxycache.roles_header: "x-proxy-roles"
"""      # KHONG co server.basePath: Wazuh o goc (/) cua nguon rieng. Ban wazuh-1/2 co basePath: ap_dang_nhap_mot_lan xoa khoi cu roi ghi lai
VAI_DOC = """
cs_wazuh_read:
  reserved: false
  description: "Console System: Wazuh chi xem"
  cluster_permissions:
  - "cluster_composite_ops_ro"
  index_permissions:
  - index_patterns: ["*"]
    allowed_actions: ["read", "indices:admin/mappings/get", "indices:admin/resolve/index", "indices:admin/aliases/get", "indices:admin/get", "indices:monitor/settings/get"]
  - index_patterns: [".kibana*", ".opensearch_dashboards*"]
    allowed_actions: ["read", "indices:admin/mappings/get", "indices:admin/get", "indices:monitor/settings/get"]      # chi DOC doi tuong da luu: khong ghi chi muc chung .kibana
"""


def sua_bao_mat(cfg, roles_mapping, roles):
    """Tu tep mac dinh cua anh -> ban cho dang nhap mot lan: xff chi tin 127.0.0.1 (nginx -> dashboard -> indexer deu loopback), mien proxy bat (basic van con cho tai khoan he thong),
    cs_wazuh_admin -> all_access, cs_wazuh_read -> vai chi doc. Tra (config, rolesmapping, roles). Tep mac dinh doi dang (anh moi) -> ValueError: KHONG am tham bo qua."""
    c = re.sub(r"(xff:\s*\n\s*enabled:) false(\s*\n\s*internalProxies:) '[^']*'", r"\1 true\2 '127\\.0\\.0\\.1'", cfg)
    c = re.sub(r"(proxy_auth_domain:.*?http_enabled:) false", r"\1 true", c, count=1, flags=re.S)
    m = roles_mapping.replace('  backend_roles:\n  - "admin"', '  backend_roles:\n  - "admin"\n  - "cs_wazuh_admin"', 1)
    if c == cfg or m == roles_mapping or not re.search(r"proxy_auth_domain:.*?http_enabled: true", c, re.S) or not re.search(r"xff:\s*\n\s*enabled: true", c):
        raise ValueError("Tệp bảo mật mặc định của ảnh Wazuh đổi dạng: không áp được đăng nhập một lần.")
    m += '\ncs_wazuh_read:\n  reserved: false\n  backend_roles:\n  - "cs_wazuh_read"\n  description: "Console System: Wazuh chi xem"\n'
    # KHONG anh xa kibana_read_only: vai do bat readonly_mode cua plugin bao mat Dashboard -> app wz-home thanh 'Application Not Found'. Chi doc do cs_wazuh_read (Indexer) + vai readonly (API Wazuh) bao dam.
    return c, m, roles.rstrip("\n") + "\n" + VAI_DOC


def _exec(ctn, cmd, inp=None, timeout=300):
    return _chay(["docker", "exec", "-i", ctn, "sh", "-c", cmd], input=inp, timeout=timeout)


def ap_dang_nhap_mot_lan():
    """Idempotent (luon bat dau tu tep cua anh): nap config/rolesmapping/roles vao chi muc bao mat cua Indexer bang securityadmin cua anh, them khoi cau hinh vao yml Dashboard, khoi dong lai Dashboard. Tra (ok, loi)."""
    goc = {}
    for ten in ("config", "roles_mapping", "roles"):
        r = _exec(IDX, "cat " + _DIR_SEC + ten + ".yml")
        if r.returncode != 0 or not r.stdout:
            return False, "Không đọc được %s.yml của Indexer: %s" % (ten, (r.stderr or "")[-200:])
        goc[ten] = r.stdout
    try:
        moi = sua_bao_mat(goc["config"], goc["roles_mapping"], goc["roles"])
    except ValueError as e:
        return False, str(e)
    for (ten, loai), noi_dung in zip((("config", "config"), ("roles_mapping", "rolesmapping"), ("roles", "roles")), moi):
        r = _exec(IDX, "cat > /tmp/cs-%s.yml" % ten, noi_dung)
        if r.returncode == 0:
            r = _exec(IDX, "for i in 1 2 3 4 5 6; do FILE=/tmp/cs-%s.yml TYPE=%s /securityadmin.sh >/tmp/cs-log 2>&1 && rc=0 && break; rc=1; grep -q ' 429 ' /tmp/cs-log || break; sleep 20; done; "
                                "cat /tmp/cs-log; rm -f /tmp/cs-%s.yml /tmp/cs-log; exit $rc" % (ten, loai, ten))
        if r.returncode != 0:
            return False, "securityadmin (%s) lỗi: %s" % (loai, (r.stdout + r.stderr)[-250:])
    r = _exec(DASH, "sed -i '/^%s/,$d' %s && cat >> %s" % (_DANH_DAU, _DASH_YML, _DASH_YML), DASH_KHOI)          # luon thay khoi cu (co the con basePath cua ban truoc) bang khoi hien tai
    if r.returncode != 0:
        return False, "Không ghi được cấu hình Dashboard: " + (r.stderr or "")[-200:]
    r = _chay(["docker", "restart", DASH], timeout=120)
    return r.returncode == 0, (r.stderr or "")[-200:]


# Quy tac API Wazuh (run_as): nguoi dung Console -> vai Wazuh THEO backend role x-proxy-roles. Chay TRONG container manager (mat khau doc tu secret cua container, khong qua Console/tien trinh).
VAI_API = (("cs_wazuh_admin", 1), ("cs_wazuh_read", 2))      # 1 = administrator, 2 = readonly (vai co san cua Wazuh API)
SCRIPT_API = r'''set -u
. /run/secrets/wazuh-credentials
A=https://127.0.0.1:55000
T=""
for i in $(seq 1 40); do   # API 55000 len sau healthcheck cua manager vai chuc giay
  T=$(curl -sk -K <(printf 'user = "wazuh:%s"\n' "$WAZUH_MANAGER_API_PASSWORD") -X POST "$A/security/user/authenticate?raw=true")
  case "$T" in eyJ*) break;; esac
  T=""; sleep 3
done
[ -n "$T" ] || { echo "khong lay duoc token API (API chua tra loi sau 2 phut)" >&2; exit 1; }
api() { curl -sk -X "$1" -H "Authorization: Bearer $T" -H "Content-Type: application/json" ${3:+-d "$3"} "$A$2"; }
while [ $# -gt 0 ]; do
  ten=$1; vai=$2; shift 2
  id=$(api GET "/security/rules?search=${ten}&select=id,name" | grep -o "{[^{}]*\"name\": \"${ten}\"[^{}]*}" | head -1 | grep -o "\"id\": [0-9]*" | grep -o "[0-9]*")
  if [ -z "$id" ]; then
    id=$(api POST /security/rules "{\"name\":\"${ten}\",\"rule\":{\"FIND\":{\"backend_roles\":\"${ten}\"}}}" | grep -o "\"id\": [0-9]*" | head -1 | grep -o "[0-9]*")
  fi
  [ -n "$id" ] || { echo "khong tao duoc luat ${ten}" >&2; exit 1; }
  r=$(api POST "/security/roles/${vai}/rules?rule_ids=${id}")
  case "$r" in *'"error": 0'*|*'already'*|*'1011'*|*'4011'*) ;; *) echo "khong gan luat ${ten}: ${r}" >&2; exit 1;; esac
done
'''


def api_yaml_loopback(txt):
    """C: api.yaml cua Manager: dat `host: ['127.0.0.1']` (mac dinh 0.0.0.0/::). Idempotent. Tra (noi dung moi, da_doi)."""
    dong = "host: ['127.0.0.1']"
    moi, n = re.subn(r"(?m)^host:.*$", dong, txt or "")
    if n == 0:
        moi = (txt or "") + ("" if not txt or txt.endswith("\n") else "\n") + dong + "\n"
    return moi, moi != (txt or "")


def ap_api_loopback():
    """C: API Manager (55000) chi nghe 127.0.0.1 (them lop ben canh nft: nft bi xoa thi API khong lo ra LAN). Doi cau hinh -> khoi dong lai manager. Tra (ok, loi)."""
    f = os.path.join(dir_du_lieu(), "volumes", "api-configuration", "api.yaml")
    try:          # thu muc nay container ghi duoc: khong theo lien ket (doc/chown theo lien ket = doc tep host, doi chu tep host)
        fd = os.open(f, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)      # NONBLOCK: tep FIFO do container dat khong lam treo Console
        with os.fdopen(fd, encoding="utf-8") as fh:
            if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
                return False, "%s không phải tệp thường." % f
            cu = fh.read()
    except FileNotFoundError:
        cu = ""
    except OSError as e:
        return False, "Không đọc được %s (liên kết tượng trưng?): %s" % (f, e)
    moi, doi = api_yaml_loopback(cu)
    if not doi:
        return True, ""
    ghi_nguyen_tu(f, moi.encode(), 0o660)          # thay the nguyen tu (khong ghi xuyen lien ket)
    os.lchown(f, 0, ID_CONTAINER)
    r = _chay(["docker", "restart", MANAGER], timeout=300)
    return r.returncode == 0, (r.stderr or r.stdout)[-200:]


def ap_luat_api():
    """Idempotent. Tra (ok, loi)."""
    ts = [x for kv in VAI_API for x in (kv[0], str(kv[1]))]
    r = _chay(["docker", "exec", "-i", MANAGER, "bash", "-s", "--"] + ts, input=SCRIPT_API, timeout=180)
    return r.returncode == 0, (r.stderr or r.stdout)[-300:]


# ------------------------------------------------------------------------------------------------- nginx: NGUON RIENG cua Wazuh
# W1 (anh chon B): Wazuh Dashboard KHONG con cung nguon voi Console. Chay o server nginx HTTPS rieng (cong CONG_WAZUH_WEB), dung chung chung chi Console;
# script cua Wazuh (CSP rieng, co 'unsafe-eval') khong goi duoc API Console: khac nguon + CSP connect-src/form-action 'self' + luat Origin cua nginx + CSRF/Sec-Fetch cua Console.
_HOST = re.compile(r"(?=.{4,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,62}[a-z0-9]")


def ten_mien_hop_le(x):
    return isinstance(x, str) and bool(_HOST.fullmatch(x))


def kiem_ten_phu(ten_phu, ten_console):
    """Ten phu (vd wazuh.example.com) + dia chi Console qua Cloudflare (vd console.example.com). Tra (ok, loi). Phai CUNG mien goc (cookie SameSite=Lax trong khung): cha cua ten phu la duoi cua ten Console."""
    if not ten_mien_hop_le(ten_phu) or not ten_mien_hop_le(ten_console):
        return False, "Tên miền không hợp lệ (chỉ chữ thường, số, gạch ngang, dấu chấm; ví dụ wazuh.example.com)."
    if ten_phu == ten_console:
        return False, "Tên phụ của Wazuh phải KHÁC địa chỉ Console."
    cha = ten_phu.split(".", 1)[1]
    if cha.count(".") < 1 or not (ten_console == cha or ten_console.endswith("." + cha)):
        return False, "Tên phụ và địa chỉ Console phải cùng miền gốc (ví dụ console.example.com và wazuh.example.com), nếu không trình duyệt không gửi cookie trong khung."
    return True, ""


def _file_ten_phu():
    return os.path.join(DD.THU_MUC_DU_LIEU, "wazuh-ten-phu.json")


def doc_ten_phu():
    """(ten_phu, ten_console) da luu hoac (None, None). Hong/khong hop le -> (None, None) (an toan: khong co ten phu)."""
    try:
        with open(_file_ten_phu(), encoding="utf-8") as f:
            d = json.load(f)
        return (d["ten_phu"], d["ten_console"]) if kiem_ten_phu(d["ten_phu"], d["ten_console"])[0] else (None, None)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None, None


def ten_phu_cua_host(host_header):
    """Header Host cua request toi nguon Wazuh: khop CHINH XAC ten phu da luu (khong phan biet hoa/thuong, cong tuy chon 443/CONG_WAZUH_WEB) -> tra ten phu; khong thi None.
    Ten khac cung mien goc (ke chiem ten phu anh em) khong bao gio khop."""
    tp, _ = doc_ten_phu()
    m = re.fullmatch(r"([a-z0-9.-]{1,253})(?::(\d{1,5}))?", (host_header or "").lower())
    return tp if tp and m and m.group(1) == tp and m.group(2) in (None, "443", str(CONG_WAZUH_WEB)) else None


def dat_ten_phu(ten_phu, ten_console):
    """Luu (hoac xoa neu rong) ten phu, ghi lai nginx neu Wazuh dang bat. Tra (ok, tb)."""
    if not ten_phu and not ten_console:
        with contextlib.suppress(FileNotFoundError):
            os.remove(_file_ten_phu())
        ok, tb = _ghi_nginx() if dang_bat() else (True, "")
        return ok, "Đã bỏ tên phụ." if ok else tb
    ok, tb = kiem_ten_phu(ten_phu, ten_console)
    if not ok:
        return False, tb
    cu = doc_ten_phu()
    ghi_nguyen_tu(_file_ten_phu(), json.dumps({"ten_phu": ten_phu, "ten_console": ten_console}).encode(), 0o644)
    if dang_bat():
        ok, tb = _ghi_nginx()
        if not ok:
            if cu[0]:
                ghi_nguyen_tu(_file_ten_phu(), json.dumps({"ten_phu": cu[0], "ten_console": cu[1]}).encode(), 0o644)
            else:
                with contextlib.suppress(FileNotFoundError):
                    os.remove(_file_ten_phu())
            return False, tb
    return True, "Đã lưu tên phụ %s (Console: %s)." % (ten_phu, ten_console)


def ssl_cua_console(duong=None):
    """Cac dong ssl_* cua server HTTPS Console (core/web_tls.py ghi): Wazuh dung CHUNG chung chi. Khong co (HTTPS Console chua bat) -> FileNotFoundError."""
    from consolesystem.core import web_tls
    with open(duong or web_tls.FILE_NGINX, encoding="utf-8") as f:
        ds = [d.strip() for d in f if d.strip().startswith("ssl_")]
    if not any(d.startswith("ssl_certificate ") or d.startswith("ssl_certificate\t") or re.match(r"ssl_certificate\s", d) for d in ds):
        raise FileNotFoundError("không có ssl_certificate")
    return ds


def nginx_conf(ssl_dong, ten_phu=None, ten_console=None):
    """TOAN BO file http-level (map + server) cho nguon rieng cua Wazuh. Console TRUYEN nguoi dung sang Wazuh: nginx LUON ghi de x-proxy-user/x-proxy-roles; cookie Console khong toi Wazuh (danh sach cho phep).
    Co ten phu (Cloudflare): them 1 doi tuong 'doi ma' /_cs/chuyen (cookie rieng nguon Wazuh) + frame-ancestors dung dia chi Console."""
    for d in ssl_dong:
        if not re.fullmatch(r"ssl_[a-z_]+\s+[^;{}\s]+(\s+[^;{}\s]+)*;", d):
            raise ValueError("dong ssl khong hop le")
    if ten_phu and not kiem_ten_phu(ten_phu, ten_console)[0]:
        raise ValueError("ten phu khong hop le")
    cam = "Tài khoản này chưa được cấp quyền “Wazuh”, hoặc chưa bật xác thực hai lớp (mở /tai-khoan/cai-mfa trong Console)."
    loi = "Wazuh chưa sẵn sàng. Tải lại sau ít phút; nếu vẫn lỗi hãy báo quản trị viên."
    ma_sai = "Mã chuyển phiên hết hạn hoặc đã dùng. Quay lại Console và mở lại tab Wazuh."
    dn = ('<!doctype html><meta charset=utf-8><title>Wazuh</title><body style="font-family:sans-serif;margin:2em">'
          'Phiên Console đã hết hạn hoặc chưa đăng nhập. Hãy tải lại trang Console (F5) để đăng nhập, rồi mở lại mục Wazuh.</body>')
    ten = phu = ""
    if ten_phu:
        h = ten_phu.replace(".", "\\.")
        ten = f'    "~*^{h}(:[0-9]+)?$" "https://{ten_console}";\n'
        phu = f'    "~*^{h}(:[0-9]+)?$" 1;\n'
    ssl = "".join("    %s\n" % d for d in ssl_dong)
    chuyen = f"""
    # Doi MA chuyen phien (<= 60 giay, 1 lan, do Console cap cho nguoi da dang nhap) lay cookie RIENG cua nguon Wazuh (HttpOnly, Secure, SameSite=Lax; song theo phien Console (nhan roi/dang xuat); Console dang xuat/thu quyen -> vo hieu ngay)
    location = /_cs_wz_doi {{
        internal;
        proxy_pass              http://127.0.0.1:5000/_auth-wazuh-doi;
        proxy_pass_request_body off;
        proxy_set_header        Content-Length "";
        proxy_set_header        Cookie "";
        proxy_set_header        X-CS-Wz-Uri $request_uri;
        proxy_set_header        X-CS-Wz-Host $http_host;          # (auth_request: $arg_ma cua subrequest la rong; $request_uri la cua yeu cau goc)
        proxy_set_header        X-Forwarded-Proto $scheme;
        proxy_set_header        X-ConsolePi-Local "";
    }}
    location = /_cs/chuyen {{
        # Chong 'dang nhap ho' (login CSRF): ma cua NGUOI KHAC khong the dua vao trinh duyet nan nhan bang lien ket/dieu huong - chi nhan khi do KHUNG IFRAME cua trang Console (cung mien goc) goi.
        if ($cs_wz_la_phu = 0) {{ return 403; }}          # chi dung TEN PHU da nhap (ten anh em cung mien/IP LAN: khong nhan ma)
        if ($http_sec_fetch_dest != "iframe") {{ return 403; }}
        if ($http_sec_fetch_site != "same-site") {{ return 403; }}
        auth_request /_cs_wz_doi;
        auth_request_set $cs_wz_ck $upstream_http_x_cs_wz_cookie;
        auth_request_set $cs_wz_gy $upstream_http_x_cs_wz_giay;
        error_page 401 403 = @cs_wz_ma_sai;
        error_page 500 502 503 504 = @cs_wz_loi;
        try_files /khong-co-tep-nay @cs_wz_dat;          # 'return' chay o giai doan rewrite (TRUOC auth_request): phai di qua try_files de chi chay SAU khi Console da xac nhan ma
    }}
    location @cs_wz_dat {{
        add_header Set-Cookie "{TEN_COOKIE_CHUYEN}=$cs_wz_ck; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=$cs_wz_gy" always;
        add_header Cache-Control "no-store" always;
        return 302 {VAO_WAZUH};
    }}
    location @cs_wz_ma_sai {{ default_type "text/plain; charset=utf-8"; add_header Cache-Control "no-store" always; add_header Content-Security-Policy "frame-ancestors $cs_wz_cha" always; return 403 '{ma_sai}'; }}
""" if ten_phu else ""
    corpo = f"""
        auth_request /_cs_wz_auth;
        auth_request_set $cs_wz_user $upstream_http_x_cs_wazuh_user;
        auth_request_set $cs_wz_roles $upstream_http_x_cs_wazuh_roles;
        error_page 401 = @cs_wz_dn;
        error_page 403 = @cs_wz_cam;
        error_page 500 502 503 504 = @cs_wz_loi;
        proxy_pass http://127.0.0.1:{CONG_DASHBOARD};
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_set_header Host $http_host;
        proxy_set_header Authorization "";
        proxy_set_header x-proxy-user $cs_wz_user;
        proxy_set_header x-proxy-roles $cs_wz_roles;
        proxy_set_header Cookie $cs_wz_cookie;
        proxy_set_header Sec-Fetch-Site $cs_wz_sfs;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_hide_header Content-Security-Policy;
        proxy_hide_header X-Frame-Options;
        proxy_hide_header Access-Control-Allow-Origin;
        add_header Content-Security-Policy "{CSP_WAZUH}; frame-ancestors $cs_wz_cha" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header Referrer-Policy "same-origin" always;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
        proxy_buffering off;
"""
    corpo_api = corpo.replace("x-proxy-roles $cs_wz_roles;", "x-proxy-roles $cs_wz_vai_goi;")
    return f"""# Console System - Wazuh o NGUON RIENG (cong {CONG_WAZUH_WEB}). Tao tu dong boi core/wazuh.py - KHONG sua tay. Include o muc http cua config/nginx-console-pi.conf.
map $http_host $cs_wz_console {{
    default "https://$host";
{ten}}}
# Wazuh Dashboard 5.0 tu chan moi yeu cau Sec-Fetch-Site same-site/cross-site tru dieu huong cap cao nhat (chong trang khac tai tai nguyen cua no) => khung iframe tu Console (cung mien goc) bi 403 o lan nap dau.
# Chi dung truong hop do: dieu huong iframe cung mien goc (Console nhung Wazuh) duoc khai bao same-origin cho Dashboard. Moi yeu cau khac (anh, script, fetch, iframe cua trang cross-site...) giu nguyen header that.
map "$http_sec_fetch_dest|$http_sec_fetch_mode|$http_sec_fetch_site" $cs_wz_sfs {{
    default $http_sec_fetch_site;
    "iframe|navigate|same-site" "same-origin";
}}
map "$cs_wz_roles|$http_content_encoding|$request_body_file|$request_body" $cs_wz_vai_goi {{
    default $cs_wz_roles;
    # V2-7: vai chi xem + noi dung goi co '/key' hoac cach viet vong (u-escape, gach cheo nguoc, %) -> doi vai gui sang Wazuh thanh vai KHONG co quyen (Wazuh tu choi); \\x5c = dau gach cheo nguoc
    "~*^cs_wazuh_read[|][^|]+[|]" "cs_wazuh_chan";           # co Content-Encoding (gzip...): khong doc duoc noi dung de loc -> vai chan
    "~*^cs_wazuh_read[|][|][^|]+[|]" "cs_wazuh_chan";        # V3-1: body nam o tep tam (chunked lon) -> $request_body rong, khong loc duoc -> vai chan
    "~*^cs_wazuh_read[|][|][|](?s:.*)(/key|\\x5cu|\\x5c/|%)" "cs_wazuh_chan";
}}
map $http_host $cs_wz_cha {{
    default "https://$host http://$host";
{ten}}}
map $http_host $cs_wz_la_phu {{
    default 0;
{phu}}}
server {{
    listen {CONG_WAZUH_WEB} ssl;
    listen [::]:{CONG_WAZUH_WEB} ssl;
{ssl}    server_name _;
    # Origin (neu co) phai la chinh host:cong cua request (giong server Console): POST cheo nguon -> 403
    set $cs_ori "";
    if ($cs_origin_host != "") {{ set $cs_ori 1; }}
    if ($cs_origin_host = $http_host) {{ set $cs_ori ""; }}
    if ($cs_ori) {{ return 403; }}
    client_max_body_size 16m;
    absolute_redirect off;          # qua Cloudflare khach thay https://ten-phu (cong 443), KHONG phai cong {CONG_WAZUH_WEB}: Location chi co duong dan
    location = /_cs_wz_auth {{
        internal;
        proxy_pass              http://127.0.0.1:5000/_auth-wazuh;
        proxy_pass_request_body off;
        proxy_set_header        Content-Length "";
        proxy_set_header        X-Forwarded-Proto $scheme;
        proxy_set_header        X-Real-IP $remote_addr;
        proxy_set_header        X-Forwarded-For $remote_addr;
        proxy_set_header        X-ConsolePi-Local "";
        proxy_set_header        X-Original-URI "";
        proxy_set_header        X-CS-Wz-Host $http_host;
    }}
{chuyen}    location @cs_wz_dn {{ default_type "text/html; charset=utf-8"; add_header Cache-Control "no-store" always; add_header Content-Security-Policy "frame-ancestors $cs_wz_cha" always; return 401 '{dn}'; }}
    location @cs_wz_cam {{ default_type "text/plain; charset=utf-8"; add_header Cache-Control "no-store" always; add_header Content-Security-Policy "frame-ancestors $cs_wz_cha" always; return 403 '{cam}'; }}
    location @cs_wz_loi {{ default_type "text/plain; charset=utf-8"; add_header Cache-Control "no-store" always; add_header Content-Security-Policy "frame-ancestors $cs_wz_cha" always; return 503 '{loi}'; }}
    # V2-7: vai Chi xem khong duoc doc khoa agent (GET /agents/<id>/key) qua cua /api/request, /api/csv cua plugin: RBAC Wazuh khong tach duoc (cung quyen agent:read). Loc theo NOI DUNG goi: $request_body chi doc duoc SAU khi nginx doc body, nen quyet dinh nam o gia tri header (proxy_set_header), khong o duong dan proxy_pass.
    location ~* ^/api/(request|csv)/*$ {{
        client_max_body_size 1m;
        client_body_buffer_size 1m;
        client_body_in_single_buffer on;          # ep body vao bo nho: thieu thi $request_body rong (body to hon bo dem -> tep tam) va bo loc bi vuot
{corpo_api}    }}
    location / {{
{corpo}    }}
}}
"""


# CSP RIENG cua nguon Wazuh (Wazuh Dashboard / OpenSearch Dashboards can 'unsafe-eval' va style noi tuyen; CHI nguon nay). frame-ancestors dat theo tung request (nginx map). Khong anh huong CSP Console, /giam-sat/.
CSP_WAZUH = ("default-src 'self'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; "
             "worker-src 'self' blob:; frame-src 'self'; form-action 'self'; base-uri 'self'; object-src 'none'")
TEN_COOKIE_CHUYEN = "__Host-cs-wz"      # = core/wazuh_phien.TEN_COOKIE
# Cookie toi Wazuh: DANH SACH CHO PHEP (maps $cs_wz_c* -> $cs_wz_cookie trong config/nginx-console-pi.conf), khong phai danh sach chan: cookie phien Console ('session' http, '__Host-cs-session' https) va cookie chuyen phien khong bao gio qua duoc.
COOKIE_WAZUH = ("security_authentication", "wz-token", "wz-user", "wz-api")      # DA XAC NHAN bang Chromium that (5.0.0): thieu wz-token/wz-user -> moi goi API Wazuh 401


def url_khung(host_console, la_cloudflare=False, cong=None):
    """Dia chi nguon Wazuh de nhung trong khung (Console goi). Co ten phu va khach den qua Cloudflare -> (https://<ten phu>, True: dung chuyen phien); khong thi (https://<cung host>:CONG_WAZUH_WEB, False)."""
    tp, _ = doc_ten_phu()
    if tp and la_cloudflare:
        return "https://" + tp, True
    return "https://%s:%d" % (host_khung(host_console), cong or CONG_WAZUH_WEB), False


def host_khung(host_console):
    """Ten host (bo cong) de dung lam dia chi khung/chuyen https; Host la -> localhost."""
    from urllib.parse import urlsplit
    try:
        h = urlsplit("//" + (host_console or "")).hostname or ""
    except ValueError:
        h = ""
    if not re.fullmatch(r"[A-Za-z0-9.:-]{1,253}", h):
        h = "localhost"
    return ("[%s]" % h) if ":" in h else h


# ------------------------------------------------------------------------------------------------- lenh cai agent
def lenh_cai_agent(ip, phien_ban, token):
    """(lenh Windows PowerShell, lenh Linux deb) dien san IP may Console, dung ban va token ghi danh (5.0 CHI ghi danh bang token, qua HTTPS 1517, khong con mat khau).
    Duong dan/ten dich vu doi chieu tai lieu chinh thuc 5.0 (URL .deb/.msi HEAD 200; dich vu Windows 'WazuhSvc'); .deb THU THAT bang agent container o muc [9]."""
    try:
        ip = str(ipaddress.ip_address(ip))
    except ValueError:
        raise ValueError("dia chi may Console khong hop le") from None
    if not _VER.fullmatch(phien_ban) or not re.fullmatch(r"[A-Za-z0-9_.=-]{20,4096}", token or ""):
        raise ValueError("phien ban hoac token khong hop le")
    g = phien_ban[0]
    goc = f"https://packages.wazuh.com/production/{g}.x"          # DUNG duong dan chinh thuc (khong co 'production/' thi 403); da kiem HEAD 200: .deb va .msi 5.0.0
    w = (f"Invoke-WebRequest -Uri {goc}/windows/wazuh-agent-{phien_ban}.msi -OutFile $env:TEMP\\wazuh-agent.msi; "
         f"msiexec.exe /i $env:TEMP\\wazuh-agent.msi /q WAZUH_ENROLLMENT_TOKEN='{token}'; NET START WazuhSvc")
    l = (f"curl -fsSLO {goc}/apt/pool/main/w/wazuh-agent/wazuh-agent_{phien_ban}_amd64.deb && "
         f"sudo WAZUH_ENROLLMENT_TOKEN='{token}' dpkg -i ./wazuh-agent_{phien_ban}_amd64.deb && sudo systemctl daemon-reload && sudo systemctl enable --now wazuh-agent")
    return w, l


def tao_token_agent(ip, mat_khau_api, mo=urllib.request.urlopen, han="24h"):
    """Xin manager (API 55000, chi loopback) 1 token ghi danh: DUNG 1 LAN (max_uses=1) va het han sau `han` (manager Wazuh 5 tu thuc thi ca hai). Tra (token, loi). Kiem chung chi bang CA cua may (khong tat kiem tra). `mo` de test thay the."""
    try:
        ctx = ssl.create_default_context(cafile=os.path.join(dir_bi_mat(), "certs", "root-ca.pem"))
        # kiem ca chuoi CA lan ten: chung chi API PHAI co SAN IP 127.0.0.1 (certificates-conf.sh --api-san 127.0.0.1)
        import base64
        r = urllib.request.Request("https://127.0.0.1:55000/security/user/authenticate?raw=true", method="POST",
                                   headers={"Authorization": "Basic " + base64.b64encode(("wazuh:" + mat_khau_api).encode()).decode()})
        jwt = mo(r, timeout=15, context=ctx).read().decode().strip()
        r2 = urllib.request.Request("https://127.0.0.1:55000/agents/enrollment-tokens", method="POST", data=json.dumps({"address": str(ipaddress.ip_address(ip)), "embed_ca": True, "max_uses": 1, "ttl": han, "description": "Console System"}).encode(),
                                    headers={"Authorization": "Bearer " + jwt, "Content-Type": "application/json"})
        tok = json.loads(mo(r2, timeout=15, context=ctx).read().decode())
        t = tok.get("token") or tok.get("data", {}).get("token")
        return (t, "") if t else (None, "Manager không trả token ghi danh.")
    except (OSError, ValueError, KeyError) as e:
        return None, "Không xin được token ghi danh: %s" % type(e).__name__


def tao_nhom_agent(ten, mat_khau_api, mo=urllib.request.urlopen):
    """V2-1: nhom RIENG, RONG cho agent syslog (khong nhan cau hinh/active-response dung chung tu nhom default). Co roi thi thoi. Tra (ok, loi)."""
    import base64
    import urllib.parse
    try:
        ctx = ssl.create_default_context(cafile=os.path.join(dir_bi_mat(), "certs", "root-ca.pem"))
        r = urllib.request.Request("https://127.0.0.1:55000/security/user/authenticate?raw=true", method="POST",
                                   headers={"Authorization": "Basic " + base64.b64encode(("wazuh:" + mat_khau_api).encode()).decode()})
        h = {"Authorization": "Bearer " + mo(r, timeout=15, context=ctx).read().decode().strip(), "Content-Type": "application/json"}
        r1 = urllib.request.Request("https://127.0.0.1:55000/groups?groups_list=" + urllib.parse.quote(ten, safe=""), headers=h)
        if json.loads(mo(r1, timeout=15, context=ctx).read().decode()).get("data", {}).get("affected_items"):
            return True, ""
        r2 = urllib.request.Request("https://127.0.0.1:55000/groups", method="POST", data=json.dumps({"group_id": ten}).encode(), headers=h)
        mo(r2, timeout=15, context=ctx).read()
        return True, ""
    except (OSError, ValueError, KeyError, AttributeError) as e:
        return False, "Không tạo được nhóm agent: %s" % type(e).__name__


def trang_thai_agent(ten, mat_khau_api, mo=urllib.request.urlopen):
    """Trang thai ('active', 'pending', 'disconnected'...) cua agent theo ten, hoi manager qua API 55000 (loopback, kiem chung chi). Khong co / loi -> None."""
    try:
        import base64
        import urllib.parse
        ctx = ssl.create_default_context(cafile=os.path.join(dir_bi_mat(), "certs", "root-ca.pem"))
        r = urllib.request.Request("https://127.0.0.1:55000/security/user/authenticate?raw=true", method="POST",
                                   headers={"Authorization": "Basic " + base64.b64encode(("wazuh:" + mat_khau_api).encode()).decode()})
        jwt = mo(r, timeout=15, context=ctx).read().decode().strip()
        r2 = urllib.request.Request("https://127.0.0.1:55000/agents?select=status&name=" + urllib.parse.quote(ten, safe=""), headers={"Authorization": "Bearer " + jwt})
        ds = json.loads(mo(r2, timeout=15, context=ctx).read().decode()).get("data", {}).get("affected_items") or []
        return ds[0].get("status") if ds else None
    except (OSError, ValueError, KeyError, AttributeError):
        return None


def xoa_agent_theo_ten(ten, mat_khau_api, ip="", mo=urllib.request.urlopen):
    """Quan ly agent (go agent khoi may): xoa BAN GHI agent ten `ten` o manager (API 55000 loopback). Lich su canh bao o indexer KHONG bi dong toi. ip: neu co, CHI xoa ban ghi co IP trung (chong xoa nham agent cua may khac neu ten bi gia). Tra (ok, thong_diep): khong co ban ghi = ok."""
    try:
        import base64
        import urllib.parse
        ctx = ssl.create_default_context(cafile=os.path.join(dir_bi_mat(), "certs", "root-ca.pem"))
        r = urllib.request.Request("https://127.0.0.1:55000/security/user/authenticate?raw=true", method="POST",
                                   headers={"Authorization": "Basic " + base64.b64encode(("wazuh:" + mat_khau_api).encode()).decode()})
        h = {"Authorization": "Bearer " + mo(r, timeout=15, context=ctx).read().decode().strip()}
        r2 = urllib.request.Request("https://127.0.0.1:55000/agents?select=id,ip&name=" + urllib.parse.quote(ten, safe=""), headers=h)
        thay = json.loads(mo(r2, timeout=15, context=ctx).read().decode()).get("data", {}).get("affected_items") or []
        ids = [str(x.get("id")) for x in thay if not ip or x.get("ip") == ip]
        if thay and not ids:
            return False, "Manager có agent tên này nhưng IP không khớp máy, nên Console không xóa: hãy kiểm tra và xóa tay trong Wazuh."
        ids = [i for i in ids if re.fullmatch(r"\d{3,8}", i) and i != "000"]           # 000 = chinh manager: khong bao gio xoa
        if not ids:
            return True, "Manager không có bản ghi agent này."
        r3 = urllib.request.Request("https://127.0.0.1:55000/agents?status=all&older_than=0s&agents_list=" + ",".join(ids), method="DELETE", headers=h)
        kq = json.loads(mo(r3, timeout=30, context=ctx).read().decode() or "{}")
        if (kq.get("data") or {}).get("failed_items"):
            return False, "Manager từ chối xóa bản ghi agent: hãy xóa tay trong Wazuh."
        return True, "Đã xóa bản ghi agent ở manager."
    except (OSError, ValueError, KeyError, AttributeError) as e:
        return False, "Không xóa được bản ghi agent ở manager: %s" % type(e).__name__


# ------------------------------------------------------------------------------------------------- bat / tat (nen) + tien do
def doc_tien_do():
    try:
        with open(_file_tien_do(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"buoc": "", "pct": 0, "xong": True, "ok": True, "tb": ""}


def _ghi_tien_do(buoc, pct, xong=False, ok=True, tb=""):
    ghi_nguyen_tu(_file_tien_do(), json.dumps({"buoc": buoc, "pct": pct, "xong": xong, "ok": ok, "tb": tb, "luc": int(time.time())}).encode(), 0o644)


def dieu_kien(meminfo=None):
    ly = []
    try:
        with open(meminfo or "/proc/meminfo", encoding="utf-8") as f:
            ok, tb = kiem_ram(f.read())
    except OSError:
        ok, tb = False, "Không đọc được RAM máy."
    if not ok:
        ly.append(tb)
    try:
        with open(FILE_NGINX_CHINH, encoding="utf-8") as f:
            if DIR_NGINX + "/*.http" not in f.read():
                ly.append("Cấu hình nginx của Console chưa có phần Wazuh (cần bản Console mới: chạy lại install.sh hoặc cập nhật).")
    except OSError:
        ly.append("Không đọc được cấu hình nginx của Console (%s)." % FILE_NGINX_CHINH)
    try:
        ssl_cua_console()
    except (OSError, ValueError):
        ly.append("HTTPS của Console chưa bật: Wazuh chạy ở nguồn riêng (cổng %d) bằng chứng chỉ HTTPS của Console. Bật HTTPS tại trang cài chứng chỉ rồi thử lại." % CONG_WAZUH_WEB)
    if not os.path.exists(FILE_NGINX):          # chua co server cua minh: cong phai trong (cong 8443 la cua agent Windows; tranh moi dich vu khac)
        try:
            with socket.socket(socket.AF_INET6 if socket.has_ipv6 else socket.AF_INET) as so:
                so.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                so.bind(("::" if socket.has_ipv6 else "0.0.0.0", CONG_WAZUH_WEB))
        except OSError:
            ly.append("Cổng %d đang bị chương trình khác dùng: Wazuh cần cổng này (kiểm: ss -ltnp)." % CONG_WAZUH_WEB)
    return ly + kiem_id_container(bo_qua_netdev=True)       # netdev (so 101 tren Debian 13, bo cai them administrator vao do): bat() tu doi so nhom, khong chan


def doi_so_nhom_netdev(nhom=None, tat_ca=None, chay=None):
    """Debian 13: nhom `netdev` mang so 101 va bo cai them tai khoan dau tien vao do -> trung so uid/gid cua container Wazuh. Doi SO cua netdev sang so trong (998 tro xuong), giu nguyen thanh vien,
    chuyen tep dang mang so cu. Chi dung cho `netdev`; nhom khac van bi chan o kiem_id_container. Tra (ok, thong bao). `nhom`/`tat_ca`/`chay` de test thay the."""
    import grp
    try:
        g = (nhom or grp.getgrgid)(ID_CONTAINER)
    except KeyError:
        return True, ""
    if g.gr_name != "netdev":
        return True, ""
    dung = {x.gr_gid for x in (tat_ca or grp.getgrall)()}
    moi = next((i for i in range(998, 499, -1) if i not in dung), None)
    if moi is None:
        return False, "Không tìm được số nhóm trống để đổi số của nhóm netdev."
    chay = chay or _chay
    r = chay(["groupmod", "-g", str(moi), "netdev"])
    if r.returncode != 0:
        return False, "Không đổi được số nhóm netdev: %s" % (r.stderr or r.stdout).strip()[:200]
    chay(["find", "/", "-xdev", "-gid", str(ID_CONTAINER), "-exec", "chgrp", "-h", str(moi), "{}", "+"], timeout=300)      # tep tren o goc dang mang so cu; loi khong chan (nhom da doi)
    print("[wazuh] da doi so nhom netdev %d -> %d (so %d danh cho container Wazuh)" % (ID_CONTAINER, moi, ID_CONTAINER), flush=True)
    return True, ""


def docker_chay():
    """May da co lenh docker va dockerd tra loi. May sach CHUA co lenh docker: False (khong nem FileNotFoundError)."""
    return bool(shutil.which("docker")) and _chay(["docker", "version"], timeout=20).returncode == 0


# features/network/rdp.py gan ham vao day khi nap (core khong duoc import features: tests/test_kien_truc.py R1)
HOOK_RDP_GUACD = None


def buoc_docker(ten="Wazuh"):
    """4 buoc dau dung chung cho moi dich vu chay Docker (Wazuh, Frigate): cau hinh Docker khong dung tuong lua, cai Docker + compose, kiem lai, chuyen RDP sang mang host."""
    def daemon():
        os.makedirs(os.path.dirname(FILE_DOCKER_JSON), exist_ok=True)
        try:
            with open(FILE_DOCKER_JSON, encoding="utf-8") as f:
                cu = f.read()
        except FileNotFoundError:
            cu = ""
        try:
            moi, _ = hop_nhat_daemon(cu)
        except ValueError:
            return False, "%s có sẵn nhưng không đọc được (JSON hỏng): sửa tay rồi bật lại, Console không ghi đè." % FILE_DOCKER_JSON
        if cu.strip() and moi != cu:
            sao = FILE_DOCKER_JSON + ".truoc-wazuh"          # chi sao lan dau: la ban goc cua may
            if not os.path.exists(sao):
                ghi_nguyen_tu(sao, cu.encode(), 0o600)
        ghi_nguyen_tu(FILE_DOCKER_JSON, moi.encode(), 0o644)
        return True, ""

    def docker_an_toan():          # Docker co san va dang chay voi iptables bat: KHONG chay container (se co luat NAT/FORWARD cua Docker); khong tu khoi dong lai (dung container khac cua may)
        if not docker_chay():
            return True, ""
        ok, ly = docker_khong_dung_tuong_lua()
        return (True, "") if ok else (False, ly + " Đã ghi cấu hình tắt iptables vào %s; hãy KHỞI ĐỘNG LẠI MÁY (khởi động lại Docker không đủ: luật tường lửa DOCKER cũ vẫn còn), rồi bật lại %s; RDP (cs-guacd) tự lên lại." % (FILE_DOCKER_JSON, ten))

    def rdp_guacd():          # RDP (cs-guacd kieu cau mang + -p) hong khi Docker khong con cau mang: tao lai kieu host (mot ham dung chung o rdp.py)
        if not docker_chay():
            return True, ""
        return HOOK_RDP_GUACD() if HOOK_RDP_GUACD else (False, "chưa nạp hàm chuyển RDP (guacd) sang mạng host")

    def cai_docker():
        co_docker = docker_chay()
        if co_docker and (shutil.which("docker-compose") or _chay(["docker", "compose", "version"], timeout=20).returncode == 0):
            return True, ""
        # Debian 13: goi 'docker-compose' la v2; Ubuntu: v2 nam o 'docker-compose-v2' ('docker-compose' o do la ban 1.x cu)
        _chay(["apt-get", "update"], timeout=600)          # may cai tu ISO co the chua co danh sach goi; loi o day khong dung: buoc install duoi bao loi ro hon
        def co_goi(ten):
            cd = _chay(["apt-cache", "policy", ten], timeout=60, env=dict(os.environ, LC_ALL="C")).stdout or ""
            return "Candidate:" in cd and "Candidate: (none)" not in cd
        goi = ["docker-compose-v2" if co_goi("docker-compose-v2") else "docker-compose"]
        if not co_docker:                 # Docker da chay (vd. do cai RDP): chi them compose, khong cai lai docker.io
            goi.insert(0, "docker.io")
        if not co_docker and co_goi("docker-cli"):          # Debian 13: lenh 'docker' nam o goi rieng, docker.io chi Recommends no (Ubuntu: nam san trong docker.io)
            goi.append("docker-cli")
        r = _chay(["apt-get", "install", "-y", "--no-install-recommends"] + goi, timeout=1800, env=dict(os.environ, DEBIAN_FRONTEND="noninteractive"))
        return r.returncode == 0, (r.stderr or r.stdout)[-300:]

    return [("Ghi cấu hình Docker (không đụng tường lửa)", daemon), ("Cài Docker", cai_docker), ("Kiểm Docker không dùng tường lửa", docker_an_toan), ("Chuyển RDP (guacd) sang mạng host", rdp_guacd)]


def _buoc_bat():
    """Danh sach (nhan, ham -> (ok, loi)). THU TU quan trong: daemon.json TRUOC khi cai Docker; nft + slice TRUOC khi chay container; nginx SAU CUNG (sau khi dashboard khoe)."""
    def cau_hinh_may():
        ghi_nguyen_tu(FILE_SYSCTL, b"vm.max_map_count=262144\n", 0o644)
        ghi_nguyen_tu(DICH_VU_SLICE_FILE, slice_unit(_meminfo()).encode(), 0o644)
        for dv in DON_VI_UU_TIEN:                    # W5: nginx/Console it bi OOM killer chon hon Wazuh
            d = DIR_UU_TIEN % dv
            os.makedirs(d, exist_ok=True)
            ghi_nguyen_tu(os.path.join(d, FILE_UU_TIEN), b"[Service]\nOOMScoreAdjust=-500\n", 0o644)
        for lenh in (["sysctl", "-w", "vm.max_map_count=262144"], ["systemctl", "daemon-reload"], ["systemctl", "start", SLICE]):
            r = _chay(lenh)
            if r.returncode != 0:
                return False, "%s lỗi: %s" % (" ".join(lenh[:2]), (r.stderr or r.stdout)[-250:])
        with contextlib.suppress(OSError, ValueError):          # nginx dang chay: ap ngay (tien trinh con ke thua), khong cho khoi dong lai
            with open("/run/nginx.pid", encoding="utf-8") as f:
                pid = int(f.read().strip())
            with open("/proc/%d/oom_score_adj" % pid, "w", encoding="utf-8") as f:
                f.write("-500")
        return True, ""

    def tuong_lua():
        return nap_tuong_lua()

    def thu_muc_va_bi_mat():
        for p in (dir_du_lieu(), dir_du_lieu_lon()):
            os.makedirs(p, mode=0o755, exist_ok=True)
        for _, (g, con) in VOLUME.items():
            os.makedirs(os.path.join(dir_du_lieu() + "/volumes" if g == "nho" else dir_du_lieu_lon(), con), exist_ok=True)
        bao_dam_bi_mat()
        ghi_compose(PHIEN_BAN)
        ghi_nguyen_tu(os.path.join(dir_du_lieu(), ".env"), env_compose().encode(), 0o644)
        return True, ""

    def chung_chi():
        if not os.path.exists(os.path.join(dir_bi_mat(), "certs", "root-ca.pem")):
            _sinh_chung_chi()
        return True, ""

    def keo_anh():
        r = _chay(_lenh_compose(["pull"]), timeout=3600)
        if r.returncode == 0:
            ghi_compose(PHIEN_BAN, digest=ghim_digest(PHIEN_BAN) or None)          # ghim digest: tag khong bi doi nghia sau nay
        return r.returncode == 0, (r.stderr or r.stdout)[-300:]

    def chay():
        r = _chay(_lenh_compose(["up", "-d"]), timeout=600)
        return r.returncode == 0, (r.stderr or r.stdout)[-300:]

    def dang_nhap():
        ok, tb = ap_dang_nhap_mot_lan()
        if not ok:
            return ok, tb
        ok, tb = ap_api_loopback()          # truoc ap_luat_api: neu manager khoi dong lai thi luat API ap sau
        return (ok, tb) if not ok else ap_luat_api()

    def cho_khoe():
        han = time.time() + HAN_KHOE
        while time.time() < han:
            r = _chay(_lenh_compose(["ps", "--format", "json"]), timeout=60)
            if r.returncode == 0 and _tat_ca_khoe(r.stdout):
                ghi_nguyen_tu(os.path.join(DD.THU_MUC_DU_LIEU, "wazuh.san-sang"), b"1\n", 0o644)
                return True, ""
            time.sleep(10)
        return False, "Wazuh không khỏe sau 15 phút (xem: docker logs)."

    def syslog_cu():          # da bat syslog truoc khi tat Wazuh -> bat lai bo nhan cung Wazuh
        if not doc_syslog()[0]:
            return True, ""
        from consolesystem.core import wazuh_syslog as SL
        return SL.bat_bo_nhan()

    return buoc_docker() + [("Cấu hình máy (sysctl, slice)", cau_hinh_may),
            ("Nạp luật tường lửa riêng của Wazuh", tuong_lua), ("Tạo thư mục, mật khẩu, compose", thu_muc_va_bi_mat), ("Tải ảnh Wazuh (vài GB)", keo_anh),
            ("Sinh chứng chỉ", chung_chi), ("Khởi động Wazuh", chay), ("Đăng nhập một lần (Console ↔ Wazuh)", dang_nhap), ("Chờ Wazuh khỏe", cho_khoe),
            ("Bộ nhận syslog (nếu đã bật)", syslog_cu)]


def _tat_ca_khoe(ps_json):
    """docker compose ps --format json: moi dong 1 doi tuong (hoac 1 mang). Khoe = du 3 khoi CHINH (bo nhan syslog neu dang chay khong tinh) deu Health=healthy."""
    try:
        t = ps_json.strip()
        ds = json.loads(t) if t.startswith("[") else [json.loads(x) for x in t.splitlines() if x.strip()]
    except ValueError:
        return False
    ds = [x for x in ds if x.get("Service") not in SERVICES_SYSLOG]
    return len(ds) >= 3 and all(x.get("Health") == "healthy" for x in ds)


def cau_hinh_chung_chi(ips):
    """config.yml cua wazuh-certs-tool (dang danh sach khoi). Moi dich vu chi nghe 127.0.0.1; manager them moi IP cua may de agent kiem hostname."""
    def nut(ten, ds_ip, dns):
        return ("    - name: %s\n      ip:\n%s      dns:\n%s" % (ten, "".join('        - "%s"\n' % i for i in ds_ip), "".join('        - "%s"\n' % d for d in dns)))
    ips = [i for i in dict.fromkeys(ips) if i != "127.0.0.1"]
    return ("nodes:\n  indexer:\n" + nut("wazuh.indexer", ["127.0.0.1"], ["wazuh.indexer", "localhost"]) + "  manager:\n"
            + nut("wazuh.manager", ips + ["127.0.0.1"], ["wazuh.manager", "localhost"]) + "  dashboard:\n" + nut("wazuh.dashboard", ["127.0.0.1"], ["wazuh.dashboard", "localhost"]))


def _ip_may():
    r = _chay(["ip", "-4", "-o", "addr", "show", "scope", "global"], timeout=20)
    return [l.split()[3].split("/")[0] for l in (r.stdout or "").splitlines() if len(l.split()) > 3]


def lenh_chay_chung_chi(thu_muc, ver, lenh_bash):
    """V2-1/V2-6: container sinh chung chi chay anh theo DIGEST (PIN_ANH), mang tat, bo het quyen (chi giu CHOWN/DAC_OVERRIDE/FOWNER de chown ket qua), no-new-privileges, chi ghi vao thu muc tam."""
    anh = "wazuh/wazuh-manager:" + ver + ("@" + PIN_ANH[ver]["manager"] if ver in PIN_ANH else "")
    return ["docker", "run", "--rm", "--network", "none", "--cap-drop", "ALL", "--cap-add", "CHOWN", "--cap-add", "DAC_OVERRIDE", "--cap-add", "FOWNER",
            "--security-opt", "no-new-privileges:true", "--read-only", "--tmpfs", "/tmp", "--pids-limit", "256", "--memory", "512m",
            "--entrypoint", "bash", "-v", "%s:/w" % thu_muc, "-w", "/w", anh, "-c", lenh_bash]


def _sinh_chung_chi():
    """Sinh chung chi bang wazuh-certs-tool CHINH THUC (packages.wazuh.com), chay TRONG container cua anh manager (khong chay script tai ve bang root tren may), mang tat.
    Ket qua: <bi mat>/certs (root:101, 640; khoa admin 600) - dung dung ten tep ma compose gan vao. Khoa CA giu o <bi mat>/ca (600) de cap lai khi doi IP."""
    import tempfile
    cc, ca = os.path.join(dir_bi_mat(), "certs"), os.path.join(dir_bi_mat(), "ca")
    ver = PHIEN_BAN
    with tempfile.TemporaryDirectory(prefix="wazuh-cert-", dir=dir_bi_mat()) as tmp:
        os.chmod(tmp, 0o700)
        base = "https://packages.wazuh.com/production/%s.x/installation-assistant/wazuh-certs-tool-%s.sh" % (ver.split(".")[0], ver)
        with urllib.request.urlopen(base, timeout=120) as r:      # nosec B310 - https co dinh
            noi_dung = r.read(5_000_000)
        if hashlib.sha256(noi_dung).hexdigest() != PIN_SCRIPT_CHUNG_CHI.get(ver):          # W6: chi chay script DA DUYET (ghim sha256); khac = khong chay
            raise RuntimeError("script chứng chỉ tải về KHÁC bản đã duyệt (sha256 không khớp): không chạy")
        with open(os.path.join(tmp, "wazuh-certs-tool.sh"), "wb") as f:
            f.write(noi_dung)
        with open(os.path.join(tmp, "config.yml"), "w") as f:
            f.write(cau_hinh_chung_chi(_ip_may()))
        if os.path.isdir(ca):
            shutil.copytree(ca, os.path.join(tmp, "wazuh-ca"), symlinks=True)      # giu CA cu (cap lai chung chi khi doi IP)
        r = _chay(lenh_chay_chung_chi(tmp, ver, "WAZUH_CA_DIR=/w/wazuh-ca bash wazuh-certs-tool.sh -A -ap 127.0.0.1 && chown -R %d:%d /w && chmod -R go-rwx /w" % (os.geteuid(), os.getegid())), timeout=300)
        if r.returncode != 0 or not os.path.exists(os.path.join(tmp, "wazuh-certificates", "root-ca.pem")):
            raise RuntimeError("sinh chứng chỉ lỗi: " + (r.stderr or r.stdout)[-300:])
        for ket_qua in (os.path.join(tmp, "wazuh-certificates"), os.path.join(tmp, "wazuh-ca")):          # ket qua do script trong container tao: khong duoc co lien ket (chmod/chown cua root se theo lien ket ra ngoai)
            for g, ds, fs in os.walk(ket_qua):
                if any(os.path.islink(os.path.join(g, n)) for n in ds + fs):
                    raise RuntimeError("kết quả sinh chứng chỉ có liên kết tượng trưng: từ chối")
        for d in (cc, ca):
            shutil.rmtree(d, ignore_errors=True)
        shutil.copytree(os.path.join(tmp, "wazuh-certificates"), cc, symlinks=True)
        if os.path.isdir(os.path.join(tmp, "wazuh-ca")):
            shutil.copytree(os.path.join(tmp, "wazuh-ca"), ca, symlinks=True)
        os.chmod(ca, 0o700)
        os.chmod(cc, 0o750)
        os.chown(cc, 0, 101)
        for ten in os.listdir(cc):
            p = os.path.join(cc, ten)
            admin = ten.startswith("admin")
            os.chmod(p, 0o600 if admin else 0o640)
            os.chown(p, 0, 0 if admin else 101)                      # container doc qua nhom 101 (wazuh); khoa admin chi root


def bat_nen(buoc=None):
    """Chay cac buoc, ghi tien do. Loi o buoc nao -> dung, bao ro (khong lui nua chung: du lieu va Docker giu nguyen de thu lai). Moi ngoai le -> tien do 'loi' (thread khong chet im)."""
    if not _KHOA_JOB.acquire(blocking=False):
        return False
    try:
        return _bat_nen(buoc)
    except Exception as e:        # noqa: BLE001
        with contextlib.suppress(OSError):
            os.remove(_file_bat())
        with contextlib.suppress(Exception):
            _ghi_tien_do("Lỗi", 100, True, False, "%s: %s" % (type(e).__name__, e))
        return False
    finally:
        _KHOA_JOB.release()


def _bat_nen(buoc):
    ds = buoc or _buoc_bat()
    ghi_nguyen_tu(_file_bat(), b"1\n", 0o644)
    for i, (nhan, f) in enumerate(ds):
        _ghi_tien_do(nhan, int(100 * i / len(ds)))
        try:
            ok, tb = f()
        except Exception as e:        # noqa: BLE001 - moi buoc: loi la dung job + bao ro
            ok, tb = False, "%s: %s" % (type(e).__name__, e)
        if not ok:
            with contextlib.suppress(OSError):
                os.remove(_file_bat())
            _ghi_tien_do(nhan, int(100 * i / len(ds)), True, False, tb or "Lỗi không rõ")
            return False
    ok2, tb2 = _ghi_nginx()
    if not ok2:
        with contextlib.suppress(OSError):
            os.remove(_file_bat())
        _ghi_tien_do("Cấu hình nginx", 95, True, False, tb2)
        return False
    _ghi_tien_do("Xong", 100, True, True, "Đã bật Wazuh.")
    return True


def bat():
    """Bat o nen (tai Docker + anh nhieu GB khong the nam trong 1 request). Tra (ok, thong bao) ngay."""
    if os.geteuid() != 0:
        return False, "Cần chạy bằng root."
    ly = dieu_kien()
    if ly:
        return False, " ".join(ly)
    if _KHOA_JOB.locked():
        return False, "Đang có việc khác chạy (bật hoặc cập nhật dịch vụ): đợi xong rồi thử lại."
    ok, tb = doi_so_nhom_netdev()
    if not ok:
        return False, tb
    _ghi_tien_do("Bắt đầu", 0)
    threading.Thread(target=bat_nen, daemon=True).start()
    return True, "Đang bật Wazuh ở nền (vài phút đến vài chục phút tùy mạng)."


def tat():
    """Tat: go nginx, dung HAN container (down, khong -v), go luat nft, tat flag. DU LIEU GIU (thu muc data/wazuh va wazuh-du-lieu, bi mat). Docker de lai."""
    if os.geteuid() != 0:
        return False, "Cần chạy bằng root."
    if not _KHOA_JOB.acquire(blocking=False):
        return False, "Đang bật hoặc cập nhật Wazuh: đợi xong rồi tắt."
    try:
        return _tat()
    finally:
        _KHOA_JOB.release()


def _tat():
    for p in (_file_bat(), os.path.join(DD.THU_MUC_DU_LIEU, "wazuh.san-sang")):
        with contextlib.suppress(OSError):
            os.remove(p)
    if not _go_nginx():
        return False, "Không xóa được %s: đường vào Wazuh VẪN CÒN. Xóa tệp rồi chạy: sudo systemctl reload nginx." % FILE_NGINX
    rl = _chay(["systemctl", "reload", "nginx"])
    if rl.returncode != 0:
        return False, "Đã xóa cấu hình nginx của Wazuh nhưng nginx KHÔNG nạp lại được: đường vào /wazuh/ có thể còn. " + (rl.stderr or rl.stdout)[-200:]
    if not os.path.exists(os.path.join(dir_du_lieu(), "docker-compose.yml")):      # mat compose ma container con chay: dung theo nhan du an
        ids = _chay(["docker", "ps", "-q", "--filter", "label=com.docker.compose.project=console-wazuh"], timeout=30).stdout.split()
        if ids and _chay(["docker", "stop"] + ids, timeout=300).returncode != 0:
            return False, "Đã gỡ đường vào Wazuh nhưng container CHƯA dừng được; giữ luật tường lửa."
    else:
        r = _chay(_lenh_compose(["down"]), timeout=300)          # KHONG -v: volume (du lieu) con nguyen
        if r.returncode != 0:
            return False, "Đã gỡ đường vào Wazuh nhưng container CHƯA dừng được; giữ luật tường lửa. " + (r.stderr or r.stdout)[-200:]
    ok_nft, tb_nft = go_tuong_lua()
    if not ok_nft:
        return False, "Đã dừng Wazuh nhưng KHÔNG gỡ được luật tường lửa console_wazuh: %s. Chạy: sudo nft delete table inet console_wazuh" % tb_nft
    return True, "Đã tắt Wazuh (dữ liệu giữ nguyên trong %s và %s)." % (dir_du_lieu(), dir_du_lieu_lon())


def _dat_san_sang():
    ghi_nguyen_tu(os.path.join(DD.THU_MUC_DU_LIEU, "wazuh.san-sang"), b"1\n", 0o644)


def _go_san_sang():
    with contextlib.suppress(OSError):
        os.remove(os.path.join(DD.THU_MUC_DU_LIEU, "wazuh.san-sang"))


def _go_nginx():
    """Xoa conf nguon rieng + conf cu (/wazuh/ cung nguon cua wazuh-1/2). False neu khong xoa duoc."""
    ok = True
    for f in (FILE_NGINX, FILE_NGINX_CU):
        try:
            os.remove(f)
        except FileNotFoundError:
            pass
        except OSError:
            ok = False
    return ok


def _cong_nghe(cong, cho=8.0):
    han = time.time() + cho
    while time.time() < han:
        try:
            socket.create_connection(("127.0.0.1", cong), timeout=1).close()
            return True
        except OSError:
            time.sleep(0.5)
    return False


def _ghi_nginx():
    """Ghi conf (server nguon rieng) + nginx -t + nap lai + kiem cong thuc su nghe. Loi -> go conf (Console van chay nhu cu). Tra (ok, tb)."""
    try:
        ten_phu, ten_console = doc_ten_phu()
        conf = nginx_conf(ssl_cua_console(), ten_phu, ten_console)
        os.makedirs(DIR_NGINX, mode=0o755, exist_ok=True)
        with contextlib.suppress(FileNotFoundError):
            os.remove(FILE_NGINX_CU)
        ghi_nguyen_tu(FILE_NGINX, conf.encode("utf-8"), 0o644)
    except FileNotFoundError:
        return False, "HTTPS của Console chưa bật (không thấy chứng chỉ để dùng cho cổng %d)." % CONG_WAZUH_WEB
    except (OSError, ValueError) as e:
        return False, "Không ghi được %s: %s" % (FILE_NGINX, e)
    t = _chay(["nginx", "-t"])
    if t.returncode != 0:
        _go_nginx()
        return False, "Cấu hình nginx cho Wazuh bị lỗi, đã gỡ tệp (nginx đang chạy vẫn dùng cấu hình cũ cho tới lần nạp sau): " + (t.stderr or t.stdout)[-300:]
    r = _chay(["systemctl", "reload", "nginx"])
    if r.returncode != 0:
        _go_nginx()
        r2 = _chay(["systemctl", "reload", "nginx"])
        return False, "nginx không nạp lại được. Đã gỡ cấu hình Wazuh%s: %s" % ("" if r2.returncode == 0 else " nhưng nginx vẫn KHÔNG nạp lại được (kiểm tra nginx -t)", (r.stderr or r.stdout)[-200:])
    if not _cong_nghe(CONG_WAZUH_WEB):          # nginx bao 'reload' xong ca khi KHONG mo duoc cong (bi chiem): phai thay cong that su nghe
        _go_nginx()
        _chay(["systemctl", "reload", "nginx"])
        return False, "nginx đã nạp lại nhưng cổng %d KHÔNG mở (có thể đang bị chương trình khác dùng). Đã gỡ cấu hình Wazuh." % CONG_WAZUH_WEB
    return True, ""


def trang_thai():
    return {"bat": dang_bat(), "san_sang": san_sang(), "nginx_ok": os.path.isfile(FILE_NGINX), "dieu_kien": dieu_kien(), "du_lieu": dir_du_lieu(),
            "du_lieu_lon": dir_du_lieu_lon(), "tien_do": doc_tien_do(), "phien_ban": ban_dang_chay()}


def ban_dang_chay():
    """Doc phien ban tu docker-compose.yml da ghi (khong goi Docker)."""
    try:
        with open(os.path.join(dir_du_lieu(), "docker-compose.yml"), encoding="utf-8") as f:
            m = re.search(r"wazuh/wazuh-manager:(\d+\.\d+\.\d+)", f.read())
        return m.group(1) if m else ""
    except OSError:
        return ""


def khoi_dong():
    """Luc Console khoi dong: dang bat thi conf nginx phai con dung (cap nhat Console co the doi no) va luat nft phai con; khong bat -> go conf neu con sot. Moi loi nuot-va-ghi."""
    try:
        if os.geteuid() != 0 or os.environ.get("CONSOLE_PI_DATA"):
            return
        if not dang_bat():
            if _go_nginx():
                pass
            return
        sl = _chay(["systemctl", "start", SLICE])          # sau khi khoi dong may slice chua chay: nft 'socket cgroupv2' can cgroup da ton tai
        if sl.returncode != 0:
            _bo_qua(RuntimeError("start %s loi: %s" % (SLICE, (sl.stderr or sl.stdout)[-150:])), "wazuh.slice")
            return
        ok, tb = nap_tuong_lua()
        if not ok:
            _bo_qua(RuntimeError(tb), "wazuh.nft")
            return
        ok, tb = _ghi_nginx()
        if not ok:
            _bo_qua(RuntimeError(tb), "wazuh")
        threading.Thread(target=_chay_container_luc_khoi_dong, daemon=True).start()          # sau khi nft da nap
    except Exception as e:        # noqa: BLE001
        _bo_qua(e, "wazuh.khoi_dong")


def _chay_container_luc_khoi_dong():
    """May vua khoi dong: Docker co the chua len. Doi toi 2 phut roi 'compose up -d' (khong lam gi neu da chay)."""
    try:
        for _ in range(60):
            if _chay(["docker", "info"], timeout=20).returncode == 0:
                break
            time.sleep(2)
        r = _chay(_lenh_compose(["up", "-d"]), timeout=900)
        if r.returncode != 0:
            _bo_qua(RuntimeError((r.stderr or r.stdout)[-200:]), "wazuh.up")
        _syslog_len_lai(cho_manager=True)
    except Exception as e:        # noqa: BLE001
        _bo_qua(e, "wazuh.up")


def _syslog_len_lai(cho_manager=False):
    """Sau khi (khoi dong / cap nhat / khoi phuc) da 'up -d' 3 khoi: neu syslog dang BAT thi chay lai rsyslog + agent (agent can manager khoe). Loi ghi nhat ky, khong nem."""
    try:
        if not doc_syslog()[0]:
            return
        from consolesystem.core import wazuh_syslog as SL
        if cho_manager:
            han = time.time() + HAN_KHOE
            while time.time() < han:
                p = _chay(_lenh_compose(["ps", "--format", "json"]), timeout=60)
                if p.returncode == 0 and _tat_ca_khoe(p.stdout):
                    break
                time.sleep(10)
        ok, tb = SL.khoi_dong_bo_nhan()
        if not ok:
            _bo_qua(RuntimeError(tb), "wazuh.syslog.up")
        SL._vong_don_cu()
    except Exception as e:        # noqa: BLE001
        _bo_qua(e, "wazuh.syslog.up")


# ------------------------------------------------------------------------------------------------- cap nhat
def ban_moi_nhat(json_releases, hien_tai):
    """Tu danh sach releases cua wazuh-docker (JSON text): ban on dinh (khong prerelease) moi nhat CUNG major va > hien_tai; None neu khong co.
    5.x -> 5.y duoc di thang theo tai lieu chinh thuc (upgrade.md); 4.x -> 5.x KHONG ho tro (migration), nen khong de xuat."""
    try:
        ds = json.loads(json_releases)
    except ValueError:
        return None
    def so(v):
        return tuple(int(x) for x in v.split("."))
    if not _VER.fullmatch(hien_tai or ""):
        return None
    ung = []
    for r in ds if isinstance(ds, list) else []:
        v = str(r.get("tag_name", "")).lstrip("v")
        if not r.get("prerelease") and not r.get("draft") and _VER.fullmatch(v) and so(v)[0] == so(hien_tai)[0] and so(v) > so(hien_tai):
            ung.append(v)
    return max(ung, key=so) if ung else None


def kiem_ban_moi(mo=urllib.request.urlopen):
    """Hoi GitHub ban on dinh moi nhat cung major. Tra (ban_moi|None, loi)."""
    try:
        r = urllib.request.Request("https://api.github.com/repos/wazuh/wazuh-docker/releases?per_page=30", headers={"User-Agent": "console-system"})
        return ban_moi_nhat(mo(r, timeout=20).read().decode(), ban_dang_chay()), ""
    except (OSError, ValueError) as e:
        return None, "Không hỏi được bản mới (%s)." % type(e).__name__


def cap_nhat_nen(ban_moi):
    """Cap nhat o nen + ghi tien do (page tai lai). Tra False neu dang co viec khac."""
    if not _KHOA_JOB.acquire(blocking=False):
        return False

    def chay():
        try:
            _ghi_tien_do("Cập nhật Wazuh → %s" % ban_moi, 10)
            ok, tb = cap_nhat(ban_moi)
            _ghi_tien_do("Xong" if ok else "Lỗi", 100, True, ok, tb)
        except Exception as e:        # noqa: BLE001
            _ghi_tien_do("Lỗi", 100, True, False, "%s: %s" % (type(e).__name__, e))
        finally:
            _KHOA_JOB.release()
    threading.Thread(target=chay, daemon=True).start()
    return True


def cap_nhat(ban_moi, ghi_sao=None):
    """Cap nhat 3 khoi cung luc: luu cau hinh -> down (KHONG -v) -> doi tag -> up -> cho khoe; hong thi QUAY VE ban cu (compose cu), du lieu giu. Tra (ok, tb)."""
    if os.geteuid() != 0:
        return False, "Cần chạy bằng root."
    cu = ban_dang_chay()
    if not _VER.fullmatch(ban_moi or "") or not cu:
        return False, "Phiên bản không hợp lệ hoặc Wazuh chưa được bật."
    if ban_moi.split(".")[0] != cu.split(".")[0]:
        return False, "Wazuh không hỗ trợ nâng cấp tại chỗ giữa bản chính khác nhau (%s → %s): xem tài liệu migration của Wazuh." % (cu, ban_moi)
    f = os.path.join(dir_du_lieu(), "docker-compose.yml")
    with open(f, encoding="utf-8") as fh:
        compose_cu = fh.read()
    (ghi_sao or _sao_cau_hinh)()
    _go_san_sang()
    d = _chay(_lenh_compose(["down"]), timeout=300)
    if d.returncode != 0:
        return False, "Không dừng được Wazuh để cập nhật (giữ nguyên bản %s): %s" % (cu, (d.stderr or d.stdout)[-200:])
    heap = heap_dang_dung(compose_cu)
    ghi_compose(ban_moi, heap)
    ly_do = "không khỏe sau khi đổi"
    try:
        r = _chay(_lenh_compose(["pull"]), timeout=3600)
        if r.returncode == 0:
            ghi_compose(ban_moi, heap, ghim_digest(ban_moi) or None)
        else:
            ly_do = "không tải được ảnh %s (%s)" % (ban_moi, (r.stderr or r.stdout)[-80:].strip())
        ok = r.returncode == 0 and _chay(_lenh_compose(["up", "-d"]), timeout=600).returncode == 0
    except (OSError, subprocess.SubprocessError):          # het gio/loi lenh: van quay ve ban cu
        ok = False
    if ok:
        han = time.time() + HAN_KHOE
        ok = False
        while time.time() < han:
            p = _chay(_lenh_compose(["ps", "--format", "json"]), timeout=60)
            if p.returncode == 0 and _tat_ca_khoe(p.stdout):
                ok = True
                break
            time.sleep(10)
    if ok:
        ok2, tb2 = ap_dang_nhap_mot_lan()                      # idempotent: dam bao dang nhap mot lan + luat API sau khi doi anh
        if ok2:
            ok2, tb2 = ap_luat_api()
        _dat_san_sang()                                        # cờ bị gỡ lúc bắt đầu: không ghi lại thì /wazuh/ trả 503 mãi
        _syslog_len_lai()                                      # agent syslog cục bộ đổi theo bản mới (compose đã đổi tag)
        if not ok2:
            return False, "Đã cập nhật Wazuh %s → %s NHƯNG chưa áp lại đăng nhập một lần/luật API (%s): tắt rồi bật lại Wazuh." % (cu, ban_moi, tb2[-120:])
        return True, "Đã cập nhật Wazuh %s → %s." % (cu, ban_moi)
    dn = _chay(_lenh_compose(["down"]), timeout=300)
    if dn.returncode != 0:
        return False, "Cập nhật %s lỗi (%s) và KHÔNG dừng được container để quay về %s (%s): dữ liệu còn nguyên, cần xử lý tay trong %s." % (ban_moi, ly_do, cu, (dn.stderr or dn.stdout)[-120:], dir_du_lieu())
    ghi_nguyen_tu(f, compose_cu.encode(), 0o644)
    u = _chay(_lenh_compose(["up", "-d"]), timeout=600)
    if u.returncode != 0:
        return False, "Cập nhật %s lỗi và quay về %s CŨNG LỖI (%s): dữ liệu còn nguyên, cần xử lý tay (docker compose up -d trong %s)." % (ban_moi, cu, (u.stderr or u.stdout)[-150:], dir_du_lieu())
    _dat_san_sang()
    _syslog_len_lai()
    return False, "Cập nhật %s lỗi (%s): đã quay về %s, dữ liệu giữ nguyên." % (ban_moi, ly_do, cu)


def _sao_cau_hinh():
    """Luu cau hinh truoc khi doi ban (nho: compose + volume nho + bi mat; khong gom Indexer). Chua mat khau/khoa: tep 0600, thu muc 0700, chi giu GIU_BAN_SAO ban gan nhat."""
    import tarfile
    dich = os.path.join(DD.GOC, "backups")
    os.makedirs(dich, mode=0o700, exist_ok=True)
    os.chmod(dich, 0o700)                    # thu muc co san (do tinh nang khac tao 0755) khong duoc de mo
    tep = os.path.join(dich, "wazuh-truoc-capnhat-%s.tar.gz" % time.strftime("%Y%m%d-%H%M%S"))
    fd = os.open(tep, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh, tarfile.open(fileobj=fh, mode="w:gz") as t:
        for p in (dir_du_lieu(), dir_bi_mat()):
            if os.path.exists(p):
                t.add(p, arcname=os.path.basename(p) if p == dir_du_lieu() else "bi-mat-wazuh")
    cu = sorted(n for n in os.listdir(dich) if n.startswith("wazuh-truoc-capnhat-") and n.endswith(".tar.gz"))
    for n in cu[:-GIU_BAN_SAO]:
        os.unlink(os.path.join(dich, n))
    for n in cu[-GIU_BAN_SAO:]:
        os.chmod(os.path.join(dich, n), 0o600)          # ban cu tao truoc khi sua (0644) cung duoc siet lai


# ------------------------------------------------------------------------------------------------- sao luu / khoi phuc
def truoc_khoi_phuc():
    """Dung Wazuh truoc khi thay cay data/ (tep dang mo). Tra True neu da dung (de bat lai sau)."""
    try:
        if os.geteuid() == 0 and dang_bat() and os.path.exists(os.path.join(dir_du_lieu(), "docker-compose.yml")):
            _go_san_sang()
            d = _chay(_lenh_compose(["down"]), timeout=300)
            if d.returncode != 0:
                raise RuntimeError("docker compose down loi: " + (d.stderr or d.stdout)[-150:])
            return True
    except (OSError, subprocess.SubprocessError, RuntimeError) as e:
        _bo_qua(e, "wazuh.truoc_khoi_phuc")
    return False


def sau_khoi_phuc(da_dung):
    tb = []
    try:
        if os.geteuid() == 0 and dang_bat() and os.path.exists(os.path.join(dir_du_lieu(), "docker-compose.yml")):      # cờ bật theo goi vua khoi phuc: goi luc Wazuh tat thi khong tu bat
            r = _chay(_lenh_compose(["up", "-d"]), timeout=600)
            if r.returncode == 0:
                _dat_san_sang()
                _syslog_len_lai(cho_manager=True)
            tb.append("Wazuh: đã nạp lại cấu hình" if r.returncode == 0 else "Wazuh: KHÔNG khởi động lại được (mã %s)" % r.returncode)
    except (OSError, subprocess.SubprocessError) as e:
        tb.append("Wazuh: lỗi khi khởi động lại: %s" % e)
    return tb
