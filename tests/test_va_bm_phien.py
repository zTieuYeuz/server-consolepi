"""Va bao mat T2 (xoa phien khong giet terminal root/serial cua nguoi khac), L1 (baud can quyen serial)."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")), "src"))

from test_v2011_rdp_phien import ENV, app, dn, kho, pj, vh  # noqa: E402,F401


def _theo_doi_tmux(monkeypatch):
    from consolesystem.features.terminal import phien as PH
    goi = []

    class R:
        returncode, stdout, stderr = 1, "", ""
    monkeypatch.setattr(PH.subprocess, "run", lambda a, *k, **kw: goi.append(list(a)) or R())
    return goi


def test_t2_xoa_khong_giet_local_serial_cua_pi(app, monkeypatch):
    from consolesystem.features.terminal import phien as PH
    c, uid = dn(app, "nguoi.thuong", [vh()])
    goi = _theo_doi_tmux(monkeypatch)
    for ma in ("local", "serial-ttyUSB0"):
        r = pj(c, "/phien/api/xoa", {"ma": ma})
        assert r.status_code == 200
    assert not [g for g in goi if "kill-session" in g], goi
    # nguoi dung thuong xoa phien cua CHINH MINH (ssh da luu) van chay: ban ghi bi xoa
    ma = pj(c, "/phien/api/luu", {"loai": "ssh", "ten": "SW1", "host": "10.0.0.5", "user": "admin"}).get_json()["ma"]
    assert any(p["ma"] == ma for p in PH._doc(uid)["phien"])
    assert pj(c, "/phien/api/xoa", {"ma": ma}).get_json()["ok"] is True
    assert not any(p["ma"] == ma for p in PH._doc(uid)["phien"])


def test_t2_super_admin_van_xoa_duoc_local(app, monkeypatch):
    c, _ = dn(app, "sa.xoa", [], super_admin=True)
    goi = _theo_doi_tmux(monkeypatch)
    assert pj(c, "/phien/api/xoa", {"ma": "local"}).status_code == 200
    assert any("kill-session" in g for g in goi)


def test_l1_baud_can_quyen_serial(app, monkeypatch):
    from consolesystem.features.terminal import phien as PH
    c, uid = dn(app, "khong.serial", [vh()])
    PH._ghi(uid, {"phien": [{"ma": "sx1", "loai": "serial", "ten": "s", "cong": "ttyUSB0", "baud": 115200}]})
    goi = _theo_doi_tmux(monkeypatch)
    r = pj(c, "/phien/api/sx1/baud", {})
    assert r.status_code in (200, 403) and not goi, goi
    cs, us = dn(app, "co.serial", [], super_admin=True)
    PH._ghi(us, {"phien": [{"ma": "sx1", "loai": "serial", "ten": "s", "cong": "ttyUSB0", "baud": 115200}]})
    assert pj(cs, "/phien/api/sx1/baud", {}).get_json()["ok"] is True and goi        # ca hop le van chay
