import os
import pty
import re
import select
import subprocess
import sys
import time

D = os.path.join(os.path.dirname(__file__), "..", "src")
KHOA = os.path.join(D, "scripts", "microcom-khoa.py")
MC = "/tmp/mc/x/usr/bin/microcom"


def _doc(*p):
    return open(os.path.join(D, *p), encoding="utf-8").read()


def test_moi_duong_chay_microcom_di_qua_wrapper():
    # khong duoc con cho nao goi thang /usr/bin/microcom ngoai wrapper
    for p in (("scripts", "ttyd-one.sh"), ("scripts", "phien-chay.py"), ("consolesystem", "features", "terminal", "phien.py")):
        m = _doc(*p)
        assert "/usr/bin/microcom" not in m and "microcom-khoa.py" in m, p


def _doc_het(fd, t=1.5):
    out, end = b"", time.time() + t
    while time.time() < end:
        if select.select([fd], [], [], 0.1)[0]:
            try:
                out += os.read(fd, 4096)
            except OSError:
                break
    return out


def test_wrapper_chan_menu_microcom(tmp_path):
    if not os.path.exists(MC):
        import pytest
        pytest.skip("khong co microcom that")
    cong_m, cong_s = pty.openpty()
    ten = os.ttyname(cong_s)                                   # "cong serial" gia
    ma = open(KHOA).read().replace('MICROCOM = "/usr/bin/microcom"', 'MICROCOM = %r' % MC)
    ma = ma.replace('"/dev/" + dev', 'dev')                    # dev = duong day du cua pty
    ma = ma.replace(r'r"tty[A-Za-z]+\d+"', r'r"/dev/pts/\d+"')
    f = tmp_path / "w.py"
    f.write_text(ma)
    tep = tmp_path / "bi-mat"
    tep.write_text("DU-LIEU-CHI-ROOT")
    pid, fd = pty.fork()
    if pid == 0:
        os.execv(sys.executable, [sys.executable, str(f), "9600", ten])
    _doc_het(fd, 1)
    os.write(fd, b"\x1cx " + str(tep).encode() + b"\r")        # Ctrl+\ roi lenh x <tep>
    ra = _doc_het(fd, 1.5)
    assert b"DU-LIEU-CHI-ROOT" not in ra
    os.write(fd, b"xin chao\r")                                # phim thuong van toi cong
    assert b"xin chao" in _doc_het(cong_m, 1)
    os.kill(pid, 9)
    os.waitpid(pid, 0)


def test_ctrl_ngoac_phai_gui_break_va_khong_lot_toi_thiet_bi(tmp_path):
    # Ctrl+] (0x1d) -> tcsendbreak tren cong; byte 0x1d khong toi thiet bi; menu van bi chan
    if not os.path.exists(MC):
        import pytest
        pytest.skip("khong co microcom that")
    cong_m, cong_s = pty.openpty()
    ten = os.ttyname(cong_s)
    ma = open(KHOA).read().replace('MICROCOM = "/usr/bin/microcom"', 'MICROCOM = %r' % MC)
    ma = ma.replace('"/dev/" + dev', 'dev').replace(r'r"tty[A-Za-z]+\d+"', r'r"/dev/pts/\d+"')
    ma = ma.replace("termios.tcsendbreak(f, 0)", "os.write(1, b'@@BREAK@@')")  # pty khong co break that
    f = tmp_path / "w.py"
    f.write_text(ma)
    pid, fd = pty.fork()
    if pid == 0:
        os.execv(sys.executable, [sys.executable, str(f), "9600", ten])
    _doc_het(fd, 1)
    os.write(fd, b"a\x1db\x1cc\r")
    ra = _doc_het(fd, 1)
    toi_cong = _doc_het(cong_m, 1)
    os.kill(pid, 9)
    os.waitpid(pid, 0)
    assert b"@@BREAK@@" in ra
    assert b"\x1d" not in toi_cong and b"\x1c" not in toi_cong and b"a" in toi_cong
