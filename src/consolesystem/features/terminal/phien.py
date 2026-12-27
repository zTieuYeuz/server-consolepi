# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""
Console System - PHIEN KET NOI kieu MobaXterm (27/09/2026, quản trị viên: "lam lai
phan console ssh de nguoi ta de cau hinh hon, giong MobaXterm").

Truoc day Console, SSH, Terminal la 3 trang rieng, moi trang 1 khung, SSH chi
mo duoc 1 thiet bi 1 luc va phai go lai IP moi lan. Nay 1 trang duy nhat:
  - Danh sach PHIEN DA LUU (ten, nhom, SSH/Telnet/Serial) + cong console tu
    nhan + terminal cua may - bam 1 cai la mo.
  - Nhieu TAB cung luc; dong tab / tai lai trang khong mat phien (tmux).
  - Ket noi nhanh: go "ssh admin@10.0.0.1", "telnet 10.0.0.1", "ttyUSB0".
  - Moi tab: gui tap lenh (thu vien lenh, dan tung dong an toan), go mat
    khau giup, luu log man hinh, ngat phien, mo toan man hinh.
  - Rot ket noi -> Enter de ket noi lai (xem scripts/phien-chay.py).

Terminal that su: ttyd console-system-term-phien (UNIX socket phien.sock, sau nginx
/term-phien/?arg=<ma>) chay scripts/phien-mo.sh -> tmux.

BAO MAT:
  - host/user loc giong ssh.py (ky tu dau phai la chu/so - chan chen co lenh
    kieu "-oProxyCommand=..."), chay bang danh sach doi so, khong qua shell.
  - 2.0.10: danh sach thiet bi + mat khau RIENG TUNG USER (data/phien/<chu>.json, 0600; mat khau ma hoa AES-GCM, core/mat_khau_thiet_bi.py); phien dang mo co CHU
    (ve ngau nhien, tmux p-<chu8>-<ma>, core/phien_co_chu.py). Mat khau chi luu khi nguoi dung tich "Luu mat khau", khong bao gio tra ve trinh duyet
    (API chi tra "co_mat_khau"). Go mat khau = tmux load-buffer (stdin) + paste-buffer -d khi thay dau nhac (go_mk.py).
"""
from consolesystem.core import taisan as _taisan
from consolesystem.core.tmuxten import chinh_xac as _tx
import sys as _sys
_sys.modules["ui.phien"] = _sys.modules[__name__]   # B2: ten cu tro toi chinh module nay ngay tu dau (vong import)
import os
import re
import secrets
import subprocess
import time

from flask import Response, jsonify, request

from consolesystem.core import kho_phien as KP
from consolesystem.core import khoa_serial as KS
from consolesystem.core import mat_khau_thiet_bi as MKTB
from consolesystem.core.esc import o_csv
from consolesystem.core import phien_co_chu as PV
from ui.layout import render_page
from consolesystem.features.terminal.terminal import NHIP_JS

MAU_HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:\-]{0,254}")
MAU_USER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-\\]{0,63}")
# RDP (2.0.11): ten dang nhap Windows co the la UPN "user@domain", "DOMAIN\\user" hoac co dau cach/chu co dau; di vao guacd bang
# tham so do dai (khong qua shell) nhung van chan ky tu dieu khien, < > " ; va ky tu dau la dau gach (chen co lenh).
MAU_USER_RDP = re.compile(r"(?:[A-Za-z0-9][A-Za-z0-9.\-]{0,62}\\)?[^\W_](?:[\w .\-]{0,62}[\w.\-])?(?:@[A-Za-z0-9][A-Za-z0-9.\-]{0,252})?")
MAU_DOMAIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9.\-]{0,252}")
BAO_MAT_RDP = ("any", "nla", "tls", "rdp")
MAU_MA = re.compile(r"[a-z0-9][a-zA-Z0-9-]{0,47}")   # chu hoa: serial-ttyUSB0
BAUD = (1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200)
_DAU_NHAC_MK = re.compile(r"(password|passphrase|mat khau|mật khẩu)[^:]*:\s*$", re.I)


# ------------------------------------------------------------------ du lieu
# Kho data/phien/<chu>.json nam o core/kho_phien.py (dung chung voi trang Remote Desktop); ten cu giu lai cho ma/test dang goi.
_file_chu = KP.file_chu
_doc = KP.doc
_ghi = KP.ghi


def _cong_serial():
    """Cac cong console dang cam + ten goi nho (neu da dat)."""
    try:
        from ui.home import load_names
        ten = load_names() or {}
    except Exception:
        ten = {}
    ra = []
    for n in sorted(os.listdir("/dev")):
        if re.fullmatch(r"tty(USB|ACM)\d+", n):
            ra.append({"ma": f"serial-{n}", "loai": "serial", "cong": n,
                       "ten": ten.get(n) or f"Cổng console {n}"})
    return ra


if KS.dong_cua not in PV.MOC_DONG_THEO_TEN:
    PV.MOC_DONG_THEO_TEN.append(KS.dong_cua)


def _cong_cua(ma):
    """'serial-ttyUSB0' -> 'ttyUSB0'; ma khac -> None."""
    return ma[len("serial-"):] if ma.startswith("serial-") else None


def ten_tmux(ma, chu=None):
    """Ten tmux cua phien. local / serial-* la tai nguyen cua Pi (dung chung); thiet bi mang = RIENG TUNG CHU (`chu` bat buoc)."""
    if ma == "local":
        return "consolepi-local"
    if ma.startswith("serial-"):
        return "console-" + ma[len("serial-"):]
    return PV.ten_tmux(chu, ma)


_cong_khai = KP.cong_khai


def kiem_tra(f):
    """Chuan hoa + kiem tra 1 phien tu form. Tra (loi, phien)."""
    loai = f.get("loai", "ssh")
    if loai not in ("ssh", "telnet", "serial", "rdp"):
        return "Loại phiên không hợp lệ.", None
    p = {"loai": loai, "ten": (f.get("ten") or "").strip()[:60],
         "nhom": _chuan_nhom(f.get("nhom")), "ghi_chu": (f.get("ghi_chu") or "").strip()[:200]}
    if loai == "rdp":
        return _kiem_tra_rdp(f, p)
    if loai in ("ssh", "telnet"):
        host = (f.get("host") or "").strip()
        if not MAU_HOST.fullmatch(host):
            return "Địa chỉ không hợp lệ (bắt đầu bằng chữ/số; chỉ gồm chữ, số, . - _ :).", None
        try:
            cong = int(f.get("port") or (22 if loai == "ssh" else 23))
        except ValueError:
            return "Cổng phải là số.", None
        if not 1 <= cong <= 65535:
            return "Cổng phải trong khoảng 1-65535.", None
        user = (f.get("user") or "").strip()
        if loai == "ssh" and user and not MAU_USER.fullmatch(user):
            return "Tên đăng nhập không hợp lệ.", None
        p.update(host=host, port=cong, user=user if loai == "ssh" else "")
        p["ten"] = p["ten"] or (f"{user}@{host}" if user else host)
    else:
        cong = (f.get("cong") or "").strip()
        if not re.fullmatch(r"tty(USB|ACM)\d+", cong):
            return "Chọn cổng console (ttyUSB0...).", None
        try:
            baud = int(f.get("baud") or 9600)
        except ValueError:
            baud = 9600
        if baud not in BAUD:
            return "Tốc độ baud không hợp lệ.", None
        p.update(cong=cong, baud=baud)
        p["ten"] = p["ten"] or cong
    return None, p


def _kiem_tra_rdp(f, p):
    host = (f.get("host") or "").strip()
    if not MAU_HOST.fullmatch(host):
        return "Địa chỉ không hợp lệ (bắt đầu bằng chữ/số; chỉ gồm chữ, số, . - _ :).", None
    try:
        cong = int(f.get("port") or 3389)
    except (TypeError, ValueError):
        return "Cổng phải là số.", None
    if not 1 <= cong <= 65535:
        return "Cổng phải trong khoảng 1-65535.", None
    import unicodedata
    user = unicodedata.normalize("NFC", str(f.get("user") or "")).strip()       # ten co dau go dang to hop (NFD) -> dang dung san
    if user and not MAU_USER_RDP.fullmatch(user):
        return "Tên đăng nhập không hợp lệ (dạng ten, ten@domain hoặc DOMAIN\\ten).", None
    domain = str(f.get("domain") or "").strip()
    if domain and not MAU_DOMAIN.fullmatch(domain):
        return "Domain chỉ gồm chữ, số, dấu chấm và gạch ngang.", None
    bm = str(f.get("security") or "any").strip()
    if bm not in BAO_MAT_RDP:
        return "Chế độ bảo mật không hợp lệ.", None
    p.update(host=host, port=cong, user=user, domain=domain, security=bm)
    p["ten"] = p["ten"] or (f"{user}@{host}" if user else host)
    return None, p


# Do manh che do bao mat RDP: doi sang che do YEU hon = coi nhu doi dich (bo mat khau da luu, L-3). "any" de guacd thuong luong (co the xuong "rdp").
_MUC_BAO_MAT = {"rdp": 0, "any": 1, "tls": 2, "nla": 3}


def _doi_dich(cu, p):
    """True khi ban ghi moi `p` khong con la cung dich/cung muc an toan voi `cu` -> mat khau da luu KHONG duoc dung tiep."""
    if any(str(cu.get(k, "")) != str(p.get(k, "")) for k in ("loai", "host", "port", "user", "cong", "domain")):
        return True
    if p.get("loai") == "rdp":
        return _MUC_BAO_MAT.get(p.get("security") or "any", 1) < _MUC_BAO_MAT.get(cu.get("security") or "any", 1)
    return False


def _ma_moi(p, da_dung=()):
    """Ma phien moi tu ten (bo dau, a-z0-9-) + 8 ky tu hex ngau nhien, LAP toi khi khong trung `da_dung` (T-3: truoc chi 4 hex, khong kiem trung
    -> nhap CSV nhieu dong cung ten ghi de im lang ca phien SSH da luu)."""
    import unicodedata
    khong_dau = unicodedata.normalize("NFD", p["ten"].replace("đ", "d").replace("Đ", "D"))
    khong_dau = "".join(c for c in khong_dau if unicodedata.category(c) != "Mn")
    goc = re.sub(r"[^a-z0-9]+", "-", khong_dau.lower()).strip("-")[:30] or p["loai"]
    while True:
        ma = f"{goc}-{secrets.token_hex(4)}"
        if ma not in da_dung:
            return ma


def _bo_sung_rdp(d, f):
    """Phien RDP: (1) sua tu form chua co o Domain/Bao mat (thieu khoa) -> giu gia tri cu, khong lam mat mat khau;
    (2) luu khong kem ma (trang Remote Desktop) ma da co may cung host+user -> cap nhat ban ghi do, khong tao ban trung."""
    f = dict(f)
    ma = (f.get("ma") or "").strip()
    if not ma:
        host, user = str(f.get("host") or "").strip().lower(), str(f.get("user") or "").strip().lower()
        cu = next((x for x in d["phien"] if x.get("loai") == "rdp" and not x.get("tam")
                   and str(x.get("host", "")).lower() == host and str(x.get("user", "")).lower() == user), None)
        if cu:
            f["ma"] = cu["ma"]
            f["host"], f["user"] = cu.get("host", ""), cu.get("user", "")     # cung may (khac hoa/thuong): giu cach viet cu, khong lam mat mat khau
            f.setdefault("ten", cu.get("ten", ""))
            f["ten"] = f["ten"] or cu.get("ten", "")
            f.setdefault("nhom", cu.get("nhom", ""))
    else:
        cu = next((x for x in d["phien"] if x.get("ma") == ma and x.get("loai") == "rdp"), None)
    if cu:
        for k in ("domain", "security", "ghi_chu"):
            if k not in f:
                f[k] = cu.get(k, "")
    return f


_LOI_MK_XUONG_DONG = ("Mật khẩu có ký tự xuống dòng (Enter): không lưu được vì khi tự gõ, phần sau dấu xuống dòng sẽ bị gõ như LỆNH "
                      "trên thiết bị. Nhập lại mật khẩu trên một dòng.")


def _mk_xuong_dong(mk):
    from consolesystem.features.terminal.go_mk import co_xuong_dong
    return co_xuong_dong(str(mk or ""))


def luu(chu, f):
    d = _doc(chu)
    if f.get("loai") == "rdp":
        f = _bo_sung_rdp(d, f)
    loi, p = kiem_tra(f)
    if loi:
        return False, loi, None
    if f.get("loai") in ("ssh", "telnet") and f.get("luu_mat_khau") and _mk_xuong_dong(f.get("mat_khau")):
        return False, _LOI_MK_XUONG_DONG, None
    ma = (f.get("ma") or "").strip()
    cu = next((x for x in d["phien"] if x.get("ma") == ma), None) if ma else None
    if cu:
        mk = cu.get("mk", "")
        doi_dich = _doi_dich(cu, p)
        cu.clear(); cu.update(p); cu["ma"] = ma
        if doi_dich:
            mk = ""                     # doi host/cong/loai/user = mat khau cu KHONG con hop le: bat buoc nhap lai (tranh gui mat khau toi may khac)
    else:
        ma = _ma_moi(p, {x.get("ma") for x in d["phien"]})
        mk = ""
        cu = dict(p, ma=ma, tao_luc=time.time())
        d["phien"].append(cu)
    # Mat khau: o trong = giu nguyen; tich "xoa" = bo
    if f.get("xoa_mat_khau"):
        mk = ""
    elif f.get("mat_khau") and f.get("luu_mat_khau") and cu["loai"] != "serial":
        mk = MKTB.ma_hoa(chu, ma, str(f.get("mat_khau")))
    if mk and cu["loai"] != "serial":
        cu["mk"] = mk
    else:
        cu.pop("mk", None)
    cu.pop("tam", None)
    if cu.get("nhom"):
        _chot_nhom(d)
    _ghi(chu, d)
    return True, "Đã lưu phiên.", ma


# ---- NHOM PHIEN (19/10/2026, quản trị viên: "tao nhom truoc, luc tao phien thi xo xuong cac nhom de chon")
# Danh sach nhom da tao luu trong data/phien/<chu>.json - nhom van ton tai khi chua co phien nao. 2.0.13: HAI danh sach rieng
# ("nhom_ds" cho SSH/Telnet/Serial, "nhom_rdp_ds" cho Remote Desktop, xem core/kho_phien.py); `loai` = "rdp" hoac bat ky loai terminal.
# Phien chi luu TEN nhom (p["nhom"]); doi ten / xoa nhom cap nhat luon cac phien thuoc nhom do.
NHOM_HE_THONG = {"máy này", "cổng console (tự nhận)", "đã lưu", "kết nối nhanh gần đây"}


def _chuan_nhom(ten):
    ten = re.sub(r"\s+", " ", (ten or "").strip())[:40]
    return "" if re.search(r"[\x00-\x1f<>]", ten) else ten


def _cung_ben(p, loai):
    return (p.get("loai") == "rdp") == (loai == "rdp")


def _nhom_ds(d, loai="ssh"):
    """Cac nhom da tao + cac nhom dang duoc may cung ben dung (phien cu tu go tay), khong trung hoa/thuong."""
    ra, thay = [], set()
    for n in list(d.get(KP.khoa_nhom(loai)) or []) + [p.get("nhom") for p in d["phien"] if p.get("nhom") and _cung_ben(p, loai)]:
        n = _chuan_nhom(n)
        if n and n.lower() not in thay:
            thay.add(n.lower()); ra.append(n)
    return sorted(ra, key=str.lower)


def _ben(loai):
    return "rdp" if loai == "rdp" else "ssh"


def _chot_nhom(d):
    """Ghi lai ca hai danh sach sau khi them/sua may (file CSV co the co ca hai loai)."""
    for loai in ("ssh", "rdp"):
        d[KP.khoa_nhom(loai)] = _nhom_ds(d, loai)


def nhom_tao(chu, ten, loai="ssh"):
    ten = _chuan_nhom(ten)
    if not ten:
        return False, "Hãy đặt tên nhóm (tối đa 40 ký tự, không dùng < >).", None
    if ten.lower() in NHOM_HE_THONG:
        return False, f"Tên \"{ten}\" là tên nhóm của hệ thống, hãy chọn tên khác.", None
    d = _doc(chu)
    co = next((n for n in _nhom_ds(d, loai) if n.lower() == ten.lower()), None)
    if co:
        return True, f"Nhóm \"{co}\" đã có.", co
    d[KP.khoa_nhom(loai)] = _nhom_ds(d, loai) + [ten]
    _ghi(chu, d)
    return True, f"Đã tạo nhóm \"{ten}\".", ten


def nhom_doi_ten(chu, cu, moi, loai="ssh"):
    cu, moi = _chuan_nhom(cu), _chuan_nhom(moi)
    if not moi:
        return False, "Hãy đặt tên nhóm mới."
    if moi.lower() in NHOM_HE_THONG:
        return False, f"Tên \"{moi}\" là tên nhóm của hệ thống, hãy chọn tên khác."
    d = _doc(chu)
    ds = _nhom_ds(d, loai)
    goc = next((n for n in ds if n.lower() == cu.lower()), None)
    if not goc:
        return False, "Không tìm thấy nhóm."
    if moi.lower() != goc.lower() and any(n.lower() == moi.lower() for n in ds):
        return False, f"Đã có nhóm \"{moi}\"."
    d[KP.khoa_nhom(loai)] = [moi if n == goc else n for n in ds]
    for p in d["phien"]:
        if (p.get("nhom") or "") == goc and _cung_ben(p, loai):
            p["nhom"] = moi
    _ghi(chu, d)
    return True, f"Đã đổi tên nhóm thành \"{moi}\"."


def nhom_xoa(chu, ten, loai="ssh"):
    """Xoa nhom: may trong nhom KHONG bi xoa, chi thanh khong nhom. Chi dong toi danh sach va may cua ben `loai`."""
    ten = _chuan_nhom(ten)
    d = _doc(chu)
    ds = _nhom_ds(d, loai)
    goc = next((n for n in ds if n.lower() == ten.lower()), None)
    if not goc:
        return False, "Không tìm thấy nhóm.", 0
    d[KP.khoa_nhom(loai)] = [n for n in ds if n != goc]
    dem = 0
    for p in d["phien"]:
        if (p.get("nhom") or "") == goc and _cung_ben(p, loai):
            p["nhom"] = ""
            dem += 1
    _ghi(chu, d)
    chuyen = (f" {dem} máy được chuyển về \"Chưa xếp nhóm\"." if loai == "rdp" else f" {dem} phiên được chuyển về \"Đã lưu\".") if dem else ""
    return True, f"Đã xoá nhóm \"{goc}\"." + chuyen, dem


def xoa(chu, ma):
    d = _doc(chu)
    d["phien"] = [x for x in d["phien"] if x.get("ma") != ma]
    _ghi(chu, d)
    ngat(chu, ma)


def ngat(chu, ma):
    # Ke ca "Terminal may nay" (19/10/2026, quản trị viên: tat phien roi mo lai van ra man hinh cu). Phien thiet bi mang: chi dong phien CUA CHINH CHU.
    if ma.startswith("serial-"):
        KS.nha(_cong_cua(ma), chu)                  # cong console: chi NGUOI GIU ngat/nha duoc (nguoi khac khong giet duoc phien cua nguoi giu)
    elif ma == "local":
        subprocess.run(["tmux", "kill-session", "-t", _tx(ten_tmux(ma))], capture_output=True, timeout=5)
    else:
        PV.dong_theo_ma(chu, ma)


def ket_noi_nhanh(chu, chuoi):
    """
    "ssh admin@10.0.0.1[:2222]", "admin@10.0.0.1", "10.0.0.1" (ssh),
    "telnet 10.0.0.1[:23]", "ttyUSB0". Tao phien TAM (khong hien trong danh
    sach da luu, tu don sau 1 ngay). Tra (ok, thong_bao, ma).
    """
    s = (chuoi or "").strip()
    m = re.fullmatch(r"(tty(?:USB|ACM)\d+)", s)
    if m:
        return True, "", f"serial-{m.group(1)}"
    loai = "ssh"
    m = re.fullmatch(r"(ssh|telnet)\s+(.+)", s, re.I)
    if m:
        loai, s = m.group(1).lower(), m.group(2).strip()
    user, _, host = s.rpartition("@")
    port = ""
    if ":" in host and host.count(":") == 1:
        host, port = host.split(":")
    loi, p = kiem_tra({"loai": loai, "host": host, "user": user, "port": port})
    if loi:
        return False, loi, None
    d = _doc(chu)
    gio = time.time()
    d["phien"] = [x for x in d["phien"] if not (x.get("tam") and gio - x.get("tao_luc", 0) > 86400)]
    for x in d["phien"]:
        if x.get("tam") and all(x.get(k) == p.get(k) for k in ("loai", "host", "port", "user")):
            _ghi(chu, d)
            return True, "", x["ma"]
    ma = "nhanh-" + secrets.token_hex(3)
    d["phien"].append(dict(p, ma=ma, tam=True, tao_luc=gio))
    _ghi(chu, d)
    return True, "", ma


def _man_hinh(tmux):
    r = subprocess.run(["tmux", "capture-pane", "-p", "-t", _tx(tmux)], capture_output=True, text=True, timeout=5)
    return r.stdout if r.returncode == 0 else ""


def go_mat_khau(chu, ma, mk=None, cho_giay=15):
    """Doi dau nhac mat khau roi go vao phien CUA CHINH CHU (mk nguoi dung vua nhap, hoac mk da luu cua chu - giai ma tai cho, khong tra ra ngoai)."""
    if mk is None:
        p = next((x for x in _doc(chu)["phien"] if x.get("ma") == ma), None)
        mk = MKTB.giai_ma(chu, ma, (p or {}).get("mk", ""))
    if not mk:
        return False, "Phiên này chưa lưu mật khẩu."
    tmux = ten_tmux(ma, chu)
    het = time.time() + cho_giay
    while time.time() < het:
        try:
            dong = [l.rstrip() for l in _man_hinh(tmux).splitlines() if l.strip()]
        except (subprocess.SubprocessError, OSError):
            return False, "Không đọc được màn hình phiên (tmux không phản hồi)."
        if dong and _DAU_NHAC_MK.search(dong[-1]):
            from consolesystem.features.terminal.go_mk import go_vao_tmux
            ok, loi = go_vao_tmux(tmux, mk)                  # mat khau qua stdin (load-buffer), khong qua argv
            return (True, "Đã gõ mật khẩu.") if ok else (False, loi)
        time.sleep(0.4)
    return False, "Không thấy dấu nhắc mật khẩu trên màn hình phiên này."


# ---- XUAT / NHAP CSV (2.0.11 B3). Xuat KHONG co mat khau; nhap: 1 MB, 2000 dong, xem truoc tung dong roi moi ghi, mat khau ma hoa ngay
# luc doc (file CSV goc khong luu tren Pi: trinh duyet gui lai cung file khi bam "Nhap").
COT_CSV = ("ten", "nhom", "loai", "host", "port", "user", "domain", "security", "ghi_chu")
CSV_TOI_DA_BYTE = 1024 * 1024
CSV_TOI_DA_DONG = 2000


def _o_an_toan(v):
    """Chan chen cong thuc khi mo bang Excel/LibreOffice: o bat dau bang = + - @ Tab CR -> them ' o dau."""
    return o_csv("" if v is None else str(v))


def xuat_csv(chu, ben=None):
    """ben: "ssh" (SSH/Telnet) | "rdp" = chi may cua tab do; None = ca hai."""
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(COT_CSV)
    for p in _doc(chu)["phien"]:
        if p.get("tam") or p.get("loai") not in ("ssh", "telnet", "rdp") or (ben and not _cung_ben(p, ben)):
            continue
        w.writerow([_o_an_toan(p.get(k, "")) for k in COT_CSV])
    return "﻿" + buf.getvalue()          # BOM: Excel tren Windows doc dung tieng Viet


def _bo_dau_nhay(v):
    """Nguoc cua _o_an_toan (de xuat roi nhap lai khong doi du lieu)."""
    return v[1:] if len(v) > 1 and v[0] == "'" and v[1] in "=+-@\t\r" else v


def nhap_csv(chu, du_lieu, ghi=False, trung="bo_qua", ben=None):
    """Doc CSV (bytes). Tra (loi_toan_file, ket_qua_tung_dong, so_da_ghi). ghi=False: chi xem truoc, khong dong vao kho.
    ben: "ssh" | "rdp" = chi nhan may cua tab do, dong cua ben kia bao loi; None = nhan ca hai (cot loai trong = rdp).
    trung: 'bo_qua' | 'ghi_de' cho dong trung (loai, host, user) voi phien da luu. Mat khau (cot mat_khau, tuy chon) ma hoa NGAY khi doc dong."""
    import csv
    import io
    if trung not in ("bo_qua", "ghi_de"):
        return "Chọn cách xử lý dòng trùng không hợp lệ.", [], 0
    if len(du_lieu or b"") > CSV_TOI_DA_BYTE:
        return "File quá 1 MB.", [], 0
    try:
        txt = (du_lieu or b"").decode("utf-8-sig")
    except UnicodeDecodeError:
        return "File phải là CSV mã UTF-8.", [], 0
    if "\x00" in txt:
        return "File không phải CSV văn bản.", [], 0
    try:
        return _nhap_csv_doc(chu, csv.DictReader(io.StringIO(txt, newline="")), ghi, trung, ben)
    except csv.Error:
        return "File CSV hỏng (ô quá dài hoặc dấu ngoặc kép không đóng).", [], 0


def _nhap_csv_doc(chu, doc, ghi, trung, ben=None):
    cot = [c.strip().lower() for c in (doc.fieldnames or [])]
    if "host" not in cot:
        return "Thiếu dòng tiêu đề hoặc cột host (cột: %s, mat_khau tùy chọn)." % ",".join(COT_CSV), [], 0
    doc.fieldnames = cot
    d = _doc(chu)
    da_co = {(x.get("loai"), str(x.get("host", "")).lower(), str(x.get("user", "")).lower()): x
             for x in d["phien"] if not x.get("tam")}
    ra, ghi_ds, thay = [], [], set()
    ma_dung = {x.get("ma") for x in d["phien"]}                 # ma da co + ma se ghi trong file nay: khong cap trung
    for i, dong in enumerate(doc, start=2):
        if i - 1 > CSV_TOI_DA_DONG:
            return "File quá %d dòng dữ liệu." % CSV_TOI_DA_DONG, [], 0
        f = {k: _bo_dau_nhay(str(v or "").strip()) for k, v in dong.items() if k}
        if not any(f.values()):
            continue
        mk = f.pop("mat_khau", "")
        f["loai"] = (f.get("loai") or ben or "rdp").lower()
        kq = {"dong": i, "ten": f.get("ten", "")[:60], "loai": f["loai"][:10], "host": f.get("host", "")[:80], "user": f.get("user", "")[:64],
              "co_mat_khau": bool(mk)}
        if f["loai"] not in ("ssh", "telnet", "rdp"):
            loi, p = "Loại chỉ được ssh, telnet hoặc rdp.", None
        elif ben and not _cung_ben(f, ben):
            loi, p = ("Máy SSH/Telnet: hãy nhập ở tab Terminal." if ben == "rdp" else "Máy RDP: hãy nhập ở tab Remote Desktop."), None
        elif f["loai"] in ("ssh", "telnet") and _mk_xuong_dong(mk):
            loi, p = _LOI_MK_XUONG_DONG, None
        elif None in dong:
            loi, p = "Dòng có nhiều cột hơn tiêu đề.", None
        else:
            loi, p = kiem_tra(f)
        if loi:
            kq.update(trang_thai="loi", loi=loi)
            ra.append(kq)
            continue
        khoa = (p["loai"], str(p.get("host", "")).lower(), str(p.get("user", "")).lower())
        if khoa in thay:
            kq.update(trang_thai="loi", loi="Trùng với một dòng phía trên trong file.")
            ra.append(kq)
            continue
        thay.add(khoa)
        cu = da_co.get(khoa)
        kq.update(ten=p["ten"], trang_thai=("trung" if cu else "hop_le"))
        if cu and trung == "bo_qua":
            kq["xu_ly"] = "bỏ qua"
        elif cu:
            # L1: cot VANG trong file = giu gia tri cu (chi o co mat moi ghi de); host/user giu cach viet cu (khop khong phan biet hoa/thuong)
            vang = [k for k in COT_CSV if k not in cot]
            f2 = dict(f, host=cu.get("host", ""), user=cu.get("user", ""), **{k: cu.get(k, "") for k in vang})
            loi2, p2 = kiem_tra(f2)
            if loi2:
                kq.update(trang_thai="loi", loi=loi2)
                ra.append(kq)
                continue
            p = p2
            kq.update(ten=p["ten"], xu_ly="ghi đè", giu_cot=[k for k in vang if k not in ("loai", "host", "user")])
            ghi_ds.append((p, cu["ma"], MKTB.ma_hoa(chu, cu["ma"], mk) if mk else None))
        else:
            kq["xu_ly"] = "thêm mới"
            ma = _ma_moi(p, ma_dung)
            ma_dung.add(ma)
            ghi_ds.append((p, ma, MKTB.ma_hoa(chu, ma, mk) if mk else None))
        mk = ""
        ra.append(kq)
    if not ghi:
        return None, ra, 0
    for p, ma, goi in ghi_ds:
        cu = next((x for x in d["phien"] if x.get("ma") == ma), None)
        if cu:
            giu = cu.get("mk", "")
            doi_dich = _doi_dich(cu, p)
            tao = cu.get("tao_luc", time.time())
            cu.clear(); cu.update(p); cu.update(ma=ma, tao_luc=tao)
            if goi or (giu and not doi_dich):
                cu["mk"] = goi or giu
        else:
            cu = dict(p, ma=ma, tao_luc=time.time())
            if goi:
                cu["mk"] = goi
            d["phien"].append(cu)
    if ghi_ds:
        _chot_nhom(d)
        _ghi(chu, d)
    return None, ra, len(ghi_ds)


# ------------------------------------------------------------------ giao dien
TRANG = _taisan.doc("features/terminal/phien.TRANG.html")


JS = _taisan.doc("features/terminal/phien.JS.html")

# 2.0.11 B2: tab "Remote Desktop" trong trang Phien - thanh tab + #pt-rdp (HTML), CSS va JS rieng. Noi dung trang cu boc trong #pt-term.
_RDP_HTML_DAU, _RDP_HTML_CUOI = re.sub(r"\A\s*<!--.*?-->\s*", "", _taisan.doc("features/terminal/phien-rdp.TRANG.html"), flags=re.S).split("<!-- @@PT_TERM@@", 1)
_RDP_HTML_CUOI = _RDP_HTML_CUOI.split("-->", 1)[1]
TRANG_DAY_DU = (_RDP_HTML_DAU + '<div id="pt-term" role="tabpanel" aria-labelledby="pt-t-term">' + TRANG + "</div>" + _RDP_HTML_CUOI
                + "<style>" + _taisan.doc("features/terminal/phien-rdp.css") + "</style>")
JS_RDP = "<script>" + _taisan.doc("features/terminal/phien-rdp.js").replace("</script", "<\\/script") + "</script>"


CSS_GON = """
.main>.status{display:none;}
/* Che do cam ung: chua cho thanh duoi (~90px) de khong che dong lenh cuoi */
body.cd-cu .content{padding-bottom:96px !important;}
body.cd-cu .ph-khung{height:calc(100vh - 168px);}
.content{padding:10px 12px 10px;max-width:none;}
.content>h1,.content>.sub{display:none;}
"""


def _icon_hoa(html):
    """Thay [[i:ten]] / [[i:ten:lop]] trong TRANG bang icon SVG cua khung chung."""
    from ui.layout import svg_icon
    from ui.ph_icons import ph_icon
    html = re.sub(r"\[\[p:([a-z-]+)\]\]", lambda m: ph_icon(m.group(1)), html)
    return re.sub(r"\[\[i:([a-z]+)(?::([a-z]+))?\]\]",
                  lambda m: svg_icon(m.group(1), ("i " + m.group(2)) if m.group(2) else "i"), html)



def _nguoi():
    """(n, chu): danh tinh yeu cau (web.auth.nguoi_hien_tai) va id chu phien. chu None = khong xac dinh duoc."""
    from consolesystem.web.auth import chu_phien, nguoi_hien_tai
    n = nguoi_hien_tai()
    return n, chu_phien(n)


def _loi_json(msg, ma=400):
    return jsonify({"ok": False, "loi": msg, "msg": msg}), ma


def _co_serial(n):
    nc = n["nc"]
    return bool(nc.super_admin or nc.tuy_chon.get("thiet-bi-mang.serial"))


def _giu_cho_ui(dev, chu, n):
    """Thong tin nguoi giu cong cho giao dien: giu_boi (ten, rong neu tu do), la_chu (toi giu), thu_hoi_duoc (Super Admin)."""
    g = KS.nguoi_giu(dev)
    return {"giu_boi": g["ten"] if g else "", "la_chu": bool(g and g["chu"] == chu), "thu_hoi_duoc": bool(g and n["nc"].super_admin)}


def _chan_serial(n, chu, ma):
    """Cac API tren cong console (ma 'serial-*') chi cho NGUOI GIU. -> None neu duoc, nguoc lai tra loi (loi json, ma). Khong tu lay cong (viec cua /mo)."""
    dev = _cong_cua(ma)
    if dev is None:
        return None
    if not _co_serial(n):
        return _loi_json("Cổng serial cần quyền \"Gồm cổng console (serial)\".", 403)
    if not KS.la_chu(dev, chu):
        g = KS.nguoi_giu(dev)
        return _loi_json("Cổng đang được %s dùng." % g["ten"] if g else "Hãy mở cổng này trước (bạn chưa giữ cổng).", 423)
    return None


def _ghi_nhat_ky(n, viec, chi_tiet=""):
    try:
        from consolesystem.core.errlog import ghi_thao_tac
        ghi_thao_tac(viec, chi_tiet, nguoi=(n or {}).get("ten") or "-")
    except Exception as e:                                    # noqa: BLE001
        print("[phien] khong ghi duoc nhat ky: %s" % type(e).__name__, flush=True)


def _ten_nguoi(n):
    from consolesystem.web.auth import ten_hien_nguoi
    return ten_hien_nguoi(n)


def _ten_chu(chu):
    from consolesystem.core import nguoidung as ND
    if chu == "cuc-bo":
        return "(màn hình cục bộ)"
    if chu.startswith("ao-"):
        return chu[3:]
    return (ND.doc()["nguoi_dung"].get(chu) or {}).get("ten") or "(đã xóa)"


def register_phien(app):
    @app.route("/phien")
    def phien_trang():
        # Trang terminal: bo thanh trang thai + tieu de lon cua khung chung de
        # khung terminal duoc cao toi da (yeu cau 27/09/2026 - phan tren chiem
        # gan 1/3 man hinh cam ung). Tieu de thu nho nam cung hang Ket noi nhanh.
        hien = "/phien?tab=rdp" if request.args.get("tab") == "rdp" else "/phien"     # menu "Remote Desktop" sang khi vao tab RDP
        return render_page(_icon_hoa(TRANG_DAY_DU) + NHIP_JS + JS + JS_RDP, active=hien, title="Phiên kết nối", extra_css=CSS_GON)

    @app.route("/phien/api/ds")
    def phien_api_ds():
        n, chu = _nguoi()
        if not chu:
            return _loi_json("Không xác định được tài khoản.", 403)
        loai = _ben(request.args.get("loai"))
        d_doc = _doc(chu)
        nhom = _nhom_ds(d_doc, loai)
        luu_ds = [x for x in d_doc["phien"] if not x.get("tam") and _cung_ben(x, loai)]
        luu_ds.sort(key=lambda x: ((x.get("nhom") or "~").lower(), x.get("ten", "").lower()))
        dem = {g: sum(1 for p in luu_ds if (p.get("nhom") or "") == g) for g in nhom}
        if loai == "rdp":
            return jsonify({"phien": [dict(_cong_khai(p), sua=True) for p in luu_ds], "nhom": nhom, "nhom_dem": dem})
        ds = []
        if _co_serial(n):
            ds += [dict(p, nhom_hien="Cổng console (tự nhận)", **_giu_cho_ui(p["cong"], chu, n)) for p in _cong_serial()]
        if n["nc"].super_admin:
            ds.append({"ma": "local", "loai": "local", "ten": "Terminal máy này", "nhom_hien": "Máy này"})
        for p in luu_ds:
            if p.get("loai") == "serial" and not _co_serial(n):
                continue
            d = _cong_khai(p)
            d["sua"] = True
            if p.get("loai") == "serial":
                # Dung chung phien cua cong (1 cong serial chi 1 chuong trinh giu)
                d["mo_ma"] = "serial-" + p.get("cong", "")
                d.update(_giu_cho_ui(p.get("cong", ""), chu, n))
            d["nhom_hien"] = p.get("nhom") or "Đã lưu"
            ds.append(d)
        for p in d_doc["phien"]:
            if p.get("tam"):
                ds.append(dict(_cong_khai(p), nhom_hien="Kết nối nhanh gần đây", tam=True))
        return jsonify({"phien": ds, "nhom": nhom, "nhom_dem": dem})

    @app.route("/phien/api/nhom/tao", methods=["POST"])
    def phien_api_nhom_tao():
        n, chu = _nguoi()
        if not chu:
            return _loi_json("Không xác định được tài khoản.", 403)
        j = request.get_json(silent=True) or {}
        ok, msg, ten = nhom_tao(chu, j.get("ten", ""), _ben(j.get("loai")))
        return jsonify({"ok": ok, "loi": "" if ok else msg, "msg": msg, "ten": ten})

    @app.route("/phien/api/nhom/doi-ten", methods=["POST"])
    def phien_api_nhom_doi_ten():
        n, chu = _nguoi()
        if not chu:
            return _loi_json("Không xác định được tài khoản.", 403)
        j = request.get_json(silent=True) or {}
        ok, msg = nhom_doi_ten(chu, j.get("cu", ""), j.get("moi", ""), _ben(j.get("loai")))
        return jsonify({"ok": ok, "loi": "" if ok else msg, "msg": msg})

    @app.route("/phien/api/nhom/xoa", methods=["POST"])
    def phien_api_nhom_xoa():
        n, chu = _nguoi()
        if not chu:
            return _loi_json("Không xác định được tài khoản.", 403)
        j = request.get_json(silent=True) or {}
        ok, msg, dem = nhom_xoa(chu, j.get("ten", ""), _ben(j.get("loai")))
        return jsonify({"ok": ok, "loi": "" if ok else msg, "msg": msg, "so_phien": dem})

    @app.route("/phien/api/luu", methods=["POST"])
    def phien_api_luu():
        n, chu = _nguoi()
        if not chu:
            return _loi_json("Không xác định được tài khoản.", 403)
        j = request.get_json(silent=True) or {}
        if j.get("loai") == "serial" and not _co_serial(n):
            return _loi_json("Cổng serial của Pi cần quyền \"Gồm cổng console (serial)\".", 403)
        ok, msg, ma = luu(chu, j)
        return jsonify({"ok": ok, "loi": "" if ok else msg, "ma": ma})

    @app.route("/phien/api/xoa", methods=["POST"])
    def phien_api_xoa():
        n, chu = _nguoi()
        if not chu:
            return _loi_json("Không xác định được tài khoản.", 403)
        ma = (request.get_json(silent=True) or {}).get("ma", "")
        if MAU_MA.fullmatch(ma or ""):
            # local / serial-* la tai nguyen DUNG CHUNG cua Pi: nguoi khong du quyen chi xoa duoc ban ghi cua minh, khong duoc giet phien tmux
            if (ma == "local" and not n["nc"].super_admin) or (ma.startswith("serial-") and not _co_serial(n)):
                d = _doc(chu)
                d["phien"] = [x for x in d["phien"] if x.get("ma") != ma]
                _ghi(chu, d)
            else:
                xoa(chu, ma)
        return jsonify({"ok": True})

    @app.route("/phien/api/nhanh", methods=["POST"])
    def phien_api_nhanh():
        n, chu = _nguoi()
        if not chu:
            return _loi_json("Không xác định được tài khoản.", 403)
        chuoi = (request.get_json(silent=True) or {}).get("chuoi", "")
        low = (chuoi or "").strip().lower()
        if low.startswith("local") and not n["nc"].super_admin:
            return jsonify({"ok": False, "loi": "Terminal của Pi chỉ dành cho Super Admin.", "ma": ""}), 403
        if low.startswith(("tty", "/dev/tty")) and not _co_serial(n):
            return jsonify({"ok": False, "loi": "Cổng serial cần quyền \"Gồm cổng console (serial)\".", "ma": ""}), 403
        ok, msg, ma = ket_noi_nhanh(chu, chuoi)
        return jsonify({"ok": ok, "loi": msg, "ma": ma})

    @app.route("/phien/api/thu-vien")
    def phien_api_thu_vien():
        from ui.commands import load_library
        tap = []
        for t in load_library():
            lenh = t.get("commands", "")
            if isinstance(lenh, list):
                lenh = "\n".join(lenh)
            the = [x.strip() for x in str(t.get("tags", "")).split(",") if x.strip()]
            tap.append({"ten": t.get("name", ""), "mo_ta": t.get("desc", ""), "lenh": lenh, "the": the})
        return jsonify({"tap": tap})

    # ---- 2.0.11 B3: xuat / nhap CSV danh sach may (kho rieng cua nguoi goi)
    @app.route("/phien/api/csv/xuat")
    def phien_api_csv_xuat():
        n, chu = _nguoi()
        if not chu:
            return _loi_json("Không xác định được tài khoản.", 403)
        _ghi_nhat_ky(n, "Phiên kết nối: xuất CSV danh sách máy", "")
        ben = request.args.get("loai") if request.args.get("loai") in ("ssh", "rdp") else None
        ten = "%s-%s.csv" % ({"ssh": "terminal", "rdp": "remote-desktop"}.get(ben, "phien-da-luu"), time.strftime("%Y%m%d-%H%M"))
        return Response(xuat_csv(chu, ben), mimetype="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="%s"' % ten, "X-Content-Type-Options": "nosniff"})

    @app.route("/phien/api/csv/nhap", methods=["POST"])
    def phien_api_csv_nhap():
        n, chu = _nguoi()
        if not chu:
            return _loi_json("Không xác định được tài khoản.", 403)
        if (request.content_length or 0) > CSV_TOI_DA_BYTE + 64 * 1024:
            return jsonify({"ok": False, "loi": "File quá 1 MB.", "dong": [], "so_da_ghi": 0})
        import io
        request._get_file_stream = lambda *a, **k: io.BytesIO()    # L-4: phan tep giu trong RAM (werkzeug mac dinh tran ra dia khi > 500 KB)
        tep = request.files.get("tep")
        if tep is None:
            return _loi_json("Chưa chọn file CSV.")
        du_lieu = tep.stream.read(CSV_TOI_DA_BYTE + 1)          # doc trong RAM, KHONG luu file len dia
        ghi = request.form.get("che_do") == "ghi"
        loi, ds, so = nhap_csv(chu, du_lieu, ghi=ghi, trung=request.form.get("trung", "bo_qua"),
                               ben=request.form.get("loai") if request.form.get("loai") in ("ssh", "rdp") else None)
        du_lieu = b""
        if loi:
            return jsonify({"ok": False, "loi": loi, "dong": [], "so_da_ghi": 0})
        if ghi:
            _ghi_nhat_ky(n, "Phiên kết nối: nhập CSV %d máy" % so, "")
        dem = {k: sum(1 for x in ds if x["trang_thai"] == k) for k in ("hop_le", "trung", "loi")}
        nhac = "Hãy xóa file CSV có mật khẩu trên máy bạn sau khi nhập." if any(x["co_mat_khau"] for x in ds) else ""
        return jsonify({"ok": True, "dong": ds, "dem": dem, "so_da_ghi": so, "nhac": nhac})

    def _ma_hop_le(ma):
        return MAU_MA.fullmatch(ma or "") is not None

    # ---- mo phien: tra ve "arg" cho /term-phien/?arg=... (ve ngau nhien GAN VOI CHU; local / serial-* la tai nguyen cua Pi nen dung ma co dinh, cong quyen chan o /_auth)
    @app.route("/phien/api/<ma>/mo", methods=["POST"])
    def phien_api_mo(ma):
        n, chu = _nguoi()
        if not chu or not _ma_hop_le(ma):
            return _loi_json("Mã phiên không hợp lệ.", 400)
        if ma == "local":
            if not n["nc"].super_admin:
                return _loi_json("Terminal của Pi chỉ dành cho Super Admin.", 403)
            return jsonify({"ok": True, "arg": "local", "tmux": ten_tmux("local")})
        if ma.startswith("serial-"):
            if not re.fullmatch(r"serial-tty(USB|ACM)\d+", ma):
                return _loi_json("Mã cổng không hợp lệ.", 400)
            if not _co_serial(n):
                return _loi_json("Cổng serial cần quyền \"Gồm cổng console (serial)\".", 403)
            ok, giu = KS.chiem(_cong_cua(ma), chu, _ten_nguoi(n))
            if not ok:
                return _loi_json("Cổng đang được %s dùng." % giu, 423)
            return jsonify({"ok": True, "arg": ma, "tmux": ten_tmux(ma)})
        p = next((x for x in _doc(chu)["phien"] if x.get("ma") == ma), None)
        if p and p.get("loai") == "rdp":
            return _loi_json("Phiên Remote Desktop: mở từ trang Remote Desktop.", 400)
        if not p or p.get("loai") not in ("ssh", "telnet"):
            return _loi_json("Không có thiết bị này trong danh sách của bạn.", 404)
        try:
            ve, tmux = PV.tao_ve(chu, ma, p.get("ten", ""), p["loai"])
        except ValueError as e:
            return _loi_json(str(e), 429)
        _ghi_nhat_ky(n, "Phiên kết nối: mở %s" % p.get("ten", ma)[:60], "")
        return jsonify({"ok": True, "arg": ve, "tmux": tmux})

    @app.route("/phien/api/<ma>/mk", methods=["POST"])
    def phien_api_mk(ma):
        n, chu = _nguoi()
        if not chu or not _ma_hop_le(ma):
            return _loi_json("Mã phiên không hợp lệ.", 400)
        chan = _chan_serial(n, chu, ma)
        if chan:
            return chan
        mk = (request.get_json(silent=True) or {}).get("mat_khau")
        ok, msg = go_mat_khau(chu, ma, mk if mk else None)
        return jsonify({"ok": ok, "loi": "" if ok else msg})

    @app.route("/phien/api/<ma>/dan", methods=["POST"])
    def phien_api_dan(ma):
        from ui.commands import dan_thong_minh
        n, chu = _nguoi()
        if not chu or not _ma_hop_le(ma):
            return jsonify({"ok": False, "msg": "Mã phiên không hợp lệ."}), 400
        chan = _chan_serial(n, chu, ma)
        if chan:
            return chan
        nd = (request.get_json(silent=True) or {}).get("noi_dung", "")
        if not nd.strip():
            return jsonify({"ok": False, "msg": "Chưa có nội dung."})
        ok, msg = dan_thong_minh(ten_tmux(ma, chu), nd)
        return jsonify({"ok": ok, "msg": msg})

    @app.route("/phien/api/<ma>/baud", methods=["POST"])
    def phien_api_baud(ma):
        """Phien serial da luu co baud rieng: chay lai microcom cua cong do dung baud."""
        n, chu = _nguoi()
        if not chu or not _co_serial(n):
            return jsonify({"ok": False})
        p = next((x for x in _doc(chu)["phien"] if x.get("ma") == ma and x.get("loai") == "serial"), None)
        if not p:
            return jsonify({"ok": False})
        tmux, baud = "console-" + p["cong"], str(int(p.get("baud") or 9600))
        ok, giu = KS.chiem(p["cong"], chu, _ten_nguoi(n))        # nguoi khac dang giu cong -> KHONG duoc khoi dong lai microcom cua ho
        if not ok:
            return jsonify({"ok": False, "loi": "Cổng đang được %s dùng." % giu}), 423
        r = subprocess.run(["tmux", "show-options", "-v", "-t", _tx(tmux), "@baud"],
                           capture_output=True, text=True, timeout=5)
        dang = (r.stdout or "").strip() or "9600"
        if r.returncode == 0 and dang == baud:
            return jsonify({"ok": True})
        co = subprocess.run(["tmux", "has-session", "-t", _tx(tmux)], capture_output=True, timeout=5).returncode == 0
        if co and dang != baud:
            subprocess.run(["tmux", "respawn-pane", "-k", "-t", _tx(tmux), "/opt/console-pi/scripts/microcom-khoa.py", baud,
                            p["cong"]], capture_output=True, timeout=5)
        if co:
            subprocess.run(["tmux", "set-option", "-t", _tx(tmux), "@baud", baud], capture_output=True, timeout=5)
        return jsonify({"ok": True})

    @app.route("/phien/api/<ma>/ngat", methods=["POST"])
    def phien_api_ngat(ma):
        n, chu = _nguoi()
        if chu and _ma_hop_le(ma):
            ngat(chu, ma)
        return jsonify({"ok": True})

    @app.route("/phien/api/<ma>/log")
    def phien_api_log(ma):
        n, chu = _nguoi()
        if not chu or not _ma_hop_le(ma):
            return "Mã phiên không hợp lệ.", 400
        chan = _chan_serial(n, chu, ma)
        if chan:
            return chan[0].get_json()["loi"], chan[1]
        r = subprocess.run(["tmux", "capture-pane", "-p", "-J", "-S", "-", "-E", "-", "-t", _tx(ten_tmux(ma, chu))],
                           capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            return "Phiên chưa mở hoặc đã đóng.", 404
        ten = f"log-{ma}-{time.strftime('%Y%m%d-%H%M')}.txt"
        return Response(r.stdout, mimetype="text/plain; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{ten}"'})

    # ---- PHIEN DANG MO (muc 6.2): nguoi thuong chi thay/dong phien CUA MINH; Super Admin thay moi phien, xem chi-doc (ve xem 10 phut), dong khi can
    # ---- CONG CONSOLE: chu tu nha, Super Admin thu hoi (ngat ket noi cua chu + xoa man hinh)
    @app.route("/phien/api/serial/<dev>/nha", methods=["POST"])
    def phien_api_serial_nha(dev):
        n, chu = _nguoi()
        if not chu or not KS.MAU_CONG.fullmatch(dev):
            return _loi_json("Cổng không hợp lệ.", 400)
        ok, loi = KS.nha(dev, chu)
        if ok:
            _ghi_nhat_ky(n, "Cổng console: nhả cổng %s" % dev, "")
        return jsonify({"ok": ok, "loi": loi}), (200 if ok else 403)

    @app.route("/phien/api/serial/<dev>/thu-hoi", methods=["POST"])
    def phien_api_serial_thu_hoi(dev):
        n, chu = _nguoi()
        if not chu or not KS.MAU_CONG.fullmatch(dev):
            return _loi_json("Cổng không hợp lệ.", 400)
        if not n["nc"].super_admin:
            return _loi_json("Chỉ Super Admin được thu hồi cổng.", 403)
        giu = KS.nguoi_giu(dev)
        ok, loi = KS.thu_hoi(dev)
        if ok:
            _ghi_nhat_ky(n, "Cổng console: Super Admin thu hồi cổng %s" % dev, ("của " + giu["ten"][:60]) if giu else "")
        return jsonify({"ok": ok, "loi": loi}), (200 if ok else 404)

    @app.route("/phien/api/dang-mo")
    def phien_api_dang_mo():
        n, chu = _nguoi()
        if not chu:
            return _loi_json("Không xác định được tài khoản.", 403)
        la_sa = bool(n["nc"].super_admin)
        ds = PV.danh_sach(None if la_sa else chu)
        return jsonify({"ok": True, "la_super_admin": la_sa, "phien": [
            {"ve": p["ve"], "chu": _ten_chu(p["chu"]), "cua_toi": p["chu"] == chu, "ma": p["ma"], "thiet_bi": p.get("ten", ""), "loai": p.get("loai", ""),
             "tao_luc": int(p.get("tao_luc", 0)), "hoat_dong_luc": int(p.get("hoat_dong_luc", 0))} for p in sorted(ds, key=lambda x: x.get("tao_luc", 0))]})

    @app.route("/phien/api/dang-mo/<ve>/dong", methods=["POST"])
    def phien_api_dang_mo_dong(ve):
        n, chu = _nguoi()
        if not chu or not PV.MAU_VE.fullmatch(ve):
            return _loi_json("Mã phiên không hợp lệ.", 400)
        p = PV.tra_ve(ve)
        ok = PV.dong_ve(ve, None if n["nc"].super_admin else chu)
        if ok and p and p["chu"] != chu:
            _ghi_nhat_ky(n, "Phiên kết nối: Super Admin đóng phiên của %s" % _ten_chu(p["chu"]), (p.get("ten") or "")[:60])
        return jsonify({"ok": ok, "loi": "" if ok else "Không có phiên này."}), (200 if ok else 404)

    @app.route("/phien/api/dang-mo/<ve>/xem", methods=["POST"])
    def phien_api_dang_mo_xem(ve):
        n, chu = _nguoi()
        if not chu or not PV.MAU_VE.fullmatch(ve):
            return _loi_json("Mã phiên không hợp lệ.", 400)
        if not n["nc"].super_admin:
            return _loi_json("Chỉ Super Admin xem được phiên của người khác.", 403)
        ve_xem, dich = PV.tao_ve_xem(chu, ve)
        if not ve_xem:
            return _loi_json("Phiên không còn hoạt động.", 404)
        _ghi_nhat_ky(n, "Phiên kết nối: %s xem phiên của %s (chỉ đọc)" % (n["ten"], _ten_chu(dich["chu"])), (dich.get("ten") or "")[:60])
        return jsonify({"ok": True, "arg": ve_xem, "het_sau_giay": PV.HAN_XEM})

    return app
