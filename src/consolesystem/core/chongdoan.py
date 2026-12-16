# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Chong doan mat khau dang nhap (2.0.8 V2-1): dem that bai theo TEN dang nhap va theo IP, khoa tam co he so tang dan.
Khoa theo CAP (ten, IP) va theo IP; khoa theo TEN chi la lop phu (nguong cao) va KHONG chan cap (ten, IP) da tung dang nhap thanh cong, de ke ngoai biet ten khong khoa duoc nguoi that.
Giu cho (thu/xong) trong cung khoa de N yeu cau song song khong cung qua kiem tra. Khong ngu (sleep) trong worker; tu choi ngay kem so giay cho. Khoa chi la TAM THOI (toi da 5 phut) de khong bien thanh tu choi dich vu vinh vien.
2.0.15 (truoc khi public): trang thai LUU XUONG DIA (chong-doan.json, 0600) de khoi dong lai dich vu khong xoa khoa. Doc luc dung dau tien, co gioi han kich thuoc,
bo muc hong, ep han khoa <= KHOA_TOI_DA (tep sua/dong ho nhay khong tao khoa dai); loi doc/ghi chi ghi nhat ky, dang nhap van chay (bo nho). Ghi giam tai (5 giay/lan,
nhung ghi NGAY khi mot khoa bat dau). Quan tri tai may: `nguoidung-cuu-ho.py --mo-khoa-dang-nhap` xoa tep; dich vu dang chay thay tep doi/mat thi doc lai/bo nho."""
import ipaddress
import json
import os
import threading
import time

from consolesystem.core import duongdan as DD
from consolesystem.core.nhatky import bo_qua as _bo_qua
from consolesystem.core.store import ghi_json

NGUONG_CAP = 5            # that bai truoc khi khoa tam theo cap (ten, IP)
NGUONG_IP = 15            # theo IP (nhieu ten tu mot may)
NGUONG_TEN = 20           # theo ten tren moi IP (ke tan cong phan tan); cao hon, va cap da quen bo qua
CUA_SO = 900              # giay: that bai cu hon thi bi quen
KHOA_DAU = 30             # giay khoa o lan vuot nguong dau, nhan doi moi lan tiep
KHOA_TOI_DA = 300
HAN_QUEN = 30 * 86400     # cap (ten, IP) da dang nhap dung duoc nho chung nay
TOI_DA_MUC = 5000
TOI_DA_TEP = 6_000_000    # byte: tep lon hon thi bo qua (khong nap)
GHI_TOI_DA = 5_000_000    # byte: tep CHUNG TA ghi khong bao gio vuot muc nay (< TOI_DA_TEP)
GHI_CACH = 5.0            # giay giua hai lan ghi (tru khi mot khoa vua bat dau)
FILE = None               # None = <thu muc du lieu>/chong-doan.json (test/cuu ho dat duong dan khac)

_khoa_lock = threading.Lock()
_ds = {}                  # khoa -> [so_that_bai (ke ca dang thu), lan_cuoi, den_luc_khoa]
_quen = {}                # (ten, ip) -> luc dang nhap dung gan nhat
_ghi_lock = threading.Lock()
_mtime = ["chua-nap"]     # mtime_ns tep lan cuoi thay (None = khong co tep); khac gia tri hien tai = quan tri sua/xoa tu ben ngoai -> doc lai
_ghi_cuoi = [0.0]


def _duong():
    return FILE or os.path.join(DD.THU_MUC_DU_LIEU, "chong-doan.json")


def _mtime_tep():
    try:
        return os.stat(_duong()).st_mtime_ns
    except FileNotFoundError:
        return None


def _doc_tep(bay_gio):
    """Nap tu tep vao _ds/_quen (da giu _khoa_lock). Moi loi -> bo qua, giu rong."""
    _ds.clear()
    _quen.clear()
    try:
        with open(_duong(), "rb") as f:
            tho = f.read(TOI_DA_TEP + 1)
        if len(tho) > TOI_DA_TEP:
            raise ValueError("tep chong-doan qua lon, bo qua")
        d = json.loads(tho.decode("utf-8"))
        for k, v in list(d.get("ds", {}).items())[:TOI_DA_MUC]:
            try:                                                 # muc hong: bo RIENG muc do, giu cac muc con lai
                n, cuoi, den = (float(x) for x in v)
                if not (isinstance(k, str) and len(k) <= 200 and all(x == x and abs(x) < 1e12 for x in (n, cuoi, den))):
                    continue
                cuoi, den = min(cuoi, bay_gio), min(den, bay_gio + KHOA_TOI_DA)
                if den > bay_gio or bay_gio - cuoi <= CUA_SO:
                    _ds[k] = [max(0, min(int(n), 10_000)), cuoi, den if den > bay_gio else 0]
            except (ValueError, TypeError):
                continue
        for m in list(d.get("quen", []))[:TOI_DA_MUC]:
            try:
                t, ip, luc = m
                if isinstance(t, str) and isinstance(ip, str) and 0 < float(luc) <= bay_gio and bay_gio - float(luc) < HAN_QUEN:
                    _quen[(t[:64], ip[:64])] = float(luc)
            except (ValueError, TypeError):
                continue
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, AttributeError, UnicodeDecodeError) as e:
        _ds.clear()
        _quen.clear()
        _bo_qua(e, "chongdoan")
    _mtime[0] = _mtime_tep()


def _dong_bo(bay_gio):
    """Goi dau moi thu()/xong() (giu _khoa_lock): lan dau nap tep; sau do tep bi sua/xoa ben ngoai (quan tri go khoa) thi nap lai."""
    if _ghi_lock.locked():                                       # chinh minh dang ghi (mtime doi truoc khi ghi nho): khong coi la sua tu ben ngoai
        return
    try:
        m = _mtime_tep()
    except OSError as e:
        _bo_qua(e, "chongdoan")
        return
    if _mtime[0] != m:
        _doc_tep(bay_gio)


def _luu(ngay):
    """Ghi trang thai xuong dia (goi SAU khi nha _khoa_lock). ngay=False: toi da mot lan / GHI_CACH. Loi chi ghi nhat ky."""
    if not ngay and time.monotonic() - _ghi_cuoi[0] < GHI_CACH:
        return
    with _ghi_lock:                                              # chup trang thai TRONG khoa ghi: hai luong khong ghi de ban cu len ban moi
        with _khoa_lock:
            bay_gio = time.time()
            ds = sorted(_ds.items(), key=lambda kv: (kv[1][2] > bay_gio, kv[1][1]), reverse=True)[:TOI_DA_MUC]       # muc DANG KHOA luon duoc giu truoc
            quen = sorted(_quen.items(), key=lambda kv: kv[1], reverse=True)[:TOI_DA_MUC]
        try:
            while True:                                          # tep ghi ra LUON nho hon gioi han doc (khong thi lan khoi dong sau bo ca tep = mat khoa)
                obj = {"v": 1, "ds": dict(ds), "quen": [[t, i, luc] for (t, i), luc in quen]}
                if len(json.dumps(obj, ensure_ascii=False).encode("utf-8")) <= GHI_TOI_DA:
                    break
                n_khoa = sum(1 for _k, v in ds if v[2] > bay_gio)
                if quen:                                         # cat truoc: danh sach "da dang nhap dung", roi muc chua khoa; KHONG BAO GIO cat muc dang khoa
                    quen = quen[:len(quen) * 4 // 5]
                elif len(ds) > n_khoa:
                    ds = ds[:max(n_khoa, len(ds) * 4 // 5)]
                else:
                    break                                        # chi con muc dang khoa: toi da TOI_DA_MUC x ~330 byte (< TOI_DA_TEP)
            ghi_json(_duong(), obj, mode=0o600, ensure_ascii=False)
            _ghi_cuoi[0] = time.monotonic()
            with _khoa_lock:
                _mtime[0] = _mtime_tep()
        except OSError as e:
            _ghi_cuoi[0] = time.monotonic()                      # dung ghi lai moi yeu cau khi dia hong
            _bo_qua(e, "chongdoan")


def _bo_loopback(ip):
    try:
        return ipaddress.ip_address(ip).is_loopback
    except ValueError:
        return False


def ip_khach(remote_addr, headers):
    """IP that cua khach. Qua Cloudflare Tunnel nginx chi thay 127.0.0.1; khi do (va CHI khi do) tin Cf-Connecting-Ip
    (ket noi tu LAN vao nginx co remote_addr khong phai loopback nen khong gia mao duoc)."""
    ip = ((headers.get("X-Real-IP") or remote_addr or "").strip())
    if _bo_loopback(ip):
        cf = (headers.get("Cf-Connecting-Ip") or "").strip()
        try:
            ipaddress.ip_address(cf)
            return cf
        except ValueError:
            return ip
    return ip


def _n(ten):
    return (ten or "").strip().lower()[:64]


def _cac_khoa(ten, ip):
    """[(khoa, nguong)] ap dung. Cap (ten, IP) luon co; IP chi khi la IP that (loopback dung chung -> bo); ten la lop phu."""
    ks = [("p:%s|%s" % (_n(ten), ip or "-"), NGUONG_CAP), ("t:" + _n(ten), NGUONG_TEN)]
    if ip and not _bo_loopback(ip):
        ks.append(("i:" + ip, NGUONG_IP))
    return ks


def _tin(ten, ip, bay_gio):
    """Cap (ten, IP) da dang nhap dung gan day (chi IP that moi duoc nho)."""
    if not ip or _bo_loopback(ip):
        return False
    t = _quen.get((_n(ten), ip))
    return bool(t and bay_gio - t < HAN_QUEN)


def _quet(bay_gio):
    """Don bo nho khi qua day. KHONG bao gio xoa muc DANG KHOA (se mo khoa som cho ke tan cong)."""
    if len(_ds) > TOI_DA_MUC:
        for k in [k for k, v in _ds.items() if bay_gio - v[1] > CUA_SO and v[2] <= bay_gio]:
            del _ds[k]
        con_xoa_duoc = sorted((k for k, v in _ds.items() if v[2] <= bay_gio), key=lambda k: _ds[k][1])
        for k in con_xoa_duoc:
            if len(_ds) <= TOI_DA_MUC:
                break
            del _ds[k]
    if len(_quen) > TOI_DA_MUC:
        for k in sorted(_quen, key=_quen.get)[:len(_quen) - TOI_DA_MUC]:
            del _quen[k]


def thu(ten, ip, bay_gio=None):
    """Xin phep thu mot mat khau. Tra (so_giay_cho, the). cho > 0: bi khoa, KHONG duoc goi PAM. Neu duoc phep, lan thu da duoc TINH la mot that bai
    (giu cho nguyen tu trong cung khoa) -> N yeu cau song song khong cung qua; goi xong(the, ...) de hoan lai khi dung/loi he thong."""
    bay_gio = time.time() if bay_gio is None else bay_gio
    tin = None
    khoa_moi = False
    with _khoa_lock:
        _dong_bo(bay_gio)
        tin = _tin(ten, ip, bay_gio)
        _quet(bay_gio)
        cho = 0
        ks = _cac_khoa(ten, ip)
        for k, _ng in ks:
            if tin and k.startswith("t:"):
                continue                                       # cap da quen: khong bi khoa vi ke khac do ten
            v = _ds.get(k)
            if v and v[2] > bay_gio:
                cho = max(cho, int(v[2] - bay_gio) + 1)
        if cho:
            return cho, None
        da = []
        for k, ng in ks:
            v = _ds.get(k)
            if not v or bay_gio - v[1] > CUA_SO:
                v = [0, bay_gio, 0]
            v[0] += 1
            v[1] = bay_gio
            if v[0] >= ng:
                v[2] = bay_gio + min(KHOA_TOI_DA, KHOA_DAU * (2 ** min(v[0] - ng, 10)))
                khoa_moi = True
            _ds[k] = v
            da.append((k, ng))
        the = (ten, ip, da)
    _luu(khoa_moi)
    return 0, the


def xong(the, ket_qua, bay_gio=None):
    """ket_qua: 'dung' (hoan lai cho + nho cap (ten, IP)), 'loi' (loi he thong, khong tinh la doan: hoan lai), 'sai' (giu la that bai)."""
    if not the or ket_qua == "sai":
        return
    bay_gio = time.time() if bay_gio is None else bay_gio
    ten, ip, da = the
    with _khoa_lock:
        _dong_bo(bay_gio)
        for k, ng in da:
            v = _ds.get(k)
            if not v:
                continue
            if ket_qua == "dung" and k.startswith("p:"):
                del _ds[k]                                     # dang nhap dung: xoa bo dem cua cap
                continue
            v[0] = max(0, v[0] - 1)
            if v[0] < ng:
                v[2] = 0
        if ket_qua == "dung" and ip and not _bo_loopback(ip):
            _quen[(_n(ten), ip)] = bay_gio
    _luu(False)


def xoa_het():
    """Xoa sach (bo nho + tep). Cuu ho tai may va test dung."""
    with _ghi_lock, _khoa_lock:
        _ds.clear()
        _quen.clear()
        try:
            os.remove(_duong())
        except FileNotFoundError:
            pass
        except OSError as e:
            _bo_qua(e, "chongdoan")
        _mtime[0] = _mtime_tep()
