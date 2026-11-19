# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Token CSRF cho trang quan ly nguoi dung / tai khoan (2.0.10). Token ngau nhien gan voi phien Flask; moi POST gui header X-CSRF-Token (hoac truong form `csrf`).
Khong thay the SameSite=Lax cua cookie phien, la lop thu hai cho cac thao tac gia tri cao."""
import hmac
import secrets

from flask import jsonify, request, session


def token():
    t = session.get("csrf")
    if not t:
        t = session["csrf"] = secrets.token_urlsafe(24)
    return t


def hop_le():
    gui = request.headers.get("X-CSRF-Token") or request.form.get("csrf") or ""
    mong = session.get("csrf") or ""
    return bool(mong) and hmac.compare_digest(gui.encode("utf-8", "replace"), mong.encode("utf-8", "replace"))


def tu_choi():
    return jsonify({"ok": False, "loi": "Phiên làm việc không hợp lệ (CSRF). Tải lại trang rồi thử lại."}), 403
