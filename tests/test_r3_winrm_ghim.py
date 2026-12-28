"""ISO amd64: thu vien WinRM cai theo danh sach ghim (phien ban + sha256) va khong de len thu vien he thong cua app."""
import os
import re
import sys

GOC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(GOC, "src"))
YC = "config/winrm-iso-amd64.txt"


def _doc(rel):
    return open(os.path.join(GOC, rel), encoding="utf-8").read()


def test_moi_goi_ghim_phien_ban_va_sha256():
    dong = [d for d in _doc(YC).splitlines() if d.strip() and not d.startswith("#")]
    for d in dong:
        assert re.fullmatch(r"[A-Za-z0-9_-]+==[0-9][0-9.]* --hash=sha256:[0-9a-f]{64}", d), d
    ten = {d.split("==")[0].lower() for d in dong}
    assert {"pypsrp", "pyspnego", "requests_ntlm", "cryptography", "pyopenssl", "textfsm"} <= ten


def test_hook_iso_cai_theo_danh_sach_ghim_va_pip_check():
    hook = _doc("iso/hooks/0100-console-system.hook.chroot")
    pip = "/opt/console-pi-venv/winrm/bin/pip"
    cai = [d for d in hook.splitlines() if d.startswith(pip + " install")]
    assert cai == [pip + " install --quiet --only-binary=:all: --require-hashes -r /usr/local/share/console-system/" + YC]
    assert pip + " check" in hook.splitlines()
    assert "set -e" in hook.splitlines()


def test_venv_winrm_dung_sau_thu_vien_he_thong(tmp_path, monkeypatch):
    """textfsm / cryptography / OpenSSL cua he thong phai thang ban trong venv; goi chi venv co (pypsrp) van nap duoc."""
    from consolesystem.integrations import tk_dongco as DC
    he, venv = tmp_path / "he", tmp_path / "venv"
    for goc, ten, ban in ((he, "goi_chung", "he"), (venv, "goi_chung", "venv"), (venv, "pypsrp", "venv")):
        (goc / ten).mkdir(parents=True)
        (goc / ten / "__init__.py").write_text("BAN = %r\n" % ban)
    monkeypatch.setattr(DC.glob, "glob", lambda _m: [str(venv)])
    monkeypatch.setattr(sys, "path", [str(he)] + sys.path)
    for ten in ("goi_chung", "pypsrp"):
        monkeypatch.delitem(sys.modules, ten, raising=False)
    try:
        assert DC.them_venv_vao_path()
        import goi_chung
        import pypsrp
        assert (goi_chung.BAN, pypsrp.BAN) == ("he", "venv")
    finally:
        sys.modules.pop("goi_chung", None)
        sys.modules.pop("pypsrp", None)
