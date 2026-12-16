"""2.0.10 GD3: migration so 2 (rbac.json -> kho nguoi dung; phien.json bo mat khau + sao chep danh sach cho moi user), luoi an toan khoi dong, cuu ho. CHUA bat quyen moi."""
import json
import os
import stat
import subprocess
import sys

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))

from consolesystem.core import chuyen_nguoidung as CN  # noqa: E402
from consolesystem.core import dichuyen as DM  # noqa: E402
from consolesystem.core import nguoidung as ND  # noqa: E402

BI_MAT_CU = "MAT-KHAU-CU-PHAI-BIEN-MAT"
RBAC = {"nguoi_dung": {"ql": {"vai_tro": "quan_tri", "luc": 1}, "vh1": {"vai_tro": "van_hanh", "luc": 1}, "xem1": {"vai_tro": "chi_xem", "luc": 1},
                       "pi": {"vai_tro": "van_hanh", "luc": 1}, "Ma.Con": {"vai_tro": "chi_xem", "luc": 1}, "ten sai!": {"vai_tro": "van_hanh", "luc": 1},
                       "la": {"vai_tro": "khac", "luc": 1}}}
PHIEN = {"phien": [{"ma": "sw1", "ten": "Switch 1", "loai": "ssh", "host": "10.0.0.1", "port": 22, "user": "admin", "mat_khau": BI_MAT_CU, "nhom": "Lab"},
                   {"ma": "sw2", "ten": "Switch 2", "loai": "telnet", "host": "10.0.0.2", "port": 23, "user": "cisco", "mat_khau": BI_MAT_CU + "2"},
                   {"ma": "sr1", "ten": "COM", "loai": "serial", "cong": "ttyUSB0", "baud": 9600}], "nhom_ds": ["Lab", "Trong"]}


@pytest.fixture(autouse=True)
def he_thong(monkeypatch):
    monkeypatch.setattr(CN, "nguoi_he_thong", lambda: ("pi", ["admin2", "pi"]))
    ND._CACHE.update(khoa=None, doc=None)


def _dung(tmp_path, moi=True, rbac=RBAC, phien=PHIEN):
    root = tmp_path / ("moi" if moi else "cu")
    du = root / "data" if moi else root
    du.mkdir(parents=True)
    if moi:
        (root / ".bo-cuc-moi").write_text("")
        (root / "secrets").mkdir()
    if rbac is not None:
        (du / "rbac.json").write_text(json.dumps(rbac))
    if phien is not None:
        (du / "phien.json").write_text(json.dumps(phien))
    return str(root), str(du)


def _store(root):
    f, k = CN.duong_kho(root)
    with ND.kho_tai(f, k):
        return ND.doc()


def _theo_ten(d, ten):
    return next(u for u in d["nguoi_dung"].values() if u["ten"] == ten)


@pytest.mark.parametrize("moi", [True, False])
def test_chuyen_dung_nguoi_dung_nhom_phien_va_khong_con_mat_khau(tmp_path, moi):
    root, du = _dung(tmp_path, moi)
    rbac_truoc = open(os.path.join(du, "rbac.json"), "rb").read()
    tt = CN.chuyen(root)
    d = _store(root)
    ten = {u["ten"]: u for u in d["nguoi_dung"].values()}
    assert set(ten) == {"root", "pi", "admin2", "ql", "vh1", "xem1", "Ma.Con"}                  # 'ten sai!' va vai tro la bi bo qua, 'pi' khong trung
    assert {b[0] for b in tt["bo_qua"]} == {"ten sai!", "la"}
    for g in ("root", "pi", "admin2"):
        assert ten[g]["goc"] and ten[g]["super_admin"] and ten[g]["loai"] == "linux" and ten[g]["mfa"]["bat_buoc"]          # 2.0.15: tai khoan goc bi ep MFA (khong can ma ghi danh, khong bi khoa ngoai)
    assert ten["ql"]["super_admin"] and not ten["ql"]["goc"]
    nhom = {r["tao_san"]: rid for rid, r in d["nhom_vai_tro"].items()}
    assert ten["vh1"]["nhom_vai_tro"] == [nhom["vanhanh"]] and ten["xem1"]["nhom_vai_tro"] == [nhom["chixem"]] and ten["Ma.Con"]["nhom_vai_tro"] == [nhom["chixem"]]
    assert not ten["vh1"]["super_admin"]
    assert all(ten[x]["mfa"]["bat_buoc"] for x in ("ql", "vh1", "xem1", "Ma.Con"))                 # user chuyen tu 2.0.9 BI EP cai MFA o lan dang nhap dau
    assert open(os.path.join(du, "rbac.json"), "rb").read() == rbac_truoc                        # rbac.json KHONG bi sua (ha cap / luoi an toan)
    # phien.json: bo mat khau, giu danh sach; moi user co ban rieng
    p = json.load(open(os.path.join(du, "phien.json")))
    assert all("mat_khau" not in x for x in p["phien"]) and [x["ma"] for x in p["phien"]] == ["sw1", "sw2", "sr1"] and p["nhom_ds"] == ["Lab", "Trong"]
    assert tt["mat_khau_bo"] == 2 and tt["phien_sao_chep"] == 7
    for uid, u in d["nguoi_dung"].items():
        f = os.path.join(du, "phien", uid + ".json")
        rieng_u = json.load(open(f))
        assert [x["ma"] for x in rieng_u["phien"]] == ["sw1", "sw2", "sr1"] and all("mat_khau" not in x for x in rieng_u["phien"])
        assert stat.S_IMODE(os.stat(f).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(os.path.join(du, "phien")).st_mode) == 0o700
    for dirpath, _d, files in os.walk(root):                                                      # KHONG con mat khau o dau trong thu muc du lieu
        for fn in files:
            assert BI_MAT_CU.encode() not in open(os.path.join(dirpath, fn), "rb").read(), fn
    assert stat.S_IMODE(os.stat(CN.duong_kho(root)[0]).st_mode) == 0o600


def test_chay_lai_idempotent_khong_de_len_sua_cua_user_va_user_moi_khong_nhan_danh_sach_cu(tmp_path):
    root, du = _dung(tmp_path)
    CN.chuyen(root)
    f_nd = CN.duong_kho(root)[0]
    truoc = open(f_nd, "rb").read()
    uid_vh = next(k for k, u in _store(root)["nguoi_dung"].items() if u["ten"] == "vh1")
    f_vh = os.path.join(du, "phien", uid_vh + ".json")
    sua = {"phien": [{"ma": "rieng", "ten": "Cua toi", "loai": "ssh", "host": "9.9.9.9", "port": 22, "user": "u"}], "nhom_ds": []}
    json.dump(sua, open(f_vh, "w"))
    f = CN.duong_kho(root)
    with ND.kho_tai(*f):
        moi = ND.tao_user("nguoi.moi", "local", "mat-khau-thu-nghiem")
    tt = CN.chuyen(root)
    assert tt["user_moi"] == 0 and tt["phien_sao_chep"] == 0
    assert json.load(open(f_vh)) == sua                                                           # sua cua user khong bi de
    assert not os.path.exists(os.path.join(du, "phien", moi + ".json"))                           # user tao SAU khong nhan danh sach cu
    with ND.kho_tai(*f):
        assert ND.tim_theo_ten("nguoi.moi")[0] == moi
    assert open(f_nd, "rb").read() != truoc                                                       # (kho da them user moi, khong bi chuyen de len)
    assert not CN.can_chuyen(root)


def test_khong_co_phien_json_hoac_rbac_json(tmp_path):
    root, du = _dung(tmp_path, rbac=None, phien=None)
    tt = CN.chuyen(root)
    assert {u["ten"] for u in _store(root)["nguoi_dung"].values()} == {"root", "pi", "admin2"} and tt["phien_sao_chep"] == 0
    assert os.path.exists(os.path.join(du, "phien", CN.DAU_DA_CHUYEN)) and not os.path.exists(os.path.join(du, "phien.json"))


def test_kho_moi_hong_thi_dung_khong_dong_phien_json(tmp_path):
    root, du = _dung(tmp_path)
    f = CN.duong_kho(root)[0]
    open(f, "w").write("{hong")
    truoc = open(os.path.join(du, "phien.json"), "rb").read()
    with pytest.raises(ND.LoiNguoiDung):
        CN.chuyen(root)
    assert open(os.path.join(du, "phien.json"), "rb").read() == truoc and open(f).read() == "{hong"


# ------------------------------------------------------------------------------------------------ khung dichuyen
def _snapshot(root):
    kq = {}
    for dp, _d, fs in os.walk(root):
        for fn in fs:
            if fn in (".migrate.lock", "migrate.log") or dp.endswith("backups"):
                continue
            p = os.path.join(dp, fn)
            kq[os.path.relpath(p, root)] = open(p, "rb").read()
    return kq


def test_migration_so_2_chay_len_xuong_va_loi_giua_chung_tra_nguyen_trang(tmp_path, monkeypatch):
    root, du = _dung(tmp_path)
    DM._ghi_phien_ban(root, 1)
    truoc = _snapshot(root)
    # loi giua chung (lan chay THAT, khong phai chay thu): du lieu tra ve DUNG nhu cu, schema van 1
    goi = {"n": 0}
    goc = CN._chuyen_phien

    def hong(*a, **k):
        goi["n"] += 1
        if goi["n"] == 2:
            raise OSError("cat dien gia lap")
        return goc(*a, **k)
    monkeypatch.setattr(CN, "_chuyen_phien", hong)
    with pytest.raises(DM.LoiDichuyen):
        DM.chay(root, DM.MIGRATIONS)
    assert _snapshot(root) == truoc and DM.doc_phien_ban(root) == 1
    monkeypatch.setattr(CN, "_chuyen_phien", goc)
    # chay that thanh cong
    assert DM.chay(root, DM.MIGRATIONS) == 2
    assert os.path.exists(CN.duong_kho(root)[0]) and DM.doc_phien_ban(root) == 2
    assert DM.chay(root, DM.MIGRATIONS) == 2                                                      # chay lai: khong lam gi
    # down: bo kho moi, rbac.json con nguyen
    assert DM.hoan_tac(root, DM.MIGRATIONS, ve=1) == 1
    assert not os.path.exists(CN.duong_kho(root)[0]) and os.path.exists(os.path.join(du, "rbac.json"))
    assert json.load(open(os.path.join(du, "rbac.json"))) == RBAC


def test_ota_gia_lap_bang_dong_lenh_that_va_ha_cap_khoi_phuc_mo_duoc_2_0_9(tmp_path, monkeypatch):
    """OTA: hook thuc_te.migration chay `scripts/dichuyen.py chay` cua ban MOI tren thu muc du lieu that. Ha cap = khoi phuc ban sao luu truoc migrate -> 2.0.9 doc lai duoc."""
    root, du = _dung(tmp_path)
    DM._ghi_phien_ban(root, 1)
    truoc = _snapshot(root)
    r = subprocess.run([sys.executable, os.path.join(GOC, "src", "scripts", "dichuyen.py"), "chay", "--thu-muc", root], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-400:]
    assert "xong, phien ban du lieu: 2" in r.stdout and DM.doc_phien_ban(root) == 2
    d = _store(root)
    assert "root" in {u["ten"] for u in d["nguoi_dung"].values()}                                  # root luon la user goc (pwd that: khong can monkeypatch)
    sao = sorted(f for f in os.listdir(os.path.join(root, "backups")) if f.startswith("truoc-migrate-"))
    assert sao
    DM.khoi_phuc(root, os.path.join(root, "backups", sao[-1]))                                    # = ha cap ve 2.0.9 theo nangcap.py (khoi phuc ban sao luu)
    sau = _snapshot(root)
    for k in ("data/rbac.json", "data/phien.json"):
        assert sau[k] == truoc[k]                                                                  # mat khau cu va rbac.json tro lai y het
    assert "data/nguoi-dung.json" not in sau
    from consolesystem.core import rbac as RB                                                      # 2.0.9 doc lai duoc rbac.json
    monkeypatch.setattr(RB, "FILE", os.path.join(du, "rbac.json"))
    assert RB.vai_tro_cua("vh1", lambda u: False) == "van_hanh" and RB.vai_tro_cua("xem1", lambda u: False) == "chi_xem"


# ------------------------------------------------------------------------------------------------ luoi an toan khoi dong
def test_luoi_an_toan_khi_khoi_dong_app(tmp_path):
    root, du = _dung(tmp_path)
    assert CN.can_chuyen(root)
    code = ("import os,runpy,threading;os.chdir('src');threading.Thread.start=lambda self:None;"
            "runpy.run_path('src/app.py',run_name='dev')")
    env = dict(os.environ, CONSOLE_PI_DATA=root, CONSOLE_PI_LOG=str(tmp_path / "log"), PYTHONPATH=os.path.join(GOC, "src"))
    r = subprocess.run([sys.executable, "-c", code.replace("'src/app.py'", repr(os.path.join(GOC, "src", "app.py")))], cwd=GOC, env=env, capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, r.stderr[-600:]
    assert os.path.exists(CN.duong_kho(root)[0]) and not CN.can_chuyen(root)                       # app khoi dong da chuyen lai
    assert json.load(open(os.path.join(du, "phien.json")))["phien"][0].get("mat_khau") is None


# ------------------------------------------------------------------------------------------------ cuu ho
def _cuu_ho(root, *args, env=None):
    return subprocess.run([sys.executable, os.path.join(GOC, "src", "scripts", "nguoidung-cuu-ho.py"), "--thu-muc", root, *args], capture_output=True, text=True, timeout=60,
                          env=dict(os.environ, **(env or {})))


def test_cuu_ho_liet_ke_tat_mfa_mo_chan_dat_mat_khau_ve_mac_dinh(tmp_path):
    root, du = _dung(tmp_path)
    CN.chuyen(root)
    f = CN.duong_kho(root)
    with ND.kho_tai(*f):
        a = ND.tao_user("local.a", "local", "mat-khau-thu-nghiem", mfa_bat_buoc=True)
        bm, _ = ND.bat_dau_cai_mfa(a, ND.cap_ma_ghi_danh(a)[0])
        from consolesystem.core import totp as T
        ND.xac_nhan_cai_mfa(a, T.ma_tai_buoc(bm, T.buoc_hien_tai()), "", None)
        ND.chan(a)
        ver0 = ND.doc()["nguoi_dung"][a]["ver"]
    r = _cuu_ho(root, "--liet-ke")
    assert r.returncode == 0 and "local.a" in r.stdout and "chan" in r.stdout and "mfa=da-cai" in r.stdout and "root" in r.stdout and "super-admin" in r.stdout
    assert _cuu_ho(root, "--tat-mfa", "LOCAL.A").returncode == 0
    assert _cuu_ho(root, "--mo-chan", "local.a").returncode == 0
    r = _cuu_ho(root, "--dat-mat-khau", "local.a", env={"CS_MAT_KHAU_MOI": "mat-khau-moi-789"})
    assert r.returncode == 0 and "mat-khau-moi-789" not in r.stdout + r.stderr
    with ND.kho_tai(*f):
        u = ND.doc()["nguoi_dung"][a]
        assert u["trang_thai"] == "hoat_dong" and not u["mfa"]["da_cai"] and not u["mfa"]["bat_buoc"] and u["ver"] > ver0
        assert ND.xac_thuc("local.a", "mat-khau-moi-789") == a and ND.xac_thuc("local.a", "mat-khau-thu-nghiem") is None
    assert _cuu_ho(root, "--dat-mat-khau", "root", env={"CS_MAT_KHAU_MOI": "x" * 10}).returncode == 1       # tai khoan he thong: khong doi o day
    assert _cuu_ho(root, "--tat-mfa", "khong.co").returncode == 1
    log = open(os.path.join(root, "migrate.log"), encoding="utf-8").read()
    assert "tat-mfa" in log and "mo-chan" in log and "dat-mat-khau" in log and "mat-khau-moi-789" not in log
    assert _cuu_ho(root, "--ve-mac-dinh").returncode == 0
    assert not os.path.exists(f[0]) and not os.path.exists(os.path.join(du, "rbac.json")) and not CN.can_chuyen(root)    # khong bi chuyen lai tu rbac.json


def test_cuu_ho_kho_hong_van_liet_ke_duoc_thong_bao(tmp_path):
    root, du = _dung(tmp_path)
    CN.chuyen(root)
    open(CN.duong_kho(root)[0], "w").write("{hong")
    r = _cuu_ho(root, "--liet-ke")
    assert r.returncode == 1 and "KHO HONG" in r.stdout
    assert _cuu_ho(root, "--ve-mac-dinh").returncode == 0 and not os.path.exists(CN.duong_kho(root)[0])


def test_rbac_reset_giu_cach_goi_xoa_ca_hai_tep(tmp_path):
    root, du = _dung(tmp_path)
    CN.chuyen(root)
    r = subprocess.run([sys.executable, os.path.join(GOC, "src", "scripts", "rbac-reset.py")], capture_output=True, text=True, timeout=60, env=dict(os.environ, CONSOLE_PI_DATA=root))
    assert r.returncode == 0, r.stderr
    assert not os.path.exists(os.path.join(du, "rbac.json")) and not os.path.exists(os.path.join(du, "nguoi-dung.json")) and not CN.can_chuyen(root)
    assert os.path.exists(os.path.join(du, "phien.json"))                                           # khong dong toi du lieu khac


# ---------------------------------------------------------------- kiểm thử N1 (trung ten hoa/thuong), N2 (khong con trong Linux)
def test_n1_trung_ten_hoa_thuong_khong_gop_im_lang_va_khong_mat_quyen(tmp_path, monkeypatch):
    monkeypatch.setattr(ND, "_ten_linux_ton_tai", lambda t: t in ("qvh", "Khac"))
    root, du = _dung(tmp_path, True, rbac={"nguoi_dung": {"qvh": {"vai_tro": "van_hanh"}, "QVH": {"vai_tro": "chi_xem"},
                                                         "Nam": {"vai_tro": "chi_xem"}, "nam": {"vai_tro": "van_hanh"}}})
    tt = CN.chuyen(root)
    d = _store(root)
    ten = {u["ten"]: u for u in d["nguoi_dung"].values()}
    nhom = {r["tao_san"]: rid for rid, r in d["nhom_vai_tro"].items()}
    assert "qvh" in ten and "QVH" not in ten and ten["qvh"]["nhom_vai_tro"] == [nhom["vanhanh"]]       # giu ban co tai khoan Linux that, nguoi that khong mat Van hanh
    assert "nam" in ten and "Nam" not in ten and ten["nam"]["nhom_vai_tro"] == [nhom["vanhanh"]]       # khong ai khop Linux: giu vai tro CAO hon
    giu = {x["giu"]: x for x in tt["trung_ten"]}
    assert set(giu) == {"qvh", "nam"} and giu["qvh"]["bo"] == [["QVH", "chi_xem"]]                       # BAO trong ket qua (va nhat ky)


def test_n2_user_da_xoa_khoi_linux_khong_thanh_hoat_dong(tmp_path, monkeypatch):
    monkeypatch.setattr(ND, "_ten_linux_ton_tai", lambda t: t != "ma")
    root, du = _dung(tmp_path, True, rbac={"nguoi_dung": {"ma": {"vai_tro": "van_hanh"}, "con": {"vai_tro": "van_hanh"}}})
    tt = CN.chuyen(root)
    d = _store(root)
    assert _theo_ten(d, "ma")["trang_thai"] == "chan" and _theo_ten(d, "con")["trang_thai"] == "hoat_dong"
    assert tt["khong_con_linux"] == ["ma"]
