# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""DANH MUC agent may tram (Quan ly agent, giai doan 1-2: Wazuh + RustDesk + Zabbix agent 2, Windows). Di kem ma nguon: KHONG co duong sua tren web
(neu sua duoc thi ai vao trang Agent cung cai duoc phan mem la len moi may). Them agent = them 1 muc o day; agent can khoa rieng tung may
thi them 1 ham xin khoa vao XIN_KHOA o uem_agent_ql.py. Phien ban / SHA-256 RustDesk lay lai tu integrations/rustdesk_may_chu.py (da ghim), khong tu nang."""
import re

from consolesystem.integrations import rustdesk_may_chu as RD

THU_MUC_MAY = r"C:\ProgramData\ConsoleSystem\agent-ql"      # tren may tram: khoa quyen chi SYSTEM + Administrators; chua bo cai tam, dau 'da quan', ban sao luu
MA_OK = (0, 3010, 1641)                                       # 3010 / 1641 = thanh cong nhung can khoi dong lai (KHONG tu khoi dong lai may)
MA_CAN_KHOI_DONG = (3010, 1641)

DANH_MUC = {
    "wazuh": {
        "ten": "Wazuh", "ban": "5.0.0", "loai": "msi",
        "url": "https://packages.wazuh.com/production/5.x/windows/wazuh-agent-5.0.0.msi",
        "sha256": "c20319cc6a33f226e7562367c41f362c24f53c2ebc8d1eda6ac6642d9f962be0",
        "hang_ky": "Wazuh, Inc",
        "dich_vu": "WazuhSvc",                                # cai xong PHAI tu khoi dong
        "tep_ban": r"C:\Program Files (x86)\ossec-agent\wazuh-agent.exe",      # nhan ra da cai + doc phien ban (ProductVersion)
        "tham_so_cai": '/i "{TEP}" /qn /norestart', "khoa_msi": "WAZUH_ENROLLMENT_TOKEN",   # khoa/token chi la tham so MSI, doc tu TEP (khong nam trong script)
        "tham_so_go": "/x {MA} /qn /norestart", "ten_go": "Wazuh Agent*",
        "ma_thoat_ok": MA_OK,
        "sao_luu": [r"C:\Program Files (x86)\ossec-agent\ossec.conf"],
        "don_sau_go": [r"C:\Program Files (x86)\ossec-agent"],      # chi xoa neu da rong
        "chi_x86_64": True,
        "khong_tren_pi": "Máy chủ Wazuh không chạy được trên Raspberry Pi, nên Console này không cài được agent Wazuh.",
    },
    "rustdesk": {
        "ten": "RustDesk", "ban": RD.VER_CLIENT, "loai": "exe",
        "url": RD.URL_CLIENT, "sha256": RD.SHA_CLIENT,
        "hang_ky": "Purslane",
        "dich_vu": "RustDesk",
        "tep_ban": r"C:\Program Files\RustDesk\rustdesk.exe",
        "tham_so_cai": "--silent-install", "khoa_msi": None,     # cai bang script_client cua integrations/rustdesk_may_chu.py (may chu, khoa, mat khau)
        "tham_so_go": "--uninstall", "ten_go": "RustDesk*",
        "ma_thoat_ok": (0,),
        "sao_luu": [r"C:\Windows\ServiceProfiles\LocalService\AppData\Roaming\RustDesk\config\RustDesk2.toml"],
        "don_sau_go": [r"C:\Windows\ServiceProfiles\LocalService\AppData\Roaming\RustDesk"],     # xoa han (cau hinh dich vu)
        "chi_x86_64": True,
        "khong_tren_pi": "",
    },
    "zabbix": {
        "ten": "Zabbix", "ban": "8.0.0", "loai": "msi",          # khong moi hon may chu (core.zabbix.PHIEN_BAN): co test
        "url": "https://cdn.zabbix.com/zabbix/binaries/stable/8.0/8.0.0/zabbix_agent2-8.0.0-windows-amd64-openssl.msi",
        "sha256": "fce3ee0c5921b124ab6d8481bae5d3b822f0cb84ee761428c9db29ec0be7a237",
        "hang_ky": "Zabbix SIA",
        "dich_vu": "Zabbix Agent 2",
        "dich_vu_nhan": ("Zabbix Agent 2", "Zabbix Agent"),      # nhan ra ca agent BAN 1 co san: khong cai chong len (Console khong quan agent do)
        "tep_ban": r"C:\Program Files\Zabbix Agent 2\zabbix_agent2.exe",
        "tham_so_cai": '/i "{TEP}" /qn /norestart', "khoa_msi": None,
        # khoa PSK KHONG nam tren dong lenh: Console gui bang tep, script chuyen vao khoa_tep (thu muc khoa quyen TRUOC khi ghi); MSI chi nhan duong dan. Chi khi CAI MOI.
        "tham_so_moi": ' SERVER=127.0.0.1 SERVERACTIVE={IP}:10051 HOSTNAME={MA} LISTENIP=127.0.0.1 SKIP=fw TLSCONNECT=psk TLSACCEPT=psk TLSPSKIDENTITY={MA} TLSPSKFILE="{KHOA}"',
        # PHAI la cho mac dinh cua bo cai: khi nang ban MSI luon chep khoa ve day va bo qua TLSPSKFILE; de noi khac thi ban chep nay ai cung doc duoc (thu that 23/12/2026)
        "khoa_tep": r"C:\Program Files\Zabbix Agent 2\psk.key",
        "tep_cau_hinh": r"C:\Program Files\Zabbix Agent 2\zabbix_agent2.conf",
        "tham_so_go": "/x {MA} /qn /norestart", "ten_go": "Zabbix Agent 2 (*",        # khong khop agent ban 1 ("Zabbix Agent (64-bit)") hay goi plugin ("Zabbix Agent 2 Plugins")
        "ma_thoat_ok": MA_OK,
        "sao_luu": [r"C:\Program Files\Zabbix Agent 2\zabbix_agent2.conf"],
        "don_sau_go": [r"C:\Program Files\Zabbix Agent 2", r"C:\Program Files\Zabbix Agent 2\psk.key"],      # thu muc: chi xoa neu rong (giu tep nguoi dung); tep khoa: xoa han
        "chi_x86_64": True,
        "khong_tren_pi": "Máy chủ Zabbix không chạy được trên Raspberry Pi, nên Console này không cài được agent Zabbix.",
    },
}

_RE_SHA = re.compile(r"[0-9a-f]{64}")
_RE_VER = re.compile(r"\d+(?:\.\d+){1,3}")


def lay(ma):
    return DANH_MUC.get(ma)


def so_ban(s):
    """'5.0.0.1234' -> (5, 0, 0, 1234); khong doc duoc -> None. Chi so 3 phan dau (ban phat hanh) khi so sanh voi danh muc."""
    m = _RE_VER.search(str(s or ""))
    return tuple(int(x) for x in m.group(0).split(".")) if m else None


def cu_hon(ban_may, ban_moi):
    a, b = so_ban(ban_may), so_ban(ban_moi)
    return bool(a and b and a[:3] < b[:3])


def kiem_danh_muc():
    """Loi cau truc danh muc (de test): moi muc du truong, SHA-256 hop le, URL https."""
    loi = []
    for ma, a in DANH_MUC.items():
        for k in ("ten", "ban", "loai", "url", "sha256", "hang_ky", "dich_vu", "tep_ban", "tham_so_cai", "tham_so_go", "ma_thoat_ok", "sao_luu", "don_sau_go"):
            if k not in a or a[k] in (None, ""):
                loi.append(f"{ma}: thiếu {k}")
        if not _RE_SHA.fullmatch(a.get("sha256", "")):
            loi.append(f"{ma}: sha256 sai")
        if not a.get("url", "").startswith("https://"):
            loi.append(f"{ma}: url không phải https")
        if not re.fullmatch(r"[a-z0-9-]{2,20}", ma):
            loi.append(f"{ma}: mã agent sai")
    return loi
