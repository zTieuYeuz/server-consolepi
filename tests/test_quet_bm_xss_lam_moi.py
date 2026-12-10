"""Quet bao mat F2: duong dan request (da giai ma %22) khong duoc lot vao thuoc tinh href cua nut lam moi."""
import os
import sys

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))

from flask import Flask  # noqa: E402

from consolesystem.web import layout  # noqa: E402

PAYLOAD = "/console/%22%3E%3Cimg%20src=x%20onerror=alert(1)%3E"


def test_nut_lam_moi_thoat_duong_dan():
    app = Flask("t")
    with app.test_request_context(PAYLOAD):
        html = layout.render_page("<p>x</p>", active="/")
    assert '"><img src=x onerror=alert(1)>' not in html
    assert "&quot;&gt;&lt;img src=x onerror=alert(1)&gt;" in html


def test_nut_lam_moi_van_tro_ve_trang_hien_tai():
    app = Flask("t")
    with app.test_request_context("/settings?a=1&b=2"):
        html = layout.render_page("<p>x</p>", active="/")
    assert 'href="/settings?a=1&amp;b=2"' in html
