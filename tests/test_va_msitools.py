"""2.2.2: goi msitools (lenh msibuild) phai co trong moi danh sach goi; thieu thi bao ro ten goi va lenh cai."""
import importlib.util
import json
import os
import subprocess
import sys

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))


def _doc(*p):
    return open(os.path.join(GOC, *p), encoding="utf-8").read()


def test_msitools_co_trong_ba_danh_sach_goi():
    assert "msitools" in json.loads(_doc("config", "hethong.json"))["goi_apt"]["trien_khai"]
    assert "msitools" in _doc("install.sh").split("PKGS_DEPLOY=(", 1)[1].split(")", 1)[0].split()
    assert "msitools" in _doc("iso", "danh-sach-goi.txt").splitlines()
    assert {"wixl", "msitools"} <= set(_doc("iso", "i386", "danh-sach-goi.txt").splitlines())


def test_canh_bao_ota_neu_ten_goi_va_lenh_cai(monkeypatch, tmp_path, capsys):
    sp = importlib.util.spec_from_file_location("ap", os.path.join(GOC, "src", "scripts", "console-system-apply.py"))
    ap = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(ap)
    monkeypatch.setattr(ap.P, "ap_dung", lambda *a, **k: {"doi": [], "khong_doi": 0, "bo_qua": [], "loi": [], "them": [], "go": [], "canh_bao": [], "unit_doi": []})
    monkeypatch.setattr(ap.P, "thieu_goi_apt", lambda ban: ["msitools"])
    assert ap.main(["--ban", "x", "--opt", str(tmp_path), "--thu"]) == 0
    dong = [d for d in capsys.readouterr().out.splitlines() if "CANH BAO" in d]     # thuc_te.ap_dung chi ghi dong co "CANH BAO"
    assert len(dong) == 1 and "sudo apt install msitools" in dong[0]


def test_thieu_msibuild_thi_bao_loi_de_hieu(monkeypatch, tmp_path):
    from test_va_rustdesk_msi_khong_mk import _gia
    RD = _gia(monkeypatch, tmp_path)

    def gia(cmd, cwd=None, **kw):
        open(os.path.join(cwd, "out.msi"), "wb").write(b"msi")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr("shutil.which", lambda n: None if n == "msibuild" else "/usr/bin/" + n)
    monkeypatch.setattr(subprocess, "run", gia)
    with pytest.raises(RuntimeError, match="sudo apt install msitools"):
        RD.tao_msi(str(tmp_path / "x.msi"))
    assert not (tmp_path / "x.msi").exists()                                        # khong giao goi chua che mat khau
