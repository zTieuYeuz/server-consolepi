#!/usr/bin/python3
"""Chay microcom nhung KHOA menu lenh cua no (phim Ctrl+\\ = 0x1c).
Menu do co lenh `x <tep>` (doc tep bang quyen root) va `log <tep>` (ghi tep bang root) nen nguoi dung web khong duoc mo.
microcom (Debian 2023.09) khong co tuy chon tat menu -> boc trong pty va bo byte 0x1c tu ban phim.
Phim Ctrl+] (0x1d) = GUI BREAK len cong serial (termios.tcsendbreak), thay cho lenh `break` cua menu; byte 0x1d khong toi thiet bi.
Dung: microcom-khoa.py <baud> <ttyUSB0|ttyACM0|...>."""
import fcntl, os, pty, re, select, signal, struct, sys, termios, tty

MICROCOM = "/usr/bin/microcom"
CHAN = b"\x1c"
BREAK = b"\x1d"


def gui_break(dev):
    try:
        f = os.open("/dev/" + dev, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    except OSError:
        return
    try:
        termios.tcsendbreak(f, 0)
    except termios.error:
        pass
    finally:
        os.close(f)


def chay(baud, dev):
    if not (re.fullmatch(r"\d{2,7}", baud) and re.fullmatch(r"tty[A-Za-z]+\d+", dev)):
        sys.exit("Tham so khong hop le")
    pid, fd = pty.fork()
    if pid == 0:
        os.execv(MICROCOM, [MICROCOM, "-s", baud, "-p", "/dev/" + dev])
    def size(*_):
        try:
            fcntl.ioctl(fd, termios.TIOCSWINSZ, fcntl.ioctl(0, termios.TIOCGWINSZ, b"\0" * 8))
        except OSError:
            pass
    signal.signal(signal.SIGWINCH, size)
    size()
    cu = termios.tcgetattr(0) if os.isatty(0) else None
    if cu:
        tty.setraw(0)
    try:
        while True:
            try:
                r, _, _ = select.select([0, fd], [], [])
            except InterruptedError:
                continue
            if 0 in r:
                d = os.read(0, 4096)
                if not d:
                    break
                if BREAK in d:
                    gui_break(dev)
                d = d.replace(CHAN, b"").replace(BREAK, b"")
                if d:
                    os.write(fd, d)
            if fd in r:
                try:
                    d = os.read(fd, 4096)
                except OSError:
                    break
                if not d:
                    break
                os.write(1, d)
    finally:
        if cu:
            termios.tcsetattr(0, termios.TCSADRAIN, cu)
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        pass
    os.waitpid(pid, 0)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    chay(sys.argv[1], sys.argv[2])
