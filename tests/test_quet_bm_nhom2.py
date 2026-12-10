"""Quet bao mat F14 (kho trung tam: dich loopback/chuyen huong), F16 (buoc 'nhom' trong kich ban), F22 (ten tmux SSH), F23 (phien-ssh: dich loopback)."""
import importlib.util
import os
import sys
import types

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))


# ---- F14
def test_ghep_noi_tu_choi_dich_loopback(monkeypatch):
    from consolesystem.features.deploy_os import khotrungtam as K
    goi = []
    monkeypatch.setattr(K.requests, "get", lambda *a, **k: goi.append(a))
    for u in ("http://127.0.0.1:8880", "https://localhost", "http://[::1]", "http://127.1", "http://0.0.0.0", "http://169.254.169.254", "http://[::ffff:127.0.0.1]"):
        ok, _ = K.ghep_noi(u, "ABC123")
        assert ok is False, u
    assert not goi


def test_ghep_noi_khong_theo_chuyen_huong(monkeypatch):
    from consolesystem.features.deploy_os import khotrungtam as K
    thamso = []

    class R:
        status_code = 302

        def json(self):
            return {}
    monkeypatch.setattr(K.requests, "get", lambda *a, **k: thamso.append(k) or R())
    K.ghep_noi("https://8.8.8.8", "ABC123")
    assert thamso and thamso[0].get("allow_redirects") is False


# ---- F16
def test_buoc_nhom_duoc_bung_de_kiem_quyen(monkeypatch):
    from consolesystem.features.uem import uem_kichban as KB
    from consolesystem.core import phan_quyen as PQ
    monkeypatch.setattr(KB.DL, "NHOM_TN", types.SimpleNamespace(doc=lambda: [
        {"id": "g1", "ten": "G", "muc": [{"loai": "phanmem", "ref": "x"}, {"loai": "winget", "ref": "a.b"}, {"loai": "script", "ref": "s"}]}]))
    buoc = [{"loai": "nhom", "ref": "g1", "ten": "G"}, {"loai": "script", "ref": "s"}]
    day_du = KB.buoc_ca_nhom(buoc)
    nc = PQ.NguCanh(False, {"ag-kichban": "toan"})
    thieu = [b["loai"] for b in PQ.buoc_khong_du_quyen(nc, day_du)]
    assert thieu == ["phanmem", "winget"]
    nc2 = PQ.NguCanh(False, {"ag-kichban": "toan", "ag-kho": "toan", "ag-winget": "toan"})
    assert PQ.buoc_khong_du_quyen(nc2, day_du) == []


# ---- F22
def test_ten_tmux_ssh_khac_nhau_cho_ten_tai_khoan_khac_nhau(tmp_path, monkeypatch):
    from consolesystem.features.terminal import ssh_phien as SP
    monkeypatch.setattr(SP, "FILE", str(tmp_path / "p.json"))
    _, a = SP.phien_cua("john.doe")
    _, b = SP.phien_cua("johndoe")
    assert a != b
    import re
    assert re.fullmatch(r"ssh-[a-z0-9]{1,24}", a) and re.fullmatch(r"ssh-[a-z0-9]{1,24}", b)
    assert SP.phien_cua("john.doe")[1] == a


# ---- F23
def _phien_ssh():
    spec = importlib.util.spec_from_file_location("phien_ssh_f23", os.path.join(GOC, "src", "scripts", "phien-ssh.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_phien_ssh_chan_dich_loopback_va_dia_chi_cua_may():
    m = _phien_ssh()
    for h in ("127.0.0.1", "localhost", "::1", "169.254.1.1", "0.0.0.0"):
        assert m.ly_do_chan_dich(h, set()), h
    import ipaddress
    assert m.ly_do_chan_dich("10.1.2.3", {ipaddress.ip_address("10.1.2.3")})
    assert m.ly_do_chan_dich("10.1.2.4", set()) is None


def test_buoc_ca_nhom_bo_qua_muc_thieu_khoa(monkeypatch):
    from consolesystem.features.uem import uem_kichban as KB
    monkeypatch.setattr(KB.DL, "NHOM_TN", types.SimpleNamespace(doc=lambda: [
        {"id": "g1", "ten": "G", "muc": [{"ref": "x"}, {"loai": "winget"}, {"loai": "phanmem", "ref": "ok"}]}]))
    kq = KB.buoc_ca_nhom([{"loai": "nhom", "ref": "g1"}])
    assert [b["ref"] for b in kq[1:]] == ["ok"]


def test_ghep_noi_post_khong_theo_chuyen_huong(monkeypatch):
    from consolesystem.features.deploy_os import khotrungtam as K

    class R:
        status_code = 200

        def json(self):
            return {"ghep_bang_ma": True, "ok": False, "loi": "x"}
    ts = []
    monkeypatch.setattr(K.requests, "get", lambda *a, **k: R())
    monkeypatch.setattr(K.requests, "post", lambda *a, **k: ts.append(k) or R())
    K.ghep_noi("https://8.8.8.8", "ABC123")
    assert ts and ts[0].get("allow_redirects") is False


def test_an_toan_cat_16_ky_tu_va_ten_dai_cung_tien_to_khac_nhau():
    from consolesystem.features.terminal import ssh_phien as SP
    a, b = SP._an_toan("a" * 30 + "1"), SP._an_toan("a" * 30 + "2")
    assert a != b and len(a) == 24 and a.startswith("a" * 16)


def test_phien_ssh_canh_bao_khi_khong_lay_duoc_dia_chi_may(monkeypatch, capsys):
    m = _phien_ssh()
    def hong(*a, **k):
        raise OSError("khong co ip")
    monkeypatch.setattr(m.subprocess, "run", hong)
    assert m.ly_do_chan_dich("127.0.0.1")          # van chan loopback
    assert "canh bao" in capsys.readouterr().err
