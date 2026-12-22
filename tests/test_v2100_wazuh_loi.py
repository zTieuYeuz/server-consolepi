"""wazuh-1 (giai doan 1): phan LOI thuan (khong Docker): kiem RAM, bi mat, luat nft, compose, lenh cai agent. Moi diem co doi chung."""
import hashlib
import json
import re
import subprocess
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


def test_nft_chi_dung_bang_rieng_va_container_chi_co_danh_sach_cho_phep():
    t = W.nft_luat(uid_nginx=33, resolvers=["127.0.0.53", "::1"])
    assert t.startswith("add table inet console_wazuh\ndelete table inet console_wazuh\n")
    assert t.count("table inet") == 3 and "console_kuma" not in t        # add+delete+dinh nghia: khong dong den bang nao khac
    cg = [d for d in t.splitlines() if 'socket cgroupv2 level 1 "cswazuh.slice" fib daddr type local' in d]
    tcp = next(d for d in cg if "l4proto tcp th dport !=" in d)
    udp = next(d for d in cg if "l4proto udp th dport !=" in d)          # W2: danh sach CHO PHEP, ca TCP lan UDP; chi 'ct state new' (goi tra loi cua ket noi vao cong Wazuh van di)
    for d in (tcp, udp):
        assert "ct state new" in d and "{ 9200, 9300, 9600, 5601, 55000, 1514, 1516, 1517 }" in d
    for cam in ("22", "8443", "21114", "5000", "8880", "3001", "4822", "69", "67", "445", "53", "514", "1515"):
        assert not any(" %s," % cam in d or " %s }" % cam in d for d in (tcp, udp)), cam      # khong cong nao ngoai danh sach duoc phep
    assert "dport 5601 fib daddr type local meta skuid != { 0, 33 }" in t      # 5601: root + nginx
    dong = next(d for d in t.splitlines() if "skuid != 0 " in d)
    assert "{ 9200, 55000, 9300, 9600, 1516, 1515 }" in dong and "33" not in dong      # W4: 9300, 1516, 1515 them vao; KHONG cho nginx
    assert "ip daddr 127.0.0.53" in t and "ip6 daddr ::1" in t and t.count("th dport 53 accept") == 2      # DNS chi toi resolver cua may (127.0.0.53), khong phai moi cong 53 local
    assert "tcp dport 8446 accept" in t                                  # nguon rieng cua Wazuh mo ra LAN
    assert "dport { 9200, 5601, 55000, 9300, 9600, 1516, 1515 } drop" in t      # W3: 1515 dong tu LAN cung cac cong noi bo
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


@pytest.mark.parametrize("xau,kq", [("10.1.2.0/24, 192.168.1.5;fd00::/48\n10.1.2.0/24", "10.1.2.0/24, 192.168.1.5, fd00::/48"), ("10.1.2.3", "10.1.2.3"),
                                    ("10.1.2.0/24, 0.0.0.0/0", None), ("10.1.2.0/24, x", None), (" , ", None), ("", None), (None, None),
                                    (",".join("10.0.0.%d" % i for i in range(1, 34)), None)])
def test_ds_syslog_nhieu_dai(xau, kq):
    assert W.chuan_ds_syslog(xau) == kq


def test_nft_syslog_nhieu_dai_moi_dai_mot_luat_roi_moi_drop():
    ds = [d.strip() for d in W.nft_luat(33, syslog=True, dai_ip="10.1.2.0/24, 192.168.1.5, fd00::/48").splitlines() if "dport 514" in d]
    assert [d.split(" meta")[0] for d in ds[:3]] == ["ip saddr 10.1.2.0/24", "ip saddr 192.168.1.5", "ip6 saddr fd00::/48"]
    assert all(d.endswith("accept") for d in ds[:3]) and ds[3].endswith("drop") and len(ds) == 4
    with pytest.raises(ValueError):
        W.nft_luat(33, syslog=True, dai_ip="10.1.2.0/24, x }")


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


# ------------------------------------------------------------------------------------------------- wazuh-3: C, D
def test_nft_resolver_la_dau_vao_da_loc():
    t = W.nft_luat(33, resolvers=[])
    assert "th dport 53 accept" not in t          # khong co resolver cuc bo -> khong co ngoai le DNS
    with pytest.raises(ValueError):
        W.nft_luat(33, resolvers=["1.2.3.4; flush ruleset"])


def test_resolver_cuc_bo_doc_resolv_conf(tmp_path):
    f = tmp_path / "r"
    f.write_text("# x\nnameserver 127.0.0.53\nnameserver fe80::1%eth0\nnameserver bad\nnameserver 127.0.0.53\nsearch .\n")
    assert W.resolver_cuc_bo(str(f)) == ["127.0.0.53", "fe80::1"]
    assert W.resolver_cuc_bo(str(tmp_path / "khong-co")) == []


def test_sao_cau_hinh_0600_thu_muc_0700_giu_3_ban(tmp_path, monkeypatch):
    goc, dl, bm = tmp_path / "goc", tmp_path / "dl", tmp_path / "bm"
    for d in (goc, dl, bm):
        d.mkdir()
    (bm / "k").write_text("bi-mat")
    (goc / "backups").mkdir(mode=0o755)
    os.chmod(goc / "backups", 0o755)
    for n in ("wazuh-truoc-capnhat-20200101-000001.tar.gz", "wazuh-truoc-capnhat-20200101-000002.tar.gz", "wazuh-truoc-capnhat-20200101-000003.tar.gz"):
        (goc / "backups" / n).write_text("cu")
        os.chmod(goc / "backups" / n, 0o644)
    monkeypatch.setattr(W.DD, "GOC", str(goc))
    monkeypatch.setattr(W, "dir_du_lieu", lambda: str(dl))
    monkeypatch.setattr(W, "dir_bi_mat", lambda: str(bm))
    W._sao_cau_hinh()
    ds = sorted(os.listdir(goc / "backups"))
    assert len(ds) == W.GIU_BAN_SAO == 3 and "wazuh-truoc-capnhat-20200101-000001.tar.gz" not in ds
    assert oct(os.stat(goc / "backups").st_mode & 0o777) == "0o700"
    assert all(oct(os.stat(goc / "backups" / n).st_mode & 0o777) == "0o600" for n in ds)      # ca ban cu 0644 duoc siet lai


def test_slice_co_tran_bo_nho_ram_tru_2gb():
    mi = "MemTotal:        8000000 kB\n"
    assert "MemoryMax=%d" % (8000000 * 1024 - 2 * 1024 ** 3) in W.slice_unit(mi)
    assert "MemoryMax=%d" % 1024 ** 3 in W.slice_unit("MemTotal: 1000000 kB\n")      # RAM it: toi thieu 1 GB
    assert "MemoryMax=%d" % 1024 ** 3 in W.slice_unit("")


def test_ghim_script_chung_chi_va_digest_anh_theo_ban_da_duyet():
    assert re.fullmatch(r"[0-9a-f]{64}", W.PIN_SCRIPT_CHUNG_CHI[W.PHIEN_BAN])
    pin = W.PIN_ANH[W.PHIEN_BAN]
    assert set(pin) == {"manager", "indexer", "dashboard", "agent", "rsyslog"} and all(re.fullmatch(r"sha256:[0-9a-f]{64}", v) for v in pin.values())
    c = W.compose(W.PHIEN_BAN)                                            # khong truyen digest: van ghim theo ban da duyet
    for v in pin.values():
        assert "@" + v in c
    assert W.ghim_digest(W.PHIEN_BAN) == pin                              # khong tin ket qua keo theo the
    assert "@sha256" not in W.compose("5.0.9")                            # ban chua duyet: giu the (ghim lan dau sau khi keo)


def test_script_chung_chi_khac_ban_da_duyet_thi_khong_chay(tmp_path, monkeypatch):
    class R:
        def __enter__(s): return s
        def __exit__(s, *a): return False
        def read(s, n): return b"echo doc-hai\n"
    monkeypatch.setattr(W, "dir_bi_mat", lambda: str(tmp_path))
    monkeypatch.setattr(W.urllib.request, "urlopen", lambda *a, **k: R())
    monkeypatch.setattr(W, "_chay", lambda *a, **k: pytest.fail("khong duoc chay container khi sha256 khong khop"))
    with pytest.raises(RuntimeError, match="sha256"):
        W._sinh_chung_chi()


def test_ket_qua_chung_chi_co_lien_ket_bi_tu_choi(tmp_path, monkeypatch):
    noi_dung = b"#!/bin/bash\n"
    class R:
        def __enter__(s): return s
        def __exit__(s, *a): return False
        def read(s, n): return noi_dung
    monkeypatch.setitem(W.PIN_SCRIPT_CHUNG_CHI, W.PHIEN_BAN, hashlib.sha256(noi_dung).hexdigest())
    monkeypatch.setattr(W, "dir_bi_mat", lambda: str(tmp_path))
    monkeypatch.setattr(W.urllib.request, "urlopen", lambda *a, **k: R())
    monkeypatch.setattr(W, "_ip_may", lambda: ["10.0.0.5"])
    def gia(lenh, **k):          # container "doc hai": dat lien ket tro ra tep host
        tmp = lenh[lenh.index("-v") + 1].split(":")[0]
        os.makedirs(tmp + "/wazuh-certificates")
        open(tmp + "/wazuh-certificates/root-ca.pem", "w").write("x")
        os.symlink("/etc/shadow", tmp + "/wazuh-certificates/wazuh.manager.pem")
        return subprocess.CompletedProcess(lenh, 0, "", "")
    monkeypatch.setattr(W, "_chay", gia)
    with pytest.raises(RuntimeError, match="liên kết"):
        W._sinh_chung_chi()
    assert not os.path.exists(tmp_path / "certs")          # chua chmod/chown gi theo lien ket


def test_id_container_trung_nhom_co_thanh_vien_hoac_nguoi_dang_nhap_thi_bao():
    from types import SimpleNamespace as N
    assert W.kiem_id_container(lambda i: N(gr_name="lxd", gr_mem=["pi"]), lambda i: (_ for _ in ()).throw(KeyError(i))) != []
    assert W.kiem_id_container(lambda i: N(gr_name="x", gr_mem=[]), lambda i: N(pw_name="_apt", pw_shell="/usr/sbin/nologin")) == []      # nhom rong / tai khoan he thong: on
    assert "đăng nhập" in " ".join(W.kiem_id_container(lambda i: (_ for _ in ()).throw(KeyError(i)), lambda i: N(pw_name="pi", pw_shell="/bin/bash")))
    assert W.kiem_id_container(lambda i: (_ for _ in ()).throw(KeyError(i)), lambda i: (_ for _ in ()).throw(KeyError(i))) == []


def test_daemon_json_co_san_duoc_hop_nhat_khong_mat_khoa_cua_may():
    cu = json.dumps({"data-root": "/mnt/docker", "registry-mirrors": ["https://m"], "iptables": True, "bridge": "docker0"})
    moi, doi = W.hop_nhat_daemon(cu)
    d = json.loads(moi)
    assert d["data-root"] == "/mnt/docker" and d["registry-mirrors"] == ["https://m"]          # giu khoa cua may
    assert d["iptables"] is False and d["ip6tables"] is False and d["bridge"] == "none" and d["ip-masq"] is False
    assert doi == ["bridge", "iptables"]
    assert json.loads(W.hop_nhat_daemon("")[0]) == json.loads(W.docker_json())
    with pytest.raises(ValueError):
        W.hop_nhat_daemon("[1]")
    with pytest.raises(ValueError):
        W.hop_nhat_daemon("{hong")


def test_docker_dang_chay_voi_iptables_bat_thi_dung(tmp_path):
    (tmp_path / "docker0").write_text("")
    assert not W.docker_khong_dung_tuong_lua(str(tmp_path), lambda: "")[0]
    d2 = tmp_path / "ok"
    d2.mkdir()
    assert W.docker_khong_dung_tuong_lua(str(d2), lambda: "table inet cs {\n chain input {}\n}")[0]
    assert not W.docker_khong_dung_tuong_lua(str(d2), lambda: ":DOCKER - [0:0]\n")[0]
    assert not W.docker_khong_dung_tuong_lua(str(d2), lambda: "table ip nat {\n  chain DOCKER {\n")[0]


def test_token_ghi_danh_dung_mot_lan_va_het_han(monkeypatch):
    monkeypatch.setattr(W.ssl, "create_default_context", lambda **k: None)
    gui = []
    class Rp:
        def __init__(s, t): s.t = t
        def read(s): return s.t
    def mo(req, **k):
        if "authenticate" in req.full_url:
            return Rp(b"jwt")
        gui.append(json.loads(req.data))
        return Rp(b'{"data": {"token": "tttt"}}')
    assert W.tao_token_agent("10.0.0.1", "mk", mo=mo) == ("tttt", "")
    assert gui[0]["max_uses"] == 1 and gui[0]["ttl"] == "24h"


def test_api_yaml_dat_host_loopback_idempotent():
    mau = "# template\n\n# host: ['0.0.0.0', '::']\n# port: 55000\n"
    moi, doi = W.api_yaml_loopback(mau)
    assert doi and moi.endswith("host: ['127.0.0.1']\n") and "# port: 55000" in moi        # giu phan con lai, chi them 1 dong
    assert W.api_yaml_loopback(moi) == (moi, False)
    moi2, doi2 = W.api_yaml_loopback("host: ['0.0.0.0', '::']\nport: 55000\n")
    assert doi2 and moi2 == "host: ['127.0.0.1']\nport: 55000\n"
    assert W.api_yaml_loopback("") == ("host: ['127.0.0.1']\n", True)


def test_ap_api_loopback_khong_theo_lien_ket(tmp_path, monkeypatch):
    d = tmp_path / "volumes" / "api-configuration"
    d.mkdir(parents=True)
    bi_mat = tmp_path / "host-bi-mat"
    bi_mat.write_text("host: ['0.0.0.0']\n")
    os.symlink(bi_mat, d / "api.yaml")                      # container doc hai doi api.yaml thanh lien ket toi tep host
    monkeypatch.setattr(W, "dir_du_lieu", lambda: str(tmp_path))
    monkeypatch.setattr(W, "_chay", lambda *a, **k: pytest.fail("khong duoc khoi dong lai khi tep la lien ket"))
    ok, tb = W.ap_api_loopback()
    assert not ok and bi_mat.read_text() == "host: ['0.0.0.0']\n"


def test_docker_tuong_lua_thieu_cong_cu_thi_dung(monkeypatch, tmp_path):
    def hong(*a, **k):
        raise FileNotFoundError("iptables-save")
    monkeypatch.setattr(W, "_chay", hong)
    ok, ly = W.docker_khong_dung_tuong_lua(dir_net=str(tmp_path))
    assert not ok and "iptables-save" in ly


def test_netdev_so_101_khong_chan_bat_ma_duoc_doi_so():
    """Debian 13: netdev=101 co administrator (bo cai them vao). Khong chan bat, nhung nhom khac van bi chan."""
    from types import SimpleNamespace as N
    nd = lambda i: N(gr_name="netdev", gr_mem=["administrator"])      # noqa: E731
    khong = lambda i: (_ for _ in ()).throw(KeyError(i))              # noqa: E731
    assert W.kiem_id_container(nd, khong) != []
    assert W.kiem_id_container(nd, khong, bo_qua_netdev=True) == []
    assert W.kiem_id_container(lambda i: N(gr_name="lxd", gr_mem=["pi"]), khong, bo_qua_netdev=True) != []

    lenh = []
    cho = lambda l, **kw: lenh.append(l) or N(returncode=0, stdout="", stderr="")      # noqa: E731
    ok, _ = W.doi_so_nhom_netdev(nd, lambda: [N(gr_gid=101), N(gr_gid=998), N(gr_gid=997)], cho)
    assert ok and lenh[0] == ["groupmod", "-g", "996", "netdev"]
    assert lenh[1][:5] == ["find", "/", "-xdev", "-gid", "101"] and "996" in lenh[1]
    lenh.clear()
    assert W.doi_so_nhom_netdev(lambda i: N(gr_name="lxd", gr_mem=["pi"]), lambda: [], cho) == (True, "") and lenh == []      # khong dung toi nhom khac
    assert W.doi_so_nhom_netdev(khong, lambda: [], cho) == (True, "") and lenh == []
    bad = lambda l, **kw: N(returncode=8, stdout="", stderr="loi")      # noqa: E731
    ok, tb = W.doi_so_nhom_netdev(nd, lambda: [N(gr_gid=101)], bad)
    assert not ok and "netdev" in tb
