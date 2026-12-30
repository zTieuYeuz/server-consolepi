# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Ghi/doc tren o USB bang quyen root ma khong di theo lien ket dat san tren o."""
import os


def thu_muc_usb(mnt, ten):
    """Tao <mnt>/<ten>. Tra None neu do la lien ket (USB tro ve /etc...)."""
    d = os.path.join(mnt, ten)
    os.makedirs(d, exist_ok=True)
    return d if os.path.realpath(d) == os.path.join(os.path.realpath(mnt), ten) else None


def bo_muc_cu(path):
    """Bo muc dang nam o path (lien ket thi chi bo lien ket) truoc khi ghi moi."""
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def mo_moi(path, mode):
    """mode 'x'/'xb' (O_EXCL): khong bao gio ghi xuyen qua lien ket."""
    bo_muc_cu(path)
    return open(path, mode)
