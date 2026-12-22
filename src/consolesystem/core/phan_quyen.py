# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""BANG QUYEN 2.0.10 (giai doan 2: CHUA noi vao cong): route -> chuc nang -> muc, va MOT ham quyet_dinh duy nhat cho ca Flask (before_request) lan nginx /_auth.
Mac dinh TU CHOI: route chua khai = chi Super Admin (va test CI do khi url_map co route chua khai). Muc can:
  chuc nang 2 muc (Khong/Toan quyen): moi route cua chuc nang can 'toan' (ke ca GET);
  chuc nang 3 muc (Khong/Xem/Toan quyen): GET trang = 'xem'; moi thao tac ghi/xoa va GET nhay cam (tai ve, doc log, ban chup...) = 'toan'.
Toan quyen GOM XOA (anh duyet cau 1). Muc co dinh chi Super Admin: cap nhat, sao luu/khoi phuc, nguon dien, terminal may nay, quan ly nguoi dung, phien 'local'."""
import re

from consolesystem.core import nguoidung as ND
from consolesystem.core import rbac as RB

SUPER = "super"           # co dinh, khong giao duoc
DANG_NHAP = "dang-nhap"   # moi user da dang nhap, khong can quyen chuc nang
SERIAL = "thiet-bi-mang.serial"    # tuy_chon trong nhom vai tro (mac dinh TAT)
SERIAL_MAY_KHACH = "thiet-bi-mang.serial-may-khach"    # 2.0.15: cam day console vao MAY NGUOI DUNG, go lenh tren web (Web Serial). Mac dinh TAT; Super Admin luon co
QL_AGENT = "may-tram.quan-ly-agent"    # Quan ly agent may tram (cai/cap nhat/go Wazuh, RustDesk): tuy chon, mac dinh TAT ke ca nhom tao san; moi route /uem/quan-ly-agent/* can no
TIEN_TO_TUY_CHON = {"/uem/quan-ly-agent": QL_AGENT}     # tien to ma QUYEN GHI chi do tuy chon quyet dinh (khong do muc Xem/Toan cua chuc nang): lop giao dien Chi xem dung bang nay
REMOTE_FILE = "thiet-bi-mang.remote-file"    # 2.0.11: truyen file qua Remote Desktop (mac dinh TAT; Super Admin luon co). Kiem o features/network/rdp_tep.py

# tien to -> chuc nang | SUPER | DANG_NHAP. Tien to DAI NHAT thang (cung quy tac RB._khop: khop nguyen doan hoac dau '-').
TIEN_TO = {
    # co dinh Super Admin (muc 2.4 thiet ke)
    "/cap-nhat": SUPER, "/khoa-may": SUPER, "/commands/update": SUPER, "/settings/sao-luu": SUPER, "/settings/nap-sao-luu": SUPER, "/settings/khoi-phuc": SUPER,
    "/settings/rotate": SUPER, "/settings/regen-term-pass": SUPER, "/nguoi-dung": SUPER, "/quan-ly-nguoi-dung": SUPER, "/terminal": SUPER, "/api/send-keys": SUPER,
    "/power": SUPER, "/term-local": SUPER, "/term-ssh": SUPER, "/settings/giam-sat": SUPER, "/he-thong-dich-vu": SUPER,    # bat/tat Giam sat: chi Super Admin
    "/wazuh": "wazuh", "/wazuh-vao": "wazuh",    # /wazuh-vao = trang khung (menu); duong /wazuh/ do nginx xu ly (auth_request /_auth-wazuh)
    "/camera": "camera",                          # trang khung; hinh di qua nguon rieng cong 8447 (nginx auth_request /_auth-frigate)
    "/zabbix": "zabbix",                          # trang khung; giao dien di qua nguon rieng cong 8448 (nginx auth_request /_auth-zabbix)
    "/giam-sat": "giam-sat",                                                                   # chuyen sang cong Giam sat (nguoi duoc tick)
    # Hai duong DAN VAO SHELL ROOT / LO BI MAT cua Pi kieu "Toan quyen gom xoa" khong duoc phep mo qua chuc nang thuong (leo thang): 2.0.9 cung chan (PHA_HUY)
    "/commands/send": SUPER,                    # gui thu vien lenh vao terminal MAY NAY (tmux consolepi-local = shell root cua Pi)
    "/settings/api/xem-mat-khau-terminal": SUPER,     # hien mat khau terminal cua Pi
    # moi user da dang nhap (muc 2.2)
    "/": DANG_NHAP, "/api/status": DANG_NHAP, "/api/suckhoe": DANG_NHAP, "/giaodien": DANG_NHAP, "/ngon-ngu": DANG_NHAP, "/docs": DANG_NHAP, "/giaitri": DANG_NHAP,
    "/gopy": DANG_NHAP, "/tai-khoan": DANG_NHAP, "/cai-ca": DANG_NHAP,
    # Thiet bi mang
    "/phien": "thiet-bi-mang", "/ssh": "thiet-bi-mang", "/remote-desktop": "thiet-bi-mang", "/commands": "thiet-bi-mang", "/console": "thiet-bi-mang",
    "/term-phien": "thiet-bi-mang", "/term-console": "thiet-bi-mang", "/serial-may-khach": "thiet-bi-mang",
    "/truy-cap-ngoai": SUPER,                            # ten mien + chung chi Let's Encrypt + mo cong 80: chi Super Admin (ca xem lan bam)
    "/serial-may-khach/nhat-ky": SUPER,                  # nhat ky co the chua bi mat thiet bi: chi Super Admin xem
    # Quan ly may tram
    "/uem": "may-tram", "/uem/trien-khai": "ag-winget", "/uem/trien-khai/kho": "ag-kho", "/uem/trien-khai/kich-ban": "ag-kichban", "/uem/trien-khai/dot": "ag-dot",
    "/uem/trien-khai/tt": "ag-dot", "/uem/trien-khai/lich-su": "ag-lichsu", "/rustdesk": "ho-tro-tu-xa", "/uem-vnc-ws": "ho-tro-tu-xa", "/uem/profiles": "cau-hinh-profile",
    "/uem/quan-tri": "uem-quan-tri", "/uem/quan-ly-agent": "may-tram", "/uem/cap-nhat-windows": "ag-capnhatwin",
    # Cong cu he thong
    "/nettools": "cong-cu-mang", "/deployos": "cai-windows", "/api/tiendo/data": "cai-windows",
    "/deployos/trienkhai": "cai-phan-mem-lan", "/deployos/kho": "cai-phan-mem-lan", "/deployos/ungdung": "cai-phan-mem-lan", "/deployos/font": "cai-phan-mem-lan",
    "/deployos/drivers": "cai-phan-mem-lan", "/kho-trung-tam": "cai-phan-mem-lan", "/tk": "cai-phan-mem-lan",
    "/storage": "kho-luu-tru", "/tai-nguyen": "kho-luu-tru",
    # Ket noi vao Console
    "/wifi": "ket-noi-console", "/wifi-": "ket-noi-console", "/connect-wifi": "ket-noi-console", "/release-ap": "ket-noi-console", "/force-ap": "ket-noi-console",
    "/bluetooth": "ket-noi-console", "/bt-": "ket-noi-console", "/direct": "ket-noi-console", "/rename": "ket-noi-console", "/remote": "ket-noi-console",
    "/logs": "nhat-ky", "/settings": "cai-dat-chung",
}
# Route trong trang may tram thuoc chuc nang khac (muc 2.3: neu khong, user khong co 'Ho tro tu xa' van dieu khien tu xa qua trang may - "duong thu hai")
QUY_TAC_REGEX = (
    (re.compile(r"^/uem/may/[^/]+/(tu-xa|rustdesk)(/|$)"), "ho-tro-tu-xa"),
    (re.compile(r"^/uem/may/[^/]+/agent/(ma|chungchi|cai|go)(/|$)"), "uem-quan-tri"),                  # rà soát bảo mật T-1: cap chung chi/ma cai agent = quyen quan tri UEM
)
# 2.0.9 coi 'GET' la xem; cac GET sau CO tac dung/nhay cam nen can 'toan' o chuc nang 3 muc. Gom danh sach 2.0.9 (RB.GET_QUAN_TRI, RB.GET_GHI) + cac GET da kiem 2.0.10 (GET_NHAY_CAM_MOI).
GET_NHAY_CAM_MOI = (
    "/uem/may/<mid>/cli/lon",            # trang dong lenh toan man hinh tren may tram
    "/uem/may/<mid>/duyet-file",         # GET liet ke thu muc TREN MAY TRAM (chay lenh tu xa, lo ten tep): duyet file = Toan quyen
)
_GET_NC_RE = [RB._mau_ra_regex(m) for m in tuple(RB.GET_QUAN_TRI) + tuple(RB.GET_GHI) + GET_NHAY_CAM_MOI]
# Thao tac GHI (khong GET) len ha tang cua chinh Pi: co dinh Super Admin theo DUONG DAN CHINH XAC (muc 2.4 thiet ke, khop 2.0.9 PHA_HUY) - rà soát bảo mật C-2.
SUPER_GHI = frozenset((
    "/remote/bat", "/remote/tat", "/remote/ts/bat", "/remote/ts/tat", "/remote/cai", "/remote/token", "/remote/ts/cai", "/remote/ts/authkey", "/remote/ts/quen", "/remote/xoa-token",
    "/rustdesk/api/cai", "/rustdesk/api/cai-dat", "/rustdesk/api/hanh-dong", "/remote-desktop/cai",
    "/deployos/pxe/bat", "/deployos/pxe/tat", "/deployos/pxe/cong", "/nettools/tftp/bat", "/nettools/tftp/tat", "/direct/bat", "/direct/tat",
    "/force-ap", "/release-ap", "/rename", "/wifi/api/xem-mat-khau-ap", "/settings/kiosk/bat", "/settings/kiosk/tat",
))
_DAI = sorted(TIEN_TO, key=len, reverse=True)
_RE_PHIEN_API = re.compile(r"^/phien/api/([^/]+)/")


class NguCanh:
    """Quyen da tinh cua mot nguoi: super_admin, quyen {chuc_nang: muc}, tuy_chon {ten: bool}. Tinh 1 lan/request (flask.g) o noi goi."""
    __slots__ = ("super_admin", "quyen", "tuy_chon")

    def __init__(self, super_admin=False, quyen=None, tuy_chon=None):
        self.super_admin, self.quyen, self.tuy_chon = bool(super_admin), dict(quyen or {}), dict(tuy_chon or {})


def ngu_canh_tu_doc(d, uid, them_super=False):
    """NguCanh tu ban sao kho `d` (da doc 1 lan / request). them_super: nang len Super Admin (root/sudo that cua he dieu hanh). None neu khong co/bi chan."""
    u = d["nguoi_dung"].get(uid)
    if not u or u["trang_thai"] != "hoat_dong":
        return None
    if u["super_admin"] or them_super:
        return NguCanh(True)
    q, _ = ND.quyen_hieu_luc(uid, d)
    return NguCanh(False, q, ND.tuy_chon_hieu_luc(uid, d))


def ngu_canh_tu_uid(uid):
    """NguCanh cua user dang hoat dong; None neu khong co/bi chan (goi quyet_dinh voi None = chi route cong khai)."""
    d = ND.doc()
    u = d["nguoi_dung"].get(uid)
    if not u or u["trang_thai"] != "hoat_dong":
        return None                                                  # khong ton tai / bi chan = nhu chua dang nhap
    q, _ = ND.quyen_hieu_luc(uid, d)
    return NguCanh(u["super_admin"], q, ND.tuy_chon_hieu_luc(uid, d))


def co_quyen(nc, chuc_nang, muc="xem"):
    """nc (NguCanh) co it nhat `muc` o chuc nang khong. nc=None -> True (khong xac dinh duoc: chi dung de AN giao dien, backend van chan)."""
    if nc is None or nc.super_admin:
        return True
    cap = {"khong": 0, "xem": 1, "toan": 2}
    return cap.get(nc.quyen.get(chuc_nang, "khong"), 0) >= cap.get(muc, 1)


# Buoc kich ban -> tab (chuc nang) ma nguoi luu phai co Toan quyen. Loai khac chi can quyen tab Kich ban.
BUOC_THUOC_TAB = {"winget": "ag-winget", "phanmem": "ag-kho", "ungdung": "ag-kho"}


def buoc_khong_du_quyen(nc, buoc):
    """Danh sach buoc (da chuan hoa) ma nguoi nay KHONG duoc dua vao kich ban (thieu Toan quyen o tab cua buoc)."""
    return [b for b in buoc if b.get("loai") in BUOC_THUOC_TAB and not co_quyen(nc, BUOC_THUOC_TAB[b["loai"]], "toan")]


def chuc_nang_cua(path):
    """Id chuc nang | SUPER | DANG_NHAP | None (chua khai). Khong xet tham so."""
    for r, cn in QUY_TAC_REGEX:
        if r.match(path):
            return cn
    for t in _DAI:
        if RB._khop(path, t):
            return TIEN_TO[t]
    return None


def _loai_phien(ma):
    return "local" if ma == "local" else "serial" if ma.startswith("serial-") else "thuong"


def phan_loai(method, path, tham_so=None):
    """-> (kieu, chuc_nang, can, tuy_chon_can): kieu in 'cong-khai'|'super'|'dang-nhap'|'chuc-nang'|'chua-khai'.
    can = 'xem'|'toan'. `tham_so(ten)` doc tham so (form/args) CHI khi can (route phu thuoc tham so)."""
    method = method.upper()
    if RB.la_cong_khai(path):
        return "cong-khai", None, None, None
    cn = chuc_nang_cua(path)
    if cn is None:
        return "chua-khai", None, None, None
    if cn == SUPER or (method not in ("GET", "HEAD", "OPTIONS") and path.rstrip("/") in SUPER_GHI):
        return "super", None, None, None
    if cn == DANG_NHAP:
        return "dang-nhap", None, None, None
    tc = None
    m = _RE_PHIEN_API.match(path)
    if m and cn == "thiet-bi-mang":                                  # /phien/api/<ma>/*: 'local' = shell root cua Pi; 'serial-*' = cong serial
        loai = _loai_phien(m.group(1))
        if loai == "local":
            return "super", None, None, None
        if loai == "serial":
            tc = SERIAL
    elif path == "/term-console" or path.startswith("/term-console/"):
        tc = SERIAL
    elif path == "/serial-may-khach" or path.startswith("/serial-may-khach/"):
        tc = SERIAL_MAY_KHACH
    elif cn == "ag-winget" and path == "/uem/trien-khai/chay" and method != "GET":        # tab theo hanh_dong
        hd = (tham_so("hanh_dong") if tham_so else "") or ""
        cn = {"cai": "ag-winget", "go": "ag-winget", "nang": "ag-winget", "kho": "ag-kho", "ungdung": "ag-kho"}.get(hd)
        if cn is None:
            return "super", None, None, None                         # hanh_dong la -> tu choi (chi Super Admin), khong doan
    elif path == "/uem/quan-ly-agent" or path.startswith("/uem/quan-ly-agent/"):
        tc = QL_AGENT                                                # CHI tuy chon nay (khong can Toan quyen 'may-tram' => nguoi chi co quyen nay khong chay duoc lenh tu do cua /uem/may/...)
    elif cn == "ag-winget" and path == "/uem/trien-khai/goi":
        cn = "ag-kho" if (tham_so and (tham_so("kho") or tham_so("ud"))) else "ag-winget"
    so_muc = ND.CHUC_NANG[cn]
    nhay = method in ("GET", "HEAD", "OPTIONS") and any(r.match(path) for r in _GET_NC_RE)
    can = "xem" if (method in ("GET", "HEAD", "OPTIONS") and so_muc == 3 and not nhay) else "toan"
    if tc == QL_AGENT:
        can = "xem"
    return "chuc-nang", cn, can, tc


def quyet_dinh(nc, method, path, tham_so=None):
    """(ok, ly_do). Loi khi tinh -> goi o ngoai phai TU CHOI (fail-closed). `nc` None = chua dang nhap: chi route cong khai."""
    kieu, cn, can, tc = phan_loai(method, path, tham_so)
    if kieu == "cong-khai":
        return True, "cong-khai"
    if nc is None:
        return False, "chua-dang-nhap"
    if kieu == "dang-nhap":
        return True, ""
    if nc.super_admin:
        return True, ""
    if kieu in ("super", "chua-khai"):
        return False, "can-super-admin" if kieu == "super" else "route-chua-khai"
    muc = nc.quyen.get(cn, "khong")
    if ND.THU_TU.get(muc, 0) < ND.THU_TU[can]:
        return False, "thieu-quyen:%s" % cn
    if tc and not nc.tuy_chon.get(tc):
        return False, "thieu-tuy-chon:%s" % tc
    return True, ""


def quyet_dinh_uri(nc, uri):
    """Cong nginx /_auth (ttyd/VNC): chi co URI. Chuan hoa nhu nginx (RB.chuan_uri); co dau hieu lach duong dan -> Super Admin. term-phien co ?arg=<ma>."""
    from urllib.parse import parse_qs
    duong, query, lat = RB.chuan_uri(uri)
    if nc is None:
        return False, "chua-dang-nhap"
    if lat:
        return (True, "") if nc.super_admin else (False, "duong-dan-la")
    if RB._khop(duong, "/term-phien"):
        if ";" in query and not nc.super_admin:      # lws (ttyd) tach query ca o ';' con parse_qs thi khong: giau `arg=local` (va soat C-2)
            return False, "query-la"
        args = parse_qs(query, keep_blank_values=True).get("arg", [])
        # ttyd gom MOI `arg` theo thu tu va phien-mo.sh chi dung $1: phai quyet dinh tren TAP arg, khong tren arg cuoi (rà soát bảo mật C-1). Bat ky arg la `local` -> Super Admin;
        # nhieu hon 1 arg (lap, lan loai, rong) -> chi Super Admin (nguoi that khong bao gio gui).
        loai = "thuong"
        for a in args:
            lp = _loai_phien(a)
            if lp == "local":
                loai = "local"
                break
            if lp == "serial":
                loai = "serial"
        if loai == "local":
            return (True, "") if nc.super_admin else (False, "can-super-admin")
        if len(args) > 1 and not nc.super_admin:
            return False, "nhieu-arg"
        ok, ly = quyet_dinh(nc, "GET", duong)
        if ok and loai == "serial" and not nc.super_admin and not nc.tuy_chon.get(SERIAL):
            return False, "thieu-tuy-chon:" + SERIAL
        return ok, ly
    if RB._khop(duong, "/uem-vnc-ws"):
        # 2.0.11 (thu that): cong WS dung chung VNC cua UEM ('ho-tro-tu-xa') va Remote Desktop. Ma RDP dang ky kem chuc nang 'thiet-bi-mang'
        # -> kiem DUNG chuc nang do (khong noi quyen ho-tro-tu-xa cho nhom remote, khong bat nguoi dung RDP phai co quyen UEM).
        from consolesystem.core import ws_cau as _ws
        cn = _ws.chuc_nang_cua(duong.rstrip("/").rsplit("/", 1)[-1])
        if cn:
            if nc.super_admin:
                return True, ""
            return (True, "") if ND.THU_TU.get(nc.quyen.get(cn, "khong"), 0) >= ND.THU_TU["toan"] else (False, "thieu-quyen:%s" % cn)
    return quyet_dinh(nc, "GET", duong)


# ------------------------------------------------------------------------------------------------ man hinh cuc bo, chan/ghi nhan, nhat ky tu choi
def ngu_canh_cuc_bo(d=None):
    """Quyen cua nguoi dung ao 'man hinh cuc bo' (kiosk tren Pi, khong dang nhap): hop cac nhom vai tro trong kho `cuc_bo` (mac dinh 'Van hanh (2.0.9)'). Khong bao gio Super Admin.
    Kho mat/hong/trong -> quyen mau 'Van hanh (2.0.9)' (de man hinh Pi khong bao gio bi khoa ngoai)."""
    try:
        d = d or ND.doc()
        rids = (d.get("cuc_bo") or {}).get("nhom_vai_tro") or []
        if rids and any(r in d["nhom_vai_tro"] for r in rids):
            q, _ = ND.quyen_tu_nhom(rids, d)
            return NguCanh(False, q, ND.tuy_chon_tu_nhom(rids, d))
    except Exception as e:                                    # noqa: BLE001 - kho loi: dung quyen mau, khong lam hong man hinh Pi
        print("[phan-quyen] man hinh cuc bo dung quyen mau: %s" % type(e).__name__, flush=True)
    return NguCanh(False, ND.quyen_mau("vanhanh"))


def dang_chan():
    """Co dang CHAN that khong. CONSOLE_RBAC_GHI_NHAN=1 (systemd override) = chi ghi nhat ky 'se tu choi', KHONG chan PHAN QUYEN (khong bo qua dang nhap/MFA)."""
    import os
    return os.environ.get("CONSOLE_RBAC_GHI_NHAN", "") not in ("1", "true", "yes")


_GHI_NHAN = {"gan_nhat": {}, "sap_tu_choi": []}


def ghi_tu_choi(nguoi, method, path, ly, gio=None):
    """Ghi nhat ky MOT lan / 10 phut cho moi (nguoi, duong dan goc, ly do); nho 50 su kien gan nhat (trang quan ly xem). Khong bao gio nem loi."""
    import time
    try:
        path = "".join(c if c.isprintable() else "?" for c in str(path))      # rà soát bảo mật L-6: khong cho ky tu dieu khien/xuong dong vao nhat ky
        gio = time.time() if gio is None else gio
        khoa = (nguoi or "-", path.split("?")[0][:80], ly)
        if gio - _GHI_NHAN["gan_nhat"].get(khoa, 0) < 600:
            return
        _GHI_NHAN["gan_nhat"][khoa] = gio
        if len(_GHI_NHAN["gan_nhat"]) > 2000:
            _GHI_NHAN["gan_nhat"].clear()
        _GHI_NHAN["sap_tu_choi"].append({"luc": gio, "nguoi": nguoi or "(màn hình cục bộ)", "method": method, "path": path[:120], "ly_do": ly})
        del _GHI_NHAN["sap_tu_choi"][:-50]
        from consolesystem.core.errlog import ghi_thao_tac
        ghi_thao_tac(("Phân quyền: từ chối %s %s" if dang_chan() else "Phân quyền (ghi nhận, chưa chặn): sẽ từ chối %s %s") % (method, path[:80]), "lý do: %s" % ly[:60])
    except Exception as e:                                    # noqa: BLE001
        print("[phan-quyen] khong ghi duoc nhat ky: %s" % type(e).__name__, flush=True)


def su_kien_gan_day():
    return list(_GHI_NHAN["sap_tu_choi"])
