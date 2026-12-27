"""kuma-1 (chang 1): Giam sat = Uptime Kuma nguyen ban sau nginx cong ngoai. Moi diem co test + DOI CHUNG.
  Diem 3 tuong lua (nft)   : kiem noi dung luat + dich vu khong chay khi nap luat that bai. (Nap luat that len nhnh khong kiem duoc trong test.)
  Diem 4 nginx             : nginx THAT (khong root, cong cao) + hai may chu gia (Console, Kuma) -> thu bypass /api/push, cookie, websocket, 502.
  Diem 5 quyen             : /_auth-giamsat + bang quyen + thu quyen -> khoi dong lai Kuma.
  Diem 7 dang nhap mot lan : Kuma THAT (bo qua neu may khong co Node >= 20.4 va ma Kuma da cai)."""
import hashlib
import io
import json
import os
import re
import shutil
import socket
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import threading
import time

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from consolesystem.core import giamsat as GS  # noqa: E402
from consolesystem.core import nguoidung as ND  # noqa: E402
from test_v2011_rdp_phien import ENV, MK, app, csrf, dn, kho, vh  # noqa: E402,F401


@pytest.fixture
def gs(tmp_path, monkeypatch):
    """Giam sat DANG BAT va Kuma san sang (co tren thu muc tam); thu_quyen duoc dem."""
    monkeypatch.setattr(GS.DD, "THU_MUC_DU_LIEU", str(tmp_path / "data"))
    os.makedirs(tmp_path / "data")
    monkeypatch.setattr(GS, "FLAG_SAN_SANG", str(tmp_path / "san-sang"))
    (tmp_path / "data" / "giamsat.bat").write_text("1\n")
    GS.ghi_san_sang(os.getpid())                         # "Kuma" = chinh tien trinh test (con song)
    goi = []
    monkeypatch.setattr(GS, "thu_quyen", lambda: goi.append(1))
    return goi


def _tick(rid_ten="Giam sat", quyen=None):
    return ND.tao_nhom_vai_tro(rid_ten, quyen=quyen or {"giam-sat": "toan"})


def dn_mfa(app, ten, nhom):
    """Nguoi dung DA cai 2 lop (da_cai=True, phien da qua buoc ma)."""
    c, uid = dn(app, ten, nhom)
    ND._sua(lambda d: d["nguoi_dung"][uid]["mfa"].update(da_cai=True, bi_mat="x"))
    with c.session_transaction() as s:
        s["mfa_ok"] = True
    return c, uid


def _auth(c, **kw):
    return c.get("/_auth-giamsat", environ_overrides=kw.pop("env", ENV), **kw)


# ============================================================ 5. QUYEN
def test_5_chua_dang_nhap_401(app, kho, gs):
    assert _auth(app.test_client()).status_code == 401


def test_5_super_admin_luon_vao_nguoi_thuong_khong(app, kho, gs):
    c, _ = dn(app, "sa.gs", [], super_admin=True)
    assert _auth(c).status_code == 200
    c2, _ = dn(app, "nv.thuong", [])
    assert _auth(c2).status_code == 403                                           # doi chung: khong nhom nao -> khong vao


def test_5_nhom_van_hanh_tao_san_khong_co_quyen_giam_sat(app, kho, gs):
    """Quan tri/Van hanh toan quyen moi chuc nang KHAC van khong vao duoc Giam sat (thiet ke cau 2a)."""
    ids = ND.khoi_tao_mac_dinh().values()
    d = ND.doc()
    assert ids and all("giam-sat" not in d["nhom_vai_tro"][r]["quyen"] for r in ids)
    assert "ag-capnhatwin" not in d["nhom_vai_tro"][next(iter(ids))]["quyen"] and "nhat-ky" in d["nhom_vai_tro"][next(iter(ids))]["quyen"]    # doi chung: nhom van co cac chuc nang khac
    c, _ = dn(app, "nv.vh", [vh()])
    assert _auth(c).status_code == 403
    assert c.get("/giam-sat", environ_overrides=ENV).status_code == 403


def test_5_tick_quyen_thi_vao_duoc_bo_tick_thi_het(app, kho, gs):
    rid = _tick()
    c, uid = dn_mfa(app, "nv.tick", [rid])
    assert _auth(c).status_code == 200
    ND.sua_nhom_vai_tro(rid, quyen={})
    assert _auth(c).status_code == 403


def test_5_muc_xem_khong_ton_tai_cho_giam_sat(kho):
    with pytest.raises(ND.LoiNguoiDung):
        ND.tao_nhom_vai_tro("x", quyen={"giam-sat": "xem"})                       # chuc nang 2 muc: Khong / Toan quyen


def test_5_mfa_bat_buoc_chua_cai_thi_403_cai_roi_thi_200(app, kho, gs, monkeypatch):
    rid = _tick()
    c, uid = dn_mfa(app, "nv.mfa", [rid])
    monkeypatch.setattr(ND, "can_cai_mfa", lambda u: True)
    assert _auth(c).status_code == 403                                             # MFA bat buoc chua cai
    monkeypatch.setattr(ND, "can_cai_mfa", lambda u: False)
    assert _auth(c).status_code == 200


def test_m2_quyen_giam_sat_ma_chua_bat_2_lop_thi_403_bat_roi_thi_vao_super_admin_khong_bi_hoi(app, kho, gs):
    rid = _tick()
    c, uid = dn(app, "nv.chua2lop", [rid])                          # mfa_bat_buoc=False, chua cai
    assert _auth(c).status_code == 403
    assert "/tai-khoan/cai-mfa" in GS.nginx_conf()                  # trang 403 noi ro cach bat
    c2, _ = dn_mfa(app, "nv.co2lop", [rid])                         # DOI CHUNG: cung quyen, da bat 2 lop
    assert _auth(c2).status_code == 200
    c3, _ = dn(app, "sa.chua2lop", [], super_admin=True)            # DOI CHUNG: Super Admin theo cai dat Console (khong doi)
    assert _auth(c3).status_code == 200


def test_5_het_han_8_gio_nhu_cong_terminal(app, kho, gs):
    rid = _tick()
    c, _ = dn_mfa(app, "nv.8h", [rid])
    with c.session_transaction() as s:
        s["hoat_dong"] = time.time() - 7 * 3600
    assert _auth(c).status_code == 200
    with c.session_transaction() as s:
        s["hoat_dong"] = time.time() - 9 * 3600
    assert _auth(c).status_code == 401
    with c.session_transaction() as s:
        assert s.get("user")                                                       # chi doc: khong xoa phien


def test_5_bi_khoa_hoac_xoa_thi_401(app, kho, gs):
    rid = _tick()
    c, uid = dn_mfa(app, "nv.khoa", [rid])
    assert _auth(c).status_code == 200
    ND.chan(uid)
    assert _auth(c).status_code == 401


def test_5_man_hinh_cuc_bo_khong_duoc_mien_dang_nhap(app, kho, gs):
    c = app.test_client()
    r = c.get("/_auth-giamsat", headers={"X-ConsolePi-Local": "1"}, environ_overrides={"REMOTE_ADDR": "127.0.0.1"})
    assert r.status_code in (401, 403)                                             # Giam sat khong co "man hinh cuc bo"
    assert c.get("/_auth", headers={"X-ConsolePi-Local": "1"}, environ_overrides={"REMOTE_ADDR": "127.0.0.1"}).status_code == 200      # doi chung: cong terminal thi co


def test_5_nguoi_he_dieu_hanh_khong_phai_sudo_403_root_sudo_la_super_admin_thi_vao(app, kho, gs, monkeypatch, goc_da_mfa):
    from consolesystem.web import auth
    monkeypatch.setattr(auth, "_xac_thuc_pam", lambda t, mk: (t in ("pi.thuong", "root") and mk == MK, ""))
    monkeypatch.setattr(auth, "_linux_quan_tri", lambda t: t == "root")
    ND.khoi_tao_mac_dinh()
    ND.tao_user("pi.thuong", "linux", mfa_bat_buoc=False, nhom_vai_tro=[vh()])
    for ten, mong in (("pi.thuong", 403), ("root", 200)):
        c = app.test_client()
        assert c.post("/login", data={"username": ten, "password": MK}, environ_overrides=ENV).status_code == 302
        assert _auth(c).status_code == mong, ten


def test_5_loi_khi_xac_dinh_quyen_thi_403_khong_mo(app, kho, gs, monkeypatch):
    rid = _tick()
    c, _ = dn_mfa(app, "nv.loi", [rid])
    from consolesystem.web import auth
    with monkeypatch.context() as m:
        m.setattr(auth, "nguoi_hien_tai", lambda: (_ for _ in ()).throw(RuntimeError("kho hong")))
        assert _auth(c).status_code == 403
    assert _auth(c).status_code == 200


def test_5_chua_bat_hoac_chua_san_sang_thi_503_ke_ca_super_admin(app, kho, gs, monkeypatch):
    c, _ = dn(app, "sa.chua", [], super_admin=True)
    assert _auth(c).status_code == 200
    with monkeypatch.context() as m:
        m.setattr(GS, "san_sang", lambda: False)                                   # Kuma chua thiet lap xong: KHONG ai vao
        assert _auth(c).status_code == 503
    os.remove(os.path.join(GS.DD.THU_MUC_DU_LIEU, "giamsat.bat"))
    assert _auth(c).status_code == 503


def test_5_co_san_sang_cu_sot_lai_khi_kuma_da_chet_khong_mo_cong(app, kho, gs, tmp_path):
    c, _ = dn(app, "sa.cu", [], super_admin=True)
    assert _auth(c).status_code == 200
    p = subprocess.Popen(["sleep", "30"])
    GS.ghi_san_sang(p.pid)                                                          # co cua mot tien trinh khac
    assert _auth(c).status_code == 200
    p.kill()
    p.wait()
    assert _auth(c).status_code == 503                                              # tien trinh da chet: co cu khong con gia tri
    (tmp_path / "san-sang").write_text("1\n")                                       # dinh dang cu/hong
    assert _auth(c).status_code == 503
    (tmp_path / "san-sang").write_text("%d 999999999\n" % os.getpid())              # dung PID nhung khac thoi diem khoi dong (PID bi dung lai)
    assert _auth(c).status_code == 503


def test_5_auth_giamsat_khong_nghe_X_Original_URI(app, kho, gs):
    c, _ = dn(app, "nv.uri", [])
    for uri in ("/", "/terminal", "/giam-sat", "/term-local/"):
        assert _auth(c, headers={"X-Original-URI": uri}).status_code == 403


def test_5_dang_ky_cong_khai_chi_co_auth_giamsat_va_khong_mo_them(app):
    from consolesystem.core import rbac
    assert "/_auth-giamsat" in rbac.CONG_KHAI
    cu = {"/login", "/logout", "/healthz", "/_auth", "/vkeyboard.js", "/dashboard.js", "/favicon.ico", "/static", "/thuong-hieu"}
    assert "/healthz" in rbac.CONG_KHAI and not {k for k in rbac.CONG_KHAI if "giam" in k or "kuma" in k} - {"/_auth-giamsat"}
    assert cu <= set(rbac.CONG_KHAI)


def test_5_trang_bat_tat_chi_super_admin(app, kho, gs, monkeypatch):
    c, _ = dn(app, "nv.cd", [vh()])                                                # co 'cai-dat-chung' toan quyen nhung khong phai Super Admin
    assert c.get("/settings/giam-sat", environ_overrides=ENV).status_code == 403
    assert c.post("/settings/giam-sat/bat", data={"csrf": csrf(c)}, environ_overrides=ENV).status_code == 403
    assert c.post("/settings/giam-sat/tat", data={"csrf": csrf(c)}, environ_overrides=ENV).status_code == 403
    assert c.get("/he-thong-dich-vu", environ_overrides=ENV).status_code == 403
    assert c.post("/he-thong-dich-vu/giam-sat/bat", data={"csrf": csrf(c)}, environ_overrides=ENV).status_code == 403
    sa, _ = dn(app, "sa.trang", [], super_admin=True)
    r0 = sa.get("/settings/giam-sat", environ_overrides=ENV)                      # kuma-8: duong cu chuyen huong sang trang moi
    assert r0.status_code == 302 and r0.headers["Location"].endswith("/he-thong-dich-vu")
    assert "<h3>Uptime Kuma · chỉ Super Admin</h3>" not in sa.get("/settings", environ_overrides=ENV).get_data(as_text=True)   # khong con the o Cai dat
    r = sa.get("/he-thong-dich-vu", environ_overrides=ENV)
    h = r.get_data(as_text=True)
    assert r.status_code == 200 and "Uptime Kuma" in h and "Cần biết trước khi bật" not in h and "8444" not in h      # anh chot 21/12: bo khoi ghi chu


def test_5_bat_tat_can_csrf(app, kho, gs, monkeypatch):
    sa, _ = dn(app, "sa.csrf", [], super_admin=True)
    goi = []
    monkeypatch.setattr(GS, "bat", lambda: goi.append("bat") or (True, "ok"))
    monkeypatch.setattr(GS, "tat", lambda: goi.append("tat") or (True, "ok"))
    assert sa.post("/settings/giam-sat/bat", environ_overrides=ENV).status_code == 403 and goi == []
    assert sa.post("/settings/giam-sat/bat", data={"csrf": csrf(sa)}, environ_overrides=ENV).status_code == 200      # duong cu van chay
    assert sa.post("/he-thong-dich-vu/giam-sat/tat", data={"csrf": csrf(sa)}, environ_overrides=ENV).status_code == 200
    assert goi == ["bat", "tat"]


# ------------------------------------------------------------ menu + trang /giam-sat (khung cung nguon)
def test_6_menu_chi_hien_khi_bat_va_co_quyen_mo_cung_tab(app, kho, gs):
    rid = _tick()
    c, _ = dn(app, "nv.menu", [rid])
    html = c.get("/tai-khoan", environ_overrides=ENV).get_data(as_text=True)
    assert 'href="/giam-sat"' in html and 'href="/giam-sat" target' not in html           # cung tab, khong the moi
    c2, _ = dn(app, "nv.khongquyen", [vh()])
    assert 'href="/giam-sat"' not in c2.get("/tai-khoan", environ_overrides=ENV).get_data(as_text=True)       # doi chung: khong quyen -> an
    os.remove(os.path.join(GS.DD.THU_MUC_DU_LIEU, "giamsat.bat"))
    assert 'href="/giam-sat"' not in c.get("/tai-khoan", environ_overrides=ENV).get_data(as_text=True)         # tat -> an


def test_6_trang_giam_sat_co_khung_cung_nguon_trong_layout_console(app, kho, gs):
    rid = _tick()
    c, _ = dn(app, "nv.khung", [rid])
    r = c.get("/giam-sat", environ_overrides=ENV)
    h = r.get_data(as_text=True)
    assert r.status_code == 200 and 'class="side"' in h and 'id="mo-tim"' in h                            # co menu Console
    assert '<iframe src="/giam-sat/app/"' in h and 'requestFullscreen' in h and "sandbox" not in h.split("<iframe")[1].split(">")[0]
    assert "http" not in h.split("<iframe")[1].split(">")[0]                                              # khung CUNG nguon: khong cong/ten mien khac
    assert 'Uptime Kuma đang tắt' not in h


def test_6_trang_giam_sat_tat_hoac_kuma_chua_san_sang_thi_thong_bao_ro_khong_co_khung(app, kho, gs, monkeypatch):
    rid = _tick()
    c, _ = dn(app, "nv.tat", [rid])
    monkeypatch.setattr(GS, "san_sang", lambda: False)
    r = c.get("/giam-sat", environ_overrides=ENV)
    h = r.get_data(as_text=True)
    assert r.status_code == 200 and "chưa sẵn sàng" in h and '<iframe src=' not in h and 'class="side"' in h and 'http-equiv="refresh"' not in h.lower()
    os.remove(os.path.join(GS.DD.THU_MUC_DU_LIEU, "giamsat.bat"))
    h = c.get("/giam-sat", environ_overrides=ENV).get_data(as_text=True)
    assert "Uptime Kuma đang tắt" in h and '<iframe src=' not in h and 'href="/he-thong-dich-vu"' not in h                # khong phai Super Admin: khong ve link bat
    ND.tao_user("sa.tat", "local", MK, mfa_bat_buoc=False, super_admin=True)
    sa = app.test_client()
    assert sa.post("/login", data={"username": "sa.tat", "password": MK}, environ_overrides=ENV).status_code == 302
    assert 'href="/he-thong-dich-vu"' in sa.get("/giam-sat", environ_overrides=ENV).get_data(as_text=True)         # Super Admin: co link bat


def test_6_kiosk_man_hinh_cuc_bo_khong_mo_duoc_giam_sat(app, kho, gs):
    r = app.test_client().get("/giam-sat", environ_overrides=dict(ENV, HTTP_X_CONSOLEPI_LOCAL="1"))
    h = r.get_data(as_text=True)
    assert '<iframe src=' not in h and ("Màn hình gắn trên thiết bị" in h or r.status_code in (302, 401, 403))


def test_6_khong_con_cong_8444_o_dau_trong_ma_nguon():
    import subprocess as sp
    r = sp.run(["git", "grep", "-n", "8444", "--", "src", "config", "systemd", "tools", "install.sh", "uninstall.sh"], cwd=GOC, capture_output=True, text=True).stdout
    assert r.strip() == "", r


# ------------------------------------------------------------ thu quyen -> khoi dong lai Kuma
def test_5_thu_quyen_khoa_xoa_nguoi_dung_khoi_dong_lai_kuma_con_viec_khac_thi_khong(app, kho, gs):
    goi = gs
    rid = _tick()
    u1 = ND.tao_user("nv.a", "local", MK, mfa_bat_buoc=False, nhom_vai_tro=[rid])
    u2 = ND.tao_user("nv.b", "local", MK, mfa_bat_buoc=False, nhom_vai_tro=[rid])
    u3 = ND.tao_user("nv.c", "local", MK, mfa_bat_buoc=False, nhom_vai_tro=[rid])
    goi.clear()
    # DOI CHUNG: cac thao tac khong lam ai mat quyen -> khong khoi dong lai
    ND.tao_user("nv.khac", "local", MK, mfa_bat_buoc=False)
    ND.tao_nhom_vai_tro("nhom khac", quyen={"nhat-ky": "xem"})
    assert goi == []
    ND.chan(u1)                                                                     # khoa
    assert len(goi) == 1
    ND.xoa_user(u2)                                                                 # xoa
    assert len(goi) == 2
    ND.sua_nhom_vai_tro(rid, quyen={})                                              # thu tick o nhom
    assert len(goi) == 3
    goi.clear()
    ND.sua_nhom_vai_tro(rid, quyen={"giam-sat": "toan"})                            # cap them quyen: khong can restart
    assert goi == []
    ND.sua_user(u3, nhom_vai_tro=[])                                                # go khoi nhom
    assert len(goi) == 1


def test_5_thu_quyen_chi_chay_khi_giam_sat_dang_bat(app, kho, gs):
    rid = _tick()
    u = ND.tao_user("nv.tat", "local", MK, mfa_bat_buoc=False, nhom_vai_tro=[rid])
    gs.clear()
    os.remove(os.path.join(GS.DD.THU_MUC_DU_LIEU, "giamsat.bat"))
    ND.chan(u)
    assert gs == []                                                                 # dang tat: khong dong vao dich vu


def test_5_thu_quyen_that_goi_systemctl_restart_khi_dich_vu_dang_chay(monkeypatch):
    lenh = []
    monkeypatch.setattr(GS, "_chay", lambda c, **kw: lenh.append(c) or type("R", (), {"returncode": 0})())
    popen = []
    monkeypatch.setattr(GS.subprocess, "Popen", lambda c, **kw: popen.append(c))
    GS.thu_quyen()
    assert popen == [["systemctl", "restart", "--no-block", GS.DICH_VU]]
    popen.clear()
    monkeypatch.setattr(GS, "_chay", lambda c, **kw: type("R", (), {"returncode": 3})())      # dich vu khong chay: khong restart
    GS.thu_quyen()
    assert popen == []


# ============================================================ 3. TUONG LUA
def test_3_luat_nft_chi_cho_root_va_nginx_trong_bang_rieng():
    t = GS.nft_luat(33)
    assert "meta skuid != { 0, 33 }" in t and "tcp dport 3001" in t and "reject" in t
    assert t.count("reject") == 2 and "127.0.0.0/8" in t and "::1" in t              # ca IPv4 lan IPv6 loopback
    assert "table inet console_kuma" in t and "flush ruleset" not in t               # KHONG dung toi luat khac
    assert t.index("add table") < t.index("delete table") < t.index("table inet console_kuma {")      # xoa-roi-tao 1 giao dich: nap lai khong nhan doi luat
    assert "policy accept" in t                                                      # khong chan gi khac
    with pytest.raises(ValueError):
        GS.nft_luat("33; flush ruleset")                                             # uid khong phai so -> khong chen duoc lenh


def test_3_luat_nft_chan_kuma_toi_cong_noi_bo_cua_console():
    t = GS.nft_luat(33, 777)
    assert t.count("skuid 777 reject") == 2 and "5000" in t and "8001-8012" in t       # Kuma khong goi duoc Flask (gia X-ConsolePi-Local)
    assert "skuid 777" not in GS.nft_luat(33)                                         # doi chung: khong co uid Kuma thi khong co luat nay


def test_3_uid_nginx_lay_tu_nginx_conf_hoac_mac_dinh_www_data(monkeypatch):
    import pwd
    monkeypatch.setattr(GS.pwd, "getpwnam", lambda ten: type("P", (), {"pw_uid": {"www-data": 33, "nginx": 101}[ten]})())
    assert GS._uid_nginx() in (33, 101)


def test_3_nap_luat_that_bai_thi_truoc_tra_loi_va_dich_vu_khong_chay(monkeypatch, tmp_path):
    sys.path.insert(0, os.path.join(GOC, "src", "scripts"))
    import importlib.util
    spec = importlib.util.spec_from_file_location("kuma_dich_vu", os.path.join(GOC, "src", "scripts", "kuma-dich-vu.py"))
    kd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kd)
    monkeypatch.setattr(kd.GS.DD, "THU_MUC_DU_LIEU", str(tmp_path))
    monkeypatch.setattr(kd.pwd, "getpwnam", lambda t: type("P", (), {"pw_uid": os.getuid(), "pw_gid": os.getgid()})())
    monkeypatch.setattr(kd.GS, "nap_tuong_lua", lambda: (False, "nft: loi"))
    assert kd.truoc() == 1                                                           # ExecStartPre loi -> systemd khong chay ExecStart
    monkeypatch.setattr(kd.GS, "nap_tuong_lua", lambda: (True, ""))
    assert kd.truoc() == 0                                                           # doi chung: nap duoc thi cho chay


def test_3_nap_tuong_lua_dung_nft_f_stdin_va_bao_loi(monkeypatch):
    goi = {}

    def gia(c, **kw):
        goi["c"], goi["in"] = c, kw.get("input")
        return type("R", (), {"returncode": 1, "stdout": "", "stderr": "Error: boom"})()
    monkeypatch.setattr(GS.subprocess, "run", gia)
    monkeypatch.setattr(GS, "_uid_nginx", lambda: 33)
    monkeypatch.setattr(GS.pwd, "getpwnam", lambda ten: type("P", (), {"pw_uid": 777})())
    ok, tb = GS.nap_tuong_lua()
    assert not ok and "boom" in tb and goi["c"] == ["nft", "-f", "-"] and "console_kuma" in goi["in"]
    monkeypatch.setattr(GS.subprocess, "run", lambda c, **kw: type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})())
    assert GS.nap_tuong_lua() == (True, "")
    monkeypatch.setattr(GS.subprocess, "run", lambda c, **kw: (_ for _ in ()).throw(FileNotFoundError("nft")))
    assert GS.nap_tuong_lua()[0] is False                                            # khong co nft: khong chay, khong nem loi


def _don_vi():
    return open(os.path.join(GOC, "systemd", "console-system-kuma.service"), encoding="utf-8").read()


def test_2_don_vi_systemd_khong_dac_quyen_chi_loopback_mac_dinh_tat():
    u = _don_vi()
    for c in ("User=console-kuma", "UPTIME_KUMA_HOST=127.0.0.1", "UPTIME_KUMA_PORT=3001", "NoNewPrivileges=true", "ProtectSystem=strict", "CapabilityBoundingSet=CAP_NET_RAW",
              "AmbientCapabilities=CAP_NET_RAW", "ReadWritePaths=/var/lib/console-system/data/uptime-kuma", "DATA_DIR=/var/lib/console-system/data/uptime-kuma/", "UPTIME_KUMA_DB_TYPE=sqlite",
              "ExecStartPre=+/usr/bin/python3 /opt/console-pi/scripts/kuma-dich-vu.py truoc", "ExecStartPost=+/usr/bin/python3 /opt/console-pi/scripts/kuma-dich-vu.py sau", "RuntimeDirectory=console-kuma"):
        assert c in u, c
    cau_hinh = "\n".join(x for x in u.splitlines() if not x.lstrip().startswith("#"))              # chi xet dong that, khong xet loi giai thich
    assert "docker" not in cau_hinh.lower() and "User=root" not in cau_hinh and "0.0.0.0" not in cau_hinh and "CAP_SYS_ADMIN" not in cau_hinh and "docker.sock" not in u
    assert "Group=docker" not in u and "SupplementaryGroups" not in u
    # MAC DINH TAT: khong co o danh sach bat luc cai (install.sh va OTA doc config/hethong.json)
    bat = json.load(open(os.path.join(GOC, "config", "hethong.json")))["don_vi"]["bat"]
    assert "console-system-kuma" not in bat


def test_2_don_vi_khong_bi_gioi_han_tan_suat_bat_va_cho_phep_v8_pkey():
    """Hai loi THAT gap khi chay dich vu that: (1) thu quyen = restart nhieu lan -> chan 'Start request repeated too quickly', Kuma failed; (2) seccomp giet node bang SIGSYS vi pkey_alloc."""
    u = _don_vi()
    assert "StartLimitIntervalSec=0" in u
    assert "SystemCallFilter=@system-service pkey_alloc pkey_free pkey_mprotect" in u and "SystemCallErrorNumber=EPERM" in u
    assert "PrivateTmp=true" in u                                                      # Kuma/SQLite can /tmp ghi duoc; ProtectSystem=strict khong co PrivateTmp thi migration loi


def test_2_thu_muc_du_lieu_phai_co_truoc_khi_dich_vu_chay(tmp_path, monkeypatch):
    """ReadWritePaths= tro vao thu muc chua co -> systemd loi 226/NAMESPACE truoc ca ExecStartPre."""
    monkeypatch.setattr(GS.DD, "THU_MUC_DU_LIEU", str(tmp_path))
    monkeypatch.setattr(GS.pwd, "getpwnam", lambda t: (_ for _ in ()).throw(KeyError(t)))      # chua co tai khoan: khong chown, van tao thu muc
    GS.bao_dam_thu_muc()
    assert os.path.isdir(GS.dir_du_lieu()) and oct(os.stat(GS.dir_du_lieu()).st_mode & 0o777) == "0o700"
    assert "bao_dam_thu_muc()" in open(GS.__file__, encoding="utf-8").read().split("def bat():")[1].split("def tat():")[0]       # bat() goi truoc khi enable


def test_2_chi_nghe_127_0_0_1_trong_conf_nginx_va_don_vi():
    c = GS.nginx_conf()
    assert "0.0.0.0:3001" not in c and c.count("127.0.0.1:3001") == 3          # push, upload, con lai
    assert "listen" not in c and "8444" not in c and "server_name" not in c        # khong co cong/may chu rieng: chi la location trong server cua Console


# ============================================================ 4. NGINX THAT
def _cong_trong():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class _May:
    """May chu gia toi thieu (socket tho): ghi lai moi request. che do: 'auth' (theo Cookie) hoac 'kuma' (200 / 101 neu Upgrade)."""
    def __init__(self, loai):
        self.loai, self.hits, self.port, self.sock, self.chay = loai, [], _cong_trong(), None, False
        self.them_header = ""

    def bat(self):
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", self.port))
        self.sock.listen(16)
        self.sock.settimeout(0.1)                           # accept khong chan vo han: dong socket moi that su ngung nghe
        self.chay = True
        threading.Thread(target=self._vong, daemon=True).start()

    def tat(self):
        self.chay = False
        time.sleep(0.3)
        if self.sock:
            self.sock.close()
            self.sock = None

    def _vong(self):
        while self.chay:
            try:
                k, _ = self.sock.accept()
            except socket.timeout:
                continue
            except (OSError, AttributeError):
                return
            threading.Thread(target=self._xu_ly, args=(k,), daemon=True).start()

    def _xu_ly(self, k):
        try:
            du = b""
            while b"\r\n\r\n" not in du:
                b = k.recv(4096)
                if not b:
                    return
                du += b
            dau, _, _ = du.partition(b"\r\n\r\n")
            dong = dau.decode("latin-1").split("\r\n")
            h = {}
            for x in dong[1:]:
                if ":" in x:
                    a, _, v = x.partition(":")
                    h[a.strip().lower()] = v.strip()
            self.hits.append((dong[0], h))
            if self.loai == "auth" and dong[0].split(" ")[1].startswith("/_auth"):
                ck = h.get("cookie", "")
                ma = 200 if "cs=ok" in ck else 403 if "cs=cam" in ck else 401
                k.sendall(("HTTP/1.1 %d X\r\nContent-Length: 0\r\nConnection: close\r\n\r\n" % ma).encode())
            elif self.loai == "auth":                       # moi duong khac cua Console (Flask gia)
                k.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 7\r\nConnection: close\r\n\r\nCONSOLE")
            elif "upgrade" in h:
                k.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n")
                time.sleep(0.3)
            else:
                k.sendall(("HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nSet-Cookie: cs_phien=KUMA-GHI-DE; Path=/\r\n%sContent-Length: 4\r\nConnection: close\r\n\r\nKUMA" % self.them_header).encode())
        except OSError:
            pass
        finally:
            k.close()


PRE = "/giam-sat/app"            # PHAI trung voi tools/kuma-ban-va (cs-base.js, vite base), giamsat.TIEN_TO va map $cs_gs_push_ok trong config/nginx-console-pi.conf (test_prefix_khop_o_moi_noi)


@pytest.fixture(scope="module")
def ng(tmp_path_factory):
    """nginx THAT chay conf THAT cua repo (config/nginx-console-pi.conf, doi cong) + giamsat.conf do GS.nginx_conf() sinh + Console gia ('auth': /_auth* theo Cookie, con lai tra CONSOLE) + Kuma gia."""
    if not shutil.which("nginx"):
        pytest.skip("khong co nginx")
    d = tmp_path_factory.mktemp("ng")
    from test_v2016_origin import _chung_chi
    _chung_chi(d)
    auth, kuma = _May("auth"), _May("kuma")
    auth.bat()
    kuma.bat()
    p443, p80, p8880 = _cong_trong(), _cong_trong(), _cong_trong()
    snip, gsd = d / "snip", d / "gsd"
    snip.mkdir()
    gsd.mkdir()
    (snip / "https.conf").write_text("listen %d ssl;\nssl_certificate %s;\nssl_certificate_key %s;\n" % (p443, d / "c.pem", d / "k.pem"))
    mp = pytest.MonkeyPatch()
    mp.setattr(GS, "CONG_NOI_BO", kuma.port)
    mp.setattr(GS, "CONG_CONSOLE", auth.port)
    snippet = GS.nginx_conf()
    mp.undo()
    (gsd / "giamsat.conf").write_text(snippet)
    t = open(os.path.join(GOC, "config", "nginx-console-pi.conf"), encoding="utf-8").read()
    t = t.replace("/etc/nginx/console-pi-web-tls/", str(snip) + "/").replace("/etc/nginx/console-pi-giamsat/", str(gsd) + "/")
    t = t.replace("listen 80 default_server;", "listen %d default_server;" % p80).replace("    listen [::]:80 default_server;\n", "").replace("listen 127.0.0.1:8880;", "listen 127.0.0.1:%d;" % p8880)
    t = t.replace("127.0.0.1:5000", "127.0.0.1:%d" % auth.port)
    t = t.replace('map $server_port $cs_login_khoa { 8880 ""; default $cs_ip_that; }', 'map $server_port $cs_login_khoa { %d ""; default $cs_ip_that; }' % p8880).replace('    8880    "1";', '    %d    "1";' % p8880)
    (d / "cs.conf").write_text(t)
    conf = f"""worker_processes 1; pid {d}/n.pid; error_log {d}/err.log info; daemon off;
events {{ worker_connections 64; }}
http {{ access_log off; client_body_temp_path {d}/cb; proxy_temp_path {d}/pt; fastcgi_temp_path {d}/fc; uwsgi_temp_path {d}/uw; scgi_temp_path {d}/sc;
include {d}/cs.conf;
}}"""
    (d / "n.conf").write_text(conf)
    t = subprocess.run(["nginx", "-t", "-p", str(d), "-c", str(d / "n.conf")], capture_output=True, text=True)
    assert t.returncode == 0, t.stderr
    p = subprocess.Popen(["nginx", "-p", str(d), "-c", str(d / "n.conf")], stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", p443), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield type("NG", (), {"cong": p443, "p80": p80, "p8880": p8880, "auth": auth, "kuma": kuma, "dir": d, "conf": snippet})
    p.terminate()
    p.wait(10)
    auth.tat()
    kuma.tat()


def _gui(ng, dong_dau, headers=None, ws=False, tho=False, cong=None, tls=True):
    """Gui request THO (duong dan nguyen van, khong chuan hoa). Mac dinh them tien to /giam-sat/app vao duong dan (tho=True: gui nguyen). Tra (status, headers_thuong, body)."""
    if not tho:
        m, _, d = dong_dau.partition(" ")
        dong_dau = m + " " + PRE + d
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    cong = cong or ng.cong
    s = socket.create_connection(("127.0.0.1", cong), timeout=5)
    s = ctx.wrap_socket(s) if tls else s
    h = {"Host": "pi.lan:%d" % cong, "Connection": "close"}
    h.update(headers or {})
    s.sendall((dong_dau + " HTTP/1.1\r\n" + "".join("%s: %s\r\n" % kv for kv in h.items()) + "\r\n").encode("latin-1"))
    du = b""
    try:
        while True:
            b = s.recv(65536)
            if not b:
                break
            du += b
            if ws and b"\r\n\r\n" in du:
                break
    except (OSError, ssl.SSLError):
        pass
    s.close()
    dau, _, body = du.partition(b"\r\n\r\n")
    dong = dau.decode("latin-1").split("\r\n")
    kq = {}
    for x in dong[1:]:
        a, _, v = x.partition(":")
        kq[a.strip().lower()] = v.strip()
    return int(dong[0].split()[1]) if dong and dong[0] else 0, kq, body.decode("utf-8", "replace")


def _kuma_thay(ng):
    return list(ng.kuma.hits)


def test_4_chua_dang_nhap_bi_chan_trang_va_khong_cham_toi_kuma(ng):
    ng.kuma.hits.clear()
    st, h, _ = _gui(ng, "GET /")
    assert st == 302 and h["location"].startswith("https://pi.lan") and h["location"].endswith("/login") and ng.kuma.hits == []
    for p in ("/settings", "/socket.io/?EIO=4&transport=polling", "/status/abc", "/api/badge/1/status", "/metrics", "/upload/x", "/dashboard"):
        st, _, _ = _gui(ng, "GET " + p)
        assert st == 302, p
    assert ng.kuma.hits == []


def test_4_co_phien_hop_le_vao_duoc_va_kuma_khong_thay_cookie_console(ng):
    ng.kuma.hits.clear()
    st, _, body = _gui(ng, "GET /dashboard", {"Cookie": "cs=ok; session=BI-MAT-CONSOLE", "Authorization": "Basic eDp5"})
    assert st == 200 and body == "KUMA"
    dong, h = ng.kuma.hits[-1]
    assert dong.startswith("GET /dashboard ") and "cookie" not in h and "authorization" not in h        # cookie Console khong bao gio toi Kuma
    assert h["host"] == "pi.lan:%d" % ng.cong                                                          # Host giu nguyen cong -> kiem Origin cua Kuma dung


def test_l1_nginx_khong_chuyen_set_cookie_cua_kuma_ve_trinh_duyet(ng):
    s = socket.create_connection(("127.0.0.1", ng.kuma.port), timeout=5)                # DOI CHUNG: Kuma that su gui Set-Cookie
    s.sendall(b"GET / HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
    assert b"Set-Cookie: cs_phien=KUMA-GHI-DE" in s.recv(4096)
    s.close()
    for dong in ("GET /dashboard", "GET /api/push/AbC123xyz?status=up"):                # ca hai location
        st, h, body = _gui(ng, dong, {"Cookie": "cs=ok"})
        assert st == 200 and body == "KUMA" and "set-cookie" not in h, dong


def test_4_khong_du_quyen_403_khong_toi_kuma(ng):
    ng.kuma.hits.clear()
    st, _, body = _gui(ng, "GET /", {"Cookie": "cs=cam"})
    assert st == 403 and "Không có quyền" in body and ng.kuma.hits == []


def test_4_console_goi_auth_voi_header_an_toan(ng):
    ng.auth.hits.clear()
    _gui(ng, "GET /", {"Cookie": "cs=ok", "X-ConsolePi-Local": "1", "X-Forwarded-For": "1.2.3.4", "X-Original-URI": "/term-local/"})
    dong, h = ng.auth.hits[-1]
    assert dong.startswith("GET /_auth-giamsat ") and "x-consolepi-local" not in h and h["x-forwarded-proto"] == "https"       # nginx bo header nay (gia tri rong = khong gui): nguoi ngoai khong gia duoc man hinh cuc bo
    assert h["x-forwarded-for"] == "127.0.0.1" and "x-original-uri" not in h                           # khong tin header do nguoi goi tu dat


def test_4_websocket_chua_dang_nhap_bi_chan_co_phien_thi_len_sai_origin_bi_chan(ng):
    ws = {"Upgrade": "websocket", "Connection": "Upgrade", "Sec-WebSocket-Key": "dGhlIHNhbXBsZSBub25jZQ==", "Sec-WebSocket-Version": "13"}
    ng.kuma.hits.clear()
    st, _, _ = _gui(ng, "GET /socket.io/?EIO=4&transport=websocket", ws, ws=True)
    assert st == 302 and ng.kuma.hits == []                                                            # chua dang nhap: KHONG toi Kuma
    st, _, _ = _gui(ng, "GET /socket.io/?EIO=4&transport=websocket", dict(ws, Cookie="cs=cam"), ws=True)
    assert st == 403 and ng.kuma.hits == []                                                            # khong quyen
    st, _, _ = _gui(ng, "GET /socket.io/?EIO=4&transport=websocket", dict(ws, Cookie="cs=ok", Origin="https://pi.lan:%d" % ng.cong), ws=True)
    assert st == 101 and len(ng.kuma.hits) == 1                                                        # DOI CHUNG: co quyen + Origin dung -> len duoc
    assert ng.kuma.hits[0][1]["upgrade"].lower() == "websocket"
    n = len(ng.kuma.hits)
    for xau in ("https://evil.example", "https://pi.lan", "https://pi.lan:%d.evil.example" % ng.cong, "null"):                   # (khong so scheme: Cloudflare Tunnel, xem kuma-2 C1)
        st, _, _ = _gui(ng, "GET /socket.io/?EIO=4&transport=websocket", dict(ws, Cookie="cs=ok", Origin=xau), ws=True)
        assert st == 403, xau
    assert len(ng.kuma.hits) == n                                                                      # Origin la: khong toi Kuma
    st, _, _ = _gui(ng, "GET /socket.io/?EIO=4&transport=websocket", dict(ws, Cookie="cs=ok"), ws=True)
    assert st == 101                                                                                   # khong Origin (khong phai trinh duyet) van qua duoc phien hop le


def test_4_post_tu_trang_la_bi_chan_boi_origin(ng):
    ng.kuma.hits.clear()
    st, _, _ = _gui(ng, "POST /socket.io/?EIO=4&transport=polling", {"Cookie": "cs=ok", "Origin": "https://evil.example", "Content-Length": "0"})
    assert st == 403 and ng.kuma.hits == []
    st, _, _ = _gui(ng, "POST /socket.io/?EIO=4&transport=polling", {"Cookie": "cs=ok", "Origin": "https://pi.lan:%d" % ng.cong, "Content-Length": "0"})
    assert st == 200


def test_4_push_la_ngoai_le_duy_nhat_khong_can_dang_nhap(ng):
    ng.kuma.hits.clear()
    ng.auth.hits.clear()
    st, _, body = _gui(ng, "GET /api/push/AbC123xyz?status=up&msg=OK&ping=12")
    assert st == 200 and body == "KUMA" and ng.auth.hits == []                                         # khong hoi Console
    dong, h = ng.kuma.hits[-1]
    assert dong.startswith("GET /api/push/AbC123xyz?status=up&msg=OK&ping=12 ") and "cookie" not in h
    st, _, _ = _gui(ng, "POST /api/push/AbC123xyz?status=up", {"Content-Length": "0"})
    assert st == 200
    for m in ("DELETE", "PUT", "PATCH"):
        st, _, _ = _gui(ng, m + " /api/push/AbC123xyz")
        assert st == 403, m


PUSH_LACH = ["/api/push/abc/../../settings", "/api/push/abc%2f..%2f..%2fsettings", "/api/push/abc%2F..%2Fsettings", "/api/push/abc%2e%2e/x", "/api/push/abc/%2e%2e/%2e%2e/settings",
             "//api/push/abc", "/api//push/abc", "/api/push//abc", "/api/push/", "/api/push", "/api/push/abc/", "/api/push/abc/extra", "/api/push/../socket.io/",
             "/api/push/abc%00", "/api/push/abc;x", "/API/PUSH/abc", "/Api/push/abc", "/api/push/abc%0d%0aX-A:1", "/x/../api/push/abc", "/./api/push/abc", "/api/push/abc/.",
             "/api/push/abc%20", "/api/push/%61bc", "/api/push/abc\\..\\settings", "/api/push/abc?x=1#/../..", "/api/push/" + "a" * 65, "/api/push/ab%2fc", "/api/push/abc%252f..%252fsettings"]


@pytest.mark.parametrize("duong", PUSH_LACH)
def test_4_lach_push_khong_vao_duoc_kuma_khi_chua_dang_nhap(ng, duong):
    ng.kuma.hits.clear()
    st, _, body = _gui(ng, "GET " + duong)
    assert "KUMA" not in body and ng.kuma.hits == [], (duong, st)
    assert st in (302, 400, 404) or body == "CONSOLE", (duong, st)             # hoac Console tu xu ly (duong da thoat khoi tien to /giam-sat/app, khong phai cua Kuma)


def test_4_doi_chung_cac_duong_lach_do_la_duong_dang_nhap_binh_thuong_khi_co_phien(ng):
    """Chung to bo thu o tren dung: cung nhung duong do, CO phien thi di qua luong dang nhap (khong phai loi nginx lam chung bi chan oan)."""
    ng.kuma.hits.clear()
    st, _, body = _gui(ng, "GET /api/push/abc/extra", {"Cookie": "cs=ok"})
    assert st == 200 and body == "KUMA"
    st, _, _ = _gui(ng, "GET /api/push/abc/%2e%2e/settings", {"Cookie": "cs=ok"})
    assert st == 404 and len(ng.kuma.hits) == 1               # duong tro ve dang push nhung URI tho khong chuan: tu choi han, ke ca khi co phien (fail-closed)


def test_4_kuma_chet_502_khong_roi_vao_trang_tu_tai_lai(ng):
    ng.kuma.tat()
    try:
        st, h, body = _gui(ng, "GET /dashboard", {"Cookie": "cs=ok"})
        assert st == 503 and "Uptime Kuma chưa sẵn sàng" in body
        assert "refresh" not in body.lower() and "retry-after" not in h and "setTimeout" not in body and "location.reload" not in body     # khong lap vo han
        assert "khởi động" not in body                                                                 # khong phai trang 'Console dang khoi dong' (tu tai lai) cua cong 80
    finally:
        ng.kuma.bat()
    st, _, body = _gui(ng, "GET /dashboard", {"Cookie": "cs=ok"})
    assert st == 200 and body == "KUMA"                                                                # doi chung: Kuma len lai thi vao duoc


def test_4_console_khong_tra_loi_thi_fail_closed(ng):
    ng.auth.tat()
    ng.kuma.hits.clear()
    try:
        st, h, body = _gui(ng, "GET /dashboard", {"Cookie": "cs=ok"})
        assert st == 503 and ng.kuma.hits == [] and "refresh" not in body.lower()                      # khong co Console -> KHONG mo Kuma
        st, _, _ = _gui(ng, "GET /api/push/abc")
        assert st == 200                                                                               # push khong phu thuoc Console (ngoai le duy nhat)
    finally:
        ng.auth.bat()
    assert _gui(ng, "GET /dashboard", {"Cookie": "cs=ok"})[0] == 200


def test_4_cau_hinh_khong_co_duong_cong_khai_nao_khac():
    c = GS.nginx_conf()
    locs = re.findall(r"^location\s+((?:[=~]|\^~)\s+)?(\S+)", c, re.M)
    assert [(m.strip(), x) for m, x in locs if not x.startswith("@")] == [
        ("=", "/_cs_gs_auth"), ("=", PRE), ("~", '"^%s/api/push/(?<cs_gs_ma>[A-Za-z0-9]{1,64})$"' % PRE), ("^~", PRE + "/upload/"), ("~", '"^%s/(?!upload/)(?i:upload)/"' % PRE), ("", PRE + "/")]
    assert "healthz" not in c and "/status" not in c and "badge" not in c
    assert c.count("auth_request /_cs_gs_auth;") == 2                                                 # upload + con lai; push la ngoai le duy nhat
    push = c.split("location ~")[1].split("location ^~")[0]
    assert "auth_request" not in push and "limit_except GET POST" in push
    for khoi in (c.split("location ^~")[1], c.split("location " + PRE + "/ {")[1]):
        assert "error_page 401 = @go_login;" in khoi and "error_page 403 = @cs_gs_cam;" in khoi and "error_page 500 502 503 504 = @cs_gs_loi;" in khoi


def test_prefix_khop_o_moi_noi():
    """Tien to duong dan con phai GIONG HET o: ban va Kuma (cs-base.js + vite base), giamsat.TIEN_TO, map push trong nginx chinh."""
    assert GS.TIEN_TO == PRE
    patch = open(os.path.join(GOC, "tools", "kuma-ban-va", "duong-dan-con.patch"), encoding="utf-8").read()
    assert 'CS_BASE: "%s"' % PRE in patch and 'base: "%s/"' % PRE in patch
    assert "^%s/api/push/" % PRE in open(os.path.join(GOC, "config", "nginx-console-pi.conf"), encoding="utf-8").read()


def test_csp_chat_cho_moi_phan_hoi_kuma_va_tep_tai_len_khong_chay_duoc(ng):
    def csp(dong, **kw):
        st, h, _ = _gui(ng, dong, {"Cookie": "cs=ok"}, **kw)
        return st, h
    st, h = csp("GET /dashboard")
    c = h["content-security-policy"]
    assert st == 200 and "script-src 'self'" in c and "unsafe-inline" not in c.split("style-src")[0] and "unsafe-eval" not in c
    for muc in ("object-src 'none'", "base-uri 'self'", "frame-ancestors 'self'", "form-action 'none'", "default-src 'none'", "connect-src 'self'"):
        assert muc in c, muc
    assert "script-src 'self' 'unsafe" not in c and "script-src 'unsafe" not in c
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "SAMEORIGIN"
    st, h = csp("GET /upload/logo1.png")                                                              # tep nguoi dung tai len
    assert "sandbox" in h["content-security-policy"] and "script-src" not in h["content-security-policy"] and h["x-content-type-options"] == "nosniff" and h["content-disposition"] == "attachment"
    st, h = _gui(ng, "GET /api/push/AbC123xyz")[:2]                                                    # ca push (khong qua auth) cung co CSP
    assert "default-src 'none'" in h["content-security-policy"] and h["x-content-type-options"] == "nosniff"


def test_csp_cua_kuma_va_cors_bi_bo_dat_lai_cua_console(ng):
    """Kuma (bi chiem) khong the noi long CSP: header CSP/X-Frame-Options/ACAO tu Kuma bi bo, chi con ban cua nginx."""
    ng.kuma.them_header = "Content-Security-Policy: script-src *\r\nX-Frame-Options: ALLOWALL\r\nAccess-Control-Allow-Origin: *\r\n"
    try:
        st, h, _ = _gui(ng, "GET /dashboard", {"Cookie": "cs=ok"})
    finally:
        ng.kuma.them_header = ""
    assert st == 200 and "script-src 'self'" in h["content-security-policy"] and "*" not in h["content-security-policy"]
    assert h["x-frame-options"] == "SAMEORIGIN" and "access-control-allow-origin" not in h


def test_duong_ngoai_tien_to_va_lach_tien_to_khong_toi_kuma_ke_ca_co_phien(ng):
    """/giam-sat/app khong phai ^~ : dam bao khong location regex nao cua Console 'an' nham duong Kuma, va duong thoat khoi tien to khong bao gio toi Kuma."""
    ng.kuma.hits.clear()
    for duong in ("/storage/len", "/term-local/x", "/uem-vnc-ws/x", "/login", "/settings"):                 # duong cua Console (khong tien to): Kuma khong thay
        st, _, body = _gui(ng, "GET " + duong, {"Cookie": "cs=ok"}, tho=True)
        assert body == "CONSOLE" or st in (302, 400, 404, 502, 503), (duong, st)      # 502/503: /term-local nghe UNIX socket (C3), test khong dung ttyd; dieu can chung minh la Kuma khong thay (kiem ngay duoi)
    for duong in (PRE + "/../storage/len", PRE + "/%2e%2e/storage/len", PRE + "/upload/../../login", PRE + "//..//settings", "/giam-sat/appx/api/push/abc", "/giam-sat/app%2fapi/push/abc",
                  "/giam-sat/App/dashboard", "/giam-sat//app/dashboard", "/giam-sat/./app/dashboard", "/giam-sat/app"):
        st, _, body = _gui(ng, "GET " + duong, tho=True)                                                  # CHUA dang nhap: khong duong nao toi Kuma
        assert "KUMA" not in body and ng.kuma.hits == [], (duong, st)
    assert all(not x[0].split(" ")[1].startswith(("/storage", "/login", "/settings", "/term")) for x in ng.kuma.hits)
    st, h, _ = _gui(ng, "GET " + PRE, tho=True)                                                        # khong dau / cuoi: chuyen huong, khong toi Kuma
    assert st == 302 and h["location"].endswith(PRE + "/")


def test_giam_sat_qua_ca_cong_80_va_8880_cung_vao_duoc_va_kiosk_khong_duoc_mien(ng):
    ng.kuma.hits.clear()
    st, _, body = _gui(ng, "GET /dashboard", {"Cookie": "cs=ok"}, cong=ng.p80, tls=False)
    assert st == 200 and body == "KUMA"                                                                # LAN HTTP
    st, _, body = _gui(ng, "GET /dashboard", {"Cookie": "cs=ok"}, cong=ng.p8880, tls=False)           # man hinh Pi: auth gui X-ConsolePi-Local (Console that tra 401 cho cuc bo)
    assert st == 200                                                                                    # (Console gia khong xet header; xem test_5_man_hinh_cuc_bo...)
    assert "x-consolepi-local" in ng.auth.hits[-1][1] and ng.auth.hits[-1][1]["x-consolepi-local"] == "1"
    assert ng.kuma.hits[0][0].startswith("GET /dashboard ")


# ============================================================ 8. SAO LUU / KHOI PHUC
def _tao_kuma_db(goc, khoa="TOKEN-CANH-BAO-GIA"):
    d = os.path.join(goc, "data", "uptime-kuma")
    os.makedirs(d)
    c = sqlite3.connect(os.path.join(d, "kuma.db"))
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE notification (id INTEGER, config TEXT)")
    c.execute("INSERT INTO notification VALUES (1, ?)", (khoa,))
    c.commit()
    return c, d                                   # giu ket noi MO (Kuma dang chay): sao luu phai chup nhat quan, khong chep tep song


def test_8_sao_luu_gom_du_lieu_kuma_nhat_quan_va_khoi_phuc_lai_duoc(tmp_path, monkeypatch):
    import tarfile

    from consolesystem.features.backup import saoluu as S
    goc = str(tmp_path / "goc")
    os.makedirs(goc + "/config")
    open(goc + "/config/a.json", "w").write("{}")
    con, d = _tao_kuma_db(goc)
    open(os.path.join(d, "db-config.json"), "w").write('{"type":"sqlite"}')
    out = str(tmp_path / "bk.tar.gz")
    mf = S.tao_goi(goc, "cauhinh", out)
    ten = {t["duong"] for t in mf["tep"]}
    assert "data/uptime-kuma/kuma.db" in ten and "data/uptime-kuma/db-config.json" in ten
    assert not {x for x in ten if x.endswith(("kuma.db-wal", "kuma.db-shm"))}                          # khong chep tep WAL song
    tf = tarfile.open(out)
    snap = str(tmp_path / "snap.db")
    open(snap, "wb").write(tf.extractfile("data/uptime-kuma/kuma.db").read())
    assert sqlite3.connect(snap).execute("select config from notification").fetchall() == [("TOKEN-CANH-BAO-GIA",)]       # co ca khoa canh bao (bao cao ghi ro)
    S.kiem_goi(out)
    con.close()
    # DOI CHUNG: may khong co Kuma -> goi van tao duoc, khong co muc Kuma
    goc2 = str(tmp_path / "goc2")
    os.makedirs(goc2 + "/config")
    mf2 = S.tao_goi(goc2, "cauhinh", str(tmp_path / "bk2.tar.gz"))
    assert not [t for t in mf2["tep"] if "uptime-kuma" in t["duong"]]


def test_8_khoi_phuc_chep_lai_du_lieu_kuma(tmp_path, monkeypatch):
    from consolesystem.features.backup import saoluu as S
    goc = str(tmp_path / "goc")
    os.makedirs(goc + "/config")
    open(goc + "/.bo-cuc-moi", "w").write("")
    con, d = _tao_kuma_db(goc, "TRUOC")
    out = str(tmp_path / "bk.tar.gz")
    S.tao_goi(goc, "cauhinh", out)
    con.execute("UPDATE notification SET config='SAU'")
    con.commit()
    con.close()
    S.khoi_phuc(out, goc)
    assert sqlite3.connect(os.path.join(goc, "data", "uptime-kuma", "kuma.db")).execute("select config from notification").fetchall() == [("TRUOC",)]


def test_8_khoi_phuc_that_dung_kuma_roi_bat_lai_va_tra_quyen_tep(monkeypatch):
    goi = []
    monkeypatch.setattr(GS, "_chay", lambda c, **kw: goi.append(c) or type("R", (), {"returncode": 0})())
    monkeypatch.setattr(GS.os, "geteuid", lambda: 0)
    assert GS.truoc_khoi_phuc() is True and ["systemctl", "stop", GS.DICH_VU] in goi
    goi.clear()
    monkeypatch.setattr(GS, "_tai_khoan", lambda: False)                                              # khong co tai khoan: khong chown, van bat lai
    ds = []
    monkeypatch.setattr(GS, "bao_dam_thu_muc", lambda: ds.append(1))                                  # khoi phuc thay ca cay data/: thu muc Kuma phai duoc tao lai TRUOC khi bat
    tb = GS.sau_khoi_phuc(True)
    assert ["systemctl", "restart", GS.DICH_VU] in goi and tb and ds == [1]


# ============================================================ 1. SCRIPT CAI
SH = os.path.join(GOC, "tools", "cai-uptime-kuma.sh")


def test_1_script_ghim_phien_ban_va_sha256_khong_dong_vao_repo():
    r = subprocess.run(["bash", SH], env=dict(os.environ, KUMA_KIEM_SHA="1"), capture_output=True, text=True)
    v, a = r.stdout.split()
    assert v == "2.5.13" and len(a) == 64
    assert os.path.isfile(os.path.join(GOC, "tools", "kuma-ban-va", "duong-dan-con.patch"))
    ls = subprocess.run(["git", "ls-files", "--", "node_modules", "dist", "server"], cwd=GOC, capture_output=True, text=True).stdout
    assert "uptime-kuma" not in ls
    tracked = subprocess.run(["git", "ls-files"], cwd=GOC, capture_output=True, text=True).stdout
    assert "uptime-kuma/" not in tracked.replace("tools/cai-uptime-kuma.sh", "").replace("systemd/console-system-kuma.service", "")


def test_1_script_tu_choi_goi_sai_sha256(tmp_path):
    """Dung 'mang' gia (file://): goi sai ma bam -> thoat 3, khong cai gi."""
    if not shutil.which("curl") or not shutil.which("node"):
        pytest.skip("can curl + node")
    mir = tmp_path / "mir"
    (mir / "archive/refs/tags").mkdir(parents=True)
    (mir / "releases/download/2.5.13").mkdir(parents=True)
    (mir / "archive/refs/tags/2.5.13.tar.gz").write_bytes(b"gia")
    (mir / "releases/download/2.5.13/dist.tar.gz").write_bytes(b"gia")
    sh = (tmp_path / "s.sh")
    sh.write_text(open(SH).read().replace('URL="https://github.com/louislam/uptime-kuma"', 'URL="file://%s"' % mir))
    dich = tmp_path / "dich"
    r = subprocess.run(["bash", str(sh), str(dich)], capture_output=True, text=True)
    nv = subprocess.run(["node", "-v"], capture_output=True, text=True).stdout
    if r.returncode == 2:
        pytest.skip("Node < 20.4: " + nv)
    assert r.returncode == 3 and "SHA256" in r.stderr and not (dich / "app").exists()


# ============================================================ 7. DANG NHAP MOT LAN (Kuma THAT)
def _app_kuma():
    for p in (os.environ.get("CS_KUMA_APP"), GS.DIR_APP, "/tmp/kuma-opt/app"):
        if p and os.path.isfile(os.path.join(p, "server", "server.js")) and os.path.isdir(os.path.join(p, "node_modules", "socket.io-client")):
            return p
    return None


def _node():
    n = shutil.which("node")
    if not n:
        return None
    v = subprocess.run([n, "-v"], capture_output=True, text=True).stdout.strip().lstrip("v").split(".")
    return n if (int(v[0]), int(v[1])) >= (20, 4) else None


@pytest.fixture
def kuma_that(tmp_path):
    app_dir, node = _app_kuma(), _node()
    if not app_dir or not node:
        pytest.skip("khong co Uptime Kuma da cai (tools/cai-uptime-kuma.sh) hoac Node >= 20.4")
    cong = _cong_trong()
    data = tmp_path / "kdata"
    data.mkdir()
    env = dict(os.environ, DATA_DIR=str(data) + "/", UPTIME_KUMA_HOST="127.0.0.1", UPTIME_KUMA_PORT=str(cong), UPTIME_KUMA_DB_TYPE="sqlite", NODE_ENV="production")
    log = open(tmp_path / "kuma.log", "ab")
    tien = {}

    def chay():
        tien["p"] = subprocess.Popen([node, "server/server.js"], cwd=app_dir, env=env, stdout=log, stderr=log)
        for _ in range(120):
            try:
                socket.create_connection(("127.0.0.1", cong), timeout=0.3).close()
                return
            except OSError:
                time.sleep(0.5)
        tien["p"].kill()
        pytest.fail("Kuma khong len: " + open(tmp_path / "kuma.log", errors="replace").read()[-500:])

    def khoi_dong_lai():
        tien["p"].terminate()
        tien["p"].wait(20)
        chay()
    chay()
    yield type("K", (), {"pid": staticmethod(lambda: tien["p"].pid), "cong": cong, "data": data, "app": app_dir, "node": node, "log": tmp_path / "kuma.log", "khoi_dong_lai": staticmethod(khoi_dong_lai)})
    tien["p"].terminate()
    tien["p"].wait(20)


def _khoi_tao(k):
    return subprocess.run([k.node, os.path.join(GOC, "src", "scripts", "kuma-khoi-tao.js"), k.app], capture_output=True, text=True,
                          env={"PATH": os.environ["PATH"], "KUMA_PORT": str(k.cong)}, timeout=120)


def _trang_thai_dau(k):
    """Su kien dau tien Kuma gui cho nguoi la vao (khong co phien): 'setup' | 'loginRequired' | 'autoLogin'."""
    js = ("const {io}=require(process.argv[1]+'/node_modules/socket.io-client');const s=io('http://127.0.0.1:'+process.argv[2],{transports:['websocket']});"
          "for(const e of ['setup','loginRequired','autoLogin'])s.once(e,()=>{console.log(e);process.exit(0)});setTimeout(()=>process.exit(9),15000)")
    return subprocess.run([k.node, "-e", js, k.app, str(k.cong)], capture_output=True, text=True).stdout.strip()


def test_7_truoc_thiet_lap_la_setup_sau_thiet_lap_la_autologin_khong_ai_vao_duoc_trang_setup(kuma_that):
    k = kuma_that
    assert _trang_thai_dau(k) == "setup"                                                              # DOI CHUNG: truoc khi thiet lap, nguoi la thay trang setup (nen cong ngoai chi mo SAU buoc nay)
    r = _khoi_tao(k)
    assert r.returncode == 0 and r.stdout == "" and r.stderr == ""                                    # khong in gi (khong ro mat khau)
    assert _trang_thai_dau(k) == "autoLogin"                                                           # tu dang nhap: khong co man dang nhap rieng, khong con man setup
    c = sqlite3.connect(str(k.data / "kuma.db"))
    assert c.execute("select value from setting where key='disableAuth'").fetchone()[0] == "true"
    users = c.execute("select username, password from user").fetchall()
    assert len(users) == 1 and users[0][0] == "console" and users[0][1].startswith("$2")             # mat khau luu dang bam bcrypt, khong ro
    log = open(k.log, errors="replace").read()
    assert "password=" not in log.lower() and users[0][1] not in log


def test_7_chay_lai_khong_tao_them_tai_khoan_va_van_san_sang(kuma_that):
    k = kuma_that
    assert _khoi_tao(k).returncode == 0
    assert _khoi_tao(k).returncode == 0
    c = sqlite3.connect(str(k.data / "kuma.db"))
    assert c.execute("select count(*) from user").fetchone()[0] == 1


def test_7_kuma_bi_bat_lai_dang_nhap_rieng_thi_phat_hien_ma_3_va_truoc_tu_sua(kuma_that, monkeypatch, tmp_path):
    k = kuma_that
    assert _khoi_tao(k).returncode == 0
    c = sqlite3.connect(str(k.data / "kuma.db"))
    c.execute("UPDATE setting SET value='false' WHERE key='disableAuth'")
    c.commit()
    c.close()
    assert _trang_thai_dau(k) == "autoLogin"                                                           # Kuma nho cai dat trong bo nho: chua thay doi
    k.khoi_dong_lai()                                                                                  # (nhu luc dich vu khoi dong lai)
    assert _trang_thai_dau(k) == "loginRequired"
    assert _khoi_tao(k).returncode == 3                                                                # khong the dang nhap (khong ai biet mat khau) -> bao loi, KHONG ai duoc danh dau san sang
    import importlib.util
    spec = importlib.util.spec_from_file_location("kuma_dich_vu", os.path.join(GOC, "src", "scripts", "kuma-dich-vu.py"))
    kd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kd)
    monkeypatch.setattr(kd.GS.DD, "THU_MUC_DU_LIEU", str(tmp_path))
    monkeypatch.setattr(kd.GS, "dir_du_lieu", lambda: str(k.data))
    monkeypatch.setattr(kd.GS, "nap_tuong_lua", lambda: (True, ""))
    monkeypatch.setattr(kd.pwd, "getpwnam", lambda t: type("P", (), {"pw_uid": os.getuid(), "pw_gid": os.getgid()})())
    assert kd.truoc() == 0                                                                             # ExecStartPre: dat lai disableAuth truoc khi Kuma len
    k.khoi_dong_lai()
    assert _trang_thai_dau(k) == "autoLogin" and _khoi_tao(k).returncode == 0


def test_7_sau_chi_ghi_co_san_sang_khi_thiet_lap_xong(kuma_that, monkeypatch, tmp_path):
    k = kuma_that
    import importlib.util
    spec = importlib.util.spec_from_file_location("kuma_dich_vu", os.path.join(GOC, "src", "scripts", "kuma-dich-vu.py"))
    kd = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kd)
    co = str(tmp_path / "run" / "san-sang")
    monkeypatch.setattr(kd.GS, "FLAG_SAN_SANG", co)
    monkeypatch.setattr(kd.GS, "CONG_NOI_BO", k.cong)
    monkeypatch.setattr(kd.GS, "DIR_APP", k.app)
    monkeypatch.setattr(kd.GS, "TAI_KHOAN", __import__("pwd").getpwuid(os.getuid()).pw_name)            # Kuma thu chay bang uid hien tai
    monkeypatch.setenv("CS_KUMA_NODE", k.node)
    monkeypatch.setenv("MAINPID", str(k.pid()))
    monkeypatch.setattr(kd.subprocess, "run", (lambda real: lambda c, **kw: real([k.node] + list(c[1:]), **dict(kw, env=dict(kw.get("env") or {}, PATH=os.environ["PATH"]))))(subprocess.run))
    assert not os.path.exists(co)
    assert kd.sau() == 0 and os.path.exists(co)                                                        # thiet lap xong moi co co
    monkeypatch.setattr(kd.GS, "FLAG_SAN_SANG", co)
    assert kd.GS.san_sang()                                                                            # co tro dung tien trinh Kuma dang song
    # DOI CHUNG: script thiet lap hong -> thoat 1, KHONG co co san sang
    os.remove(co)
    monkeypatch.setattr(kd.subprocess, "run", lambda c, **kw: type("R", (), {"returncode": 1, "stderr": "hong", "stdout": ""})())
    assert kd.sau() == 1 and not os.path.exists(co)


def test_7_khong_co_ma_xac_thuc_nao_trong_script_va_dich_vu():
    js = open(os.path.join(GOC, "src", "scripts", "kuma-khoi-tao.js"), encoding="utf-8").read()
    assert "crypto.randomBytes" in js and "console.log" not in js and "console.error(\"kuma-khoi-tao:\", e.message)" in js
    import re
    assert not re.search(r"password\s*[:=]\s*[\"'][^\"']+[\"']", js)                                    # khong mat khau co dinh


# ============================================================ bat / tat: thu tu va hoan tac (lenh he thong gia)
@pytest.fixture
def he_thong(tmp_path, monkeypatch):
    """Gia moi lenh he thong + thu muc: ghi lai THU TU de kiem 'Kuma len va thiet lap xong TRUOC khi cong ngoai mo'."""
    nk = []
    monkeypatch.setattr(GS.DD, "THU_MUC_DU_LIEU", str(tmp_path / "data"))
    monkeypatch.setattr(GS, "DIR_NGINX", str(tmp_path / "ngd"))
    monkeypatch.setattr(GS, "FILE_NGINX", str(tmp_path / "ngd" / "giamsat.conf"))
    monkeypatch.setattr(GS, "FILE_NGINX_CU", str(tmp_path / "cu-8444.conf"))
    monkeypatch.setattr(GS.os, "geteuid", lambda: 0)
    monkeypatch.setattr(GS, "dieu_kien", lambda: [])
    monkeypatch.setattr(GS, "_kuma_co_san", lambda: True)
    (tmp_path / "unit").write_text("[Unit]\n")
    monkeypatch.setattr(GS, "FILE_UNIT", str(tmp_path / "unit"))
    monkeypatch.setattr(GS, "_tai_khoan", lambda: True)
    monkeypatch.setattr(GS, "bao_dam_thu_muc", lambda: os.makedirs(GS.dir_du_lieu(), exist_ok=True))
    monkeypatch.setattr(GS, "nginx_conf", lambda: "server {}\n")
    monkeypatch.setattr(GS, "go_tuong_lua", lambda: nk.append("go-nft"))
    cau = {"dich_vu_ok": True, "nginx_t_ok": True, "khong_dung_duoc": False}
    dung = []

    def chay(c, **kw):
        nk.append(" ".join(c[:3]))
        r = type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()
        if c[:2] == ["systemctl", "disable"] and not cau["khong_dung_duoc"]:
            dung.append(1)                                   # dich vu da dung that
        if c[:2] == ["systemctl", "is-active"] and dung:
            r.returncode = 3
        if c[:2] == ["systemctl", "enable"] and not cau["dich_vu_ok"]:
            r.returncode, r.stderr = 1, "loi"
        if c[:2] == ["systemctl", "is-active"] and not cau["dich_vu_ok"]:
            r.returncode = 3
        if c[:2] == ["nginx", "-t"] and not cau["nginx_t_ok"]:
            r.returncode, r.stderr = 1, "nginx -t loi"
        if c[:2] == ["nginx", "-t"] and cau["nginx_t_ok"]:
            nk.append("conf-ton-tai=%s" % os.path.exists(GS.FILE_NGINX))
        return r
    monkeypatch.setattr(GS, "_chay", chay)
    return nk, cau


def test_bat_dich_vu_len_truoc_roi_moi_ghi_conf_nginx(he_thong):
    nk, _ = he_thong
    ok, tb = GS.bat()
    assert ok, tb
    i_dv = next(i for i, x in enumerate(nk) if x.startswith("systemctl enable --now"))
    i_ng = next(i for i, x in enumerate(nk) if x.startswith("nginx -t"))
    assert i_dv < i_ng                                                                 # Kuma (ExecStartPost da thiet lap) xong truoc khi location nginx ton tai
    assert nk[i_ng + 1] == "conf-ton-tai=True" and GS.dang_bat() and os.path.exists(GS.FILE_NGINX)


def test_bat_that_bai_o_dich_vu_thi_hoan_tac_het_khong_mo_duong_vao(he_thong):
    nk, cau = he_thong
    cau["dich_vu_ok"] = False
    ok, tb = GS.bat()
    assert not ok and "không chạy được" in tb
    assert not GS.dang_bat() and not os.path.exists(GS.FILE_NGINX)                    # khong de lai dau hieu bat, khong co conf
    assert not any(x.startswith("nginx -t") for x in nk)                              # chua tung ghi nginx
    assert any(x.startswith("systemctl disable --now") for x in nk)                   # dich vu bi tat lai


def test_bat_that_bai_o_nginx_t_thi_go_conf_va_tat_dich_vu(he_thong):
    nk, cau = he_thong
    cau["nginx_t_ok"] = False
    ok, tb = GS.bat()
    assert not ok and "nginx" in tb and not GS.dang_bat() and not os.path.exists(GS.FILE_NGINX)
    assert any(x.startswith("systemctl disable --now") for x in nk)


def test_bat_khong_chay_neu_dieu_kien_chua_du(he_thong, monkeypatch):
    nk, _ = he_thong
    monkeypatch.setattr(GS, "dieu_kien", lambda: ["Chưa có Uptime Kuma trên máy."])
    ok, tb = GS.bat()
    assert not ok and "Uptime Kuma" in tb and nk == [] and not GS.dang_bat()                 # khong dong vao he thong


def test_dieu_kien_nginx_chinh_phai_co_include_kuma_phai_la_ban_va_duong_dan_con(tmp_path, monkeypatch):
    chinh = tmp_path / "console-pi.conf"
    monkeypatch.setattr(GS, "FILE_NGINX_CHINH", str(chinh))
    monkeypatch.setattr(GS.os.path, "exists", lambda p: True)
    monkeypatch.setattr(GS, "_kuma_co_san", lambda: True)
    assert any("nginx" in x for x in GS.dieu_kien())                                          # khong doc duoc / khong co dong include
    chinh.write_text("server { }\n")
    assert any("chưa có phần Uptime Kuma" in x for x in GS.dieu_kien())                           # nginx chinh ban cu (chua co include)
    chinh.write_text("server { include %s/*.conf; }\n" % GS.DIR_NGINX)
    assert GS.dieu_kien() == []                                                                # DOI CHUNG: du thi bat duoc
    monkeypatch.setattr(GS, "_kuma_co_san", lambda: False)
    assert any("cai-uptime-kuma.sh" in x for x in GS.dieu_kien())                              # chua co Kuma tren may


def test_kuma_co_san_chi_nhan_ban_va_duong_dan_con_khong_nhan_kuma_goc_hay_chang_1(tmp_path, monkeypatch):
    app = tmp_path / "app"
    for f in ("server/server.js", "server/cs-base.js", "dist/index.html"):
        (app / f).parent.mkdir(parents=True, exist_ok=True)
        (app / f).write_text("x")
    (app / "node_modules").mkdir()
    monkeypatch.setattr(GS, "DIR_APP", str(app))
    assert GS._kuma_co_san() is False                                                          # dist goc (base /)
    (app / "dist/index.html").write_text('<script src="/assets/index-1.js"></script>')
    assert GS._kuma_co_san() is False
    (app / "dist/index.html").write_text('<script src="%s/assets/index-1.js"></script>' % GS.TIEN_TO)
    assert GS._kuma_co_san() is True                                                           # DOI CHUNG: ban da va
    (app / "server/cs-base.js").unlink()
    assert GS._kuma_co_san() is False                                                          # may chu chua va (dist da va nhung server khac)


def test_don_conf_cong_rieng_cua_chang_1_khi_bat_tat_khoi_dong(he_thong, tmp_path, monkeypatch):
    nk, _ = he_thong
    cu = tmp_path / "cu-8444.conf"
    cu.write_text("server { listen 1; }")
    assert GS.bat()[0] and not cu.exists() and "systemctl reload nginx" in nk                   # bat: don + nap lai
    cu.write_text("server { listen 1; }")
    nk.clear()
    assert GS.tat()[0] and not cu.exists()                                                      # tat: don
    cu.write_text("server { listen 1; }")
    nk.clear()
    monkeypatch.setattr(GS.os, "geteuid", lambda: 0)
    monkeypatch.delenv("CONSOLE_PI_DATA", raising=False)
    GS.khoi_dong()                                                                              # Console khoi dong khi Giam sat TAT: van don + nap lai
    assert not cu.exists() and "systemctl reload nginx" in nk


def test_bat_tu_choi_neu_khong_phai_root(monkeypatch):
    monkeypatch.setattr(GS.os, "geteuid", lambda: 1000)
    assert GS.bat()[0] is False and GS.tat()[0] is False


def test_l8_khong_dung_duoc_kuma_thi_giu_luat_tuong_lua_dung_duoc_thi_go(he_thong):
    nk, cau = he_thong
    assert GS.bat()[0]
    cau["khong_dung_duoc"] = True
    nk.clear()
    ok, tb = GS.tat()
    assert not ok and "go-nft" not in nk and "systemctl stop" in tb and not os.path.exists(GS.FILE_NGINX)       # cong ngoai van dong, luat nft con
    cau["khong_dung_duoc"] = False
    nk.clear()
    assert GS.tat()[0] and "go-nft" in nk                                                                       # DOI CHUNG: dung duoc -> go nhu cu


def test_tat_go_conf_truoc_roi_dung_dich_vu_giu_du_lieu(he_thong, tmp_path):
    nk, _ = he_thong
    assert GS.bat()[0]
    os.makedirs(GS.dir_du_lieu(), exist_ok=True)
    open(os.path.join(GS.dir_du_lieu(), "kuma.db"), "w").write("x")
    nk.clear()
    ok, _ = GS.tat()
    assert ok and not GS.dang_bat() and not os.path.exists(GS.FILE_NGINX)
    assert nk.index("systemctl reload nginx") < next(i for i, x in enumerate(nk) if x.startswith("systemctl disable --now"))      # dong cong truoc, roi moi dung dich vu
    assert "go-nft" in nk and os.path.exists(os.path.join(GS.dir_du_lieu(), "kuma.db"))                                           # luat go, DU LIEU con


def test_3_sau_chi_tin_cong_3001_do_tai_khoan_kuma_mo():
    import importlib.util
    import socket
    spec = importlib.util.spec_from_file_location("kuma_dv", os.path.join(os.path.dirname(__file__), "..", "src", "scripts", "kuma-dich-vu.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("127.0.0.1", GS.CONG_NOI_BO))
    except OSError:
        pytest.skip("cong 3001 dang ban")
    s.listen(1)
    try:
        assert m._chu_cong_noi_bo() == os.getuid()                 # chu la ben dang nghe that (doi chung: uid khac -> sau() tu choi)
    finally:
        s.close()
    assert m._chu_cong_noi_bo() is None


# ============================================================ kuma-2: L2, L7, M1, L4, L3
def test_l2_l7_luat_nft_chan_uid_kuma_toi_nginx_guacd_kiosk_va_moi_cong_loopback_cua_console():
    r = GS.nft_luat(33, 998)
    assert "8444" not in r
    for cong in ("80", "443", "4822", "5000", "8880", "8895", "9222", "8001-8012"):
        assert re.search(r"tcp dport \{[^}]*\b%s\b[^}]*\} ip daddr 127\.0\.0\.0/8 meta skuid 998 reject" % cong, r), cong
    assert re.search(r"tcp dport \{[^}]*\b4822\b[^}]*\} ip6 daddr ::1 meta skuid 998 reject", r)
    assert "tcp dport 3001 ip daddr 127.0.0.0/8 meta skuid != { 0, 33 } reject" in r              # DOI CHUNG: 3001 van cho root + nginx
    assert "skuid 998" not in GS.nft_luat(33)[:0] + GS.nft_luat(33)                              # khong co uid Kuma thi khong them luat


def test_m1_don_vi_systemd_chan_cloudflared_va_khong_cho_chay_tep_noi_kuma_ghi_duoc():
    u = open(os.path.join(os.path.dirname(__file__), "..", "systemd", "console-system-kuma.service"), encoding="utf-8").read()
    ip = next(x for x in u.splitlines() if x.startswith("InaccessiblePaths="))
    assert all("-" + p in ip for p in ("/usr/bin/cloudflared", "/usr/local/bin/cloudflared")) and "ReadWritePaths=/var/lib/console-system/data/uptime-kuma" in u
    ne = next(x for x in u.splitlines() if x.startswith("NoExecPaths="))
    assert "/var/lib/console-system/data/uptime-kuma" in ne and "/tmp" in ne
    for p in ne.split("=", 1)[1].split():                                    # khong chan nham noi Kuma can chay: node, ung dung, /usr
        assert not "/opt/uptime-kuma".startswith(p.rstrip("/") + "/") and not "/usr/bin/node".startswith(p.rstrip("/") + "/"), p


def test_l4_san_sang_khong_treo_voi_fifo_khong_theo_lien_ket_chi_nhan_tep_thuong(gs, tmp_path):
    assert GS.san_sang() is True                                             # DOI CHUNG: co that van la san sang
    f = str(tmp_path / "san-sang")
    os.remove(f)
    os.mkfifo(f)                                                              # Kuma (chu thu muc) dat FIFO vao: truoc day open() treo vo han
    t = time.time()
    assert GS.san_sang() is False and time.time() - t < 2
    os.remove(f)
    GS.ghi_san_sang(os.getpid())
    ban = str(tmp_path / "ban")
    os.rename(f, ban)
    os.symlink(ban, f)
    assert GS.san_sang() is False                                             # lien ket mem -> khong nhan
    os.remove(f)
    os.rename(ban, f)
    assert GS.san_sang() is True


def test_l3_sao_luu_tu_choi_kuma_db_la_lien_ket_mem_hoac_thu_muc_lien_ket(tmp_path):
    from consolesystem.features.backup import saoluu as SL
    goc = tmp_path / "goc"
    (goc / "data" / "uptime-kuma").mkdir(parents=True)
    (tmp_path / "ngoai.db").write_text("SQLite khac")
    (goc / "data" / "uptime-kuma" / "kuma.db").symlink_to(tmp_path / "ngoai.db")
    with pytest.raises(SL.LoiSaoLuu):
        SL._ghi_tar(str(goc), "toanbo", io.BytesIO())
    (goc / "data" / "uptime-kuma" / "kuma.db").unlink()
    (goc / "data" / "uptime-kuma").rmdir()
    (tmp_path / "khac").mkdir()
    (goc / "data" / "uptime-kuma").symlink_to(tmp_path / "khac")                # thu muc la lien ket
    (tmp_path / "khac" / "kuma.db").write_text("x")
    with pytest.raises(SL.LoiSaoLuu):
        SL._ghi_tar(str(goc), "toanbo", io.BytesIO())


def test_cai_sai_sha_thi_dung_khong_de_lai_gi(tmp_path):
    """Ma nguon ngoai tuyen sai SHA256 -> thoat 3, khong tao app/ nua chung (neu may khong co node>=20.4 thi bo qua)."""
    bad = tmp_path / "x.tgz"; bad.write_bytes(b"khong phai ma nguon kuma")
    dich = tmp_path / "dich"
    r = subprocess.run(["bash", os.path.join(GOC, "tools", "cai-uptime-kuma.sh"), str(dich)], env={**os.environ, "KUMA_SRC_TGZ": str(bad)}, capture_output=True, text=True)
    if r.returncode == 2:
        pytest.skip("may khong co node >= 20.4")
    assert r.returncode == 3 and not (dich / "app").exists() and not (dich / "app.moi").exists()


def test_push_khong_chuyen_upgrade_va_giu_x_content_type():
    c = GS.nginx_conf()
    push = c[c.index("api/push"):c.index("location ^~")]
    assert "Upgrade" not in push and "proxy_hide_header X-Content-Type-Options" in c


def test_tat_bao_loi_khi_khong_xoa_duoc_conf_nginx(monkeypatch, tmp_path):
    f = tmp_path / "giamsat.conf"; f.write_text("x")
    monkeypatch.setattr(GS, "FILE_NGINX", str(f)); monkeypatch.setattr(GS, "FILE_NGINX_CU", str(tmp_path / "khong-co"))
    monkeypatch.setattr(GS, "_file_bat", lambda: str(tmp_path / "bat")); monkeypatch.setattr(GS.os, "geteuid", lambda: 0)
    monkeypatch.setattr(GS, "_chay", lambda *a, **k: subprocess.CompletedProcess(a, 0, "", ""))
    real = os.remove
    monkeypatch.setattr(GS.os, "remove", lambda p: (_ for _ in ()).throw(PermissionError()) if p == str(f) else real(p))
    ok, tb = GS.tat()
    assert not ok and "VẪN CÒN" in tb


def test_cai_npm_khong_chay_bang_root(tmp_path):
    """kuma-4: npm ci/build chay bang tai khoan khong dac quyen, root chi chep ket qua vao dich (chu root). Can sudo -n + ma nguon da tai (KUMA_TEST_SRC), neu khong thi bo qua."""
    import shutil, tempfile
    src = os.environ.get("KUMA_TEST_SRC", "/tmp/k4/src.tgz")
    if not os.path.exists(src) or subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode:
        pytest.skip("can sudo -n va ma nguon Kuma (KUMA_TEST_SRC)")
    node_dir = os.environ.get("KUMA_TEST_NODE", "/tmp/k4/node22/bin")      # Node doc duoc boi nobody (node trong $HOME 750 thi nobody khong chay duoc)
    if not os.path.exists(node_dir + "/node"):
        pytest.skip("can Node doc duoc boi nobody (KUMA_TEST_NODE)")
    w = tempfile.mkdtemp(prefix="k4t", dir="/tmp"); os.chmod(w, 0o755)      # nobody phai vao duoc (TMPDIR khac thi 700)
    try:
        shim = os.path.join(w, "bin"); os.mkdir(shim); os.chmod(shim, 0o755)      # umask 077 de lai boi test khac
        log = os.path.join(w, "uid.log"); open(log, "w").close(); os.chmod(log, 0o666)
        with open(os.path.join(shim, "npm"), "w") as f: f.write(
            f'#!/bin/bash\n[ -e {w}/fail ] && exit 1\necho "$1 uid=$(id -u) home=$HOME" >> {log}\n'
            'case "$1" in run) mkdir -p dist; echo /giam-sat/app/assets/ > dist/index.html;; ci) mkdir -p node_modules/express; touch server/x;; esac\n')
        os.chmod(os.path.join(shim, "npm"), 0o755)
        dich = os.path.join(w, "dich")
        env = {"PATH": f"{shim}:{os.path.dirname(shutil.which('bash'))}:/usr/bin:/bin:" + node_dir, "KUMA_SRC_TGZ": src}
        r = subprocess.run(["sudo", "-n", "env"] + [f"{k}={v}" for k, v in env.items()] + ["bash", SH, dich], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        lines = open(log).read().split("\n")
        assert any(x.startswith("ci ") for x in lines) and any(x.startswith("run ") for x in lines), lines
        assert all("uid=0" not in x for x in lines if x), lines
        st = os.stat(os.path.join(dich, "app", "server", "server.js"))
        assert st.st_uid == 0 and os.path.isdir(os.path.join(dich, "app", "node_modules", "express"))
        open(os.path.join(w, "fail"), "w").close()        # npm hong -> thoat 4, khong de lai app/ app.moi/ trong dich moi
        d2 = os.path.join(w, "dich2")
        r = subprocess.run(["sudo", "-n", "env"] + [f"{k}={v}" for k, v in env.items()] + ["bash", SH, d2], capture_output=True, text=True)
        assert r.returncode == 4 and "LOI" in r.stderr and not os.path.exists(os.path.join(d2, "app")) and not os.path.exists(os.path.join(d2, "app.moi")), r.stderr
    finally:
        subprocess.run(["sudo", "-n", "rm", "-rf", w])


def test_upload_hoa_thuong_bi_404_chi_upload_thuong_duoc_qua(ng):
    """kuma-4: Express khop /Upload/ khong phan biet hoa thuong -> bien the hoa/thuong khong duoc lot qua location chung (mat sandbox CSP); chi /upload/ thuong 200."""
    for p in ("/Upload/logo1.png", "/UPLOAD/logo1.png", "/uPlOaD/x", "/%55pload/x"):
        assert _gui(ng, "GET " + p, {"Cookie": "cs=ok"})[0] == 404, p
    assert _gui(ng, "GET /upload/logo1.png", {"Cookie": "cs=ok"})[0] == 200


def test_trang_cai_dat_bao_loi_khi_thieu_conf_nginx(monkeypatch, tmp_path):
    """kuma-4: Giam sat bat + Kuma chay nhung thieu giamsat.conf (nginx hong luc khoi dong) -> trang phai bao loi, khong noi 'chay binh thuong'."""
    from consolesystem.features.settings import giam_sat as UI
    monkeypatch.setattr(GS, "dang_bat", lambda: True)
    monkeypatch.setattr(GS, "san_sang", lambda: True)
    monkeypatch.setattr(GS, "_chay", lambda *a, **k: subprocess.CompletedProcess(a, 0))
    monkeypatch.setattr(UI, "render_page", lambda h, **k: h)
    monkeypatch.setattr(UI.CSRF, "token", lambda: "t")
    conf = tmp_path / "giamsat.conf"
    monkeypatch.setattr(GS, "FILE_NGINX", str(conf))
    h = UI.trang()
    assert "chạy bình thường" not in h and "nginx" in h and GS.trang_thai()["nginx_ok"] is False
    conf.write_text("x")
    assert "chạy bình thường" in UI.trang() and GS.trang_thai()["nginx_ok"] is True


# ---- kuma-6: moi duong dong goi/cai/go phai mang du tep cua Giam sat (loi that: may cai bang install.sh thieu tools/kuma-ban-va/)
def _doc(*p):
    return open(os.path.join(GOC, *p), encoding="utf-8").read()


def test_6_ban_phat_hanh_tu_repo_that_co_ban_va_va_script_cai_chay_duoc_tu_ban_do(tmp_path):
    sys.path.insert(0, os.path.join(GOC, "src"))
    from consolesystem.core import phathanh as P
    opt = str(tmp_path / "opt")
    ten = P.tao_ban(GOC, opt)
    t = os.path.join(opt, "releases", ten, "tools")
    assert os.path.isfile(os.path.join(t, "kuma-ban-va", "duong-dan-con.patch"))
    assert P.kiem_ban(opt, ten) == []
    # chay tu BAN DA DUNG (khong phai repo): script tim thay ban va canh no
    r = subprocess.run(["bash", os.path.join(t, "cai-uptime-kuma.sh")], env=dict(os.environ, KUMA_KIEM_SHA="1"), capture_output=True, text=True)
    assert r.returncode == 0 and len(r.stdout.split()[1]) == 64, r.stderr
    # doi chung: bo thu muc ban va khoi ban -> script phai dung, khong cai gi
    P._mo_khoa(os.path.join(opt, "releases", ten))                # ban phat hanh la chi doc
    shutil.rmtree(os.path.join(t, "kuma-ban-va"))
    r2 = subprocess.run(["bash", os.path.join(t, "cai-uptime-kuma.sh"), str(tmp_path / "dich")], capture_output=True, text=True)
    assert r2.returncode != 0 and not os.path.exists(tmp_path / "dich" / "app")


def test_6_cai_cu_va_cap_nhat_pi_chep_kuma_ban_va_va_go_cai_dat_don_giam_sat():
    for f in ("install.sh", "tools/cap-nhat-pi.sh"):
        assert "tools/kuma-ban-va" in _doc(*f.split("/")), f
    u = _doc("uninstall.sh")
    assert "console-system-kuma" in u.split("SERVICES=(")[1].split(")")[0]      # khong de Kuma chay ngam sau khi go
    assert "console_kuma" in u and "/opt/uptime-kuma" in u


def test_6_ban_va_chan_ack_checkDomain_den_sau_khi_roi_trang():
    # Loi that (Kuma goc, tai lai duoc tren ca Kuma khong va): ack cua checkDomain den sau khi EditMonitor roi di; vue-i18n da xoa this.$t -> "this.$t is not a function"
    patch = _doc("tools", "kuma-ban-va", "duong-dan-con.patch")
    hunk = patch.split("diff --git a/src/pages/EditMonitor.vue")[1]
    assert '+                    if (this.$.isUnmounted) return;' in hunk and 'emit("checkDomain"' in hunk


def test_7_ban_va_changeLang_en_GB_va_ma_la_khong_nem_loi():
    # Kuma goc: ma "en-GB" nhung file la en_GB.json ("ge" khong co file) -> langModules[...] undefined -> "is not a function" moi lan tai trang voi navigator.language=en-GB
    hunk = _doc("tools", "kuma-ban-va", "duong-dan-con.patch").split("diff --git a/src/mixins/lang.js")[1]
    assert 'lang.replace("-", "_")' in hunk and 'langModules["../lang/en.json"]' in hunk


def test_7_cai_kuma_try_restart_khi_dang_chay_khong_tu_bat_va_bao_loi(tmp_path):
    import subprocess
    sh = _doc("tools", "cai-uptime-kuma.sh")
    blk = "if command -v systemctl" + sh.split("if command -v systemctl", 1)[1].split('echo "Da cai Uptime Kuma')[0]
    assert "try-restart" in blk
    bindir = tmp_path / "bin"; bindir.mkdir()
    def run(active, restart_rc):
        (bindir / "systemctl").write_text(
            '#!/bin/bash\necho "$@" >> "%s/log"\n[ "$1" = is-active ] && exit %d\n[ "$1" = try-restart ] && exit %d\nexit 0\n' % (tmp_path, 0 if active else 3, restart_rc))
        (bindir / "systemctl").chmod(0o755)
        (tmp_path / "log").write_text("")
        r = subprocess.run(["bash", "-c", blk], env={"PATH": f"{bindir}:/usr/bin:/bin"}, capture_output=True, text=True)
        return r.returncode, (tmp_path / "log").read_text()
    rc, log = run(True, 0);  assert rc == 0 and "try-restart console-system-kuma" in log
    rc, log = run(False, 0); assert rc == 0 and "try-restart" not in log and "start" not in log.replace("is-active", "")   # tat -> khong bat
    rc, _ = run(True, 1);    assert rc == 7                                                                                    # restart hong -> bao loi


def test_8_menu_nhom_he_thong_dich_vu(app, kho, gs):
    """kuma-8: nhom 'He thong dich vu' tren 'Quan ly nguoi dung'; tab Giam sat chi khi BAT va co quyen; nhom rong thi an; Giam sat khong con trong nhom Cai dat."""
    from consolesystem.web import layout as L
    from consolesystem.core import phan_quyen as PQ
    ten = lambda nav: [m[1] for m in nav]
    cac = lambda nav, nhom: [c[0] for m in nav if m[1] == nhom for c in m[3]]
    ds = ten(L.NAV_ITEMS)
    assert ds.index("Hệ thống dịch vụ") + 1 == ds.index("Quản lý người dùng")
    assert "/giam-sat" not in cac(L.NAV_ITEMS, "Cài đặt")
    sa = L._nav_cho(PQ.NguCanh(True))
    assert cac(sa, "Hệ thống dịch vụ") == ["/he-thong-dich-vu", "/giam-sat"]
    nc = PQ.NguCanh(False, {"giam-sat": "toan"}, {})
    assert cac(L._nav_cho(nc), "Hệ thống dịch vụ") == ["/giam-sat"]                    # duoc cap quyen Giam sat, khong quan tri: chi tab Giam sat
    assert "Hệ thống dịch vụ" not in ten(L._nav_cho(PQ.NguCanh()))                      # khong quyen: an ca nhom
    os.remove(os.path.join(GS.DD.THU_MUC_DU_LIEU, "giamsat.bat"))                       # tat
    assert cac(L._nav_cho(PQ.NguCanh(True)), "Hệ thống dịch vụ") == ["/he-thong-dich-vu"]
    assert "Hệ thống dịch vụ" not in ten(L._nav_cho(nc))                                # nhom rong khi tat: an


def test_node_cve_2026_143945_bi_tu_choi(tmp_path):
    """wazuh-2: cai-uptime-kuma.sh tu choi Node 26.0.0-26.15.0 (CVE-2026-143945); cac ban khac qua buoc kiem Node."""
    import subprocess
    sh = os.path.join(GOC, "tools", "cai-uptime-kuma.sh")
    bindir = tmp_path / "bin"; bindir.mkdir()
    for c in ("npm", "patch", "curl", "tar", "sha256sum"):
        (bindir / c).write_text("#!/bin/sh\nexit 0\n"); (bindir / c).chmod(0o755)
    def chay(v):
        (bindir / "node").write_text('#!/bin/sh\n[ "$1" = -v ] && echo %s\nexit 0\n' % v); (bindir / "node").chmod(0o755)
        r = subprocess.run(["bash", sh, str(tmp_path / "dich")], env={"PATH": f"{bindir}:/usr/bin:/bin"}, capture_output=True, text=True)
        return r.returncode, r.stderr
    for v in ("v26.0.0", "v26.14.9", "v26.15.0"):
        rc, err = chay(v); assert rc == 2 and "CVE-2026-143945" in err, (v, err)
    for v in ("v26.15.1", "v26.16.0", "v27.0.0", "v22.23.4", "v24.1.0", "v20.4.0"):
        rc, err = chay(v); assert "CVE-2026-143945" not in err and "can Node >=" not in err, (v, err)
    for v in ("v20.3.9", "v18.0.0", "vabc"):
        rc, err = chay(v); assert rc == 2 and "can Node >= 20.4" in err, (v, err)


def test_bat_khi_chua_co_kuma_thi_cai_o_nen_khong_chan_request(he_thong, monkeypatch):
    """ISO/OTA khong dong goi san Kuma: bat() tra ngay, viec cai chay o luong nen (khong de request treo vai phut)."""
    monkeypatch.setattr(GS, "_kuma_co_san", lambda: False)
    chay = []
    monkeypatch.setattr(GS.threading, "Thread", lambda target, daemon: type("T", (), {"start": lambda self: chay.append(target)})())
    ok, tb = GS.bat()
    assert ok and "nền" in tb and chay == [GS._cai_nen]
    assert GS.doc_tien_do()["dang"] is True
    assert GS.bat()[0] is False                                                        # dang cai: lan bam thu hai bi tu choi, khong cai hai lan
    GS._KHOA_CAI.release()


def test_cai_nen_goi_apt_roi_script_roi_bat_dich_vu(he_thong, monkeypatch):
    nk, _ = he_thong
    monkeypatch.setattr(GS, "_kuma_co_san", lambda: True)                              # sau khi script chay xong: Kuma da co
    monkeypatch.setattr("shutil.which", lambda c: None if c == "node" else "/usr/bin/" + c)
    GS._KHOA_CAI.acquire()
    GS._cai_nen()
    assert any(x.startswith("apt-get install -y") for x in nk) and any(x.startswith("bash " + GS.SCRIPT_CAI) for x in nk)
    assert any(x.startswith("systemctl enable --now") for x in nk) and GS.dang_bat()
    td = GS.doc_tien_do()
    assert td["dang"] is False and td["ok"] is True
    assert not GS._KHOA_CAI.locked()


def test_cai_nen_apt_loi_thi_bao_loi_va_khong_bat(he_thong, monkeypatch):
    nk, _ = he_thong
    monkeypatch.setattr(GS, "_kuma_co_san", lambda: False)
    monkeypatch.setattr("shutil.which", lambda c: None)
    ban = GS._chay
    monkeypatch.setattr(GS, "_chay", lambda c, **kw: type("R", (), {"returncode": 100, "stdout": "", "stderr": "E: khong co mang"})() if c[0] == "apt-get" else ban(c, **kw))
    GS._KHOA_CAI.acquire()
    GS._cai_nen()
    td = GS.doc_tien_do()
    assert td["dang"] is False and td["ok"] is False and "Internet" in td["tb"]
    assert not GS.dang_bat() and not GS._KHOA_CAI.locked()


def test_cai_unit_chep_don_vi_moi_tu_ban_dang_chay(tmp_path, monkeypatch):
    """OTA chi cap nhat don vi da co: don vi Kuma MOI phai duoc chep vao /etc lan bat dau tien."""
    nguon = tmp_path / "sd"
    nguon.mkdir()
    (nguon / (GS.DICH_VU + ".service")).write_text("[Unit]\nDescription=x\n")
    monkeypatch.setattr(GS, "NGUON_UNIT", (str(nguon),))
    monkeypatch.setattr(GS, "FILE_UNIT", str(tmp_path / "etc.service"))
    monkeypatch.setattr(GS, "_chay", lambda c, **kw: type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})())
    assert GS._cai_unit() == (True, "") and (tmp_path / "etc.service").read_text().startswith("[Unit]")
    monkeypatch.setattr(GS, "NGUON_UNIT", ())
    monkeypatch.setattr(GS, "FILE_UNIT", str(tmp_path / "khong.service"))
    assert GS._cai_unit()[0] is False


def test_tien_do_cai_bi_gian_doan_khong_ket_o_dang_cai(he_thong):
    """May/Console khoi dong lai giua luc cai Kuma: tep van ghi dang=true nhung luong nen da chet -> khong duoc an nut Bat mai mai."""
    GS._ghi_tien_do("Đang dựng")
    assert GS.doc_tien_do()["dang"] is True                                            # tien trinh nay van song
    d = json.load(open(GS._file_tien_do()))
    d["vt"] = "da-chet"                                                                # dau van tay khac = tien trinh cu khong con
    open(GS._file_tien_do(), "w").write(json.dumps(d))
    td = GS.doc_tien_do()
    assert td["dang"] is False and td["ok"] is False and "gián đoạn" in td["tb"]
