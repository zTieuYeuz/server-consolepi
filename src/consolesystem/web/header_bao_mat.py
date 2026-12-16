# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Header bao mat chung cho MOI phan hoi (2.0.15), va cookie phien theo giao thuc.

* Header: dat bang setdefault - trang nao tu dat header rieng (vd rdp.py Referrer-Policy, trang serial may khach Permissions-Policy) thi giu.
  CSP chi gom lenh KHONG anh huong script/style noi tuyen cua giao dien (frame-ancestors/base-uri/object-src), khong dat script-src.
  KHONG co HSTS: cong 80 phai tiep tuc dung duoc (HSTS lam trinh duyet ep https ca cho http cung ten).
* Cookie phien: https -> ten rieng `__Host-cs-session` + Secure; http -> ten cu `session`, khong Secure. LY DO ten rieng: trinh duyet khong cho trang http
  ghi de cookie Secure CUNG TEN -> neu https va http dung chung ten thi sau khi vao https, dang nhap http cung dia chi bi hong. Hai ten song song.
  nginx /_auth phai gui X-Forwarded-Proto (ProxyFix doc no) thi moi chon dung cookie.
"""
from flask import request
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


def dang_ky(app):
    app.session_interface = PhienTheoGiaoThuc()

    @app.after_request
    def _header_bao_mat(r):
        for k, v in HEADER.items():
            r.headers.setdefault(k, v)
        return r
