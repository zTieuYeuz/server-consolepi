# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Phat tep cho tai xuong ma khong di theo lien ket (thu muc co the nam tren o USB)."""
import os

from flask import abort, request, send_file

from consolesystem.core.lienket import mo_doc, mo_thu_muc


def gui_tep(d, trong_may, ten):
    """Tra ve tep <d>/<ten> (co Range), phat tu tep da mo; 404 neu khong mo an toan duoc."""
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
    try:
        st = os.fstat(f.fileno())
        # conditional=False: chi xet dieu kien mot lan o duoi, khi da co ETag va do dai
        resp = send_file(f, as_attachment=True, download_name=ten, last_modified=st.st_mtime,
                         etag=f"{st.st_mtime_ns}-{st.st_size}", conditional=False)
        resp.content_length = st.st_size
        return resp.make_conditional(request, accept_ranges=True, complete_length=st.st_size)
    except BaseException:       # vd Range sai (416): dong ngay, tep con mo tren o FAT32 thi xoa de hong o
        f.close()
        raise
