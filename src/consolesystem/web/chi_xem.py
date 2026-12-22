# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Che do "Chi xem" tren giao dien (2.0.11): nguoi dung chi co muc Chi xem o mot chuc nang 3 muc thi MOI nut/bieu mau/o sua dan toi thao tac ghi trong trang phai MO di va
KHONG BAM DUOC (disabled + chu thich), khong doi bam roi moi nhan 403. Co che CHUNG, re: sau moi phan hoi HTML cua nguoi da dang nhap khong phai Super Admin, gan them
(1) du lieu quyen {m, t} vao trang, (2) chi-xem.css + chi-xem.js (assets/web). JS tu vo hieu hoa, khong sua tung trang.
BACKEND van la chot chinh (core/phan_quyen.quyet_dinh); day chi la lop giao dien, hong/thieu thi backend van tra 403.
  m = "xem" khi trang hien tai thuoc chuc nang ma nguoi nay chi co muc Chi xem.
  t = bang quyen GHI theo tien to: [tien_to, 1|0] (1: duoc ghi), [regex, 1|0] cho quy tac regex; JS lay tien to khop DAI NHAT (nhu phan_quyen.chuc_nang_cua)."""
import json

from consolesystem.core import nguoidung as ND
from consolesystem.core import phan_quyen as PQ
from consolesystem.core import rbac as RB
from consolesystem.core import taisan as _taisan

_CSS = _taisan.doc("web/chi-xem.css")
_JS = _taisan.doc("web/chi-xem.js")


def bang_quyen_ghi(nc):
    """[[tien_to_hoac_regex, 0|1], ...]: 1 = nguoi nay GHI duoc o tien to do. Quy tac regex dung truoc, tien to sau, duong dan chinh xac (SUPER_GHI) = 0."""
    kq = []
    for r, cn in PQ.QUY_TAC_REGEX:
        kq.append([r.pattern, 1 if _ghi_duoc(nc, cn) else 0, "r"])
    for t, cn in PQ.TIEN_TO.items():
        kq.append([t, 1 if (bool(nc.tuy_chon.get(PQ.TIEN_TO_TUY_CHON[t])) if t in PQ.TIEN_TO_TUY_CHON else _ghi_duoc(nc, cn)) else 0, "p"])
    for p in sorted(PQ.SUPER_GHI):
        kq.append([p, 0, "e"])
    for t in RB.CONG_KHAI:
        kq.append([t, 1, "p"])
    return kq


def _ghi_duoc(nc, cn):
    if cn == PQ.DANG_NHAP:
        return True
    if cn == PQ.SUPER:
        return False
    return nc.quyen.get(cn) == "toan"


def muc_trang(nc, path):
    """'xem' khi trang thuoc chuc nang 3 muc ma nguoi nay chi co Chi xem; '' cac truong hop khac."""
    if any(path == t or path.startswith(t + "/") for t in PQ.TIEN_TO_TUY_CHON):
        return ""                                    # trang do tuy chon (khong do muc Xem/Toan): backend da chan neu thieu tuy chon
    cn = PQ.chuc_nang_cua(path)
    if cn in (None, PQ.SUPER, PQ.DANG_NHAP) or cn not in ND.CHUC_NANG:
        return ""
    return "xem" if nc.quyen.get(cn) == "xem" else ""


def chen(html, nc, path):
    """Chen khoi du lieu + CSS + JS vao HTML (truoc </body>, khong co thi cuoi chuoi). Du lieu la JSON da thoat '<' nen khong thoat duoc the script."""
    du_lieu = json.dumps({"m": muc_trang(nc, path), "t": bang_quyen_ghi(nc)}, ensure_ascii=False).replace("<", "\\u003c")
    khoi = '<style id="cs-chi-xem-css">%s</style><script id="cs-chi-xem-js">window.CS_QUYEN=%s;%s</script>' % (_CSS, du_lieu, _JS)
    i = html.rfind("</body>")
    return html + khoi if i < 0 else html[:i] + khoi + html[i:]


def dang_ky(app):
    from flask import request

    @app.after_request
    def _gan_chi_xem(resp):
        try:
            if resp.status_code != 200 or resp.direct_passthrough or resp.mimetype != "text/html" or "Content-Disposition" in resp.headers:
                return resp
            if request.endpoint == "static" or request.path.startswith("/static/"):
                return resp
            from consolesystem.web.auth import nguoi_hien_tai
            n = nguoi_hien_tai()
            nc = n["nc"] if n and not n.get("hong") else None
            if nc is None or nc.super_admin:
                return resp                      # chua dang nhap / khong xac dinh / Super Admin: khong gi de khoa
            html = resp.get_data(as_text=True)
            if "id=\"cs-chi-xem-js\"" in html:
                return resp
            resp.set_data(chen(html, nc, request.path))
        except Exception as e:                   # lop giao dien: loi khong duoc lam hong trang (backend van chan)
            print("[chi-xem] khong gan duoc: %s" % type(e).__name__, flush=True)
        return resp
