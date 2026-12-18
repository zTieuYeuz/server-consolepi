"""wazuh-4: nhanh LOI chua co test o wazuh-3: nginx (-t loi, reload loi, cong khong mo, go conf loi), truoc_khoi_phuc, ap_api_loopback (FIFO, restart loi)."""
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from consolesystem.core import wazuh as W  # noqa: E402


def _cp(rc=0, out="", err=""):
    return subprocess.CompletedProcess([], rc, out, err)


@pytest.fixture
def ng(tmp_path, monkeypatch):
    """nginx gia: tep conf trong tmp, _chay ghi lai lenh va tra ket qua theo bang."""
    f = tmp_path / "ng" / "wazuh-nguon.http"
    monkeypatch.setattr(W, "DIR_NGINX", str(f.parent))
    monkeypatch.setattr(W, "FILE_NGINX", str(f))
    monkeypatch.setattr(W, "FILE_NGINX_CU", str(f.parent / "wazuh.conf"))
    monkeypatch.setattr(W, "ssl_cua_console", lambda: ["ssl_certificate /a;", "ssl_certificate_key /b;"])
    monkeypatch.setattr(W, "doc_ten_phu", lambda: (None, None))
    monkeypatch.setattr(W, "_cong_nghe", lambda *a, **k: True)
    ct = {"lenh": [], "kq": {}}

    def chay(lenh, **k):
        ct["lenh"].append(" ".join(lenh))
        return ct["kq"].get(" ".join(lenh), _cp())
    monkeypatch.setattr(W, "_chay", chay)
    ct["f"] = f
    return ct


def test_ghi_nginx_t_loi_go_conf_va_khong_nap(ng):
    ng["kq"]["nginx -t"] = _cp(1, "", "emerg: bad directive")
    ok, tb = W._ghi_nginx()
    assert not ok and "bad directive" in tb and not ng["f"].exists()
    assert "systemctl reload nginx" not in ng["lenh"]                       # loi cu phap: KHONG nap


def test_ghi_nginx_reload_loi_go_conf_va_nap_lai_cau_hinh_cu(ng):
    ng["kq"]["systemctl reload nginx"] = _cp(1, "", "reload failed")
    ok, tb = W._ghi_nginx()
    assert not ok and not ng["f"].exists() and ng["lenh"].count("systemctl reload nginx") == 2
    assert "KHÔNG nạp lại được" in tb                                       # ca nap lai sau khi go cung loi: noi thang cho nguoi dung


def test_ghi_nginx_cong_khong_mo_go_conf_va_bao(ng, monkeypatch):
    monkeypatch.setattr(W, "_cong_nghe", lambda *a, **k: False)
    ok, tb = W._ghi_nginx()
    assert not ok and "KHÔNG mở" in tb and not ng["f"].exists() and ng["lenh"].count("systemctl reload nginx") == 2


def test_ghi_nginx_khong_co_chung_chi_hoac_khong_ghi_duoc(ng, monkeypatch):
    def thieu():
        raise FileNotFoundError("x")
    monkeypatch.setattr(W, "ssl_cua_console", thieu)
    ok, tb = W._ghi_nginx()
    assert not ok and "chưa bật" in tb and ng["lenh"] == []
    monkeypatch.setattr(W, "ssl_cua_console", lambda: ["ssl_certificate /a;", "ssl_certificate_key /b;"])
    monkeypatch.setattr(W, "ghi_nguyen_tu", lambda *a, **k: (_ for _ in ()).throw(PermissionError("ro")))
    ok, tb = W._ghi_nginx()
    assert not ok and "Không ghi được" in tb and ng["lenh"] == []


def test_go_nginx_loi_xoa_thi_bao_false(tmp_path, monkeypatch):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_text("x")
    monkeypatch.setattr(W, "FILE_NGINX", str(a))
    monkeypatch.setattr(W, "FILE_NGINX_CU", str(b))
    assert W._go_nginx() and not a.exists()                                  # b khong co: khong phai loi
    a.write_text("x")
    monkeypatch.setattr(os, "remove", lambda p: (_ for _ in ()).throw(PermissionError("ro")))
    assert W._go_nginx() is False


# ------------------------------------------------------------------------------------------------- truoc_khoi_phuc
def test_truoc_khoi_phuc_khong_root_hoac_tat_thi_khong_dung_gi(monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(W, "_chay", lambda *a, **k: pytest.fail("khong duoc goi docker"))
    assert W.truoc_khoi_phuc() is False


def test_truoc_khoi_phuc_down_loi_khong_nem_va_tra_false(tmp_path, monkeypatch):
    (tmp_path / "docker-compose.yml").write_text("x")
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(W, "dir_du_lieu", lambda: str(tmp_path))
    monkeypatch.setattr(W, "dang_bat", lambda: True)
    monkeypatch.setattr(W, "_go_san_sang", lambda: None)
    ghi = []
    monkeypatch.setattr(W, "_bo_qua", lambda e, ten: ghi.append((type(e).__name__, ten)))
    monkeypatch.setattr(W, "_chay", lambda *a, **k: _cp(1, "", "daemon dead"))
    assert W.truoc_khoi_phuc() is False and ghi == [("RuntimeError", "wazuh.truoc_khoi_phuc")]          # khong nuot im: co ghi nhat ky
    monkeypatch.setattr(W, "_chay", lambda *a, **k: _cp(0))
    assert W.truoc_khoi_phuc() is True


# ------------------------------------------------------------------------------------------------- ap_api_loopback
def _api(tmp_path, monkeypatch):
    d = tmp_path / "volumes" / "api-configuration"
    d.mkdir(parents=True)
    monkeypatch.setattr(W, "dir_du_lieu", lambda: str(tmp_path))
    monkeypatch.setattr(os, "lchown", lambda *a: None)
    return d / "api.yaml"


def test_ap_api_loopback_fifo_khong_treo_va_bi_tu_choi(tmp_path, monkeypatch):
    f = _api(tmp_path, monkeypatch)
    os.mkfifo(f)                                                            # container dat FIFO vao tep cau hinh
    monkeypatch.setattr(W, "_chay", lambda *a, **k: pytest.fail("khong khoi dong lai"))
    ok, tb = W.ap_api_loopback()
    assert not ok and "không phải tệp thường" in tb


def test_ap_api_loopback_restart_loi_bao_that_bai_va_da_dung_nguyen_tu(tmp_path, monkeypatch):
    f = _api(tmp_path, monkeypatch)
    f.write_text("host: ['0.0.0.0']\n")
    monkeypatch.setattr(W, "_chay", lambda *a, **k: _cp(1, "", "no such container"))
    ok, tb = W.ap_api_loopback()
    assert not ok and "no such container" in tb and f.read_text() == "host: ['127.0.0.1']\n"
    monkeypatch.setattr(W, "_chay", lambda *a, **k: pytest.fail("da loopback: khong khoi dong lai nua"))
    assert W.ap_api_loopback() == (True, "")                                # idempotent
