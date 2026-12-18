"""wazuh-1 (giai doan 1): phan LOI thuan (khong Docker): kiem RAM, bi mat, luat nft, compose, lenh cai agent. Moi diem co doi chung."""
import json
import os
import stat
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from consolesystem.core import wazuh as W  # noqa: E402


def test_ram_duoi_8gb_khong_cho_bat():
    ok, tb = W.kiem_ram("MemTotal:        4000000 kB\n")
    assert not ok and "8 GB" in tb


def test_ram_may_8gb_that_van_duoc():       # may '8 GB' bao MemTotal ~7.9 GB (nhan tru ma hach nhan)
    assert W.kiem_ram("MemTotal:        8129000 kB\n")[0]
    assert not W.kiem_ram("MemTotal:        7000000 kB\n")[0]


def test_ram_khong_doc_duoc_thi_tu_choi():
    assert not W.kiem_ram("rac")[0]


def test_bi_mat_manh_va_khac_nhau(tmp_path):
    b = W.sinh_bi_mat()
    assert len(set(b.values())) == 5
    cho_phep = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.,_+:@%^=~-")      # luat mat khau cua Wazuh 5.0 (password-policy.sh): 12-64, 4 loai
    for v in b.values():
        assert 12 <= len(v) <= 64 and set(v) <= cho_phep and any(c.isupper() for c in v) and any(c.islower() for c in v) and any(c.isdigit() for c in v) and any(c in W.KY_TU_DAC_BIET for c in v)
    assert W.sinh_bi_mat() != b


def test_luu_bi_mat_quyen_600_va_khong_ghi_de(tmp_path):
    f = str(tmp_path / "s" / "bi-mat.json")
    b = W.bao_dam_bi_mat(f)
    assert stat.S_IMODE(os.stat(f).st_mode) == 0o600 and stat.S_IMODE(os.stat(os.path.dirname(f)).st_mode) == 0o700
    assert W.bao_dam_bi_mat(f) == b                          # lan 2 giu nguyen (khong doi mat khau da dung de khoi tao Indexer)
    json.load(open(f))
    for ten, khoa in W.TEP_BI_MAT.items():                    # moi container chi nhan tep cua minh, 600
        e = os.path.join(os.path.dirname(f), "credentials", ten + ".env")
        assert stat.S_IMODE(os.stat(e).st_mode) == 0o600
        assert {l.split("=")[0] for l in open(e).read().split()} == set(khoa)


@pytest.mark.parametrize("xau", ["10.0.0.0/8", "192.168.1.5", "2001:db8::/32"])
def test_dai_syslog_hop_le(xau):
    assert W.dai_syslog_hop_le(xau)


@pytest.mark.parametrize("xau", ["", "any", "10.0.0.1; flush ruleset", "10.0.0.0/33", "0.0.0.0/0", "::/0", "10.0.0.1,10.0.0.2 }", "a" * 300])
def test_dai_syslog_xau_xau_bi_tu_choi(xau):
    assert not W.dai_syslog_hop_le(xau)


def test_nft_chi_dung_bang_rieng_va_chan_cong_noi_bo():
    t = W.nft_luat(uid_nginx=33)
    assert t.startswith("add table inet console_wazuh\ndelete table inet console_wazuh\n")
    assert t.count("table inet") == 3 and "console_kuma" not in t        # add+delete+dinh nghia: khong dong den bang nao khac
    for p in ("5000", "8880", "8001-8012", "3001", "4822"):
        assert p in t
    assert "cswazuh.slice" in t and "dport 5601 fib daddr type local meta skuid != { 0, 33 }" in t      # 5601: root + nginx
    assert "dport { 9200, 55000 } fib daddr type local meta skuid != 0 " in t and "33 }" not in t.split("9200, 55000 }")[1].split("\n")[0]      # 9200/55000: KHONG cho nginx
    for dong in t.splitlines():                                          # moi luat loopback IPv4 phai co ban IPv6 (hook bao mat)
        if "ip daddr 127.0.0.0/8" in dong:
            assert dong.replace("ip daddr 127.0.0.0/8", "ip6 daddr ::1") in t
    assert "{ 3001," in t
    assert "dport 514" in t and "drop" in t                              # tat syslog: 514 bi chan


def test_nft_bat_syslog_chi_mo_dung_dai():
    tat = W.nft_luat(33)
    bat = W.nft_luat(33, syslog=True, dai_ip="10.1.2.0/24")
    assert "10.1.2.0/24" not in tat and "10.1.2.0/24" in bat
    assert "accept" in bat.split("dport 514", 1)[1].split("\n")[0]
    with pytest.raises(ValueError):
        W.nft_luat(33, syslog=True, dai_ip="x; flush ruleset")
    with pytest.raises(ValueError):
        W.nft_luat("33; flush ruleset")


def test_compose_khong_lo_cong_va_dung_heap_va_cgroup():
    c = W.compose("5.0.0", heap="1g")
    assert "network_mode: host" in c and "cgroup_parent: cswazuh.slice" in c
    assert "-Xms1g -Xmx1g" in c and "5.0.0" in c
    assert "ports:" not in c and "SecretPassword" not in c and "PASSWORD=kibanaserver" not in c
    assert "/var/lib/console-system" not in c and "${CS_WAZUH_NHO}" in c and "${CS_WAZUH_LON}" in c
    for ten in W.VOLUME:                                         # moi volume cua wazuh-docker v5.0.0 deu tro vao thu muc cua Console (mat 1 cai = mat du lieu khi cap nhat)
        assert ten + ": {driver: local, driver_opts: {type: none, o: bind" in c
    for mot_dung in ("api/configuration", "/etc/wazuh-manager", "var/multigroups", "/var/wazuh-manager/data", "wazuh-dashboard/plugins/wazuh/public/assets/custom"):
        assert mot_dung in c
    assert "SERVER_HOST=127.0.0.1" in c and "network.host=127.0.0.1" in c and "x-proxy-user" in c


def test_compose_heap_la_tham_so_hop_le():
    with pytest.raises(ValueError):
        W.compose("5.0.0", heap="1g; rm -rf /")
    with pytest.raises(ValueError):
        W.compose("5.0.0 && x")


def test_lenh_cai_agent_dien_san_ip_va_ban():
    tok = "eyJ2ZXIiOjEs" + "a" * 30
    w, l = W.lenh_cai_agent("192.168.1.10", "5.0.0", tok)
    assert "WAZUH_ENROLLMENT_TOKEN='%s'" % tok in w and "production/5.x/windows/wazuh-agent-5.0.0.msi" in w and "WazuhSvc" in w
    assert "production/5.x/apt/pool/main/w/wazuh-agent/wazuh-agent_5.0.0_amd64.deb" in l and tok in l and "5.0.0-1" not in l + w      # URL co '-1' tra 403
    for xau in ("1.2.3.4'; calc", "1.2.3.4"):
        with pytest.raises(ValueError):
            W.lenh_cai_agent(xau + "x", "5.0.0", tok)
    with pytest.raises(ValueError):
        W.lenh_cai_agent("1.2.3.4", "5.0.0", "x'; calc; '" + "a" * 30)
