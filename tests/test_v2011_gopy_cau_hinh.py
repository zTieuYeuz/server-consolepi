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


def _cau_hinh(url, khoa):
    return json.dumps({"url": url, "khoa": khoa})


def test_tep_kem_ban_cai_dung_khi_may_khong_co_tep_rieng(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "THU_MUC_DU_LIEU", str(tmp_path))
    monkeypatch.setattr(G, "KEM_BAN_CAI", str(tmp_path / "ban-cai.json"))
    assert G._dich() is None
    (tmp_path / "ban-cai.json").write_text(_cau_hinh("https://a.invalid", "kem"), encoding="utf-8")
    assert G._dich() == ("https://a.invalid", "kem")
    (tmp_path / "gopy-dich.json").write_text(_cau_hinh("https://b.invalid", "rieng"), encoding="utf-8")
    assert G._dich() == ("https://b.invalid", "rieng")


def test_dong_goi_mang_theo_tep_va_git_bo_qua(tmp_path):
    from consolesystem.core import phathanh as PH
    src = tmp_path / "src-goc"
    (src / "src").mkdir(parents=True)
    (src / "VERSION").write_text("9.9.9")
    PH.dung_cay(str(src), str(tmp_path / "a"))
    assert not (tmp_path / "a" / "gopy-dich.json").exists()
    (src / "gopy-dich.json").write_text(_cau_hinh("https://a.invalid", "kem"))
    PH.dung_cay(str(src), str(tmp_path / "b"))                                      # goi cap nhat: tu cay nguon tam
    (src / "gopy-dich.json").rename(tmp_path / "stage.json")
    (tmp_path / "stage").mkdir()
    (tmp_path / "stage.json").rename(tmp_path / "stage" / "gopy-dich.json")
    PH.dung_cay(str(src), str(tmp_path / "c"), str(tmp_path / "stage"))             # ISO / cai de: mang theo
    assert (tmp_path / "b" / "gopy-dich.json").exists() and (tmp_path / "c" / "gopy-dich.json").exists()
    assert "gopy-dich.json" in open(os.path.join(GOC, ".gitignore"), encoding="utf-8").read().split()


def test_kho_tu_choi_han_thi_thoi_kho_ban_thi_gui_lai(tmp_path, monkeypatch):
    import requests
    monkeypatch.setattr(G, "THU_MUC_DU_LIEU", str(tmp_path))
    monkeypatch.setattr(G, "THU_MUC", str(tmp_path / "gopy"))
    monkeypatch.setattr(G, "_cf_access", lambda: {})
    monkeypatch.setattr(G, "_su_kien", type("E", (), {"set": lambda s: None})())
    (tmp_path / "gopy-dich.json").write_text(_cau_hinh("https://a.invalid", "k"), encoding="utf-8")
    ma, goi = [429], []

    def post(*a, **k):
        goi.append(1)
        return type("R", (), {"status_code": ma[0], "json": lambda s: {"ok": ma[0] == 200, "loi": "ly do"}})()
    monkeypatch.setattr(requests, "post", post)
    assert G.luu({"noi_dung": "mot"}, [])[0]
    for m, tt in ((429, "cho"), (507, "cho"), (403, "cho"), (413, "tu_choi"), (200, "tu_choi")):
        ma[0] = m
        G.gui_cac_gop_y_cho()
        assert G.danh_sach()[0]["trang_thai"] == tt, m
    assert len(goi) == 4 and G.danh_sach()[0]["loi"] == "ly do"                      # tu choi han roi thi khong goi nua
