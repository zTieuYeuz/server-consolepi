"""public-6: 5 diem soat bao mat. Moi diem co test + doi chung.
Khong test nao phu thuoc user chay test (root hay khong): moi ten sudo deu duoc gia bang ND.linux_quan_tri."""
import os
import subprocess
import sys
import time
import types

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import ten_mien as T  # noqa: E402
from consolesystem.core import web_tls as W  # noqa: E402
from test_v2011_rdp_phien import ENV, MK, app, csrf, dn, kho, vh  # noqa: E402,F401
from test_v2015_ten_mien import TEN, _bat_gia, _cert_that, _certbot_gia, mt  # noqa: E402,F401

CAI = "/tai-khoan/cai-mfa"


def _cu(c, truoc):
    with c.session_transaction() as s:
        s["hoat_dong"] = time.time() - truoc


def _pam(monkeypatch, *ten):
    from consolesystem.web import auth
    monkeypatch.setattr(auth, "_xac_thuc_pam", lambda t, mk: (t in ten and mk == MK, ""))


# ------------------------------------------------------------------ 1. /_auth ton trong het han 8 gio
def test_1_auth_het_han_8_gio_con_7_gio_thi_van_vao(app):
    c, _ = dn(app, "nv.nhanroi", [])
    _cu(c, 7 * 3600)
    assert c.get("/_auth", environ_overrides=ENV).status_code == 200            # doi chung
    _cu(c, 9 * 3600)
    assert c.get("/_auth", environ_overrides=ENV).status_code == 401
    assert c.get("/_auth", headers={"X-Original-URI": "/term-local/ws"}, environ_overrides=ENV).status_code == 401


def test_1_auth_chi_doc_khong_lam_moi_moc(app):
    c, _ = dn(app, "nv.nhanroi", [])
    _cu(c, 3600)
    for _ in range(3):
        assert c.get("/_auth", environ_overrides=ENV).status_code == 200
    with c.session_transaction() as s:
        assert time.time() - s["hoat_dong"] > 3500                              # /_auth khong ghi gi
    _cu(c, 9 * 3600)
    c.get("/_auth", environ_overrides=ENV)
    with c.session_transaction() as s:
        assert s.get("user")                                                    # va cung khong xoa phien (chi tra 401)


def test_1_nhip_tu_trang_terminal_giu_phien_con_poll_nen_thi_khong(app):
    c, _ = dn(app, "nv.nhanroi", [])
    _cu(c, 7 * 3600 + 1800)
    c.get("/tai-khoan", headers={"Accept": "*/*"}, environ_overrides=ENV)       # poll nen: khong tinh
    with c.session_transaction() as s:
        assert time.time() - s["hoat_dong"] > 7 * 3600
    assert c.post("/tai-khoan/api/nhip", environ_overrides=ENV).status_code == 204
    with c.session_transaction() as s:
        assert time.time() - s["hoat_dong"] < 60
    assert c.get("/_auth", environ_overrides=ENV).status_code == 200
    _cu(c, 9 * 3600)                                                             # nhip den qua muon khong cuu duoc phien da het han
    assert c.post("/tai-khoan/api/nhip", environ_overrides=ENV).status_code == 302
    assert c.get("/_auth", environ_overrides=ENV).status_code == 401


def test_1_nhip_can_dang_nhap(app):
    assert app.test_client().post("/tai-khoan/api/nhip", environ_overrides=ENV).status_code in (302, 401)


def test_1_trang_terminal_chi_gui_nhip_khi_co_phim_chuot_that():
    from consolesystem.features.terminal.terminal import NHIP_JS
    assert "'keydown'" in NHIP_JS and "'mousedown'" in NHIP_JS and "/tai-khoan/api/nhip" in NHIP_JS
    assert "setInterval" not in NHIP_JS and "setTimeout" not in NHIP_JS         # khong timer: khong co thao tac that thi khong nhip
    assert "contentDocument" in NHIP_JS                                         # phim go trong iframe ttyd cung duoc tinh


def test_1_hai_trang_terminal_nhung_ma_nhip(app, monkeypatch):
    from consolesystem.features.terminal import terminal as TM
    monkeypatch.setattr(TM, "service_active", lambda s: True)
    monkeypatch.setattr(TM, "tmux_session_exists", lambda s: True)
    c, _ = dn(app, "sa.term", [], super_admin=True)
    for u in ("/terminal", "/phien"):
        r = c.get(u, environ_overrides=ENV)
        assert r.status_code == 200 and "/tai-khoan/api/nhip" in r.get_data(as_text=True), u


# ------------------------------------------------------------------ 2. root/sudo loai linux khong co co goc van bat buoc MFA; phien cu bi dan di cai
def _rec(uid):
    return ND.doc()["nguoi_dung"][uid]


def _sudo(monkeypatch, *ten):
    monkeypatch.setattr(ND, "linux_quan_tri", lambda t: t in ten)


def test_2_linux_sudo_khong_co_goc_bat_buoc_mfa_con_nguoi_khac_thi_khong(kho, monkeypatch):
    _sudo(monkeypatch, "sudo.moi")
    ND.khoi_tao_mac_dinh()
    s = _rec(ND.tao_user("sudo.moi", "linux", mfa_bat_buoc=False))
    th = _rec(ND.tao_user("pi.thuong", "linux", mfa_bat_buoc=False))
    lo = _rec(ND.tao_user("sudo.local", "local", MK, mfa_bat_buoc=False))
    assert not s["goc"] and ND.can_cai_mfa(s) and ND.mfa_bat_buoc(s)
    assert not ND.can_cai_mfa(th) and not ND.can_cai_mfa(lo)                   # doi chung: linux thuong / local trung ten sudo khong bi ep
    s["mfa"]["da_cai"] = True
    assert not ND.can_cai_mfa(s)                                                # da cai thi het "can cai"


def test_2_khong_tra_duoc_nhom_thi_ep_mfa_fail_closed(kho, monkeypatch):
    ND.khoi_tao_mac_dinh()
    u = _rec(ND.tao_user("lan.dap", "linux", mfa_bat_buoc=False))
    monkeypatch.setattr(ND, "linux_quan_tri", lambda t: (_ for _ in ()).throw(OSError("ldap")))
    assert ND.can_cai_mfa(u)


def test_2_dang_nhap_linux_sudo_khong_goc_duoc_dan_vao_cai_mfa(app, monkeypatch):
    _sudo(monkeypatch, "sudo.moi")
    _pam(monkeypatch, "sudo.moi", "pi.thuong")
    ND.khoi_tao_mac_dinh()
    ND.tao_user("sudo.moi", "linux", mfa_bat_buoc=False, super_admin=True)
    ND.tao_user("pi.thuong", "linux", mfa_bat_buoc=False, nhom_vai_tro=[vh()])
    c = app.test_client()
    r = c.post("/login", data={"username": "sudo.moi", "password": MK}, environ_overrides=ENV)
    assert r.status_code == 302 and r.headers["Location"].endswith(CAI)
    assert c.get("/", environ_overrides=ENV).headers["Location"].endswith(CAI)
    c2 = app.test_client()                                                      # doi chung
    r = c2.post("/login", data={"username": "pi.thuong", "password": MK}, environ_overrides=ENV)
    assert r.status_code == 302 and not r.headers["Location"].endswith(CAI)
    assert c2.get("/", environ_overrides=ENV).status_code == 200


def _phien_cu(app, ten, goc, loai="linux"):
    """Phien tao TRUOC nang cap: mfa_ok=True du chua cai MFA."""
    ND.khoi_tao_mac_dinh()
    uid = ND.tao_user(ten, loai, None if loai == "linux" else MK, mfa_bat_buoc=False, goc=goc, super_admin=goc)
    c = app.test_client()
    with c.session_transaction() as s:
        s.update(user=ten, uid=uid, ver=ND.doc()["nguoi_dung"][uid]["ver"], mfa_ok=True, hoat_dong=time.time())
    return c


def test_2_phien_co_truoc_nang_cap_cua_goc_chua_cai_mfa_bi_dan_di_cai(app, monkeypatch):
    c = _phien_cu(app, "root", True)
    r = c.get("/", environ_overrides=ENV)
    assert r.status_code == 302 and r.headers["Location"].endswith(CAI)
    assert c.get("/tai-khoan", environ_overrides=ENV).status_code == 200        # trang cai van mo, khong khoa ngoai
    assert c.get("/_auth", environ_overrides=ENV).status_code == 403            # terminal cung bi chan cho toi khi cai
    c = _phien_cu(app, "sudo.cu", False)
    _sudo(monkeypatch, "sudo.cu")
    assert c.get("/", environ_overrides=ENV).headers["Location"].endswith(CAI)


def test_2_doi_chung_phien_cu_cua_nguoi_thuong_va_goc_da_cai_mfa_van_vao(app, monkeypatch):
    _sudo(monkeypatch)
    assert _phien_cu(app, "pi.thuong", False).get("/", environ_overrides=ENV).status_code == 200
    c = _phien_cu(app, "root", True)
    uid, _ = ND.tim_theo_ten("root")
    ND._sua(lambda d: d["nguoi_dung"][uid]["mfa"].update(da_cai=True, bi_mat="x"))       # da co MFA: khong bi dan di cai nua
    assert not ND.can_cai_mfa(ND.doc()["nguoi_dung"][uid])


# ------------------------------------------------------------------ 3. kho nguoi dung loi: root/sudo khong vao thang khong 2 lop
def test_3_kho_ghi_loi_thi_root_bi_tu_choi_khong_co_phien(app, monkeypatch):
    _pam(monkeypatch, "root")

    def hong(*a, **k):
        raise ND.LoiNguoiDung("kho hong")
    monkeypatch.setattr(ND, "khoi_tao_mac_dinh", hong)
    c = app.test_client()
    r = c.post("/login", data={"username": "root", "password": MK}, environ_overrides=ENV)
    t = r.get_data(as_text=True)
    assert r.status_code == 200 and "Kho người dùng đang lỗi" in t and "nguoidung-cuu-ho.py" in t
    with c.session_transaction() as s:
        assert not s.get("user")
    assert c.get("/", environ_overrides=ENV).status_code == 302                 # van chua dang nhap


def test_3_kho_hong_that_tu_choi_va_cuu_ho_tai_may_van_chay(app, monkeypatch, tmp_path):
    _pam(monkeypatch, "root")
    os.makedirs(os.path.dirname(ND.FILE), exist_ok=True)
    open(ND.FILE, "w").write("{{ khong phai json")
    ND._CACHE.update(khoa=None, doc=None)
    c = app.test_client()
    r = c.post("/login", data={"username": "root", "password": MK}, environ_overrides=ENV)
    assert r.status_code == 200 and "Kho người dùng đang lỗi" in r.get_data(as_text=True)
    with c.session_transaction() as s:
        assert not s.get("user")
    root = tmp_path / "g"                                                       # cuu ho: dat lai ve mac dinh tai may
    (root / "data").mkdir(parents=True)
    (root / "data" / "nguoi-dung.json").write_text("{{ hong")
    (root / ".bo-cuc-moi").write_text("")
    r = subprocess.run([sys.executable, os.path.join(GOC, "src", "scripts", "nguoidung-cuu-ho.py"), "--thu-muc", str(root), "--ve-mac-dinh"],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and not (root / "data" / "nguoi-dung.json").exists()
    os.remove(ND.FILE)                                                          # kho het hong -> dang nhap lai binh thuong, dan cai MFA
    ND._CACHE.update(khoa=None, doc=None)
    r = c.post("/login", data={"username": "root", "password": MK}, environ_overrides=ENV)
    assert r.status_code == 302 and r.headers["Location"].endswith(CAI)


def test_3_doi_chung_kho_tot_root_van_vao_duoc_va_nguoi_la_van_bi_tu_choi(app, monkeypatch):
    _pam(monkeypatch, "root", "nguoi.la")
    c = app.test_client()
    r = c.post("/login", data={"username": "root", "password": MK}, environ_overrides=ENV)
    assert r.status_code == 302 and r.headers["Location"].endswith(CAI)
    r = app.test_client().post("/login", data={"username": "nguoi.la", "password": MK}, environ_overrides=ENV)
    assert r.status_code == 200 and "chưa được cấp quyền" in r.get_data(as_text=True)


# ------------------------------------------------------------------ 4. ten mien khong tat ngam
def _bat_san(mt, monkeypatch, rc=0):
    _certbot_gia(mt.tmp, monkeypatch, rc=0)
    goi = _bat_gia(monkeypatch, mt)
    _cert_that(mt.live)
    ok, tb = T.lay_chung_chi(TEN)
    assert ok, tb
    _certbot_gia(mt.tmp, monkeypatch, rc=rc)
    return goi


def _chup(mt):
    return {f: (mt.snip / f).read_text() for f in ("ten-mien.conf", "ten-mien.map")}, sorted(os.listdir(mt.snip / "certs"))


def test_4a_lay_lai_chung_chi_certbot_loi_thi_giu_nguyen_cau_hinh_dang_chay(mt, monkeypatch):
    _bat_san(mt, monkeypatch, rc=1)
    truoc = _chup(mt)
    ok, tb = T.lay_chung_chi(TEN)
    assert not ok and "Let's Encrypt" in tb
    assert _chup(mt) == truoc                                                   # conf, map, ban sao chung chi: khong doi
    tt = T.doc_trang_thai()
    assert tt["bat"] is True and tt["ten"] == TEN and tt["loi"]
    i = T.thong_tin()
    assert i["bat"] and not i["hong"] and i["het_han"]


@pytest.mark.parametrize("kieu", ["khoa_lech", "sai_ten"])
def test_4a_chung_chi_moi_hong_cung_giu_nguyen(mt, monkeypatch, kieu):
    _bat_san(mt, monkeypatch)
    truoc = _chup(mt)
    _cert_that(mt.live, khoa_khac=kieu == "khoa_lech", ten_san="khac.example.org" if kieu == "sai_ten" else None)
    ok, tb = T.lay_chung_chi(TEN)
    assert not ok and _chup(mt) == truoc and T.doc_trang_thai()["bat"] is True


def test_4a_doi_chung_lan_dau_loi_van_hoan_tac_het_va_lay_lai_thanh_cong_van_chay(mt, monkeypatch):
    _certbot_gia(mt.tmp, monkeypatch, rc=1)
    _bat_gia(monkeypatch, mt)
    ok, _tb = T.lay_chung_chi(TEN)
    assert not ok and os.listdir(mt.snip) == [] and T.doc_trang_thai()["bat"] is False   # chua tung chay: hoan tac nhu cu
    _certbot_gia(mt.tmp, monkeypatch, rc=0)
    _cert_that(mt.live)
    assert T.lay_chung_chi(TEN)[0]
    assert T.lay_chung_chi(TEN)[0] and T.doc_trang_thai()["bat"] is True and T.doc_trang_thai()["loi"] is None   # lay lai khi dang chay tot: van ok


def test_4a_dang_bat_ten_nay_khong_doi_sang_ten_khac_ngam(mt, monkeypatch):
    _bat_san(mt, monkeypatch)
    truoc = _chup(mt)
    ok, tb = T.lay_chung_chi("khac.example.org")
    assert not ok and "Tắt" in tb and _chup(mt) == truoc and T.doc_trang_thai()["ten"] == TEN


def _nginx_go(mt):
    for f in ("ten-mien.conf", "ten-mien.map"):                                 # dung nhu systemd/nginx.service: mv f f.hong
        os.replace(mt.snip / f, mt.snip / (f + ".hong"))


def test_4b_nginx_go_file_thi_thong_tin_bao_hong_chu_khong_bat(mt, monkeypatch):
    _bat_san(mt, monkeypatch)
    assert T.thong_tin()["bat"] and not T.thong_tin()["hong"]                   # doi chung: con file thi "bat"
    _nginx_go(mt)
    i = T.thong_tin()
    assert i["hong"] and not i["bat"] and "ĐANG TẮT" in i["loi"] and i["het_han"] is None


def test_4b_trang_bao_hong_khong_ghi_dang_bat_va_co_nut_lay_lai(app, kho, mt, monkeypatch):
    _bat_san(mt, monkeypatch)
    monkeypatch.setattr(T.shutil, "which", lambda x: "/usr/bin/" + x)
    monkeypatch.setattr(T.subprocess, "run", lambda *a, **k: types.SimpleNamespace(returncode=0))
    sa, _ = dn(app, "super.ad", [], super_admin=True)
    t = sa.get("/truy-cap-ngoai", environ_overrides=ENV).get_data(as_text=True)
    assert "Đang bật" in t and "Lấy lại chứng chỉ" not in t                      # doi chung: dang chay tot
    _nginx_go(mt)
    t = sa.get("/truy-cap-ngoai", environ_overrides=ENV).get_data(as_text=True)
    assert "Đang bật" not in t and "ĐANG TẮT" in t and "Lấy lại chứng chỉ" in t and "lay-chung-chi" in t and "Tắt và gỡ" in t


def test_4b_bam_lay_lai_sau_khi_nginx_go_thi_bat_lai_duoc(mt, monkeypatch):
    _bat_san(mt, monkeypatch)
    _nginx_go(mt)
    os.remove(mt.snip / "ten-mien.conf.hong")
    os.remove(mt.snip / "ten-mien.map.hong")
    _certbot_gia(mt.tmp, monkeypatch, rc=0)
    ok, tb = T.lay_chung_chi(TEN)
    assert ok, tb
    assert T.thong_tin()["bat"] and not T.thong_tin()["hong"] and (mt.snip / "ten-mien.map").exists()


# ------------------------------------------------------------------ 5. khong them IP tun diem-diem vao CA noi bo; trang huong dan noi dung
def test_5_ip_tun_diem_diem_khong_vao_ca_noi_bo_con_wg_tailscale_thi_co(mt, monkeypatch):
    ip_a = """1: lo    inet 127.0.0.1/8 scope host lo
2: ens34    inet 192.168.110.31/24 brd 192.168.110.255 scope global ens34
5: tailscale0    inet 100.101.102.103/32 scope global tailscale0
6: wg0    inet 10.8.0.1/24 scope global wg0
7: tun0    inet 10.9.0.6 peer 10.9.0.5/32 scope global tun0
"""
    monkeypatch.undo()
    monkeypatch.setattr(W.subprocess, "run", lambda *a, **k: types.SimpleNamespace(stdout=ip_a, returncode=0))
    ips = W._ips_may()
    assert {"100.101.102.103", "10.8.0.1", "192.168.110.31"} <= ips
    assert "10.9.0.6" not in ips and "10.9.0.5" not in ips


def test_5_trang_huong_dan_noi_dung_dung_ve_tun_va_nhat_ky_cong_khai(app, kho, mt, monkeypatch):
    monkeypatch.setattr(T.shutil, "which", lambda x: "/usr/bin/" + x)
    monkeypatch.setattr(T.subprocess, "run", lambda *a, **k: types.SimpleNamespace(returncode=0))
    sa, _ = dn(app, "super.ad", [], super_admin=True)
    t = sa.get("/truy-cap-ngoai", environ_overrides=ENV).get_data(as_text=True)
    assert "peer B/32" in t and "không</b> được bao trùm" in t
    assert "tun*/wg*</code> cũng được" not in t                                  # cau sai cu da bo
    assert "Certificate Transparency" in t and "nhật ký chứng chỉ công khai" in t
