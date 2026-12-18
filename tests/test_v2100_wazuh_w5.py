"""wazuh-5: sua sau soat NV8 vong 2 (V2-1..V2-8). Phan thuan (khong Docker)."""
import os
import sys
import time

import pytest
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from consolesystem.core import wazuh as W  # noqa: E402
from consolesystem.core import wazuh_syslog as SL  # noqa: E402

DICH_VU = ("wazuh.manager", "wazuh.indexer", "wazuh.dashboard", "syslog.rsyslog", "syslog.agent")


def _dv():
    return yaml.safe_load(W.compose("5.0.0", "1g"))["services"]


@pytest.mark.parametrize("ten", DICH_VU)
def test_v21_moi_container_bo_het_quyen_khong_net_raw(ten):
    s = _dv()[ten]
    assert s["cap_drop"] == ["ALL"] and "no-new-privileges:true" in s["security_opt"]
    them = set(s.get("cap_add", []))
    assert not them & {"NET_RAW", "NET_ADMIN", "SYS_ADMIN", "SYS_PTRACE", "MKNOD", "SETFCAP", "AUDIT_WRITE"}
    assert "DAC_READ_SEARCH" not in them or ten == "syslog.agent"
    assert not s.get("privileged")


def test_v21_agent_syslog_chi_doc_active_response_tat_nhom_rieng():
    s = _dv()["syslog.agent"]
    assert s["read_only"] is True and any(t.startswith("/var/ossec/var") for t in s["tmpfs"])
    conf = SL.ossec_conf()
    assert "<active-response>\n    <disabled>yes</disabled>" in conf
    assert "<groups>%s</groups>" % W.NHOM_AGENT_SYSLOG in conf and W.NHOM_AGENT_SYSLOG != "default"


def test_v21_nft_chan_broadcast_multicast_tu_slice():
    t = W.nft_luat(1000, resolvers=[])
    assert 'socket cgroupv2 level 1 "%s" fib daddr type { broadcast, multicast } drop' % W.SLICE in t


def test_v21_container_sinh_chung_chi_theo_digest_va_bo_quyen():
    c = W.lenh_chay_chung_chi("/t", "5.0.0", "true")
    anh = c[c.index("-w") + 2]
    assert anh.endswith("@" + W.PIN_ANH["5.0.0"]["manager"])
    assert c[c.index("--cap-drop") + 1] == "ALL" and "NET_RAW" not in c and "no-new-privileges:true" in c and "--read-only" in c and c[c.index("--network") + 1] == "none"
    assert "@" not in W.lenh_chay_chung_chi("/t", "9.9.9", "true")[-3]       # ban chua ghim: giu the (ghim lan dau)


def test_v21_tao_nhom_agent_co_roi_khong_tao_lai(monkeypatch, tmp_path):
    monkeypatch.setattr(W, "dir_bi_mat", lambda: str(tmp_path))
    monkeypatch.setattr(W.ssl, "create_default_context", lambda **k: None)
    goi = []

    class R:
        def __init__(s, b):
            s.b = b

        def read(s):
            return s.b

    def mo(req, timeout=0, context=None):
        goi.append((req.get_method(), req.full_url.split("55000")[1]))
        return R(b"tok" if "authenticate" in req.full_url else (b'{"data":{"affected_items":[{"name":"g"}]}}' if req.get_method() == "GET" else b"{}"))
    assert W.tao_nhom_agent("g", "x", mo) == (True, "")
    assert ("POST", "/groups") not in goi
    goi.clear()

    def mo2(req, timeout=0, context=None):
        goi.append((req.get_method(), req.full_url.split("55000")[1]))
        return R(b"tok" if "authenticate" in req.full_url else b'{"data":{"affected_items":[]}}')
    assert W.tao_nhom_agent("g", "x", mo2)[0] and ("POST", "/groups") in goi
    assert W.tao_nhom_agent("g", "x", lambda *a, **k: (_ for _ in ()).throw(OSError("x")))[0] is False


# ---- V2-2: gioi han dung luong + ratelimit + tu tat
def test_v22_rsyslog_ratelimit_ca_udp_va_tcp_va_quyen_tep():
    c = SL.rsyslog_conf()
    for g in ('input(type="imudp"', 'input(type="imtcp"'):
        d = [x for x in c.splitlines() if x.startswith(g)][0]
        assert 'ratelimit.burst="%d"' % SL.BURST in d and 'ratelimit.interval="1"' in d
    assert 'fileCreateMode="0640"' in c and "BURST" not in c


def test_v22_don_theo_dung_luong_xoa_cu_nhat_theo_ten_giu_hom_nay_va_ngay_mai(tmp_path):
    for i, n in enumerate(("switch-2026-12-14.log", "switch-2026-12-15.log", "switch-2026-12-16.log", "switch-2026-12-17.log")):
        p = tmp_path / n
        p.write_bytes(b"x" * 1000)
        os.utime(p, (1000 - i, 1000 - i))                                           # gio sua NGUOC thu tu ten: phai theo ten
    (tmp_path / "switch-2026-12-18.log").write_bytes(b"y" * 5000)                    # hom nay, to nhat
    (tmp_path / "switch-2026-12-19.log").write_bytes(b"")                            # ngay mai tao san (gio sua moi nhat)
    (tmp_path / "khac.log").write_bytes(b"z" * 5000)
    assert SL.don_theo_dung_luong(str(tmp_path), tran=7000, hom_nay="2026-12-18") == 7000    # xoa 12-14 va 12-15 (cu nhat theo ten)
    assert sorted(os.listdir(tmp_path)) == ["khac.log", "switch-2026-12-16.log", "switch-2026-12-17.log", "switch-2026-12-18.log", "switch-2026-12-19.log"]
    assert SL.don_theo_dung_luong(str(tmp_path), tran=10, hom_nay="2026-12-18") == 5000     # chi con hom nay + ngay mai: khong xoa nua
    assert (tmp_path / "switch-2026-12-18.log").read_bytes()[:1] == b"y"


def test_v22_o_gan_day_thi_bao_loi_doi_chung_o_du(tmp_path, monkeypatch):
    import collections
    du = collections.namedtuple("u", "total used free")
    monkeypatch.setattr(SL.shutil, "disk_usage", lambda p: du(100 * 2**30, 95 * 2**30, 5 * 2**30))
    assert "trống" in SL.dung_luong_loi(str(tmp_path))
    monkeypatch.setattr(SL.shutil, "disk_usage", lambda p: du(100 * 2**30, 50 * 2**30, 50 * 2**30))
    assert SL.dung_luong_loi(str(tmp_path)) == ""


def test_v22_tep_hom_nay_vuot_tran_thi_bao_loi(tmp_path, monkeypatch):
    monkeypatch.setattr(SL, "GIOI_HAN_BYTE", 100)
    (tmp_path / time.strftime("switch-%Y-%m-%d.log", time.gmtime())).write_bytes(b"x" * 500)
    assert "vượt giới hạn" in SL.dung_luong_loi(str(tmp_path))


def test_v22_tu_tat_ghi_doc_va_khong_bat_khi_o_day(tmp_path, monkeypatch):
    monkeypatch.setattr(W.DD, "THU_MUC_DU_LIEU", str(tmp_path))
    assert W.doc_tu_tat() == ""
    W.ghi_tu_tat("o day")
    assert W.doc_tu_tat() == "o day" and SL.trang_thai()["tu_tat"] == "o day"
    monkeypatch.setattr(SL, "dung_luong_loi", lambda goc=None: "O day.")
    ok, tb = W.dat_syslog(True, "192.168.1.0/24")
    assert not ok and "O day." in tb


def test_v22_doi_cau_hinh_rsyslog_doi_compose_de_tao_lai_container(monkeypatch):
    a = _dv()["syslog.rsyslog"]["environment"]
    monkeypatch.setattr(SL, "BURST", 7)
    b = yaml.safe_load(W.compose("5.0.0", "1g"))["services"]["syslog.rsyslog"]["environment"]
    assert a != b and a[0].startswith("CS_CONF_SHA=")


def test_v23_tep_ngay_tao_san_quyen_0640(tmp_path):
    SL.giu_tep_ngay(str(tmp_path))
    assert {oct(os.stat(tmp_path / n).st_mode & 0o777) for n in os.listdir(tmp_path)} == {"0o640"}


@pytest.mark.parametrize("dai,ok", [("192.168.1.0/24", True), ("10.0.0.0/8", True), ("192.168.1.5", True), ("fd00::/48", True),
                                    ("0.0.0.0/0", False), ("0.0.0.0/1", False), ("128.0.0.0/1", False), ("10.0.0.0/7", False), ("::/1", False), ("fd00::/16", False)])
def test_v23_dai_syslog_khong_cho_nua_internet(dai, ok):
    assert W.dai_syslog_hop_le(dai) is ok


def test_v24_khung_iframe_co_sandbox_khong_cho_dieu_huong_cua_so_chinh():
    import re
    ma = open(os.path.join(os.path.dirname(__file__), "..", "src/consolesystem/features/settings/wazuh_trang.py"), encoding="utf-8").read()
    sb = re.search(r'<iframe[^>]*sandbox="([^"]+)"', ma).group(1).split()
    assert "allow-scripts" in sb and "allow-same-origin" in sb and "allow-top-navigation" not in sb and "allow-top-navigation-by-user-activation" not in sb
