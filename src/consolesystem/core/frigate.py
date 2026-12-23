# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Camera (Frigate NVR) trong "He thong dich vu": Docker host-network, chi nghe loopback, nguon rieng HTTPS cong 8447 (nginx auth_request toi Console MOI yeu cau).
Phan quyen: nhom vai tro Console tick camera -> moi TAP camera la mot vai Frigate ten = bam cua tap (cs_<bam>), khong bao gio sua nghia cua vai da tao.
Frigate goc MO TOANG khi vai la/trong ('viewer' = moi camera) nen: default_role = cs_khong (vai khong co camera nao), va /_auth-frigate chi cho vao khi /api/profile xac nhan dung vai + dung tap camera.
Thiet ke: cong-ty/THIET-KE-FRIGATE.md. Buoc Docker, job va khoa dung chung voi core/wazuh.py."""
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
import urllib.request

from consolesystem.core import duongdan as DD
from consolesystem.core import wazuh as W
from consolesystem.core.nhatky import bo_qua as _bo_qua
from consolesystem.core.store import ghi_nguyen_tu

CHUC_NANG = "camera"
PHIEN_BAN = "0.18.4"          # >= 0.18.4: ban truoc co lo vuot xac thuc / viewer chay lenh qua WebSocket
ANH = "ghcr.io/blakeblackshear/frigate:0.18.4@sha256:8fb6d291e58e6ace8bf597a88090b54a4227f01f52573f3c7aec421e3de9821b"
BANG_NFT = "console_frigate"
SLICE = "csfrigate.slice"     # khong dau "-" (xem core/wazuh.SLICE)
CONG_WEB = 8447               # nginx HTTPS, mo ra LAN
CONG_UI = 8971                # Frigate co kiem vai: chi nginx + root
CONG_NOI_BO = (5070, 5001, 5002, 8082, 1984, 8554, 8555)      # 5070 = cua quan tri KHONG xac thuc cua Frigate (mac dinh 5000, trung Console nen doi); con lai la API trong, go2rtc
VAI_KHONG = "cs_khong"        # vai mac dinh an toan: tro toi camera khong ton tai -> khong thay gi
VAI_QT = "admin"
CONTAINER = "console-frigate-frigate-1"
FILE_NGINX = os.path.join(W.DIR_NGINX, "frigate-nguon.http")
FILE_SLICE = "/etc/systemd/system/" + SLICE
RAM_TOI_THIEU_KB = 3_600_000
O_TRONG_TOI_THIEU = 12 * 1024 ** 3      # anh bung ra ~9 GB + goi tai ve
HAN_KHOE = 240
MAU_CAM = re.compile(r"[A-Za-z0-9_-]{1,64}")
CAM_TOI_DA = 200
_KHOA_VAI = threading.Lock()
_DA_XAC_NHAN = {}             # (moc cau hinh, vai) -> True
_CAU_HINH = {"moc": None, "luc": 0.0, "cam": None}


# ------------------------------------------------------------------------------------------------- duong dan, trang thai
def dir_du_lieu():
    """Cau hinh (0700: co mat khau RTSP): nam trong data/ -> co trong sao luu."""
    return os.path.join(DD.THU_MUC_DU_LIEU, "frigate")


def dir_du_lieu_lon():
    return os.path.join(DD.GOC, "frigate-du-lieu")


def _f(ten):
    return os.path.join(DD.THU_MUC_DU_LIEU, ten)


def dang_bat():
    return os.path.exists(_f("frigate.bat"))


def san_sang():
    return os.path.exists(_f("frigate.san-sang"))


def _dat_san_sang(co):
    if co:
        ghi_nguyen_tu(_f("frigate.san-sang"), b"1\n", 0o644)
    else:
        with contextlib.suppress(OSError):
            os.remove(_f("frigate.san-sang"))


def doc_tien_do():
    try:
        with open(_f("frigate-tien-do.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"buoc": "", "pct": 0, "xong": True, "ok": True, "tb": ""}


def _ghi_tien_do(buoc, pct, xong=False, ok=True, tb=""):
    ghi_nguyen_tu(_f("frigate-tien-do.json"), json.dumps({"buoc": buoc, "pct": pct, "xong": xong, "ok": ok, "tb": tb, "luc": int(time.time())}).encode(), 0o644)


def bi_mat():
    """Ma bi mat Console <-> Frigate (X-Proxy-Secret). Tao 1 lan, 0600."""
    f = os.path.join(DD.GOC, "secrets", "frigate") if DD.BO_CUC_MOI else os.path.join(DD.GOC, "frigate-secret")
    try:
        with open(f, encoding="ascii") as fh:
            v = fh.read().strip()
        if re.fullmatch(r"[0-9a-f]{64}", v):
            return v
    except FileNotFoundError:
        pass
    v = secrets.token_hex(32)
    os.makedirs(os.path.dirname(f), mode=0o700, exist_ok=True)
    ghi_nguyen_tu(f, v.encode(), 0o600)
    return v


# ------------------------------------------------------------------------------------------------- goi Frigate (loopback)
# Frigate chi chuyen mot so ten header co dinh toi cho kiem vai (proxy_trusted_headers.conf trong anh): phai dung Remote-User / Remote-Groups
def _goi(duong, vai=VAI_QT, method="GET", du_lieu=None, han=5):
    """Goi API Frigate qua cong co kiem vai. Tra JSON; loi -> nem OSError/ValueError."""
    r = urllib.request.Request("http://127.0.0.1:%d%s" % (CONG_UI, duong), method=method, data=json.dumps(du_lieu).encode() if du_lieu is not None else None,
                               headers={"X-Proxy-Secret": bi_mat(), "Remote-User": "console", "Remote-Groups": vai, "Content-Type": "application/json", "X-CSRF-TOKEN": "1"})
    with urllib.request.urlopen(r, timeout=han) as x:          # noqa: S310 - dia chi loopback co dinh
        return json.loads(x.read())


def _moc():
    """Dau thoi gian tep cau hinh: them/xoa camera, sua vai trong giao dien Frigate deu ghi tep nay."""
    try:
        return os.stat(os.path.join(dir_du_lieu(), "config", "config.yml")).st_mtime_ns
    except OSError:
        return None


def _luong_cua(cam, c):
    return {str(v) for v in ((c.get("live") or {}).get("streams") or {}).values()} | {cam}


def camera():
    """{id: {"ten": ten hien thi, "luong": {ten luong go2rtc}}} tu Frigate dang chay; nho 30 giay hoac toi khi tep cau hinh doi. Frigate khong tra loi -> nem loi."""
    moc = _moc()
    if _CAU_HINH["cam"] is not None and _CAU_HINH["moc"] == moc and time.monotonic() - _CAU_HINH["luc"] < 30:
        return _CAU_HINH["cam"]
    c = _goi("/api/config")
    cam = {k: {"ten": str(v.get("friendly_name") or k)[:80], "luong": _luong_cua(k, v)} for k, v in c["cameras"].items() if MAU_CAM.fullmatch(k)}
    _CAU_HINH.update(moc=moc, luc=time.monotonic(), cam=cam)
    return cam


def camera_da_biet():
    """Danh sach camera cho Role Management: tu Frigate, hoac ban nho gan nhat khi Frigate tat. Tra ([{id, ten}], dang doc duoc that)."""
    try:
        if not (dang_bat() and san_sang()):
            raise OSError("dang tat")
        ds = [{"id": k, "ten": v["ten"]} for k, v in sorted(camera().items(), key=lambda x: x[1]["ten"].casefold())]
        with contextlib.suppress(OSError):
            ghi_nguyen_tu(_f("frigate-camera.json"), json.dumps(ds).encode(), 0o644)
        return ds, True
    except (OSError, ValueError, KeyError, AttributeError):
        try:
            with open(_f("frigate-camera.json"), encoding="utf-8") as f:
                return [x for x in json.load(f) if MAU_CAM.fullmatch(x["id"])], False
        except (OSError, ValueError, KeyError, TypeError):
            return [], False


# ------------------------------------------------------------------------------------------------- quyen
def ten_vai(cams):
    return "cs_" + hashlib.sha256("\n".join(sorted(cams)).encode()).hexdigest()[:24]


def bao_dam_vai(cams):
    """Vai Frigate cho DUNG tap camera nay (khong rong). Chi tra ten khi Frigate xac nhan (/api/profile) dung vai do va khong thay gi ngoai tap; khong thi None (cua dong)."""
    cams = set(cams)
    vai = ten_vai(cams)
    if (_moc(), vai) in _DA_XAC_NHAN:
        return vai
    with _KHOA_VAI:
        def dung():
            p = _goi("/api/profile", vai)
            return p.get("role") == vai and set(p.get("allowed_cameras") or ()) <= cams
        if not dung():
            _goi("/api/config/set", method="PUT", du_lieu={"requires_restart": 0, "config_data": {"auth": {"roles": {vai: sorted(cams)}}}}, han=15)
            if not dung():
                return None
        if len(_DA_XAC_NHAN) > 500:
            _DA_XAC_NHAN.clear()
        _DA_XAC_NHAN[(_moc(), vai)] = True
        return vai


def camera_cho(n):
    """(ma, ten, tap camera | None = moi camera). FAIL-CLOSED, nhu core/wazuh.quyet_dinh_cong: 401 chua dang nhap, 403 khong quyen/chua 2 lop/khong co camera nao, 503 Frigate chua san sang."""
    if n is None or n.get("cuc_bo") or n.get("hong"):
        return 401, "", set()
    nc = n.get("nc")
    ten = str(n.get("ten") or "")
    if n.get("cai_mfa") or nc is None or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@-]{0,63}", ten):
        return 403, "", set()
    if not nc.super_admin and (nc.quyen.get(CHUC_NANG) != "toan" or not n.get("mfa_da_cai")):
        return 403, "", set()
    if not (dang_bat() and san_sang()):
        return 503, "", set()
    if nc.super_admin:
        return 200, ten, None
    from consolesystem.core import nguoidung as ND
    duoc = ND.camera_hieu_luc(n.get("uid")) & set(camera())
    return (200, ten, duoc) if duoc else (403, "", set())


_TINH = re.compile(r"/(?:|assets/[\w./-]+|fonts/[\w./-]+|locales/[\w./-]+|images/[\w./-]+|notifications-worker\.js|ws|api/(?:config|profile|profiles|stats|version))", re.A)
_CAM = re.compile(r"/(?:api/(?P<a>[\w-]+)/latest\.(?:webp|jpg|jpeg|png)|live/jsmpeg/(?P<b>[\w-]+))", re.A)
_LUONG = re.compile(r"/api/go2rtc/streams/([\w.-]+)", re.A)
_MSE = re.compile(r"/live/mse/api/ws\?src=([\w.-]+)", re.A)


def duong_duoc_phep(uri, method, cams):
    """Nguoi xem (khong phai Super Admin): DANH SACH CHO PHEP cac duong can cho xem truc tiep cua camera duoc cap. `uri` = $request_uri tho. Xem lai, tim kiem, xuat, cau hinh, nhat ky, WebRTC (cong 8555): chan."""
    duong, _, _q = uri.partition("?")
    if method != "GET" or "%" in duong or ".." in duong or "//" in duong or "\\" in duong:
        return False
    if _TINH.fullmatch(duong):
        return True
    m = _CAM.fullmatch(duong)
    if m:
        return (m["a"] or m["b"]) in cams
    m = _LUONG.fullmatch(duong) or _MSE.fullmatch(uri)
    if m:
        c = camera()
        return any(m[1] in c[x]["luong"] for x in cams if x in c)
    return False


def duong_cam_moi_nguoi(uri):
    """Ghi de cau hinh tho: mat khoa mang/dang nhap do Console quan -> Frigate quay ve cong 5000 (trung Console). Giao dien them/sua camera dung /api/config/set nen khong anh huong."""
    return "%" in uri.partition("?")[0] or re.match(r"/+api/+config/+save", uri) is not None


def quyet_dinh_cong(n, uri, method):
    """Tra (ma, ten, vai Frigate) cho nginx."""
    ma, ten, cams = camera_cho(n)
    if ma != 200:
        return ma, "", ""
    if duong_cam_moi_nguoi(uri):
        return 403, "", ""
    if cams is None:
        return 200, ten, VAI_QT
    if not duong_duoc_phep(uri, method, cams):
        return 403, "", ""
    vai = bao_dam_vai(cams)
    return (200, ten, vai) if vai else (503, "", "")


def cau_hinh_da_loc(cams):
    """/api/config cho nguoi xem: bo moi dau vet (ten, dia chi) cua camera khong duoc cap. cams=None (Super Admin) -> nguyen ban."""
    c = _goi("/api/config", han=15)
    if cams is None:
        return c
    c["cameras"] = {k: v for k, v in c["cameras"].items() if k in cams}
    for v in c["cameras"].values():
        v.pop("ffmpeg_cmds", None)
        if isinstance(v.get("ffmpeg"), dict):
            v["ffmpeg"]["inputs"] = []
        if isinstance(v.get("onvif"), dict):
            v["onvif"].update({k: "" for k, x in v["onvif"].items() if isinstance(x, str)})          # dia chi, tai khoan dieu khien camera
    luong = set().union(*(_luong_cua(k, v) for k, v in c["cameras"].items())) if c["cameras"] else set()
    g = c.get("go2rtc") or {}
    c["go2rtc"] = {"streams": {k: [] for k in (g.get("streams") or {}) if k in luong}}
    c["auth"] = {"enabled": False, "roles": {ten_vai(cams): sorted(cams)}}
    c["proxy"] = {}
    c["camera_groups"] = {k: dict(v, cameras=[x for x in v.get("cameras") or [] if x in cams]) for k, v in (c.get("camera_groups") or {}).items() if set(v.get("cameras") or ()) & cams}
    for k in ("mqtt", "database", "networking", "environment_vars", "genai", "profiles"):
        if k in c:
            c[k] = {}
    return c


def nguoi_vao_duoc(d):
    """{uid: (ver, tap camera da tick | None = moi camera)}. Chi doc ban ghi, KHONG goi Frigate (dang giu khoa kho nguoi dung)."""
    from consolesystem.core import nguoidung as ND
    kq = {}
    for uid, u in d["nguoi_dung"].items():
        if u["trang_thai"] != "hoat_dong":
            continue
        if u["super_admin"]:
            kq[uid] = (u.get("ver"), None)
        elif ND.quyen_hieu_luc(uid, d)[0].get(CHUC_NANG) == "toan":
            kq[uid] = (u.get("ver"), frozenset(ND.camera_hieu_luc(uid, d)))
    return kq


def _mat_quyen(cu, moi):
    if cu[1] == frozenset():
        return False                        # truoc do khong xem duoc gi: khong co phien nao de cat
    if moi is None or moi[0] != cu[0]:
        return True
    return moi[1] is not None and (cu[1] is None or bool(cu[1] - moi[1]))


def sau_khi_doi_nguoi_dung(truoc, sau):
    """Chi cat khi co nguoi MAT it nhat mot camera/quyen/phien; tick THEM camera khong lam gian doan ai."""
    if any(_mat_quyen(v, sau.get(k)) for k, v in truoc.items()):
        thu_quyen()


def cat_ket_noi(ip=None, cong=CONG_WEB):
    """Cat ngay hinh dang mo (nginx chi hoi quyen luc mo ket noi): dong moi ket noi toi cong `cong` (mac dinh CONG_WEB; Zabbix dung chung) (hoac chi cua mot dia chi). Trinh duyet tu noi lai sau ~1 giay va bi hoi quyen lai."""
    loc = "sport = :%d" % cong + (" and dst %s" % ipaddress.ip_address(ip) if ip else "")
    chay = lambda *a: subprocess.run(["ss", *a, "-Htn", loc], capture_output=True, text=True, timeout=10)          # noqa: E731
    con = lambda r: {tuple(d.split()[-2:]) for d in r.stdout.splitlines()}          # noqa: E731 - (dia chi:cong nay, dia chi:cong kia)
    truoc = con(chay("state", "established"))
    r = chay("-K")
    return r.returncode == 0 and not (truoc & con(chay("state", "established")))          # ss -K IM LANG bo qua cai khong dong duoc: phai do lai


def thu_quyen():
    """Co nguoi mat quyen: cat het. Nhan khong ho tro cat ket noi -> khoi dong lai Frigate (~20 giay)."""
    try:
        if dang_bat() and not cat_ket_noi():
            raise OSError("ss -K khong chay")
    except (OSError, subprocess.SubprocessError) as e:
        _bo_qua(e, "frigate.thu_quyen")
        with contextlib.suppress(OSError):
            subprocess.Popen(["docker", "restart", "-t", "5", CONTAINER], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def khi_dang_xuat(ip):
    """Nguoi dung bam Dang xuat: tab camera con mo tren may do cung phai dung."""
    try:
        if dang_bat():
            cat_ket_noi(ip)
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        _bo_qua(e, "frigate.khi_dang_xuat")

# ------------------------------------------------------------------------------------------------- tuong lua
def nft_luat(uid_nginx, resolvers=None):
    """Bang rieng console_frigate. Tu LAN: chi cong CONG_WEB. Trong may: cong UI chi root/nginx, cong noi bo chi root + container. Container chi toi cong cua chinh no + DNS cua may (khong toi Console, SSH, Wazuh...)."""
    uid = int(str(uid_nginx)) if str(uid_nginx).isdigit() else None
    if uid is None:
        raise ValueError("uid nginx khong hop le")
    noi_bo = ", ".join(map(str, CONG_NOI_BO))
    tat_ca = "%s, %d" % (noi_bo, CONG_UI)
    cg = 'socket cgroupv2 level 1 "%s"' % SLICE
    dns = "".join(f'    {cg} fib daddr type local {"ip6" if ":" in a else "ip"} daddr {a} meta l4proto {{ udp, tcp }} th dport 53 accept\n'
                  for a in (W.resolver_cuc_bo() if resolvers is None else resolvers) if ipaddress.ip_address(a))
    return f"""add table inet {BANG_NFT}
delete table inet {BANG_NFT}
table inet {BANG_NFT} {{
  chain input {{
    type filter hook input priority 0; policy accept;
    iifname != "lo" meta l4proto {{ tcp, udp }} th dport {{ {tat_ca} }} ct state new drop
    tcp dport {CONG_WEB} accept
  }}
  chain output {{
    type filter hook output priority 0; policy accept;
    {cg} fib daddr type {{ broadcast, multicast }} drop
{dns}    {cg} fib daddr type local ct state new meta l4proto tcp th dport != {{ {tat_ca} }} reject with tcp reset
    {cg} fib daddr type local ct state new meta l4proto udp th dport != {{ {tat_ca} }} reject
    tcp dport {CONG_UI} fib daddr type local meta skuid != {{ 0, {uid} }} socket cgroupv2 level 1 != "{SLICE}" reject with tcp reset
    tcp dport {{ {noi_bo} }} fib daddr type local meta skuid != 0 socket cgroupv2 level 1 != "{SLICE}" reject with tcp reset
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
def compose():          # doi _SCRIPT_CAU_HINH/khoa_cau_hinh thi tang so "Cau hinh nen": tep compose khac thi may dang chay moi ghi lai cau hinh (_compose_doi)
    d, lon = dir_du_lieu(), dir_du_lieu_lon()
    return f"""# Console System - Frigate {PHIEN_BAN}. Tao tu dong boi core/frigate.py, KHONG sua tay. Cau hinh nen: 2
services:
  frigate:
    image: {ANH}
    network_mode: host
    cgroup_parent: {SLICE}
    restart: "no"          # Console bat lai (sau khi nap nft + dat lai khoa an toan trong cau hinh), khong de Docker tu chay
    cap_drop: [ALL]
    cap_add: [CHOWN, DAC_OVERRIDE, FOWNER, SETUID, SETGID, KILL]
    security_opt: ["no-new-privileges:true"]
    shm_size: 512mb
    stop_grace_period: 20s
    healthcheck: {{test: ["CMD-SHELL", "curl -fsS http://127.0.0.1:5070/api/version || exit 1"], interval: 30s, timeout: 5s, retries: 3, start_period: 120s}}
    logging: {{driver: json-file, options: {{max-size: "20m", max-file: "3"}}}}
    tmpfs: ["/tmp/cache:size=512m"]
    volumes:
      - {d}/config:/config
      - {lon}/db:/db
      - {lon}/media:/media/frigate
      - /etc/localtime:/etc/localtime:ro
"""


# Chay TRONG anh Frigate (co san ruamel.yaml, giu nguyen phan camera nguoi dung them), khi Frigate KHONG chay. 'dat' = Console luon ghi de; 'mac' = chi dat khi thieu.
_SCRIPT_CAU_HINH = r'''
import json, os, sys
from ruamel.yaml import YAML
p = "/config/config.yml"
y = YAML()
y.width = 4096
c = {}
if os.path.exists(p):
    with open(p) as f:
        c = y.load(f) or {}
v = json.load(sys.stdin)
def tron(d, m, de):
    for k, x in m.items():
        if isinstance(x, dict):
            if not isinstance(d.get(k), dict):
                d[k] = {}
            tron(d[k], x, de)
        elif de or k not in d:
            d[k] = x
tron(c, v["mac"], False)
for k in v["xoa"]:
    c.pop(k, None)
tron(c, v["dat"], True)
def khoi(x):          # kieu {a: b} tren 1 dong lam go2rtc va /api/config/set doc sai (dau & ? trong dia chi camera)
    if hasattr(x, "fa"):
        x.fa.set_block_style()
    for z in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else ()):
        khoi(z)
khoi(c)
if not c.get("cameras"):          # Frigate bat buoc co muc nay: thieu (hoac null) la vao che do an toan, khong bam duoc gi
    c["cameras"] = {}
if not c["go2rtc"].get("streams"):
    c["go2rtc"].pop("streams", None)
r = c["auth"]["roles"]
for k in [k for k in r if k.startswith("cs_") and k not in v["dat"]["auth"]["roles"]]:
    del r[k]
t = p + ".moi"
with open(t, "w") as f:
    y.dump(c, f)
os.chmod(t, 0o600)
os.replace(t, p)
'''


def khoa_cau_hinh():
    lo = "127.0.0.1:%d"
    return {"mac": {"mqtt": {"enabled": False}, "detect": {"enabled": False}, "record": {"enabled": False}, "snapshots": {"enabled": False}, "birdseye": {"enabled": False},
                    "go2rtc": {}},
            "xoa": ["proxy", "tls", "networking"],
            "dat": {"networking": {"listen": {"internal": lo % 5070, "external": lo % CONG_UI}}, "tls": {"enabled": False}, "database": {"path": "/db/frigate.db"},
                    "auth": {"enabled": False, "roles": {VAI_KHONG: ["khong-co-camera"]}},
                    "proxy": {"auth_secret": bi_mat(), "default_role": VAI_KHONG, "header_map": {"user": "remote-user", "role": "remote-groups"}},
                    "go2rtc": {"api": {"listen": lo % 1984}, "rtsp": {"listen": lo % 8554}, "webrtc": {"listen": lo % 8555}}}}


def ep_cau_hinh():
    """Dat lai khoa an toan (cong, ma bi mat, vai mac dinh) truoc khi Frigate chay. Tra (ok, loi)."""
    r = W._chay(["docker", "run", "--rm", "-i", "--network", "none", "--cap-drop", "ALL", "--cap-add", "DAC_OVERRIDE", "--cap-add", "FOWNER", "--security-opt", "no-new-privileges:true",
                 "-v", os.path.join(dir_du_lieu(), "config") + ":/config", "--entrypoint", "python3", ANH, "-c", _SCRIPT_CAU_HINH], input=json.dumps(khoa_cau_hinh()), timeout=120)
    return r.returncode == 0, (r.stderr or r.stdout)[-300:]


def _lenh_compose(args):
    base = ["docker", "compose"] if not shutil.which("docker-compose") else ["docker-compose"]
    return base + ["-p", "console-frigate", "-f", os.path.join(dir_du_lieu(), "docker-compose.yml")] + list(args)


def _dang_chay():
    r = W._chay(["docker", "inspect", "-f", "{{.State.Running}}", CONTAINER], timeout=30)
    return r.returncode == 0 and r.stdout.strip() == "true"


def _tep_compose():
    return os.path.join(dir_du_lieu(), "docker-compose.yml")


def _compose_doi():
    """Tep compose tren dia khac ban Console nay sinh ra (Console moi doi phien ban Frigate, hoac vua khoi phuc sao luu)."""
    try:
        with open(_tep_compose(), encoding="utf-8") as f:
            return f.read() != compose()
    except OSError:
        return True


def _an_toan():
    """Frigate da len, DONG voi vai la va nhan dung vai admin: chi khi do moi mo cua."""
    p = _goi("/api/profile", "vai-la-kiem-tra")
    return p.get("role") == VAI_KHONG and not p.get("allowed_cameras") and _goi("/api/profile").get("role") == VAI_QT


def _cho_an_toan(han=HAN_KHOE):
    het = time.monotonic() + han
    while time.monotonic() < het:
        with contextlib.suppress(OSError, ValueError):
            if _an_toan():
                _dat_san_sang(True)
                return True, ""
            return False, "Frigate không nhận cấu hình phân quyền của Console: giữ cửa đóng."
        time.sleep(3)
    return False, "Frigate không lên sau %d phút (xem: docker logs %s)." % (han // 60, CONTAINER)


def _len():
    """Dua Frigate len: chua chay (hoac ban moi) thi dat lai khoa an toan roi 'up -d'. Tra (ok, loi)."""
    if not shutil.which("docker"):
        return False, "Máy chưa có Docker: tắt Camera rồi bật lại để cài."
    if _compose_doi() or not _dang_chay():
        ok, tb = _keo_anh()          # TRUOC khi dung ban dang chay: nang phien ban hoac khoi phuc sang may moi phai tai anh rat lau
        if not ok:
            return False, "Không tải được Frigate: " + tb
        _dat_san_sang(False)
        W._chay(["docker", "rm", "-f", CONTAINER], timeout=120)
        ok, tb = ep_cau_hinh()
        if not ok:
            return False, "Không ghi được cấu hình Frigate: " + tb
        ghi_nguyen_tu(_tep_compose(), compose().encode(), 0o600)
        r = W._chay(_lenh_compose(["up", "-d"]), timeout=1800)
        if r.returncode != 0:
            return False, (r.stderr or r.stdout)[-300:]
    return _cho_an_toan()


# ------------------------------------------------------------------------------------------------- nginx
def nginx_conf(ssl_dong, ma_bi_mat):
    for d in ssl_dong:
        if not re.fullmatch(r"ssl_[a-z_]+\s+[^;{}\s]+(\s+[^;{}\s]+)*;", d):
            raise ValueError("dong ssl khong hop le")
    if not re.fullmatch(r"[0-9a-f]{64}", ma_bi_mat):
        raise ValueError("ma bi mat khong hop le")
    ssl = "".join("    %s\n" % d for d in ssl_dong)
    cha = "frame-ancestors https://$host http://$host"
    csp = ("default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval' blob:; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self' data:; "
           "connect-src 'self'; worker-src 'self' blob:; form-action 'self'; base-uri 'self'; object-src 'none'; " + cha)
    dn = ('<!doctype html><meta charset=utf-8><title>Camera</title><body style="font-family:sans-serif;margin:2em">Phiên Console đã hết hạn hoặc chưa đăng nhập. '
          '<a target="_top" href="https://$host/login">Đăng nhập Console</a> rồi mở lại mục Camera.</body>')
    trang = lambda ten, ma, kieu, nd: (f"    location @{ten} {{ default_type \"{kieu}; charset=utf-8\"; add_header Cache-Control \"no-store\" always; "      # noqa: E731
                                       f"add_header Content-Security-Policy \"{cha}\" always; return {ma} '{nd}'; }}\n")
    chung = """        auth_request /_cs_fg_auth;
        auth_request_set $cs_fg_user $upstream_http_x_cs_fg_user;
        auth_request_set $cs_fg_vai $upstream_http_x_cs_fg_role;
        error_page 401 = @cs_fg_dn;
        error_page 403 = @cs_fg_cam;
        error_page 500 502 503 504 = @cs_fg_loi;
"""
    toi_frigate = f"""{chung}        proxy_pass http://127.0.0.1:{CONG_UI};
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_set_header Host $http_host;
        proxy_set_header Authorization "";
        proxy_set_header Cookie "";
        proxy_set_header X-Ingress-Path "";
        proxy_set_header Remote-User $cs_fg_user;
        proxy_set_header Remote-Groups $cs_fg_vai;
        proxy_set_header X-Proxy-Secret {ma_bi_mat};
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_hide_header Content-Security-Policy;
        proxy_hide_header X-Frame-Options;
        proxy_hide_header Access-Control-Allow-Origin;
        proxy_hide_header Set-Cookie;
        add_header Content-Security-Policy "{csp}" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header Referrer-Policy "same-origin" always;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
        proxy_buffering off;
"""
    return f"""# Console System - Camera (Frigate) o NGUON RIENG (cong {CONG_WEB}). Tao tu dong boi core/frigate.py - KHONG sua tay.
# Nguoi chi xem: an cac muc Xem lai / Tim kiem / Xuat (Console da chan duong; day chi de giao dien gon)
map $cs_fg_vai $cs_fg_css {{
    default "";
    "~^cs_" "<style>a[href='/review'],a[href='/explore'],a[href='/export'],a[href^='/system']{{display:none!important}}</style>";
}}
server {{
    listen {CONG_WEB} ssl;
    listen [::]:{CONG_WEB} ssl;
{ssl}    server_name _;
    set $cs_ori "";
    if ($cs_origin_host != "") {{ set $cs_ori 1; }}
    if ($cs_origin_host = $http_host) {{ set $cs_ori ""; }}
    if ($cs_ori) {{ return 403; }}
    client_max_body_size 4m;
    absolute_redirect off;
    location = /_cs_fg_auth {{
        internal;
        proxy_pass              http://127.0.0.1:5000/_auth-frigate;
        proxy_pass_request_body off;
        proxy_set_header        Content-Length "";
        proxy_set_header        X-Forwarded-Proto $scheme;
        proxy_set_header        X-Real-IP $remote_addr;
        proxy_set_header        X-Forwarded-For $remote_addr;
        proxy_set_header        X-ConsolePi-Local "";
        proxy_set_header        X-CS-Uri $request_uri;
        proxy_set_header        X-CS-Method $request_method;
    }}
{trang("cs_fg_dn", 401, "text/html", dn)}{trang("cs_fg_cam", 403, "text/plain", "Tài khoản này không được mở phần này của Camera (chưa được cấp quyền, chưa được cấp camera, hoặc chưa bật xác thực hai lớp).")}{trang("cs_fg_loi", 503, "text/plain", "Camera đang khởi động lại. Tải lại sau khoảng 30 giây; nếu vẫn lỗi hãy báo quản trị viên.")}    location = /api/config {{          # Console loc bo camera khong duoc cap
{chung}        proxy_pass http://127.0.0.1:5000/_frigate-cau-hinh;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-ConsolePi-Local "";
        proxy_set_header Origin "";
        add_header Cache-Control "no-store" always;
    }}
    location = / {{
{toi_frigate}        proxy_set_header Accept-Encoding "";
        sub_filter "</head>" "$cs_fg_css</head>";
        sub_filter_once on;
    }}
    location / {{
{toi_frigate}    }}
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
        ghi_nguyen_tu(FILE_NGINX, nginx_conf(W.ssl_cua_console(), bi_mat()).encode(), 0o600)          # co ma bi mat: chi root (nginx master) doc
    except FileNotFoundError:
        return False, "HTTPS của Console chưa bật (không thấy chứng chỉ để dùng cho cổng %d)." % CONG_WEB
    except (OSError, ValueError) as e:
        return False, "Không ghi được %s: %s" % (FILE_NGINX, e)
    for lenh in (["nginx", "-t"], ["systemctl", "reload", "nginx"]):
        r = W._chay(lenh)
        if r.returncode != 0:
            _go_nginx()
            W._chay(["systemctl", "reload", "nginx"])
            return False, "Cấu hình nginx cho Camera bị lỗi, đã gỡ: " + (r.stderr or r.stdout)[-300:]
    if not W._cong_nghe(CONG_WEB):
        _go_nginx()
        W._chay(["systemctl", "reload", "nginx"])
        return False, "nginx đã nạp lại nhưng cổng %d KHÔNG mở (có thể đang bị chương trình khác dùng). Đã gỡ cấu hình Camera." % CONG_WEB
    return True, ""


# ------------------------------------------------------------------------------------------------- bat / tat
def _ram_kb():
    m = re.search(r"^MemTotal:\s+(\d+)\s*kB", W._meminfo(), re.M)
    return int(m.group(1)) if m else 0


def slice_unit(ram_kb):
    return "[Unit]\nDescription=Console System Frigate container\n[Slice]\nMemoryAccounting=yes\nMemoryMax=%d\n" % max(2 * 1024 ** 3, ram_kb * 1024 // 2)


def dieu_kien():
    ly = []
    if platform.machine() not in ("x86_64", "amd64"):
        return ["Camera (Frigate) chỉ chạy trên máy x86-64, không chạy trên Raspberry Pi."]
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as f:
            if not re.search(r"^flags\s*:.*\bavx2\b", f.read(), re.M):
                ly.append("CPU của máy không có AVX2 nên Frigate không chạy được (máy ảo: đặt kiểu CPU là host).")
    except OSError:
        pass
    if _ram_kb() < RAM_TOI_THIEU_KB:
        ly.append("Máy cần từ 4 GB RAM để chạy Camera.")
    try:
        with open(W.FILE_NGINX_CHINH, encoding="utf-8") as f:
            if W.DIR_NGINX + "/*.http" not in f.read():
                ly.append("Cấu hình nginx của Console là bản cũ: cập nhật Console rồi bật lại.")
        W.ssl_cua_console()
    except (OSError, ValueError):
        ly.append("HTTPS của Console chưa bật: Camera dùng chung chứng chỉ đó (cổng %d)." % CONG_WEB)
    if dang_bat():
        return ly
    if not _co_anh():
        o = next((p for p in ("/var/lib/docker", "/var/lib", "/") if os.path.isdir(p)))
        if shutil.disk_usage(o).free < O_TRONG_TOI_THIEU:
            ly.append("Ổ đĩa cần trống ít nhất %d GB để tải Frigate." % (O_TRONG_TOI_THIEU // 1024 ** 3))
    ban = [c for c in (CONG_WEB, CONG_UI) + CONG_NOI_BO if _cong_ban(c)]
    if ban:
        ly.append("Cổng đang bị chương trình khác dùng: %s (kiểm: ss -ltnp)." % ", ".join(map(str, ban)))
    return ly


def _co_anh():
    return bool(shutil.which("docker")) and W._chay(["docker", "image", "inspect", "-f", "ok", ANH], timeout=20).returncode == 0


def _cong_ban(cong):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", cong))
        except OSError:
            return True
    return False


def _chuan_bi_slice():
    ghi_nguyen_tu(FILE_SLICE, slice_unit(_ram_kb()).encode(), 0o644)
    for lenh in (["systemctl", "daemon-reload"], ["systemctl", "start", SLICE]):
        r = W._chay(lenh)
        if r.returncode != 0:
            return False, "%s lỗi: %s" % (" ".join(lenh), (r.stderr or r.stdout)[-200:])
    return True, ""


def _tao_thu_muc():
    for p in (dir_du_lieu(), os.path.join(dir_du_lieu(), "config")):
        os.makedirs(p, mode=0o700, exist_ok=True)
        os.chmod(p, 0o700)          # co mat khau camera
    for con in ("db", "media"):
        os.makedirs(os.path.join(dir_du_lieu_lon(), con), mode=0o700, exist_ok=True)
    return True, ""


def _keo_anh():
    if _co_anh():
        return True, ""
    r = W._chay(["docker", "pull", "-q", ANH], timeout=3600)
    return r.returncode == 0, (r.stderr or r.stdout)[-300:]


def _buoc_bat():
    return W.buoc_docker("Camera") + [("Tạo thư mục và cấu hình", _tao_thu_muc), ("Giới hạn bộ nhớ", _chuan_bi_slice), ("Nạp luật tường lửa riêng của Camera", nap_tuong_lua),
                                      ("Tải Frigate (khoảng 2,2 GB)", _keo_anh), ("Khởi động Frigate và kiểm phân quyền", _len), ("Mở đường vào (nginx)", _ghi_nginx)]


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
        ghi_nguyen_tu(_f("frigate.bat"), b"1\n", 0o644)
        _ghi_tien_do("Xong", 100, True, True, "Đã bật Camera.")
        _canh()
        return True
    except Exception as e:        # noqa: BLE001 - luong nen: don sach + bao loi, khong chet im
        with contextlib.suppress(Exception):
            _don()
        with contextlib.suppress(Exception):
            _ghi_tien_do(nhan, pct, True, False, str(e) if isinstance(e, RuntimeError) else "%s: %s" % (type(e).__name__, e))
        return False
    finally:
        W._KHOA_JOB.release()


def bat():
    if os.geteuid() != 0:
        return False, "Cần chạy bằng root."
    ly = dieu_kien()
    if ly:
        return False, " ".join(ly)
    if W._KHOA_JOB.locked() or _tam_dung():
        return False, "Đang có việc khác chạy (bật hoặc cập nhật dịch vụ): đợi xong rồi thử lại."
    _ghi_tien_do("Bắt đầu", 0)
    threading.Thread(target=bat_nen, daemon=True).start()
    return True, "Đang bật Camera ở nền (vài phút đến vài chục phút tùy mạng)."


def _don():
    """Go duong vao, dung container, go luat nft (chi khi container DA dung). Tra (ok, thong bao)."""
    for ten in ("frigate.bat", "frigate.san-sang"):
        with contextlib.suppress(OSError):
            os.remove(_f(ten))
    co = os.path.exists(FILE_NGINX)
    if not _go_nginx():
        return False, "Không xóa được %s: đường vào Camera VẪN CÒN." % FILE_NGINX
    if co and W._chay(["systemctl", "reload", "nginx"]).returncode != 0:
        return False, "Đã xóa cấu hình nginx của Camera nhưng nginx KHÔNG nạp lại được (kiểm tra: nginx -t)."
    if shutil.which("docker"):
        W._chay(["docker", "rm", "-f", CONTAINER], timeout=120)
        if _dang_chay():
            return False, "Đã gỡ đường vào Camera nhưng container CHƯA dừng được; giữ luật tường lửa."
    ok, tb = go_tuong_lua()
    return (True, "") if ok else (False, "Đã dừng Camera nhưng KHÔNG gỡ được luật tường lửa %s: %s" % (BANG_NFT, tb))


def tat():
    if os.geteuid() != 0:
        return False, "Cần chạy bằng root."
    if not W._KHOA_JOB.acquire(blocking=False):
        return False, "Đang có việc khác chạy (bật hoặc cập nhật dịch vụ): đợi xong rồi tắt."
    try:
        ok, tb = _don()
        return (True, "Đã tắt Camera (danh sách camera và cấu hình được giữ lại).") if ok else (False, tb)
    finally:
        W._KHOA_JOB.release()


def trang_thai():
    return {"bat": dang_bat(), "san_sang": san_sang(), "nginx_ok": os.path.isfile(FILE_NGINX), "dieu_kien": [] if dang_bat() else dieu_kien(), "thieu_ram": W.dang_bat() and _ram_kb() < 11_500_000, "tien_do": doc_tien_do(), "phien_ban": PHIEN_BAN}


# ------------------------------------------------------------------------------------------------- chay nen
_CANH = threading.Event()
FILE_TAM_DUNG = "/run/console-system-camera.tam-dung"          # dang khoi phuc sao luu (tep, vi scripts/saoluu.py chay o tien trinh khac); het hieu luc sau 1 gio


def _tam_dung():
    try:
        return time.time() - os.stat(FILE_TAM_DUNG).st_mtime < 3600
    except OSError:
        return False


def _canh():
    """Bat vong canh (1 luong): bam Restart trong giao dien Frigate la container TAT han, phai co nguoi bat lai."""
    if not _CANH.is_set():
        _CANH.set()
        threading.Thread(target=_vong_canh, daemon=True).start()


def _vong_canh():
    cho = 10
    try:
        while dang_bat():
            time.sleep(cho)
            if _tam_dung() or not dang_bat() or not W._KHOA_JOB.acquire(blocking=False):
                continue
            try:
                if not _tam_dung() and dang_bat() and not (_dang_chay() and san_sang()):
                    ok, tb = _len()
                    cho = 10 if ok else min(cho * 2, 600)          # hong lien tuc: gian dan toi 10 phut, khong quay vong
                    if not ok:
                        _bo_qua(RuntimeError(tb), "frigate.canh")
            except Exception as e:        # noqa: BLE001
                cho = min(cho * 2, 600)
                _bo_qua(e, "frigate.canh")
            finally:
                W._KHOA_JOB.release()
    finally:
        _CANH.clear()


def khoi_dong():
    """Luc Console khoi dong (goi SAU core/wazuh.khoi_dong): nft + nginx, roi vong canh dua container len."""
    try:
        if os.geteuid() != 0 or os.environ.get("CONSOLE_PI_DATA"):
            return
        if not dang_bat():
            _go_nginx()
            if shutil.which("docker"):          # bat do dang thi Console khoi dong lai: khong de container mo coi
                W._chay(["docker", "rm", "-f", CONTAINER], timeout=60)
            return
        for f in (_chuan_bi_slice, nap_tuong_lua, _ghi_nginx):
            ok, tb = f()
            if not ok:
                _bo_qua(RuntimeError(tb), "frigate.khoi_dong")
                if f is not _ghi_nginx:
                    return          # khong co slice/luat nft thi khong chay container
        if _compose_doi() or not _dang_chay():
            _dat_san_sang(False)
        _canh()
    except Exception as e:        # noqa: BLE001
        _bo_qua(e, "frigate.khoi_dong")


def truoc_khoi_phuc():
    """Dung Frigate truoc khi thay data/; vong canh dung theo (khong thi no bat lai Frigate giua luc dang thay tep). Luon di kem sau_khoi_phuc()."""
    try:
        if os.geteuid() == 0 and dang_bat():
            ghi_nguyen_tu(FILE_TAM_DUNG, b"1", 0o600)
            if W._KHOA_JOB.acquire(timeout=HAN_KHOE + 60):          # vong canh dang do dang: cho xong
                W._KHOA_JOB.release()
            _dat_san_sang(False)
            W._chay(["docker", "rm", "-f", CONTAINER], timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        _bo_qua(e, "frigate.truoc_khoi_phuc")


def sau_khoi_phuc():
    """Ma bi mat/cau hinh trong goi co the khac: ghi lai nginx; vong canh dat lai khoa an toan roi bat container."""
    try:
        if os.geteuid() == 0:
            if shutil.which("docker"):
                W._chay(["docker", "rm", "-f", CONTAINER], timeout=120)
            khoi_dong()
            return ["Camera: đang khởi động lại với cấu hình vừa khôi phục"] if dang_bat() else []
    except (OSError, subprocess.SubprocessError) as e:
        return ["Camera: lỗi khi khởi động lại: %s" % e]
    finally:
        with contextlib.suppress(OSError):
            os.remove(FILE_TAM_DUNG)
    return []
