# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""WAZUH chay ngay tren may Console (Docker, 3 khoi: manager + indexer + dashboard). Giai doan 1: phan LOI thuan, khong goi Docker/nft (de test duoc).
Quyet dinh thiet ke (CHUA kiem tren may that, xem BAO-CAO): Docker iptables=false; container dung network_mode host + cgroup_parent console-wazuh.slice
-> giu dung IP nguon syslog (khong NAT/docker-proxy), chan loopback Console bang nft theo cgroup (bang console_wazuh)."""
import ipaddress
import os
import re
import secrets

from consolesystem.core import duongdan as DD
from consolesystem.core.giamsat import CONG_CONSOLE_NOI_BO
from consolesystem.core.store import ghi_nguyen_tu

BANG_NFT = "console_wazuh"
SLICE = "console-wazuh.slice"
PHIEN_BAN = "5.0.0"                       # ban on dinh moi nhat luc viet (wazuh-docker v5.0.0, 15/12/2026); 4.14.11 la ban 4.x moi nhat. CHUA thu that: ghim digest sau khi pull.
CONG_LOOPBACK = (9200, 5601, 55000)       # Indexer, Dashboard, API: chi nghe loopback; chi root + nginx goi duoc
RAM_TOI_THIEU_KB = 7_300_000              # "8 GB": may 8 GB that bao MemTotal ~7.9 GB
KY_TU_DAC_BIET = ".*+?-"                  # tap con an toan cho YAML/shell/OpenSearch
_HEAP = re.compile(r"[1-9][0-9]{0,2}[mg]")
_VER = re.compile(r"[0-9]{1,2}\.[0-9]{1,2}\.[0-9]{1,3}")
_IPV4 = re.compile(r"[0-9.]{7,15}")


def dir_bi_mat():
    return os.path.join(DD.GOC, "secrets", "wazuh") if DD.BO_CUC_MOI else os.path.join(DD.GOC, "wazuh-secrets")


def dir_du_lieu():
    """Du lieu ben (bind mount) nam duoi goc du lieu cua Console, song qua tat/bat, cap nhat, lui ban."""
    return os.path.join(DD.GOC, "wazuh")


def kiem_ram(meminfo):
    m = re.search(r"^MemTotal:\s+(\d+)\s*kB", meminfo, re.M)
    if not m:
        return False, "Không đọc được dung lượng RAM của máy: không bật Wazuh."
    kb = int(m.group(1))
    if kb < RAM_TOI_THIEU_KB:
        return False, "Máy chỉ có %.1f GB RAM. Wazuh cần tối thiểu 8 GB (khuyên 16 GB): không cho bật." % (kb / 1048576)
    return True, ""


def _mat_khau():
    kho = ("abcdefghijkmnopqrstuvwxyz", "ABCDEFGHJKLMNPQRSTUVWXYZ", "23456789", KY_TU_DAC_BIET)
    c = [secrets.choice(k) for k in kho] + [secrets.choice("".join(kho)) for _ in range(28)]
    secrets.SystemRandom().shuffle(c)
    return "".join(c)


def sinh_bi_mat():
    return {k: _mat_khau() for k in ("indexer_admin", "dashboard", "api")}


def bao_dam_bi_mat(duong=None):
    """Tao 1 lan (600, thu muc 700); co roi thi doc lai (Indexer da khoi tao bang mat khau cu: doi la hong)."""
    import json
    duong = duong or os.path.join(dir_bi_mat(), "bi-mat.json")
    try:
        with open(duong, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(duong), mode=0o700, exist_ok=True)
    os.chmod(os.path.dirname(duong), 0o700)
    b = sinh_bi_mat()
    ghi_nguyen_tu(duong, json.dumps(b).encode(), 0o600)
    return b


def dai_syslog_hop_le(xau):
    """Mot IP hoac dai CIDR cu the. Cam rong ca mang (0.0.0.0/0, ::/0) va moi xau la: gia tri nay di vao luat nft."""
    if not isinstance(xau, str) or len(xau) > 50:
        return False
    try:
        n = ipaddress.ip_network(xau, strict=False)
    except ValueError:
        return False
    return n.prefixlen > 0 and str(n) != "" and xau.strip() == xau and all(c in "0123456789abcdefABCDEF.:/" for c in xau)


def nft_luat(uid_nginx, syslog=False, dai_ip=None):
    """Bang rieng console_wazuh, nap nguyen tu (xoa-roi-tao). Khong dung luat/bang khac. KHONG ap dung o day."""
    uid = int(str(uid_nginx)) if str(uid_nginx).isdigit() else None
    if uid is None:
        raise ValueError("uid nginx khong hop le")
    if syslog and not dai_syslog_hop_le(dai_ip):
        raise ValueError("dai IP syslog khong hop le")
    ds = ", ".join(str(p) for p in CONG_LOOPBACK)
    noi_bo = CONG_CONSOLE_NOI_BO.replace("{ ", "{ 3001, ")      # + cong Kuma
    if syslog:
        v6 = ":" in dai_ip
        syslog_in = (f"    {'ip6' if v6 else 'ip'} saddr {dai_ip} meta l4proto {{ udp, tcp }} th dport 514 accept\n"
                     "    meta l4proto { udp, tcp } th dport 514 drop\n")
    else:
        syslog_in = "    meta l4proto { udp, tcp } th dport 514 drop\n"
    return f"""add table inet {BANG_NFT}
delete table inet {BANG_NFT}
table inet {BANG_NFT} {{
  chain input {{
    type filter hook input priority 0; policy accept;
    iifname != "lo" meta l4proto tcp tcp dport {{ {ds} }} drop
{syslog_in}  }}
  chain output {{
    type filter hook output priority 0; policy accept;
    socket cgroupv2 level 1 "{SLICE}" meta l4proto tcp tcp dport {noi_bo} ip daddr 127.0.0.0/8 reject with tcp reset
    socket cgroupv2 level 1 "{SLICE}" meta l4proto tcp tcp dport {noi_bo} ip6 daddr ::1 reject with tcp reset
    meta l4proto tcp tcp dport {{ {ds} }} ip daddr 127.0.0.0/8 meta skuid != {{ 0, {uid} }} socket cgroupv2 level 1 != "{SLICE}" reject with tcp reset
    meta l4proto tcp tcp dport {{ {ds} }} ip6 daddr ::1 meta skuid != {{ 0, {uid} }} socket cgroupv2 level 1 != "{SLICE}" reject with tcp reset
  }}
}}
"""


def compose(phien_ban, heap="1g"):
    """docker-compose (host network). Bi mat/du lieu qua bien moi truong (.env 600 do Console ghi), khong co mat khau mac dinh, khong 'ports:'."""
    if not _VER.fullmatch(phien_ban) or not _HEAP.fullmatch(heap):
        raise ValueError("phien ban hoac heap khong hop le")
    chung = f"""    network_mode: host
    cgroup_parent: {SLICE}
    restart: unless-stopped
    logging: {{driver: json-file, options: {{max-size: "50m", max-file: "5"}}}}"""
    return f"""# Console System - Wazuh. Tao tu dong boi core/wazuh.py, KHONG sua tay.
services:
  wazuh.indexer:
    image: wazuh/wazuh-indexer:{phien_ban}
{chung}
    ulimits: {{memlock: {{soft: -1, hard: -1}}, nofile: {{soft: 65536, hard: 65536}}}}
    environment:
      - "OPENSEARCH_JAVA_OPTS=-Xms{heap} -Xmx{heap}"
      - bootstrap.memory_lock=true
    volumes:
      - ${{CS_WAZUH_DATA}}/indexer:/var/lib/wazuh-indexer
  wazuh.manager:
    image: wazuh/wazuh-manager:{phien_ban}
{chung}
    depends_on: [wazuh.indexer]
    ulimits: {{memlock: {{soft: -1, hard: -1}}, nofile: {{soft: 655360, hard: 655360}}}}
    environment:
      - INDEXER_USERNAME=admin
      - INDEXER_PASSWORD=${{INDEXER_PASSWORD}}
      - API_USERNAME=wazuh-wui
      - API_PASSWORD=${{API_PASSWORD}}
    volumes:
      - ${{CS_WAZUH_DATA}}/manager/etc:/var/ossec/etc
      - ${{CS_WAZUH_DATA}}/manager/logs:/var/ossec/logs
      - ${{CS_WAZUH_DATA}}/manager/queue:/var/ossec/queue
  wazuh.dashboard:
    image: wazuh/wazuh-dashboard:{phien_ban}
{chung}
    depends_on: [wazuh.indexer, wazuh.manager]
    environment:
      - INDEXER_USERNAME=kibanaserver
      - INDEXER_PASSWORD=${{DASHBOARD_PASSWORD}}
      - API_USERNAME=wazuh-wui
      - API_PASSWORD=${{API_PASSWORD}}
    volumes:
      - ${{CS_WAZUH_DATA}}/dashboard:/usr/share/wazuh-dashboard/data/wazuh/config
"""


def lenh_cai_agent(ip, phien_ban):
    """(lenh Windows PowerShell, lenh Linux deb) dien san IP may Console va dung ban. ip chi nhan IPv4/IPv6 that."""
    try:
        ip = str(ipaddress.ip_address(ip))
    except ValueError:
        raise ValueError("dia chi may Console khong hop le") from None
    if not _VER.fullmatch(phien_ban):
        raise ValueError("phien ban khong hop le")
    w = (f"Invoke-WebRequest -Uri https://packages.wazuh.com/{phien_ban[0]}.x/windows/wazuh-agent-{phien_ban}-1.msi -OutFile $env:TEMP\\wazuh-agent.msi; "
         f"msiexec.exe /i $env:TEMP\\wazuh-agent.msi /q WAZUH_MANAGER='{ip}'; NET START Wazuh")
    l = (f"curl -fsSLO https://packages.wazuh.com/{phien_ban[0]}.x/apt/pool/main/w/wazuh-agent/wazuh-agent_{phien_ban}-1_amd64.deb && "
         f"sudo WAZUH_MANAGER='{ip}' dpkg -i ./wazuh-agent_{phien_ban}-1_amd64.deb && sudo systemctl enable --now wazuh-agent")
    return w, l
