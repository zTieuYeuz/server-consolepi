"""2.0.10 GD1: kho nguoi dung (core/nguoidung.py): cong quyen, mac dinh Khong, bao ve goc/Super Admin cuoi, mat khau scrypt, MFA, cat dien khi ghi, ghi dong thoi."""
import json
import os
import stat
import sys
import threading

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))

from consolesystem.core import chongdoan as CD  # noqa: E402
from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import totp as TOTP  # noqa: E402

MK = "mat-khau-thu-nghiem"
T0 = 1_700_000_000


@pytest.fixture(autouse=True)
def kho(tmp_path, monkeypatch):
    monkeypatch.setattr(ND, "FILE", str(tmp_path / "data" / "nguoi-dung.json"))
    monkeypatch.setattr(ND, "FILE_KHOA", str(tmp_path / "secrets" / "nguoi-dung.key"))
    monkeypatch.setattr(ND, "_ten_linux_ton_tai", lambda t: t in ("pi", "administrator"))
    ND._CACHE.update(khoa=None, doc=None)
    CD.xoa_het()
    yield tmp_path
    CD.xoa_het()


def _user(ten="anh", **kw):
    return ND.tao_user(ten, "local", MK, **kw)


# ------------------------------------------------------------------------------------------------ quyen
def test_mac_dinh_khong_va_cong_quyen_lay_muc_cao_nhat():
    a = _user("anh")
    assert ND.quyen_hieu_luc(a)[0] == {} and ND.muc_quyen(a, "may-tram") == "khong"      # user moi: khong co quyen nao
    r1 = ND.tao_nhom_vai_tro("R1", quyen={"cong-cu-mang": "toan", "may-tram": "xem", "nhat-ky": "xem"})
    r2 = ND.tao_nhom_vai_tro("R2", quyen={"may-tram": "toan", "nhat-ky": "xem"})
    r3 = ND.tao_nhom_vai_tro("R3", quyen={"nhat-ky": "toan"})
    ND.sua_user(a, nhom_vai_tro=[r1])
    g = ND.tao_nhom_nguoi_dung("Nhom", nhom_vai_tro=[r2])
    g2 = ND.tao_nhom_nguoi_dung("Nhom 2", nhom_vai_tro=[r3])
    q, nguon = ND.quyen_hieu_luc(a)
    assert q == {"cong-cu-mang": "toan", "may-tram": "xem", "nhat-ky": "xem"}
    ND.them_thanh_vien(g, a)                                                           # + qua nhom nguoi dung -> cong, lay CAO NHAT
    ND.them_thanh_vien(g2, a)
    q, nguon = ND.quyen_hieu_luc(a)
    assert q == {"cong-cu-mang": "toan", "may-tram": "toan", "nhat-ky": "toan"}
    assert nguon["may-tram"] == "R2" and nguon["nhat-ky"] == "R3"
    assert ND.du_quyen(a, "may-tram", "xem") and ND.du_quyen(a, "may-tram", "toan") and not ND.du_quyen(a, "thiet-bi-mang", "xem")
    ND.bot_thanh_vien(g2, a)
    assert ND.muc_quyen(a, "nhat-ky") == "xem"                                         # bot thanh vien -> mat quyen tu nhom do
    assert not ND.du_quyen(a, "khong-co-chuc-nang", "xem") and not ND.du_quyen(a, "may-tram", "khong") and not ND.du_quyen(a, "may-tram", "la")


def test_chuc_nang_hai_muc_khong_nhan_xem_va_chuc_nang_la_bi_tu_choi():
    with pytest.raises(ND.LoiNguoiDung):
        ND.tao_nhom_vai_tro("X", quyen={"thiet-bi-mang": "xem"})
    with pytest.raises(ND.LoiNguoiDung):
        ND.tao_nhom_vai_tro("X", quyen={"khong-co": "toan"})
    with pytest.raises(ND.LoiNguoiDung):
        ND.tao_nhom_vai_tro("X", quyen={"may-tram": "tuy-y"})
    ok = ND.tao_nhom_vai_tro("OK", quyen={"may-tram": "khong", "thiet-bi-mang": "toan"})
    assert ND.doc()["nhom_vai_tro"][ok]["quyen"] == {"thiet-bi-mang": "toan"}          # 'khong' khong luu: thieu = khong
    with pytest.raises(ND.LoiNguoiDung):
        ND.sua_nhom_vai_tro(ok, quyen={"thiet-bi-mang": "xem"})
    with pytest.raises(ND.LoiNguoiDung):
        ND.tao_nhom_vai_tro("ok")                                                       # trung ten khong phan biet hoa thuong


def test_super_admin_toan_quyen_user_chan_khong_quyen():
    s = ND.tao_user("quan.tri", "linux", super_admin=True)
    q, _ = ND.quyen_hieu_luc(s)
    assert set(q) == set(ND.CHUC_NANG) and set(q.values()) == {"toan"}
    a = _user("anh")
    r = ND.tao_nhom_vai_tro("R", quyen={"may-tram": "toan"})
    ND.sua_user(a, nhom_vai_tro=[r])
    assert ND.muc_quyen(a, "may-tram") == "toan"
    ND.chan(a)
    assert ND.quyen_hieu_luc(a) == ({}, {}) and ND.quyen_hieu_luc("khong-co") == ({}, {})


def test_hai_nhom_tao_san_va_idempotent():
    a = ND.khoi_tao_mac_dinh()
    assert ND.khoi_tao_mac_dinh() == a and len(ND.doc()["nhom_vai_tro"]) == 2
    vh, cx = ND.doc()["nhom_vai_tro"][a["vanhanh"]], ND.doc()["nhom_vai_tro"][a["chixem"]]
    assert vh["ten"] == ND.TEN_VH and set(vh["quyen"]) == set(ND.CHUC_NANG) - set(ND.KHONG_MAC_DINH) and set(vh["quyen"].values()) == {"toan"}
    assert cx["ten"] == ND.TEN_CX and all(ND.CHUC_NANG[c] == 3 and m == "xem" for c, m in cx["quyen"].items())
    with pytest.raises(ND.LoiNguoiDung):
        ND.xoa_nhom_vai_tro(a["vanhanh"])                                               # tao san khong xoa duoc


# ------------------------------------------------------------------------------------------------ bao ve goc / Super Admin cuoi
def test_khong_xoa_chan_ha_goc_va_super_admin_cuoi():
    goc = ND.tao_user("goc.root", "linux", goc=True)
    s1 = ND.tao_user("sa1", "linux", super_admin=True)
    for ham in (ND.xoa_user, ND.chan):
        with pytest.raises(ND.LoiNguoiDung):
            ham(goc)
    with pytest.raises(ND.LoiNguoiDung):
        ND.dat_super_admin(goc, False)
    ND.chan(s1)                                                                         # con goc (hoat dong) -> chan duoc s1
    ND.mo_chan(s1)
    ND.xoa_user(s1)                                                                     # con goc la Super Admin khac -> xoa duoc
    assert ND.doc()["nguoi_dung"][goc]["super_admin"] is True
    # chi con Super Admin khong-goc cuoi cung:
    d = _user("khac")
    s2 = ND.tao_user("sa2", "linux", super_admin=True)
    ND._sua(lambda x: x["nguoi_dung"].pop(goc))                                         # gia lap he thong khong con tai khoan goc trong kho
    with pytest.raises(ND.LoiNguoiDung):
        ND.xoa_user(s2)
    with pytest.raises(ND.LoiNguoiDung):
        ND.chan(s2)
    with pytest.raises(ND.LoiNguoiDung):
        ND.dat_super_admin(s2, False)
    ND.dat_super_admin(d, True)
    ND.dat_super_admin(s2, False)                                                       # co Super Admin khac -> ha duoc
    ND.xoa_user(s2)


def test_xoa_user_go_khoi_nhom_va_xoa_nhom_vai_tro_go_khoi_gan():
    a = _user("anh")
    r = ND.tao_nhom_vai_tro("R", quyen={"may-tram": "toan"})
    g = ND.tao_nhom_nguoi_dung("G", nhom_vai_tro=[r])
    ND.sua_user(a, nhom_vai_tro=[r])
    ND.them_thanh_vien(g, a)
    ND.xoa_nhom_vai_tro(r)
    d = ND.doc()
    assert d["nguoi_dung"][a]["nhom_vai_tro"] == [] and d["nhom_nguoi_dung"][g]["nhom_vai_tro"] == [] and ND.quyen_hieu_luc(a)[0] == {}
    ND.xoa_user(a)
    assert ND.doc()["nhom_nguoi_dung"][g]["thanh_vien"] == []
    with pytest.raises(ND.LoiNguoiDung):
        ND.them_thanh_vien(g, a)
    ND.xoa_nhom_nguoi_dung(g)
    assert ND.doc()["nhom_nguoi_dung"] == {}


# ------------------------------------------------------------------------------------------------ ten / mat khau
def test_quy_tac_ten_va_loai():
    _user("anh")
    for trung in ("ANH", " anh "):
        with pytest.raises(ND.LoiNguoiDung):
            _user(trung)                                                                 # trung khong phan biet hoa thuong
    for xau in ("ab", "co khoang", "x" * 65, "ten/la", "tên"):
        with pytest.raises(ND.LoiNguoiDung):
            _user(xau)
    for ten in ("root", "pi", "administrator"):
        with pytest.raises(ND.LoiNguoiDung):
            _user(ten)                                                                   # local khong trung tai khoan he thong
    ND.tao_user("pi", "linux")                                                           # nhung loai linux thi dung chinh ten he thong (ngan, giu hoa/thuong)
    ND.tao_user("Admin_VN", "linux")
    assert ND.tim_theo_ten("admin_vn")[1]["ten"] == "Admin_VN"
    with pytest.raises(ND.LoiNguoiDung):
        ND.tao_user("ADMIN_vn", "linux")                                                  # trung khong phan biet hoa thuong
    with pytest.raises(ND.LoiNguoiDung):
        ND.tao_user("co khoang", "linux")
    with pytest.raises(ND.LoiNguoiDung) as e:
        ND.tao_user("azure.user", "azure")
    assert "phiên bản kế tiếp" in str(e.value)
    for mk in ("ngan", "", None, "x" * 257):
        with pytest.raises(ND.LoiNguoiDung):
            ND.tao_user("bi.loi", "local", mk)
    assert ND.tim_theo_ten("ANH")[0] is not None and ND.tim_theo_ten("khong")[0] is None
    with pytest.raises(ND.LoiNguoiDung):
        ND.tao_user("co.role", "local", MK, nhom_vai_tro=["khong-co"])


def test_mat_khau_scrypt_khong_luu_ro_va_ver():
    a = _user("anh")
    raw = open(ND.FILE, encoding="utf-8").read()
    assert MK not in raw and '"scrypt"' in raw
    assert ND.xac_thuc("anh", MK) == a and ND.xac_thuc("ANH", MK) == a
    assert ND.xac_thuc("anh", MK + "x") is None and ND.xac_thuc("khong.co", MK) is None and ND.xac_thuc("anh", None) is None
    u = ND.doc()["nguoi_dung"][a]
    ver0 = u["ver"]
    assert ND.kiem_phien(a, ver0) is not None
    ND.dat_mat_khau(a, "mat-khau-moi-456")
    assert ND.xac_thuc("anh", MK) is None and ND.xac_thuc("anh", "mat-khau-moi-456") == a
    assert ND.kiem_phien(a, ver0) is None and ND.kiem_phien(a, ver0 + 1) is not None      # doi mat khau da phien cu
    ND.chan(a)
    assert ND.xac_thuc("anh", "mat-khau-moi-456") is None and ND.kiem_phien(a, ver0 + 2) is None   # chan: khong dang nhap, phien het ngay
    ND.mo_chan(a)
    assert ND.xac_thuc("anh", "mat-khau-moi-456") == a
    s = ND.tao_user("sys", "linux")
    assert ND.xac_thuc("sys", "bat-ky") is None                                          # tai khoan linux khong co mat khau trong kho
    with pytest.raises(ND.LoiNguoiDung):
        ND.dat_mat_khau(s, MK)


def test_ban_ghi_scrypt_cu_van_kiem_duoc_khi_tang_tham_so(monkeypatch):
    a = _user("anh")
    monkeypatch.setitem(ND.SCRYPT, "n", 2 ** 15)
    b = _user("binh")
    assert ND.xac_thuc("anh", MK) == a and ND.xac_thuc("binh", MK) == b                   # tham so nam trong ban ghi, khong phai hang so toan cuc
    assert ND.doc()["nguoi_dung"][a]["mat_khau"]["n"] == 2 ** 14 and ND.doc()["nguoi_dung"][b]["mat_khau"]["n"] == 2 ** 15


def test_mo_ta_cong_khai_khong_lo_bi_mat():
    a = _user("anh")
    ND.bat_dau_cai_mfa(a, ND.cap_ma_ghi_danh(a)[0])
    m = ND.mo_ta_cong_khai(a)
    assert "mat_khau" not in m and "ver" not in m and "bi_mat" not in json.dumps(m) and m["mfa_da_cai"] is False and m["loai"] == "local"


# ------------------------------------------------------------------------------------------------ MFA
def _ma(uid, bay_gio):
    bm = ND._giai_ma(uid, ND.doc()["nguoi_dung"][uid]["mfa"]["bi_mat"])
    return TOTP.ma_tai_buoc(bm, TOTP.buoc_hien_tai(bay_gio))


def test_mfa_cai_xac_nhan_dang_nhap_va_chong_phat_lai(kho):
    a = _user("anh")
    assert ND.can_cai_mfa(ND.doc()["nguoi_dung"][a])
    bm, uri = ND.bat_dau_cai_mfa(a, ND.cap_ma_ghi_danh(a)[0])
    assert uri.startswith("otpauth://totp/") and bm in uri
    assert bm not in open(ND.FILE, encoding="utf-8").read()                              # bi mat khong nam ro trong kho
    assert not ND.doc()["nguoi_dung"][a]["mfa"]["da_cai"]
    ver0 = ND.doc()["nguoi_dung"][a]["ver"]
    assert ND.xac_nhan_cai_mfa(a, "000000", "1.2.3.4", T0) is False
    ma = TOTP.ma_tai_buoc(bm, TOTP.buoc_hien_tai(T0))
    assert ND.xac_nhan_cai_mfa(a, ma, "1.2.3.4", T0) is True
    u = ND.doc()["nguoi_dung"][a]
    assert u["mfa"]["da_cai"] and u["mfa"]["cho"] == "" and u["ver"] == ver0 + 1 and not ND.can_cai_mfa(u)
    assert ND.kiem_ma_mfa(a, ma, "1.2.3.4", T0) is False                                  # ma vua dung de cai -> khong dung lai de dang nhap
    t1 = T0 + 60
    ma1 = TOTP.ma_tai_buoc(bm, TOTP.buoc_hien_tai(t1))
    assert ND.kiem_ma_mfa(a, ma1, "1.2.3.4", t1) is True
    assert ND.kiem_ma_mfa(a, ma1, "1.2.3.4", t1) is False                                 # PHAT LAI cung ma -> tu choi
    assert ND.kiem_ma_mfa(a, ma1, "1.2.3.4", t1 + 20) is False
    t2 = T0 + 120
    assert ND.kiem_ma_mfa(a, TOTP.ma_tai_buoc(bm, TOTP.buoc_hien_tai(t2)), "1.2.3.4", t2) is True
    st = os.stat(ND.FILE_KHOA)
    assert stat.S_IMODE(st.st_mode) == 0o600 and st.st_size == 32 and stat.S_IMODE(os.stat(ND.FILE).st_mode) == 0o600


def test_mfa_sai_nhieu_lan_bi_khoa_tam_va_ma_dung_van_bi_chan():
    a = _user("anh")
    bm, _ = ND.bat_dau_cai_mfa(a, ND.cap_ma_ghi_danh(a)[0])
    ND.xac_nhan_cai_mfa(a, TOTP.ma_tai_buoc(bm, TOTP.buoc_hien_tai(T0)), "9.9.9.9", T0)
    t = T0 + 90
    for i in range(CD.NGUONG_CAP):
        assert ND.kiem_ma_mfa(a, "00000%d" % i, "9.9.9.9", t) is False
    with pytest.raises(ND.LoiNguoiDung):                                                  # 5 lan sai -> khoa tam; ma DUNG cung khong qua
        ND.kiem_ma_mfa(a, TOTP.ma_tai_buoc(bm, TOTP.buoc_hien_tai(t)), "9.9.9.9", t)
    with pytest.raises(ND.LoiNguoiDung):
        ND.kiem_ma_mfa(a, TOTP.ma_tai_buoc(bm, TOTP.buoc_hien_tai(t)), "9.9.9.9", t + 1)
    assert ND.kiem_ma_mfa(a, TOTP.ma_tai_buoc(bm, TOTP.buoc_hien_tai(t + 400)), "9.9.9.9", t + 400) is True      # het khoa


def test_dat_lai_mfa_khoa_hong_va_mfa_chua_cai():
    a = _user("anh")
    assert ND.kiem_ma_mfa(a, "123456") is False                                           # chua cai MFA -> khong ma nao dung
    with pytest.raises(ND.LoiNguoiDung):
        ND.xac_nhan_cai_mfa(a, "123456")                                                  # chua bat dau cai
    bm, _ = ND.bat_dau_cai_mfa(a, ND.cap_ma_ghi_danh(a)[0])
    ND.xac_nhan_cai_mfa(a, TOTP.ma_tai_buoc(bm, TOTP.buoc_hien_tai(T0)), "", T0)
    ver = ND.doc()["nguoi_dung"][a]["ver"]
    ND.dat_lai_mfa(a)
    u = ND.doc()["nguoi_dung"][a]
    assert u["mfa"]["da_cai"] is False and u["mfa"]["bi_mat"] == "" and u["ver"] == ver + 1 and ND.can_cai_mfa(u)
    # bi mat bi gan voi uid: chep goi ma hoa sang user khac khong giai duoc
    b = _user("binh")
    bm2, _ = ND.bat_dau_cai_mfa(b, ND.cap_ma_ghi_danh(b)[0])
    goi_b = ND.doc()["nguoi_dung"][b]["mfa"]["cho"]
    with pytest.raises(ND.LoiNguoiDung):
        ND._giai_ma(a, goi_b)
    assert ND._giai_ma(b, goi_b) == bm2
    open(ND.FILE_KHOA, "wb").write(b"ngan")                                               # khoa hong -> bao loi ro rang, KHONG tu tao khoa moi de ghi de
    with pytest.raises(ND.LoiNguoiDung):
        ND.bat_dau_cai_mfa(a, ND.cap_ma_ghi_danh(a)[0])
    assert open(ND.FILE_KHOA, "rb").read() == b"ngan"


# ------------------------------------------------------------------------------------------------ ben vung
def test_cat_dien_khi_ghi_khong_hong_kho(kho, monkeypatch):
    _user("anh")
    truoc = open(ND.FILE, "rb").read()

    def hong(*a, **k):
        raise OSError("cat dien gia lap")
    with monkeypatch.context() as m:
        m.setattr(os, "replace", hong)
        with pytest.raises(OSError):
            _user("binh")
    assert open(ND.FILE, "rb").read() == truoc                                            # kho nguyen ven, khong ban ghi do
    assert [f for f in os.listdir(os.path.dirname(ND.FILE)) if f.endswith(".tmp")] == []   # khong de tep tam
    ND._CACHE.update(khoa=None, doc=None)
    assert ND.tim_theo_ten("anh")[0] and not ND.tim_theo_ten("binh")[0]
    _user("binh")
    assert ND.tim_theo_ten("binh")[0]


def test_kho_hong_doc_rong_ghi_bi_tu_choi_va_khong_de_de():
    _user("anh")
    open(ND.FILE, "w").write('{"v": 1, "nguoi_dung": [')                                  # cat ngang
    ND._CACHE.update(khoa=None, doc=None)
    assert ND.kho_hong() and ND.doc()["nguoi_dung"] == {} and ND.xac_thuc("anh", MK) is None
    hong = open(ND.FILE).read()
    with pytest.raises(ND.LoiNguoiDung):
        _user("binh")
    assert open(ND.FILE).read() == hong                                                    # khong ghi de len kho hong (de cuu ho)
    open(ND.FILE, "w").write(json.dumps({"v": 2, "nguoi_dung": {}}))
    ND._CACHE.update(khoa=None, doc=None)
    assert ND.kho_hong()                                                                    # sai phien ban/thieu khoa cung coi la hong


def test_ghi_dong_thoi_khong_mat_cap_nhat():
    loi = []

    def tao(i):
        try:
            ND.tao_user("u%02d" % i, "linux")
        except BaseException as e:      # noqa: BLE001
            loi.append(e)
    ts = [threading.Thread(target=tao, args=(i,)) for i in range(24)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not loi and len(ND.doc()["nguoi_dung"]) == 24


def test_cache_theo_tep_khi_nguoi_khac_sua_tep():
    a = _user("anh")
    assert ND.doc()["nguoi_dung"][a]["trang_thai"] == "hoat_dong"
    d = json.load(open(ND.FILE))
    d["nguoi_dung"][a]["trang_thai"] = "chan"
    json.dump(d, open(ND.FILE, "w"))                                                      # script cuu ho / tien trinh khac sua tep
    assert ND.doc()["nguoi_dung"][a]["trang_thai"] == "chan"


def test_nang_cap_nhom_tao_san_cu_khong_tu_nhan_quyen_cap_nhat_windows():
    """Nang tu 2.0.12: nhom tao san da luu (khong co khoa moi) giu nguyen, ke ca man hinh cuc bo."""
    vh = ND.khoi_tao_mac_dinh()["vanhanh"]
    ND._sua(lambda d: d["nhom_vai_tro"][vh].update(quyen={k: "toan" for k in ND.CHUC_NANG if k not in ND.KHONG_MAC_DINH}))
    assert ND.khoi_tao_mac_dinh()["vanhanh"] == vh
    d = ND.doc()
    assert "ag-capnhatwin" not in d["nhom_vai_tro"][vh]["quyen"] and d["cuc_bo"]["nhom_vai_tro"] == [vh]
