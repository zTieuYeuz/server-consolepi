"""L3/L4/L5: du lieu do MAY TRAM tra ve (PID, ten, so goi cap nhat...) va tham so ?dot= khong duoc thanh HTML/script. Chay JS THAT trong Chromium headless."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from _trinh_duyet_that import TAI, can_chrome, chay, pwn  # noqa: E402


def _json_trong_script(d):
    return json.dumps(d).replace("</", "<\\/")


def _trang_ds(loai, ds):
    from consolesystem.features.uem import uem_dieukhien as DK
    h = DK.TRANG_DS.replace("__TIEUDE__", "x").replace("__URL__", "/api").replace("__LOAI__", loai)
    stub = "<script>window.fetch=function(){return Promise.resolve({json:function(){return Promise.resolve({ok:true,ds:%s});}});};</script>" % _json_trong_script(ds)
    return "<html><body>" + stub + h + "</body></html>"


@can_chrome
def test_l3_bang_tien_trinh_khong_chay_script_tu_pid():
    ds = [{"Id": '1"><b id=pid-x></b>' + TAI, "ProcessName": "a", "cpu": 1, "mem": 2, "tieude": "t"}]
    dom = chay(_trang_ds("tt", ds))
    assert not pwn(dom) and 'id="pid-x"' not in dom
    assert "&lt;img" in dom                                                   # van hien thanh chu, khong mat du lieu


@can_chrome
def test_l3_moi_truong_cua_bang_dich_vu_va_tien_trinh_da_escape():
    bat = {k: TAI for k in ("Name", "DisplayName", "State", "StartMode", "Mota")}
    assert not pwn(chay(_trang_ds("dv", [bat])))
    tt = {"Id": 7, "ProcessName": TAI, "cpu": TAI, "mem": TAI, "tieude": TAI}
    assert not pwn(chay(_trang_ds("tt", [tt])))


@can_chrome
def test_l3_chuc_nang_cu_van_chay():
    dom = chay(_trang_ds("tt", [{"Id": 4242, "ProcessName": "notepad", "cpu": 1.5, "mem": 20, "tieude": "Ghi chu"}]))
    assert "4242" in dom and "notepad" in dom and 'data-kill="4242"' in dom


def _hang_bao_mat(monkeypatch, bm):
    from ui import tk_dulieu as DL
    from consolesystem.features.software_deploy import tk_trang as TT
    monkeypatch.setattr(DL.MAY, "doc", lambda: [{"id": "m1", "ip": "10.0.0.5", "ten": "may1", "bao_mat": bm}])
    monkeypatch.setattr(DL, "tai_khoan_cong_khai", lambda: [])
    cap = {}
    monkeypatch.setattr(TT, "_trang", lambda body, chinh, *a, **k: cap.setdefault("b", body) or body)
    from flask import Flask
    with Flask(__name__).test_request_context("/", base_url="http://10.0.0.1"):
        TT._trang_khac()
    return cap["b"]


def test_l4_so_cap_nhat_cho_do_may_gui_duoc_escape(monkeypatch):
    body = _hang_bao_mat(monkeypatch, {"os": "Win", "cap_nhat_cho": TAI, "luc": 1700000000, "o_dia": [{"o": "C:", "trong_gb": 1, "tong_gb": 2}]})
    assert "<img" not in body and "&lt;img" in body


@can_chrome
def test_l4_chay_js_that_khong_thuc_thi_tai_trong(monkeypatch):
    bm = {"os": TAI, "cap_nhat_cho": TAI, "luc": 1700000000, "av": {"bat": TAI}, "tuong_lua": [{"bat": TAI}], "bitlocker": [{"bao_ve": TAI}],
          "o_dia": [{"o": TAI, "trong_gb": TAI, "tong_gb": TAI}]}
    assert not pwn(chay("<html><body>" + _hang_bao_mat(monkeypatch, bm) + "</body></html>"))


def test_l4_chuc_nang_cu_hien_so_cap_nhat(monkeypatch):
    body = _hang_bao_mat(monkeypatch, {"os": "Win", "cap_nhat_cho": 3})
    assert "3 đang chờ" in body


def _trang_tien_do(tra):
    from consolesystem.features.uem import uem_trienkhai_trang as TK
    stub = "<script>window.fetch=function(u){window.__u=u;return Promise.resolve({json:function(){return Promise.resolve(%s);}});};</script>" % _json_trong_script(tra)
    return "<html><body>" + stub + TK.JS_TIEN_DO + "</body></html>"


_TRA = {"hanh_dong": "Cai", "ten_goi": "g", "xong": 1, "tong": 2, "cho": 1, "dang": 0, "may": {}}


@can_chrome
def test_l5_tham_so_dot_khong_chay_script():
    from urllib.parse import quote
    for dot in ('"><img src=x onerror="document.documentElement.setAttribute(\'data-pwn\',\'1\')">', "x'><svg onload=document.documentElement.setAttribute('data-pwn','1')>"):
        dom = chay(_trang_tien_do(_TRA), "?dot=" + quote(dot))
        assert not pwn(dom)


@can_chrome
def test_l5_truong_trong_phan_hoi_cung_khong_chay_script():
    tra = dict(_TRA, cho=TAI, ten_goi=TAI, hanh_dong=TAI, xong=TAI, tong=TAI, may={"k": {"ten": TAI, "tt": TAI, "nhan": TAI, "tb": TAI}})
    assert not pwn(chay(_trang_tien_do(tra), "?dot=abc123"))


@can_chrome
def test_l5_ma_dot_hop_le_van_hien_tien_do():
    dom = chay(_trang_tien_do(_TRA), "?dot=abc-123_X")
    assert "1 / 2 máy đã xong" in dom and "/uem/trien-khai/dot/abc-123_X" in dom
