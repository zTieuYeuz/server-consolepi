# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""2.0.13: "Cap nhat Windows ngay" - phia Console: quyen rieng, kho dot rieng, giao thuc voi agent (wu_lenh / kq_wu / ack_wu / dang_cai)."""
import os
import runpy
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))

import ui  # noqa: E402,F401  (dang ky ten module cu)
from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import phan_quyen as PQ  # noqa: E402


class KhoGia:
    def __init__(self, d):
        self.d, self.so_ghi = d, 0

    def doc(self):
        import copy
        return copy.deepcopy(self.d)

    def sua(self, f):
        self.so_ghi += 1
        f(self.d)


def may(mid, edition="Professional", desc="Microsoft Windows 11 Pro", agent=True):
    return {"id": mid, "ten": mid.upper(), "ip": "10.0.0.1", "agent": {"serie": "1"} if agent else {},
            "bao_cao": {"hostname": mid.upper(), "operatingsystem": {"edition": edition, "description": desc}}}


MAY = [may("a"), may("b"), may("home", "Core", "Microsoft Windows 11 Home"), may("sv", "ServerStandard", "Microsoft Windows Server 2022 Standard"), may("kag", agent=False)]


@pytest.fixture
def wu(monkeypatch):
    from consolesystem.features.uem import uem_wu as WU
    from ui import tk_dulieu as DL
    monkeypatch.setattr(DL.MAY, "doc", lambda: [dict(m) for m in MAY])
    monkeypatch.setattr(WU, "DOT", KhoGia({}))
    monkeypatch.setattr(WU, "CAI", KhoGia({}))
    return WU


def _kq(wu, mid, dot, tt, luc=1, **them):
    return wu.nhan_ket_qua({"id": mid}, [dict({"dot": dot, "tt": tt, "luc": luc}, **them)])


# ----------------------------------------------------------------- quyen
def test_quyen_rieng_nhom_van_hanh_va_man_hinh_cuc_bo_khong_tu_co():
    assert ND.CHUC_NANG["ag-capnhatwin"] == 2
    assert "ag-capnhatwin" not in ND.quyen_mau("vanhanh") and "ag-capnhatwin" not in ND.quyen_mau("chixem")
    van_hanh = PQ.NguCanh(False, ND.quyen_mau("vanhanh"))
    for method, duong in (("GET", "/uem/cap-nhat-windows"), ("POST", "/uem/cap-nhat-windows/tao"), ("POST", "/uem/cap-nhat-windows/x/huy")):
        assert not PQ.quyet_dinh(van_hanh, method, duong)[0], duong


@pytest.mark.parametrize("cn", ["ag-dot", "ag-winget", "may-tram"])
def test_quyen_khac_khong_di_duong_vong_toi_cap_nhat_windows(cn):
    nc = PQ.NguCanh(False, {cn: "toan"})
    for method, duong in (("GET", "/uem/cap-nhat-windows"), ("POST", "/uem/cap-nhat-windows/tao"), ("POST", "/uem/cap-nhat-windows/x/huy"),
                          ("POST", "/uem/cap-nhat-windows/khoi-phuc"), ("GET", "/uem/cap-nhat-windows/x/trang-thai")):
        assert not PQ.quyet_dinh(nc, method, duong)[0], (cn, duong)
    co = PQ.NguCanh(False, {"ag-capnhatwin": "toan"})
    for duong in ("/tao", "/khoi-phuc", "/x/huy", "/x/chay-lai"):
        assert PQ.quyet_dinh(co, "POST", "/uem/cap-nhat-windows" + duong)[0], duong


# ----------------------------------------------------------------- tao dot
def test_tao_dot_bo_qua_home_server_va_may_khong_agent_kem_ly_do(wu):
    dot = wu.tao([m["id"] for m in MAY], nguoi="sa")
    x = wu.DOT.doc()[dot]["may"]
    assert x["a"]["tt"] == x["b"]["tt"] == "cho"
    assert {k: x[k]["tt"] for k in ("home", "sv", "kag")} == {"home": "bo_qua", "sv": "bo_qua", "kag": "bo_qua"}
    assert "Home" in x["home"]["tb"] and "Server" in x["sv"]["tb"] and "agent" in x["kag"]["tb"]


def test_lenh_chi_co_truong_co_kieu_va_dung_so_da_duyet(wu):
    dot = wu.tao(["a"], gio_nhac=99999, hen="rm -rf")
    v = wu.viec_cho("a", {"dot": ""})
    assert set(v) == {"id", "kieu", "dot", "hen", "dem", "hoan_phut", "hoan_toi_da", "het_han", "gio_nhac"}
    assert v["kieu"] == "wu_lenh" and v["dot"] == dot and (v["dem"], v["hoan_phut"], v["hoan_toi_da"]) == (600, 240, 2)
    assert v["gio_nhac"] == 1439 and v["hen"] == 0 and 13.9 * 86400 < v["het_han"] - time.time() <= 14 * 86400
    assert all(isinstance(v[k], int) for k in ("hen", "dem", "hoan_phut", "hoan_toi_da", "het_han", "gio_nhac"))


def test_chi_gui_cho_agent_biet_giao_thuc_va_gui_lai_toi_khi_agent_giu(wu):
    dot = wu.tao(["a"])
    assert wu.viec_cho("a", None) is None                    # agent cu khong gui khoa wu
    assert wu.viec_cho("b", {"dot": ""}) is None
    assert wu.viec_cho("a", {"dot": ""})["dot"] == dot
    assert wu.viec_cho("a", {"dot": ""})["dot"] == dot       # agent chua giu thi gui lai
    assert wu.viec_cho("a", {"dot": dot}) is None


def test_huy_va_dot_moi_thay_dot_cu(wu):
    d1 = wu.tao(["a", "b"])
    wu.huy(d1)
    v = wu.viec_cho("a", {"dot": d1})
    assert v["kieu"] == "wu_huy" and v["dot"] == d1 and set(v) == {"id", "kieu", "dot"}
    assert wu.viec_cho("a", {"dot": ""}) is None
    d2 = wu.tao(["a"])
    assert wu.viec_cho("a", {"dot": d1})["dot"] == d2
    d3 = wu.tao(["a"])
    assert wu.DOT.doc()[d2]["may"]["a"]["tt"] == "da_huy" and wu.viec_cho("a", {"dot": d2})["dot"] == d3


def test_khoi_phuc_la_lenh_rieng(wu):
    wu.tao(["a"])
    d = wu.khoi_phuc(["a", "home"])
    v = wu.viec_cho("a", {"dot": ""})
    assert v["kieu"] == "wu_khoi_phuc" and v["dot"] == d and set(v) == {"id", "kieu", "dot"}
    _kq(wu, "a", d, "da_tra")
    assert wu.viec_cho("a", {"dot": ""}) is None


# ----------------------------------------------------------------- ket qua tu may tram (du lieu khong tin)
def test_ket_qua_gan_theo_chung_chi_may_chi_nhan_trang_thai_da_biet_va_cat_do_dai(wu):
    d = wu.tao(["a"])
    assert _kq(wu, "b", d, "xong") == [d + "|1"]              # may khong thuoc dot: van ack de agent bo, khong ghi
    assert "b" not in wu.DOT.doc()[d]["may"]
    _kq(wu, "a", d, "<script>", 2)
    assert wu.DOT.doc()[d]["may"]["a"]["tt"] == "cho"
    _kq(wu, "a", d, "loi", 3, loi="x" * 999, kb=["KB%d" % i for i in range(99)] + [{"x": 1}])
    x = wu.DOT.doc()[d]["may"]["a"]
    assert x["tt"] == "loi" and len(x["tb"]) <= 200 and len(x["kb"]) <= 30 and all(isinstance(k, str) for k in x["kb"])
    assert wu.nhan_ket_qua({"id": "a"}, ["rac", {"dot": "khong-co", "tt": "xong", "luc": "abc"}]) == ["khong-co|0"]
    assert wu.nhan_ket_qua({"id": "a"}, "rac") == []


def test_da_huy_thi_khong_bi_trang_thai_cho_de_len_nhung_van_ghi_ket_qua_that(wu):
    d = wu.tao(["a"])
    wu.huy(d)
    _kq(wu, "a", d, "dang_hoi", 1)
    assert wu.DOT.doc()[d]["may"]["a"]["tt"] == "da_huy"
    _kq(wu, "a", d, "cho_khoi_dong", 2)
    assert wu.DOT.doc()[d]["may"]["a"]["tt"] == "cho_khoi_dong"


def test_het_han_hien_het_han_va_khong_gui(wu):
    d = wu.tao(["a"])
    wu.DOT.d[d]["het_han"] = time.time() - 1
    assert wu.viec_cho("a", {"dot": ""}) is None
    assert wu.chi_tiet(d)["may"]["a"]["tt"] == "het_han"


# ----------------------------------------------------------------- dang cai thi giu tu cap nhat, co tran
def test_giu_cap_nhat_khi_dang_cai_co_tran_6_gio_ke_tu_lan_dau(wu, monkeypatch):
    goc = time.time()
    monkeypatch.setattr(wu.time, "time", lambda: goc)
    assert wu.giu_cap_nhat("a", False) is False and wu.CAI.so_ghi == 0
    assert wu.giu_cap_nhat("a", True) is True
    monkeypatch.setattr(wu.time, "time", lambda: goc + 5 * 3600)
    assert wu.giu_cap_nhat("a", True) is True and wu.CAI.so_ghi == 1      # khong ghi dia moi nhip
    monkeypatch.setattr(wu.time, "time", lambda: goc + 6 * 3600 + 1)
    assert wu.giu_cap_nhat("a", True) is False
    assert wu.giu_cap_nhat("a", False) is False and "a" not in wu.CAI.doc()


# ----------------------------------------------------------------- noi vao nhip agent
@pytest.fixture
def nhip(wu, monkeypatch):
    from ui import uem_agent as UA
    from ui import uem_profiles as UP
    from ui import tk_dulieu as DL
    monkeypatch.setattr(UA, "NHIP_GIAY", 0)
    monkeypatch.setattr(DL.MAY, "sua", lambda f: None)
    monkeypatch.setattr(UP, "viec_dong_bo", lambda m, pf: None)
    monkeypatch.setattr(UA, "_may", lambda mid: None)
    UA._NHIP.clear()
    monkeypatch.setattr(UA, "_NHIP", {"a": {"luc": time.time(), "ban": UA.PHIEN_BAN, "may": "", "ip": "1", "luu_luc": time.time()}})
    return UA


def test_nhip_giao_lenh_va_ack_ket_qua(nhip, wu):
    d = wu.tao(["a"])
    m = {"id": "a"}
    r = nhip.xu_ly_nhip(m, {"ver": nhip.PHIEN_BAN, "wu": {"dot": ""}}, "1")
    assert r["viec"]["kieu"] == "wu_lenh"
    r = nhip.xu_ly_nhip(m, {"ver": nhip.PHIEN_BAN, "wu": {"dot": d}, "kq_wu": [{"dot": d, "tt": "dang_cai", "luc": 5}]}, "1")
    assert r["ack_wu"] == [d + "|5"] and wu.DOT.doc()[d]["may"]["a"]["tt"] == "dang_cai"


def test_lech_phien_ban_dang_cai_thi_khong_gui_capnhat_va_khong_giao_viec(nhip, wu):
    d = wu.tao(["a"])
    m = {"id": "a"}
    r = nhip.xu_ly_nhip(m, {"ver": "2.0.0", "wu": {"dot": ""}, "dang_cai": True, "kq_wu": [{"dot": d, "tt": "dang_cai", "luc": 7}]}, "1")
    assert "capnhat" not in r and "viec" not in r and r["ack_wu"] == [d + "|7"]
    r = nhip.xu_ly_nhip(m, {"ver": "2.0.0", "wu": {"dot": d}}, "1")
    assert r["capnhat"]["ban"] == nhip.PHIEN_BAN


# ----------------------------------------------------------------- trang Console
ENV = {"REMOTE_ADDR": "192.168.1.50"}
GOC_TRANG = "/uem/cap-nhat-windows"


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


def _cu(ngay):
    return (datetime.now() - timedelta(days=ngay)).strftime("%Y-%m-%dT%H:%M:%S")


@pytest.fixture
def web(app, wu, monkeypatch, tmp_path):
    """(khach theo ten, wu). Hai may: 'a' va 50 ngay chua co ban va that (chi co dinh nghia Defender moi), 'b' va 10 ngay truoc."""
    from consolesystem.core import rbac
    from consolesystem.web import auth
    from ui import tk_dulieu as DL
    monkeypatch.setattr(rbac, "FILE", str(tmp_path / "rbac.json"))
    from flask import session
    monkeypatch.setattr(auth, "la_quan_tri", lambda user=None: (user if user is not None else session.get("user")) == "root")
    rbac.dat_vai_tro("vh", "van_hanh")
    ds = [dict(m) for m in MAY]
    ds[0] = dict(ds[0], bao_cao=dict(ds[0]["bao_cao"], systemupdate={"last_install": _cu(1)},
                                     updates=[{"title": "Security Intelligence Update for Microsoft Defender Antivirus - KB2267602", "date": _cu(1)},
                                              {"title": "2026-10 Cumulative Update (KB5000001)", "date": _cu(50)}]))
    ds[1] = dict(ds[1], bao_cao=dict(ds[1]["bao_cao"], systemupdate={"last_install": _cu(10)}))
    monkeypatch.setattr(DL.MAY, "doc", lambda: [dict(m) for m in ds])
    monkeypatch.setattr(DL.NHOM_MAY, "doc", lambda: [{"id": "g1", "ten": "Ke toan", "may": ["b", "home"]}])

    def khach(user="root"):
        c = app.test_client()
        if user:
            with c.session_transaction() as s:
                s["user"] = user
        return c
    return khach, wu


def _gui(c, duoi, data=None):
    return c.post(GOC_TRANG + duoi, data=data or {}, environ_overrides=ENV)


def _xem(c, duoi=""):
    r = c.get(GOC_TRANG + duoi, environ_overrides=ENV)
    return r.status_code, r.get_data(as_text=True)


def test_trang_co_bieu_mau_gio_nhac_mac_dinh_canh_bao_qua_40_ngay_va_muc_menu(web):
    khach, _ = web
    ma, h = _xem(khach())
    assert ma == 200
    assert 'action="/uem/cap-nhat-windows/tao"' in h and 'name="gio_nhac" value="16:30"' in h and 'href="/uem/cap-nhat-windows"' in h
    canh = h.split('id="wu-qua-han"', 1)[1].split("</div>", 1)[0]
    assert "A (50 <span>ngày</span>)" in canh and "B (" not in canh


def test_nguoi_khong_co_quyen_bi_chan_va_khong_tao_duoc_dot(web):
    khach, wu = web
    for user in ("vh", None):
        c = khach(user)
        assert _xem(c)[0] != 200, user
        _gui(c, "/tao", {"may": ["a"], "kieu": "ngay"})
        assert wu.DOT.doc() == {}, user


def test_tao_dot_tu_nhom_va_may_voi_gio_nhac_va_hen_gio(web):
    khach, wu = web
    c = khach()
    r = _gui(c, "/tao", {"may": ["a"], "nhom": ["g1"], "kieu": "ngay", "gio_nhac": "17:15", "hen_luc": ""})
    (dot, d), = wu.DOT.doc().items()
    assert r.status_code == 302 and r.location.endswith(GOC_TRANG + "/" + dot)
    assert set(d["may"]) == {"a", "b", "home"} and d["gio_nhac"] == 17 * 60 + 15 and d["hen"] == 0 and d["boi"] == "root"
    luc = datetime.now().replace(second=0, microsecond=0) + timedelta(days=2)
    _gui(c, "/tao", {"may": ["a"], "kieu": "hen", "hen_luc": luc.strftime("%Y-%m-%dT%H:%M")})
    assert [x["hen"] for x in wu.DOT.doc().values() if x["hen"]] == [int(luc.timestamp())]


@pytest.mark.parametrize("data", [{"may": ["a"], "kieu": "hen"}, {"may": ["a"], "kieu": "hen", "hen_luc": "2020-01-01T00:00"},
                                  {"may": ["a"], "kieu": "hen", "hen_luc": "9999-12-31T23:59"}, {"may": ["a"], "kieu": "x"}, {"kieu": "ngay"}])
def test_bieu_mau_sai_thi_bao_loi_va_khong_tao_dot(web, data):
    khach, wu = web
    r = _gui(khach(), "/tao", data)
    assert r.status_code == 302 and r.location.endswith(GOC_TRANG) and wu.DOT.doc() == {}


def test_chi_tiet_dot_hien_trang_thai_ly_do_va_thoat_html(web):
    khach, wu = web
    dot = wu.tao(["a", "home"], nguoi="root")
    _kq(wu, "a", dot, "loi", loi="<script>x</script> 0x80240022", kb=["KB5000001"])
    ma, h = _xem(khach(), "/" + dot)
    assert ma == 200 and "Lỗi" in h and "Bỏ qua" in h and "Windows Home" in h and "KB5000001" in h
    assert "<script>x</script>" not in h and "&lt;script&gt;" in h
    assert _xem(khach(), "/khongco")[0] == 404
    assert 'href="/uem/cap-nhat-windows/%s"' % dot in _xem(khach())[1]


def test_huy_va_chay_lai_ca_dot_hoac_tung_may(web):
    khach, wu = web
    c = khach()
    dot = wu.tao(["a", "b", "home"], gio_nhac=600, nguoi="root")
    _gui(c, "/%s/huy" % dot, {"may": "a"})
    x = wu.DOT.doc()[dot]["may"]
    assert x["a"]["tt"] == "da_huy" and x["b"]["tt"] == "cho"
    _gui(c, "/%s/huy" % dot)
    assert wu.DOT.doc()[dot]["may"]["b"]["tt"] == "da_huy"
    _gui(c, "/%s/chay-lai" % dot, {"may": "b"})
    moi, = [d for k, d in wu.DOT.doc().items() if k != dot]
    assert set(moi["may"]) == {"b"} and moi["gio_nhac"] == 600 and moi["loai"] == "cai"
    _gui(c, "/%s/chay-lai" % dot)           # ca dot: chi may chua xong, khong lay may bi bo qua
    assert set(sorted(wu.DOT.doc().values(), key=lambda d: d["bat_dau"])[-1]["may"]) == {"a", "b"}


def test_chay_lai_khong_lay_may_da_xong(web):
    khach, wu = web
    dot = wu.tao(["a", "b"], nguoi="root")
    _kq(wu, "a", dot, "xong")
    _kq(wu, "b", dot, "het_han")
    _gui(khach(), "/%s/chay-lai" % dot)
    assert set(sorted(wu.DOT.doc().values(), key=lambda d: d["bat_dau"])[-1]["may"]) == {"b"}


def test_nut_tra_windows_update_ve_nhu_cu_tao_dot_khoi_phuc(web):
    khach, wu = web
    _gui(khach(), "/khoi-phuc", {"nhom": ["g1"]})
    d, = wu.DOT.doc().values()
    assert d["loai"] == "khoi_phuc" and set(d["may"]) == {"b", "home"}


def test_tab_cap_nhat_cua_may_chi_co_lien_ket_khi_co_quyen(web, app):
    from flask import session
    from consolesystem.features.uem import uem_trang as T
    for user, co in (("root", True), ("vh", False)):
        with app.test_request_context("/uem/may/a/cap-nhat", environ_base=ENV):
            session["user"] = user
            assert ('href="/uem/cap-nhat-windows?may=a"' in T._tab_cap_nhat(dict(MAY[0]))) is co, user


@pytest.mark.parametrize("user", ["vh", None])
def test_menu_khong_hien_cap_nhat_windows_cho_nguoi_khong_co_quyen(web, app, user):
    from flask import session
    from ui import layout as L
    with app.test_request_context("/", environ_base=ENV):
        if user:
            session["user"] = user
        assert 'href="/uem/cap-nhat-windows"' not in L.render_page("<p>x</p>", active="/")


@pytest.mark.parametrize("updates, last_install, so_ngay", [
    ([{"title": "2026-10 Cumulative Update", "date": 50}], 1, 50),
    ([{"title": "Security Intelligence Update - KB2267602", "date": 1}], 1, None),      # chi co dinh nghia: khong ro, KHONG coi la da va
    ([{"title": "Security Intelligence Update - KB2267602", "date": 60}], 60, 60),      # lan cai gan nhat (bat ky) da cu thi chac chan qua han
    ([], 55, 55), ([], 2, None), ([], 0, None),
])
def test_so_ngay_chua_va_khong_bi_dinh_nghia_diet_virus_che(updates, last_install, so_ngay):
    from consolesystem.features.uem import uem_wu_trang as T
    m = {"id": "x", "bao_cao": {"updates": [dict(u, date=_cu(u["date"])) for u in updates],
                                "systemupdate": {"last_install": _cu(last_install) if last_install else None}}}
    assert T._ngay_chua_va(m) == so_ngay


def test_canh_bao_liet_ke_may_khong_ro_ngay_va_va_bo_may_console_vua_va_xong(web):
    khach, wu = web
    dot = wu.tao(["a"], nguoi="root")
    _kq(wu, "a", dot, "xong")                       # lich su Windows trong bao cao khong ghi ban do Console cai
    assert 'id="wu-qua-han"' not in _xem(khach())[1]


def test_may_dang_noi_nhung_agent_chua_ho_tro_thi_ghi_ro(wu):
    dot = wu.tao(["a"], nguoi="root")
    assert wu.viec_cho("a", None) is None
    x = wu.DOT.doc()[dot]["may"]["a"]
    assert x["tt"] == "cho" and "chưa hỗ trợ" in x["tb"]
    so = wu.DOT.so_ghi
    wu.viec_cho("a", None)
    assert wu.DOT.so_ghi == so                      # khong ghi lai moi nhip
    assert wu.viec_cho("a", {"dot": ""})["kieu"] == "wu_lenh"      # len ban moi thi nhan lenh
    _kq(wu, "a", dot, "da_hen")
    assert wu.DOT.doc()[dot]["may"]["a"]["tb"] == ""


def test_dang_cai_thi_khong_giao_lenh_cap_nhat_moi(nhip, wu, monkeypatch):
    """Agent dang cai khong nhan lenh khac: neu cu gui thi nhip tra ngay, quay vong suot luc cai."""
    monkeypatch.setattr(nhip, "NHIP_GIAY", 0)
    m = {"id": "a", "agent": {}}
    wu.tao(["a"])
    assert "viec" not in nhip.xu_ly_nhip(m, {"ver": nhip.PHIEN_BAN, "wu": {"dot": "cu"}, "dang_cai": True}, "1")
    assert nhip.xu_ly_nhip(m, {"ver": nhip.PHIEN_BAN, "wu": {"dot": "cu"}}, "1")["viec"]["kieu"] == "wu_lenh"


def test_nut_tra_chinh_sach_canh_bao_may_dang_cho_khoi_dong():
    from consolesystem.features.uem import uem_wu_trang as T
    import inspect
    s = inspect.getsource(T)
    assert "getElementById('wu-hoi-tra')" in s
    hoi = s[s.index('id="wu-hoi-tra" hidden'):][:400]
    assert "đang chờ khởi động lại" in hoi and "CHƯA KIỂM" in hoi


# ------------------------------------------------------------ giao dien: hen gio, xac nhan, dien thoai, tieng Anh

def test_dien_gio_hen_ma_chon_cai_ngay_thi_khong_tao_dot(web):
    khach, wu = web
    r = _gui(khach(), "/tao", {"may": ["a"], "kieu": "ngay", "hen_luc": "2030-01-01T08:00"})
    assert r.location.endswith(GOC_TRANG) and wu.DOT.doc() == {}


def test_bieu_mau_gio_hen_co_gioi_han_va_nut_bat_dau_hoi_xac_nhan(web):
    h = _xem(web[0]())[1]
    assert 'id="wu-o-hen"' in h and 'id="wu-hen" name="hen_luc" min="' in h and 'max="' in h
    assert 'id="wu-hoi-ngay"' in h and 'id="wu-hoi-hen"' in h and 'id="wu-bat-dau"' in h
    js = h[h.index("function wuHen("):]
    assert ".required=" in js and ".disabled=" in js and "confirm(" in js


def test_bao_ro_khi_may_bi_bo_qua(web):
    khach, wu = web
    c = khach()
    r = _gui(c, "/tao", {"may": ["home"], "kieu": "ngay"})
    h = c.get(r.location, environ_overrides=ENV).get_data(as_text=True)
    assert "Không máy nào nhận lệnh" in h and "Đã ra lệnh. Máy nhận" not in h
    r = _gui(c, "/tao", {"may": ["a", "home"], "kieu": "ngay"})
    assert "có máy bị bỏ qua" in c.get(r.location, environ_overrides=ENV).get_data(as_text=True)


def test_danh_sach_may_chua_ro_ngay_va_duoc_gap_lai(web, monkeypatch):
    from ui import tk_dulieu as DL
    monkeypatch.setattr(DL.MAY, "doc", lambda: [dict(MAY[0], bao_cao=dict(MAY[0]["bao_cao"], updates=[], systemupdate={}))])
    h = _xem(web[0]())[1]
    assert '<details class="tk-ghi" id="wu-khong-ro"><summary>' in h


def test_bang_chi_tiet_ghim_cot_may_va_huy_tung_may_co_hoi(web):
    khach, wu = web
    c = khach()
    d = wu.tao(["a"])
    h = _xem(c, "/" + d)[1]
    assert 'class="tk-bang wu-ct"' in h and "position:sticky" in h
    assert 'data-ten="A"' in h and 'id="wu-hoi-huy"' in h


def test_ban_tieng_anh_khong_con_chu_viet(web):
    import re
    khach, wu = web
    c = khach()
    d = wu.tao(["a", "b", "home"])
    wu.nhan_ket_qua({"id": "b"}, [{"dot": d, "tt": "hoan", "luc": 1, "hoan": 1}])
    c.set_cookie("cs-lang", "en")
    viet = re.compile(r"[ăâđêôơưĂÂĐÊÔƠƯàảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ]")
    for duoi in ("/" + d, ""):
        h = _xem(c, duoi)[1]
        than = h[h.index('<div class="card">'):]
        than = re.sub(r"(?s)<(script|style)\b.*?</\1>", "", than[:than.rindex("</table>")])
        # "N máy" cua o chon group la phan dung chung voi trang Trien khai, co tu truoc: khong thuoc trang nay
        con = [t.strip() for t in re.findall(r">([^<]+)<", than) if viet.search(t) and not re.fullmatch(r"\d+ máy", t.strip())]
        assert not con, (duoi, con)


pytestmark = pytest.mark.usefixtures("goc_da_mfa")
