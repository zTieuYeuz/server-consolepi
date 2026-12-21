"""2.0.11 B5: truyen file qua o dia ao (drive) cua guacd. Khong gioi han co file; chan khi dia Console con < 10%; quyen
'thiet-bi-mang.remote-file' tat mac dinh (Super Admin luon co); nhat ky (ai, may, huong, ten da loc, co, SHA-256); thu muc tam theo phien, xoa 3 duong
(dong phien, 10 phut, khoi dong); chan path traversal."""
import base64
import hashlib
import os
import stat
import sys

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import phan_quyen as PQ  # noqa: E402
from consolesystem.features.network import rdp as RDP  # noqa: E402
from consolesystem.features.network import rdp_tep as RT  # noqa: E402
_MO_PHIEN_THAT = RDP.mo_phien          # giu ham that truoc khi fixture thay bang ham gia  # noqa: E305
from test_v2011_rdp_phien import ENV, GOI, NHAT_KY, app, dn, kho, luu_rdp, pj, vh  # noqa: E402,F401


def _ma(*phan):
    return RDP._ma(*phan)


@pytest.fixture(autouse=True)
def tep(tmp_path, monkeypatch):
    monkeypatch.setattr(RT, "THU_MUC", str(tmp_path / "rdp-file"))
    monkeypatch.setattr(RT, "_uid_guacd", lambda: (os.getuid(), os.getgid()))
    monkeypatch.setattr(RT, "co_mount", lambda: True)
    monkeypatch.setattr(RT, "dia_sap_day", lambda: False)
    RT._DANG_MO.clear()
    yield
    RT._DANG_MO.clear()


# ---------------------------------------------------------------------------------- quyen
def test_tuy_chon_moi_tat_mac_dinh_super_admin_luon_co():
    assert "thiet-bi-mang.remote-file" in ND.TUY_CHON
    assert PQ.REMOTE_FILE == "thiet-bi-mang.remote-file"
    from consolesystem.features.rbac import quanly
    assert "thiet-bi-mang.remote-file" in quanly.HIEN_THI_TUY_CHON
    assert RT.duoc_truyen_file(PQ.NguCanh(True)) is True
    assert RT.duoc_truyen_file(PQ.NguCanh(False, {"thiet-bi-mang": "toan"}, {})) is False
    assert RT.duoc_truyen_file(PQ.NguCanh(False, {"thiet-bi-mang": "toan"}, {"thiet-bi-mang.remote-file": True})) is True
    assert RT.duoc_truyen_file(None) is False


def test_mo_phien_khong_quyen_khong_bat_drive(app):
    a, _ = dn(app, "anh.a", [vh()])
    ma = luu_rdp(a)
    j = pj(a, "/remote-desktop/phien/%s/mo" % ma).get_json()
    assert j["tok"] and j["tep"] is False
    assert GOI[-1]["drive"] is None
    assert not os.path.exists(RT.THU_MUC) or os.listdir(RT.THU_MUC) == []


def test_super_admin_mo_phien_co_drive_rieng_tung_phien(app):
    s, us = dn(app, "sa.root", [], super_admin=True)
    ma = luu_rdp(s)
    j1 = pj(s, "/remote-desktop/phien/%s/mo" % ma).get_json()
    j2 = pj(s, "/remote-desktop/ket-noi", {"host": "10.0.0.34", "user": "a"}).get_json()
    assert j1["tep"] is True and j2["tep"] is True
    d1, d2 = GOI[-2]["drive"], GOI[-1]["drive"]
    assert d1 != d2 and os.path.dirname(d1) == os.path.dirname(d2) == os.path.join(RT.THU_MUC, us)
    assert stat.S_IMODE(os.stat(d1).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(RT.THU_MUC).st_mode) == 0o711 and stat.S_IMODE(os.stat(os.path.dirname(d1)).st_mode) == 0o711


def test_thieu_mount_hoac_uid_thi_tat_drive_va_bao(app, monkeypatch):
    s, _ = dn(app, "sa.root", [], super_admin=True)
    monkeypatch.setattr(RT, "co_mount", lambda: False)
    j = pj(s, "/remote-desktop/ket-noi", {"host": "10.0.0.34"}).get_json()
    assert j["tok"] and j["tep"] is False and "Cài / bật guacd" in j["tep_tb"] and GOI[-1]["drive"] is None


# ---------------------------------------------------------------------------------- tham so guacd
class _SockGia:
    def __init__(self, tra):
        self.tra, self.gui = [x.encode() for x in tra], []

    def sendall(self, b):
        self.gui.append(b.decode())

    def recv(self, n):
        return self.tra.pop(0) if self.tra else b""


ARGS = ["args", "VERSION_1_5_0", "hostname", "port", "username", "password", "domain", "security", "enable-drive", "drive-name", "drive-path",
        "create-drive-path", "disable-download", "disable-upload"]


def _connect(ts):
    s = _SockGia([_ma(*ARGS), _ma("ready", "$id")])
    RDP._bat_tay_guacd(s, ts)
    lenh = [x for x in s.gui if x.startswith("7.connect")][0]
    ds, _ = RDP._tach(lenh)
    return dict(zip(ARGS[1:], ds[0][1][1:]))


def test_bat_tay_gui_tham_so_drive():
    ts = {"host": "h", "port": 3389, "user": "u", "mk": "m", "domain": "", "security": "any", "w": 800, "h": 600, "dpi": 96}
    v = _connect(dict(ts, drive=None))
    assert v["enable-drive"] == "false" and v["disable-download"] == "true" and v["disable-upload"] == "true" and v["drive-path"] == ""
    v = _connect(dict(ts, drive="/x/rdp-file/u1/abc"))
    assert (v["enable-drive"], v["drive-path"], v["create-drive-path"], v["disable-download"], v["disable-upload"]) == ("true", "/x/rdp-file/u1/abc", "false", "false", "false")
    assert v["drive-name"] == "Console"


def test_script_cai_mount_thu_muc():
    sc = _script()
    assert "-v %s:%s" % (RT.THU_MUC, RT.THU_MUC) in sc and "chmod 0711" in sc


# ---------------------------------------------------------------------------------- theo doi luong, nhat ky, traversal, dia day
def _b64(b):
    return base64.b64encode(b).decode()


def test_nhat_ky_len_va_ve_co_sha256():
    ghi = []
    td = RT.TheoDoi(nguoi="anh.a", may="10.0.0.33", ghi=lambda **k: ghi.append(k))
    assert td.tu_web(["file", "1", "application/octet-stream", "bao cao.xlsx"]) == (True, [])
    for k in (b"abc", b"def"):
        assert td.tu_web(["blob", "1", _b64(k)])[0]
    assert td.tu_web(["end", "1"])[0]
    td.tu_guacd(["ack", "1", "OK (STREAM END)", "0"])
    td.tu_guacd(["file", "5", "application/octet-stream", "ket\x07qua.txt"])
    td.tu_guacd(["blob", "5", _b64(b"xyz")])
    td.tu_guacd(["end", "5"])
    assert ghi[0] == {"nguoi": "anh.a", "may": "10.0.0.33", "huong": "lên", "ten": "bao cao.xlsx", "co": 6, "sha256": hashlib.sha256(b"abcdef").hexdigest(),
                      "trang_thai": "xong"}
    assert ghi[1]["huong"] == "về" and ghi[1]["ten"] == "ket\\u0007qua.txt" and ghi[1]["sha256"] == hashlib.sha256(b"xyz").hexdigest()


@pytest.mark.parametrize("ten", ["..", "../x", "..\\..\\x", "/etc/passwd", "a\\b", "a/b", "C:x", "a\x00b", "", "x" * 300, "a\nb"])
def test_chan_ten_file_doc(ten):
    td = RT.TheoDoi(nguoi="a", may="m", ghi=lambda **k: None)
    cho, tra = td.tu_web(["file", "3", "application/octet-stream", ten])
    assert cho is False and tra and tra[0].startswith("3.ack,1.3,")
    assert td.tu_web(["blob", "3", _b64(b"x")]) == (False, []) and td.tu_web(["end", "3"]) == (False, [])


def test_put_kiem_tung_thanh_phan_duong_dan():
    td = RT.TheoDoi(nguoi="a", may="m", ghi=lambda **k: None)
    assert td.tu_web(["put", "0", "4", "application/octet-stream", "\\Download\\bao-cao.pdf"])[0] is True
    assert td.tu_web(["put", "0", "6", "application/octet-stream", "\\..\\..\\etc\\x"])[0] is False


def test_dia_sap_day_tu_choi_va_cat_luong(monkeypatch):
    day = {"v": False}
    monkeypatch.setattr(RT, "dia_sap_day", lambda: day["v"])
    td = RT.TheoDoi(nguoi="a", may="m", ghi=lambda **k: None)
    assert td.tu_web(["file", "1", "application/octet-stream", "a.bin"])[0]
    day["v"] = True
    cho, tra = td.tu_web(["blob", "1", _b64(b"x")])
    assert cho is False and "đầy đĩa" in tra[0] and tra[0].startswith("3.ack,1.1,")
    assert td.gui_guacd_khi_cat == ["3.end,1.1;"]
    assert td.tu_web(["blob", "1", _b64(b"y")]) == (False, [])
    cho, tra = td.tu_web(["file", "2", "application/octet-stream", "b.bin"])
    assert cho is False and "đầy đĩa" in tra[0]


def test_khong_quyen_chan_o_cau_noi():
    td = RT.TheoDoi(nguoi="a", may="m", ghi=lambda **k: None, cho_phep=False)
    cho, tra = td.tu_web(["file", "1", "text/plain", "a.txt"])
    assert cho is False and tra[0].startswith("3.ack,1.1,")


# ---------------------------------------------------------------------------------- don thu muc tam 3 duong
def test_don_khi_dong_phien_10_phut_va_khoi_dong():
    p1 = RT.tao_thu_muc("u1")
    p2 = RT.tao_thu_muc("u1")
    open(os.path.join(p1, "f"), "w").write("x")
    RT.da_noi(p1)
    RT.xoa_thu_muc(p1)                                                   # duong 1: dong phien
    assert not os.path.exists(p1) and os.path.exists(p2)
    RT._DANG_MO[p2]["tao_luc"] -= 3600                                   # duong 2: ma chua dung, qua han -> mo coi
    mo_coi = os.path.join(RT.THU_MUC, "u2", "mocoi")
    os.makedirs(mo_coi)
    RT.don_mo_coi()
    assert not os.path.exists(p2) and not os.path.exists(mo_coi)
    p3 = RT.tao_thu_muc("u3")
    RT.da_noi(p3)
    RT.don_mo_coi()
    assert os.path.exists(p3)                                            # phien dang mo: giu
    RT.don_khoi_dong()                                                   # duong 3: khoi dong
    assert os.path.isdir(RT.THU_MUC) and os.listdir(RT.THU_MUC) == []


def test_xoa_thu_muc_chi_trong_goc():
    ngoai = os.path.join(os.path.dirname(RT.THU_MUC), "ngoai")
    os.makedirs(ngoai)
    RT.xoa_thu_muc(ngoai)
    RT.xoa_thu_muc(os.path.join(RT.THU_MUC, "..", "ngoai"))
    assert os.path.exists(ngoai)


def test_chu_khong_hop_le_bi_tu_choi():
    with pytest.raises(ValueError):
        RT.tao_thu_muc("../x")


# ---------------------------------------------------------------------------------- tich hop: cau noi WebSocket that (_xu_ly_ws) + guacd gia
def test_cau_noi_chan_ten_xau_ghi_nhat_ky_va_xoa_thu_muc(monkeypatch):
    import threading
    p = RT.tao_thu_muc("u1")
    ghi = []
    td = RT.TheoDoi(nguoi="anh.a", may="10.0.0.33", ghi=lambda **k: ghi.append(k))
    het = threading.Event()

    class G:
        def __init__(self):
            self.tra = [_ma(*ARGS).encode(), _ma("ready", "$id").encode()]
            self.gui = []

        def settimeout(self, t):
            pass

        def sendall(self, b):
            self.gui.append(b.decode())

        def recv(self, n):
            if self.tra:
                return self.tra.pop(0)
            het.wait(3)
            return b""

        def close(self):
            pass
    g = G()
    monkeypatch.setattr(RDP.socket, "create_connection", lambda *a, **k: g)

    class CS:
        def __init__(self):
            self.ra = []

        def sendall(self, b):
            self.ra.append(b)

        def settimeout(self, t):
            pass

        def shutdown(self, how):
            pass

        def close(self):
            pass
    khung_vao = [(True, 1, x.encode()) for x in (
        _ma("file", "1", "application/octet-stream", "..\\..\\etc\\x") + _ma("blob", "1", _b64(b"doc")) + _ma("end", "1"),
        _ma("file", "2", "application/octet-stream", "ok.txt") + _ma("blob", "2", _b64(b"hello")) + _ma("end", "2"),
    )] + [(True, 8, b"")]

    def doc_khung(cs):
        return khung_vao.pop(0)
    cs = CS()
    ts = {"host": "h", "port": 3389, "user": "u", "mk": "", "domain": "", "security": "any", "w": 800, "h": 600, "dpi": 96, "drive": p, "theo_doi": td}
    RDP._xu_ly_ws(ts)(cs, {}, "k", doc_khung, lambda op, b: b)
    het.set()
    toi_guacd = "".join(g.gui)
    assert "etc" not in toi_guacd and _b64(b"doc") not in toi_guacd and "ok.txt" in toi_guacd and _b64(b"hello") in toi_guacd
    ve_web = b"".join(cs.ra).decode()
    assert "3.ack,1.1," in ve_web and "Tên file không hợp lệ" in ve_web
    assert ghi == [{"nguoi": "anh.a", "may": "10.0.0.33", "huong": "lên", "ten": "ok.txt", "co": 5, "sha256": hashlib.sha256(b"hello").hexdigest(), "trang_thai": "xong (guacd chưa xác nhận)"}]   # guacd gia khong ack end
    assert not os.path.exists(p) and p not in RT._DANG_MO


# ---------------------------------------------------------------------------------- sau ra soat ma B5
def test_dia_da_day_mo_phien_khong_o_ao_thay_vi_bi_ngat(app, monkeypatch):
    """Ra soat #2: dia < 10% truoc khi mo -> van mo RDP, chi tat truyen file (khong de canh dia ngat phien cua nguoi co quyen)."""
    s, _ = dn(app, "sa.root", [], super_admin=True)
    monkeypatch.setattr(RT, "dia_sap_day", lambda: True)
    j = pj(s, "/remote-desktop/ket-noi", {"host": "10.0.0.34"}).get_json()
    assert j["tok"] and j["tep"] is False and "đầy đĩa" in j["tep_tb"] and GOI[-1]["drive"] is None


def test_canh_dia_chi_ngat_khi_phien_co_du_lieu():
    p = RT.tao_thu_muc("u1")
    assert RT.co_du_lieu(p) is False
    open(os.path.join(p, "a"), "wb").write(b"x")
    assert RT.co_du_lieu(p) is True and RT.co_du_lieu(None) is False


def test_dang_ky_truoc_khi_tao_thu_muc(monkeypatch):
    """Ra soat #4: luong don 10 phut khong duoc xoa thu muc vua tao (dang ky _DANG_MO TRUOC mkdir)."""
    goc = os.mkdir
    thay = []

    def mkdir(p, *a, **k):
        thay.append(p in RT._DANG_MO)
        return goc(p, *a, **k)
    monkeypatch.setattr(RT.os, "mkdir", mkdir)
    RT.tao_thu_muc("u1")
    assert thay[-1] is True                                              # lan goi cuoi = thu muc phien (truoc do la goc/chu cua makedirs)


def test_nhat_ky_luong_bi_cat_va_do_dang_khi_dong():
    ghi = []
    td = RT.TheoDoi(nguoi="a", may="m", ghi=lambda **k: ghi.append(k))
    td.tu_web(["file", "1", "application/octet-stream", "a.bin"])
    td.tu_web(["blob", "1", _b64(b"ab")])
    import unittest.mock as um
    with um.patch.object(RT, "dia_sap_day", lambda: True):
        td.tu_web(["blob", "1", _b64(b"c")])
    assert ghi[-1]["trang_thai"] == "bị cắt (Console sắp đầy đĩa)" and ghi[-1]["co"] == 2
    td.tu_web(["file", "2", "application/octet-stream", "b.bin"])
    td.tu_guacd(["file", "7", "application/octet-stream", "c.bin"])
    td.ket_thuc_phien()
    assert sorted((x["huong"], x["ten"], x["trang_thai"]) for x in ghi[1:]) == [("lên", "b.bin", "dở dang (phiên đóng)"), ("về", "c.bin", "dở dang (phiên đóng)")]


def test_nuot_ack_cua_luong_da_cat():
    """Ra soat #9: guacd tra ack cho `end` gia cau noi gui khi cat -> khong chuyen ve trinh duyet (chi so luong co the da dung lai)."""
    td = RT.TheoDoi(nguoi="a", may="m", ghi=lambda **k: None)
    td.tu_web(["file", "1", "application/octet-stream", "a.bin"])
    import unittest.mock as um
    with um.patch.object(RT, "dia_sap_day", lambda: True):
        td.tu_web(["blob", "1", _b64(b"c")])
    assert td.tu_guacd(["ack", "1", "OK (STREAM END)", "0"]) is False
    assert td.tu_guacd(["ack", "1", "OK", "0"]) is True


def test_nhat_ky_mac_dinh_ten_trong_ngoac_khong_gia_truong(monkeypatch):
    from consolesystem.core import errlog
    da = []
    monkeypatch.setattr(errlog, "ghi_thao_tac", lambda viec, ct="", **k: da.append(ct))
    RT._ghi_mac_dinh(nguoi="a", may="m", huong="lên", ten="x cỡ=0 SHA-256=gia", co=5, sha256="ab", trang_thai="xong")
    assert '"x cỡ=0 SHA-256=gia"' in da[0] and "cỡ=5" in da[0]


def test_don_tep_le_va_thu_muc_chu_rong():
    RT._dam_bao_goc()
    open(os.path.join(RT.THU_MUC, "rac"), "w").write("x")
    os.makedirs(os.path.join(RT.THU_MUC, "u9"))
    RT.don_mo_coi()
    assert os.listdir(RT.THU_MUC) == []


# ---------------------------------------------------------------------------------- T-1: tok RDP gan nguoi tao
def test_T1_ws_cau_luu_chu_tok():
    from consolesystem.core import ws_cau as WS
    WS.dang_ky("tok-thu-1", lambda *a: None, giay=60, chu="uidA")
    assert WS.chu_cua("tok-thu-1") == "uidA" and WS.lay("tok-thu-1") is not None
    WS.dang_ky("tok-thu-2", lambda *a: None, giay=60)
    assert WS.chu_cua("tok-thu-2") is None and WS.chu_cua("khong-co") is None
    WS.bo("tok-thu-1")
    WS.bo("tok-thu-2")


def test_T1_route_gan_chu_vao_tok(app):
    from test_v2011_rdp_phien import CHU
    a, ua = dn(app, "anh.a", [vh()])
    pj(a, "/remote-desktop/phien/%s/mo" % luu_rdp(a))
    pj(a, "/remote-desktop/ket-noi", {"host": "10.0.0.34"})
    assert CHU == [ua, ua]


def test_T1_mo_phien_that_dang_ky_chu(monkeypatch):
    from consolesystem.core import ws_cau as WS
    monkeypatch.setattr(RDP, "guacd_san_sang", lambda: True)
    monkeypatch.setattr(WS, "dam_bao_chay", lambda: True)
    tok, tb = _MO_PHIEN_THAT("10.0.0.1", 3389, "u", "", "", "any", 800, 600, 96, chu="uidA")
    assert tok and WS.chu_cua(tok) == "uidA"
    WS.bo(tok)


def test_T1_auth_tu_choi_tok_rdp_cua_nguoi_khac(app):
    from consolesystem.core import ws_cau as WS
    a, ua = dn(app, "anh.a", [vh()])
    b, _ = dn(app, "anh.b", [vh()])
    WS.dang_ky("tokrdpthu123", lambda *x: None, giay=60, chu=ua)
    try:
        from consolesystem.web import auth
        assert auth._ve_phien_hop_le({"uid": ua}, "/uem-vnc-ws/tokrdpthu123")[0] is True
        ok, ly = auth._ve_phien_hop_le({"uid": "uid-khac"}, "/uem-vnc-ws/tokrdpthu123")
        assert ok is False and "rdp" in ly
        assert auth._ve_phien_hop_le({"uid": "uid-khac"}, "/uem-vnc-ws/tok-vnc-khong-dang-ky")[0] is True     # ma VNC: co che cu
    finally:
        WS.bo("tokrdpthu123")


def test_T1_cau_noi_khong_nhan_tok_rdp_o_duong_agent():
    from consolesystem.features.uem import uem_vnc as V
    src = open(V.__file__, encoding="utf-8").read()
    assert 'if ngoai and duong.startswith("/uem-vnc-ws/")' in src


def test_T1_trang_xem_khong_lo_tok(app):
    s, _ = dn(app, "sa.root", [], super_admin=True)
    r = s.get("/remote-desktop/xem?tok=abc&ten=PC", environ_overrides=ENV)
    assert r.headers.get("Referrer-Policy") == "no-referrer"
    t = r.get_data(as_text=True)
    assert "history.replaceState" in t


# ---------------------------------------------------------------------------------- Thap
def test_L1_chan_ky_tu_dinh_dang_unicode():
    assert RT.ten_hop_le("\u202egpj.exe") is False and RT.ten_hop_le("a\u200bb.txt") is False
    assert RT.ten_hop_le("Báo cáo tháng 11.xlsx") is True


def test_L2_get_qua_bo_loc():
    td = RT.TheoDoi(nguoi="a", may="m", ghi=lambda **k: None)
    assert td.tu_web(["get", "1", "\\..\\..\\etc\\passwd"]) == (False, [])
    assert td.tu_web(["get", "1", "/"])[0] is True
    assert td.tu_web(["get", "1", "\\Download\\"])[0] is True
    assert td.tu_web(["get", "1", "\\Download\\bao-cao.pdf"])[0] is True


def test_L5_guacd_bao_loi_ghi_thi_nhat_ky_loi():
    ghi = []
    td = RT.TheoDoi(nguoi="a", may="m", ghi=lambda **k: ghi.append(k))
    td.tu_web(["file", "1", "application/octet-stream", "a.bin"])
    td.tu_web(["blob", "1", _b64(b"ab")])
    assert td.tu_guacd(["ack", "1", "OK (DATA RECEIVED)", "0"]) is True and ghi == []
    assert td.tu_guacd(["ack", "1", "FAIL (CANNOT WRITE)", "519"]) is True
    assert ghi[-1]["trang_thai"].startswith("lỗi") and "CANNOT WRITE" in ghi[-1]["trang_thai"]
    td.tu_web(["end", "1"])
    assert len(ghi) == 1


def test_cau_ws_cong_ban_luc_dau_van_thu_lai(monkeypatch):
    """khoi_dong_bridge dat co TRUOC khi bind -> cong 8895 ban lan dau thi cau WS khong bao gio mo lai."""
    from consolesystem.features.uem import uem_vnc as V
    monkeypatch.setattr(V, "_BRIDGE_CHAY", False)
    lan = {"n": 0}

    class S:
        def __init__(self, *a, **k):
            pass

        def setsockopt(self, *a):
            pass

        def bind(self, dc):
            lan["n"] += 1
            if lan["n"] == 1:
                raise OSError("ban")

        def close(self):
            pass
    monkeypatch.setattr(V.socket, "socket", S)
    chay = []
    monkeypatch.setattr(V.threading.Thread, "start", lambda self: chay.append(self.name))
    assert V.khoi_dong_bridge() is False
    assert V.khoi_dong_bridge() is True and "uem-vnc-bridge" in chay


# ---------------------------------------------------------------------------------- B6: tep_ma + trang xem
def test_B6_tep_ma(app, monkeypatch):
    s, _ = dn(app, "sa.root", [], super_admin=True)
    assert pj(s, "/remote-desktop/ket-noi", {"host": "10.0.0.34"}).get_json()["tep_ma"] == ""          # co o ao
    monkeypatch.setattr(RT, "co_mount", lambda: False)
    assert pj(s, "/remote-desktop/ket-noi", {"host": "10.0.0.34"}).get_json()["tep_ma"] == "cai"
    monkeypatch.setattr(RT, "co_mount", lambda: True)
    monkeypatch.setattr(RT, "dia_sap_day", lambda: True)
    assert pj(s, "/remote-desktop/ket-noi", {"host": "10.0.0.34"}).get_json()["tep_ma"] == "day"
    a, _ = dn(app, "anh.a", [vh()])
    assert pj(a, "/remote-desktop/ket-noi", {"host": "10.0.0.34"}).get_json()["tep_ma"] == ""          # khong quyen: im lang


def test_B6_trang_xem_nhung_tai_san_va_doc_tep_truoc_khi_xoa_url(app):
    s, _ = dn(app, "sa.root", [], super_admin=True)
    t = s.get("/remote-desktop/xem?tok=abc&ten=PC&tep=1", environ_overrides=ENV).get_data(as_text=True)
    assert "CSRdpTep.gan(c," in t
    assert t.index("var qs=new URLSearchParams(location.search)") < t.index("history.replaceState") < t.index("var tep_=qs.get('tep')")
    import re
    assert len(re.findall(r"<script[ >]", t)) == len(re.findall(r"</script>", t))                     # tai san nhung khong lam vo the script


# ---------------------------------------------------------------------------------- (guacd that): chieu tai ve can ack mo dau
def test_tai_ve_trinh_duyet_that_guacd_gia_cho_ack(app):
    """guacd 1.5.5 CHO ack mo dau cua trinh duyet roi moi day blob (tim ra: rdp-tep.js khong gui ack -> ket 'Dang nhan 0 B').
    Chromium that + trang xem that + guacd gia qua WebSocket: chi gui blob khi da nhan ack,<idx>,...,0."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("khong co playwright")
    if not os.path.exists("/usr/bin/chromium"):
        pytest.skip("khong co chromium")
    import re
    s, _ = dn(app, "sa.root", [], super_admin=True)
    html = s.get("/remote-desktop/xem?tok=t1&ten=PC&tep=1", environ_overrides=ENV).get_data(as_text=True)
    trang = {"ack_mo_dau": False, "da_gui": False}

    def guacd_gia(ws):
        ws.send(_ma("", "0f0e0d0c-0b0a-4908-8706-050403020100") + _ma("ready", "$id") + _ma("size", "0", "800", "600"))
        ws.send(_ma("file", "5", "application/octet-stream", "ket-qua.txt"))

        def nhan(m):
            so_ack = len(re.findall(r"3\.ack,1\.5,\d+\.[^,]*,1\.0;", m))
            for _ in range(so_ack):
                trang["so_ack"] = trang.get("so_ack", 0) + 1
                if trang["so_ack"] == 1:                         # ack mo dau -> blob 1
                    trang["ack_mo_dau"] = True
                    ws.send(_ma("blob", "5", _b64(b"hel")))
                elif trang["so_ack"] == 2:                       # ack blob 1 -> blob 2 + end (guacd that cho ack tung blob)
                    trang["da_gui"] = True
                    ws.send(_ma("blob", "5", _b64(b"lo")) + _ma("end", "5"))
        ws.on_message(nhan)
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg = br.new_context().new_page()
        loi = []
        pg.on("pageerror", lambda e: loi.append(str(e)))
        pg.route("http://pi.test/**", lambda r: r.fulfill(status=200, content_type="text/html", body=html) if "/remote-desktop/xem" in r.request.url
                 else r.fulfill(status=204, body=""))
        pg.route_web_socket(re.compile(r".*/uem-vnc-ws/.*"), guacd_gia)
        pg.goto("http://pi.test/remote-desktop/xem?tok=t1&ten=PC&tep=1")
        pg.wait_for_timeout(2500)
        noi_dung = pg.inner_text("body")
        br.close()
    assert trang["ack_mo_dau"], "trinh duyet khong gui ack mo dau cho luong tai ve"
    assert trang["da_gui"], "trinh duyet khong ack blob dau -> guacd that se dung"
    assert "Nhận xong · 5 B" in noi_dung and "Lưu về máy" in noi_dung, noi_dung[-400:]
    assert not loi, loi


# ---------------------------------------------------------------------------------- quyen cong /uem-vnc-ws theo LOAI ma
def test_quyen_cong_ws_tok_rdp_theo_thiet_bi_mang_vnc_theo_ho_tro_tu_xa():
    from consolesystem.core import ws_cau as WS
    chi_rdp = PQ.NguCanh(False, {"thiet-bi-mang": "toan"}, {"thiet-bi-mang.remote-file": True})
    chi_uem = PQ.NguCanh(False, {"ho-tro-tu-xa": "toan"}, {})
    WS.dang_ky("tokrdpquyen1", lambda *a: None, giay=60, chu="u1", chuc_nang="thiet-bi-mang")
    try:
        assert PQ.quyet_dinh_uri(chi_rdp, "/uem-vnc-ws/tokrdpquyen1") == (True, "")
        ok, ly = PQ.quyet_dinh_uri(chi_uem, "/uem-vnc-ws/tokrdpquyen1")
        assert not ok and "thiet-bi-mang" in ly                             # khong noi quyen ho-tro-tu-xa sang RDP
        assert PQ.quyet_dinh_uri(chi_uem, "/uem-vnc-ws/ma-vnc-uem")[0] is True   # ma VNC UEM: van ho-tro-tu-xa
        assert PQ.quyet_dinh_uri(chi_rdp, "/uem-vnc-ws/ma-vnc-uem")[0] is False
        assert PQ.quyet_dinh_uri(PQ.NguCanh(True), "/uem-vnc-ws/tokrdpquyen1")[0] is True
    finally:
        WS.bo("tokrdpquyen1")


def test_trang_xem_bao_ly_do_khi_bi_tu_choi(app):
    s, _ = dn(app, "sa.root", [], super_admin=True)
    t = s.get("/remote-desktop/xem?tok=abc&ten=PC", environ_overrides=ENV).get_data(as_text=True)
    assert "Không mở được kết nối" in t and "hết hạn" in t


# ---------------------------------------------------------------------------------- 01/12: L-C, L-E, Thap 2 (trinh duyet that + guacd gia cho ack)
def _chay_tai_ve(app, ten_file, du_lieu, init_js="", goc="http://pi.test", hanh_dong=None, mime="application/octet-stream"):
    """Mo trang xem that trong Chromium, guacd gia day 1 file chieu ve (chi gui khuc khi da nhan ack). Tra (noi dung body, trang thai, ket qua JS)."""
    from playwright.sync_api import sync_playwright
    import re
    s, _ = dn(app, "sa.root", [], super_admin=True)
    html = s.get("/remote-desktop/xem?tok=t1&ten=PC&tep=1", environ_overrides=ENV).get_data(as_text=True)
    khuc = [du_lieu[i:i + 3] for i in range(0, len(du_lieu), 3)] or [b""]
    tt = {"ack": [], "gui": 0}

    def guacd_gia(ws):
        ws.send(_ma("", "0f0e0d0c-0b0a-4908-8706-050403020100") + _ma("ready", "$id") + _ma("size", "0", "800", "600"))
        ws.send(_ma("file", "5", mime, ten_file))

        def nhan(m):
            for ma in re.findall(r"3\.ack,1\.5,\d+\.[^,]*,\d+\.(\d+);", m):
                tt["ack"].append(int(ma))
                if int(ma) != 0:
                    return
                if tt["gui"] < len(khuc):
                    ws.send(_ma("blob", "5", _b64(khuc[tt["gui"]])) + (_ma("end", "5") if tt["gui"] == len(khuc) - 1 else ""))
                    tt["gui"] += 1
        ws.on_message(nhan)
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg = br.new_context().new_page()
        loi = []
        pg.on("pageerror", lambda e: loi.append(str(e)))
        if init_js:
            pg.add_init_script(init_js)
        pg.route(goc + "/**", lambda r: r.fulfill(status=200, content_type="text/html", body=html) if "/remote-desktop/xem" in r.request.url
                 else r.fulfill(status=204, body=""))
        pg.route_web_socket(re.compile(r".*/uem-vnc-ws/.*"), guacd_gia)
        pg.goto(goc + "/remote-desktop/xem?tok=t1&ten=PC&tep=1")
        pg.wait_for_timeout(1500)
        kq = hanh_dong(pg) if hanh_dong else None
        pg.wait_for_timeout(800)
        body = pg.inner_text("body")
        kq2 = pg.evaluate("""() => ({focus: document.activeElement && document.activeElement.id || document.activeElement.tagName,
            luu: [...document.querySelectorAll('a.tep-luu')].map(a => a.getAttribute('download')), ghi: window.__ghi || null,
            kieu: window.__kieu || null})""")
        br.close()
    assert not loi, loi
    return body, tt, kq2, kq


def _co_chromium():
    try:
        import playwright  # noqa: F401
    except ImportError:
        return False
    return os.path.exists("/usr/bin/chromium")


@pytest.mark.skipif(not _co_chromium(), reason="khong co playwright/chromium")
def test_LC_ten_ve_loc_ky_tu_an_va_khong_lay_focus(app):
    body, tt, kq, _ = _chay_tai_ve(app, "\u202egpj.exe", b"hello")
    assert "\u202e" not in body and "_gpj.exe" in body and "Nhận xong · 5 B" in body
    assert kq["luu"] == ["_gpj.exe"]
    assert kq["focus"] in ("BODY", "") , kq                                  # Thap 2: bang khong cuop focus khi co file ve


@pytest.mark.skipif(not _co_chromium(), reason="khong co playwright/chromium")
def test_R4_blob_chieu_ve_luon_la_octet_stream(app):
    """R-4: guacd/may remote dat mime text/html -> Blob van la application/octet-stream (mo tab moi khong chay HTML duoi origin Console)."""
    ghi_kieu = ("window.__kieu=[]; (function(){var B=window.Blob; window.Blob=function(p,o){window.__kieu.push(o&&o.type); return new B(p,o);};"
                " window.Blob.prototype=B.prototype;})();")
    body, tt, kq, _ = _chay_tai_ve(app, "trang.html", b"<script>alert(1)</script>", init_js=ghi_kieu, mime="text/html")
    assert "Lưu về máy" in body
    assert kq["kieu"] == ["application/octet-stream"], kq


@pytest.mark.skipif(not _co_chromium(), reason="khong co playwright/chromium")
def test_LE_vuot_gioi_han_bo_nho_thi_dung_va_bao_ro(app):
    body, tt, kq, _ = _chay_tai_ve(app, "lon.bin", b"0123456789", init_js="window.CS_TEP_GIOI_HAN_RAM = 4;")
    assert "Dừng nhận" in body and "Lưu về máy" not in body.split("Dừng nhận")[1][:200]
    assert tt["ack"][0] == 0 and tt["ack"][-1] == 768                        # ack mo dau OK, roi ack loi khi vuot
    assert tt["gui"] < 4                                                     # khong nhan het file


@pytest.mark.skipif(not _co_chromium(), reason="khong co playwright/chromium")
def test_LE_ghi_thang_ra_dia_khi_co_file_system_access(app):
    """localhost = secure context -> co showSaveFilePicker (gia lap): chua ack truoc khi nguoi dung chon noi luu; ghi tung khuc, ack sau moi lan ghi."""
    gia = """window.__ghi = []; window.showSaveFilePicker = function(o){ window.__ten = o.suggestedName;
      return Promise.resolve({createWritable: function(){ return Promise.resolve({write: function(u){ window.__ghi.push(Array.from(u)); return Promise.resolve(); },
      close: function(){ window.__dong = true; return Promise.resolve(); }}); }}); };"""

    def bam(pg):
        truoc = pg.evaluate("document.querySelectorAll('button.tep-luu').length")
        pg.click("button.tep-luu")
        return truoc
    body, tt, kq, truoc = _chay_tai_ve(app, "bao-cao.pdf", b"hello", init_js=gia, goc="http://localhost:8099", hanh_dong=bam)
    assert truoc == 1
    assert bytes(sum(kq["ghi"], [])) == b"hello" and "Đã lưu về máy · 5 B" in body


def test_LC_cau_noi_doi_ten_file_ve_truoc_khi_toi_trinh_duyet():
    ghi = []
    td = RT.TheoDoi(nguoi="a", may="m", ghi=lambda **k: ghi.append(k))
    r = td.tu_guacd(["file", "5", "application/octet-stream", "\u202egpj.exe"])
    assert isinstance(r, str) and r == _ma("file", "5", "application/octet-stream", "_gpj.exe")
    assert td.tu_guacd(["file", "6", "text/plain", "binh-thuong.txt"]) is True
    td.tu_guacd(["blob", "5", _b64(b"x")])
    td.tu_guacd(["end", "5"])
    assert ghi[0]["ten"] == "\\u202egpj.exe"                               # nhat ky: ten goc da escape, doc la biet


# ---------------------------------------------------------------------------------- L-D: trinh duyet treo / rot mang -> cau noi phai dong, xoa file tam
def _chay_cau_noi_treo(monkeypatch, kieu):
    import threading
    p = RT.tao_thu_muc("u1")
    open(os.path.join(p, "dang-do.bin"), "wb").write(b"x" * 10)
    het = threading.Event()
    dung = threading.Event()
    hen = []

    class G:
        def __init__(self):
            self.tra = [_ma(*ARGS).encode(), _ma("ready", "$id").encode()]

        def settimeout(self, t):
            pass

        def sendall(self, b):
            pass

        def recv(self, n):
            if self.tra:
                return self.tra.pop(0)
            if kieu == "gui-ket":
                return _ma("sync", "1").encode()                         # guacd lien tuc day man hinh
            het.wait(3)
            return b""

        def close(self):
            pass
    monkeypatch.setattr(RDP.socket, "create_connection", lambda *a, **k: G())

    class CS:
        so_lan_gui = 0

        def settimeout(self, t):
            hen.append(t)

        def sendall(self, b):
            CS.so_lan_gui += 1
            if kieu == "gui-ket" and CS.so_lan_gui > 3:
                raise TimeoutError("trinh duyet khong doc (SIGSTOP)")      # socket co han: sendall khong treo mai

        def shutdown(self, how):
            dung.set()

        def close(self):
            pass

    def doc_khung(cs):
        if kieu == "im-lang":
            raise TimeoutError("trinh duyet im lang qua han")
        dung.wait(5)                                                     # nhu recv that: shutdown moi lam no tra ve
        raise OSError("socket da dong")
    ts = {"host": "h", "port": 3389, "user": "u", "mk": "", "domain": "", "security": "any", "w": 800, "h": 600, "dpi": 96, "drive": p,
          "theo_doi": RT.TheoDoi(nguoi="a", may="m", ghi=lambda **k: None)}
    t = threading.Thread(target=RDP._xu_ly_ws(ts), args=(CS(), {}, "k", doc_khung, lambda op, b: b), daemon=True)
    t.start()
    t.join(8)
    het.set()
    return t.is_alive(), p, hen


def test_LD_trinh_duyet_khong_doc_thi_cau_noi_dong_va_xoa(monkeypatch):
    con_song, p, hen = _chay_cau_noi_treo(monkeypatch, "gui-ket")
    assert not con_song and not os.path.exists(p)


def test_LD_trinh_duyet_im_lang_thi_cau_noi_dong_va_xoa(monkeypatch):
    con_song, p, hen = _chay_cau_noi_treo(monkeypatch, "im-lang")
    assert not con_song and not os.path.exists(p)


def test_LD_socket_trinh_duyet_co_han():
    hen = []

    class CS:
        def sendall(self, b):
            pass

        def settimeout(self, t):
            hen.append(t)
    RDP._tra_101(CS(), {}, "k")
    assert hen and hen[-1] == RDP.HAN_WS_TRINH_DUYET and 10 <= RDP.HAN_WS_TRINH_DUYET <= 120


# ---------------------------------------------------------------------------------- Thap 1, 3
def test_thap1_cai_guacd_xong_xoa_cache_mount(monkeypatch):
    RT._CACHE["mount"] = (__import__("time").time(), False)
    RT._CACHE["uid"] = (1, 1)
    monkeypatch.setattr(RDP.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setattr(RDP, "LOG_CAI", os.devnull)

    class T:
        def __init__(self, target=None, **k):
            self.target = target

        def start(self):
            self.target()
    monkeypatch.setattr(RDP.threading, "Thread", T)
    assert RDP.cai_guacd() is True
    assert RT._CACHE["mount"][0] == 0 and RT._CACHE["uid"] is None


def test_thap3_chi_ghi_xong_khi_guacd_xac_nhan_end():
    ghi = []
    td = RT.TheoDoi(nguoi="a", may="m", ghi=lambda **k: ghi.append(k))
    td.tu_web(["put", "0", "4", "application/octet-stream", "\\Download\\x.bin"])
    td.tu_web(["blob", "4", _b64(b"ab")])
    td.tu_web(["end", "4"])
    assert ghi == []                                                       # chua xac nhan: chua ghi
    td.tu_guacd(["ack", "4", "FAIL (CANNOT OPEN)", "519"])
    assert ghi[-1]["trang_thai"].startswith("lỗi") and ghi[-1]["co"] == 2
    td.tu_web(["file", "6", "text/plain", "ok.txt"])
    td.tu_web(["end", "6"])
    td.tu_guacd(["ack", "6", "OK (STREAM END)", "0"])
    assert ghi[-1]["ten"] == "ok.txt" and ghi[-1]["trang_thai"] == "xong"
    td.tu_web(["file", "7", "text/plain", "cho.txt"])
    td.tu_web(["end", "7"])
    td.ket_thuc_phien()
    assert ghi[-1]["ten"] == "cho.txt" and ghi[-1]["trang_thai"] == "xong (guacd chưa xác nhận)"


# ---------------------------------------------------------------------------------- T-2 (chot (b)): guacd chay bang user he thong rieng, co duong lui (a)
def _script(**kw):
    d = dict(ten="cs-guacd", anh="guacamole/guacd:1.5.5", thu=RT.THU_MUC, user_rieng=RDP.USER_GUACD, cho=30, cong=4822)
    d.update(kw)
    return RDP._SCRIPT_CAI.format(**d)


def test_T2_script_user_rieng_va_duong_lui():
    sc = _script()
    assert "useradd --system" in sc and RDP.USER_GUACD in sc and RDP.USER_GUACD != "administrator"
    assert '--user "$GU:$GG" -e HOME=/tmp' in sc and "no-new-privileges" in sc
    assert "LUI VE" in sc
    import subprocess
    assert subprocess.run(["bash", "-n"], input=sc, text=True, capture_output=True, timeout=10).returncode == 0


def _cong_trong():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    c = s.getsockname()[1]
    s.close()
    return c


def _chay_script_gia(tmp_path, mo_khi, song=True):
    """Chay that script cai bang bash voi docker/id/useradd/systemctl GIA. `mo_khi(args)` -> True thi docker gia mo cong (guacd 'chay duoc').
    song=False: cong mo nhung KHONG tra loi bat tay (giong docker-proxy khi guacd trong container da chet, R-3)."""
    import subprocess
    import textwrap
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    cong = _cong_trong()
    nhat = tmp_path / "docker.log"
    gia_guacd = tmp_path / "gia_guacd.py"
    gia_guacd.write_text(textwrap.dedent("""\
        import socket, sys, time
        s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", int(sys.argv[1]))); s.listen(); s.settimeout(8)
        het = time.time() + 8
        while time.time() < het:
            try:
                c, _ = s.accept()
            except OSError:
                break
            if sys.argv[2] == "1":
                c.settimeout(3)
                try:
                    if b"select" in c.recv(100):
                        c.sendall(b"4.args,13.VERSION_1_5_0,8.hostname;")
                except OSError:
                    pass
            c.close()
        """))
    (bin_ / "docker").write_text(textwrap.dedent(f"""\
        #!/bin/bash
        echo "$@" >> {nhat}
        if [ "$1" = run ]; then
          if python3 -c 'import sys; sys.exit(0 if ({mo_khi}) else 1)' "$@"; then
            python3 {gia_guacd} {cong} {int(song)} &
          fi
        fi
        exit 0
        """))
    (bin_ / "id").write_text("#!/bin/bash\n[ -f %s/da_tao ] || exit 1\n[ \"$1\" = -u ] && echo 996 || echo 986\n" % tmp_path)
    (bin_ / "useradd").write_text("#!/bin/bash\ntouch %s/da_tao\n" % tmp_path)
    (bin_ / "systemctl").write_text("#!/bin/bash\nexit 0\n")
    for f in bin_.iterdir():
        f.chmod(0o755)
    sc = _script(thu=str(tmp_path / "rdp-file"), cho=2, cong=cong)
    r = subprocess.run(["bash", "-c", sc], text=True, capture_output=True, timeout=60,
                       env=dict(os.environ, PATH="%s:%s" % (bin_, os.environ["PATH"])))
    return r, nhat.read_text()


def test_T2_chay_bang_user_rieng_khi_guacd_chay_duoc(tmp_path):
    r, nhat = _chay_script_gia(tmp_path, '"--user" in sys.argv and "--cap-drop" in sys.argv')
    assert r.returncode == 0 and "user rieng" in r.stdout and "LUI VE" not in r.stdout, r.stdout + r.stderr
    assert "--user 996:986" in nhat


def test_T2_lui_ve_user_mac_dinh_khi_user_rieng_khong_chay(tmp_path):
    r, nhat = _chay_script_gia(tmp_path, '"--user" not in sys.argv')
    assert r.returncode == 0 and "LUI VE" in r.stdout and "user mac dinh cua image" in r.stdout, r.stdout + r.stderr
    assert nhat.count("run -d") == 3                                     # rieng+cap-drop, rieng, mac dinh
    lui = [d for d in nhat.splitlines() if d.startswith("run -d")][-1]
    assert "--user" not in lui and "--cap-drop ALL" in lui and "no-new-privileges" in lui, lui   # R-1: duong lui CHI doi user


def test_R3_cong_mo_nhung_guacd_khong_bat_tay_thi_khong_bao_xong(tmp_path):
    r, nhat = _chay_script_gia(tmp_path, "True", song=False)
    assert r.returncode != 0 and "XONG" not in r.stdout and "LOI" in r.stdout, r.stdout + r.stderr


def test_R1_cai_guacd_lui_ve_thi_ghi_nhat_ky_thao_tac(monkeypatch, tmp_path):
    log = tmp_path / "cai.log"
    monkeypatch.setattr(RDP, "LOG_CAI", str(log))
    monkeypatch.setattr(RDP.subprocess, "run", lambda *a, **k: k["stdout"].write("CANH BAO - LUI VE (a): ...\nXONG: ... (LUI VE)\n"))
    ghi = []
    monkeypatch.setattr(RDP, "_ghi_nhat_ky", lambda n, viec, chi_tiet="": ghi.append((n, viec, chi_tiet)))

    class T:
        def __init__(self, target=None, **k):
            self.target = target

        def start(self):
            self.target()
    monkeypatch.setattr(RDP.threading, "Thread", T)
    assert RDP.cai_guacd({"ten": "sa.root"}) is True
    assert ghi and ghi[-1][0] == {"ten": "sa.root"} and "lùi" in ghi[-1][1].lower(), ghi
    ghi.clear()
    monkeypatch.setattr(RDP.subprocess, "run", lambda *a, **k: k["stdout"].write("XONG: guacd dang chay bang user rieng\n"))
    RDP.cai_guacd({"ten": "sa.root"})
    assert not any("lùi" in g[1].lower() for g in ghi), ghi


@pytest.mark.parametrize("cau_hinh, rieng", [
    ("guacd", False),            # guacd that: image 1.5.5 khai san USER guacd -> duong lui (a) co Config.User = "guacd"
    ("1000:1000", False), ("1000", False), ("", False),
    ("996:986", True), ("996", True),                 # dung uid(:gid) cua user he thong cs-guacd
    ("996:0", False), ("0:986", False),
    (None, None),                                    # khong doc duoc docker
])
def test_T2_trang_thai_bao_che_do_user(monkeypatch, cau_hinh, rieng):
    monkeypatch.setattr(RT, "_docker", lambda *a: cau_hinh)
    monkeypatch.setattr(RT, "_uid_user_rieng", lambda: (996, 986))
    assert RT.guacd_user_rieng() is rieng


def test_T2_chua_co_user_rieng_tren_may_thi_la_duong_lui(monkeypatch):
    monkeypatch.setattr(RT, "_docker", lambda *a: "guacd")
    monkeypatch.setattr(RT, "_uid_user_rieng", lambda: None)
    assert RT.guacd_user_rieng() is False


def test_T2_route_trang_thai_bao_lui_khi_config_user_la_guacd(monkeypatch):
    monkeypatch.setattr(RDP, "guacd_san_sang", lambda: True)
    import subprocess
    monkeypatch.setattr(RDP.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout="/usr/bin/docker\n"))
    monkeypatch.setattr(RDP, "LOG_CAI", os.devnull)
    monkeypatch.setattr(RT, "_docker", lambda *a: "guacd")
    monkeypatch.setattr(RT, "_uid_user_rieng", lambda: (996, 986))
    assert RDP.trang_thai()["guacd_user_rieng"] is False


# ---------------------------------------------------------------------------------- R-5: get bi chan -> KHONG tra ack 
def test_R5_get_bi_chan_khong_tra_ack_theo_chi_so_object():
    """guacamole-common-1.5.0: `get` mang chi so OBJECT (requestObjectInputStream), con `ack` tu may chu tra vao bang LUONG GUI LEN (v[t]) va
    status >= 256 thi giai phong luong do. Hai day so deu bat dau tu 0 -> ack 768 cho `get` bi chan se huy nham file dang gui len cung chi so.
    Giao dien Console khong goi `get` (khong co onfilesystem/requestInputStream), chi client tu che moi gui -> bo im lang nhu guacd."""
    td = RT.TheoDoi(nguoi="a", may="m", ghi=lambda **k: None)
    assert td.tu_web(["get", "0", "Download/../../etc/passwd"]) == (False, [])
    td2 = RT.TheoDoi(nguoi="a", may="m", ghi=lambda **k: None, cho_phep=False)
    assert td2.tu_web(["get", "0", "Download/a.txt"]) == (False, [])
    assert td.tu_web(["get", "0", "Download/a.txt"]) == (True, [])


# ---------------------------------------------------------------------------------- R-6: do thi graphify (~10 MB) khong duoc commit/dong goi lan
def test_R6_gitignore_bo_graphify_out():
    import subprocess
    goc = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    for d in ("graphify-out/graph.json", "src/graphify-out/graph.json"):
        r = subprocess.run(["git", "-C", goc, "check-ignore", "-q", "--no-index", d], timeout=20)
        assert r.returncode == 0, d + " chua nam trong .gitignore"


# ---------------------------------------------------------------------------------- 2.1.2: guacd --network host (Wazuh tat cau mang Docker)
def test_guacd_script_host_network_chi_nghe_loopback():
    s = _script()
    assert "--network host" in s and "/opt/guacamole/sbin/guacd -b 127.0.0.1" in s and "-p 127.0.0.1:4822" not in s


def _inspect(monkeypatch, rc, out="", err="", chay=None):
    from types import SimpleNamespace as NS
    goi = []

    def run(lenh, **k):
        goi.append(lenh)
        if lenh[0] == "docker":
            return NS(returncode=rc, stdout=out, stderr=err)
        return NS(returncode=0 if chay is None else chay)
    monkeypatch.setattr(RDP.subprocess, "run", run)
    monkeypatch.setattr(RDP, "LOG_CAI", os.devnull)
    return goi


@pytest.mark.parametrize("rc,out,err", [(0, "host\n", ""), (1, "", "Error: No such object: cs-guacd")])
def test_chuyen_guacd_bo_qua_khi_da_host_hoac_khong_co(monkeypatch, rc, out, err):
    goi = _inspect(monkeypatch, rc, out, err)
    assert RDP.chuyen_guacd_sang_host() == (True, "") and len(goi) == 1


def test_chuyen_guacd_tao_lai_khi_kieu_cu_va_bao_loi(monkeypatch):
    goi = _inspect(monkeypatch, 0, "default\n")
    assert RDP.chuyen_guacd_sang_host() == (True, "") and goi[1][0] == "bash" and "--network host" in goi[1][2]
    _inspect(monkeypatch, 0, "default\n", chay=1)
    ok, loi = RDP.chuyen_guacd_sang_host()
    assert not ok and "cs-guacd" in loi
    _inspect(monkeypatch, 1, "", "Cannot connect to the Docker daemon")
    assert RDP.chuyen_guacd_sang_host()[0] is False
