# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Zabbix (giam sat sau) trong "He thong dich vu": Docker host-network (Console tat iptables cua Docker), cong HTTPS rieng 8448 (nginx auth_request toi Console MOI yeu cau).
Mau: core/frigate.py (bat/tat, nft, nginx, canh). Phan quyen theo nhom may: core/zabbix_quyen.py. Thiet ke: THIET-KE-ZABBIX.md (da duyet).
Zabbix 8.0 LTS: server + web + PostgreSQL + agent2 (theo doi chinh may Console). Raspberry Pi / arm64: khong cai."""
import contextlib
import hashlib
import ipaddress
import json
import os
import platform
import re
import secrets
import shutil
import socket
import subprocess
import threading
import time

from consolesystem.core import duongdan as DD
from consolesystem.core import frigate as FG
from consolesystem.core import wazuh as W
from consolesystem.core.nhatky import bo_qua as _bo_qua
from consolesystem.core.store import ghi_nguyen_tu

CHUC_NANG = "zabbix"
PHIEN_BAN = "8.0.0"
# Ghim digest da chay o lan thu (2026-12-22). Doi ban: sua day, chay lai thu, KHONG dung tag troi.
ANH = {
    "db": "postgres:16-alpine@sha256:e7642ac3e515e24afb33f63eb6a21f3326e4c0ae6110129f5ef206ee48502c93",
    "server": "zabbix/zabbix-server-pgsql@sha256:27a82a0d504e63943697bdccc964e0a8270d7c0176f4f922161bd482eec5b95c",
    "web": "zabbix/zabbix-web-nginx-pgsql@sha256:ed54de937d313cabb653464d0b5356c03a325ab44ee67a1784e881962382b113",
    "agent": "zabbix/zabbix-agent2@sha256:e345c79a87641601704a1683df3d4b463dd2686aee2c72e8efe18e5b130ceb00",
}
BANG_NFT = "console_zabbix"
SLICE = "cszabbix.slice"      # khong dau "-" (xem core/wazuh.SLICE)
CONG_WEB = 8448               # nginx HTTPS cua Console, mo ra mang noi bo
CONG_AGENT = 10051            # server nhan so lieu tu agent: nghe moi dia chi (nft chi cho dai noi bo); may nao cung phai co PSK rieng (zabbix_quyen)
DINH_DANH_PSK_CONSOLE = "cs-may-chu-console"          # identity PSK (khong bi mat) cua agent o chinh may Console
CONG_GOC = 18080              # web Zabbix goc (chi loopback, kem ma bi mat cong)
CONG_PG = 15432               # PostgreSQL (chi loopback)
CONG_LOC = (CONG_GOC, CONG_PG)
MANG_NOI_BO4 = "10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16, 127.0.0.0/8"
MANG_NOI_BO6 = "fc00::/7, fe80::/10, ::1"
_DU_AN = os.environ.get("CONSOLE_ZABBIX_DU_AN", "console-zabbix")          # chi doi khi chay thu (ten rieng)
DU_AN = _DU_AN if re.fullmatch(r"[a-z0-9][a-z0-9-]{2,40}", _DU_AN) else "console-zabbix"
HAU_TO = {"db": "db", "server": "server", "web": "web", "agent": "agent"}
FILE_NGINX = os.path.join(W.DIR_NGINX, "zabbix-nguon.http")
FILE_SLICE = "/etc/systemd/system/" + SLICE
RAM_TOI_THIEU_KB = 3_600_000          # "4 GB": may 4 GB that bao MemTotal ~3.8 GB
RAM_TRONG_TOI_THIEU_KB = 1_500_000    # MemAvailable: Zabbix ~340 MB + du cho Console va dich vu khac
O_TRONG_TOI_THIEU = 10 * 1024 ** 3    # anh ~1 GB + CSDL; (khuyen 20 GB, xem thiet ke muc 5)
O_CANH_BAO = 8 * 1024 ** 3            # con it hon: canh bao som (90 ngay so lieu = ~1 GB / may)
HAN_KHOE = 300
GIU_CHI_TIET = "90d"
GIU_TONG_HOP = "365d"
_KHOA_SYNC = threading.Lock()


def container(kieu):
    return "%s-%s-1" % (DU_AN, HAU_TO[kieu])


# ------------------------------------------------------------------------------------------------- duong dan, trang thai
def dir_du_lieu():
    """Cau hinh + bi mat (0700): nam trong data/ -> co trong sao luu Console."""
    return os.path.join(DD.THU_MUC_DU_LIEU, "zabbix")


def dir_du_lieu_lon():
    """Du lieu PostgreSQL (khong chep thu / khong sao luu tep: sao luu bang pg_dump)."""
    return os.path.join(DD.GOC, "zabbix-du-lieu")


def _f(ten):
    return os.path.join(DD.THU_MUC_DU_LIEU, ten)


def dang_bat():
    return os.path.exists(_f("zabbix.bat"))


def san_sang():
    return os.path.exists(_f("zabbix.san-sang"))


def _dat_san_sang(co):
    if co:
        ghi_nguyen_tu(_f("zabbix.san-sang"), b"1\n", 0o644)
    else:
        with contextlib.suppress(OSError):
            os.remove(_f("zabbix.san-sang"))


def doc_tien_do():
    try:
        with open(_f("zabbix-tien-do.json"), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"buoc": "", "pct": 0, "xong": True, "ok": True, "tb": ""}
    except (OSError, ValueError):
        return {"buoc": "Đọc tiến độ", "pct": 0, "xong": True, "ok": False, "tb": "Tệp tiến độ Zabbix bị hỏng: tắt rồi bật lại."}


def _ghi_tien_do(buoc, pct, xong=False, ok=True, tb=""):
    ghi_nguyen_tu(_f("zabbix-tien-do.json"), json.dumps({"buoc": buoc, "pct": pct, "xong": xong, "ok": ok, "tb": tb, "luc": int(time.time())}).encode(), 0o644)


def _tep_bi_mat(ten, mau):
    """Bi mat sinh ngau nhien 1 lan, 0600, trong secrets/ (khong bao gio tren dong lenh, nhat ky hay phan hoi web)."""
    f = os.path.join(DD.GOC, "secrets", "zabbix-" + ten) if DD.BO_CUC_MOI else os.path.join(DD.GOC, "zabbix-" + ten)
    try:
        with open(f, encoding="ascii") as fh:
            v = fh.read().strip()
        if re.fullmatch(mau, v):
            return v
    except FileNotFoundError:
        pass
    v = secrets.token_hex(32)
    os.makedirs(os.path.dirname(f), mode=0o700, exist_ok=True)
    ghi_nguyen_tu(f, v.encode(), 0o600)
    return v


def khoa_agent_console():
    """PSK 32 byte (64 hex) cua agent o chinh may Console: khong co khoa thi may khac trong mang gia duoc so lieu cua no (10051 mo ra LAN)."""
    return _tep_bi_mat("agent-psk", r"[0-9a-f]{64}")


def bi_mat_cong():
    """Ma bi mat Console/nginx <-> web Zabbix goc (X-Gate-Secret)."""
    return _tep_bi_mat("cong", r"[0-9a-f]{64}")


def mat_khau_pg():
    return _tep_bi_mat("pg", r"[0-9a-f]{64}")


def mat_khau_admin():
    """Tai khoan dich vu 'Admin' cua Zabbix (Console goi API): doi khoi mat khau mac dinh khi bat."""
    return _tep_bi_mat("admin", r"[0-9a-f]{64}")


# ------------------------------------------------------------------------------------------------- tuong lua
def nft_luat(uid_nginx, resolvers=None):
    """Bang rieng console_zabbix. Tu LAN: chi 8448 + 10051, chi tu mang noi bo (prerouting: truoc ca DNAT cua Docker neu co). Trong may: web goc chi root/nginx, PostgreSQL chi root + container.
    Container chi toi cong cua chinh no + DNS cua may (khong toi Console, SSH, Wazuh...)."""
    uid = int(str(uid_nginx)) if str(uid_nginx).isdigit() else None
    if uid is None:
        raise ValueError("uid nginx khong hop le")
    tat_ca = "%d, %d" % CONG_LOC
    noi_bo_slice = "%d, %d" % (CONG_PG, CONG_AGENT)
    cg = 'socket cgroupv2 level 1 "%s"' % SLICE
    dns = "".join(f'    {cg} fib daddr type local {"ip6" if ":" in a else "ip"} daddr {a} meta l4proto {{ udp, tcp }} th dport 53 accept\n'
                  for a in (W.resolver_cuc_bo() if resolvers is None else resolvers) if ipaddress.ip_address(a))
    return f"""add table inet {BANG_NFT}
delete table inet {BANG_NFT}
table inet {BANG_NFT} {{
  chain pre {{
    type filter hook prerouting priority -150; policy accept;
    meta nfproto ipv4 tcp dport {{ {CONG_WEB}, {CONG_AGENT} }} ip saddr != {{ {MANG_NOI_BO4} }} drop
    meta nfproto ipv6 tcp dport {{ {CONG_WEB}, {CONG_AGENT} }} ip6 saddr != {{ {MANG_NOI_BO6} }} drop
  }}
  chain input {{
    type filter hook input priority 0; policy accept;
    iifname != "lo" meta l4proto {{ tcp, udp }} th dport {{ {tat_ca} }} ct state new drop
  }}
  chain output {{
    type filter hook output priority 0; policy accept;
    {cg} fib daddr type {{ broadcast, multicast }} drop
{dns}    {cg} fib daddr type local ct state new meta l4proto tcp th dport != {{ {noi_bo_slice} }} reject with tcp reset
    {cg} fib daddr type local ct state new meta l4proto udp reject
    tcp dport {CONG_GOC} fib daddr type local meta skuid != {{ 0, {uid} }} socket cgroupv2 level 1 != "{SLICE}" reject with tcp reset
    tcp dport {CONG_PG} fib daddr type local meta skuid != 0 socket cgroupv2 level 1 != "{SLICE}" reject with tcp reset
  }}
}}
"""


def nap_tuong_lua():
    try:
        r = subprocess.run(["nft", "-f", "-"], input=nft_luat(W._uid_nginx()), capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError, KeyError, ValueError) as e:
        return False, str(e)
    return r.returncode == 0, (r.stderr or r.stdout).strip()[-300:]


def go_tuong_lua():
    try:
        r = subprocess.run(["nft", "delete", "table", "inet", BANG_NFT], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    return (r.returncode == 0 or "No such file" in (r.stderr or "")), (r.stderr or "").strip()[-150:]


# ------------------------------------------------------------------------------------------------- container
def _gioi_han(mb):
    return "mem_limit: %dm\n    memswap_limit: %dm\n" % (mb, mb)


def compose():
    lon = dir_du_lieu_lon()
    d = dir_du_lieu()
    chung = '''    network_mode: host
    cgroup_parent: %s
    restart: "no"          # Console bat lai (sau khi nap nft), khong de Docker tu chay
    security_opt: ["no-new-privileges:true"]
    logging: {driver: json-file, options: {max-size: "20m", max-file: "3"}}
''' % SLICE
    db_env = f"POSTGRES_USER: zabbix\n      POSTGRES_DB: zabbix\n      PGPORT: \"{CONG_PG}\"\n      POSTGRES_INITDB_ARGS: \"--auth-host=scram-sha-256 --auth-local=trust\""          # initdb mac dinh: 127.0.0.1 = trust; host network thi loopback la cua CA MAY. Chi ap cho CSDL tao moi
    zbx_db = f"POSTGRES_USER: zabbix\n      POSTGRES_DB: zabbix\n      DB_SERVER_HOST: 127.0.0.1\n      DB_SERVER_PORT: \"{CONG_PG}\""
    return f"""# Console System - Zabbix {PHIEN_BAN}. Tao tu dong boi core/zabbix.py, KHONG sua tay. Bi mat nam trong zabbix.env (0600), khong o day.
name: {DU_AN}
services:
  db:
    image: {ANH["db"]}
{chung}    cap_drop: [ALL]
    cap_add: [CHOWN, SETUID, SETGID, FOWNER, DAC_OVERRIDE]
    {_gioi_han(640)}    env_file: [zabbix.env]
    environment:
      {db_env}
    command: ["postgres", "-c", "listen_addresses=127.0.0.1", "-c", "port={CONG_PG}", "-c", "shared_buffers=128MB", "-c", "max_connections=60"]
    stop_grace_period: 60s
    healthcheck: {{test: ["CMD-SHELL", "pg_isready -h 127.0.0.1 -p {CONG_PG} -U zabbix"], interval: 5s, timeout: 5s, retries: 30}}
    volumes:
      - {lon}/pg:/var/lib/postgresql/data
      - /etc/localtime:/etc/localtime:ro
  server:
    image: {ANH["server"]}
{chung}    cap_drop: [ALL]
    {_gioi_han(448)}    env_file: [zabbix.env]
    environment:
      {zbx_db}
      ZBX_ENABLEGLOBALSCRIPTS: "0"          # khong chay duoc lenh (ping, traceroute...) tren may chu Zabbix: lop thu hai ben canh vai tro
      ZBX_CACHESIZE: 32M
      ZBX_ALLOWSOFTWAREUPDATECHECK: "0"     # nang ban la viec cua Console; khong goi ra Internet
    stop_grace_period: 30s
    volumes:
      - /etc/localtime:/etc/localtime:ro
  web:
    image: {ANH["web"]}
{chung}    cap_drop: [ALL]
    {_gioi_han(320)}    env_file: [zabbix.env]
    environment:
      {zbx_db}
      ZBX_SERVER_HOST: 127.0.0.1
      ZBX_SERVER_PORT: "{CONG_AGENT}"
      PHP_TZ: ${{CS_ZBX_TZ:-Asia/Ho_Chi_Minh}}
    healthcheck: {{disable: true}}          # phep kiem trong anh hoi cong 8080 (khong dung): luon bao unhealthy. Vong canh cua Console lo viec nay
    volumes:
      - {d}/web/nginx.conf:/etc/zabbix/nginx.conf:ro
      - {d}/web/fastcgi_params:/etc/nginx/fastcgi_params:ro
      - {d}/web/gate-secret.conf:/etc/nginx/gate-secret.conf:ro
      - /etc/localtime:/etc/localtime:ro
  agent:
    image: {ANH["agent"]}
{chung}    pid: host
    cap_drop: [ALL]
    {_gioi_han(160)}    environment:
      ZBX_HOSTNAME: ${{CS_ZBX_TEN_MAY:-console-may-chu}}
      ZBX_SERVER_HOST: 127.0.0.1          # mac dinh cua anh la "zabbix-server" (khong co that)
      ZBX_SERVER_PORT: "{CONG_AGENT}"
      ZBX_PASSIVE_ALLOW: "false"
      ZBX_TLSCONNECT: psk          # 10051 mo ra LAN: moi agent (ke ca agent nay) dung PSK rieng
      ZBX_TLSACCEPT: psk
      ZBX_TLSPSKIDENTITY: {DINH_DANH_PSK_CONSOLE}
      ZBX_TLSPSKFILE: psk.key          # trong /var/lib/zabbix/enc
    volumes:
      - {d}/agent/psk.key:/var/lib/zabbix/enc/psk.key:ro
      - /:/hostfs:ro
"""


_FASTCGI = """fastcgi_param  QUERY_STRING       $query_string;
fastcgi_param  REQUEST_METHOD     $request_method;
fastcgi_param  CONTENT_TYPE       $content_type;
fastcgi_param  CONTENT_LENGTH     $content_length;
fastcgi_param  SCRIPT_NAME        $fastcgi_script_name;
fastcgi_param  REQUEST_URI        $request_uri;
fastcgi_param  DOCUMENT_URI       $document_uri;
fastcgi_param  DOCUMENT_ROOT      $document_root;
fastcgi_param  SERVER_PROTOCOL    $server_protocol;
fastcgi_param  REQUEST_SCHEME     $scheme;
fastcgi_param  HTTPS              on;
fastcgi_param  GATEWAY_INTERFACE  CGI/1.1;
fastcgi_param  SERVER_SOFTWARE    nginx/$nginx_version;
fastcgi_param  REMOTE_ADDR        $remote_addr;
fastcgi_param  REMOTE_PORT        $remote_port;
fastcgi_param  SERVER_ADDR        $server_addr;
fastcgi_param  SERVER_PORT        $server_port;
fastcgi_param  SERVER_NAME        $server_name;
fastcgi_param  REDIRECT_STATUS    200;
fastcgi_param  REMOTE_USER        $http_x_remote_user;
"""


def web_nginx_goc():
    """Server{} cua web Zabbix: nghe loopback, KHONG co ma bi mat dung thi 403 (chong di thang gia header). Ten nguoi dung chi tin khi qua kiem do."""
    return f"""# Console System - tao tu dong, khong sua tay
server {{
    listen 127.0.0.1:{CONG_GOC};
    include /etc/nginx/includes/real-ip.conf;
    include /etc/nginx/gate-secret.conf;
    if ($http_x_gate_secret != $gate_secret) {{ return 403; }}
    include /etc/nginx/includes/server-common.conf;
}}
"""


def _ghi_tep_web():
    """Tep gan vao container web. Ma bi mat: 0600, chu so 1997 (nguoi dung zabbix trong anh) de nginx trong container doc duoc."""
    w = os.path.join(dir_du_lieu(), "web")
    os.makedirs(w, mode=0o755, exist_ok=True)
    ghi_nguyen_tu(os.path.join(w, "nginx.conf"), web_nginx_goc().encode(), 0o644)
    ghi_nguyen_tu(os.path.join(w, "fastcgi_params"), _FASTCGI.encode(), 0o644)
    p = os.path.join(w, "gate-secret.conf")
    ghi_nguyen_tu(p, ('set $gate_secret "%s";\n' % bi_mat_cong()).encode(), 0o600)
    os.chown(p, 1997, 1997)
    a = os.path.join(dir_du_lieu(), "agent")
    os.makedirs(a, mode=0o755, exist_ok=True)
    k = os.path.join(a, "psk.key")
    ghi_nguyen_tu(k, (khoa_agent_console() + "\n").encode(), 0o600)
    os.chown(k, 1997, 1997)          # nguoi dung zabbix trong anh agent2 (kiem tren Docker that)
    ghi_nguyen_tu(os.path.join(dir_du_lieu(), "zabbix.env"),
                  ("POSTGRES_PASSWORD=%s\n" % mat_khau_pg()).encode(), 0o600)
    return True, ""


def _lenh_compose(args):
    base = ["docker", "compose"] if not shutil.which("docker-compose") else ["docker-compose"]
    return base + ["-p", DU_AN, "-f", _tep_compose()] + list(args)


def _tep_compose():
    return os.path.join(dir_du_lieu(), "docker-compose.yml")


def _dang_chay(kieu="web"):
    r = W._chay(["docker", "inspect", "-f", "{{.State.Running}}", container(kieu)], timeout=30)
    return r.returncode == 0 and r.stdout.strip() == "true"


def may_chu_nghe():
    """Tien trinh zabbix_server da len han (nang CSDL xong moi mo cong). Web/API tra loi duoc ca khi may chu chet, nen phai hoi rieng."""
    try:
        with socket.create_connection(("127.0.0.1", CONG_AGENT), timeout=3):
            return True
    except OSError:
        return False


def _tat_ca_chay():
    return all(_dang_chay(k) for k in HAU_TO)


def _compose_doi():
    try:
        with open(_tep_compose(), encoding="utf-8") as f:
            return f.read() != compose()
    except OSError:
        return True


def _co_anh():
    return bool(shutil.which("docker")) and all(W._chay(["docker", "image", "inspect", "-f", "ok", a], timeout=20).returncode == 0 for a in ANH.values())


def _keo_anh():
    for a in ANH.values():
        if W._chay(["docker", "image", "inspect", "-f", "ok", a], timeout=20).returncode == 0:
            continue
        r = W._chay(["docker", "pull", "-q", a], timeout=3600)
        if r.returncode != 0:
            return False, (r.stderr or r.stdout)[-300:]
    return True, ""


def _compose_chay(*args, han=1800):
    return W._chay(_lenh_compose(list(args)), timeout=han, env=dict(os.environ, CS_ZBX_TEN_MAY=_ten_may()))


def _co_du_lieu():
    return os.path.isdir(os.path.join(dir_du_lieu_lon(), "pg")) and bool(os.listdir(os.path.join(dir_du_lieu_lon(), "pg")))


def _quen_tick_neu_moi():
    """Sap tao CSDL moi (chua co du lieu): bo tick nhom may cu trong Role Management. Loi -> khong len (thua hon mo nham quyen)."""
    from consolesystem.core import nguoidung as ND
    if _co_du_lieu():
        return True, ""
    try:
        ND.quen_nhom_zabbix()
        return True, ""
    except (OSError, ND.LoiNguoiDung) as e:
        return False, "Không bỏ được quyền xem nhóm máy cũ: %s" % e


def _len():
    """Dua Zabbix len: chua chay -> viet tep + 'up -d'; doi ban (anh moi) khi da co du lieu -> NANG CAP co sao luu va lui ban; roi dong bo co so (API, quyen). Tra (ok, loi)."""
    from consolesystem.core import zabbix_quyen as ZQ
    if not shutil.which("docker"):
        return False, "Máy chưa có Docker: tắt Zabbix rồi bật lại để cài."
    if _compose_doi() or not _tat_ca_chay():
        ok, tb = _keo_anh()
        if not ok:
            return False, "Không tải được ảnh Zabbix: " + tb
        _dat_san_sang(False)
        if os.path.exists(FILE_KHOI_PHUC):
            return _khoi_phuc_csdl()
        if os.path.isdir(os.path.join(dir_du_lieu_lon(), "pg.cu")):          # mat dien giua luc lui ban: pg.cu la ban GOC (xoa ngay khi ban moi da chay tot), pg la ban do => tra ban goc truoc khi len
            _dung_container()
            _doi_thu_muc_pg("tra")
        if _co_du_lieu() and os.path.exists(_tep_compose()) and _compose_doi():
            return _nang_cap()
        ok, tb = _quen_tick_neu_moi()
        if ok:
            ok, tb = _ghi_tep_web()
        if not ok:
            return False, tb
        ghi_nguyen_tu(_tep_compose(), compose().encode(), 0o600)
        r = _compose_chay("up", "-d")
        if r.returncode != 0:
            return False, (r.stderr or r.stdout)[-300:]
    return ZQ.cho_va_dong_bo(HAN_KHOE)


# ------------------------------------------------------------------------------------------------- sao luu / khoi phuc / nang cap
FILE_KHOI_PHUC = os.path.join(DD.GOC, "zabbix-du-lieu", "khoi-phuc")          # tren dia, khong o /run: mat dien giua chung thi lan sau nap TIEP. Dat luc khoi phuc sao luu: lan len ke tiep nap lai CSDL tu data/zabbix/zabbix.dump
TEN_DUMP = "zabbix.dump"


def _dump(ra):
    """pg_dump -Fc (dang chay, khong dung dich vu) ra tep `ra` (0600). Tra (ok, loi)."""
    tam = ra + ".tmp"
    try:
        fd = os.open(tam, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            r = subprocess.run(_pg("pg_dump", "-Fc", "zabbix"), stdout=f, stderr=subprocess.PIPE, timeout=1800)
        if r.returncode != 0:
            raise OSError(r.stderr.decode("utf-8", "replace")[-200:])
        os.replace(tam, ra)
        return True, ""
    except (OSError, subprocess.SubprocessError) as e:
        with contextlib.suppress(OSError):
            os.remove(tam)
        return False, "Không sao lưu được CSDL Zabbix: %s" % e


def chup_cho_sao_luu(ra):
    """Cho goi sao luu cua Console: True = da ghi `ra`; False = Zabbix dang tat (khong co gi de chup). Dang bat ma chup loi/chua san sang -> OSError (goi sao luu PHAI loi, khong duoc im lang thieu CSDL)."""
    if not dang_bat():
        return False
    if not san_sang():
        raise OSError("Zabbix đang khởi động, chưa sao lưu được CSDL: đợi vài phút rồi làm lại, hoặc tắt Zabbix trước.")
    ok, tb = _dump(ra)
    if not ok:
        raise OSError(tb)
    return True


def _nap_dump(tep):
    """Nap tep dump vao CSDL TRONG (db da len). Tra (ok, loi)."""
    with open(tep, "rb") as f:
        r = subprocess.run(_pg("pg_restore", "--no-owner", "--exit-on-error", "-d", "zabbix"), stdin=f, capture_output=True, timeout=1800)
    return r.returncode == 0, r.stderr.decode("utf-8", "replace")[-300:]


def _cho_db(han=120):
    het = time.monotonic() + han
    while time.monotonic() < het:
        if W._chay(_pg("pg_isready")).returncode == 0:
            return True
        time.sleep(2)
    return False


def _doi_thu_muc_pg(huong):
    """huong='cat': pg -> pg.cu, tao pg moi (rong). huong='tra': xoa pg, pg.cu -> pg. huong='bo': xoa pg.cu."""
    pg, cu = os.path.join(dir_du_lieu_lon(), "pg"), os.path.join(dir_du_lieu_lon(), "pg.cu")
    if huong == "cat":
        if os.path.isdir(cu):          # con sot tu lan lam do (Console chet giua chung): pg.cu la ban GOC, giu; pg hien tai la ban do
            shutil.rmtree(pg, ignore_errors=True)
        else:
            os.replace(pg, cu)
        os.makedirs(pg, mode=0o700, exist_ok=True)
    elif huong == "tra":
        shutil.rmtree(pg, ignore_errors=True)
        if os.path.isdir(cu):
            os.replace(cu, pg)
    else:
        shutil.rmtree(cu, ignore_errors=True)


def _dung_va_nap(compose_ban, tep_dump):
    """Dung het, dua CSDL ve rong, len db, nap dump, len het. Tra (ok, loi). Dung cho khoi phuc va lui ban."""
    from consolesystem.core import zabbix_quyen as ZQ
    _dung_container()
    _doi_thu_muc_pg("cat")
    ghi_nguyen_tu(_tep_compose(), compose_ban.encode(), 0o600)
    r = _compose_chay("up", "-d", "db")
    if r.returncode != 0 or not _cho_db():
        return False, "PostgreSQL không lên: " + (r.stderr or r.stdout)[-200:]
    ok, tb = _nap_dump(tep_dump)
    if not ok:
        return False, "Không nạp được dữ liệu Zabbix: " + tb
    r = _compose_chay("up", "-d")
    if r.returncode != 0:
        return False, (r.stderr or r.stdout)[-300:]
    return ZQ.cho_va_dong_bo(HAN_KHOE)


def _khoi_phuc_csdl():
    """Sau khoi phuc sao luu Console: nap CSDL tu goi. Loi -> tra du lieu cu (pg.cu), khong de may khong co gi."""
    tep = os.path.join(dir_du_lieu(), TEN_DUMP)
    if not os.path.isfile(tep):
        with contextlib.suppress(OSError):
            os.remove(FILE_KHOI_PHUC)
        ok, tb = _quen_tick_neu_moi()
        if ok:
            ok, tb = _ghi_tep_web()          # goi cu khong co CSDL: giu du lieu dang co, chi dung lai tep cau hinh
        if ok:
            ghi_nguyen_tu(_tep_compose(), compose().encode(), 0o600)
            r = _compose_chay("up", "-d")
            ok, tb = r.returncode == 0, (r.stderr or r.stdout)[-300:]
        from consolesystem.core import zabbix_quyen as ZQ
        return (ZQ.cho_va_dong_bo(HAN_KHOE) if ok else (False, tb))
    ok, tb = _ghi_tep_web()
    if ok:
        ok, tb = _dung_va_nap(compose(), tep)
    if ok:
        _doi_thu_muc_pg("bo")
        try:
            os.remove(tep)          # xoa dump: lan sau khong the nap de len du lieu dang song
        except OSError as e:
            return False, "Khôi phục xong nhưng không xóa được %s (%s): xóa tay trước khi khởi động lại Console." % (tep, e)
        with contextlib.suppress(OSError):
            os.remove(FILE_KHOI_PHUC)
        return True, ""
    _dung_container()
    _doi_thu_muc_pg("tra")
    with contextlib.suppress(OSError):
        os.remove(FILE_KHOI_PHUC)
    return False, "Khôi phục Zabbix lỗi, đã giữ dữ liệu cũ: " + tb


def _nang_cap():
    """Doi anh: SAO LUU truoc, doi anh (may chu/web truoc, agent sau), kiem. Loi -> tra ban va du lieu cu. Tra (ok, loi)."""
    from consolesystem.core import zabbix_quyen as ZQ
    dump = os.path.join(dir_du_lieu_lon(), "truoc-nang-cap.dump")          # ngoai data/: khong lot vao goi sao luu
    if not _dang_chay("db"):          # Console len ban moi luc Zabbix dang tat, hoac may vua khoi dong: len CSDL bang cau hinh CU (tep tren dia) de sao luu
        _compose_chay("up", "-d", "db")
    ok, tb = _dump(dump) if _cho_db() else (False, "CSDL Zabbix không chạy để sao lưu trước khi nâng cấp.")
    if not ok:
        return False, "Không nâng cấp: " + tb          # khong sao luu duoc thi KHONG dong vao ban dang chay
    try:
        with open(_tep_compose(), encoding="utf-8") as f:
            compose_cu = f.read()
    except OSError:
        return False, "Không đọc được cấu hình cũ."
    ok, tb = _ghi_tep_web()
    if ok:
        ghi_nguyen_tu(_tep_compose(), compose().encode(), 0o600)
        r = _compose_chay("up", "-d", "db", "server", "web")
        ok, tb = r.returncode == 0, (r.stderr or r.stdout)[-300:]
    if ok:
        ok, tb = ZQ.cho_va_dong_bo(HAN_KHOE)
    if ok:
        r = _compose_chay("up", "-d", "agent")          # agent sau cung: may chu luon nang truoc
        ok, tb = r.returncode == 0, (r.stderr or r.stdout)[-300:]
    if ok:
        with contextlib.suppress(OSError):
            os.remove(dump)
        return True, ""
    ok2, tb2 = _dung_va_nap(compose_cu, dump)          # LUI BAN: anh cu + du lieu truoc nang cap
    if ok2:
        _doi_thu_muc_pg("bo")
        with contextlib.suppress(OSError):
            os.remove(dump)          # du lieu da ve dung ban nay; de lai thi moi goi sao luu (chup ca data/) chep them mot ban CSDL day du
        return False, "Nâng cấp Zabbix lỗi (%s). Đã trả lại bản cũ và dữ liệu cũ." % tb[:200]
    _dung_container()
    _doi_thu_muc_pg("tra")
    return False, "Nâng cấp Zabbix lỗi (%s) và lùi bản cũng lỗi (%s). Dữ liệu cũ còn nguyên; bản sao lưu: %s" % (tb[:150], tb2[:150], dump)


def sau_khoi_phuc(nap_lai=True):
    """Console vua khoi phuc sao luu: nap lai CSDL Zabbix o lan len ke tiep (nap_lai=False khi khoi phuc THAT BAI va du lieu cu con nguyen), tai tao nginx/nft. Tra danh sach thong bao."""
    try:
        if os.geteuid() != 0:
            return []
        with contextlib.suppress(OSError):
            os.remove(FILE_TAM_DUNG)
        if dang_bat():
            if nap_lai:
                ghi_nguyen_tu(FILE_KHOI_PHUC, b"1", 0o600)
            from consolesystem.core import zabbix_quyen as ZQ
            ZQ.xoa_nho()
            khoi_dong()
            return ["Zabbix: đang nạp lại dữ liệu từ bản sao lưu" if nap_lai else "Zabbix: khởi động lại với dữ liệu cũ"]
    except (OSError, subprocess.SubprocessError) as e:
        return ["Zabbix: lỗi khi khởi động lại: %s" % e]
    return []


def truoc_khoi_phuc():
    """Dung Zabbix truoc khi thay data/ (vong canh dung theo)."""
    try:
        if os.geteuid() == 0 and dang_bat():
            ghi_nguyen_tu(FILE_TAM_DUNG, b"1", 0o600)
            if W._KHOA_JOB.acquire(timeout=HAN_KHOE + 60):
                W._KHOA_JOB.release()
            _dat_san_sang(False)
            _dung_container()
    except (OSError, subprocess.SubprocessError) as e:
        _bo_qua(e, "zabbix.truoc_khoi_phuc")


def _ten_may():
    import socket
    t = re.sub(r"[^A-Za-z0-9_.-]", "-", socket.gethostname())[:60]
    return t or "console-may-chu"


# ------------------------------------------------------------------------------------------------- nginx
def nginx_conf(ssl_dong, ma_bi_mat=None):
    for d in ssl_dong:
        if not re.fullmatch(r"ssl_[a-z_]+\s+[^;{}\s]+(\s+[^;{}\s]+)*;", d):
            raise ValueError("dong ssl khong hop le")
    ma = ma_bi_mat or bi_mat_cong()
    if not re.fullmatch(r"[0-9a-f]{64}", ma):
        raise ValueError("ma bi mat khong hop le")
    ssl = "".join("    %s\n" % d for d in ssl_dong)
    cha = "frame-ancestors https://$host http://$host"
    dn = ('<!doctype html><meta charset=utf-8><title>Zabbix</title><body style="font-family:sans-serif;margin:2em">Phiên Console đã hết hạn hoặc chưa đăng nhập. '
          '<a target="_top" href="https://$host/login">Đăng nhập Console</a> rồi mở lại mục Zabbix.</body>')
    trang = lambda ten, ma_, kieu, nd: (f"    location @{ten} {{ default_type \"{kieu}; charset=utf-8\"; add_header Cache-Control \"no-store\" always; "      # noqa: E731
                                        f"add_header Content-Security-Policy \"{cha}\" always; return {ma_} '{nd}'; }}\n")
    return f"""# Console System - Zabbix o NGUON RIENG (cong {CONG_WEB}). Tao tu dong boi core/zabbix.py - KHONG sua tay.
# Chan dang nhap bang mat khau cua Zabbix (form, GET co name/password/enter, API) va moi duong khac vao thang Zabbix
map "$request_method:$uri:$args" $cs_zb_chan {{
    default 0;
    # "/" cung la trang dang nhap: nginx trong anh Zabbix tu doi "/" thanh /index.php, nen "/?name=..&password=.." hay POST "/" di vong qua chan neu chi chan /index.php (RA bao mat)
    "~^(?!GET:|HEAD:)[A-Z]+:(/index\\.php|/):" 1;
    "~*^(GET|HEAD):(/index\\.php|/):(((request|reconnect)=[^&;]*)(&|$))*$" 0;          # DANH SACH CHO PHEP: chi 2 tham so hop le khi da co phien (request = trang quay lai; reconnect)
    "~*^[A-Z]+:(/index\\.php|/:)" 1;          # moi thu khac vao trang dang nhap (name/password/enter ma hoa kieu gi cung bi chan). Lop chinh la mat khau cac tai khoan Zabbix deu ngau nhien va khong ai biet
    "~*^[A-Z]+:/api_jsonrpc\\.php" 1;
    "~*^[A-Z]+:/(setup|conf/)" 1;
}}
# CHI cookie zbx_session DAU TIEN di tiep (khong chuyen cookie phien Console, khong chuyen hai zbx_session: PHP lay cai CUOI, Console kiem cai DAU). Console kiem dung chuoi nay (X-CS-Zb-Cookie)
map $http_cookie $cs_zb_ck {{
    default "";
    "~(?:^|;)\\s*zbx_session=(?<cs_zs>[^;\\s]*)" "zbx_session=$cs_zs";
}}
map $cs_zb_khop $cs_zb_cookie {{
    "1" $cs_zb_ck;
    default "";          # cookie phien Zabbix cua NGUOI TRUOC: khong chuyen sang Zabbix, Zabbix dang nhap lai dung nguoi hien tai
}}
server {{
    listen {CONG_WEB} ssl;
    listen [::]:{CONG_WEB} ssl;
{ssl}    server_name _;
    set $cs_ori "";
    if ($cs_origin_host != "") {{ set $cs_ori 1; }}
    if ($cs_origin_host = $http_host) {{ set $cs_ori ""; }}
    if ($cs_ori) {{ return 403; }}
    if ($cs_zb_chan) {{ return 403; }}
    client_max_body_size 8m;
    absolute_redirect off;
    location = /_cs_zb_auth {{
        internal;
        proxy_pass              http://127.0.0.1:5000/_auth-zabbix;
        proxy_pass_request_body off;
        proxy_set_header        Content-Length "";
        proxy_set_header        X-Forwarded-Proto $scheme;
        proxy_set_header        X-Real-IP $remote_addr;
        proxy_set_header        X-Forwarded-For $remote_addr;
        proxy_set_header        X-ConsolePi-Local "";
        proxy_set_header        X-CS-Uri $request_uri;
        proxy_set_header        X-CS-Method $request_method;
        proxy_set_header        X-CS-Zb-Cookie $cs_zb_ck;
    }}
{trang("cs_zb_dn", 401, "text/html", dn)}{trang("cs_zb_cam", 403, "text/plain", "Tài khoản này không được mở Zabbix (chưa được cấp quyền, chưa được cấp nhóm máy, hoặc chưa bật xác thực hai lớp).")}{trang("cs_zb_loi", 503, "text/plain", "Zabbix đang khởi động hoặc không đồng bộ được quyền. Tải lại sau khoảng 30 giây; nếu vẫn lỗi hãy báo quản trị viên.")}    location / {{
        auth_request /_cs_zb_auth;
        auth_request_set $cs_zb_user $upstream_http_x_cs_zb_user;
        auth_request_set $cs_zb_khop $upstream_http_x_cs_zb_khop;
        error_page 401 = @cs_zb_dn;
        error_page 403 = @cs_zb_cam;
        error_page 500 502 503 504 = @cs_zb_loi;
        proxy_pass http://127.0.0.1:{CONG_GOC};
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_set_header Host $http_host;
        proxy_set_header Authorization "";
        proxy_set_header Cookie $cs_zb_cookie;
        proxy_set_header X-Remote-User $cs_zb_user;
        proxy_set_header X-Gate-Secret {ma};
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_hide_header Content-Security-Policy;
        proxy_hide_header X-Frame-Options;
        add_header Content-Security-Policy "{cha}" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header Referrer-Policy "same-origin" always;
        proxy_read_timeout 600s;
    }}
}}
"""


def _go_nginx():
    try:
        os.remove(FILE_NGINX)
    except FileNotFoundError:
        pass
    except OSError:
        return False
    return True


def _ghi_nginx():
    """Ghi conf + nginx -t + nap lai + kiem cong that su nghe; loi -> go conf (Console van chay)."""
    try:
        os.makedirs(W.DIR_NGINX, mode=0o755, exist_ok=True)
        ghi_nguyen_tu(FILE_NGINX, nginx_conf(W.ssl_cua_console()).encode(), 0o600)          # co ma bi mat: chi root doc
    except FileNotFoundError:
        return False, "HTTPS của Console chưa bật (không thấy chứng chỉ để dùng cho cổng %d)." % CONG_WEB
    except (OSError, ValueError) as e:
        return False, "Không ghi được %s: %s" % (FILE_NGINX, e)
    for lenh in (["nginx", "-t"], ["systemctl", "reload", "nginx"]):
        r = W._chay(lenh)
        if r.returncode != 0:
            _go_nginx()
            W._chay(["systemctl", "reload", "nginx"])
            return False, "Cấu hình nginx cho Zabbix bị lỗi, đã gỡ: " + (r.stderr or r.stdout)[-300:]
    if not W._cong_nghe(CONG_WEB):
        _go_nginx()
        W._chay(["systemctl", "reload", "nginx"])
        return False, "nginx đã nạp lại nhưng cổng %d KHÔNG mở (có thể đang bị chương trình khác dùng). Đã gỡ cấu hình Zabbix." % CONG_WEB
    return True, ""


# ------------------------------------------------------------------------------------------------- dieu kien bat
def meminfo_kb(ten, meminfo=None):
    m = re.search(r"^%s:\s+(\d+)\s*kB" % ten, meminfo if meminfo is not None else W._meminfo(), re.M)
    return int(m.group(1)) if m else 0


def dieu_kien(may=None, meminfo=None, o_trong=None, cong_ban=None):
    """Ly do KHONG bat duoc (rong = duoc). Tham so de test. CHAN (khong chi canh bao): Pi/arm64, thieu RAM, thieu o, cong bi chiem, thieu HTTPS."""
    ly = []
    if (may or platform.machine()) not in ("x86_64", "amd64"):
        return ["Zabbix không cài được trên Raspberry Pi (máy arm64): chỉ chạy trên máy x86-64."]
    tong, trong = meminfo_kb("MemTotal", meminfo), meminfo_kb("MemAvailable", meminfo)
    if tong < RAM_TOI_THIEU_KB:
        ly.append("Máy cần từ 4 GB RAM để chạy Zabbix (máy này có %.1f GB)." % (tong / 1048576))
    elif trong < RAM_TRONG_TOI_THIEU_KB:
        ly.append("RAM còn trống chỉ %d MB, cần ít nhất %d MB để bật Zabbix: tắt bớt dịch vụ khác rồi thử lại." % (trong // 1024, RAM_TRONG_TOI_THIEU_KB // 1024))
    try:
        with open(W.FILE_NGINX_CHINH, encoding="utf-8") as f:
            if W.DIR_NGINX + "/*.http" not in f.read():
                ly.append("Cấu hình nginx của Console là bản cũ: cập nhật Console rồi bật lại.")
        W.ssl_cua_console()
    except (OSError, ValueError):
        ly.append("HTTPS của Console chưa bật: Zabbix dùng chung chứng chỉ đó (cổng %d)." % CONG_WEB)
    if dang_bat():
        return ly
    free = o_trong if o_trong is not None else shutil.disk_usage(next(p for p in ("/var/lib/docker", "/var/lib", "/") if os.path.isdir(p))).free
    if free < O_TRONG_TOI_THIEU:
        ly.append("Ổ đĩa cần trống ít nhất %d GB để cài Zabbix (còn %.1f GB)." % (O_TRONG_TOI_THIEU // 1024 ** 3, free / 1024 ** 3))
    ban = [c for c in (CONG_WEB, CONG_AGENT) + CONG_LOC if (cong_ban or FG._cong_ban)(c)]
    if ban:
        ly.append("Cổng đang bị chương trình khác dùng: %s (kiểm: ss -ltnp)." % ", ".join(map(str, ban)))
    return ly


def canh_bao_o(free=None):
    """Chuoi canh bao som khi o dia chua du lieu Zabbix sap day (None = on)."""
    f = shutil.disk_usage(dir_du_lieu_lon() if os.path.isdir(dir_du_lieu_lon()) else "/").free if free is None else free
    if f < O_CANH_BAO:
        return "Ổ đĩa chứa dữ liệu Zabbix chỉ còn %.1f GB. Zabbix giữ số liệu chi tiết 90 ngày (khoảng 1 GB mỗi máy): hãy mở rộng ổ hoặc giảm số máy trước khi đầy." % (f / 1024 ** 3)
    return None


def _pg(chuong_trinh, *tham_so):
    """Lenh chay trong container PostgreSQL qua socket noi bo (khong mat khau tren dong lenh)."""
    return ["docker", "exec", "-i", container("db"), chuong_trinh, "-p", str(CONG_PG), "-U", "zabbix", *tham_so]


def phan_tich_db():
    """CSDL vua nap (lan dau, khoi phuc) chua co thong ke: PostgreSQL chon cach chay sai, mot truy van mat vai phut (thu that). Loi thi bo qua: chi cham hon."""
    try:
        W._chay(_pg("psql", "-d", "zabbix", "-qc", "ANALYZE"), timeout=300)
    except (OSError, subprocess.SubprocessError) as e:
        _bo_qua(e, "zabbix.phan_tich_db")


def dung_luong_db():
    """Byte CSDL Zabbix dang dung (pg_database_size), hoac None khi khong do duoc."""
    try:
        r = W._chay(_pg("psql", "-d", "zabbix", "-Atc", "select pg_database_size('zabbix')"), timeout=20)
        return int(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip().isdigit() else None
    except (OSError, subprocess.SubprocessError):
        return None


# ------------------------------------------------------------------------------------------------- bat / tat / go
def _chuan_bi_slice():
    ghi_nguyen_tu(FILE_SLICE, b"[Unit]\nDescription=Console System Zabbix containers\n[Slice]\nMemoryAccounting=yes\nMemoryMax=1536M\n", 0o644)
    for lenh in (["systemctl", "daemon-reload"], ["systemctl", "start", SLICE]):
        r = W._chay(lenh)
        if r.returncode != 0:
            return False, "%s lỗi: %s" % (" ".join(lenh), (r.stderr or r.stdout)[-200:])
    return True, ""


def _tao_thu_muc():
    for p in (dir_du_lieu(), os.path.join(dir_du_lieu(), "web"), dir_du_lieu_lon(), os.path.join(dir_du_lieu_lon(), "pg")):
        os.makedirs(p, mode=0o700, exist_ok=True)
    os.chmod(dir_du_lieu(), 0o700)
    return True, ""


def _buoc_bat():
    return W.buoc_docker("Zabbix") + [("Tạo thư mục và bí mật", _tao_thu_muc), ("Giới hạn bộ nhớ", _chuan_bi_slice), ("Nạp luật tường lửa riêng của Zabbix", nap_tuong_lua),
                                      ("Tải ảnh Zabbix (khoảng 1 GB)", _keo_anh), ("Khởi động Zabbix và đồng bộ quyền", _len), ("Mở đường vào (nginx)", _ghi_nginx)]


def bat_nen():
    if not W._KHOA_JOB.acquire(blocking=False):
        _ghi_tien_do("Bắt đầu", 0, True, False, "Đang có dịch vụ khác được bật hoặc cập nhật: đợi xong rồi bật lại.")
        return False
    nhan, pct = "Bắt đầu", 0
    try:
        ds = _buoc_bat()
        for i, (nhan, f) in enumerate(ds):          # noqa: B007
            pct = 100 * i // len(ds)
            _ghi_tien_do(nhan, pct)
            ok, tb = f()
            if not ok:
                raise RuntimeError(tb or "Lỗi không rõ")
        ghi_nguyen_tu(_f("zabbix.bat"), b"1\n", 0o644)
        _ghi_tien_do("Xong", 100, True, True, "Đã bật Zabbix.")
        _canh()
        return True
    except Exception as e:        # noqa: BLE001 - luong nen: don sach + bao loi, khong chet im
        with contextlib.suppress(Exception):
            _don()            # bat loi giua chung: don sach (giu du lieu da co), bat lai duoc
        with contextlib.suppress(Exception):
            _ghi_tien_do(nhan, pct, True, False, str(e) if isinstance(e, RuntimeError) else "%s: %s" % (type(e).__name__, e))
        return False
    finally:
        W._KHOA_JOB.release()


def bat():
    if os.geteuid() != 0:
        return False, "Cần chạy bằng root."
    ly = dieu_kien()          # chan o MAY CHU (khong chi an nut)
    if ly:
        return False, " ".join(ly)
    if W._KHOA_JOB.locked() or _tam_dung():
        return False, "Đang có việc khác chạy (bật hoặc cập nhật dịch vụ): đợi xong rồi thử lại."
    _ghi_tien_do("Bắt đầu", 0)
    threading.Thread(target=bat_nen, daemon=True).start()
    return True, "Đang bật Zabbix ở nền (vài phút tùy mạng)."


def _dung_container():
    if shutil.which("docker") and os.path.exists(_tep_compose()):
        W._chay(_lenh_compose(["down", "--remove-orphans"]), timeout=300, env=dict(os.environ, CS_ZBX_TEN_MAY=_ten_may()))
    if shutil.which("docker"):
        for k in HAU_TO:
            W._chay(["docker", "rm", "-f", container(k)], timeout=120)


def _don():
    """Go duong vao, dung container, go luat nft (chi khi container DA dung). GIU du lieu va bi mat. Tra (ok, thong bao)."""
    for ten in ("zabbix.bat", "zabbix.san-sang"):
        with contextlib.suppress(OSError):
            os.remove(_f(ten))
    co = os.path.exists(FILE_NGINX)
    if not _go_nginx():
        return False, "Không xóa được %s: đường vào Zabbix VẪN CÒN." % FILE_NGINX
    if co and W._chay(["systemctl", "reload", "nginx"]).returncode != 0:
        return False, "Đã xóa cấu hình nginx của Zabbix nhưng nginx KHÔNG nạp lại được (kiểm tra: nginx -t)."
    _dung_container()
    if shutil.which("docker") and any(_dang_chay(k) for k in HAU_TO):
        return False, "Đã gỡ đường vào Zabbix nhưng container CHƯA dừng được; giữ luật tường lửa."
    ok, tb = go_tuong_lua()
    return (True, "") if ok else (False, "Đã dừng Zabbix nhưng KHÔNG gỡ được luật tường lửa %s: %s" % (BANG_NFT, tb))


def tat():
    if os.geteuid() != 0:
        return False, "Cần chạy bằng root."
    if not W._KHOA_JOB.acquire(blocking=False):
        return False, "Đang có việc khác chạy (bật hoặc cập nhật dịch vụ): đợi xong rồi tắt."
    try:
        ok, tb = _don()
        return (True, "Đã tắt Zabbix (dữ liệu và cấu hình được giữ lại).") if ok else (False, tb)
    finally:
        W._KHOA_JOB.release()


def go_han():
    """GO HAN: tat roi xoa DUNG phan cua Zabbix (volume du lieu, cau hinh, bi mat, anh Zabbix da ghim). Khong dung toi Wazuh/Kuma/Camera/Docker cua nguoi dung. Tra (ok, thong bao)."""
    if os.geteuid() != 0:
        return False, "Cần chạy bằng root."
    if not W._KHOA_JOB.acquire(blocking=False):
        return False, "Đang có việc khác chạy (bật hoặc cập nhật dịch vụ): đợi xong rồi gỡ."
    try:
        ok, tb = _don()
        if not ok:
            return False, tb
        for p in (dir_du_lieu(), dir_du_lieu_lon()):
            if os.path.basename(p) in ("zabbix", "zabbix-du-lieu") and os.path.isdir(p):          # chi xoa dung thu muc cua Zabbix
                shutil.rmtree(p, ignore_errors=True)
        for ten in ("cong", "pg", "admin", "agent-psk"):
            for f in (os.path.join(DD.GOC, "secrets", "zabbix-" + ten), os.path.join(DD.GOC, "zabbix-" + ten)):
                with contextlib.suppress(OSError):
                    os.remove(f)
        for ten in ("zabbix-tien-do.json", "zabbix-nhom.json"):
            with contextlib.suppress(OSError):
                os.remove(_f(ten))
        with contextlib.suppress(OSError):
            os.remove(FILE_SLICE)
        W._chay(["systemctl", "daemon-reload"])
        if shutil.which("docker"):
            for a in ANH.values():
                W._chay(["docker", "image", "rm", a], timeout=120)
        from consolesystem.core import zabbix_quyen as ZQ
        ZQ.xoa_nho()
        return True, "Đã gỡ hẳn Zabbix (dữ liệu, cấu hình, ảnh). Dịch vụ khác không bị đụng tới."
    finally:
        W._KHOA_JOB.release()


def trang_thai():
    bat_ = dang_bat()
    return {"bat": bat_, "san_sang": san_sang(), "nginx_ok": os.path.isfile(FILE_NGINX), "dieu_kien": [] if bat_ else dieu_kien(), "tien_do": doc_tien_do(), "phien_ban": PHIEN_BAN,
            "pi": platform.machine() not in ("x86_64", "amd64"), "canh_bao_o": canh_bao_o() if bat_ else None, "db_byte": dung_luong_db() if bat_ and san_sang() else None}


# ------------------------------------------------------------------------------------------------- chay nen (canh)
_CANH = threading.Event()
FILE_TAM_DUNG = "/run/console-system-zabbix.tam-dung"          # dang khoi phuc sao luu / nang cap; het hieu luc sau 1 gio


def _tam_dung():
    try:
        return time.time() - os.stat(FILE_TAM_DUNG).st_mtime < 3600
    except OSError:
        return False


def _canh():
    if not _CANH.is_set():
        _CANH.set()
        threading.Thread(target=_vong_canh, daemon=True).start()


def _vong_canh():
    """Theo mau Camera: hong thi tu dung lai, gian dan toi 10 phut. Giu toi da LAN_TOI_DA lan lien tiep roi DUNG (de nguoi xu ly, khong quay vong vo han)."""
    cho, loi = 10, 0
    try:
        while dang_bat():
            time.sleep(cho)
            if _tam_dung() or not dang_bat() or not W._KHOA_JOB.acquire(blocking=False):
                continue
            try:
                if not _tam_dung() and dang_bat() and not (_tat_ca_chay() and san_sang()):
                    ok, tb = _len()
                    loi = 0 if ok else loi + 1
                    cho = 10 if ok else min(cho * 2, 600)
                    if not ok:
                        _bo_qua(RuntimeError(tb), "zabbix.canh")
                        if loi >= LAN_TOI_DA:
                            _ghi_tien_do("Tự dựng lại", 0, True, False, "Zabbix hỏng và tự dựng lại %d lần không được: đã dừng thử. Xem: docker logs %s. Tắt rồi bật lại để thử tiếp." % (LAN_TOI_DA, container("server")))
                            return
                else:
                    loi = 0
            except Exception as e:        # noqa: BLE001
                cho = min(cho * 2, 600)
                loi += 1
                _bo_qua(e, "zabbix.canh")
            finally:
                W._KHOA_JOB.release()
    finally:
        _CANH.clear()


LAN_TOI_DA = 8


def khoi_dong():
    """Luc Console khoi dong (sau frigate.khoi_dong): nft + nginx, roi vong canh dua container len. Khong bat thi don dau vet."""
    try:
        if os.geteuid() != 0 or os.environ.get("CONSOLE_PI_DATA"):
            return
        if not dang_bat():
            if not _go_nginx():
                _bo_qua(OSError("khong xoa duoc " + FILE_NGINX), "zabbix.khoi_dong")
            td = doc_tien_do()
            if not td.get("xong", True):          # Console/may khoi dong lai giua luc dang bat: don, khong de the ket mai o "dang xu ly"
                _don()
                _ghi_tien_do(td.get("buoc", ""), td.get("pct", 0), True, False, "Việc bật Zabbix bị gián đoạn (Console hoặc máy khởi động lại giữa chừng). Bấm Bật Zabbix để làm lại.")
            return
        for f in (_chuan_bi_slice, nap_tuong_lua, _ghi_nginx):
            ok, tb = f()
            if not ok:
                _bo_qua(RuntimeError(tb), "zabbix.khoi_dong")
                if f is not _ghi_nginx:
                    return
        if _compose_doi() or not _tat_ca_chay():
            _dat_san_sang(False)
        _canh()
    except Exception as e:        # noqa: BLE001
        _bo_qua(e, "zabbix.khoi_dong")


def ma_phien_ban_anh():
    """Dau van tay cua bo ban ghim (dung de biet 'doi anh' khi nang cap)."""
    return hashlib.sha256(json.dumps(ANH, sort_keys=True).encode()).hexdigest()[:16]
