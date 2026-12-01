# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""TRUYEN FILE Remote Desktop qua O DIA AO cua guacd (2.0.11 phieu NV7 B5, anh Thoai duyet 30/11).

  May Windows thay o "Console" trong This PC. Len: trinh duyet gui file (lenh Guacamole `file`/`put`) -> guacd ghi vao o ao -> nguoi o may remote lay.
  Ve: tren may remote chep file vao thu muc `Download` cua o ao -> guacd day ve trinh duyet (lenh `file`) roi TU XOA khoi o ao.

Quyet dinh da chot: KHONG gioi han co file / han muc; chi CHAN khi dia Console con < 10% trong. Quyen rieng `thiet-bi-mang.remote-file` (tat mac dinh, Super
Admin luon co). Nhat ky moi file: ai, may, huong, ten (da loc ky tu), co, SHA-256 - khong ghi noi dung. Thu muc tam RIENG TUNG PHIEN
<THU_MUC>/<chu>/<ngau nhien>/ (0700, chu = user guacd trong container), xoa 3 duong: dong phien, moi 10 phut (thu muc khong con phien), luc Console khoi dong.

Doi chieu ma nguon guacd 1.5.5 (30/11): create-drive-path chi mkdir MOT cap -> Console tu tao; guacd chay user `guacd` (uid/gid 1000, Alpine) -> chown theo uid
that lay bang `docker exec`; `..` o goc bi guacd bo qua (khong bao loi) va guacd KHONG kiem symlink -> cau noi tu chan ten xau truoc khi toi guacd.
"""
import base64
import binascii
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import threading
import time
import unicodedata

from consolesystem.core import duongdan as DD
from consolesystem.core import phien_co_chu as PV

THU_MUC = os.path.join(DD.THU_MUC_DU_LIEU, "rdp-file")      # KHONG nam duoi thu muc nao nginx phuc vu
TEN_CONTAINER = "cs-guacd"
NGUONG_TRONG = 0.10
HAN_CHUA_NOI = 300               # giay: thu muc cua ma phien chua bao gio noi (ma song 120 s) coi la mo coi
CHU_KY_DON = 600                 # 10 phut
TOI_DA_TEN = 255
TUY_CHON = "thiet-bi-mang.remote-file"
_MIME_CHI_MUC = "application/vnd.glyptodon.guacamole.stream-index+json"
# Ma trang thai Guacamole (thap phan) gui kem `ack` loi
_FORBIDDEN, _BAD_REQUEST, _SERVER_BUSY = "771", "768", "513"
TB_DAY_DIA = "Console sắp đầy đĩa (còn dưới 10% trống): không nhận thêm file."

_DANG_MO = {}                    # duong dan thu muc phien -> {"tao_luc", "noi"}
_KHOA = threading.Lock()
_CACHE = {"uid": None, "mount": (0.0, False), "dia": (0.0, False)}


def _lenh(*phan):
    return ",".join(f"{len(str(p))}.{p}" for p in phan) + ";"


# ------------------------------------------------------------------ quyen, guacd, dia
def duoc_truyen_file(nc):
    """nc: NguCanh cua nguoi mo phien. Super Admin luon co; nguoi khac can tuy chon remote-file trong nhom vai tro."""
    if nc is None:
        return False
    return bool(nc.super_admin or nc.tuy_chon.get(TUY_CHON))


def _docker(*doi_so):
    try:
        r = subprocess.run(["docker", *doi_so], capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _uid_guacd():
    """(uid, gid) cua user chay guacd TRONG container (image 1.5.5: guacd 1000:1000). None neu container khong chay."""
    if _CACHE["uid"] is None:
        u, g = _docker("exec", TEN_CONTAINER, "id", "-u"), _docker("exec", TEN_CONTAINER, "id", "-g")
        if u and g and u.isdigit() and g.isdigit():
            _CACHE["uid"] = (int(u), int(g))
    return _CACHE["uid"]


def xoa_cache_guacd():
    """Sau khi cai/tao lai container guacd: bo nho tam mount + uid cu khong con dung (NV4 Thap 1: con 60 s bao tep_ma=cai)."""
    _CACHE["mount"] = (0.0, False)
    _CACHE["uid"] = None


USER_RIENG = "cs-guacd"          # user he thong rieng cho container guacd (T-2); rdp.USER_GUACD tro toi day


def user_guacd():
    """Chuoi .Config.User cua container guacd (vd '996:986', 'guacd', ''). None neu khong doc duoc."""
    return _docker("inspect", "-f", "{{.Config.User}}", TEN_CONTAINER)


def _uid_user_rieng():
    """(uid, gid) cua user he thong cs-guacd tren Console; None neu chua tao."""
    try:
        import pwd
        p = pwd.getpwnam(USER_RIENG)
        return p.pw_uid, p.pw_gid
    except (KeyError, ImportError):
        return None


def guacd_user_rieng():
    """True CHI KHI container guacd chay dung bang uid(:gid) cua cs-guacd. Moi truong hop khac = duong lui (a): False.
    NV4 guacd that: image 1.5.5 khai san `USER guacd` -> duong lui co Config.User = 'guacd' (khong rong), truoc day bi coi nham la user rieng.
    None = khong doc duoc docker."""
    u = user_guacd()
    if u is None:
        return None
    rieng = _uid_user_rieng()
    if not rieng:
        return False
    return u.strip() in ("%d:%d" % rieng, "%d" % rieng[0])


def co_mount():
    """Container guacd da gan THU_MUC chua (may cai guacd truoc 2.0.11 phai bam "Cai / bat guacd" lai). Nho 60 s."""
    luc, kq = _CACHE["mount"]
    if time.time() - luc > 60:
        ra = _docker("inspect", "-f", "{{range .Mounts}}{{.Destination}} {{end}}", TEN_CONTAINER)
        kq = bool(ra) and THU_MUC in ra.split()
        _CACHE["mount"] = (time.time(), kq)
    return kq


def dia_sap_day():
    """True khi dia chua THU_MUC con < 10% trong. Nho 1 s (goi moi khoi du lieu)."""
    luc, kq = _CACHE["dia"]
    if time.time() - luc > 1:
        p = THU_MUC
        while not os.path.exists(p) and os.path.dirname(p) != p:
            p = os.path.dirname(p)
        try:
            d = shutil.disk_usage(p)
            kq = d.total > 0 and d.free / d.total < NGUONG_TRONG
        except OSError:
            kq = True                                         # khong do duoc = coi nhu day (an toan cho Console)
        _CACHE["dia"] = (time.time(), kq)
    return kq


# ------------------------------------------------------------------ thu muc tam theo phien
def _trong_goc(duong):
    goc = os.path.realpath(THU_MUC)
    p = os.path.realpath(duong)
    return p.startswith(goc + os.sep)


def _dam_bao_goc():
    os.makedirs(THU_MUC, exist_ok=True)
    os.chmod(THU_MUC, 0o711)  # nosec B103 - chi bit x cho nguoi khac: user guacd trong container di qua duoc, KHONG liet ke/doc/ghi duoc


def tao_thu_muc(chu):
    """<THU_MUC>/<chu>/<32 hex ngau nhien>/ quyen 0700, chu = user guacd. Thu muc cha 0711 (di qua duoc, khong liet ke duoc)."""
    if not PV.chu_hop_le(chu):
        raise ValueError("chu phien khong hop le")
    _dam_bao_goc()
    d_chu = os.path.join(THU_MUC, chu)
    os.makedirs(d_chu, exist_ok=True)
    os.chmod(d_chu, 0o711)  # nosec B103 - nhu tren; thu muc phien ben trong 0700 thuoc user guacd
    p = os.path.join(d_chu, secrets.token_hex(16))
    with _KHOA:                                            # dang ky TRUOC mkdir: luong don 10 phut khong xoa nham thu muc vua tao
        _DANG_MO[p] = {"tao_luc": time.time(), "noi": False}
    try:
        os.mkdir(p, 0o700)
        os.chmod(p, 0o700)
        ug = _uid_guacd()
        if ug:
            os.chown(p, ug[0], ug[1])
    except OSError:
        xoa_thu_muc(p)
        raise
    return p


def co_du_lieu(duong):
    """Thu muc phien co it nhat 1 byte du lieu (canh dia chi ngat phien dang dong gop vao viec day dia)."""
    if not duong or not os.path.isdir(duong):
        return False
    for goc, _ds, fs in os.walk(duong):
        for f in fs:
            try:
                if os.lstat(os.path.join(goc, f)).st_size > 0:
                    return True
            except OSError:
                pass
    return False


def da_noi(duong):
    with _KHOA:
        if duong in _DANG_MO:
            _DANG_MO[duong]["noi"] = True


def xoa_thu_muc(duong):
    """Duong 1 (dong phien): xoa thu muc phien. Chi xoa ben TRONG THU_MUC (realpath)."""
    if not duong:
        return
    with _KHOA:
        _DANG_MO.pop(duong, None)
    if _trong_goc(duong):
        shutil.rmtree(duong, ignore_errors=True)


def don_mo_coi(gio=None):
    """Duong 2 (moi 10 phut): xoa thu muc khong con phien (rot mang, trinh duyet treo, ma phien khong dung)."""
    gio = time.time() if gio is None else gio
    if not os.path.isdir(THU_MUC):
        return
    for chu in os.listdir(THU_MUC):
        d_chu = os.path.join(THU_MUC, chu)
        if os.path.islink(d_chu) or not os.path.isdir(d_chu):
            os.unlink(d_chu)                                  # rac: tep le / symlink ngay duoi goc
            continue
        for ten in os.listdir(d_chu):
            p = os.path.join(d_chu, ten)
            with _KHOA:
                e = _DANG_MO.get(p)
                song = e is not None and (e["noi"] or gio - e["tao_luc"] <= HAN_CHUA_NOI)
            if not song:
                if os.path.islink(p) or not os.path.isdir(p):
                    os.unlink(p)
                else:
                    xoa_thu_muc(p)
        try:
            os.rmdir(d_chu)                                   # thu muc chu rong (khong con phien nao)
        except OSError:
            pass


def don_khoi_dong():
    """Duong 3 (Console khoi dong): khong con phien nao song -> xoa sach."""
    _dam_bao_goc()
    with _KHOA:
        _DANG_MO.clear()
    for ten in os.listdir(THU_MUC):
        p = os.path.join(THU_MUC, ten)
        if os.path.islink(p) or not os.path.isdir(p):
            os.unlink(p)
        else:
            shutil.rmtree(p, ignore_errors=True)


def chay_nen():
    """Luong nen: don luc khoi dong roi moi 10 phut."""
    def vong():
        try:
            don_khoi_dong()
        except OSError as e:
            print("[rdp-tep] khong don duoc luc khoi dong: %s" % type(e).__name__, flush=True)
        while True:
            time.sleep(CHU_KY_DON)
            try:
                don_mo_coi()
            except OSError as e:
                print("[rdp-tep] khong don duoc: %s" % type(e).__name__, flush=True)
    threading.Thread(target=vong, daemon=True, name="rdp-tep-don").start()


def chuan_bi(nc, chu):
    """Truoc khi mo phien: (duong_dan_drive | None, thong_bao). None = khong bat o dia ao cho phien nay."""
    if not chu or not duoc_truyen_file(nc):
        return None, ""
    if not co_mount() or not _uid_guacd():
        return None, "Truyền file chưa bật: bấm \"Cài / bật guacd\" lại để Console gắn ổ đĩa tạm cho guacd."
    if dia_sap_day():
        return None, TB_DAY_DIA + " Phiên này mở không kèm truyền file."
    return tao_thu_muc(chu), ""


# ------------------------------------------------------------------ theo doi luong file tren cau noi WebSocket
def ten_hien(ten):
    """Ten file de ghi nhat ky: ky tu khong in duoc / dinh dang (Cf, vd U+202E) ghi dang \\uXXXX de nguoi doc thay ten goc (NV4 L-C), toi da 200 ky tu."""
    return "".join(c if (c.isprintable() and unicodedata.category(c) != "Cf") else "\\u%04x" % ord(c) for c in str(ten))[:200]


def ten_ve_an_toan(ten):
    """Ten file chieu VE (may remote -> trinh duyet): thay ky tu cam (/ \\ : dieu khien, Cf) bang '_' (giong rdp-tep.js tenAnToan)."""
    t = "".join("_" if (c in "/\\:" or ord(c) < 32 or ord(c) == 127 or unicodedata.category(c) == "Cf") else c for c in str(ten)).strip()[:200]
    return "file" if t in ("", ".", "..") else t


def _thanh_phan_hop_le(t):
    # NV8 L-1: chan ca ky tu dinh dang Unicode (Cf: U+202E dao chieu, U+200B...) - gia duoi file kieu "<U+202E>gpj.exe" hien thanh "exe.jpg"
    return bool(t) and len(t) <= TOI_DA_TEN and t not in (".", "..") and not any(
        c in "/\\:" or ord(c) < 32 or ord(c) == 127 or unicodedata.category(c) == "Cf" for c in t)


def ten_hop_le(ten):
    """Ten file gui len (lenh `file`): MOT thanh phan, khong / \\ : , khong ky tu dieu khien, khong . / .."""
    return _thanh_phan_hop_le(ten)


def duong_hop_le(duong):
    """Duong dan lenh `put` (\\thu-muc\\ten): moi thanh phan hop le, khong '..'."""
    phan = [x for x in str(duong).replace("/", "\\").split("\\")]
    if phan and phan[0] == "":
        phan = phan[1:]
    return bool(phan) and len(duong) <= 1024 and all(_thanh_phan_hop_le(x) for x in phan)


def duong_doc_hop_le(duong):
    """Duong dan lenh `get` (xin noi dung thu muc / tep trong o ao): goc "/" hoac thu muc ket thuc bang dau phan cach duoc; tung thanh phan hop le (NV8 L-2)."""
    d = str(duong).replace("/", "\\")
    if d == "\\":
        return True
    return duong_hop_le(d[:-1] if d.endswith("\\") else d)


def _ghi_mac_dinh(nguoi, may, huong, ten, co, sha256, trang_thai="xong"):
    try:
        from consolesystem.core.errlog import ghi_thao_tac
        # ten trong ngoac kep JSON: ten file kieu 'x cỡ=0 SHA-256=...' khong gia duoc truong nhat ky
        ghi_thao_tac("Remote Desktop: truyền file %s (%s)" % (huong, trang_thai),
                     "máy=%s tên=%s cỡ=%d SHA-256=%s" % (may, json.dumps(ten, ensure_ascii=False), co, sha256), nguoi=nguoi or "-")
    except Exception as e:                                    # noqa: BLE001
        print("[rdp-tep] khong ghi duoc nhat ky: %s" % type(e).__name__, flush=True)


class TheoDoi:
    """Doc lenh Guacamole di qua cau noi cua MOT phien: chan ten xau / khong quyen / dia day o chieu len, tinh co + SHA-256 va ghi nhat ky ca hai chieu.
    tu_web(phan) -> (cho_qua_guacd, [lenh tra ve trinh duyet]); lenh can gui them cho guacd (cat luong giua chung) nam o gui_guacd_khi_cat (lay_gui_guacd())."""

    def __init__(self, nguoi, may, ghi=None, cho_phep=True):
        self.nguoi, self.may, self.cho_phep = nguoi, may, cho_phep
        self.ghi = ghi or _ghi_mac_dinh
        self.len, self.ve, self.bo, self.nuot_ack = {}, {}, set(), set()
        self.cho_ack = {}                                   # luong len da `end`, cho guacd xac nhan (ack sau end) roi moi ghi nhat ky (NV4 Thap 3)
        self.gui_guacd_khi_cat = []

    def lay_gui_guacd(self):
        ra, self.gui_guacd_khi_cat = self.gui_guacd_khi_cat, []
        return ra

    def _ket_thuc(self, s, huong, trang_thai="xong"):
        self.ghi(nguoi=self.nguoi, may=self.may, huong=huong, ten=ten_hien(s["ten"]), co=s["co"], sha256=s["sha"].hexdigest(), trang_thai=trang_thai)

    def ket_thuc_phien(self):
        """Phien dong: luong chua `end` (dang truyen thi rot mang / dong tab) van ghi nhat ky, trang thai do dang."""
        for huong, ds in (("lên", self.len), ("về", self.ve)):
            for s in list(ds.values()):
                self._ket_thuc(s, huong, "dở dang (phiên đóng)")
            ds.clear()
        for s in list(self.cho_ack.values()):
            self._ket_thuc(s, "lên", "xong (guacd chưa xác nhận)")
        self.cho_ack.clear()

    @staticmethod
    def _them(s, b64):
        try:
            b = base64.b64decode(b64, validate=False)
        except (binascii.Error, ValueError):
            return
        s["co"] += len(b)
        s["sha"].update(b)

    def _chan(self, idx, msg, ma):
        self.bo.add(idx)
        return False, [_lenh("ack", idx, msg, ma)]

    def tu_web(self, phan):
        op = phan[0] if phan else ""
        if op in ("file", "put") and len(phan) >= (4 if op == "file" else 5):
            idx, ten = (phan[1], phan[3]) if op == "file" else (phan[2], phan[4])
            self.bo.discard(idx)
            if not self.cho_phep:
                return self._chan(idx, "Không có quyền truyền file.", _FORBIDDEN)
            if not (ten_hop_le(ten) if op == "file" else duong_hop_le(ten)):
                return self._chan(idx, "Tên file không hợp lệ.", _BAD_REQUEST)
            if dia_sap_day():
                return self._chan(idx, TB_DAY_DIA, _SERVER_BUSY)
            self.len[idx] = {"ten": ten, "co": 0, "sha": hashlib.sha256()}
            return True, []
        if op == "get" and len(phan) >= 3:
            return (True, []) if (self.cho_phep and duong_doc_hop_le(phan[2])) else (False, [])     # NV8 L-2: khong de guacd tu chuan hoa '..'
        if op in ("clipboard", "audio", "pipe", "argv") and len(phan) > 1:
            self.bo.discard(phan[1])                         # chi so luong duoc dung lai cho luong khac
            return True, []
        if op == "blob" and len(phan) >= 3:
            idx = phan[1]
            if idx in self.bo:
                return False, []
            s = self.len.get(idx)
            if s is None:
                return True, []
            if dia_sap_day():
                self._ket_thuc(self.len.pop(idx), "lên", "bị cắt (Console sắp đầy đĩa)")
                self.bo.add(idx)
                self.nuot_ack.add(idx)                       # ack cua guacd cho `end` gia nay khong ve trinh duyet
                self.gui_guacd_khi_cat.append(_lenh("end", idx))
                return False, [_lenh("ack", idx, TB_DAY_DIA, _SERVER_BUSY)]
            self._them(s, phan[2])
            return True, []
        if op == "end" and len(phan) >= 2:
            idx = phan[1]
            if idx in self.bo:
                self.bo.discard(idx)
                return False, []
            s = self.len.pop(idx, None)
            if s:
                self.cho_ack[idx] = s                         # guacd ack `end` (OK STREAM END hoac loi ghi) -> moi ghi nhat ky
            return True, []
        return True, []

    def tu_guacd(self, phan):
        """Lenh tu guacd. Tra False neu cau noi phai NUOT lenh nay (khong chuyen ve trinh duyet)."""
        op = phan[0] if phan else ""
        if op == "ack" and len(phan) >= 2 and phan[1] in self.nuot_ack:
            self.nuot_ack.discard(phan[1])
            return False
        if op == "ack" and len(phan) >= 4 and phan[1] in self.cho_ack:
            ok = phan[3] in ("0", "")
            self._ket_thuc(self.cho_ack.pop(phan[1]), "lên", "xong" if ok else "lỗi (guacd: %s)" % ten_hien(phan[2])[:80])
            return True
        if op == "ack" and len(phan) >= 4 and phan[1] in self.len and phan[3] not in ("0", ""):
            # NV8 L-5: guacd bao loi khi ghi luong len -> nhat ky "loi", khong "xong"
            self._ket_thuc(self.len.pop(phan[1]), "lên", "lỗi (guacd: %s)" % ten_hien(phan[2])[:80])
            return True
        if op == "file" and len(phan) >= 4:
            self.ve[phan[1]] = {"ten": phan[3], "co": 0, "sha": hashlib.sha256()}
            an_toan = ten_ve_an_toan(phan[3])
            if an_toan != phan[3]:                            # NV4 L-C: trinh duyet chi thay ten da loc (khong gia duoi file bang U+202E)
                return _lenh("file", phan[1], phan[2], an_toan)
        elif op == "body" and len(phan) >= 5 and phan[3] != _MIME_CHI_MUC:
            self.ve[phan[2]] = {"ten": phan[4], "co": 0, "sha": hashlib.sha256()}
        elif op == "blob" and len(phan) >= 3 and phan[1] in self.ve:
            self._them(self.ve[phan[1]], phan[2])
        elif op == "end" and len(phan) >= 2:
            s = self.ve.pop(phan[1], None)
            if s:
                self._ket_thuc(s, "về")
        return True
