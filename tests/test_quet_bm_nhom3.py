"""Quet bao mat F17 (tien do PXE: so ban ghi khong vuot tran), F18 (cs-may.cmd: han muc ban ghi lich su moi theo IP)."""
import os
import sys

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))


def test_tiendo_cap_nhat_va_domain_khong_tao_ban_ghi_vo_han(tmp_path, monkeypatch):
    from consolesystem.features.deploy_os import tiendo as T
    monkeypatch.setattr(T, "FILE_LUU", str(tmp_path / "td.json"))
    monkeypatch.setattr(T, "_du_lieu", {})
    monkeypatch.setattr(T, "_da_nap", True)
    for i in range(300):
        T.cap_nhat("may%d" % i, 0, "xong")
        T.dat_domain("dm%d" % i, "da_vao")
    assert len(T._du_lieu) <= T.SO_MAY_GIU
    assert "dm299" in T._du_lieu                       # ban ghi moi nhat van duoc giu


def test_cs_may_han_muc_ban_ghi_moi_theo_ip(monkeypatch):
    from flask import Flask
    from consolesystem.features.deploy_os import pxe
    from ui import lichsu as LS, pxemenu as M
    monkeypatch.setattr(pxe, "dang_bat", lambda: True)
    monkeypatch.setattr(pxe, "_BAN_GHI_IP", {})
    monkeypatch.setattr(M, "muc_menu", lambda: [("Ten", "tm", "opt")])
    monkeypatch.setattr(M, "kichban_windows", lambda: [])
    ghi = []
    monkeypatch.setattr(LS, "bat_dau", lambda *a, **k: ghi.append(a) or "ma%d" % len(ghi))
    monkeypatch.setattr(LS, "sinh_cs_may_cmd", lambda *a, **k: "rem")
    monkeypatch.setattr(pxe._d, "driver_hop_model", lambda *a, **k: None)
    app = Flask(__name__)
    pxe.register_pxe(app)
    c = app.test_client()
    ma = []
    for i in range(60):
        r = c.get("/deployos/pxeboot/_ls/tm/x%012x/x41/x42/x43/x44/efi/cs-may.cmd" % i, environ_base={"REMOTE_ADDR": "10.0.0.5"})
        ma.append(r.status_code)
    assert len(ghi) == pxe.BAN_GHI_TOI_DA and ma.count(429) == 60 - pxe.BAN_GHI_TOI_DA
    r = c.get("/deployos/pxeboot/_ls/tm/x%012x/x41/x42/x43/x44/efi/cs-may.cmd" % 999, environ_base={"REMOTE_ADDR": "10.0.0.6"})
    assert r.status_code == 200                         # IP khac khong bi anh huong


def test_han_muc_ban_ghi_het_cua_so_thi_cho_lai(monkeypatch):
    from consolesystem.features.deploy_os import pxe
    monkeypatch.setattr(pxe, "_BAN_GHI_IP", {})
    assert all(pxe.cho_phep_ban_ghi_moi("1.1.1.1", 100) for _ in range(pxe.BAN_GHI_TOI_DA))
    assert pxe.cho_phep_ban_ghi_moi("1.1.1.1", 101) is False
    assert pxe.cho_phep_ban_ghi_moi("1.1.1.1", 100 + pxe.BAN_GHI_CUA_SO + 1) is True
