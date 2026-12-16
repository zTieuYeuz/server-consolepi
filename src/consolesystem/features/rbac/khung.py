# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Khung trang cua giao dien Quan ly nguoi dung / Tai khoan (giao diện 2.0.10): nap mau + ql.css/ql.js/qrcode.min.js tu assets/features/rbac, the `<meta name="csrf">` (bat buoc: cac POST lay
token tu day). Trang KHONG chen du lieu nguoi dung: JS lay qua API va dua vao DOM bang textContent/dataset."""
import re
from html import escape as _e

from consolesystem.core import taisan as _taisan
from consolesystem.web import csrf as CSRF
from ui.layout import render_page

_DIR = "features/rbac/"
MAU = {"users": "users.html", "nhom-nguoi-dung": "nhom-nguoi-dung.html", "nhom-vai-tro": "nhom-vai-tro.html", "tai-khoan": "tai-khoan.html", "cai-mfa": "cai-mfa.html"}


def _duoc_quan_ly():
    """Nguoi dang xem co mo duoc trang quan ly (users...) khong: JS chi hien 3 tab quan ly khi co (backend van la chot chinh)."""
    try:
        from consolesystem.core import phan_quyen as PQ
        from consolesystem.web.auth import nguoi_cho_menu
        return bool(PQ.quyet_dinh(nguoi_cho_menu() or PQ.NguCanh(), "GET", "/quan-ly-nguoi-dung/users")[0])
    except Exception:
        return False


def trang(ten, tieu_de, active, subtitle="", canh_bao=""):
    html = re.sub(r"<!--.*?-->", "", _taisan.doc(_DIR + MAU[ten]), flags=re.S)       # bo chu thich huong dan cua giao diện (khong gui ra trinh duyet)
    # bo cac chu thich HTML huong dan cua giao diện khoi ban gui di; the {{...}} duoc the bang noi dung (CSS/JS tinh, khong chua du lieu nguoi dung)
    html = html.replace("{{CSRF}}", _e(CSRF.token(), quote=True))
    html = html.replace("{{QL_CSS}}", _taisan.doc(_DIR + "ql.css")).replace("{{QL_JS}}", _taisan.doc(_DIR + "ql.js"))
    if "{{QL_QR}}" in html:
        html = html.replace("{{QL_QR}}", _taisan.doc(_DIR + "qrcode.min.js"))
    html = html.replace('id="ql-app"', 'id="ql-app" data-quan-ly="%s"' % ("1" if _duoc_quan_ly() else "0"), 1)
    html = html.replace('<div id="ql-app"', canh_bao + '<div id="ql-app"', 1)             # canh_bao: HTML tinh cua may chu, dung ngoai phan JS ve lai
    return render_page(html, active=active, title=tieu_de, subtitle=subtitle)
