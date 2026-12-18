"""wazuh-1 giai doan 3: dang nhap mot lan (sua tep bao mat cua anh 5.0.0 THAT), heap, cau hinh chung chi."""
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from consolesystem.core import wazuh as W  # noqa: E402

CFG = open(os.path.join(os.path.dirname(__file__), "fixtures", "wazuh500-security-config.yml"), encoding="utf-8").read()
RM = 'all_access:\n  reserved: false\n  backend_roles:\n  - "admin"\n  description: "Maps admin to all_access"\nkibana_server:\n  reserved: true\n'


def test_sua_bao_mat_bat_xff_va_proxy_giu_basic():
    c, m, r = W.sua_bao_mat(CFG, RM, "_meta:\n  type: roles\n")
    assert re.search(r"xff:\s*\n\s*enabled: true\s*\n\s*internalProxies: '127\\.0\\.0\\.1'", c)
    assert re.search(r"proxy_auth_domain:.*?http_enabled: true", c, re.S)
    assert re.search(r"basic_internal_auth_domain:.*?http_enabled: true", c, re.S)       # tai khoan he thong van vao bang basic
    assert re.search(r"jwt_auth_domain:.*?http_enabled: false", c, re.S) and "anonymous_auth_enabled: false" in c
    assert '- "cs_wazuh_admin"' in m and "cs_wazuh_read:" in m and "cs_wazuh_read:" in r
    assert "kibana_read_only" not in m        # vai nay lam app wz-home 'Application Not Found' voi vai chi xem (wazuh-4)


def test_sua_bao_mat_tep_doi_dang_thi_bao_loi():
    with pytest.raises(ValueError):
        W.sua_bao_mat("config:\n  dynamic: {}\n", RM, "")
    with pytest.raises(ValueError):
        W.sua_bao_mat(CFG, "other:\n  x: 1\n", "")


def test_vai_doc_khong_co_quyen_ghi_chi_muc_wazuh():
    assert "indices_all" not in W.VAI_DOC and "write" not in W.VAI_DOC and '".kibana*"' in W.VAI_DOC
    assert re.search(r'index_patterns: \["\*"\]\n\s+allowed_actions: \["read"', W.VAI_DOC)


@pytest.mark.parametrize("kb,heap", [(7_900_000, "1g"), (16_000_000, "3g"), (33_000_000, "7g"), (400_000_000, "31g"), (0, "1g")])
def test_heap_theo_ram(kb, heap):
    assert W.heap_cho("MemTotal:   %d kB\n" % kb) == heap


def test_heap_khong_doc_duoc_ram_thi_toi_thieu():
    assert W.heap_cho("") == "1g"


def test_cau_hinh_chung_chi_la_danh_sach_khoi_va_manager_co_ip_may():
    y = W.cau_hinh_chung_chi(["10.1.2.3", "127.0.0.1", "10.1.2.3"])
    assert y.count('"10.1.2.3"') == 1 and "wazuh.manager" in y
    man = y.split("manager:")[1].split("dashboard:")[0]
    assert '"10.1.2.3"' in man and '"127.0.0.1"' in man
    ind = y.split("indexer:")[1].split("manager:")[0]
    assert "10.1.2.3" not in ind                                  # Indexer/Dashboard chi loopback


def test_dashboard_khoi_o_goc_khong_basepath_va_proxy():
    assert "basePath" not in W.DASH_KHOI and "rewriteBasePath" not in W.DASH_KHOI          # nguon rieng: Wazuh o goc (/)
    assert 'auth.type: "proxy"' in W.DASH_KHOI and W.DASH_KHOI.startswith(W._DANH_DAU)


def test_ap_luat_api_chay_trong_container_manager_khong_dua_mat_khau_qua_tien_trinh(monkeypatch):
    got = {}

    def gia(lenh, **kw):
        got.update(lenh=lenh, inp=kw.get("input"))
        return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()
    monkeypatch.setattr(W, "_chay", gia)
    assert W.ap_luat_api() == (True, "")
    assert got["lenh"][:4] == ["docker", "exec", "-i", W.MANAGER] and got["lenh"][-4:] == ["cs_wazuh_admin", "1", "cs_wazuh_read", "2"]
    assert "/run/secrets/wazuh-credentials" in got["inp"] and "WAZUH_MANAGER_API_PASSWORD" not in " ".join(got["lenh"])


def test_ap_luat_api_loi_thi_bao_khong_nuot(monkeypatch):
    monkeypatch.setattr(W, "_chay", lambda l, **k: type("R", (), {"returncode": 1, "stdout": "", "stderr": "khong lay duoc token API"})())
    ok, tb = W.ap_luat_api()
    assert not ok and "token" in tb


def test_thu_het_token_api_goi_revoke_trong_manager_va_bao_loi(monkeypatch):
    got = []
    monkeypatch.setattr(W, "_chay", lambda l, **k: (got.append(l), type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})())[1])
    assert W.thu_het_token_api() is True
    assert got[0][:3] == ["docker", "exec", W.MANAGER] and "/security/user/revoke" in got[0][-1] and "-X PUT" in got[0][-1]
    monkeypatch.setattr(W, "_chay", lambda l, **k: type("R", (), {"returncode": 1, "stdout": "", "stderr": "x"})())
    assert W.thu_het_token_api() is False


def test_heap_dang_dung_doc_tu_compose_va_compose_ghim_digest():
    c = W.compose("5.0.0", "2g", {"manager": "sha256:" + "a" * 64, "indexer": "sha256:" + "b" * 64, "dashboard": "sha256:" + "c" * 64})
    assert W.heap_dang_dung(c) == "2g" and W.heap_dang_dung("khong co") is None
    assert "wazuh/wazuh-manager:5.0.0@sha256:" + "a" * 64 in c and "wazuh/wazuh-indexer:5.0.0@sha256:" + "b" * 64 in c and W.ban_dang_chay is not None


def test_ghim_digest_du_ba_anh_hoac_khong_ghim(monkeypatch):
    d = "docker.io/wazuh/x@sha256:" + "d" * 64 + "\n"
    monkeypatch.setattr(W, "_chay", lambda l, **k: type("R", (), {"returncode": 0, "stdout": d, "stderr": ""})())
    assert set(W.ghim_digest("5.0.7")) == {"manager", "indexer", "dashboard", "agent", "rsyslog"}
    n = {"i": 0}

    def thieu(l, **k):
        n["i"] += 1
        return type("R", (), {"returncode": 0 if n["i"] < 3 else 1, "stdout": d, "stderr": ""})()
    monkeypatch.setattr(W, "_chay", thieu)
    assert W.ghim_digest("5.0.7") == {}


@pytest.mark.parametrize("json_get", ['{"data": {"affected_items": [{"id": 100, "name": "cs_wazuh_admin"}]}}', '{"data": {"affected_items": [{"name": "cs_wazuh_admin", "id": 100}]}}',
                                      '{"data": {"affected_items": [{"name": "khac", "id": 7}, {"id": 100, "name": "cs_wazuh_admin"}]}}'])
def test_script_api_doc_id_luat_bat_ke_thu_tu_khoa(tmp_path, json_get):
    """Chay SCRIPT_API that bang bash voi 'curl' gia: thu tu khoa JSON cua Wazuh API da doi giua cac lan goi that."""
    import subprocess
    cred = tmp_path / "cred"
    cred.write_text("WAZUH_MANAGER_API_PASSWORD=x\n")
    (tmp_path / "curl").write_text('#!/bin/bash\nargs="$*"\ncase "$args" in\n *authenticate*) echo eyJxyz;;\n *"-X GET"*) echo \'' + json_get + '\';;\n *"-X POST"*"/roles/"*) echo \'{"error": 0}\';;\n *) echo \'{"error": 1}\';;\nesac\n')
    (tmp_path / "curl").chmod(0o755)
    kich = W.SCRIPT_API.replace("/run/secrets/wazuh-credentials", str(cred)).replace("seq 1 40", "seq 1 1")
    r = subprocess.run(["bash", "-s", "--", "cs_wazuh_admin", "1"], input=kich, capture_output=True, text=True, env={"PATH": str(tmp_path) + ":/usr/bin:/bin"})
    assert r.returncode == 0, r.stderr


def test_compose_khong_tu_chay_khi_khoi_dong_may():
    c = W.compose("5.0.0")
    assert c.count('restart: "no"') == 5 and "unless-stopped" not in c and "always" not in c.replace("# ", "")


def test_khoi_dong_nap_nft_truoc_roi_moi_chay_container(monkeypatch, tmp_path):
    import time as _t
    thu = []
    monkeypatch.delenv("CONSOLE_PI_DATA", raising=False)
    monkeypatch.setattr(W.os, "geteuid", lambda: 0)
    monkeypatch.setattr(W, "dang_bat", lambda: True)
    monkeypatch.setattr(W, "nap_tuong_lua", lambda *a, **k: (thu.append("nft"), (True, ""))[1])
    monkeypatch.setattr(W, "_ghi_nginx", lambda: (thu.append("nginx"), (True, ""))[1])
    monkeypatch.setattr(W, "_lenh_compose", lambda a: ["compose"] + list(a))
    monkeypatch.setattr(W, "_chay", lambda l, **k: (thu.append(" ".join(l)), type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})())[1])
    monkeypatch.setattr(W.threading, "Thread", lambda target, daemon: type("T", (), {"start": lambda s: target()})())
    W.khoi_dong()
    assert thu == ["systemctl start cswazuh.slice", "nft", "nginx", "docker info", "compose up -d"]
    thu.clear()
    monkeypatch.setattr(W, "nap_tuong_lua", lambda *a, **k: (thu.append("nft"), (False, "loi"))[1])
    W.khoi_dong()
    assert thu == ["systemctl start cswazuh.slice", "nft"]        # nft loi -> KHONG chay container (khong de cong API tran ra LAN)


def test_dat_san_sang_ghi_co(tmp_path, monkeypatch):
    monkeypatch.setattr(W.DD, "THU_MUC_DU_LIEU", str(tmp_path))
    W._dat_san_sang()
    assert W.san_sang()
    assert os.path.exists(tmp_path / "wazuh.san-sang")
