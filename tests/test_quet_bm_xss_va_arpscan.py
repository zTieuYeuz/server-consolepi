"""Quet bao mat F7 (trang Bao mat/Cap nhat), F9 (Kho trung tam: 'loai' tu kho xa), F10 (arp-scan: dich quet bat dau bang '-')."""
import os
import sys

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))

XSS = "<img src=x onerror=alert(1)>"


def test_arp_scan_tu_choi_dich_bat_dau_bang_gach(monkeypatch):
    from nettools import arp_scan
    goi = []
    monkeypatch.setattr(arp_scan.subprocess, "run", lambda *a, **k: goi.append(a) or (_ for _ in ()).throw(AssertionError("khong duoc chay")))
    kq = arp_scan.run_arp_scan(iface="eth0", target="-f /etc/shadow")
    assert kq["ok"] is False and not goi


def test_arp_scan_dich_hop_le_co_dau_tach_tuy_chon(monkeypatch):
    from nettools import arp_scan

    class R:
        returncode, stdout, stderr = 0, "", ""
    lenh = []
    monkeypatch.setattr(arp_scan.subprocess, "run", lambda c, **k: lenh.append(c) or R())
    arp_scan.run_arp_scan(iface="eth0", target="192.168.1.0/24")
    assert lenh[0][-2:] == ["--", "192.168.1.0/24"]


def test_trang_kho_thoat_loai_tu_kho_xa(monkeypatch):
    from consolesystem.features.deploy_os import dosui_kho as K
    from ui import khotrungtam as kt
    monkeypatch.setattr(kt, "doc_cauhinh", lambda: {"url": "x"})
    monkeypatch.setattr(kt, "danh_sach", lambda c: (True, [{"id": "1", "loai": XSS, "ten": "a", "ten_file": "a.exe"}]))
    monkeypatch.setattr(K, "danh_sach_os", lambda: [])
    monkeypatch.setattr(K, "_trang", lambda body, *a, **k: body)
    html = K._trang_kho()
    assert XSS not in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html


def test_trang_bao_mat_cap_nhat_thoat_last_search(monkeypatch):
    from consolesystem.features.uem import uem_trang_b as B
    may = {"id": "m1", "ip": "10.0.0.1", "giam_sat": True, "bao_cao": {"systemupdate": {"last_search": XSS, "last_install": XSS}}}
    monkeypatch.setattr(B.DL.MAY, "doc", lambda: [may])
    monkeypatch.setattr(B, "bc", lambda m: m["bao_cao"])
    monkeypatch.setattr(B, "ten_may", lambda m: "may1")
    monkeypatch.setattr(B, "trang", lambda body, *a, **k: body)
    html = B.trang_bao_mat("cap-nhat")
    assert XSS not in html
    assert "&lt;" in html
