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


# ---- L2: ten rut gon trung nhau khong dung chung phien tmux
def test_l2_ten_rut_gon_khac_nhau():
    from consolesystem.features.terminal import ssh_phien as SP
    assert SP._an_toan("john.doe") != SP._an_toan("johndoe")
    assert SP._an_toan("admin") == SP._an_toan("admin")


# ---- L3: chan/xoa nguoi dung dong luon terminal SSH cua ho
def test_l3_dong_phien_ssh_cua_nguoi(tmp_path, monkeypatch):
    from consolesystem.features.terminal import ssh_phien as SP
    monkeypatch.setattr(SP, "FILE", str(tmp_path / "ssh-phien.json"))
    ma, tm = SP.phien_cua("an")
    mb, tb = SP.phien_cua("binh")
    SP.lay_khoa("10.0.0.1", "an")
    SP.lay_khoa("10.0.0.2", "binh")
    mx = SP.ma_xem("binh", "an")
    assert mx
    assert SP.dong_cua("an") == {tm}
    d = SP._doc()
    assert ma not in d["phien"] and mx not in d["phien"] and mb in d["phien"]        # phien cua Binh con nguyen
    assert "10.0.0.1:22" not in d["khoa"] and "10.0.0.2:22" in d["khoa"]
    assert SP.dong_cua("khong-co") == set()
    # qua moc chung ma quanly goi: tmux cua nguoi bi giet
    from consolesystem.core import phien_co_chu as PV
    giet = []
    monkeypatch.setattr(PV, "tmux_giet", giet.append)
    SP.phien_cua("chi")
    PV.dong_theo_ten("chi")
    assert len(giet) == 1 and giet[0].startswith("ssh-chi")


# ---- L4: ky tu surrogate tu may PXE khong lam hong ghi tien trinh
def test_l4_surrogate_khong_lam_hong_tien_trinh(app, tmp_path, monkeypatch):
    from consolesystem.features.deploy_os import tiendo as T
    monkeypatch.setattr(T, "FILE_LUU", str(tmp_path / "tt.json"))
    monkeypatch.setattr(T, "_du_lieu", {})
    monkeypatch.setattr(T, "_da_nap", True)
    from consolesystem.web import auth
    monkeypatch.setattr(auth._DD, "pxe_dang_bat", lambda: True)
    c = app.test_client()
    h = {"Content-Type": "application/json"}
    r = c.post("/api/tiendo/batdau", data='{"may":"PC\\ud800-01","kichban":"K\\udfff","buoc":["b\\ud800"]}', headers=h, environ_overrides=ENV)
    assert r.status_code == 200
    r = c.post("/api/tiendo/buoc", data='{"may":"PC\\ud800-01","chi_so":0,"trang_thai":"xong","ghi_chu":"x\\ud800","ten":"t"}', headers=h, environ_overrides=ENV)
    assert r.status_code == 200
    import json
    d = json.load(open(tmp_path / "tt.json", encoding="utf-8"))          # file van ghi duoc va doc lai duoc
    assert len(d) == 1 and next(iter(d.values()))["buoc"][0]["trang_thai"] == "xong"
    for m in T.danh_sach():
        json.dumps(m, ensure_ascii=False).encode("utf-8")
    # ca hop le (tieng Viet, emoji) giu nguyen
    c.post("/api/tiendo/batdau", data=json.dumps({"may": "Máy-Kế-Toán 😀", "kichban": "Văn phòng", "buoc": ["Cài Office"]}), headers=h, environ_overrides=ENV)
    assert any(m["ten_may"].startswith("Máy-Kế-Toán 😀") for m in T.danh_sach())


# ---- L6: chi Super Admin xem terminal SSH cua nguoi khac (khong con doc rbac.json cu)
def test_l6_trang_ssh_xem_chi_super_admin(app, monkeypatch):
    from consolesystem.features.terminal import ssh_phien as SP
    goi = []
    monkeypatch.setattr(SP, "ma_xem", lambda chu, nguoi, **k: goi.append((chu, nguoi)) or "xem-0123456789abcdef")
    c, _ = dn(app, "van.hanh", [vh()])
    r = c.get("/ssh?xem=binh", environ_overrides=ENV)
    assert "không có quyền xem terminal" in r.get_data(as_text=True) and not goi
    c2, _ = dn(app, "sa.xem", [], super_admin=True)
    r = c2.get("/ssh?xem=binh", environ_overrides=ENV)
    assert goi == [("binh", "sa.xem")] and "không có quyền" not in r.get_data(as_text=True)


def test_l6_cong_ttyd_ma_xem_chi_super_admin(monkeypatch):
    from consolesystem.core import phan_quyen as PQ
    from consolesystem.core import phien_co_chu as PV
    from consolesystem.web import auth
    ma = "xem-0123456789abcdef"
    monkeypatch.setattr(PV, "tra_ma_ssh", lambda m: {"chi_xem": True, "chu": "binh", "cho": "t"})
    tb = {"uid": "u", "nc": PQ.NguCanh(False, {}), "ten": "t"}
    sa = {"uid": "u", "nc": PQ.NguCanh(True, {}), "ten": "t"}
    assert auth._ve_phien_hop_le(tb, "/term-phien/?arg=" + ma)[0] is False
    assert auth._ve_phien_hop_le(sa, "/term-phien/?arg=" + ma)[0] is True
