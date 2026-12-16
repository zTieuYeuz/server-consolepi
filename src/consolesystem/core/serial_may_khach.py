# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Nhat ky phien "Console may khach" (2.0.15): trinh duyet noi truc tiep voi day console cam vao MAY NGUOI DUNG (Web Serial), Console chi NHAN nhat ky.
Chi chu thiet bi TRA VE duoc gui len, KHONG co phim nguoi go. Nhat ky la "ghi nhan de tra cuu", khong phai bang chung chong choi: do trinh duyet gui
len, nguoi dung co y co the chan/sua. Server chi: gan gio server, danh so thu tu de PHAT HIEN thieu doan, ghi luc mo/dong phien.
Nhat ky co the chua bi mat (thiet bi in lai lenh, show running-config) -> 0700/0600, chi Super Admin xem, hien thi chu thuan (thoat HTML).
"""
import datetime
import os
import re
import secrets
import threading
import time

from consolesystem.core import duongdan as DD

THU_MUC = os.path.join(DD.THU_MUC_DU_LIEU, "serial-may-khach")
HAN_PHIEN = 5 * 1024 * 1024
HAN_NGUOI = 100 * 1024 * 1024
HAN_TONG = 1024 * 1024 * 1024
GIU_NGAY = 30
TOI_DA_DOAN = 64 * 1024
TOI_DA_PHIEN_MO = 8
TOI_DA_FILE = 2000          # moi nguoi: chan mo/dong lap lai tao hang trieu file nho (han muc byte khong chan duoc)
_UID = re.compile(r"[A-Za-z0-9]{1,32}\Z")
_TEN_FILE = re.compile(r"\d{8}-\d{6}-[0-9a-f]{16}\.log\Z")
_SU_KIEN = re.compile(r"(open|close|break|rut-day|baud:\d{2,7}|loi:[^\r\n\x00-\x1f]{0,100})\Z")
_KHOA = threading.Lock()
_PHIEN = {}                 # sid -> {"uid","path","ky_tiep","bytes","dung"}
_CACHE = {"luc": 0.0, "nguoi": {}, "tong": 0, "them": 0}
_LAN_DON = [0.0]


class LoiNhatKy(Exception):
    pass


def _sach(s, toi_da=120):
    return re.sub(r"[\x00-\x1f\x7f]", " ", str(s or ""))[:toi_da]


def _gio(t=None):
    return datetime.datetime.fromtimestamp(t or time.time()).strftime("%Y-%m-%d %H:%M:%S")


def _thu_muc_nguoi(uid):
    if not _UID.match(uid or ""):
        raise LoiNhatKy("ma nguoi dung khong hop le")
    os.makedirs(THU_MUC, mode=0o700, exist_ok=True)
    os.chmod(THU_MUC, 0o700)
    d = os.path.join(THU_MUC, uid)
    os.makedirs(d, mode=0o700, exist_ok=True)
    os.chmod(d, 0o700)
    return d


def _dung_luong(uid):
    """(bytes cua nguoi, bytes tong) - doc dia, nho tam 10 giay + cong don phan vua ghi."""
    bay_gio = time.monotonic()
    if bay_gio - _CACHE["luc"] > 10:
        nguoi, tong = {}, 0
        try:
            for u in os.scandir(THU_MUC):
                if u.is_dir(follow_symlinks=False):
                    n = sum(f.stat().st_size for f in os.scandir(u.path) if f.is_file(follow_symlinks=False))
                    nguoi[u.name] = n
                    tong += n
        except OSError:
            pass
        _CACHE.update(luc=bay_gio, nguoi=nguoi, tong=tong, them=0)
    return _CACHE["nguoi"].get(uid, 0) + _CACHE["them"], _CACHE["tong"] + _CACHE["them"]


def _ghi_file(path, chu):
    b = chu.encode("utf-8", "replace")
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)      # don_dep (luong nen) co the vua xoa thu muc rong
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, b)
    finally:
        os.close(fd)
    _CACHE["them"] += len(b)
    return len(b)


def don_dep(bay_gio=None):
    """Xoa nhat ky cu hon GIU_NGAY ngay va thu muc nguoi dung rong. Khong tao thu muc neu chua co. Tra so file da xoa."""
    han = (bay_gio or time.time()) - GIU_NGAY * 86400
    xoa = 0
    try:
        for u in os.scandir(THU_MUC):
            if not u.is_dir(follow_symlinks=False):
                continue
            for f in os.scandir(u.path):
                if f.is_file(follow_symlinks=False) and _TEN_FILE.match(f.name) and f.stat().st_mtime < han:
                    os.remove(f.path)
                    xoa += 1
            try:
                os.rmdir(u.path)                 # chi xoa duoc khi rong
            except OSError:
                pass
    except OSError:
        pass
    _CACHE["luc"] = 0.0
    return xoa


def mo(uid, ten, ip, baud, vid="", pid=""):
    """Mo phien moi, tao file nhat ky (dau file: nguoi dung, gio SERVER, IP, baud, VID/PID). Tra (sid, canh_bao hoac '')."""
    if time.monotonic() - _LAN_DON[0] > 3600:       # don TRUOC khi tao thu muc nguoi dung (don_dep xoa thu muc rong)
        _LAN_DON[0] = time.monotonic()
        don_dep()
    d = _thu_muc_nguoi(uid)
    try:
        baud = int(baud)
    except (TypeError, ValueError):
        raise LoiNhatKy("baud khong hop le")
    if not 300 <= baud <= 4000000:
        raise LoiNhatKy("baud khong hop le")
    vid, pid = (re.sub(r"[^0-9a-fA-F]", "", str(x or ""))[:4].lower() for x in (vid, pid))
    if len(os.listdir(d)) >= TOI_DA_FILE:
        raise LoiNhatKy("qua nhieu file nhat ky (xoa bot hoac cho don 30 ngay)")
    with _KHOA:
        for s_, p_ in list(_PHIEN.items()):                       # tab dong khong bao -> bo phien nhan roi 10 phut
            if time.monotonic() - p_["luc"] > 600:
                del _PHIEN[s_]
        if sum(1 for p in _PHIEN.values() if p["uid"] == uid) >= TOI_DA_PHIEN_MO:
            raise LoiNhatKy("dang mo qua nhieu phien")
        sid = secrets.token_hex(8)
        path = os.path.join(d, "%s-%s.log" % (time.strftime("%Y%m%d-%H%M%S"), sid))
        dau = ("# Console System - nhat ky cong console may khach\n# nguoi dung: %s\n# gio server: %s\n# IP: %s\n# baud: %d\n# USB (VID:PID): %s:%s\n"
               "# Luu y: do trinh duyet gui len, de tra cuu; khong phai bang chung chong choi.\n" % (_sach(ten), _gio(), _sach(ip), baud, vid or "?", pid or "?"))
        n = _ghi_file(path, dau)
        _PHIEN[sid] = {"uid": uid, "path": path, "ky_tiep": 1, "bytes": n, "dung": False, "luc": time.monotonic()}
    nguoi, tong = _dung_luong(uid)
    canh_bao = ""
    if nguoi >= HAN_NGUOI or tong >= HAN_TONG:
        canh_bao = "Đã hết hạn mức lưu nhật ký (%s): phiên này sẽ không được ghi thêm." % ("của bạn 100 MB" if nguoi >= HAN_NGUOI else "toàn máy 1 GB")
    return sid, canh_bao


def _phien(uid, sid):
    p = _PHIEN.get(sid or "")
    if not p or p["uid"] != uid:
        raise LoiNhatKy("khong co phien")
    return p


def ghi(uid, sid, seq, chu="", su_kien=()):
    """Ghi mot doan. Idempotent theo `seq`: trung -> bo; nhay coc -> ghi dong 'mat doan n-m'. Tra dict {ky_tiep, dung (None|ly do)}."""
    if not isinstance(seq, int) or isinstance(seq, bool) or not 1 <= seq <= 10 ** 9:
        raise LoiNhatKy("so thu tu khong hop le")
    chu = chu if isinstance(chu, str) else ""
    if len(chu.encode("utf-8", "replace")) > TOI_DA_DOAN:
        raise LoiNhatKy("doan qua lon")
    ev = [e for e in (su_kien or ()) if isinstance(e, str) and _SU_KIEN.match(e)][:20]
    with _KHOA:
        p = _phien(uid, sid)
        p["luc"] = time.monotonic()
        if seq < p["ky_tiep"]:
            return {"ky_tiep": p["ky_tiep"], "dung": p["dung"] or None}
        nguoi, tong = _dung_luong(uid)
        ly_do = "phien" if p["bytes"] >= HAN_PHIEN else "nguoi" if nguoi >= HAN_NGUOI else "tong" if tong >= HAN_TONG else None
        if p["dung"] or ly_do:
            if not p["dung"]:
                p["dung"] = ly_do
                p["bytes"] += _ghi_file(p["path"], "\n[%s] DA DAT HAN MUC (%s): dung ghi, phan sau khong duoc luu.\n" % (_gio(), {"phien": "5 MB/phien", "nguoi": "100 MB/nguoi", "tong": "1 GB tong"}[ly_do]))
            p["ky_tiep"] = seq + 1
            return {"ky_tiep": p["ky_tiep"], "dung": p["dung"]}
        out = ""
        if seq > p["ky_tiep"]:
            out += "\n[%s] MAT DOAN %d-%d (khong nhan duoc tu trinh duyet)\n" % (_gio(), p["ky_tiep"], seq - 1)
        for e in ev:
            out += "\n[%s] SU KIEN: %s\n" % (_gio(), e)
        if chu:
            out += "\n[%s #%d]\n%s" % (_gio(), seq, chu)
        con = HAN_PHIEN - p["bytes"]
        b = out.encode("utf-8", "replace")
        if len(b) > con:                          # ghi do dang: cat o ranh gioi han muc, roi dung
            out = b[:con].decode("utf-8", "ignore") + "\n[%s] DA DAT HAN MUC 5 MB/phien: dung ghi.\n" % _gio()
            p["dung"] = "phien"
        p["bytes"] += _ghi_file(p["path"], out)
        p["ky_tiep"] = seq + 1
        return {"ky_tiep": p["ky_tiep"], "dung": p["dung"] or None}


def dong(uid, sid):
    with _KHOA:
        p = _phien(uid, sid)
        _ghi_file(p["path"], "\n[%s] DONG PHIEN\n" % _gio())
        del _PHIEN[sid]


# ------------------------------------------------------------------ xem (Super Admin)
def liet_ke():
    """[{uid, tep, bytes, luc}] moi nhat truoc."""
    ra = []
    try:
        for u in os.scandir(THU_MUC):
            if u.is_dir(follow_symlinks=False) and _UID.match(u.name):
                for f in os.scandir(u.path):
                    if f.is_file(follow_symlinks=False) and _TEN_FILE.match(f.name):
                        st = f.stat()
                        ra.append({"uid": u.name, "tep": f.name, "bytes": st.st_size, "luc": st.st_mtime})
    except OSError:
        pass
    return sorted(ra, key=lambda x: -x["luc"])


def doc(uid, tep):
    """Noi dung (toi da HAN_PHIEN + 4 KB). Ten khong hop le / ra ngoai thu muc -> LoiNhatKy."""
    if not (_UID.match(uid or "") and _TEN_FILE.match(tep or "")):
        raise LoiNhatKy("ten khong hop le")
    p = os.path.join(THU_MUC, uid, tep)
    try:
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)                     # khong theo symlink (khong co khoang TOCTOU giua kiem tra va mo)
    except OSError:
        raise LoiNhatKy("khong co nhat ky")
    with os.fdopen(fd, "rb") as f:
        return f.read(HAN_PHIEN + 4096).decode("utf-8", "replace")
