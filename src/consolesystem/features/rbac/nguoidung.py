# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Duong cu /nguoi-dung (2.0.9) chuyen huong sang trang Quan ly nguoi dung moi (2.0.10). Cac route ghi vai tro cu da bo: rbac.json khong con tac dung."""
from flask import redirect


def register_rbac(app):
    @app.route("/nguoi-dung")
    def nguoi_dung_trang():
        return redirect("/quan-ly-nguoi-dung/users")
