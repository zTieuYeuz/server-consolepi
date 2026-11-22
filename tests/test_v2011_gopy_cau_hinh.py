"""Gop y: khoa gui va dia chi nhan KHONG nam trong ma nguon; doc tu gopy-dich.json ngoai kho ma; chua cau hinh thi tat gon gang."""
import json
import os
import sys

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))

from consolesystem.features.deploy_os import gopy as G  # noqa: E402


def test_ma_nguon_khong_con_khoa_hay_dia_chi():
    s = open(os.path.join(GOC, "src/consolesystem/features/deploy_os/gopy.py"), encoding="utf-8").read()
    assert "_KHOA" not in s and "_DICH" not in s and "b64decode" not in s and "ConsoleSystem-gopy" not in s


def test_chua_cau_hinh_tat_gon_gang(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "THU_MUC_DU_LIEU", str(tmp_path))
    monkeypatch.setattr(G, "THU_MUC", str(tmp_path / "gopy"))
    assert G._dich() is None and not G.da_cau_hinh()
    assert G.luu({"noi_dung": "xin chao"}, []) == (False, G.CHUA_CAU_HINH)
    assert G.gui_cac_gop_y_cho() is None and not (tmp_path / "gopy").exists()
    assert G._gui_1({"ma_gui": "x"}) == (False, "chua-cau-hinh")


def test_co_cau_hinh_ngoai_doc_duoc_va_sai_dinh_dang_thi_tat(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "THU_MUC_DU_LIEU", str(tmp_path))
    (tmp_path / "gopy-dich.json").write_text(json.dumps({"url": "https://nhan.example.invalid/gop-y", "khoa": "khoa-thu-nghiem"}), encoding="utf-8")
    assert G._dich() == ("https://nhan.example.invalid/gop-y", "khoa-thu-nghiem")
    (tmp_path / "gopy-dich.json").write_text(json.dumps({"url": "x"}), encoding="utf-8")
    assert G._dich() is None
    (tmp_path / "gopy-dich.json").write_text("khong phai json", encoding="utf-8")
    assert G._dich() is None
