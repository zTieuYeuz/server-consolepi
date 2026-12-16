#!/usr/bin/env python3
# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""nguoidung-cuu-ho: cuu ho kho nguoi dung 2.0.10, chay bang root tren Pi, KHONG can dang nhap web (doc/ghi truc tiep tep). Moi lenh ghi vao migrate.log.
    sudo python3 /opt/console-pi/scripts/nguoidung-cuu-ho.py --liet-ke
    sudo python3 .../nguoidung-cuu-ho.py --tat-mfa <ten>        tat va xoa MFA cua mot nguoi (mat dien thoai, lech gio)
    sudo python3 .../nguoidung-cuu-ho.py --mo-chan <ten>        mo chan
    sudo python3 .../nguoidung-cuu-ho.py --dat-mat-khau <ten>   dat mat khau moi cho user local (hoi o nhap AN hoac doc bien CS_MAT_KHAU_MOI; KHONG nhan qua tham so dong lenh)
    sudo python3 .../nguoidung-cuu-ho.py --mo-khoa-dang-nhap    go MOI khoa chong do mat khau (xoa chong-doan.json; dich vu dang chay tu doc lai, khong can khoi dong lai)
    sudo python3 .../nguoidung-cuu-ho.py --ve-mac-dinh          xoa kho nguoi dung + rbac.json: root/sudo = Super Admin, nguoi khac mat quyen (nhu rbac-reset.py)
    --thu-muc DUONG   thu muc du lieu goc (mac dinh $CONSOLE_PI_DATA hoac /var/lib/console-system | /var/lib/console-pi)"""
import argparse
import getpass
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from consolesystem.core import chongdoan as CD  # noqa: E402
from consolesystem.core import chuyen_nguoidung as CN  # noqa: E402
from consolesystem.core import dichuyen  # noqa: E402
from consolesystem.core import nguoidung as ND  # noqa: E402


def goc_mac_dinh():
    g = os.environ.get("CONSOLE_PI_DATA")
    if g:
        return g
    moi = "/var/lib/console-system"
    return moi if os.path.exists(os.path.join(moi, ".bo-cuc-moi")) else "/var/lib/console-pi"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--thu-muc", default=goc_mac_dinh())
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--liet-ke", action="store_true")
    g.add_argument("--tat-mfa", metavar="TEN")
    g.add_argument("--mo-chan", metavar="TEN")
    g.add_argument("--dat-mat-khau", metavar="TEN")
    g.add_argument("--ve-mac-dinh", action="store_true")
    g.add_argument("--mo-khoa-dang-nhap", action="store_true")
    a = ap.parse_args(argv)
    root = a.thu_muc
    file_nd, file_khoa = CN.duong_kho(root)
    if a.mo_khoa_dang_nhap:
        CD.FILE = os.path.join(CN.thu_muc_du_lieu(root), "chong-doan.json")
        CD.xoa_het()
        dichuyen._nhat_ky(root, viec="cuu-ho-nguoi-dung", lenh="mo-khoa-dang-nhap")
        print("Da go moi khoa chong do mat khau (%s)." % CD.FILE)
        return 1 if os.path.exists(CD.FILE) else 0
    try:
        with ND.kho_tai(file_nd, file_khoa):
            if a.liet_ke:
                if ND.kho_hong():
                    print("KHO HONG (khong doc duoc). Dung --ve-mac-dinh de dat lai; Chua dat lai thi root/sudo cung KHONG dang nhap web duoc.")
                    return 1
                d = ND.doc()
                for uid, u in sorted(d["nguoi_dung"].items(), key=lambda x: x[1]["ten"]):
                    print("%-24s %-6s %-10s %s%s mfa=%s" % (u["ten"], u["loai"], u["trang_thai"], "super-admin " if u["super_admin"] else "", "goc " if u["goc"] else "",
                                                           "da-cai" if u["mfa"]["da_cai"] else ("bat-buoc-chua-cai" if ND.mfa_bat_buoc(u) else "khong")))
                return 0
            if a.ve_mac_dinh:
                for f in (file_nd, os.path.join(CN.thu_muc_du_lieu(root), "rbac.json")):
                    try:
                        os.remove(f)
                        print("Da xoa", f)
                    except FileNotFoundError:
                        pass
                dichuyen._nhat_ky(root, viec="cuu-ho-nguoi-dung", lenh="ve-mac-dinh")
                return 0
            ten = a.tat_mfa or a.mo_chan or a.dat_mat_khau
            uid, u = ND.tim_theo_ten(ten)
            if not uid:
                print("Khong co nguoi dung '%s'." % ten[:64])
                return 1
            if a.tat_mfa:
                ND.dat_lai_mfa(uid)
                ND._sua(lambda d: d["nguoi_dung"][uid]["mfa"].update(bat_buoc=False))
                dichuyen._nhat_ky(root, viec="cuu-ho-nguoi-dung", lenh="tat-mfa", nguoi=u["ten"])
                print("Da tat MFA cua %s (phien dang mo cua ho het hieu luc)." % u["ten"])
                if u.get("goc"):
                    print("Luu y: %s la tai khoan goc nen MFA luon bat buoc: lan dang nhap sau se duoc dan vao cai lai MFA (khong can ma ghi danh)." % u["ten"])
            elif a.mo_chan:
                ND.mo_chan(uid)
                dichuyen._nhat_ky(root, viec="cuu-ho-nguoi-dung", lenh="mo-chan", nguoi=u["ten"])
                print("Da mo chan %s." % u["ten"])
            else:
                if u["loai"] != "local":
                    print("%s la tai khoan he thong: doi mat khau bang he dieu hanh (passwd)." % u["ten"])
                    return 1
                mk = os.environ.get("CS_MAT_KHAU_MOI") or getpass.getpass("Mat khau moi cho %s: " % u["ten"])
                ND.dat_mat_khau(uid, mk)
                dichuyen._nhat_ky(root, viec="cuu-ho-nguoi-dung", lenh="dat-mat-khau", nguoi=u["ten"])
                print("Da dat mat khau moi cho %s (phien dang mo cua ho het hieu luc)." % u["ten"])
    except ND.LoiNguoiDung as e:
        print("LOI:", e, file=sys.stderr)
        return 1
    except OSError as e:
        print("LOI tep:", e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
