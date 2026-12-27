"""2.2.2: trang Cap nhat hien ro goi he thong con thieu (vd msitools sau khi nang bang goi .cspkg, OTA khong tu apt) kem lenh cai."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))


def _trang(monkeypatch, thieu):
    from flask import Flask
    from consolesystem.core import phathanh as PH
    from consolesystem.features.updates import capnhat_ui as U
    monkeypatch.setattr(PH, "hien_tai", lambda *a: "2.2.2")
    monkeypatch.setattr(PH, "thieu_goi_apt", lambda ban, *a: thieu if ban.endswith(os.path.join("releases", "2.2.2")) else pytest.fail(ban))
    monkeypatch.setattr(U._auth, "la_quan_tri", lambda *a: True)
    monkeypatch.setattr(U.T, "moi_thuc", lambda: None)
    monkeypatch.setattr(U, "da_dong_y_dieu_khoan", lambda moi: True)
    for t in ("hien_tai", "trang_thai", "cau_hinh"):
        monkeypatch.setattr(U.M, t, lambda moi: {})
    monkeypatch.setattr(U.N, "doc_job", lambda moi: None)
    for k in [k for k in vars(U) if k.startswith("_khoi_") and k != "_khoi_thieu_goi"]:
        monkeypatch.setattr(U, k, lambda *a: "")
    monkeypatch.setattr(U, "render_page", lambda body, **k: body)
    app = Flask("t")
    U.register_capnhat(app)
    return app.test_client().get("/cap-nhat").get_data(as_text=True)


def test_thieu_msitools_thi_trang_neu_ten_va_lenh_cai(monkeypatch):
    h = _trang(monkeypatch, ["msitools"])
    assert "Máy thiếu gói hệ thống" in h and "sudo apt install msitools" in h


def test_du_goi_thi_khong_canh_bao(monkeypatch):
    assert "apt install" not in _trang(monkeypatch, [])
