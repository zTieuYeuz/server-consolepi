# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Header bao mat chung cho MOI phan hoi (2.0.15), va cookie phien theo giao thuc.

* Header: dat bang setdefault - trang nao tu dat header rieng (vd rdp.py Referrer-Policy, trang serial may khach Permissions-Policy) thi giu.
  CSP chi gom lenh KHONG anh huong script/style noi tuyen cua giao dien (frame-ancestors/base-uri/object-src), khong dat script-src.
  KHONG co HSTS: cong 80 phai tiep tuc dung duoc (HSTS lam trinh duyet ep https ca cho http cung ten).
* Cookie phien: https -> ten rieng `__Host-cs-session` + Secure; http -> ten cu `session`, khong Secure. LY DO ten rieng: trinh duyet khong cho trang http
  ghi de cookie Secure CUNG TEN -> neu https va http dung chung ten thi sau khi vao https, dang nhap http cung dia chi bi hong. Hai ten song song.
  nginx /_auth phai gui X-Forwarded-Proto (ProxyFix doc no) thi moi chon dung cookie.
"""
import re
from urllib.parse import urlsplit

from flask import abort, request
from flask.sessions import SecureCookieSessionInterface

TEN_COOKIE_HTTPS = "__Host-cs-session"
HEADER = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "same-origin",
    "Content-Security-Policy": "frame-ancestors 'self'; base-uri 'self'; object-src 'none'",
    "Permissions-Policy": "serial=()",
}


class PhienTheoGiaoThuc(SecureCookieSessionInterface):
    def get_cookie_name(self, app):
        return TEN_COOKIE_HTTPS if request.is_secure else super().get_cookie_name(app)

    def get_cookie_secure(self, app):
        return request.is_secure


# GET co TAC DUNG PHU (dang xuat, tao/tai goi, ghi nhat ky, dot ma cai...). Trang cung nguon (vd status page Kuma duoi /giam-sat/app/, noi dung do nguoi dung nhap) co the nhung
# <img src=/logout>, CSS url(), iframe de goi chung bang phien cua nguoi xem. Chi cho DIEU HUONG that (go dia chi, bam lien ket/nut, tai ve).
_GET_PHU = re.compile(r"^/(logout|settings/sao-luu|uem/may/[^/]+/duyet-file/tai|rustdesk/vnc/tai/[^/]+|phien/api/csv/xuat|deployos/wizard/bat-dau)$")
_GET_PHU_AGENT = re.compile(r"^/uem/agent/cai/[^/]+\.ps1$")      # PowerShell tren may Windows goi (khong co Accept/Sec-Fetch): chi chan theo Sec-Fetch + Referer
_TIEN_TO_GIAM_SAT = ("/giam-sat/app/", "/wazuh/")      # trang cung nguon co the chua noi dung do nguoi dung/agent day len (ten agent, log)


def _chan_get_tac_dung_phu():
    """403 neu GET nhay cam den tu the nhung / trang Giam sat. Lop 1 (https, trinh duyet gui Sec-Fetch-*): chi Sec-Fetch-Dest 'document' duoc qua (img/css/iframe/fetch bi chan). Lop 2 (http LAN cong 80 khong co Sec-Fetch):
    Referer tu /giam-sat/app/ -> chan; khong Sec-Fetch ma Accept khong xin text/html (the img/css) -> chan.
    GIOI HAN (da thu Chromium that): trang Giam sat tu dat no-referrer roi dieu huong the (meta refresh / lien ket) toi /logout van lot qua o CA https lan http (Dest van la document); img/css/font/script/iframe va dieu huong co Referer tu /giam-sat/app/ thi bi chan. Muon chan het phai doi GET thanh POST."""
    if request.method not in ("GET", "HEAD"):
        return None
    agent = _GET_PHU_AGENT.match(request.path)
    if not agent and not _GET_PHU.match(request.path):
        return None
    dest = request.headers.get("Sec-Fetch-Dest")
    if dest is not None:
        if dest != "document":      # khong doi Sec-Fetch-User: Safari/iOS khong gui header nay
            abort(403)
    elif not agent and "text/html" not in request.headers.get("Accept", "text/html"):
        abort(403)
    ref = request.headers.get("Referer")
    if ref and urlsplit(ref).path.startswith(_TIEN_TO_GIAM_SAT):
        abort(403)
    return None


def _chan_tu_trang_wazuh():
    """Wazuh Dashboard CUNG NGUON voi Console (chap nhan theo thiet ke): moi request Console co Referer tu /wazuh/ bi chan (moi phuong thuc) -> trang/XSS trong Wazuh khong dung phien Console de lam viec cua Console
    bang trinh duyet nguoi xem. Chi ngoai le DUNG /_auth-wazuh (nginx hoi quyen, chuyen nguyen Referer cua trang Wazuh); /_auth va /_auth-giamsat cung bi chan (trang Wazuh khong duoc xin vao Console/Giam sat). GIOI HAN: chi ngan duoc khi trinh duyet gui Referer (Wazuh co the dat no-referrer)."""
    ref = request.headers.get("Referer")
    if ref and urlsplit(ref).path.startswith("/wazuh/") and request.path != "/_auth-wazuh":
        abort(403)
    return None


def dang_ky(app):
    app.session_interface = PhienTheoGiaoThuc()
    app.before_request(_chan_tu_trang_wazuh)
    app.before_request(_chan_get_tac_dung_phu)

    @app.after_request
    def _header_bao_mat(r):
        for k, v in HEADER.items():
            r.headers.setdefault(k, v)
        return r
