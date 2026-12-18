"""wazuh-5: sua sau soat NV8 vong 2 (V2-1..V2-8). Phan thuan (khong Docker)."""
import os
import sys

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
