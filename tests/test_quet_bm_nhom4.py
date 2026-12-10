"""Quet bao mat F11: ISO khong cho sshd chay o che do live (tai khoan live-config co mat khau mac dinh cong khai)."""
import os

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _doc(*p):
    with open(os.path.join(GOC, *p), encoding="utf-8") as f:
        return f.read()


def test_iso_ssh_khong_chay_khi_boot_live():
    dk = _doc("iso", "includes", "ssh-khong-o-live.conf")
    assert "ConditionKernelCommandLine=!boot=live" in dk
    xd = _doc("iso", "dung-cay-build.sh")
    for dich in ("ssh.service.d", "ssh.socket.d"):
        assert dich in xd and "ssh-khong-o-live.conf" in xd
