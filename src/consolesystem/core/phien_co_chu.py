# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""PHIEN KET NOI CO CHU (2.0.10 GD6). Mot phien dang mo (SSH/Telnet toi thiet bi mang) thuoc ve MOT nguoi dung; ve phien ngau nhien 16 hex gan voi chu.
Chi dung thu vien chuan (script phien-ve-tra.py nap module nay khi ttyd mo phien -> khong keo flask).

Du lieu `data/phien-dang-mo.json` (0600): {ve: {chu, ma, ten, loai, tmux, che: 'rw'|'ro', tao_luc, hoat_dong_luc, [het, cua]}}.
  - ve 'v<16 hex>'. Che 'rw': phien cua chinh `chu`. Che 'ro': ve XEM chi-doc ngan han (Super Admin xem phien nguoi khac) tro toi tmux cua nguoi kia.
  - tmux 'p-<chu8>-<ma>': hai nguoi mo cung thiet bi = hai phien tmux khac nhau.
  - `chu` la uid (12 hex) hoac 'cuc-bo' (man hinh cuc bo tren Pi) hoac 'ao-<ten>' (tai khoan he thong chua co ban ghi).
Gioi han Pi: toi da TOI_DA_MOI_NGUOI phien/nguoi, TOI_DA_TONG phien; phien khong hoat dong qua HAN_RANH bi dong (gia tri CHUA KIEM tai that)."""
import json
import os
import re
import secrets
import subprocess
import threading
import time

from .tmuxten import chinh_xac as _tx

TOI_DA_MOI_NGUOI = 8
TOI_DA_TONG = 24
HAN_RANH = 8 * 3600
HAN_XEM = 600
MAU_VE = re.compile(r"v[0-9a-f]{16}")
MAU_CHU = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
MAU_MA = re.compile(r"[a-z0-9][a-zA-Z0-9-]{0,47}")
_KHOA = threading.RLock()


def thu_muc_du_lieu():
    goc = os.environ.get("CONSOLE_PI_DATA")
    if not goc:
        moi = "/var/lib/console-system"
        goc = moi if os.path.exists(os.path.join(moi, ".bo-cuc-moi")) else "/var/lib/console-pi"
    return os.path.join(goc, "data") if os.path.exists(os.path.join(goc, ".bo-cuc-moi")) else goc


def _file():
    return os.path.join(thu_muc_du_lieu(), "phien-dang-mo.json")


def chu_hop_le(chu):
    return bool(MAU_CHU.fullmatch(chu or ""))


def ten_tmux(chu, ma):
    """Ten tmux cua phien (chu, ma) thiet bi mang. chu da duoc kiem, ma theo MAU_MA."""
    if not chu_hop_le(chu) or not MAU_MA.fullmatch(ma or ""):
        raise ValueError("chu/ma phien khong hop le")
    return "p-%s-%s" % (chu[:8], ma)


def _doc():
    try:
        with open(_file(), encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("ve"), dict):
            return d
    except (OSError, ValueError):
        pass
    return {"ve": {}}


def _ghi(d):
    from .store import ghi_json
    f = _file()
    os.makedirs(os.path.dirname(f), exist_ok=True)
    ghi_json(f, d, mode=0o600, ensure_ascii=False)


def tmux_song(ten):
    try:
        return subprocess.run(["tmux", "has-session", "-t", _tx(ten)], capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


MOC_DONG_THEO_TEN = []      # cac ham ten -> tap tmux can giet; tinh nang khac (terminal SSH) tu dang ky, tranh phu thuoc nguoc goi


def dong_theo_ten(ten):
    """Dong moi terminal rieng cua nguoi dung `ten` ngoai phien thiet bi (vd terminal SSH). Loi mot moc khong chan cac moc khac."""
    for h in MOC_DONG_THEO_TEN:
        try:
            for t in h(ten):
                tmux_giet(t)
        except Exception as e:                                # noqa: BLE001
            print("[phien] khong dong duoc terminal rieng cua user: %s" % type(e).__name__, flush=True)


def tmux_giet(ten):
    try:
        subprocess.run(["tmux", "kill-session", "-t", _tx(ten)], capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass


def _don(d, gio, dang_chay):
    """Bo ve het han (xem), ve cua phien da chet, phien rang qua HAN_RANH (giet tmux). Tra True neu doi."""
    doi = False
    for ve, p in list(d["ve"].items()):
        het = p.get("che") == "ro" and p.get("het", 0) < gio
        chet = p.get("che") == "rw" and p.get("tao_luc", 0) + 30 < gio and not dang_chay(p["tmux"])
        ranh = p.get("che") == "rw" and gio - p.get("hoat_dong_luc", p.get("tao_luc", 0)) > HAN_RANH
        if het or chet or ranh:
            if ranh:
                tmux_giet(p["tmux"])
            del d["ve"][ve]
            doi = True
    return doi


def tao_ve(chu, ma, ten="", loai="ssh", gio=None, dang_chay=tmux_song):
    """Ve phien 'rw' cho (chu, ma): dung lai ve cu neu da co (mo lai tab = vao dung phien cu). Tra (ve, tmux). ValueError (tieng Viet) neu qua han muc."""
    gio = time.time() if gio is None else gio
    tmux = ten_tmux(chu, ma)
    with _KHOA:
        d = _doc()
        _don(d, gio, dang_chay)
        for ve, p in d["ve"].items():
            if p.get("che") == "rw" and p["chu"] == chu and p["ma"] == ma:
                p["hoat_dong_luc"] = gio
                _ghi(d)
                return ve, p["tmux"]
        cua_toi = [p for p in d["ve"].values() if p.get("che") == "rw" and p["chu"] == chu]
        if len(cua_toi) >= TOI_DA_MOI_NGUOI:
            raise ValueError("Bạn đang mở %d phiên (tối đa %d). Đóng bớt phiên rồi mở tiếp." % (len(cua_toi), TOI_DA_MOI_NGUOI))
        if sum(1 for p in d["ve"].values() if p.get("che") == "rw") >= TOI_DA_TONG:
            raise ValueError("Thiết bị đang có quá nhiều phiên mở (tối đa %d, Pi yếu). Thử lại sau." % TOI_DA_TONG)
        ve = "v" + secrets.token_hex(8)
        d["ve"][ve] = {"chu": chu, "ma": ma, "ten": str(ten)[:60], "loai": loai, "tmux": tmux, "che": "rw", "tao_luc": gio, "hoat_dong_luc": gio}
        _ghi(d)
        return ve, tmux


def tao_ve_xem(nguoi_xem, ve_dich, gio=None):
    """Ve XEM chi-doc ngan han cho `nguoi_xem` toi phien `ve_dich` cua nguoi khac. Tra (ve, ban_ghi_dich) hoac (None, None)."""
    gio = time.time() if gio is None else gio
    with _KHOA:
        d = _doc()
        dich = d["ve"].get(ve_dich)
        if not dich or dich.get("che") != "rw" or not tmux_song(dich["tmux"]):
            return None, None
        d["ve"] = {k: v for k, v in d["ve"].items() if not (v.get("che") == "ro" and v["chu"] == nguoi_xem and v.get("ve_dich") == ve_dich)}
        ve = "v" + secrets.token_hex(8)
        d["ve"][ve] = {"chu": nguoi_xem, "ma": dich["ma"], "ten": dich.get("ten", ""), "loai": dich.get("loai", ""), "tmux": dich["tmux"], "che": "ro",
                       "tao_luc": gio, "het": gio + HAN_XEM, "cua": dich["chu"], "ve_dich": ve_dich}
        _ghi(d)
        return ve, dict(dich)


def tra_ve(ve, gio=None):
    """Ban ghi cua ve con hieu luc, hoac None. Ve xem het han coi nhu khong co."""
    gio = time.time() if gio is None else gio
    if not MAU_VE.fullmatch(ve or ""):
        return None
    p = _doc()["ve"].get(ve)
    if not p or (p.get("che") == "ro" and p.get("het", 0) < gio):
        return None
    return p


def cham(ve, gio=None):
    gio = time.time() if gio is None else gio
    with _KHOA:
        d = _doc()
        if ve in d["ve"]:
            d["ve"][ve]["hoat_dong_luc"] = gio
            _ghi(d)


def danh_sach(chu=None, gio=None, dang_chay=tmux_song):
    """Cac ve 'rw' dang song (chu=None: tat ca - chi Super Admin duoc goi) kem trang thai."""
    gio = time.time() if gio is None else gio
    with _KHOA:
        d = _doc()
        if _don(d, gio, dang_chay):
            _ghi(d)
        return [dict(p, ve=ve) for ve, p in d["ve"].items() if p.get("che") == "rw" and (chu is None or p["chu"] == chu)]


def dong_ve(ve, chu=None):
    """Dong phien (giet tmux + bo ve). chu != None: chi dong neu la chu (hoac ve xem cua chu). Tra True neu da dong."""
    with _KHOA:
        d = _doc()
        p = d["ve"].get(ve)
        if not p or (chu is not None and p["chu"] != chu):
            return False
        if p.get("che") == "rw":
            tmux_giet(p["tmux"])
            d["ve"] = {k: v for k, v in d["ve"].items() if k != ve and v.get("ve_dich") != ve}
        else:
            del d["ve"][ve]
        _ghi(d)
        return True


def dong_tat_ca_cua(chu):
    """Chan/xoa nguoi dung: dong moi phien cua ho (va ve xem ho dang cam). Tra so phien da dong."""
    n = 0
    with _KHOA:
        d = _doc()
        for ve, p in list(d["ve"].items()):
            if p["chu"] == chu or p.get("cua") == chu:
                if p.get("che") == "rw":
                    tmux_giet(p["tmux"])
                    n += 1
                del d["ve"][ve]
        _ghi(d)
    return n


def dong_theo_ma(chu, ma):
    """Xoa thiet bi / ngat: dong phien (chu, ma) neu co."""
    with _KHOA:
        d = _doc()
        for ve, p in list(d["ve"].items()):
            if p.get("che") == "rw" and p["chu"] == chu and p["ma"] == ma:
                tmux_giet(p["tmux"])
                d["ve"] = {k: v for k, v in d["ve"].items() if k != ve and v.get("ve_dich") != ve}
        _ghi(d)


# ---- ma 'ssh-<hex>' / 'xem-<hex>' cua tinh nang /ssh (2.0.7): doc ssh-phien.json de cong /_auth gan ma voi nguoi dung (ma khong con la bearer token)
def tra_ma_ssh(ma):
    try:
        with open(os.path.join(thu_muc_du_lieu(), "ssh-phien.json"), encoding="utf-8") as f:
            return (json.load(f).get("phien") or {}).get(ma)
    except (OSError, ValueError, AttributeError):
        return None
