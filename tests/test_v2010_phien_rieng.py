"""2.0.10 GD6: phien ket noi + danh sach thiet bi + mat khau RIENG TUNG NGUOI DUNG; cau 8 (buoc kich ban theo tab); an tab UEM theo quyen."""
import json
import os
import runpy
import stat
import subprocess
import sys
import tempfile
import threading

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))

from consolesystem.core import chongdoan as CD  # noqa: E402
from consolesystem.core import kho_phien as KP  # noqa: E402
from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import phan_quyen as PQ  # noqa: E402
from consolesystem.core import phien_co_chu as PV  # noqa: E402

ENV = {"REMOTE_ADDR": "192.168.1.50"}
MK = "mat-khau-thu-nghiem"


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("CONSOLE_PI_LOG", tempfile.mkdtemp(prefix="cs-test-log-"))
    cu = os.getcwd()
    os.chdir(os.path.join(GOC, "src"))
    goc = threading.Thread.start
    threading.Thread.start = lambda self: None
    try:
        return runpy.run_path(os.path.join(GOC, "src", "app.py"), run_name="dev")["app"]
    finally:
        threading.Thread.start = goc
        os.chdir(cu)


@pytest.fixture(autouse=True)
def kho(tmp_path, monkeypatch):
    monkeypatch.setattr(ND, "FILE", str(tmp_path / "data" / "nguoi-dung.json"))
    monkeypatch.setattr(ND, "FILE_KHOA", str(tmp_path / "secrets" / "nguoi-dung.key"))
    ND._CACHE.update(khoa=None, doc=None)
    CD.xoa_het()
    from consolesystem.features.terminal import phien as PH
    from consolesystem.web import auth
    monkeypatch.setattr(KP, "THU_MUC", str(tmp_path / "data" / "phien"))
    monkeypatch.setattr(PV, "_file", lambda: str(tmp_path / "data" / "phien-dang-mo.json"))
    monkeypatch.setattr(PV, "tmux_song", lambda ten: True)
    monkeypatch.setattr(PV, "tmux_giet", lambda ten: dong.append(ten))
    monkeypatch.setattr(auth, "_linux_quan_tri", lambda ten: ten == "root")
    dong.clear()
    yield
    CD.xoa_het()


dong = []


def vh():
    return ND.khoi_tao_mac_dinh()["vanhanh"]


def cx():
    return ND.khoi_tao_mac_dinh()["chixem"]


def dn(app, ten, nhom, super_admin=False):
    uid = ND.tao_user(ten, "local", MK, mfa_bat_buoc=False, nhom_vai_tro=nhom, super_admin=super_admin)
    c = app.test_client()
    r = c.post("/login", data={"username": ten, "password": MK}, environ_overrides=ENV)
    assert r.status_code == 302
    return c, uid


def csrf(c):
    c.get("/tai-khoan", environ_overrides=ENV)
    with c.session_transaction() as s:
        return s["csrf"]


def pj(c, url, body=None):
    return c.post(url, json=body or {}, headers={"X-CSRF-Token": csrf(c)}, environ_overrides=ENV)


def luu_tb(c, ten="SW1", host="10.0.0.5", **kw):
    j = {"loai": "ssh", "ten": ten, "host": host, "port": 22, "user": "admin", "mat_khau": "bi-mat-123", "luu_mat_khau": True}
    j.update(kw)
    r = pj(c, "/phien/api/luu", j)
    assert r.get_json()["ok"], r.get_json()
    return r.get_json()["ma"]


def auth_uri(c, uri):
    return c.get("/_auth", headers={"X-Original-URI": uri}, environ_overrides=ENV).status_code


# ---------------------------------------------------------------------------------- danh sach thiet bi rieng
def test_danh_sach_thiet_bi_rieng_tung_nguoi_ke_ca_super_admin(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    b, ub = dn(app, "anh.b", [vh()])
    s, _ = dn(app, "sa.root", [], super_admin=True)
    luu_tb(a, "TB-cua-A")
    ten = lambda c: [p["ten"] for p in c.get("/phien/api/ds", environ_overrides=ENV).get_json()["phien"]]  # noqa: E731
    assert "TB-cua-A" in ten(a)
    assert "TB-cua-A" not in ten(b) and "TB-cua-A" not in ten(s)
    assert os.path.exists(tmp_path / "data" / "phien" / (ua + ".json")) and not os.path.exists(tmp_path / "data" / "phien" / (ub + ".json"))
    assert stat.S_IMODE(os.stat(tmp_path / "data" / "phien" / (ua + ".json")).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(tmp_path / "data" / "phien").st_mode) == 0o700


def test_mat_khau_ma_hoa_va_khong_tra_ve_qua_api(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    ma = luu_tb(a)
    raw = open(tmp_path / "data" / "phien" / (ua + ".json"), encoding="utf-8").read()
    assert "bi-mat-123" not in raw and '"mk"' in raw and "mat_khau" not in raw
    for u in ("/phien/api/ds",):
        t = a.get(u, environ_overrides=ENV).get_data(as_text=True)
        assert "bi-mat-123" not in t and '"mk"' not in t
    from consolesystem.core import mat_khau_thiet_bi as MKTB
    goi = json.loads(raw)["phien"][0]["mk"]
    assert MKTB.giai_ma(ua, ma, goi) == "bi-mat-123"
    assert MKTB.giai_ma("khac-chu", ma, goi) is None or MKTB.giai_ma("khac-chu", ma, goi) == ""      # gan voi chu: chep sang nguoi khac khong giai duoc


def test_doi_host_xoa_mat_khau_da_luu(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    ma = luu_tb(a)
    pj(a, "/phien/api/luu", {"ma": ma, "loai": "ssh", "ten": "SW1", "host": "10.9.9.9", "port": 22, "user": "admin"})
    assert "mk" not in json.load(open(tmp_path / "data" / "phien" / (ua + ".json")))["phien"][0]


# ---------------------------------------------------------------------------------- ve phien
def test_ve_phien_chi_thuoc_chu(app):
    a, ua = dn(app, "anh.a", [vh()])
    b, ub = dn(app, "anh.b", [vh()])
    ma = luu_tb(a)
    ra = pj(a, "/phien/api/%s/mo" % ma).get_json()
    assert ra["ok"] and ra["arg"].startswith("v") and ra["tmux"].startswith("p-" + ua[:8])
    assert pj(a, "/phien/api/%s/mo" % ma).get_json()["arg"] == ra["arg"]                    # mo lai = cung phien
    assert auth_uri(a, "/term-phien/ws?arg=" + ra["arg"]) == 200
    assert auth_uri(b, "/term-phien/ws?arg=" + ra["arg"]) == 403                              # nguoi khac dung ve cua A
    assert auth_uri(a, "/term-phien/ws?arg=v0123456789abcdef") == 403                        # ve khong ton tai
    assert auth_uri(a, "/term-phien/ws?arg=bat-ky-ma-la") == 403
    assert pj(b, "/phien/api/%s/mo" % ma).status_code == 404                                  # B khong co thiet bi nay
    assert pj(b, "/phien/api/dang-mo/%s/dong" % ra["arg"]).status_code == 404                # B khong dong duoc phien cua A
    assert dong == []
    ds_b = b.get("/phien/api/dang-mo", environ_overrides=ENV).get_json()["phien"]
    assert ds_b == []
    assert pj(a, "/phien/api/dang-mo/%s/dong" % ra["arg"]).status_code == 200 and dong == [ra["tmux"]]


def test_super_admin_xem_chi_doc_ve_xem_ngan_han(app):
    a, ua = dn(app, "anh.a", [vh()])
    s, us = dn(app, "sa.root", [], super_admin=True)
    b, _ = dn(app, "anh.b", [vh()])
    ve = pj(a, "/phien/api/%s/mo" % luu_tb(a)).get_json()["arg"]
    assert pj(b, "/phien/api/dang-mo/%s/xem" % ve).status_code == 403
    assert len(s.get("/phien/api/dang-mo", environ_overrides=ENV).get_json()["phien"]) == 1
    rx = pj(s, "/phien/api/dang-mo/%s/xem" % ve).get_json()
    assert rx["ok"] and rx["arg"] != ve
    assert auth_uri(s, "/term-phien/ws?arg=" + rx["arg"]) == 200
    assert auth_uri(b, "/term-phien/ws?arg=" + rx["arg"]) == 403
    assert auth_uri(s, "/term-phien/ws?arg=" + ve) == 403                                    # Super Admin cung khong cam ve rw cua nguoi khac
    assert PV.tra_ve(rx["arg"], gio=10 ** 12) is None                                       # het han


def test_gioi_han_phien_moi_nguoi_va_tong(app, monkeypatch):
    a, ua = dn(app, "anh.a", [vh()])
    mas = [luu_tb(a, "TB%d" % i, "10.0.0.%d" % i) for i in range(PV.TOI_DA_MOI_NGUOI + 1)]
    for m in mas[:PV.TOI_DA_MOI_NGUOI]:
        assert pj(a, "/phien/api/%s/mo" % m).status_code == 200
    r = pj(a, "/phien/api/%s/mo" % mas[-1])
    assert r.status_code == 429 and "tối đa" in r.get_json()["loi"]
    monkeypatch.setattr(PV, "TOI_DA_TONG", 1)
    b, _ = dn(app, "anh.b", [vh()])
    assert pj(b, "/phien/api/%s/mo" % luu_tb(b)).status_code == 429


def test_phien_ranh_bi_don(app):
    ve, tmux = PV.tao_ve("abc123", "sw1", "SW", gio=1000, dang_chay=lambda t: True)
    assert PV.danh_sach("abc123", gio=1000 + 60, dang_chay=lambda t: True)
    assert PV.danh_sach("abc123", gio=1000 + PV.HAN_RANH + 5, dang_chay=lambda t: True) == [] and dong == [tmux]


def test_chan_va_xoa_user_dong_phien_va_xoa_danh_sach(app, tmp_path):
    s, _ = dn(app, "sa.root", [], super_admin=True)
    a, ua = dn(app, "anh.a", [vh()])
    pj(a, "/phien/api/%s/mo" % luu_tb(a))
    PV_ds = PV.danh_sach(ua)
    assert len(PV_ds) == 1
    from consolesystem.features.rbac import quanly
    assert quanly.PV.dong_tat_ca_cua(ua) == 1 and PV.danh_sach(ua) == []


# ---------------------------------------------------------------------------------- local / serial
def test_local_chi_super_admin_serial_theo_tick(app):
    a, _ = dn(app, "anh.a", [vh()])
    s, _ = dn(app, "sa.root", [], super_admin=True)
    assert pj(a, "/phien/api/local/mo").status_code == 403 and pj(s, "/phien/api/local/mo").status_code == 200
    assert pj(a, "/phien/api/serial-ttyUSB0/mo").status_code == 403
    assert pj(s, "/phien/api/serial-ttyUSB0/mo").status_code == 200
    assert pj(s, "/phien/api/serial/ttyUSB0/nha").status_code == 200       # 2.0.14: cong da co chu thi nguoi sau bi chan -> nha truoc khi nguoi khac mo
    rid = ND.tao_nhom_vai_tro("Co serial", quyen={"thiet-bi-mang": "toan"}, tuy_chon={"thiet-bi-mang.serial": True})
    c, _ = dn(app, "anh.c", [rid])
    assert pj(c, "/phien/api/serial-ttyUSB0/mo").status_code == 200
    assert auth_uri(a, "/term-phien/ws?arg=local") == 403 and auth_uri(a, "/term-phien/ws?arg=serial-ttyUSB0") == 403
    assert auth_uri(s, "/term-phien/ws?arg=local") == 200


# ---------------------------------------------------------------------------------- leo thang quyen
def test_van_hanh_khong_dung_duoc_lenh_root_va_xem_mat_khau(app):
    a, _ = dn(app, "anh.a", [vh()])
    s, _ = dn(app, "sa.root", [], super_admin=True)
    assert pj(a, "/commands/send", {"cmd": "id"}).status_code == 403
    assert a.get("/settings/api/xem-mat-khau-terminal", environ_overrides=ENV).status_code == 403
    assert PQ.chuc_nang_cua("/commands/send") == PQ.SUPER


# ---------------------------------------------------------------------------------- script phien
def test_script_phien_cu_phap_va_ve_tra(tmp_path, monkeypatch):
    sc = os.path.join(GOC, "src", "scripts")
    assert subprocess.run(["bash", "-n", os.path.join(sc, "phien-mo.sh")]).returncode == 0
    ve, tmux = PV.tao_ve("abc123", "sw1", "SW", gio=None, dang_chay=lambda t: True)
    env = dict(os.environ, CONSOLE_PI_DATA=str(tmp_path / "root"))
    f = tmp_path / "root" / "phien-dang-mo.json"
    f.parent.mkdir(parents=True)
    f.write_text(open(PV._file()).read())
    r = subprocess.run([sys.executable, os.path.join(sc, "phien-ve-tra.py"), ve], capture_output=True, text=True, env=env)
    assert r.returncode == 0 and r.stdout.split()[:2] == ["rw", tmux]
    assert subprocess.run([sys.executable, os.path.join(sc, "phien-ve-tra.py"), "v0000000000000000"], capture_output=True, env=env).returncode != 0
    assert subprocess.run([sys.executable, os.path.join(sc, "phien-ve-tra.py"), "../etc"], capture_output=True, env=env).returncode != 0


# ---------------------------------------------------------------------------------- cau 8 + an tab
def test_buoc_kich_ban_theo_tab_toan_quyen():
    def nc(**q):
        return PQ.NguCanh(False, q)
    b = [{"loai": "winget", "ref": "a.b"}, {"loai": "phanmem", "ref": "x"}, {"loai": "script", "ref": "s"}]
    assert PQ.buoc_khong_du_quyen(PQ.NguCanh(True), b) == []
    assert PQ.buoc_khong_du_quyen(nc(**{"ag-winget": "toan", "ag-kho": "toan"}), b) == []
    assert [x["loai"] for x in PQ.buoc_khong_du_quyen(nc(**{"ag-winget": "toan", "ag-kho": "xem"}), b)] == ["phanmem"]
    assert [x["loai"] for x in PQ.buoc_khong_du_quyen(nc(), b)] == ["winget", "phanmem"]


def test_luu_kich_ban_tu_choi_buoc_thieu_quyen_va_an_tab(app):
    rid = ND.tao_nhom_vai_tro("Kich ban", quyen={"ag-kichban": "toan", "ag-winget": "xem"})
    a, _ = dn(app, "anh.a", [rid])
    r = a.post("/uem/trien-khai/kich-ban/luu", data={"csrf": csrf(a), "ten": "KB1", "buoc_json": json.dumps([{"loai": "winget", "ref": "Google.Chrome"}])},
               headers={"X-CSRF-Token": csrf(a)}, environ_overrides=ENV)
    assert r.status_code == 302
    with a.session_transaction() as s:
        assert "Toàn quyền" in s["uem_tb"][0]
    t = a.get("/uem/trien-khai/kich-ban", environ_overrides=ENV).get_data(as_text=True)
    assert 'href="/uem/trien-khai/kich-ban"' in t and 'href="/uem/trien-khai/kho"' not in t and 'href="/uem/trien-khai/dot"' not in t


# ---------------------------------------------------------------------------------- rà soát bảo mật C-1, C-2, T-1, L-6
def _nc_vh_serial():
    return PQ.NguCanh(False, ND.quyen_mau("vanhanh"), {"thiet-bi-mang.serial": True})


@pytest.mark.parametrize("q", [
    "arg=local&arg=serial-ttyUSB0", "arg=serial-ttyUSB0&arg=local", "arg=local&arg=local", "arg=local&arg=", "arg=&arg=local", "arg=serial-ttyUSB0&arg=serial-ttyUSB0",
    "arg=serial-ttyUSB0&arg=la", "arg=v0123456789abcdef&arg=v0123456789abcdef", "arg=local%26x&arg=serial-ttyUSB0", "arg=%6Cocal&arg=serial-ttyUSB0"])
def test_c1_nhieu_arg_khong_vao_duoc_shell_root(q):
    nc = _nc_vh_serial()
    assert PQ.quyet_dinh_uri(nc, "/term-phien/?" + q)[0] is False
    assert PQ.quyet_dinh_uri(PQ.NguCanh(True), "/term-phien/?arg=local")[0] is True
    assert PQ.quyet_dinh_uri(nc, "/term-phien/?arg=serial-ttyUSB0")[0] is True            # mot arg hop le van duoc


def test_c1_cong_flask_auth_chan_nhieu_arg(app):
    a, _ = dn(app, "anh.a", [vh()])
    ma = luu_tb(a)
    ve = pj(a, "/phien/api/%s/mo" % ma).get_json()["arg"]
    assert auth_uri(a, "/term-phien/ws?arg=%s" % ve) == 200
    assert auth_uri(a, "/term-phien/ws?arg=%s&arg=%s" % (ve, ve)) == 403
    assert auth_uri(a, "/term-phien/ws?arg=local&arg=%s" % ve) == 403
    assert auth_uri(a, "/term-phien/ws?arg=%s&arg=" % ve) == 403


SIEU_HA_TANG = [
    "/remote/bat", "/remote/tat", "/remote/ts/bat", "/remote/ts/tat", "/remote/cai", "/remote/token", "/remote/ts/cai", "/remote/ts/authkey", "/remote/ts/quen", "/remote/xoa-token",
    "/rustdesk/api/cai", "/rustdesk/api/cai-dat", "/rustdesk/api/hanh-dong", "/remote-desktop/cai", "/deployos/pxe/bat", "/deployos/pxe/tat", "/deployos/pxe/cong",
    "/nettools/tftp/bat", "/nettools/tftp/tat", "/direct/bat", "/direct/tat", "/force-ap", "/release-ap", "/rename", "/wifi/api/xem-mat-khau-ap",
    "/settings/api/xem-mat-khau-terminal", "/settings/kiosk/bat", "/settings/kiosk/tat", "/commands/send"]


@pytest.mark.parametrize("cach", ["vanhanh", "cuc-bo"])
def test_c2_ha_tang_chi_super_admin(cach):
    nc = PQ.NguCanh(False, ND.quyen_mau("vanhanh")) if cach == "vanhanh" else None
    for p in SIEU_HA_TANG:
        if nc is None:
            nc = PQ.ngu_canh_cuc_bo({"cuc_bo": {}, "nhom_vai_tro": {}})
        assert PQ.quyet_dinh(nc, "POST", p) == (False, "can-super-admin"), p
        assert PQ.quyet_dinh(PQ.NguCanh(True), "POST", p)[0] is True


def test_t1_agent_may_theo_uem_quan_tri():
    vh_ = PQ.NguCanh(False, {"may-tram": "toan"})
    for p in ("ma", "chungchi", "cai", "go"):
        assert PQ.quyet_dinh(vh_, "POST", "/uem/may/m1/agent/" + p) == (False, "thieu-quyen:uem-quan-tri")
    assert PQ.quyet_dinh(PQ.NguCanh(False, {"may-tram": "toan", "uem-quan-tri": "toan"}), "POST", "/uem/may/m1/agent/ma")[0] is True


def test_l6_nhat_ky_tu_choi_khong_chua_xuong_dong():
    PQ._GHI_NHAN["gan_nhat"].clear()
    PQ.ghi_tu_choi("x", "GET", "/a\nb\x00c", "ly")
    assert "\n" not in PQ.su_kien_gan_day()[-1]["path"] and "\x00" not in PQ.su_kien_gan_day()[-1]["path"]


def test_c2_lech_quyen_khong_chua_route_ha_tang():
    d = json.load(open(os.path.join(GOC, "tests", "hop-dong", "lech-quyen-2010.json"), encoding="utf-8"))
    ds = {x["route"] for x in d["lech"]} if "lech" in d else set()
    assert ds, "cau truc tep lech-quyen doi"
    assert not [r for r in ds if r.startswith("POST ") and r.split(" ", 1)[1] in SIEU_HA_TANG]


# ---------------------------------------------------------------------------------- rà soát bảo mật M-1, L-10, banner T-2
def _nap_phien_chay(monkeypatch):
    import importlib.util
    sp = importlib.util.spec_from_file_location("phien_chay_t", os.path.join(GOC, "src", "scripts", "phien-chay.py"))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def test_m1_ssh_phien_chay_ha_quyen_va_co_an_toan(monkeypatch):
    m = _nap_phien_chay(monkeypatch)
    argv = m.lenh_cua({"loai": "ssh", "host": "10.0.0.5", "user": "admin", "port": 2222}, "abc123def456")
    for co in ("-F", "/dev/null", "-e", "none", "PermitLocalCommand=no", "ClearAllForwardings=yes", "ForwardAgent=no", "PubkeyAuthentication=no"):
        assert co in argv, co
    assert argv[argv.index("-p") + 1] == "2222" and argv[-2:] == ["--", "admin@10.0.0.5"]
    assert any(a.startswith("UserKnownHostsFile=") and "abc123def456" in a for a in argv)         # known_hosts rieng tung chu, khong dung cua root
    assert m.lenh_cua({"loai": "ssh", "host": "10.0.0.5", "user": ""}, "x") is None                # khong tu thanh root@thiet-bi
    assert m.lenh_cua({"loai": "ssh", "host": "-oProxyCommand=x", "user": "a"}, "x") is None         # chong chen tuy chon
    assert m.lenh_cua({"loai": "ssh", "host": "h", "user": "-oProxyCommand=x"}, "x") is None
    import pwd
    monkeypatch.setattr(pwd, "getpwnam", lambda n: (_ for _ in ()).throw(KeyError(n)))
    assert m.tien_to_ha_quyen() is None                                                              # thieu console-ssh: fail closed
    monkeypatch.setattr(pwd, "getpwnam", lambda n: object())
    assert m.tien_to_ha_quyen()[:3] == ["setpriv", "--reuid=console-ssh", "--regid=console-ssh"]


def test_l10_dat_lai_mfa_va_dat_mat_khau_dong_phien_terminal(app):
    s, _ = dn(app, "sa.root", [], super_admin=True)
    a, ua = dn(app, "anh.a", [vh()])
    ve = pj(a, "/phien/api/%s/mo" % luu_tb(a)).get_json()["arg"]
    assert PV.tra_ve(ve)
    h = {"X-CSRF-Token": csrf(s)}
    r = s.post("/quan-ly-nguoi-dung/api/users/%s/mat-khau" % ua, json={"mat_khau_cua_toi": MK, "mat_khau": "mat-khau-moi-4567"}, headers=h, environ_overrides=ENV)
    assert r.status_code == 200, r.get_data(as_text=True)
    assert PV.tra_ve(ve) is None and dong                                                            # ve bi huy, tmux bi giet


def test_t2_banner_ip_khi_chot_mfa(app):
    from consolesystem.core import totp as T
    uid = ND.tao_user("bn.a", "local", MK, mfa_bat_buoc=True)
    ND.bat_dau_cai_mfa(uid, ND.cap_ma_ghi_danh(uid)[0], "9.9.9.9")
    bm = ND._giai_ma(uid, ND.doc()["nguoi_dung"][uid]["mfa"]["cho"])
    assert ND.xac_nhan_cai_mfa(uid, T.ma_tai_buoc(bm, T.buoc_hien_tai()), "9.9.9.9")
    assert ND.doc()["nguoi_dung"][uid]["mfa"]["cai_ip"] == "9.9.9.9"


# ---------------------------------------------------------------------------------- rà soát bảo mật N-1: chan dich loopback/chinh Pi, telnet ha quyen
def test_n1_chon_dich_chan_loopback_chinh_pi_va_dia_chi_dac_biet(monkeypatch):
    import socket
    m = _nap_phien_chay(monkeypatch)
    import ipaddress
    pi = {ipaddress.ip_address("192.168.1.10")}

    def gia(ds):
        monkeypatch.setattr(socket, "getaddrinfo", lambda h, *a, **k: [(2, 1, 6, "", (d, 0)) for d in ds])
    for xau in (["127.0.0.1"], ["::1"], ["0.0.0.0"], ["192.168.1.10"], ["169.254.169.254"], ["224.0.0.1"], ["::ffff:127.0.0.1"], ["10.0.0.5", "127.0.0.1"]):    # ke ca khi DNS tra nhieu dia chi
        gia(xau)
        ip, ly = m.chon_dich("ten.cua.ke.tan.cong", pi)
        assert ip is None and ly, xau
    gia(["10.0.0.5"])
    assert m.chon_dich("sw1.lan", pi) == ("10.0.0.5", None)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: (_ for _ in ()).throw(socket.gaierror("x")))
    assert m.chon_dich("khong.co", pi)[0] is None


def test_n1_ssh_ket_noi_toi_dung_ip_da_kiem(monkeypatch):
    m = _nap_phien_chay(monkeypatch)
    a = m.lenh_cua({"loai": "ssh", "host": "sw1.lan", "user": "admin"}, "c1", ip="10.0.0.5")
    assert a[-1] == "admin@10.0.0.5" and "HostKeyAlias=sw1.lan" in a


def test_n1_telnet_chay_tien_trinh_con_ha_quyen_khong_goi_truc_tiep(monkeypatch):
    m = _nap_phien_chay(monkeypatch)
    goi = []
    monkeypatch.setattr(m.subprocess, "call", lambda argv, **k: goi.append(argv) or 0)
    monkeypatch.setattr(m, "chon_dich", lambda h, c=None: ("10.0.0.5", None))
    monkeypatch.setattr(m, "tien_to_ha_quyen", lambda: ["setpriv", "--reuid=console-ssh"])
    monkeypatch.setattr(m, "telnet", lambda *a: (_ for _ in ()).throw(AssertionError("khong duoc telnet bang root")))
    m.mot_lan({"loai": "telnet", "host": "sw1.lan", "port": 23, "ten": "x"})
    assert goi and goi[0][0] == "setpriv" and "--telnet-con" in goi[0] and "10.0.0.5" in goi[0]
    goi.clear()
    monkeypatch.setattr(m, "tien_to_ha_quyen", lambda: None)
    m.mot_lan({"loai": "telnet", "host": "sw1.lan", "port": 23, "ten": "x"})
    assert goi == []                                                                                  # thieu console-ssh: khong mo
    monkeypatch.setattr(m, "chon_dich", lambda h, c=None: (None, "chan"))
    monkeypatch.setattr(m, "tien_to_ha_quyen", lambda: ["setpriv"])
    m.mot_lan({"loai": "telnet", "host": "127.0.0.1", "port": 5000, "ten": "x"})
    m.mot_lan({"loai": "ssh", "host": "127.0.0.1", "user": "a", "port": 5000, "ten": "x"})
    assert goi == []
