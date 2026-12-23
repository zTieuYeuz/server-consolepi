# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""QUAN LY AGENT may tram (giai doan 1: Wazuh + RustDesk tren Windows). Dung lai: kenh viec cua agent Console (uem_agent), dot trien khai
(uem_trienkhai: cho may bat, thu lai, han, huy), wazuh.tao_token_agent, integrations/rustdesk_may_chu. KHONG sua agent C#.
Quy tac cung (kiem O MAY CHU, khong chi an nut): cai/go chi qua dot hanh_dong 'agent' (route /uem/agent/* co quyen rieng); cap nhat 2 buoc
(may thu -> con lai) tinh tu dot da luu dia; agent co san (khong do Console cai) bi tu choi cai de/cap nhat/go, kiem lai ca tren may."""
import hashlib
import os
import re
import secrets
import tempfile
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from consolesystem.core import duongdan as _DD
from consolesystem.core.nhatky import bo_qua as _bo_qua
from consolesystem.features.uem import uem_agent_dm as DM
from consolesystem.features.uem import uem_agent_ps as PS
from ui import tk_dulieu as DL
from ui import uem_agent as UA

QL = DL.KhoLon("uem_agent_ql", {})       # {"quan": {may: {ma: {ban, luc}}}, "tt": {may: {ten, luc, ag}}, "kq": {may: {ma: {tt, tb, luc, viec}}}, "cd": {id: {...}}, "cho": {may: {ma: ten da xin khoa ghi danh, chua biet ket qua}}}
TEN_VIEC = {"cai": "Cài", "nang": "Cập nhật", "go": "Gỡ"}
DANG_LAM = ("cho", "dang_chay", "thu_lai", "cho_online")
_KHOA = threading.RLock()
_KHOA_TAI = threading.Lock()
_EX = ThreadPoolExecutor(max_workers=2, thread_name_prefix="uem-agent-tham-do")
_DANG_DO = set()
TOI_DA_BO_CAI = 400 * 1024 * 1024
HAN_SO_LIEU = 180          # giay cho so lieu chay ve sau khi cai/nang Zabbix (tam, do tren Docker roi chot)
KHONG_SO_LIEU = "Đã cài nhưng máy chưa gửi được số liệu về Console (cổng 10051)."
_MOC = {}                  # may_id -> lastclock lon nhat TRUOC khi cai/nang Zabbix (khong luu dia: chi dung trong 1 lan lam)
_NGU = time.sleep          # test thay the
_RE_KHOA_LO = re.compile(r"(--password\s+')[^']*'|(WAZUH_ENROLLMENT_TOKEN=\\?\"?)[A-Za-z0-9_.=\-]{16,}")


# ----------------------------------------------------------------------------------------------- tien ich
def _doc():
    d = QL.doc()
    for k in ("quan", "tt", "kq", "cd", "cho"):
        d.setdefault(k, {})
    return d


def _sua(f):
    def g(d):
        for k in ("quan", "tt", "kq", "cd", "cho"):
            d.setdefault(k, {})
        f(d)
    with _KHOA:
        QL.sua(g)


def sach(tb, *bi_mat):
    """Xoa khoa/token/mat khau khoi chuoi truoc khi luu nhat ky / lich su dot / tra ve trinh duyet."""
    tb = _RE_KHOA_LO.sub(lambda m: (m.group(1) or m.group(2)) + "***", str(tb or ""))
    for b in bi_mat:
        if b and len(str(b)) >= 6:
            tb = tb.replace(str(b), "***")
    return tb


def _ghi_nhat_ky(nguoi, viec, chi_tiet):
    try:
        from consolesystem.core.errlog import ghi_thao_tac
        ghi_thao_tac("Quản lý agent: " + viec, sach(chi_tiet)[:300], nguoi=nguoi or "-")
    except Exception as e:                      # noqa: BLE001 - nhat ky loi khong duoc lam hong viec chinh
        _bo_qua(e)


def tren_pi():
    from consolesystem.core import phancung
    return bool(phancung.la_raspberry_pi())


def loi_khong_cai_duoc(ma, viec):
    """Ly do chan theo MAY CHU (khong phu thuoc may tram), '' = duoc."""
    a = DM.lay(ma)
    if not a:
        return "Agent không có trong danh mục."
    if viec == "cai" and a["khong_tren_pi"] and tren_pi():
        return a["khong_tren_pi"]
    if ma == "wazuh" and viec == "cai":
        from consolesystem.core import wazuh as WZ
        if not WZ.dang_bat():
            return "Wazuh trên Console chưa bật. Hãy bật ở Hệ thống dịch vụ trước."
    if ma == "zabbix" and viec in ("cai", "nang"):
        from consolesystem.core import zabbix as ZB
        if not ZB.dang_bat():
            return "Zabbix trên Console chưa bật. Hãy bật ở Hệ thống dịch vụ trước."
    if ma == "rustdesk" and viec in ("cai", "nang"):
        from consolesystem.integrations import rustdesk_may_chu as RD
        try:
            RD._may_chu()
        except RuntimeError as e:
            return str(e)
    return ""


def hop_le(goi_id):
    p = str(goi_id or "").split("|")
    if len(p) != 2:
        return False
    return (p[0] in DM.DANH_MUC and p[1] in TEN_VIEC) or goi_id == "console|go-het"


# ----------------------------------------------------------------------------------------------- kho bo cai noi bo
def _tai_that(url, dich):
    """Tai MOT lan tu trang chinh thuc (chi https), toi da TOI_DA_BO_CAI. Tra ve khi xong; loi bay ra cho noi goi."""
    if not url.startswith("https://"):
        raise RuntimeError("Đường tải không phải https.")
    r = urllib.request.Request(url, headers={"User-Agent": "console-system"})
    tong = 0
    with urllib.request.urlopen(r, timeout=60) as f, open(dich, "wb") as o:           # nosec B310 - chi https (kiem o tren), URL lay tu danh muc di kem ma
        for b in iter(lambda: f.read(1 << 20), b""):
            tong += len(b)
            if tong > TOI_DA_BO_CAI:
                raise RuntimeError("Bộ cài lớn bất thường.")
            o.write(b)


_tai = _tai_that                                    # test thay the


def sha256_tep(duong):
    h = hashlib.sha256()
    with open(duong, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def duong_bo_cai(ma):
    a = DM.lay(ma)
    return os.path.join(_DD.THU_MUC_DU_LIEU, "agent-bo-cai", "%s-%s.%s" % (ma, a["ban"], a["loai"]))


def bao_dam_bo_cai(ma):
    """(duong, loi). Co san trong kho + dung SHA-256 thi dung luon; khong thi tai 1 lan, kiem SHA-256 ghim, sai thi xoa va bao loi."""
    a = DM.lay(ma)
    duong = duong_bo_cai(ma)
    with _KHOA_TAI:
        try:
            if os.path.isfile(duong) and sha256_tep(duong) == a["sha256"]:
                return duong, ""
            os.makedirs(os.path.dirname(duong), mode=0o700, exist_ok=True)
            fd, tam = tempfile.mkstemp(dir=os.path.dirname(duong), suffix=".tmp")
            os.close(fd)
            try:
                _tai(a["url"], tam)
                if sha256_tep(tam) != a["sha256"]:
                    return None, "Bộ cài %s tải về không khớp SHA-256 đã ghim, Console không dùng." % a["ten"]
                os.chmod(tam, 0o600)
                os.replace(tam, duong)
                return duong, ""
            finally:
                if os.path.exists(tam):
                    os.unlink(tam)
        except (OSError, RuntimeError, ValueError) as e:
            return None, "Không tải được bộ cài %s (%s)." % (a["ten"], type(e).__name__)


# ----------------------------------------------------------------------------------------------- tinh trang
def _da_quan_may_chu(may_id, ma):
    if ma in (_doc()["quan"].get(may_id) or {}):
        return True
    if ma == "rustdesk":                                    # cai bang chuc nang cu cua Console (cai_va_ghi) = dang quan
        from consolesystem.integrations import rustdesk_may_chu as RD
        e = RD.doc_cfg()["may"].get(may_id)
        return bool(e) and not e.get("tay")                 # ID gan tay khong chung minh Console da cai
    return False


def da_quan(may_id, ma, ag=None):
    return bool((ag or {}).get("da_quan")) or _da_quan_may_chu(may_id, ma)


def ghi_tham_do(may_id, out):
    ten, ag = PS.doc_tham_do(out)
    if not ag:
        return None, {}
    _sua(lambda d: d["tt"].__setitem__(may_id, {"ten": ten, "luc": time.time(), "ag": ag}))
    return ten, ag


def tham_do(may_id):
    """Hoi TINH TRANG THAT tren may (qua agent). Tra (ten may, {ma: {...}}) hoac (None, {}) neu loi."""
    out, err = UA.chay_ps(may_id, PS.ps_tham_do(), timeout=120)
    return ghi_tham_do(may_id, out) if not err else (None, {})


def lam_moi(may_ids):
    """Thăm dò nền các máy đang bật (không chặn trang). Trả số máy đã đưa vào hàng."""
    n = 0
    for mid in may_ids:
        m = DL.tim(DL.MAY.doc(), mid)
        with _KHOA:
            if not m or not UA.con_song(m) or mid in _DANG_DO:
                continue
            _DANG_DO.add(mid)
        n += 1

        def f(mid=mid):
            try:
                tham_do(mid)
            except Exception as e:                   # noqa: BLE001
                _bo_qua(e)
            finally:
                with _KHOA:
                    _DANG_DO.discard(mid)
        _EX.submit(f)
    return n


def dang_lam(may_id, ma):
    from ui import uem_trienkhai as UT
    for d in UT.DOT_TK.doc().values():
        if d["hanh_dong"] == "agent" and (d["goi_id"].startswith(ma + "|") or d["goi_id"] == "console|go-het"):
            x = d["may"].get(may_id)
            if x and x["tt"] in DANG_LAM:
                return TEN_VIEC.get(d["goi_id"].split("|")[1], "Gỡ")
    return ""


def tinh_o(m, ma):
    """Mot o cua bang Agent -> {nhan, mau, tt, ban, chon_duoc, ghi}. mau: xanh|vang|do|''; tt: ma noi bo de test/giao dien."""
    d = _doc()
    a = DM.lay(ma)
    if not UA.co_agent(m):
        return {"nhan": "Chưa có agent Console", "mau": "vang", "tt": "khong_agent", "ban": "", "chon_duoc": False, "ghi": "", "lan_cuoi": ""}
    lam = dang_lam(m["id"], ma)
    if lam:
        return {"nhan": "Đang làm", "mau": "vang", "tt": "dang_lam", "ban": "", "chon_duoc": False, "ghi": lam}
    t = d["tt"].get(m["id"]) or {}
    c = (t.get("ag") or {}).get(ma)
    kq = (d["kq"].get(m["id"]) or {}).get(ma)
    song = UA.con_song(m)
    if kq and not kq.get("ok") and kq["luc"] >= t.get("luc", 0):
        return {"nhan": "Lỗi: " + kq["tb"][:160], "mau": "do", "tt": "loi", "ban": (c or {}).get("ban", ""), "chon_duoc": song, "ghi": ""}
    if not c:
        return {"nhan": "Chưa kiểm tra" if song else "Mất liên lạc", "mau": "", "tt": "chua_biet", "ban": "", "chon_duoc": song, "ghi": ""}
    quan = da_quan(m["id"], ma, c)
    ban = c["ban"]
    if c["tt"] == "chua":
        nhan, mau, tt = "Chưa cài", "", "chua_cai"
    elif not quan:
        nhan, mau, tt = "Có sẵn, chưa quản", "vang", "co_san"
    elif DM.cu_hon(ban, a["ban"]):
        nhan, mau, tt = "Có bản mới", "vang", "ban_moi"
    elif c["tt"] == "chay":
        nhan, mau, tt = "Đang chạy", "xanh", "chay"
    else:
        nhan, mau, tt = "Đã dừng", "vang", "dung"
    ghi = "Nút Tiếp nhận sẽ có ở bản sau." if tt == "co_san" else ""
    lan_cuoi = "" if song else (DL.dinh_dang_gio(t.get("luc")) or "—")
    return {"nhan": nhan, "mau": mau if song else "", "tt": tt, "ban": ban if tt != "chua_cai" else "", "chon_duoc": song, "ghi": ghi, "lan_cuoi": lan_cuoi}


# ----------------------------------------------------------------------------------------------- thuc hien tren 1 may
def _xin_khoa_wazuh(m, ten):
    """(token, loi). Token Wazuh dung 1 lan, han 1 gio: xin NGAY truoc khi cai."""
    from consolesystem.core import wazuh as WZ
    from ui import tk_dongco as DC
    ip_pi = DC.ip_pi_toi(m["ip"])
    if not ip_pi:
        return None, "Không xác định được địa chỉ Console mà máy sẽ ghi danh về."
    mk = WZ.bao_dam_bi_mat()["WAZUH_MANAGER_API_PASSWORD"]
    # manager tu choi ghi danh trung ten (thu that 22/12/2026): cai xong ma agent khong bao ve duoc
    if WZ.trang_thai_agent(ten, mk):
        d = _doc()
        if ten not in (((d["quan"].get(m["id"]) or {}).get("wazuh") or {}).get("ten_agent"), (d["cho"].get(m["id"]) or {}).get("wazuh")):
            return None, "Manager Wazuh đã có agent tên %s không do Console ghi danh. Hãy xóa bản ghi cũ đó trong Wazuh rồi cài lại." % ten
        ok, tb = WZ.xoa_agent_theo_ten(ten, mk, ip=m["ip"])
        if not ok:
            return None, tb
    return WZ.tao_token_agent(ip_pi, mk, han="1h")


def _ip_console(m):
    from ui import tk_dongco as DC
    return DC.ip_pi_toi(m["ip"])


def _xin_khoa_zabbix(m, _ten):
    """(PSK, loi). Do moc so lieu TRUOC roi moi tao/xoay khoa (host co san: giu lich su). Console khong luu PSK o dau ngoai Zabbix."""
    from consolesystem.core import zabbix_quyen as ZQ
    try:
        _MOC[m["id"]] = ZQ.moc_so_lieu(m["id"])
        return ZQ.xoay_khoa_may(m["id"], m.get("bi_danh") or m.get("ten") or m["id"]), ""
    except ZQ.LoiZabbix as e:
        return None, "Không tạo được khóa máy ở Zabbix: %s" % str(e)[:160]


def _thu_khoa_zabbix(may_id):
    """(ok, canh bao). Zabbix tat / go han: coi la xong + nhac. Zabbix bat ma thu khoa loi: (False, ...) de bam Go lan nua lam tiep. Khong thay host = da thu xong."""
    from consolesystem.core import zabbix as ZB
    from consolesystem.core import zabbix_quyen as ZQ
    if not ZB.dang_bat():
        return True, "Zabbix trên Console đang tắt nên chưa thu hồi khóa của máy này: nếu bật lại Zabbix, hãy tắt máy chủ cs-%s ở Zabbix." % may_id
    try:
        ZQ.thu_khoa_may(may_id)
    except ZQ.LoiZabbix as e:
        return False, "không thu hồi được khóa của máy ở Zabbix (%s)." % str(e)[:160]
    return True, ""


def _cho_so_lieu(may_id, truoc):
    """(da_tang, loi_zabbix). True khi lastclock lon nhat cua may o Zabbix TANG so voi `truoc` trong HAN_SO_LIEU giay (Zabbix loi tam thoi: thu tiep toi het han)."""
    from consolesystem.core import zabbix_quyen as ZQ
    het = time.monotonic() + HAN_SO_LIEU
    loi = ""
    while True:
        try:
            if ZQ.moc_so_lieu(may_id) > truoc:
                return True, ""
            loi = ""
        except ZQ.LoiZabbix as e:
            loi = str(e)[:120]
        if time.monotonic() >= het:
            return False, loi
        _NGU(5)


def _sau_khi_cai_zabbix(may_id, tt, tb):
    """Cai/nang xong chua phai DAT: phai thay so lieu chay ve (ket qua may thu mo nut cho cac may con lai)."""
    truoc = _MOC.pop(may_id, None)
    if truoc is None:
        return "loi", "Không có mốc số liệu trước khi làm để đối chiếu, nên chưa chứng minh được máy gửi số liệu."
    ok, loi = _cho_so_lieu(may_id, truoc)
    if ok:
        return tt, tb
    return "loi", KHONG_SO_LIEU + ((" (Console cũng không hỏi được Zabbix: %s)" % loi) if loi else "")


XIN_KHOA = {"wazuh": _xin_khoa_wazuh, "zabbix": _xin_khoa_zabbix}               # agent can khoa rieng tung may: them 1 ham o day


def _chay(may_id, script, timeout=1800):
    out, err = UA.chay_ps(may_id, script, timeout=timeout)
    return out, err


def _ket_qua_ps(out, err, bi_mat=()):
    ma, ct = PS.doc_kq(out, err)
    return ma, sach(ct, *bi_mat)


def khong_thu_lai(tb):
    """Loi KHONG co ich khi thu lai (agent co san, bo cai sai SHA / chu ky): dot khong xep hang thu lai."""
    return any(x in tb for x in ("không do Console cài", "SHA-256", "Chữ ký bộ cài", "không dùng", "không an toàn", "chủ sở hữu lạ"))


def _ghi_kq(may_id, ma, ok, tb, viec):
    _sua(lambda d: d["kq"].setdefault(may_id, {}).__setitem__(ma, {"ok": ok, "tb": tb[:300], "luc": time.time(), "viec": viec}))


def _doi_chieu(ma, kq, ct, viec, ten_may, ban_moi=""):
    """Ma KQ cua may -> (tt cua dot, thong diep)."""
    a = DM.lay(ma)
    if kq in ("OK", "OK_KHOI_DONG"):
        tb = "%s %s xong%s." % (TEN_VIEC[viec], a["ten"], (" (bản %s)" % ban_moi) if ban_moi else "")
        return "da_lam", tb + (" Máy cần khởi động lại để hoàn tất (Console không tự khởi động lại)." if kq == "OK_KHOI_DONG" else "")
    if kq in ("DA_CO", "DA_GO"):
        return "da_dat", ct or "Đã đúng sẵn."
    if kq == "CO_SAN":
        return "loi", "Máy đã có %s không do Console cài: Console không cài đè, cập nhật hay gỡ." % a["ten"]
    if kq == "SAI_SHA":
        return "loi", "Bộ cài không khớp SHA-256 trên máy, đã xóa tệp và không chạy."
    if kq == "SAI_CHU_KY":
        return "loi", "Chữ ký bộ cài không hợp lệ hoặc không đúng hãng, đã xóa tệp và không chạy."
    if kq == "OK_MAT_DONG":
        n, _, tep = ct.partition("|")
        return "da_lam", ("%s %s xong (bản %s) nhưng sau khi nâng MẤT %s dòng cấu hình người dùng tự thêm. Bản sao lưu cấu hình cũ ở %s trên máy. Console không tự ghép lại."
                          % (TEN_VIEC[viec], a["ten"], ban_moi, n, tep))
    if kq == "CAU_HINH":
        return "loi", ct
    if kq == "MSI":
        return "loi", PS.noi_dung_msi(ma, ct)
    return "loi", ct or "Lỗi không rõ."


def _cap_nhat_sau(may_id, ma, viec, ten_may_ps, ban_moi):
    """Ghi so sach sau khi lam xong. Ten agent Wazuh o manager = ten may LUC CAI (luu o may chu); khi go dung ten da luu, KHONG tin ten may tram khai luc go."""
    a = DM.lay(ma)
    cu = (_doc()["quan"].get(may_id) or {}).get(ma) or {}
    canh = ""
    if viec == "go":
        if ma == "wazuh" and not cu.get("ten_agent"):       # thu lai cung khong biet them: coi la xong, nhac nguoi quan ly
            canh = "Console không biết tên agent đã ghi danh ở manager, hãy xóa tay bản ghi trong Wazuh nếu còn."
        elif ma == "zabbix":
            ok, canh = _thu_khoa_zabbix(may_id)
            if not ok:
                return False, canh
        elif ma == "wazuh":  # xoa ban ghi o manager TRUOC; loi thi giu `ten_agent` de thu lai, khong coi la xong
            ip = (DL.tim(DL.MAY.doc(), may_id) or {}).get("ip", "")
            if not ip:
                return False, "Không có địa chỉ IP của máy để đối chiếu, nên chưa xóa bản ghi ở manager Wazuh (hãy xóa tay)."
            from consolesystem.core import wazuh as WZ
            try:
                ok, tb = WZ.xoa_agent_theo_ten(cu["ten_agent"], WZ.bao_dam_bi_mat()["WAZUH_MANAGER_API_PASSWORD"], ip=ip)
            except Exception as e:
                ok, tb = False, "Không xóa được bản ghi ở manager Wazuh (%s)." % type(e).__name__
            if not ok:
                return False, tb
        _sua(lambda d: [(d[k].get(may_id) or {}).pop(ma, None) for k in ("quan", "cho")])
        _sua(lambda d: ((d["tt"].get(may_id) or {}).get("ag") or {}).__setitem__(ma, {"tt": "chua", "ban": "", "da_quan": False}))
        if ma == "rustdesk":
            from consolesystem.integrations import rustdesk_may_chu as RD
            cfg = RD.doc_cfg()
            if cfg["may"].pop(may_id, None) is not None:
                RD.luu_cfg(cfg)
        return True, canh
    ten_agent = (ten_may_ps if viec == "cai" else "") or cu.get("ten_agent") or ""       # chi lan CAI moi dat ten (ghi danh moi); cap nhat khong nhan ten do may khai
    _sua(lambda d: (d["cho"].get(may_id) or {}).pop(ma, None))
    _sua(lambda d: d["quan"].setdefault(may_id, {}).__setitem__(ma, {"ban": ban_moi or a["ban"], "luc": time.time(), "ten_agent": ten_agent}))
    _sua(lambda d: d["tt"].setdefault(may_id, {"ten": ten_may_ps, "luc": time.time(), "ag": {}}).setdefault("ag", {}).__setitem__(
        ma, {"tt": "chay", "ban": a["ban"], "da_quan": True}))
    return True, ""


def _lam_mot(c, m, ma, viec, nguoi):
    """Cai/nang/go 1 agent tren 1 may. Luon BAT DAU bang tham do tinh trang that (khong cai chong). Tra (tt, tb)."""
    a = DM.lay(ma)
    mid = m["id"]
    loi = loi_khong_cai_duoc(ma, viec)
    if loi:
        return "loi", loi
    ten_ps, ag = tham_do(mid)
    if not ag or ma not in ag:
        return "loi", "Không hỏi được tình trạng thật của máy (máy mất liên lạc?)."
    x = ag[ma]
    quan = da_quan(mid, ma, x)
    if x["tt"] != "chua" and not quan:
        return "loi", "Máy đã có %s không do Console cài: Console không cài đè, cập nhật hay gỡ." % a["ten"]
    if viec == "cai" and x["tt"] != "chua":
        ten_cho = (_doc()["cho"].get(mid) or {}).get(ma, "")            # mat mang giua luc cai: ten da ghi danh luc Console xin khoa
        _cap_nhat_sau(mid, ma, "cai", ten_cho, x["ban"])                      # chi 'nhan' agent da co: ten may do MAY khai khong thanh ten_agent (dung de xoa ban ghi manager)
        if x["tt"] == "dung":
            return "loi", "%s đã cài nhưng dịch vụ đang dừng. Hãy khởi động dịch vụ trên máy, hoặc gỡ rồi cài lại." % a["ten"]
        tb = "%s đã cài sẵn (bản %s)." % (a["ten"], x["ban"] or "?")
        if ma == "zabbix":          # thu lai sau khi mat mang giua chung: kiem lai so lieu, KHONG bao 'dat' khi chua thay (va khong xoay khoa)
            from consolesystem.core import zabbix_quyen as ZQ
            try:
                _MOC[mid] = ZQ.moc_so_lieu(mid)
            except ZQ.LoiZabbix as e:
                return "loi", "Không hỏi được Zabbix để kiểm số liệu của máy: %s" % str(e)[:160]
            return _sau_khi_cai_zabbix(mid, "da_dat", tb)
        return "da_dat", tb
    if viec == "go" and x["tt"] == "chua" and not x["da_quan"]:      # con dau 'da quan' tren may: van chay ps_go de don dau + thu muc sot
        ok, canh = _cap_nhat_sau(mid, ma, "go", ten_ps, "")
        if not ok:
            return "loi", "Máy không có %s nhưng bản ghi ở manager chưa xóa được. %s" % (a["ten"], canh)
        return "da_dat", ("Máy không có %s. %s" % (a["ten"], canh)).strip()
    if viec == "nang":
        if x["tt"] == "chua":
            return "loi", "Máy chưa cài %s, không cập nhật được." % a["ten"]
        if not DM.cu_hon(x["ban"], a["ban"]):
            return "da_dat", "%s đã là bản mới nhất (%s)." % (a["ten"], x["ban"] or a["ban"])
    if viec == "go":
        out, err = _chay(mid, PS.ps_go(ma, quan))
        kq, ct = _ket_qua_ps(out, err)
        tt, tb = _doi_chieu(ma, kq, ct, "go", ten_ps)
        if tt in ("da_lam", "da_dat"):
            ok, canh = _cap_nhat_sau(mid, ma, "go", ten_ps, "")
            if not ok:  # agent da go khoi may nhung ban ghi manager con: bao loi de nguoi dung biet, bam Go lai se xoa tiep
                return "loi", tb + " Nhưng " + canh[:1].lower() + canh[1:] + " Bấm Gỡ lần nữa để thử xóa tiếp."
            tb = (tb + " " + canh).strip()
        return tt, tb
    return _cai(c, m, ma, viec, quan, ten_ps)


def _cai(c, m, ma, viec, quan, ten_ps=""):
    a = DM.lay(ma)
    mid = m["id"]
    bo_cai, loi = bao_dam_bo_cai(ma)
    if loi:
        return "loi", loi
    rid = secrets.token_hex(8)
    d_may = PS.thu_muc_tam(rid)
    tep_may = d_may + "\\bo-cai." + a["loai"]
    tk_local, mat, them = None, (), ""
    if ma == "zabbix" and viec == "cai":            # moi gia tri chen vao lenh MSI kiem dinh dang TRUOC khi xoay khoa
        ip = _ip_console(m)
        if not ip:
            return "loi", "Không xác định được địa chỉ Console mà máy sẽ gửi số liệu về."
        try:
            them = PS.tham_so_moi(a, ip, mid)
        except ValueError as e:
            return "loi", "Không cài được: %s." % e
    elif ma == "zabbix":                            # nang: moc so lieu truoc khi nang; khong hoi duoc Zabbix thi khong nang (khong the chung minh dat)
        from consolesystem.core import zabbix_quyen as ZQ
        try:
            _MOC[mid] = ZQ.moc_so_lieu(mid)
        except ZQ.LoiZabbix as e:
            return "loi", "Không hỏi được Zabbix để kiểm số liệu của máy: %s" % str(e)[:160]
    try:
        kq, ct = _ket_qua_ps(*_chay(mid, PS.ps_chuan_bi(rid), 300))
        if kq != "OK":
            return "loi", "Không chuẩn bị được thư mục tạm trên máy: " + ct
        c.copy(bo_cai, tep_may)
        if (a["khoa_msi"] or a.get("khoa_tep")) and viec == "cai":
            kq, ct = _ket_qua_ps(*_chay(mid, PS.ps_kiem_tep(tep_may, a["sha256"], a["hang_ky"]), 600))     # kiem TRUOC khi xin token (bo cai hong thi khong dot token)
            if kq != "OK":
                return _doi_chieu(ma, kq, ct, viec, "")
            token, loi = XIN_KHOA[ma](m, ten_ps)
            if not token:
                return "loi", sach(loi)
            mat = (token,)
            _sua(lambda d: d["cho"].setdefault(mid, {}).__setitem__(ma, ten_ps))
            fd, tk_local = tempfile.mkstemp(prefix="cs-tk-")
            with os.fdopen(fd, "w") as f:
                f.write(token)
            c.copy(tk_local, d_may + "\\tk.dat")
        if ma == "rustdesk":
            return _cai_rustdesk(m, a, rid, tep_may, viec, quan, ten_ps)
        kq, ct = _ket_qua_ps(*_chay(mid, PS.ps_cai_msi(ma, rid, viec, quan, them)), bi_mat=mat)
        tt, tb = _doi_chieu(ma, kq, ct, viec, "", a["ban"])
        if tt == "da_lam" or kq in ("DV_HONG", "CAU_HINH"):    # dich vu hong thi agent van da cai + ghi danh: ghi so de con go duoc (ca ban ghi o manager)
            _cap_nhat_sau(mid, ma, viec, ten_ps, a["ban"])
        if ma == "zabbix" and tt == "da_lam":
            tt, tb = _sau_khi_cai_zabbix(mid, tt, tb)
        elif ma == "zabbix" and viec == "cai" and kq in ("MSI", "SAI_SHA", "SAI_CHU_KY"):          # chac chan CHUA cai: khoa vua tao khong co may nao giu, thu lai (best effort)
            _thu_khoa_zabbix(mid)
        return tt, tb
    except RuntimeError as e:
        return "loi", sach(str(e), *mat)
    finally:
        if tk_local and os.path.exists(tk_local):
            os.unlink(tk_local)
        try:
            kd, ct = _ket_qua_ps(*_chay(mid, PS.ps_don_tam(rid), 120))
            if kd != "OK":
                _ghi_nhat_ky("-", "Dọn thư mục tạm", "máy %s: %s" % (mid, ct))
        except RuntimeError as e:                 # may mat lien lac: thu muc tam con lai, lan chuan bi sau se don (thu muc cu hon 6 gio)
            _bo_qua(e)


def _cai_rustdesk(m, a, rid, tep_may, viec, quan, ten_ps=""):
    """RustDesk: dung lai integrations/rustdesk_may_chu.cai_va_ghi (may chu, khoa, mat khau) voi bo cai da gui + kiem tren may."""
    from consolesystem.integrations import rustdesk_may_chu as RD
    mid = m["id"]
    raw = {}

    def chay_ps(script):
        out, err = _chay(mid, script)
        raw["out"], raw["err"] = out, err
        return (not err), out
    kiem = PS.chan_co_san("rustdesk", quan, viec) + PS.kiem_doan(tep_may, a["sha256"], a["hang_ky"])
    cfg = RD.doc_cfg()["may"].get(mid) or {}
    bi_mat = (RD.mk_chung(), cfg.get("mk"))
    ok, tb, _id = RD.cai_va_ghi(chay_ps, mid, url=a["url"], sha=a["sha256"], tep=tep_may, kiem=kiem)
    kq, ct = _ket_qua_ps(raw.get("out", ""), raw.get("err", ""), bi_mat)
    if ok:
        _cap_nhat_sau(mid, "rustdesk", viec, ten_ps, a["ban"])                  # so sach truoc: ghi dau tren may loi khong lam mat dau da quan o may chu
        try:
            kd, _ = _ket_qua_ps(*_chay(mid, PS.ps_dau_da_quan("rustdesk", rid), 120))
        except RuntimeError as e:
            kd = "LOI"
            _bo_qua(e)
        return "da_lam", "%s RustDesk xong (bản %s).%s" % (TEN_VIEC[viec], a["ban"], "" if kd == "OK" else " Chưa ghi được dấu đã quản trên máy (Console vẫn nhớ).")
    if kq in ("CO_SAN", "DA_CO", "SAI_SHA", "SAI_CHU_KY"):
        return _doi_chieu("rustdesk", kq, ct, viec, "")
    return "loi", sach(tb, *bi_mat)


def thuc_hien(c, m, d):
    """Goi tu uem_trienkhai._lam cho hanh_dong 'agent'. Tra (tt, tb); tb da loc khoa."""
    nguoi = d.get("boi", "")
    ten = m.get("bi_danh") or m.get("ten") or m["id"]
    if getattr(c, "loai", "") != "agent":
        return "loi", "Máy chưa có agent Console nên chưa quản lý agent được."
    ma, viec = d["goi_id"].split("|")
    try:
        if d["goi_id"] == "console|go-het":
            tt, tb = _go_het(c, m, nguoi)
        else:
            tt, tb = _lam_mot(c, m, ma, viec, nguoi)
    except RuntimeError as e:                                  # mat lien lac giua chung: de dot xu ly (cho may bat, hoi tinh trang that roi moi lam)
        tt, tb = "loi", sach(str(e))
    tb = sach(tb)
    ok = tt in ("da_lam", "da_dat")
    if ma != "console" and not (tt == "loi" and "mất liên lạc" in tb):
        _ghi_kq(m["id"], ma, ok, tb, viec)
    _ghi_nhat_ky(nguoi, "%s %s" % (TEN_VIEC.get(viec, "Gỡ"), ma), "máy %s: %s" % (ten, ("xong" if ok else "lỗi") + " - " + tb))
    return tt, tb


def _go_het(c, m, nguoi):
    """Go cac agent do Console quan roi go agent Console (mac dinh KHONG vao day: go agent Console chi go mot minh)."""
    _ten, ag = tham_do(m["id"])
    if not ag:
        return "loi", "Không hỏi được tình trạng thật của máy, chưa gỡ gì."
    for ma in DM.DANH_MUC:
        con_khoa = ma == "zabbix" and _da_quan_may_chu(m["id"], ma)          # may bao agent da mat nhung so Console con ghi: van phai thu khoa o Zabbix
        if con_khoa or (ag.get(ma, {}).get("tt", "chua") != "chua" and da_quan(m["id"], ma, ag[ma])):
            tt, tb = _lam_mot(c, m, ma, "go", nguoi)
            if tt == "loi":
                return "loi", "Chưa gỡ agent Console vì gỡ %s lỗi: %s" % (DM.DANH_MUC[ma]["ten"], tb)
    ok, tb = UA.go_agent(m["id"])
    return ("da_lam" if ok else "loi"), tb


# ----------------------------------------------------------------------------------------------- dot (cai / go hang loat)
def bat_dau(ma, viec, may_ids, nguoi):
    """(dot_id, bo_qua[{ten, ly_do}], loi). Chi cai / go: cap nhat PHAI di qua bat_dau_thu + nang_con_lai."""
    from ui import uem_trienkhai as UT
    if viec not in ("cai", "go") or ma not in DM.DANH_MUC:
        return None, [], "Việc không hợp lệ."
    loi = loi_khong_cai_duoc(ma, viec)
    if loi:
        return None, [], loi
    ds, ids, bo = DL.MAY.doc(), [], []
    for mid in dict.fromkeys(may_ids):
        m = DL.tim(ds, mid)
        if not m:
            continue
        ten = m.get("bi_danh") or m.get("ten") or mid
        c = ((_doc()["tt"].get(mid) or {}).get("ag") or {}).get(ma)
        if not UA.co_agent(m):
            bo.append({"ten": ten, "ly_do": "Chưa có agent Console."})
        elif c and c["tt"] != "chua" and not da_quan(mid, ma, c):
            bo.append({"ten": ten, "ly_do": "Có sẵn, chưa quản: Console không đụng vào."})
        elif viec == "cai" and c and c["tt"] != "chua":
            bo.append({"ten": ten, "ly_do": "Đã cài rồi."})
        elif viec == "go" and c and c["tt"] == "chua" and not da_quan(mid, ma, c):       # con trong so / con dau: go do dang, cho go tiep de don
            bo.append({"ten": ten, "ly_do": "Máy không có agent này."})
        else:
            ids.append(mid)
    if not ids:
        return None, bo, "Không có máy nào hợp lệ để " + TEN_VIEC[viec].lower() + "."
    dot, loi = UT.bat_dau("agent", ma + "|" + viec, "%s %s" % (TEN_VIEC[viec], DM.DANH_MUC[ma]["ten"]), ids, thu_lai=3, boi=nguoi, noi_bo=True)
    if dot:
        _ghi_nhat_ky(nguoi, "%s %s" % (TEN_VIEC[viec], ma), "ra lệnh cho %d máy: %s" % (len(ids), ", ".join((DL.tim(ds, i).get("ten") or i) for i in ids)[:200]))
    return dot, bo, loi


def bat_dau_go_het(may_id, nguoi):
    from ui import uem_trienkhai as UT
    dot, loi = UT.bat_dau("agent", "console|go-het", "Gỡ agent Console và các agent khác", [may_id], thu_lai=1, boi=nguoi, noi_bo=True)
    if dot:
        _ghi_nhat_ky(nguoi, "Gỡ agent Console + các agent khác", "máy %s" % may_id)
    return dot, loi


# ----------------------------------------------------------------------------------------------- cap nhat 2 buoc
def _cd_id(ma, ban):
    return "%s@%s" % (ma, ban)


def may_can_nang(ma):
    """[may_id] da quan, dang co agent, ban cu hon danh muc (theo lan tham do gan nhat)."""
    d, a, kq = _doc(), DM.lay(ma), []
    for m in DL.MAY.doc():
        c = ((d["tt"].get(m["id"]) or {}).get("ag") or {}).get(ma)
        if c and c["tt"] != "chua" and da_quan(m["id"], ma, c) and DM.cu_hon(c["ban"], a["ban"]) and UA.co_agent(m):
            kq.append(m["id"])
    return kq


def _tt_dot_may(dot_id, may_id):
    from ui import uem_trienkhai as UT
    x = ((UT.DOT_TK.doc().get(dot_id) or {}).get("may") or {}).get(may_id)
    return (x["tt"], x.get("tb", "")) if x else ("", "")


def _dot_dang_chay(dot_id):
    from ui import uem_trienkhai as UT
    return any(x["tt"] in DANG_LAM for x in ((UT.DOT_TK.doc().get(dot_id) or {}).get("may") or {}).values())


def tinh_trang_cd(ma):
    """Trang thai cap nhat cua 1 agent, TINH LAI tu dot da luu dia (khong tin gi tu trinh duyet).
    {co_ban_moi, ban, so_may, may, buoc: 'chua_thu'|'dang_thu'|'thu_loi'|'thu_dat'|'da_chay_con_lai', thu_may, ly_do, con_lai}"""
    a = DM.lay(ma)
    ds = may_can_nang(ma)
    cd = _doc()["cd"].get(_cd_id(ma, a["ban"]))
    r = {"con_lai_du_kien": max(len(ds) - 1, 0), "co_ban_moi": bool(ds), "ban": a["ban"], "so_may": len(ds), "may": ds, "buoc": "chua_thu", "thu_may": "", "ly_do": "", "con_lai": []}
    if not cd:
        return r
    r["thu_may"] = cd["thu_may"]
    tt, tb = _tt_dot_may(cd["dot_thu"], cd["thu_may"])
    # dot con lai da xong ma van con may ban cu (may loi / may moi them): mo lai nut, ban nay da qua may thu roi
    r["buoc"] = ("da_chay_con_lai" if _dot_dang_chay(cd.get("dot_con_lai")) else "thu_dat" if tt == "da_lam" else "dang_thu" if tt in DANG_LAM
                 else "thu_loi" if tt in ("loi", "het_han", "huy", "da_dat") else "chua_thu")
    if r["buoc"] == "thu_loi":
        r["ly_do"] = tb or ("Máy thử đã ở bản mới sẵn, chưa chứng minh được gì." if tt == "da_dat" else "Máy thử không chạy được.")
    r["con_lai"] = [i for i in ds if i != cd["thu_may"]]
    return r


def bat_dau_thu(ma, may_id, nguoi):
    """BUOC 1: chay thu 1 may. (dot_id, loi)"""
    from ui import uem_trienkhai as UT
    a = DM.lay(ma)
    if not a:
        return None, "Agent không có trong danh mục."
    loi = loi_khong_cai_duoc(ma, "nang")
    if loi:
        return None, loi
    r = tinh_trang_cd(ma)
    if may_id not in r["may"]:
        return None, "Máy này không có bản mới cần cập nhật (chưa quản, đã mới, hoặc chưa kiểm tra tình trạng)."
    if r["buoc"] in ("dang_thu", "thu_dat", "da_chay_con_lai"):
        return None, "Đã có máy chạy thử cho bản này."
    dot, loi = UT.bat_dau("agent", ma + "|nang", "Cập nhật %s lên %s (máy thử)" % (a["ten"], a["ban"]), [may_id], thu_lai=0, boi=nguoi, noi_bo=True)    # may thu: loi la loi THAT ngay (khong cho thu lai 5 phut roi moi bao)
    if not dot:
        return None, loi
    _sua(lambda d: d["cd"].__setitem__(_cd_id(ma, a["ban"]), {"ma": ma, "ban": a["ban"], "thu_may": may_id, "dot_thu": dot, "dot_con_lai": "", "nguoi": nguoi, "luc": time.time()}))
    _ghi_nhat_ky(nguoi, "Cập nhật thử %s %s" % (ma, a["ban"]), "máy %s" % may_id)
    return dot, ""


def nang_con_lai(ma, nguoi):
    """BUOC 2: chi chay khi may thu DA DAT (kiem o day, tu dot luu dia). Moi lan chi 1 dot. (dot_id, loi)"""
    from ui import uem_trienkhai as UT
    a = DM.lay(ma)
    if not a:
        return None, "Agent không có trong danh mục."
    r = tinh_trang_cd(ma)
    if r["buoc"] == "da_chay_con_lai":
        return None, "Đang cập nhật các máy còn lại: xem trạng thái đợt."
    if r["buoc"] != "thu_dat":
        return None, {"chua_thu": "Chưa chạy thử trên máy nào.", "dang_thu": "Máy thử đang chạy, chờ kết quả.",
                      "thu_loi": "Máy thử lỗi, không cập nhật các máy còn lại: " + r["ly_do"]}.get(r["buoc"], "Chưa đủ điều kiện.")
    if not r["con_lai"]:
        return None, "Không còn máy nào cần cập nhật."
    dot, loi = UT.bat_dau("agent", ma + "|nang", "Cập nhật %s lên %s" % (a["ten"], a["ban"]), r["con_lai"], thu_lai=3, boi=nguoi, noi_bo=True)
    if not dot:
        return None, loi
    _sua(lambda d: d["cd"][_cd_id(ma, a["ban"])].__setitem__("dot_con_lai", dot))
    _ghi_nhat_ky(nguoi, "Cập nhật %s %s (các máy còn lại)" % (ma, a["ban"]), "%d máy" % len(r["con_lai"]))
    return dot, ""
