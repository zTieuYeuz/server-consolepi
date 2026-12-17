#!/usr/bin/env python3
# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Buoc root quanh dich vu console-system-kuma (goi tu systemd, xem systemd/console-system-kuma.service):
    truoc : tao thu muc du lieu cho tai khoan Kuma; NAP LUAT TUONG LUA (that bai = thoat 1 = dich vu khong chay); neu Kuma da thiet lap ma dang nhap rieng bi bat lai thi tat lai.
    sau   : cho Kuma nghe 127.0.0.1:3001, chay kuma-khoi-tao.js (setup + tat dang nhap rieng qua su kien socket.io chinh thuc), roi ghi co "san sang". Loi = thoat 1 (systemd dung dich vu)."""
import os
import pwd
import socket
import sqlite3
import stat
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from consolesystem.core import giamsat as GS  # noqa: E402


def _loi(msg):
    print("kuma-dich-vu: " + msg, file=sys.stderr, flush=True)
    return 1


def truoc():
    d = GS.dir_du_lieu()
    try:
        u = pwd.getpwnam(GS.TAI_KHOAN)
    except KeyError:
        return _loi("chua co tai khoan %s" % GS.TAI_KHOAN)
    os.makedirs(d, mode=0o700, exist_ok=True)
    os.chown(d, u.pw_uid, u.pw_gid)
    os.chmod(d, 0o700)
    ok, tb = GS.nap_tuong_lua()
    if not ok:
        return _loi("khong nap duoc luat tuong lua (Kuma khong chay khi chua co): " + tb)
    db = os.path.join(d, "kuma.db")
    st = os.lstat(db) if os.path.lexists(db) else None
    if st is not None and (not stat.S_ISREG(st.st_mode) or st.st_uid != u.pw_uid or any(os.path.lexists(db + x) for x in ("-journal", "-wal", "-shm") if os.path.islink(db + x))):
        return _loi("kuma.db khong phai tep thuong cua tai khoan %s (nghi bi doi): root khong mo" % GS.TAI_KHOAN)
    if st is not None:                # ngoai le DUY NHAT sua DB tay: ai do bat lai dang nhap rieng trong Kuma -> nguoi o cong ngoai bi hoi mat khau khong ai biet
        try:
            c = sqlite3.connect(db, timeout=30)
            c.execute("UPDATE setting SET value='true' WHERE key='disableAuth'")
            c.commit()
            c.close()
        except sqlite3.Error as e:
            print("kuma-dich-vu: khong dat duoc disableAuth (%s)" % e, file=sys.stderr, flush=True)
    return 0


def _chu_cong_noi_bo():
    """uid chu cua socket dang LISTEN o 127.0.0.1:3001 (doc /proc/net/tcp), None neu khong thay."""
    with open("/proc/net/tcp", encoding="ascii") as f:
        for dong in f.readlines()[1:]:
            c = dong.split()
            if c[3] == "0A" and c[1] == "0100007F:%04X" % GS.CONG_NOI_BO:
                return int(c[7])
    return None


def sau():
    for _ in range(180):
        try:
            socket.create_connection(("127.0.0.1", GS.CONG_NOI_BO), timeout=1).close()
            break
        except OSError:
            time.sleep(0.5)
    else:
        return _loi("Kuma khong mo cong %d sau 90 giay" % GS.CONG_NOI_BO)
    try:
        uid_kuma = pwd.getpwnam(GS.TAI_KHOAN).pw_uid
    except KeyError:
        return _loi("chua co tai khoan %s" % GS.TAI_KHOAN)
    if _chu_cong_noi_bo() != uid_kuma:         # tien trinh khac chiem cong 3001 truoc: khong thiet lap, khong bao san sang
        return _loi("cong %d khong do tai khoan %s mo (nghi bi chiem cong)" % (GS.CONG_NOI_BO, GS.TAI_KHOAN))
    node = os.environ.get("CS_KUMA_NODE", "/usr/bin/node")
    js = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kuma-khoi-tao.js")
    r = subprocess.run([node, js, GS.DIR_APP], capture_output=True, text=True, timeout=120, env={"PATH": "/usr/bin:/bin", "KUMA_PORT": str(GS.CONG_NOI_BO)})
    if r.returncode != 0:
        return _loi("thiet lap Kuma that bai (ma %d): %s" % (r.returncode, (r.stderr or "")[-200:]))
    pid = int(os.environ.get("MAINPID") or subprocess.run(["systemctl", "show", GS.DICH_VU, "-p", "MainPID", "--value"], capture_output=True, text=True, timeout=10).stdout.strip() or 0)
    if not GS.dau_van_tay(pid):
        return _loi("khong biet tien trinh chinh cua Kuma (MainPID=%s)" % pid)
    os.makedirs(os.path.dirname(GS.FLAG_SAN_SANG), exist_ok=True)
    GS.ghi_san_sang(pid)
    return 0


if __name__ == "__main__":
    sys.exit({"truoc": truoc, "sau": sau}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: _loi("dung: truoc|sau"))())
