# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""KHO PHIEN DA LUU RIENG TUNG USER (data/phien/<chu>.json, 0600; 2.0.10 GD6). Tach ra core (2.0.11) de trang Phien ket noi (SSH/Telnet/Serial)
va trang Remote Desktop (RDP) dung chung MOT kho ma khong tinh nang nao import tinh nang kia. Mat khau trong kho la goi AES-GCM (core/mat_khau_thiet_bi.py);
cong_khai() la ban duy nhat duoc gui ra trinh duyet: KHONG kem mat khau, chi co_mat_khau."""
import json
import os

from consolesystem.core import duongdan as DD
from consolesystem.core import phien_co_chu as PV

THU_MUC = os.path.join(DD.THU_MUC_DU_LIEU, "phien")
COT_CONG_KHAI = ("ma", "ten", "loai", "host", "port", "user", "cong", "baud", "nhom", "ghi_chu", "domain", "security")


def file_chu(chu):
    if not PV.chu_hop_le(chu):
        raise ValueError("chu phien khong hop le")
    return os.path.join(THU_MUC, chu + ".json")


def doc(chu):
    try:
        with open(file_chu(chu), encoding="utf-8") as f:
            d = json.load(f)
            if isinstance(d.get("phien"), list):
                return _tach_nhom(d)
    except (OSError, ValueError):
        pass
    return {"phien": [], "nhom_ds": [], "nhom_rdp_ds": []}


def khoa_nhom(loai):
    """Khoa danh sach nhom da tao: Remote Desktop mot danh sach, SSH/Telnet/Serial mot danh sach."""
    return "nhom_rdp_ds" if loai == "rdp" else "nhom_ds"


def _tach_nhom(d):
    """Kho tu truoc 2.0.13 (mot danh sach nhom dung chung): chep du ten nhom sang CA HAI. Lam ngay luc doc, truoc moi thao tac sua,
    de xoa/doi ten mot ben khong lam mat ben kia; may giu nguyen nhom."""
    if "nhom_rdp_ds" not in d:
        chung = list(d.get("nhom_ds") or []) + [p.get("nhom") for p in d["phien"] if p.get("nhom")]
        d["nhom_ds"], d["nhom_rdp_ds"] = list(chung), list(chung)
    return d


def ghi(chu, d):
    from consolesystem.core.store import ghi_json
    f = file_chu(chu)
    os.makedirs(os.path.dirname(f), mode=0o700, exist_ok=True)
    os.chmod(os.path.dirname(f), 0o700)
    ghi_json(f, d, mode=0o600, ensure_ascii=False, indent=1)


def cong_khai(p):
    """Ban an toan de gui ra trinh duyet - KHONG kem mat khau."""
    d = {k: p.get(k, "") for k in COT_CONG_KHAI}
    d["co_mat_khau"] = bool(p.get("mk"))
    return d


def tim(chu, ma, loai=None):
    """Ban ghi `ma` CUA CHINH `chu` (khong phai phien tam), loc theo loai neu co. None neu khong co."""
    return next((x for x in doc(chu)["phien"] if x.get("ma") == ma and not x.get("tam") and (loai is None or x.get("loai") == loai)), None)
