"""Cach ly bo test khoi du lieu THAT cua may chay test: nhat ky loi / thao tac ghi vao thu muc tam, khong ghi /var/log.
(LOI-004 kiểm thử: test tung ghi dong vao /var/log/console-pi-audit.log cua may build.) Cac tien trinh con ke thua bien moi truong nay."""
import os
import tempfile

_TAM = tempfile.mkdtemp(prefix="cs-test-log-")
os.environ.setdefault("CONSOLE_PI_LOG", _TAM)


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _cach_ly_chongdoan(tmp_path_factory, monkeypatch):
    """Chong doan (2.0.15) luu xuong dia: moi test mot tep rieng trong thu muc tam, khong bao gio dung toi thu muc du lieu cua may chay test."""
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
    from consolesystem.core import chongdoan as cd
    monkeypatch.setattr(cd, "FILE", str(tmp_path_factory.mktemp("cd") / "chong-doan.json"))
    cd._mtime[0] = "chua-nap"
    cd._ghi_cuoi[0] = 0.0
    cd._ds.clear()
    cd._quen.clear()
    yield


@pytest.fixture(autouse=True)
def _cach_ly_khoa_serial(tmp_path_factory, monkeypatch):
    """Khoa cong console (core/khoa_serial) ghi du lieu + goi tmux: ep vao thu muc tam va may chu tmux RIENG, khong dung toi tmux/du lieu that cua may chay test."""
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
    from consolesystem.core import khoa_serial as ks
    d = tmp_path_factory.mktemp("ks")
    monkeypatch.setattr(ks, "thu_muc_du_lieu", lambda: str(d))
    monkeypatch.setenv("TMUX_TMPDIR", str(d))
    yield
    os.system("tmux kill-server >/dev/null 2>&1")      # khong dung subprocess: nhieu test thay Popen bang gia (TMUX_TMPDIR van con hieu luc o day)


@pytest.fixture
def goc_da_mfa(monkeypatch):
    """2.0.15: root/sudo luon bi dan vao cai MFA (test o test_v2015_public_a.py); bo test kiem chuc nang khac thi coi nhu goc da qua MFA."""
    from consolesystem.core import nguoidung as ND
    that = ND.can_cai_mfa
    monkeypatch.setattr(ND, "can_cai_mfa", lambda u: False if u.get("goc") else that(u))
