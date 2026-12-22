# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""KHO NGUOI DUNG 2.0.10 (giai doan 1: nen du lieu, CHUA noi vao dang nhap/cong quyen).
Mot tep data/nguoi-dung.json (0600, ghi nguyen tu) gom: nguoi dung, nhom nguoi dung (thanh vien luu MOT chieu), nhom vai tro (ma tran quyen theo chuc nang).
Quyen hieu luc cua user cho chuc nang F = muc CAO NHAT trong moi nhom vai tro cua ho (gan truc tiep + qua moi nhom nguoi dung); thieu = "khong".
Mat khau local: scrypt (tham so luu kem ban ghi, tang duoc ve sau). Bi mat MFA: AES-256-GCM bang khoa secrets/nguoi-dung.key, gan voi uid (AAD).
Moi ham ghi di qua _sua() (khoa + doc-sua-ghi nguyen tu); kho hong -> tu choi ghi (khong de de len), doc thi coi nhu rong (root/sudo van vao duoc: xem web/auth)."""
import base64
import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from consolesystem.core import chongdoan as CD
from consolesystem.core import duongdan as DD
from consolesystem.core import totp as TOTP
from consolesystem.core.store import ghi_json, ghi_nguyen_tu

FILE = DD.FILE_NGUOI_DUNG
FILE_KHOA = DD.FILE_KHOA_NGUOI_DUNG

MUC = ("khong", "xem", "toan")
THU_TU = {m: i for i, m in enumerate(MUC)}
# id chuc nang -> so muc (2 = khong/toan, 3 = khong/xem/toan). Nguon: thiet ke 2.0.10 muc 2.1. Giai doan 2 (core/phan_quyen) lay bang route theo id nay.
CHUC_NANG = {
    "thiet-bi-mang": 2, "may-tram": 3, "ag-winget": 3, "ag-kho": 3, "ag-kichban": 3, "ag-dot": 3, "ag-lichsu": 3, "ho-tro-tu-xa": 2, "cau-hinh-profile": 2,
    "uem-quan-tri": 2, "ag-capnhatwin": 2, "cong-cu-mang": 2, "cai-windows": 2, "cai-phan-mem-lan": 2, "kho-luu-tru": 2, "ket-noi-console": 2, "nhat-ky": 3, "cai-dat-chung": 3,
    "giam-sat": 2, "wazuh": 3, "camera": 2, "zabbix": 2,
}
# Chuc nang KHONG vao nhom tao san ("Van hanh") ke ca Quan tri: phai duoc Super Admin tick tung nhom (Giam sat = Uptime Kuma, vao la toan quyen, giu ca khoa gui canh bao)
KHONG_MAC_DINH = ("ag-capnhatwin", "giam-sat", "wazuh", "camera", "zabbix")
TUY_CHON = ("thiet-bi-mang.serial", "thiet-bi-mang.remote-file", "thiet-bi-mang.serial-may-khach", "may-tram.quan-ly-agent")       # o tick trong nhom vai tro (mac dinh TAT): "Gom cong console (serial)"
LOAI = ("local", "linux", "azure")
MAU_TEN = re.compile(r"[a-z0-9._@-]{3,64}")                      # tai khoan local (do Console tao)
MAU_TEN_LINUX = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.@-]{0,63}")   # ten tai khoan he dieu hanh (PAM): giu nguyen hoa/thuong, 1-64 ky tu (vd "pi")
MK_TOI_THIEU, MK_TOI_DA = 8, 256
SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1}              # chi phi tren Pi CHUA DO (may dev ~0,08 s); doi tham so = chi can tang n, ban ghi cu van kiem duoc
TEN_VH, TEN_CX = "Vận hành (2.0.9)", "Chỉ xem (2.0.9)"

_KHOA = threading.RLock()
_CACHE = {"khoa": None, "doc": None}


class LoiNguoiDung(Exception):
    """Loi nghiep vu co thong bao tieng Viet hien duoc cho nguoi dung (khong chua bi mat)."""


# ------------------------------------------------------------------------------------------------- doc / ghi kho
@contextlib.contextmanager
def kho_tai(file, file_khoa):
    """Tam thoi tro kho sang tep khac (migration chay tren ban sao / thu muc du lieu chi dinh, cuu ho). Giu khoa trong suot; tra lai nguyen trang khi xong."""
    global FILE, FILE_KHOA
    with _KHOA:
        cu = (FILE, FILE_KHOA, _CACHE["khoa"], _CACHE["doc"])
        FILE, FILE_KHOA = file, file_khoa
        _CACHE["khoa"] = _CACHE["doc"] = None
        try:
            yield
        finally:
            FILE, FILE_KHOA, _CACHE["khoa"], _CACHE["doc"] = cu


def _trong():
    return {"v": 1, "nguoi_dung": {}, "nhom_nguoi_dung": {}, "nhom_vai_tro": {}, "cuc_bo": {"nhom_vai_tro": []}}


def _hop_le(d):
    return isinstance(d, dict) and d.get("v") == 1 and all(isinstance(d.get(k), dict) for k in ("nguoi_dung", "nhom_nguoi_dung", "nhom_vai_tro"))


def _doc_tho():
    """(doc, hong). Khong co tep = (rong, False); tep hong/sai dinh dang = (rong, True)."""
    try:
        st = os.stat(FILE)
    except FileNotFoundError:
        return _trong(), False
    khoa = (FILE, st.st_mtime_ns, st.st_size, st.st_ino)
    if _CACHE["khoa"] == khoa:
        return json.loads(json.dumps(_CACHE["doc"])), False
    try:
        with open(FILE, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return _trong(), True
    if not _hop_le(d):
        return _trong(), True
    _CACHE["khoa"], _CACHE["doc"] = khoa, d
    return json.loads(json.dumps(d)), False


def doc():
    """Ban sao kho de DOC (kho hong -> rong). Sua ban sao khong anh huong kho."""
    with _KHOA:
        return _doc_tho()[0]


def kho_hong():
    with _KHOA:
        return _doc_tho()[1]


def _sua(fn):
    """Doc-sua-ghi nguyen tu duoi khoa. fn(d) sua d tai cho, co the tra gia tri. Kho hong -> LoiNguoiDung (khong de de len)."""
    from consolesystem.core import giamsat as GS         # tre: giamsat khong duoc keo vong import
    from consolesystem.core import wazuh as WZ
    from consolesystem.core import frigate as FG
    from consolesystem.core import zabbix_quyen as ZQ
    with _KHOA:
        d, hong = _doc_tho()
        if hong:
            raise LoiNguoiDung("Kho người dùng bị hỏng, không ghi thêm để tránh mất dữ liệu (dùng scripts/nguoidung-cuu-ho.py).")
        try:
            truoc = GS.nguoi_vao_duoc(d) if GS.dang_bat() else None      # ai dang vao duoc Giam sat truoc khi sua
        except Exception:                                                # loi o day khong duoc chan viec sua nguoi dung
            truoc = None
            GS.thu_quyen()                                               # khong biet ai dang vao: cat het cho chac
        try:
            truoc_wz = WZ.nguoi_vao_duoc(d) if WZ.dang_bat() else None
        except Exception:
            truoc_wz = None
            WZ.thu_quyen()
        try:
            truoc_fg = FG.nguoi_vao_duoc(d) if FG.dang_bat() else None
        except Exception:
            truoc_fg = False                                             # khong biet: cat het SAU khi ghi
        try:
            truoc_zb = ZQ.nguoi_vao_duoc(d) if ZQ.dang_bat() else None
        except Exception:
            truoc_zb = False
        kq = fn(d)
        if not _hop_le(d):
            raise LoiNguoiDung("Dữ liệu người dùng không hợp lệ.")
        ghi_json(FILE, d, mode=0o600, ensure_ascii=False, indent=1, sort_keys=True)
        _CACHE["khoa"] = None
        if truoc_wz is not None:
            try:
                WZ.sau_khi_doi_nguoi_dung(truoc_wz, WZ.nguoi_vao_duoc(d))
            except Exception:
                WZ.thu_quyen()
        if truoc_fg is False:
            FG.thu_quyen()
        elif truoc_fg is not None:
            try:
                FG.sau_khi_doi_nguoi_dung(truoc_fg, FG.nguoi_vao_duoc(d))
            except Exception:
                FG.thu_quyen()
        if truoc_zb is False:
            ZQ.thu_quyen()
        elif truoc_zb is not None:
            try:
                ZQ.sau_khi_doi_nguoi_dung(truoc_zb, ZQ.nguoi_vao_duoc(d))
            except Exception:
                ZQ.thu_quyen()
        if truoc is not None:
            try:
                GS.sau_khi_doi_nguoi_dung(truoc, GS.nguoi_vao_duoc(d))     # thu quyen/khoa/xoa/doi mat khau -> khoi dong lai Kuma (cat socket dang mo)
            except Exception:
                GS.thu_quyen()                                         # khong tinh duoc ai mat quyen: cat het cho chac
        return kq


def _id():
    return secrets.token_hex(6)


# ------------------------------------------------------------------------------------------------- mat khau
def _bam(mk, muoi, n, r, p):
    return hashlib.scrypt(mk.encode("utf-8"), salt=muoi, n=n, r=r, p=p, maxmem=128 * 1024 * 1024, dklen=32)


def tao_ban_ghi_mat_khau(mk):
    if not isinstance(mk, str) or not (MK_TOI_THIEU <= len(mk) <= MK_TOI_DA):
        raise LoiNguoiDung("Mật khẩu phải dài %d-%d ký tự." % (MK_TOI_THIEU, MK_TOI_DA))
    muoi = secrets.token_bytes(16)
    return dict(kdf="scrypt", **SCRYPT, muoi=base64.b64encode(muoi).decode(), bam=base64.b64encode(_bam(mk, muoi, **SCRYPT)).decode())


_GIA = tao_ban_ghi_mat_khau("mat-khau-gia-de-do-thoi-gian")


def kiem_mat_khau(ban_ghi, mk):
    """So khop mat khau voi ban ghi scrypt (hang so thoi gian). Ban ghi None/hong -> van tinh bam gia roi tra False (khong lo 'khong co user')."""
    try:
        br = ban_ghi if isinstance(ban_ghi, dict) and ban_ghi.get("kdf") == "scrypt" else _GIA
        muoi, mong = base64.b64decode(br["muoi"]), base64.b64decode(br["bam"])
        thuc = _bam(mk if isinstance(mk, str) and len(mk) <= 1024 else "", muoi, int(br["n"]), int(br["r"]), int(br["p"]))
        return hmac.compare_digest(thuc, mong) and br is ban_ghi
    except (KeyError, ValueError, TypeError, MemoryError):
        return False


# ------------------------------------------------------------------------------------------------- nhom vai tro
def _chuan_quyen(quyen):
    kq = {}
    for cn, m in (quyen or {}).items():
        if cn not in CHUC_NANG:
            raise LoiNguoiDung("Chức năng không tồn tại: %s" % str(cn)[:40])
        if m not in MUC or (CHUC_NANG[cn] == 2 and m == "xem"):
            raise LoiNguoiDung("Mức quyền không hợp lệ cho %s." % cn)
        if m != "khong":
            kq[cn] = m
    return kq


def _chuan_tuy_chon(tc):
    kq = {}
    for k, v in (tc or {}).items():
        if k not in TUY_CHON:
            raise LoiNguoiDung("Tùy chọn không tồn tại: %s" % str(k)[:40])
        if v:
            kq[k] = True
    return kq


def _chuan_camera(ds):
    """Danh sach ma camera Frigate duoc xem (nhom vai tro). Chi kiem dang ten; camera khong con trong Frigate thi khong mo duoc gi."""
    from consolesystem.core import frigate as FG
    if ds is None:
        return []
    if not isinstance(ds, list) or len(ds) > FG.CAM_TOI_DA or not all(isinstance(c, str) and FG.MAU_CAM.fullmatch(c) for c in ds):
        raise LoiNguoiDung("Danh sách camera không hợp lệ.")
    return sorted(set(ds))


def _chuan_zabbix(ds):
    """Danh sach MA nhom may Zabbix duoc xem (nhom vai tro). Luu theo ma (so), khong theo ten: nhom da xoa thi bi bo luc doc (zabbix_hieu_luc)."""
    from consolesystem.core import zabbix_quyen as ZQ
    if ds is None:
        return []
    if not isinstance(ds, list) or len(ds) > ZQ.NHOM_TOI_DA or not all(isinstance(c, str) and ZQ.MAU_NHOM.fullmatch(c) for c in ds):
        raise LoiNguoiDung("Danh sách nhóm máy Zabbix không hợp lệ.")
    return sorted(set(ds), key=int)


def quyen_mau(loai):
    """Noi dung hai nhom tao san (thiet ke muc 3.2). 'vanhanh' = moi chuc nang toan; 'chixem' = chuc nang 3 muc 'xem', 2 muc 'khong'."""
    if loai == "vanhanh":
        # "Cap nhat Windows" mac dinh chi quan tri: khong vao nhom tao san va quyen mau cua man hinh cuc bo
        return {cn: "toan" for cn in CHUC_NANG if cn not in KHONG_MAC_DINH}
    return {cn: "xem" for cn, so in CHUC_NANG.items() if so == 3 and cn not in KHONG_MAC_DINH}     # wazuh (log nhay cam) khong vao nhom chi xem tao san


def khoi_tao_mac_dinh():
    """Tao hai nhom quyen tao san neu chua co (idempotent). Tra {'vanhanh': rid, 'chixem': rid}."""
    def f(d):
        kq = {}
        for khoa, ten, loai in (("vanhanh", TEN_VH, "vanhanh"), ("chixem", TEN_CX, "chixem")):
            cu = next((r for r, g in d["nhom_vai_tro"].items() if g.get("tao_san") == khoa), None)
            if cu is None:
                cu = _id()
                d["nhom_vai_tro"][cu] = {"ten": ten, "mo_ta": "Tạo sẵn: tái hiện quyền 2.0.9", "tao_san": khoa, "quyen": quyen_mau(loai), "tuy_chon": {}}
            kq[khoa] = cu
        if not (d.get("cuc_bo") or {}).get("nhom_vai_tro"):
            d["cuc_bo"] = {"nhom_vai_tro": [kq["vanhanh"]]}           # man hinh cuc bo tren Pi mac dinh = "Van hanh (2.0.9)" nhu LOCAL_MAC_DINH cu
        return kq
    return _sua(f)


def tao_nhom_vai_tro(ten, mo_ta="", quyen=None, tuy_chon=None, camera=None, zabbix=None):
    ten = _ten_nhom(ten)
    q = _chuan_quyen(quyen)
    tc = _chuan_tuy_chon(tuy_chon)
    cam = _chuan_camera(camera)
    zb = _chuan_zabbix(zabbix)

    def f(d):
        _khong_trung_ten(d["nhom_vai_tro"], ten, "nhóm vai trò")
        rid = _id()
        d["nhom_vai_tro"][rid] = {"ten": ten, "mo_ta": str(mo_ta or "")[:200], "tao_san": False, "quyen": q, "tuy_chon": tc, "camera": cam, "zabbix": zb}
        return rid
    return _sua(f)


def sua_nhom_vai_tro(rid, ten=None, mo_ta=None, quyen=None, tuy_chon=None, camera=None, zabbix=None):
    def f(d):
        g = d["nhom_vai_tro"].get(rid)
        if not g:
            raise LoiNguoiDung("Không có nhóm vai trò này.")
        if ten is not None:
            t = _ten_nhom(ten)
            _khong_trung_ten(d["nhom_vai_tro"], t, "nhóm vai trò", bo_qua=rid)
            g["ten"] = t
        if mo_ta is not None:
            g["mo_ta"] = str(mo_ta)[:200]
        if quyen is not None:
            g["quyen"] = _chuan_quyen(quyen)
        if tuy_chon is not None:
            g["tuy_chon"] = _chuan_tuy_chon(tuy_chon)
        if camera is not None:
            g["camera"] = _chuan_camera(camera)
        if zabbix is not None:
            g["zabbix"] = _chuan_zabbix(zabbix)
    _sua(f)


def quen_nhom_zabbix():
    """CSDL Zabbix tao MOI: ma nhom may danh so lai tu dau, tick cu se tro nham sang nhom khac -> bo het tick."""
    if any(g.get("zabbix") for g in doc()["nhom_vai_tro"].values()):
        def f(d):
            for g in d["nhom_vai_tro"].values():
                g["zabbix"] = []
        _sua(f)


def xoa_nhom_vai_tro(rid):
    def f(d):
        g = d["nhom_vai_tro"].get(rid)
        if not g:
            raise LoiNguoiDung("Không có nhóm vai trò này.")
        if g.get("tao_san"):
            raise LoiNguoiDung("Nhóm tạo sẵn không xóa được.")
        del d["nhom_vai_tro"][rid]
        for u in d["nguoi_dung"].values():
            if rid in u["nhom_vai_tro"]:
                u["nhom_vai_tro"].remove(rid)
        for n in d["nhom_nguoi_dung"].values():
            if rid in n["nhom_vai_tro"]:
                n["nhom_vai_tro"].remove(rid)
    _sua(f)


def _ten_nhom(ten):
    t = " ".join(str(ten or "").split())
    if not (1 <= len(t) <= 64):
        raise LoiNguoiDung("Tên nhóm dài 1-64 ký tự.")
    return t


def _khong_trung_ten(tap, ten, nhan, bo_qua=None):
    if any(k != bo_qua and g.get("ten", "").casefold() == ten.casefold() for k, g in tap.items()):
        raise LoiNguoiDung("Đã có %s tên này." % nhan)


# ------------------------------------------------------------------------------------------------- nguoi dung
def _chuan_ten_user(ten, loai="local"):
    t = str(ten or "").strip()
    if loai == "linux":
        if not MAU_TEN_LINUX.fullmatch(t):
            raise LoiNguoiDung("Tên tài khoản hệ thống không hợp lệ.")
        return t
    t = t.lower()
    if not MAU_TEN.fullmatch(t):
        raise LoiNguoiDung("Tên đăng nhập dài 3-64 ký tự: chữ thường, số, . _ @ -")
    return t


def _ten_linux_ton_tai(ten):
    import pwd
    try:
        pwd.getpwnam(ten)
        return True
    except KeyError:
        return False


def tim_theo_ten(ten, d=None):
    """(uid, ban_ghi) hoac (None, None). Khong phan biet hoa thuong."""
    t = str(ten or "").strip().casefold()
    for uid, u in (d or doc())["nguoi_dung"].items():
        if u["ten"].casefold() == t:
            return uid, u
    return None, None


def tao_user(ten, loai="local", mat_khau=None, mfa_bat_buoc=True, nhom_vai_tro=(), goc=False, super_admin=False):
    if loai == "azure":
        raise LoiNguoiDung("Đăng nhập Azure có ở phiên bản kế tiếp.")
    if loai not in ("local", "linux"):
        raise LoiNguoiDung("Loại tài khoản không hợp lệ.")
    t = _chuan_ten_user(ten, loai)
    if loai == "local":
        if t == "root" or _ten_linux_ton_tai(t):
            raise LoiNguoiDung("Tên này trùng tài khoản hệ thống, hãy chọn tên khác.")
        mk = tao_ban_ghi_mat_khau(mat_khau)
    else:
        mk = None
    nvt = list(dict.fromkeys(nhom_vai_tro or ()))

    def f(d):
        if tim_theo_ten(t, d)[0]:
            raise LoiNguoiDung("Tên đăng nhập đã tồn tại.")
        for r in nvt:
            if r not in d["nhom_vai_tro"]:
                raise LoiNguoiDung("Nhóm vai trò không tồn tại.")
        uid = _id()
        d["nguoi_dung"][uid] = {"ten": t, "loai": loai, "mat_khau": mk, "trang_thai": "hoat_dong", "goc": bool(goc), "super_admin": bool(super_admin or goc),
                                "nhom_vai_tro": nvt, "mfa": {"bat_buoc": bool(mfa_bat_buoc), "da_cai": False, "bi_mat": "", "cho": "", "buoc_cuoi": 0},
                                "ver": 1, "tao_luc": int(time.time()), "dang_nhap_cuoi": 0}
        return uid
    return _sua(f)


def _con_super_admin_khac(d, uid):
    return any(k != uid and u["super_admin"] and u["trang_thai"] == "hoat_dong" for k, u in d["nguoi_dung"].items())


def _user(d, uid):
    u = d["nguoi_dung"].get(uid)
    if not u:
        raise LoiNguoiDung("Không có người dùng này.")
    return u


def sua_user(uid, ten=None, nhom_vai_tro=None, mfa_bat_buoc=None):
    def f(d):
        u = _user(d, uid)
        if ten is not None:
            t = _chuan_ten_user(ten, u["loai"])
            if u["goc"]:
                raise LoiNguoiDung("Không đổi tên tài khoản gốc.")
            if t.casefold() != u["ten"].casefold() or t != u["ten"]:
                if u["loai"] == "local" and (t == "root" or _ten_linux_ton_tai(t)):
                    raise LoiNguoiDung("Tên này trùng tài khoản hệ thống, hãy chọn tên khác.")
                if tim_theo_ten(t, d)[0]:
                    raise LoiNguoiDung("Tên đăng nhập đã tồn tại.")
                u["ten"] = t
        if nhom_vai_tro is not None:
            nv = list(dict.fromkeys(nhom_vai_tro))
            if any(r not in d["nhom_vai_tro"] for r in nv):
                raise LoiNguoiDung("Nhóm vai trò không tồn tại.")
            u["nhom_vai_tro"] = nv
        if mfa_bat_buoc is not None:
            if u["goc"] and not mfa_bat_buoc:
                raise LoiNguoiDung("Tài khoản gốc (root/sudo) luôn bắt buộc xác thực hai lớp.")
            u["mfa"]["bat_buoc"] = bool(mfa_bat_buoc)
    _sua(f)


def _chan_roi_super(d, uid, u, hanh_dong):
    """Khong cho lam mat Super Admin cuoi / tai khoan goc."""
    if u["goc"]:
        raise LoiNguoiDung("Không %s được tài khoản gốc." % hanh_dong)
    if u["super_admin"] and u["trang_thai"] == "hoat_dong" and not _con_super_admin_khac(d, uid):
        raise LoiNguoiDung("Không %s được Super Admin cuối cùng." % hanh_dong)


def chan(uid):
    def f(d):
        u = _user(d, uid)
        _chan_roi_super(d, uid, u, "chặn")
        u["trang_thai"] = "chan"
        u["ver"] += 1
    _sua(f)


def mo_chan(uid):
    def f(d):
        u = _user(d, uid)
        u["trang_thai"] = "hoat_dong"
        u["ver"] += 1
    _sua(f)


def dat_super_admin(uid, bat):
    def f(d):
        u = _user(d, uid)
        if not bat:
            _chan_roi_super(d, uid, u, "hạ quyền")
        u["super_admin"] = bool(bat) or u["goc"]
        u["ver"] += 1
    _sua(f)


def dat_mat_khau(uid, mat_khau):
    mk = tao_ban_ghi_mat_khau(mat_khau)

    def f(d):
        u = _user(d, uid)
        if u["loai"] != "local":
            raise LoiNguoiDung("Chỉ tài khoản local đổi mật khẩu ở đây (tài khoản hệ thống đổi bằng hệ điều hành).")
        u["mat_khau"] = mk
        u["ver"] += 1
    _sua(f)


def xoa_user(uid):
    def f(d):
        u = _user(d, uid)
        _chan_roi_super(d, uid, u, "xóa")
        del d["nguoi_dung"][uid]
        for n in d["nhom_nguoi_dung"].values():
            if uid in n["thanh_vien"]:
                n["thanh_vien"].remove(uid)
    _sua(f)


def xac_thuc(ten, mat_khau):
    """uid neu user local, dang hoat dong, dung mat khau; nguoc lai None. Luon tinh bam (khong lo ten co ton tai). KHONG tu tinh chong doan: noi dang nhap goi chongdoan."""
    uid, u = tim_theo_ten(ten)
    ok = kiem_mat_khau(u["mat_khau"] if u and u["loai"] == "local" else None, mat_khau)
    return uid if (ok and u and u["trang_thai"] == "hoat_dong") else None


def kiem_phien(uid, ver):
    """Ban ghi user neu phien {uid, ver} con hieu luc (user con, hoat dong, ver khop); nguoc lai None. Chan/xoa/doi mat khau/dat lai MFA co hieu luc ngay."""
    u = doc()["nguoi_dung"].get(uid)
    return u if (u and u["trang_thai"] == "hoat_dong" and u["ver"] == ver) else None


def ghi_dang_nhap(uid):
    def f(d):
        if uid in d["nguoi_dung"]:
            d["nguoi_dung"][uid]["dang_nhap_cuoi"] = int(time.time())
    with contextlib.suppress(LoiNguoiDung, OSError):
        _sua(f)


# ------------------------------------------------------------------------------------------------- nhom nguoi dung
def tao_nhom_nguoi_dung(ten, mo_ta="", nhom_vai_tro=()):
    t = _ten_nhom(ten)

    def f(d):
        _khong_trung_ten(d["nhom_nguoi_dung"], t, "nhóm người dùng")
        if any(r not in d["nhom_vai_tro"] for r in nhom_vai_tro):
            raise LoiNguoiDung("Nhóm vai trò không tồn tại.")
        gid = _id()
        d["nhom_nguoi_dung"][gid] = {"ten": t, "mo_ta": str(mo_ta or "")[:200], "thanh_vien": [], "nhom_vai_tro": list(dict.fromkeys(nhom_vai_tro))}
        return gid
    return _sua(f)


def _nhom(d, gid):
    g = d["nhom_nguoi_dung"].get(gid)
    if not g:
        raise LoiNguoiDung("Không có nhóm người dùng này.")
    return g


def them_thanh_vien(gid, uid):
    def f(d):
        g = _nhom(d, gid)
        _user(d, uid)
        if uid not in g["thanh_vien"]:
            g["thanh_vien"].append(uid)
    _sua(f)


def bot_thanh_vien(gid, uid):
    def f(d):
        g = _nhom(d, gid)
        if uid in g["thanh_vien"]:
            g["thanh_vien"].remove(uid)
    _sua(f)


def gan_nhom_vai_tro_cho_nhom(gid, nhom_vai_tro):
    def f(d):
        g = _nhom(d, gid)
        nv = list(dict.fromkeys(nhom_vai_tro))
        if any(r not in d["nhom_vai_tro"] for r in nv):
            raise LoiNguoiDung("Nhóm vai trò không tồn tại.")
        g["nhom_vai_tro"] = nv
    _sua(f)


def xoa_nhom_nguoi_dung(gid):
    def f(d):
        _nhom(d, gid)
        del d["nhom_nguoi_dung"][gid]
    _sua(f)


# ------------------------------------------------------------------------------------------------- quyen hieu luc
def _rids_cua_user(d, uid, u):
    rids = list(u["nhom_vai_tro"])
    for g in d["nhom_nguoi_dung"].values():
        if uid in g["thanh_vien"]:
            rids += g["nhom_vai_tro"]
    return rids


def quyen_tu_nhom(rids, d):
    """(quyen, nguon) hop cua cac nhom vai tro `rids`: muc CAO NHAT moi chuc nang (mac dinh 'khong'; chuc nang 2 muc khong nhan 'xem')."""
    q, nguon = {}, {}
    for rid in dict.fromkeys(rids):
        vt = d["nhom_vai_tro"].get(rid)
        if not vt:
            continue
        for cn, m in vt["quyen"].items():
            if cn in CHUC_NANG and THU_TU.get(m, 0) > THU_TU.get(q.get(cn, "khong"), 0):
                q[cn], nguon[cn] = (m if not (CHUC_NANG[cn] == 2 and m == "xem") else "khong"), vt["ten"]
    return {cn: m for cn, m in q.items() if m != "khong"}, nguon


def tuy_chon_tu_nhom(rids, d):
    """Tuy chon ("<chuc nang>.<ten>") chi tinh khi CHINH nhom do dang cap chuc nang cha; nhom de "Khong truy cap" thi tick con giu trong kho nhung vo hieu."""
    kq = {}
    for rid in dict.fromkeys(rids):
        g = d["nhom_vai_tro"].get(rid, {})
        for k, v in (g.get("tuy_chon") or {}).items():
            if v and k in TUY_CHON and (g.get("quyen") or {}).get(k.split(".")[0], "khong") != "khong":
                kq[k] = True
    return kq


def quyen_hieu_luc(uid, d=None):
    """{chuc_nang: muc} cua user (chi liet ke muc != 'khong') kem nguon: tra (quyen, nguon) voi nguon[cn] = ten nhom vai tro cho muc cao nhat.
    Super Admin: moi chuc nang 'toan' (nguon 'Super Admin'). User bi chan / khong co: rong."""
    d = d or doc()
    u = d["nguoi_dung"].get(uid)
    if not u or u["trang_thai"] != "hoat_dong":
        return {}, {}
    if u["super_admin"]:
        return {cn: "toan" for cn in CHUC_NANG}, {cn: "Super Admin" for cn in CHUC_NANG}
    return quyen_tu_nhom(_rids_cua_user(d, uid, u), d)


def tuy_chon_hieu_luc(uid, d=None):
    """{ten: True} cac tuy chon BAT o it nhat mot nhom vai tro cua user (HOP, khong phai cao nhat). Super Admin: moi tuy chon bat. User chan/khong co: rong."""
    d = d or doc()
    u = d["nguoi_dung"].get(uid)
    if not u or u["trang_thai"] != "hoat_dong":
        return {}
    if u["super_admin"]:
        return {k: True for k in TUY_CHON}
    return tuy_chon_tu_nhom(_rids_cua_user(d, uid, u), d)


def camera_hieu_luc(uid, d=None):
    """Tap ma camera da tick, HOP cua moi nhom vai tro CO bat chuc nang camera. Khong dung cho Super Admin (thay moi camera). User chan/khong co: rong."""
    d = d or doc()
    u = d["nguoi_dung"].get(uid)
    if not u or u["trang_thai"] != "hoat_dong":
        return set()
    nhom = [d["nhom_vai_tro"].get(r) or {} for r in _rids_cua_user(d, uid, u)]
    return {c for g in nhom if (g.get("quyen") or {}).get("camera") == "toan" for c in g.get("camera") or ()}


def zabbix_hieu_luc(uid, d=None):
    """Tap MA nhom may Zabbix da tick, HOP cua moi nhom vai tro CO bat chuc nang zabbix. Khong dung cho Super Admin (thay tat ca). User chan/khong co: rong.
    Viec bo ma cua nhom da xoa lam o core/zabbix_quyen (can doi chieu voi Zabbix)."""
    d = d or doc()
    u = d["nguoi_dung"].get(uid)
    if not u or u["trang_thai"] != "hoat_dong":
        return set()
    nhom = [d["nhom_vai_tro"].get(r) or {} for r in _rids_cua_user(d, uid, u)]
    return {c for g in nhom if (g.get("quyen") or {}).get("zabbix") == "toan" for c in g.get("zabbix") or ()}


def muc_quyen(uid, chuc_nang):
    return quyen_hieu_luc(uid)[0].get(chuc_nang, "khong")


def du_quyen(uid, chuc_nang, can):
    """True neu muc hieu luc >= `can` ('xem' hoac 'toan'). Chuc nang la / muc la -> False (mac dinh tu choi)."""
    if chuc_nang not in CHUC_NANG or can not in THU_TU or can == "khong":
        return False
    return THU_TU[muc_quyen(uid, chuc_nang)] >= THU_TU[can]


# ------------------------------------------------------------------------------------------------- MFA
def _khoa_ma_hoa():
    with _KHOA:
        try:
            with open(FILE_KHOA, "rb") as f:
                k = f.read()
            if len(k) == 32:
                return k
        except FileNotFoundError:
            pass
        except OSError as e:
            raise LoiNguoiDung("Không đọc được khóa mã hóa MFA.") from e
        if os.path.exists(FILE_KHOA):
            raise LoiNguoiDung("Khóa mã hóa MFA hỏng (dùng scripts/nguoidung-cuu-ho.py --tat-mfa).")
        k = secrets.token_bytes(32)
        ghi_nguyen_tu(FILE_KHOA, k, mode=0o600)
        return k


def _ma_hoa(uid, bi_mat):
    nonce = secrets.token_bytes(12)
    return base64.b64encode(nonce + AESGCM(_khoa_ma_hoa()).encrypt(nonce, bi_mat.encode("ascii"), uid.encode("ascii"))).decode()


def _giai_ma(uid, goi):
    try:
        raw = base64.b64decode(goi)
        return AESGCM(_khoa_ma_hoa()).decrypt(raw[:12], raw[12:], uid.encode("ascii")).decode("ascii")
    except (InvalidTag, ValueError, TypeError) as e:
        raise LoiNguoiDung("Không giải mã được bí mật MFA.") from e


HAN_MA_GHI_DANH = 24 * 3600
_CHU_MA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"        # bo ky tu de nham (0/O, 1/I)


def can_ma_ghi_danh(u):
    """User bi ep MFA (chua cai) phai co MA GHI DANH do admin cap moi cai duoc Authenticator (rà soát bảo mật T-2). Tai khoan goc khong can."""
    return bool(can_cai_mfa(u) and not u.get("goc"))


def _chuan_ma(ma):
    return "".join(c for c in str(ma or "").upper() if c in _CHU_MA)[:8]


def cap_ma_ghi_danh(uid, han=HAN_MA_GHI_DANH, bay_gio=None):
    """Admin cap ma ghi danh MFA: 8 ky tu, dung MOT lan, het han sau `han` giay, chi luu BAM (scrypt). Tra ma dang 'XXXX-XXXX' (chi hien MOT lan). Cap lai = ma cu mat hieu luc."""
    bay_gio = time.time() if bay_gio is None else bay_gio
    ma = "".join(secrets.choice(_CHU_MA) for _ in range(8))
    ban_ghi = tao_ban_ghi_mat_khau(ma)

    def f(d):
        u = _user(d, uid)
        if u["mfa"]["da_cai"]:
            raise LoiNguoiDung("Người này đã cài MFA. Muốn cài lại hãy đặt lại MFA trước.")
        if not can_ma_ghi_danh(u):
            raise LoiNguoiDung("Tài khoản này không cần mã ghi danh (không bị ép MFA hoặc là tài khoản gốc).")
        u["mfa"]["ghi_danh"] = {"ban_ghi": ban_ghi, "het": int(bay_gio + han)}
    _sua(f)
    return ma[:4] + "-" + ma[4:], int(bay_gio + han)


def _ma_ghi_danh_dung(u, ma, bay_gio):
    g = u["mfa"].get("ghi_danh")
    return bool(g and g.get("het", 0) >= bay_gio and kiem_mat_khau(g.get("ban_ghi"), _chuan_ma(ma)))


def bat_dau_cai_mfa(uid, ma_ghi_danh=None, ip="", bay_gio=None):
    """Tao bi mat MOI (cho xac nhan, chua hieu luc). Tra (bi_mat, otpauth_uri). Goi lai = bi mat khac, cai cu cho bi bo.
    User bi ep MFA chua cai (khong phai goc): PHAI nhap dung ma ghi danh admin cap (qua chongdoan)."""
    bay_gio = time.time() if bay_gio is None else bay_gio
    ban = doc()["nguoi_dung"].get(uid)
    the = None
    if ban and can_ma_ghi_danh(ban):
        if not _chuan_ma(ma_ghi_danh):                      # chua nhap gi (mo trang): khong tinh la lan thu sai
            raise LoiNguoiDung("Nhập mã ghi danh do quản trị viên cấp.")
        cho, the = CD.thu("ghidanh:" + uid, ip or "-", bay_gio)
        if cho:
            raise LoiNguoiDung("Nhập sai nhiều lần, thử lại sau %d giây." % cho)
        dung = _ma_ghi_danh_dung(ban, ma_ghi_danh, bay_gio)
        CD.xong(the, "dung" if dung else "sai", bay_gio)
        if not dung:
            raise LoiNguoiDung("Mã ghi danh không đúng hoặc đã hết hạn. Nhờ quản trị viên cấp mã mới.")
    bm = TOTP.tao_bi_mat()
    goi = _ma_hoa(uid, bm)

    def f(d):
        u = _user(d, uid)
        u["mfa"]["cho"] = goi
        return u["ten"]
    return bm, TOTP.otpauth_uri(_sua(f), bm)


def xac_nhan_cai_mfa(uid, ma, ip="", bay_gio=None):
    """Nhap ma tu ung dung de CHOT bi mat cho xac nhan. True neu dung (da_cai=True, ver tang: phien khac bi dang xuat). Qua chongdoan.
    User bi ep MFA: ma ghi danh phai con hieu luc luc chot, va bi tieu thu (dung mot lan)."""
    bay_gio_t = time.time() if bay_gio is None else bay_gio
    cho, the = CD.thu("mfa:" + uid, ip or "-", bay_gio)
    if cho:
        raise LoiNguoiDung("Nhập sai nhiều lần, thử lại sau %d giây." % cho)
    ket = {"ok": False}

    def f(d):
        u = _user(d, uid)
        if not u["mfa"]["cho"]:
            raise LoiNguoiDung("Chưa bắt đầu cài MFA.")
        if can_ma_ghi_danh(u):
            g = u["mfa"].get("ghi_danh")
            if not g or g.get("het", 0) < bay_gio_t:
                raise LoiNguoiDung("Mã ghi danh đã hết hạn. Nhờ quản trị viên cấp mã mới.")
        buoc = TOTP.xac_nhan(_giai_ma(uid, u["mfa"]["cho"]), ma, 0, bay_gio)
        if buoc is None:
            return
        u["mfa"].update(bi_mat=u["mfa"]["cho"], cho="", da_cai=True, buoc_cuoi=buoc)
        u["mfa"].pop("ghi_danh", None)
        u["mfa"]["cai_luc"], u["mfa"]["cai_ip"] = int(bay_gio_t), str(ip or "")[:64]          # rà soát bảo mật T-2: nguoi that thay "MFA vua thiet lap tu IP x"
        u["ver"] += 1
        ket["ok"] = True
    try:
        _sua(f)
    except BaseException:
        CD.xong(the, "loi", bay_gio)
        raise
    CD.xong(the, "dung" if ket["ok"] else "sai", bay_gio)
    return ket["ok"]


def kiem_ma_mfa(uid, ma, ip="", bay_gio=None):
    """Kiem ma TOTP luc dang nhap: True neu dung VA chua dung lai (buoc > buoc_cuoi; ghi buoc moi). Sai nhieu lan -> chongdoan khoa tam (LoiNguoiDung)."""
    cho, the = CD.thu("mfa:" + uid, ip or "-", bay_gio)
    if cho:
        raise LoiNguoiDung("Nhập sai nhiều lần, thử lại sau %d giây." % cho)
    ket = {"ok": False}

    def f(d):
        u = d["nguoi_dung"].get(uid)
        if not u or not u["mfa"]["da_cai"] or u["trang_thai"] != "hoat_dong":
            return
        buoc = TOTP.xac_nhan(_giai_ma(uid, u["mfa"]["bi_mat"]), ma, u["mfa"]["buoc_cuoi"], bay_gio)
        if buoc is not None:
            u["mfa"]["buoc_cuoi"] = buoc
            ket["ok"] = True
    try:
        _sua(f)
    except BaseException:
        CD.xong(the, "loi", bay_gio)
        raise
    CD.xong(the, "dung" if ket["ok"] else "sai", bay_gio)
    return ket["ok"]


def dat_lai_mfa(uid):
    """Admin dat lai MFA: xoa bi mat, da_cai=False, ver tang (da phien dang mo). Lan dang nhap sau phai cai lai neu bat_buoc."""
    def f(d):
        u = _user(d, uid)
        u["mfa"].update(bi_mat="", cho="", da_cai=False, buoc_cuoi=0)
        u["mfa"].pop("ghi_danh", None)
        u["ver"] += 1
    _sua(f)


def linux_quan_tri(ten):
    """root hoac thanh vien nhom sudo/wheel/admin that cua he dieu hanh. Loi tra nhom (NSS/LDAP) BAY RA cho nguoi goi tu quyet (cong quyen fail-closed). Khong cache: quyen bi go phai het hieu luc ngay."""
    if ten == "root":
        return True
    import grp
    import pwd
    try:
        nhom = {g.gr_name for g in grp.getgrall() if ten in g.gr_mem}
        nhom.add(grp.getgrgid(pwd.getpwnam(ten).pw_gid).gr_name)
    except KeyError:
        return False
    return bool(nhom & {"sudo", "wheel", "admin", "root"})


def mfa_bat_buoc(u):
    """root/sudo LUON bat buoc MFA (2.0.15): ban ghi goc (ke ca cu luu bat_buoc=False) va moi tai khoan loai linux dang la root/sudo (khong mang co goc). Goc khong can ma ghi danh nen khong bi khoa ngoai. Khong tra duoc nhom (NSS/LDAP loi) -> bat buoc (fail-closed)."""
    if u["mfa"]["bat_buoc"] or u.get("goc"):
        return True
    if u.get("loai") != "linux":
        return False
    try:
        return linux_quan_tri(u["ten"])
    except Exception:        # noqa: BLE001 - khong xac dinh duoc: an toan hon la ep 2 lop
        return True


def can_cai_mfa(u):
    return bool(not u["mfa"]["da_cai"] and mfa_bat_buoc(u))


def mo_ta_cong_khai(uid, d=None):
    """Truong an toan de gui ra giao dien (KHONG co mat khau/bi mat/ver)."""
    d = d or doc()
    u = d["nguoi_dung"][uid]
    return {"uid": uid, "ten": u["ten"], "loai": u["loai"], "trang_thai": u["trang_thai"], "goc": u["goc"], "super_admin": u["super_admin"],
            "nhom_vai_tro": list(u["nhom_vai_tro"]), "mfa_bat_buoc": mfa_bat_buoc(u), "mfa_da_cai": u["mfa"]["da_cai"], "can_ma_ghi_danh": can_ma_ghi_danh(u),
            "ma_ghi_danh_con_han": bool((u["mfa"].get("ghi_danh") or {}).get("het", 0) >= time.time()),
            "nhom_nguoi_dung": [g for g, x in d["nhom_nguoi_dung"].items() if uid in x["thanh_vien"]], "dang_nhap_cuoi": u["dang_nhap_cuoi"]}
