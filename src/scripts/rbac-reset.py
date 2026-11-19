#!/usr/bin/env python3
# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""rbac-reset: dat lai phan quyen ve mac dinh (root/sudo = Super Admin, nguoi khac chua co quyen). Chay tren Pi bang quyen root:
    sudo python3 /opt/console-pi/scripts/rbac-reset.py
Dung khi lo gan sai quyen. Khong can dang nhap web. 2.0.10: xoa CA kho nguoi dung moi (nguoi-dung.json) LAN rbac.json cu (neu khong, luoi an toan se chuyen lai tu rbac.json).
Giu nguyen cach goi cua 2.0.9. Khoa ma hoa MFA va danh sach thiet bi (phien/) khong bi xoa. Muon cuu ho tung nguoi (tat MFA, mo chan, dat mat khau): nguoidung-cuu-ho.py."""
import os
import sys

goc = os.environ.get("CONSOLE_PI_DATA")
if not goc:
    moi = "/var/lib/console-system"
    goc = moi if os.path.exists(os.path.join(moi, ".bo-cuc-moi")) else "/var/lib/console-pi"
du_lieu = os.path.join(goc, "data") if os.path.exists(os.path.join(goc, ".bo-cuc-moi")) else goc
rc = 0
for ten in ("rbac.json", "nguoi-dung.json"):
    f = os.path.join(du_lieu, ten)
    try:
        os.remove(f)
        print("Da xoa %s." % f)
    except FileNotFoundError:
        print("Chua co %s (dang la mac dinh)." % f)
    except OSError as e:
        print("Khong xoa duoc %s: %s" % (f, e))
        rc = 1
if rc == 0:
    print("Xong: root/sudo = Super Admin, nguoi khac chua co quyen.")
sys.exit(rc)
