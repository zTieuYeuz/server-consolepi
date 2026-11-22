# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""2.0.10 GD3: CHUYEN DU LIEU 2.0.9 -> kho nguoi dung moi. Dung chung cho migration so 2 (core/dichuyen.py) va LUOI AN TOAN luc khoi dong (app.py).
Idempotent. KHONG sua/xoa rbac.json (ban sao luu va ha cap can no). Lam 3 viec:
  1. rbac.json -> nguoi-dung.json: tai khoan he thong root / uid 1000 / thanh vien sudo-wheel-admin = user 'linux' goc + Super Admin; ten trong rbac.json:
     quan_tri -> Super Admin, van_hanh -> nhom 'Van hanh (2.0.9)', chi_xem -> nhom 'Chi xem (2.0.9)'. Hai nhom tao san duoc tao. MFA: user chuyen tu rbac.json BI EP cai MFA o lan dang nhap dau sau nang cap (anh duyet 19/11); tai khoan goc (root/uid 1000/sudo) KHONG bi ep.
  2. phien.json: danh sach thiet bi (KHONG mat khau) sao chep MOT LAN sang data/phien/<uid>.json (0600, thu muc 0700) cua MOI user vua chuyen (anh duyet cau 13 B).
  3. phien.json ghi lai nguyen tu da BO moi truong 'mat_khau' (anh duyet cau 12: bo het mat khau cu, khong giu kho mat khau cu).
Dau 'phien/.da-chuyen' ghi sau cung: co dau thi lan sau khong sao chep lai (user tao sau do khong nhan danh sach cu)."""
import contextlib
import copy
import json
import os
import time

from consolesystem.core import nguoidung as ND
from consolesystem.core.store import ghi_json, ghi_nguyen_tu

VAI_TRO_CU = ("quan_tri", "van_hanh", "chi_xem")
NHOM_SUDO = ("sudo", "wheel", "admin")
DAU_DA_CHUYEN = ".da-chuyen"


def thu_muc_du_lieu(root):
    """root = thu muc goc du lieu. Bo cuc moi (co .bo-cuc-moi): root/data; bo cuc cu: chinh root."""
    return os.path.join(root, "data") if os.path.exists(os.path.join(root, ".bo-cuc-moi")) else root


def duong_kho(root):
    du_lieu = thu_muc_du_lieu(root)
    moi = du_lieu != root
    return os.path.join(du_lieu, "nguoi-dung.json"), (os.path.join(root, "secrets", "nguoi-dung.key") if moi else os.path.join(du_lieu, "nguoi-dung.key"))


def nguoi_he_thong():
    """(ten_uid_1000 | None, [thanh vien nhom sudo/wheel/admin]). Tach rieng de test thay the."""
    import grp
    import pwd
    u1000 = next((p.pw_name for p in pwd.getpwall() if p.pw_uid == 1000), None)
    sudo = []
    for g in NHOM_SUDO:
        with contextlib.suppress(KeyError):
            sudo += list(grp.getgrnam(g).gr_mem)
    return u1000, sudo


def _doc_json(duong, mac_dinh):
    try:
        with open(duong, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return mac_dinh


def _ghi_nhat_ky(root, **kv):
    from consolesystem.core import dichuyen
    dichuyen._nhat_ky(root, viec="chuyen-nguoi-dung", **kv)


def _bo_mat_khau(p):
    return {k: copy.deepcopy(v) for k, v in p.items() if k != "mat_khau"}


def chuyen(root):
    """Chay (hoac chay lai) phep chuyen tren thu muc du lieu goc `root`. Tra dict tom tat. Loi I/O/kho hong bay ra de nguoi goi xu ly (migration: tra du lieu ve cu)."""
    du_lieu = thu_muc_du_lieu(root)
    file_nd, file_khoa = duong_kho(root)
    tt = {"user_moi": 0, "bo_qua": [], "trung_ten": [], "khong_con_linux": [], "phien_sao_chep": 0, "mat_khau_bo": 0}
    with ND.kho_tai(file_nd, file_khoa):
        if ND.kho_hong():
            raise ND.LoiNguoiDung("Kho người dùng hiện có bị hỏng, dừng chuyển dữ liệu (không ghi đè).")
        co_kho = os.path.exists(file_nd)
        if not co_kho:
            _tao_kho_tu_rbac(du_lieu, tt, root)
        ds_uid = [uid for uid in ND.doc()["nguoi_dung"]]
        _chuyen_phien(du_lieu, ds_uid, tt, root)
    return tt


def _tao_kho_tu_rbac(du_lieu, tt, root):
    rid = ND.khoi_tao_mac_dinh()
    u1000, sudo = nguoi_he_thong()
    rbac = _doc_json(os.path.join(du_lieu, "rbac.json"), {}).get("nguoi_dung") or {}
    goc = ["root"] + ([u1000] if u1000 else []) + list(sudo)
    da = set()
    for ten in dict.fromkeys(goc):                       # tai khoan he thong: goc + Super Admin (luon vao duoc bang PAM, duong cuu ho)
        try:
            ND.tao_user(ten, "linux", mfa_bat_buoc=False, goc=True, super_admin=True)
            da.add(ten.casefold())
            tt["user_moi"] += 1
        except ND.LoiNguoiDung as e:
            tt["bo_qua"].append([ten, str(e)])
    # N1 (kiểm thử): ten chi khac hoa/thuong ('qvh' va 'QVH') la MOT tai khoan trong kho moi (tim ten khong phan biet hoa thuong) -> KHONG gop im lang:
    # chon ban ghi co ten khop dung tai khoan Linux that, neu khong thi ban co vai tro CAO NHAT (khong ai mat quyen), roi GHI vao ket qua + nhat ky.
    muc = {v: i for i, v in enumerate(reversed(VAI_TRO_CU))}              # quan_tri 2 > van_hanh 1 > chi_xem 0
    nhom = {}
    for ten, b in sorted(rbac.items()):
        if isinstance(b, dict) and ten.casefold() not in da:
            nhom.setdefault(str(ten).casefold(), []).append((ten, b))
    for _k, ds in nhom.items():
        if len(ds) > 1:
            ds.sort(key=lambda x: (not ND._ten_linux_ton_tai(x[0]), -muc.get(x[1].get("vai_tro"), -1), x[0]))
            tt["trung_ten"].append({"giu": str(ds[0][0])[:40], "vai_tro_giu": ds[0][1].get("vai_tro"), "bo": [[str(t)[:40], b.get("vai_tro")] for t, b in ds[1:]]})
            ds[:] = ds[:1]
    for ds in nhom.values():
        ten, b = ds[0]
        vt = b.get("vai_tro")
        if vt not in VAI_TRO_CU:
            tt["bo_qua"].append([str(ten)[:40], "vai tro la"])
            continue
        try:
            uid = ND.tao_user(ten, "linux", mfa_bat_buoc=True, super_admin=(vt == "quan_tri"),
                              nhom_vai_tro=[rid["vanhanh"]] if vt == "van_hanh" else [rid["chixem"]] if vt == "chi_xem" else [])
            da.add(ten.casefold())
            tt["user_moi"] += 1
            if not ND._ten_linux_ton_tai(ten):                       # N2 (kiểm thử): tai khoan da bi xoa khoi Linux khong duoc thanh nguoi dung HOAT DONG
                if vt != "quan_tri":                                  # Super Admin khong chan tu dong (khong bao gio lam mat Super Admin cuoi); van duoc liet ke de admin xu ly
                    ND.chan(uid)
                tt["khong_con_linux"].append(str(ten)[:40])
        except ND.LoiNguoiDung as e:
            tt["bo_qua"].append([str(ten)[:40], str(e)])
    _ghi_nhat_ky(root, buoc="rbac->nguoi-dung", **{k: tt[k] for k in ("user_moi", "bo_qua", "trung_ten", "khong_con_linux")})


def _chuyen_phien(du_lieu, ds_uid, tt, root):
    thu = os.path.join(du_lieu, "phien")
    dau = os.path.join(thu, DAU_DA_CHUYEN)
    if os.path.exists(dau):
        return
    file_phien = os.path.join(du_lieu, "phien.json")
    d = _doc_json(file_phien, None)
    if isinstance(d, dict) and isinstance(d.get("phien"), list):
        sach = dict(d)
        sach["phien"] = [_bo_mat_khau(p) for p in d["phien"] if isinstance(p, dict)]
        tt["mat_khau_bo"] = sum(1 for p in d["phien"] if isinstance(p, dict) and p.get("mat_khau"))
        os.makedirs(thu, mode=0o700, exist_ok=True)
        os.chmod(thu, 0o700)
        for uid in ds_uid:
            f = os.path.join(thu, uid + ".json")
            if not os.path.exists(f):
                ghi_json(f, sach, mode=0o600, ensure_ascii=False, indent=1)
                tt["phien_sao_chep"] += 1
        if tt["mat_khau_bo"] or any("mat_khau" in p for p in d["phien"] if isinstance(p, dict)):
            ghi_json(file_phien, sach, mode=0o600, ensure_ascii=False, indent=1)       # nguyen tu: bo moi 'mat_khau'
    os.makedirs(thu, mode=0o700, exist_ok=True)
    ghi_nguyen_tu(dau, ("%d\n" % int(time.time())).encode(), mode=0o600)
    _ghi_nhat_ky(root, buoc="phien", phien_sao_chep=tt["phien_sao_chep"], mat_khau_bo=tt["mat_khau_bo"])


def can_chuyen(root):
    """True neu con rbac.json ma chua co nguoi-dung.json (luoi an toan luc khoi dong)."""
    du_lieu = thu_muc_du_lieu(root)
    file_nd, _ = duong_kho(root)
    return os.path.exists(os.path.join(du_lieu, "rbac.json")) and not os.path.exists(file_nd)


def huy_chuyen(root):
    """down cua migration 2: bo kho nguoi dung moi (rbac.json con nguyen). Khong xoa phien/ (danh sach da sao chep, mat khau da bi bo - khong khoi phuc duoc)."""
    file_nd, _ = duong_kho(root)
    with contextlib.suppress(FileNotFoundError):
        os.remove(file_nd)

