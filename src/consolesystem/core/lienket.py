# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Ghi/doc tren o USB bang quyen root ma khong di theo lien ket dat san tren o."""
import os
import stat


def thu_muc_usb(mnt, ten):
    """Tao <mnt>/<ten>. Tra None neu do la lien ket (USB tro ve /etc...)."""
    d = os.path.join(mnt, ten)
    os.makedirs(d, exist_ok=True)
    return d if os.path.realpath(d) == os.path.join(os.path.realpath(mnt), ten) else None


def bo_muc_cu(path, dir_fd=None):
    """Bo muc dang nam o path (lien ket thi chi bo lien ket) truoc khi ghi moi."""
    try:
        os.remove(path, dir_fd=dir_fd)
    except FileNotFoundError:
        pass


def mo_moi(path, mode, dir_fd=None):
    """mode 'x'/'xb' (O_EXCL): khong bao gio ghi xuyen qua lien ket."""
    bo_muc_cu(path, dir_fd)
    return open(path, mode, opener=lambda p, co: os.open(p, co, 0o666, dir_fd=dir_fd))


def mo_thu_muc(d, trong_may):
    """Giu thu muc bang descriptor: moi thao tac sau do di theo dung thu muc nay, khong tra lai duong dan.
    Thu muc 'trong_may' (the nho) duoc phep la lien ket do quan tri dat; thu muc tren USB thi khong."""
    if d == trong_may:
        d = os.path.realpath(d)
    return os.open(d, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)


def mo_doc(dir_fd, ten):
    """Mo tep thuong de doc; None neu khong co, la lien ket hoac khong phai tep thuong."""
    try:
        fd = os.open(ten, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    except (OSError, ValueError):       # ValueError: ten co ky tu rong
        return None
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        return None
    return os.fdopen(fd, "rb")


def gui_tep(d, trong_may, ten):
    """Tra ve tep <d>/<ten> de tai xuong (co Range), phat tu tep da mo; 404 neu khong mo an toan duoc."""
    from flask import abort, request, send_file
    try:
        dir_fd = mo_thu_muc(d, trong_may)
    except OSError:
        abort(404)
    try:
        f = mo_doc(dir_fd, ten)
    finally:
        os.close(dir_fd)
    if f is None:
        abort(404)
    st = os.fstat(f.fileno())
    resp = send_file(f, as_attachment=True, download_name=ten, last_modified=st.st_mtime)
    resp.content_length = st.st_size
    return resp.make_conditional(request, accept_ranges=True, complete_length=st.st_size)
