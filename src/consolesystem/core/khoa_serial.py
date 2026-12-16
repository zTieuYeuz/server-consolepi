# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""KHOA CONG CONSOLE (serial) cho nguoi dung DAU TIEN lay cong. Khoa theo CONG VAT LY (phien tmux `console-<cong>`), khong theo phien da luu; nguoi giu = tai khoan.
Chi dung thu vien chuan.

Du lieu `data/khoa-serial.json` (0600): {"cong": {<ttyUSB0>: {chu, ten, luc}}}  (chu = id tai khoan, luc = lan cuoi chu dung cong).
  - Nguoi khac: bi chan o MOI duong (ttyd /term-console, /term-phien serial-*, API phien, ban phim ao, sao luu cau hinh) cho toi khi chu nha / het han / Super Admin thu hoi.
  - "Mat ket noi" = tmux session_attached == 0. Moc luc ngat do HOOK tmux `client-detached` ghi vao tuy chon phien `@roi_luc` (phien tmux von song tiep khi dong trinh duyet);
    het HAN_MAT_KET_NOI giay ke tu moc do (hoac tu lan chu dung gan nhat, neu lon hon) thi nguoi sau duoc lay cong.
  - BAN GIAO (chu nha / het han / thu hoi / chu bi khoa-xoa): giet phien tmux -> ngat ket noi cu + xoa man hinh/lich su cu; phien moi do script mo tao lai.
  - Het han chi duoc DANH GIA luc co nguoi khac xin cong (khong co tien trinh nen)."""
import fcntl
import json
import os
import re
import subprocess
import threading
import time
from contextlib import contextmanager

from .tmuxten import chinh_xac as _tx

HAN_MAT_KET_NOI = 600
MAU_CONG = re.compile(r"tty(USB|ACM)[0-9]+")
# PHAI giong dong `tmux set-hook` trong scripts/ttyd-one.sh va scripts/phien-mo.sh (co test canh gac).
HOOK = """run-shell "tmux set-option -q -t '=#{session_name}:' @roi_luc $(date +%s)\""""
_gio = time.time                      # test thay de gia lap thoi gian
_KHOA = threading.RLock()


def thu_muc_du_lieu():
    goc = os.environ.get("CONSOLE_PI_DATA")
    if not goc:
        moi = "/var/lib/console-system"
        goc = moi if os.path.exists(os.path.join(moi, ".bo-cuc-moi")) else "/var/lib/console-pi"
    return os.path.join(goc, "data") if os.path.exists(os.path.join(goc, ".bo-cuc-moi")) else goc


def _file():
    return os.path.join(thu_muc_du_lieu(), "khoa-serial.json")


@contextmanager
def _khoa():
    """Khoa giua cac tien trinh (flask + script) va giua cac luong."""
    with _KHOA:
        os.makedirs(thu_muc_du_lieu(), exist_ok=True)
        with open(_file() + ".lock", "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            yield


def _doc():
    try:
        with open(_file(), encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("cong"), dict):
            return d
    except (OSError, ValueError):
        pass
    return {"cong": {}}


def _ghi(d):
    from .store import ghi_json
    ghi_json(_file(), d, mode=0o600, ensure_ascii=False)


def ten_tmux(dev):
    return "console-" + dev


def _trang_thai(dev):
    """-> None (tmux khong tra loi) | (so_nguoi_dang_xem, moc_roi_luc). Khong co phien/may chu tmux -> (0, 0)."""
    try:
        r = subprocess.run(["tmux", "display-message", "-p", "-t", _tx(ten_tmux(dev)), "#{session_attached} #{@roi_luc}"],
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return 0, 0
    p = (r.stdout.strip() + " ").split()
    try:
        return int(p[0]), int(p[1]) if len(p) > 1 else 0
    except ValueError:
        return None


def _het_han(g, tt):
    """tt tmux khong doc duoc -> coi la CHUA het han (nghieng ve bao ve nguoi dang giu)."""
    if tt is None or tt[0] > 0:
        return False
    return _gio() - max(tt[1], g.get("luc", 0)) >= HAN_MAT_KET_NOI


def dat_hook(dev):
    """Gan hook ghi moc luc ngat vao phien (idempotent). Scripts tao phien cung gan; day la phong ho cho phien tao tu duong khac."""
    try:
        subprocess.run(["tmux", "set-hook", "-t", _tx(ten_tmux(dev)), "client-detached", HOOK], capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass


def xoa_dem():
    """Xoa bo dem dan cua tmux (chung ca may, con lai sau khi giet phien): nguoi sau khong bam chuot giua dan ra duoc doan nguoi truoc da chep."""
    try:
        r = subprocess.run(["tmux", "list-buffers", "-F", "#{buffer_name}"], capture_output=True, text=True, timeout=5)
        for ten in r.stdout.split():
            subprocess.run(["tmux", "delete-buffer", "-b", ten], capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass


def giet(dev):
    """Ngat moi ket noi dang gan vao cong + xoa man hinh/lich su (kill phien tmux)."""
    try:
        subprocess.run(["tmux", "kill-session", "-t", _tx(ten_tmux(dev))], capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass
    xoa_dem()


def chiem(dev, chu, ten):
    """Xin cong cho `chu`. -> (True, ten) neu chu da/dang giu hoac vua lay duoc; (False, ten_nguoi_giu) neu nguoi khac dang giu.
    Lay cong tu trang thai tu do/het han = BAN GIAO: giet phien tmux cu (man hinh cu khong de lai)."""
    if not MAU_CONG.fullmatch(dev or "") or not chu:
        return False, ""
    with _khoa():
        d = _doc()
        g = d["cong"].get(dev)
        gio = _gio()
        if g and g["chu"] == chu:
            if gio - g.get("luc", 0) > 30 or (ten and ten != g.get("ten")):
                g["luc"], g["ten"] = gio, ten or g.get("ten", "")
                _ghi(d)
                dat_hook(dev)                   # chi khi lam moi (ttyd goi /_auth rat nhieu lan moi ket noi)
            return True, g["ten"]
        if g:
            tt = _trang_thai(dev)
            if not _het_han(g, tt):
                if tt and tt[0] > 0 and gio - g.get("luc", 0) > 30:      # chu van dang xem: ghi nhan de moc het han khong lui
                    g["luc"] = gio
                    _ghi(d)
                return False, g.get("ten", "")
        giet(dev)
        d["cong"][dev] = {"chu": chu, "ten": ten or "", "luc": gio}
        _ghi(d)
        return True, ten or ""


def nguoi_giu(dev):
    """{chu, ten} cua nguoi dang giu cong, None neu cong tu do hoac nguoi giu het han (chi doc, khong doi gi)."""
    with _khoa():
        g = _doc()["cong"].get(dev)
    if not g or _het_han(g, _trang_thai(dev)):
        return None
    return {"chu": g["chu"], "ten": g.get("ten", "")}


def la_chu(dev, chu):
    """True neu `chu` la nguoi giu cong (ke ca da het han nhung chua co ai lay). Dung cho API chi chu moi duoc goi (dan lenh, log, ngat...)."""
    if not chu or not MAU_CONG.fullmatch(dev or ""):
        return False
    with _khoa():
        g = _doc()["cong"].get(dev)
    return bool(g and g["chu"] == chu)


def _go(dev, chu=None):
    """Go ban ghi + giet phien. `chu` cho: chi go khi dung nguoi giu (kiem va go trong CUNG mot lan khoa, khong de nguoi khac lay giua chung)."""
    with _khoa():
        d = _doc()
        g = d["cong"].get(dev)
        if g is None or (chu is not None and g["chu"] != chu):
            return False
        del d["cong"][dev]
        _ghi(d)
        giet(dev)
    return True


def nha(dev, chu):
    """Chu tu nha cong. -> (ok, loi)."""
    if not chu or not MAU_CONG.fullmatch(dev or "") or not _go(dev, chu):
        return False, "Bạn không phải người đang giữ cổng này."
    return True, ""


def thu_hoi(dev):
    """Super Admin thu hoi (kiem quyen o noi goi). -> (ok, loi)."""
    if not MAU_CONG.fullmatch(dev or ""):
        return False, "Tên cổng không hợp lệ."
    return (True, "") if _go(dev) else (False, "Cổng này đang rảnh, không có ai giữ.")


def dong_cua(ten):
    """Moc cua phien_co_chu.MOC_DONG_THEO_TEN: tai khoan `ten` bi khoa/xoa/doi mat khau -> nha cong no giu. Tra danh sach phien tmux (da nha) de noi goi giet."""
    ra = []
    with _khoa():
        d = _doc()
        for dev, g in list(d["cong"].items()):
            if g.get("ten") == ten:
                del d["cong"][dev]
                ra.append(ten_tmux(dev))
        if ra:
            _ghi(d)
            xoa_dem()
    return ra
