"""2.0.10 GD2: bang quyen core/phan_quyen.py (CHUA bat). Tuong duong 2.0.9 cho hai nhom tao san; moi route url_map da khai; ca tham so; serial; /_auth; fail-closed."""
import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
import threading

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))

from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import phan_quyen as PQ  # noqa: E402

SA = PQ.NguCanh(True)
VH = PQ.NguCanh(False, ND.quyen_mau("vanhanh"))
CX = PQ.NguCanh(False, ND.quyen_mau("chixem"))
NONE = PQ.NguCanh()


def Q(nc, method, path, **ts):
    return PQ.quyet_dinh(nc, method, path, (lambda k: ts.get(k, "")))[0]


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


# ------------------------------------------------------------------------------------------------ tuong duong 2.0.9
def test_hop_dong_lech_quyen_sinh_lai_giong_va_moi_cho_lech_deu_giai_thich_duoc(tmp_path):
    ra = tmp_path / "lech.json"
    r = subprocess.run([sys.executable, os.path.join(GOC, "tools", "so-sanh-quyet-dinh-2010.py"), str(ra)], cwd=GOC, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-400:]
    assert ra.read_bytes() == open(os.path.join(GOC, "tests", "hop-dong", "lech-quyen-2010.json"), "rb").read(), \
        "quyet dinh doi: chay `python3 tools/so-sanh-quyet-dinh-2010.py tests/hop-dong/lech-quyen-2010.json` roi de nguoi doc duyet"
    d = json.loads(ra.read_text(encoding="utf-8"))
    assert d["route_chua_khai"] == []                                                  # moi route url_map da khai
    assert d["so_phep_so_sanh"] > 1200
    kg = [x for x in d["lech"] if x["loai"] == "KHONG-GIAI-THICH-DUOC"]
    assert kg == [], kg[:5]
    for x in d["lech"]:
        assert x["vai"] != "quan_tri"                                                  # Super Admin khong mat quyen nao so voi Quan tri 2.0.9
        if x["vai"] == "van_hanh":
            assert x["moi_2_0_10"] is True and x["cu_2_0_9"] is False                  # Van hanh cu chi DUOC THEM (xoa + GET nhay cam: anh duyet cau 1), khong mat
        if x["vai"] == "chi_xem" and x["loai"] != "trang-ca-nhan-moi-user-dang-nhap":
            assert x["moi_2_0_10"] is False and x["cu_2_0_9"] is True                  # Chi xem cu chi BI BOT, khong duoc them (tru trang ca nhan)


def test_van_hanh_tao_san_khong_vao_duoc_cai_chi_co_dinh_super_admin():
    for m, p in (("GET", "/cap-nhat"), ("POST", "/cap-nhat/bat-dau"), ("GET", "/power"), ("POST", "/power/reboot"), ("GET", "/terminal"), ("POST", "/api/send-keys"),
                 ("GET", "/nguoi-dung"), ("GET", "/quan-ly-nguoi-dung/api/users"), ("POST", "/settings/sao-luu"), ("POST", "/settings/khoi-phuc"), ("GET", "/khoa-may"),
                 ("POST", "/phien/api/local/dan"), ("GET", "/term-local"), ("GET", "/term-ssh")):
        assert Q(SA, m, p) and not Q(VH, m, p) and not Q(CX, m, p), (m, p)
    assert not Q(NONE, "GET", "/cap-nhat")


def test_chua_dang_nhap_chi_route_cong_khai():
    assert PQ.quyet_dinh(None, "GET", "/login")[0] and PQ.quyet_dinh(None, "POST", "/uem/agent/bao-cao")[0] and PQ.quyet_dinh(None, "GET", "/healthz")[0]
    assert not PQ.quyet_dinh(None, "GET", "/")[0] and not PQ.quyet_dinh(None, "GET", "/uem")[0] and PQ.quyet_dinh(None, "GET", "/uem")[1] == "chua-dang-nhap"


def test_route_chua_khai_chi_super_admin_va_mac_dinh_khong():
    assert PQ.phan_loai("GET", "/duong-dan-la-chua-khai")[0] == "chua-khai"
    assert Q(SA, "GET", "/duong-dan-la-chua-khai") and not Q(VH, "GET", "/duong-dan-la-chua-khai") and not Q(NONE, "GET", "/duong-dan-la-chua-khai")


def test_moi_rule_cua_url_map_da_khai(app):
    chua = []
    for r in app.url_map.iter_rules():
        p = re.sub(r"<[^>]+>", "x", r.rule)
        if PQ.phan_loai("GET", p)[0] == "chua-khai":
            chua.append(r.rule)
    assert chua == [], "route chua co chuc nang trong core/phan_quyen.py: %s" % chua


def test_moi_chuc_nang_trong_bang_ton_tai_va_moi_chuc_nang_co_it_nhat_mot_route(app):
    assert {v for v in PQ.TIEN_TO.values() if v not in (PQ.SUPER, PQ.DANG_NHAP)} <= set(ND.CHUC_NANG)
    dung = set()
    for r in app.url_map.iter_rules():
        for m in ("GET", "POST"):
            k, cn, _c, _t = PQ.phan_loai(m, re.sub(r"<[^>]+>", "x", r.rule), lambda t: "")
            if k == "chuc-nang":
                dung.add(cn)
    assert set(ND.CHUC_NANG) <= dung, set(ND.CHUC_NANG) - dung


# ------------------------------------------------------------------------------------------------ muc quyen
def test_chuc_nang_ba_muc_xem_chi_xem_khong_ghi_va_get_nhay_cam_can_toan():
    xem_mt = PQ.NguCanh(False, {"may-tram": "xem"})
    assert Q(xem_mt, "GET", "/uem") and Q(xem_mt, "GET", "/uem/may") and Q(xem_mt, "GET", "/uem/bao-cao/x.csv")
    assert not Q(xem_mt, "POST", "/uem/may/hang-loat") and not Q(xem_mt, "POST", "/uem/may/x/lenh") and not Q(xem_mt, "POST", "/uem/may/x/xoa")
    assert not Q(xem_mt, "GET", "/uem/may/x/duyet-file/tai") and not Q(xem_mt, "GET", "/uem/may/x/duyet-file") and not Q(xem_mt, "GET", "/uem/may/x/cli/lon")
    toan = PQ.NguCanh(False, {"may-tram": "toan"})
    assert Q(toan, "POST", "/uem/may/hang-loat") and Q(toan, "GET", "/uem/may/x/duyet-file/tai") and Q(toan, "POST", "/uem/may/x/xoa")       # Toan quyen GOM xoa
    assert not Q(PQ.NguCanh(False, {"may-tram": "khong"}), "GET", "/uem")


def test_chuc_nang_hai_muc_moi_route_can_toan_ke_ca_get():
    assert not Q(NONE, "GET", "/nettools") and not Q(PQ.NguCanh(False, {"cong-cu-mang": "xem"}), "GET", "/nettools")        # 'xem' khong co o chuc nang 2 muc
    t = PQ.NguCanh(False, {"cong-cu-mang": "toan"})
    assert Q(t, "GET", "/nettools") and Q(t, "POST", "/nettools/tftp/xoa") and not Q(t, "GET", "/deployos")


@pytest.mark.parametrize("cn,duong", [("thiet-bi-mang", "/phien"), ("ho-tro-tu-xa", "/rustdesk/api/ds"), ("cau-hinh-profile", "/uem/profiles"), ("uem-quan-tri", "/uem/quan-tri"),
                                      ("cong-cu-mang", "/nettools"), ("cai-windows", "/deployos"), ("cai-phan-mem-lan", "/deployos/kho"), ("cai-phan-mem-lan", "/kho-trung-tam"),
                                      ("kho-luu-tru", "/storage"), ("ket-noi-console", "/wifi"), ("ket-noi-console", "/remote"), ("nhat-ky", "/logs"), ("cai-dat-chung", "/settings")])
def test_moi_chuc_nang_chi_mo_dung_cua_minh(cn, duong):
    """Chuc nang cn o Toan quyen mo duong cua no; cac chuc nang khac (va 'khong') khong mo. Mac dinh moi chuc nang la Khong."""
    assert Q(PQ.NguCanh(False, {cn: "toan"}), "GET", duong)
    khac = {c: "toan" for c in ND.CHUC_NANG if c != cn}
    assert not Q(PQ.NguCanh(False, khac), "GET", duong) and not Q(NONE, "GET", duong)


def test_chuc_nang_moi_them_ve_sau_mac_dinh_khong():
    # quyen cua mot nhom tao truoc khi co chuc nang moi: thieu khoa = 'khong'
    cu = PQ.NguCanh(False, {"may-tram": "toan"})
    assert not Q(cu, "GET", "/nettools") and not Q(cu, "GET", "/logs")


# ------------------------------------------------------------------------------------------------ tham so (muc 2.5)
def test_trien_khai_chay_theo_hanh_dong_tung_tab():
    w, k = PQ.NguCanh(False, {"ag-winget": "toan"}), PQ.NguCanh(False, {"ag-kho": "toan"})
    for hd in ("cai", "go", "nang"):
        assert Q(w, "POST", "/uem/trien-khai/chay", hanh_dong=hd) and not Q(k, "POST", "/uem/trien-khai/chay", hanh_dong=hd)
    for hd in ("kho", "ungdung"):
        assert Q(k, "POST", "/uem/trien-khai/chay", hanh_dong=hd) and not Q(w, "POST", "/uem/trien-khai/chay", hanh_dong=hd)
    for hd in ("", "la", "CAI", "cai ; x"):
        assert not Q(w, "POST", "/uem/trien-khai/chay", hanh_dong=hd) and not Q(k, "POST", "/uem/trien-khai/chay", hanh_dong=hd)    # hanh dong la -> chi Super Admin
        assert Q(SA, "POST", "/uem/trien-khai/chay", hanh_dong=hd)
    assert not Q(PQ.NguCanh(False, {"ag-winget": "xem", "ag-kho": "xem"}), "POST", "/uem/trien-khai/chay", hanh_dong="cai")        # Xem khong chay duoc


def test_trien_khai_goi_theo_kho_ud():
    w, k = PQ.NguCanh(False, {"ag-winget": "xem"}), PQ.NguCanh(False, {"ag-kho": "xem"})
    assert Q(w, "GET", "/uem/trien-khai/goi", id="Mozilla.Firefox") and not Q(k, "GET", "/uem/trien-khai/goi", id="x")
    for ts in ({"kho": "1"}, {"ud": "1"}):
        assert Q(k, "GET", "/uem/trien-khai/goi", **ts) and not Q(w, "GET", "/uem/trien-khai/goi", **ts)


def test_cac_tab_agent_doc_lap():
    for cn, duong in (("ag-winget", "/uem/trien-khai"), ("ag-kho", "/uem/trien-khai/kho"), ("ag-kichban", "/uem/trien-khai/kich-ban"), ("ag-dot", "/uem/trien-khai/dot"),
                      ("ag-lichsu", "/uem/trien-khai/lich-su")):
        assert Q(PQ.NguCanh(False, {cn: "xem"}), "GET", duong)
        khac = {c: "toan" for c in ND.CHUC_NANG if c != cn}
        assert not Q(PQ.NguCanh(False, khac), "GET", duong), duong
    assert Q(PQ.NguCanh(False, {"ag-kichban": "toan"}), "POST", "/uem/trien-khai/kich-ban/x/xoa") and not Q(PQ.NguCanh(False, {"ag-kichban": "xem"}), "POST", "/uem/trien-khai/kich-ban/x/chay")
    assert Q(PQ.NguCanh(False, {"ag-dot": "toan"}), "POST", "/uem/trien-khai/dot/x/huy") and not Q(PQ.NguCanh(False, {"ag-dot": "xem"}), "POST", "/uem/trien-khai/dot/x/chay-lai")


def test_duong_thu_hai_trang_may_tu_xa_theo_ho_tro_tu_xa():
    mt = PQ.NguCanh(False, {"may-tram": "toan"})
    ht = PQ.NguCanh(False, {"ho-tro-tu-xa": "toan"})
    for p in ("/uem/may/m1/tu-xa", "/uem/may/m1/tu-xa/vnc/tok", "/uem/may/m1/rustdesk/luu"):
        assert Q(ht, "GET", p) and Q(ht, "POST", p) and not Q(mt, "GET", p) and not Q(mt, "POST", p), p
    assert Q(mt, "GET", "/uem/may/m1/phan-cung") and not Q(ht, "GET", "/uem/may/m1/phan-cung")
    assert PQ.chuc_nang_cua("/uem-vnc-ws") == "ho-tro-tu-xa"


def test_phien_theo_loai_ma_local_serial_thuong():
    tb = PQ.NguCanh(False, {"thiet-bi-mang": "toan"})
    tb_sr = PQ.NguCanh(False, {"thiet-bi-mang": "toan"}, {PQ.SERIAL: True})
    for p in ("/phien/api/local/dan", "/phien/api/local/log"):
        assert not Q(tb, "POST", p) and not Q(tb_sr, "POST", p) and Q(SA, "POST", p)           # local = shell root cua Pi: chi Super Admin
    assert Q(tb, "POST", "/phien/api/ssh-1/dan") and Q(tb, "GET", "/phien/api/ssh-1/log") is True
    for p in ("/phien/api/serial-ttyUSB0/dan", "/phien/api/serial-ttyUSB0/baud", "/phien/api/serial-x/ngat"):
        assert not Q(tb, "POST", p) and Q(tb_sr, "POST", p), p                                   # serial: can o tick (mac dinh TAT)
    assert not Q(tb, "GET", "/phien/api/serial-x/log") and Q(tb_sr, "GET", "/phien/api/serial-x/log")


def test_tuy_chon_serial_mac_dinh_tat_trong_hai_nhom_tao_san():
    for loai in ("vanhanh", "chixem"):
        assert ND.quyen_mau(loai) is not None
    assert not PQ.NguCanh(False, ND.quyen_mau("vanhanh")).tuy_chon.get(PQ.SERIAL)


# ------------------------------------------------------------------------------------------------ cong nginx /_auth
def test_cong_vao_uri_giong_mot_ham_quyet_dinh():
    tb = PQ.NguCanh(False, {"thiet-bi-mang": "toan"})
    tb_sr = PQ.NguCanh(False, {"thiet-bi-mang": "toan"}, {PQ.SERIAL: True})
    qd = PQ.quyet_dinh_uri
    assert qd(tb, "/term-phien/?arg=ssh-1")[0] and qd(tb, "/term-phien?arg=abc")[0]
    assert not qd(tb, "/term-phien/?arg=serial-ttyUSB0")[0] and qd(tb_sr, "/term-phien/?arg=serial-ttyUSB0")[0]
    assert not qd(tb_sr, "/term-phien/?arg=local")[0] and qd(SA, "/term-phien/?arg=local")[0]
    assert not qd(tb, "/term-console")[0] and qd(tb_sr, "/term-console")[0] and not qd(tb_sr, "/term-local")[0] and not qd(tb_sr, "/term-ssh")[0]
    assert qd(SA, "/term-local")[0]
    assert not qd(tb, "/term-phien/?arg=ssh-1&arg=serial-x")[0] and not qd(tb, "/term-phien/?arg=local&arg=ssh-1")[0]        # nhieu arg: lay loai nhay cam nhat
    assert qd(PQ.NguCanh(False, {"ho-tro-tu-xa": "toan"}), "/uem-vnc-ws")[0] and not qd(tb, "/uem-vnc-ws")[0]
    assert qd(None, "/term-phien")[1] == "chua-dang-nhap"


@pytest.mark.parametrize("uri", ["/term-phien/../term-local", "/term-phien/%2e%2e/term-local", "/term-phien//x", "/term-phien/%252e%252e/term-local", "/x/./term-local\\.."])
def test_cong_vao_lach_duong_dan_chi_super_admin(uri):
    tb_sr = PQ.NguCanh(False, {"thiet-bi-mang": "toan", "ho-tro-tu-xa": "toan"}, {PQ.SERIAL: True})
    assert not PQ.quyet_dinh_uri(tb_sr, uri)[0] and PQ.quyet_dinh_uri(SA, uri)[0]


# ------------------------------------------------------------------------------------------------ noi voi kho nguoi dung
def test_ngu_canh_tu_kho_cong_quyen_chan_va_serial(tmp_path, monkeypatch):
    monkeypatch.setattr(ND, "FILE", str(tmp_path / "nd.json"))
    monkeypatch.setattr(ND, "FILE_KHOA", str(tmp_path / "nd.key"))
    ND._CACHE.update(khoa=None, doc=None)
    a = ND.tao_user("anh", "local", "mat-khau-thu-nghiem")
    vh = ND.khoi_tao_mac_dinh()["vanhanh"]
    ND.sua_user(a, nhom_vai_tro=[vh])
    nc = PQ.ngu_canh_tu_uid(a)
    assert Q(nc, "GET", "/nettools") and Q(nc, "POST", "/uem/may/hang-loat") and not Q(nc, "GET", "/cap-nhat") and not nc.tuy_chon.get(PQ.SERIAL)
    sr = ND.tao_nhom_vai_tro("Serial", quyen={"thiet-bi-mang": "toan"}, tuy_chon={PQ.SERIAL: True})
    ND.sua_user(a, nhom_vai_tro=[vh, sr])
    assert PQ.ngu_canh_tu_uid(a).tuy_chon == {PQ.SERIAL: True}                                    # tuy chon HOP giua cac nhom
    with pytest.raises(ND.LoiNguoiDung):
        ND.tao_nhom_vai_tro("Sai", tuy_chon={"khong-co": True})
    assert PQ.ngu_canh_tu_uid(a) is not None
    ND.chan(a)
    assert PQ.ngu_canh_tu_uid(a) is None and not PQ.quyet_dinh(PQ.ngu_canh_tu_uid(a), "GET", "/")[0]     # bi chan = nhu chua dang nhap (ke ca trang chung)
    assert PQ.ngu_canh_tu_uid("khong-co") is None
