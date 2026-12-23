# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Zabbix: dang nhap mot lan + phan quyen theo NHOM MAY. Console goi API Zabbix (loopback, kem ma bi mat cong) de:
 - dua co so ve dung (mat khau Admin mac dinh doi, HTTP auth, giu so lieu >= 90 ngay, vai tro 'chi xem', tai khoan chinh may Console);
 - moi nguoi Console = mot tai khoan Zabbix `cs-<ten>` (mat khau ngau nhien, KHONG luu), quyen = nhom may da tick (theo MA, khong theo ten);
 - cong nginx 8448 hoi Console moi yeu cau (/_auth-zabbix): FAIL-CLOSED (Zabbix hong/khong dong bo duoc quyen -> 503, khong vao bang quyen cu).
Mau: core/frigate.py + core/wazuh.py. Ham chinh de test: quyet_dinh_cong, dong_bo_nguoi, bao_dam_co_so (thay _post bang Zabbix gia)."""
import base64
import contextlib
import json
import re
import secrets
import threading
import time
import urllib.parse
import urllib.request

from consolesystem.core import zabbix as ZB
from consolesystem.core.nhatky import bo_qua as _bo_qua
from consolesystem.core.store import ghi_nguyen_tu

CHUC_NANG = ZB.CHUC_NANG
TIEN_TO = "cs-"                       # ten tai khoan Zabbix = cs-<ten Console>: khong bao gio trung 'Admin'/'Guest' cua Zabbix
NHOM_TOI_DA = 500
MAU_NHOM = re.compile(r"[0-9]{1,10}")
MAU_TEN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.@-]{0,63}")
VAI_XEM = "cs-vai-xem"
NHOM_CONSOLE = "Console System"       # nhom may cua chinh may Console
DAY_DU_UI = ("monitoring.dashboard", "monitoring.problems", "monitoring.hosts", "monitoring.latest_data", "monitoring.maps",
             "inventory.overview", "inventory.hosts", "reports.availability_report", "reports.top_triggers")
HANH_DONG_TAT = ("edit_dashboards", "edit_maps", "add_problem_comments", "change_severity", "acknowledge_problems", "suppress_problems", "close_problems",
                 "execute_scripts", "manage_api_tokens", "edit_own_media", "invoke_execute_now")
_NHO = {"tk": None, "luc_tk": 0.0, "nhom": None, "luc_nhom": 0.0, "dong_bo": {}, "phien": {}, "vai_qt": None, "vai_xem": None}
_KHOA = threading.RLock()
TTL_DONG_BO = 60
TTL_NHOM = 15
HAN_LOI_CAU_HINH = 60
HAN_GAN_MAU = 180          # gan mau vao may: may yeu can hon 15 giay; bo cuoc som roi goi lai thi cac lenh khoa nhau trong CSDL (thu that)


class LoiZabbix(Exception):
    pass


def dang_bat():
    return ZB.dang_bat()


def xoa_nho():
    with _KHOA:
        _NHO.update(tk=None, luc_tk=0.0, nhom=None, luc_nhom=0.0, dong_bo={}, phien={}, vai_qt=None, vai_xem=None)


# ------------------------------------------------------------------------------------------------- API
def _post(body, token=None, han=15):
    """Mot cuoc goi JSON-RPC toi web Zabbix goc (loopback, kem ma bi mat). Tra dict. Tests thay ham nay."""
    h = {"Content-Type": "application/json-rpc", "X-Gate-Secret": ZB.bi_mat_cong()}
    if token:
        h["Authorization"] = "Bearer " + token
    r = urllib.request.Request("http://127.0.0.1:%d/api_jsonrpc.php" % ZB.CONG_GOC, data=json.dumps(body).encode(), headers=h, method="POST")
    with urllib.request.urlopen(r, timeout=han) as x:          # noqa: S310  # nosec B310 - dia chi loopback co dinh (http://127.0.0.1), khong nhan tu nguoi dung
        return json.loads(x.read())


def _rpc(method, params=None, token=None, han=15):
    try:
        kq = _post({"jsonrpc": "2.0", "method": method, "params": params if params is not None else {}, "id": 1}, token, han)
    except (OSError, ValueError) as e:
        raise LoiZabbix("Zabbix không trả lời (%s)" % type(e).__name__) from e
    if "error" in kq:
        e = kq["error"]
        tb = "%s: %s %s" % (method, e.get("message", ""), e.get("data", ""))
        for p in params if isinstance(params, list) else [params]:          # loi CSDL cua Zabbix co the kem cau SQL co gia tri: khong de khoa PSK lot ra thong bao / nhat ky
            if isinstance(p, dict) and p.get("tls_psk"):
                tb = tb.replace(str(p["tls_psk"]), "***")
        raise LoiZabbix(tb)
    return kq.get("result")


def _dang_nhap(mk):
    try:
        return _rpc("user.login", {"username": "Admin", "password": mk})
    except LoiZabbix:
        return None


def _token():
    """Token Admin (dich vu). Mat khau mac dinh 'zabbix' bi doi sang bi mat rieng ngay lan dau; khong dang nhap duoc bang ca hai -> loi (khong mo cong)."""
    with _KHOA:
        if _NHO["tk"] and time.monotonic() - _NHO["luc_tk"] < 600:
            return _NHO["tk"]
        mk = ZB.mat_khau_admin()
        tk = _dang_nhap(mk)
        if not tk:
            tk = _dang_nhap("zabbix")
            if tk:
                _rpc("user.update", {"userid": "1", "passwd": mk, "current_passwd": "zabbix"}, tk)
                tk = _dang_nhap(mk)
        if not tk:
            raise LoiZabbix("Không đăng nhập được tài khoản dịch vụ của Zabbix.")
        _NHO.update(tk=tk, luc_tk=time.monotonic())
        return tk


def _api(method, params=None, han=15):
    """Goi voi token dich vu; token het han -> dang nhap lai 1 lan."""
    try:
        return _rpc(method, params, _token(), han)
    except LoiZabbix as e:
        if "session terminated" in str(e).lower() or "not authorised" in str(e).lower() or "not authorized" in str(e).lower():
            with _KHOA:
                _NHO["tk"] = None
            return _rpc(method, params, _token(), han)
        raise


# ------------------------------------------------------------------------------------------------- co so (bat)
def _vai_tro_xem(hien=None):
    """Luat vai tro chi xem. hien = luat Zabbix dang giu: `default_access=0` KHONG tat muc co san khong duoc nhac ten (thu that 8.0.0: APM, Services van mo),
    nen phai ghi ro '0' cho MOI muc Zabbix liet ke ngoai danh sach cho phep."""
    co = lambda k: {x["name"] for x in (hien or {}).get(k) or [] if x.get("name")}          # noqa: E731
    ui = [{"name": n, "status": "1" if n in DAY_DU_UI else "0"} for n in sorted(co("ui") | set(DAY_DU_UI))]
    return {"ui.default_access": "0", "ui": ui, "modules.default_access": "0", "api.access": "0", "api.mode": "0", "actions.default_access": "0",
            "services.read.mode": "0", "services.write.mode": "0",
            "actions": [{"name": n, "status": "0"} for n in sorted(co("actions") | set(HANH_DONG_TAT))]}


def _chuan_rule(r):
    """So sanh luat khong phu thuoc thu tu/kieu so-chuoi."""
    return json.dumps({k: (sorted((x["name"], str(x["status"])) for x in v) if isinstance(v, list) else str(v)) for k, v in r.items() if k in _vai_tro_xem()}, sort_keys=True)


def bao_dam_vai_tro():
    """Vai tro 'chi xem' (API tat, chay lenh tat, xac nhan su co tat, sua bang dieu khien tat): tao hoac DUA VE dung luat. Tra roleid."""
    doc = lambda: _api("role.get", {"output": ["roleid", "name"], "filter": {"name": [VAI_XEM]}, "selectRules": "extend"})          # noqa: E731
    cu = doc()
    if not cu:
        _api("role.create", {"name": VAI_XEM, "type": 1, "rules": _vai_tro_xem()})
        cu = doc()
    hien = cu[0].get("rules") or {}
    luat = _vai_tro_xem(hien)
    if _chuan_rule(hien) != _chuan_rule(luat):
        _api("role.update", {"roleid": cu[0]["roleid"], "rules": luat})
    return cu[0]["roleid"]


def _vai_tro_quan_tri():
    r = _api("role.get", {"output": ["roleid"], "filter": {"type": 3}})
    if not r:
        raise LoiZabbix("Không tìm thấy vai trò Super admin của Zabbix.")
    return sorted(r, key=lambda x: int(x["roleid"]))[0]["roleid"]


def _gio_giu(chuoi):
    m = re.fullmatch(r"(\d+)([smhdw]?)", str(chuoi or ""))
    return int(m.group(1)) * {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[m.group(2)] if m else 0


def ep_luu_so_lieu():
    """Chi tiet ITOI THIEU 90 ngay, tong hop theo gio 1 nam, o MUC TOAN CUC (khong de tung muc rieng ha thap hon). Chi nang len, khong ha cua quan tri."""
    h = _api("housekeeping.get", {"output": ["hk_history_mode", "hk_history_global", "hk_history", "hk_trends_mode", "hk_trends_global", "hk_trends"]})
    can = {}
    if h.get("hk_history_global") != "1" or _gio_giu(h.get("hk_history")) < _gio_giu(ZB.GIU_CHI_TIET):
        can.update(hk_history_global="1", hk_history=ZB.GIU_CHI_TIET)
    if h.get("hk_trends_global") != "1" or _gio_giu(h.get("hk_trends")) < _gio_giu(ZB.GIU_TONG_HOP):
        can.update(hk_trends_global="1", hk_trends=ZB.GIU_TONG_HOP)
    if h.get("hk_history_mode") != "1":
        can["hk_history_mode"] = "1"
    if h.get("hk_trends_mode") != "1":
        can["hk_trends_mode"] = "1"
    if can:
        _api("housekeeping.update", can)
    return bool(can)


def _psk_ngau_nhien():
    return secrets.token_hex(32)


def _tls_psk(dinh_danh, khoa):
    return {"tls_connect": "2", "tls_accept": "2", "tls_psk_identity": dinh_danh, "tls_psk": khoa}


def _khoa_cong_10051():
    """10051 mo ra LAN: may mau 'Zabbix server' (mac dinh nhan khong ma hoa) va tu dang ky chi con nhan PSK (khoa ngau nhien bo di),
    nen may la gui vao khong ghi duoc so lieu, khong tu dang ky, khong lam phinh CSDL (kiem tren Docker that)."""
    mau = _api("host.get", {"output": ["hostid", "tls_accept"], "filter": {"host": ["Zabbix server"]}})
    if mau and str(mau[0].get("tls_accept")) != "2":
        _api("host.update", dict(_tls_psk("cs-bo-di-may-mau", _psk_ngau_nhien()), hostid=mau[0]["hostid"], tls_connect="1"), HAN_GAN_MAU)
    tu_dk = _api("autoregistration.get", {"output": ["tls_accept"]})
    if str((tu_dk or {}).get("tls_accept")) != "2":
        _api("autoregistration.update", {"tls_accept": "2", "tls_psk_identity": "cs-bo-di-tu-dang-ky", "tls_psk": _psk_ngau_nhien()})


def bao_dam_may_console():
    """Nhom may 'Console System' + may chinh Console (agent2 chay cung, PSK rieng): tao neu thieu, dua ve dung PSK; khoa cong 10051 voi may la."""
    g = _api("hostgroup.get", {"output": ["groupid"], "filter": {"name": [NHOM_CONSOLE]}})
    gid = g[0]["groupid"] if g else _api("hostgroup.create", {"name": NHOM_CONSOLE})["groupids"][0]
    ten = ZB._ten_may()
    psk = _tls_psk(ZB.DINH_DANH_PSK_CONSOLE, ZB.khoa_agent_console())
    co = _api("host.get", {"output": ["hostid"], "filter": {"host": [ten]}})
    if co:
        _api("host.update", dict(psk, hostid=co[0]["hostid"]), HAN_GAN_MAU)          # luon dat lai: du lieu cu chua co PSK, hoac khoi phuc sao luu lam lech khoa
    else:
        # may mau "Zabbix server" cua Zabbix hoi agent o cong 10050 (khong co): bao dong gia mai. Bo mau do, giu mau tu theo doi may chu Zabbix
        mau = _api("host.get", {"output": ["hostid"], "filter": {"host": ["Zabbix server"]}, "selectParentTemplates": ["templateid", "host"]})
        bo = [t["templateid"] for h in mau for t in h.get("parentTemplates") or [] if t["host"] == "Linux by Zabbix agent"]
        if bo:
            _api("host.update", {"hostid": mau[0]["hostid"], "templates_clear": [{"templateid": t} for t in bo]}, HAN_GAN_MAU)
        tpl = _api("template.get", {"output": ["templateid"], "filter": {"host": ["Linux by Zabbix agent active"]}})
        _api("host.create", dict(psk, host=ten, groups=[{"groupid": gid}], templates=[{"templateid": tpl[0]["templateid"]}] if tpl else []), HAN_GAN_MAU)
    _khoa_cong_10051()
    return gid


# ------------------------------------------------------------------------------------------------- agent may tram (giai doan 2)
NHOM_MAY_TRAM = "Máy trạm"
MAU_WINDOWS = "Windows by Zabbix agent active"
MAU_MA_MAY = re.compile(r"[0-9A-Za-z]{1,16}")
_KHOA_MAY = threading.Lock()          # nhom + chon ten hien thi + tao host: nhieu may cai song song khong dam nhau


def ten_ky_thuat(ma_may):
    if not MAU_MA_MAY.fullmatch(str(ma_may)):
        raise LoiZabbix("Mã máy không hợp lệ.")
    return TIEN_TO + ma_may


def _host(ma_may, truong=("hostid",)):
    h = _api("host.get", {"output": list(truong), "filter": {"host": [ten_ky_thuat(ma_may)]}})
    return h[0] if h else None


def xoay_khoa_may(ma_may, ten_hien_thi):
    """Tao (hoac xoay khoa + bat lai) host cua mot may tram. Tra PSK moi (hex): Console KHONG luu no o dau, chi gui xuong may.
    Host da co (cai lai): giu nhom nguoi quan tri da chuyen, giu ten, giu lich su."""
    ten_kt, khoa = ten_ky_thuat(ma_may), _psk_ngau_nhien()
    psk = dict(_tls_psk(ten_kt, khoa), status="0")
    with _KHOA_MAY:
        h = _host(ma_may)
        if h:
            _api("host.update", dict(psk, hostid=h["hostid"]), HAN_GAN_MAU)
            return khoa
        g = _api("hostgroup.get", {"output": ["groupid"], "filter": {"name": [NHOM_MAY_TRAM]}})
        gid = g[0]["groupid"] if g else _api("hostgroup.create", {"name": NHOM_MAY_TRAM})["groupids"][0]
        tpl = _api("template.get", {"output": ["templateid"], "filter": {"host": [MAU_WINDOWS]}})
        if not tpl:
            raise LoiZabbix("Zabbix chưa có mẫu '%s'." % MAU_WINDOWS)
        ten = (str(ten_hien_thi or "").strip() or ma_may)[:100]
        if _api("host.get", {"output": ["hostid"], "filter": {"name": [ten]}}):
            ten = "%s (%s)" % (ten, ma_may)          # Zabbix khong cho trung ten hien thi
        _api("host.create", dict(psk, host=ten_kt, name=ten, groups=[{"groupid": gid}], templates=[{"templateid": tpl[0]["templateid"]}]), HAN_GAN_MAU)
    return khoa


def thu_khoa_may(ma_may):
    """Tat host + thay khoa bang gia tri ngau nhien bo di (giu lich su). Khong thay host (Zabbix da go han / khoi phuc ban cu) = da thu xong, khong loi. Tra True neu co host."""
    with _KHOA_MAY:
        h = _host(ma_may)
        if h:
            _api("host.update", dict(_tls_psk(ten_ky_thuat(ma_may), _psk_ngau_nhien()), hostid=h["hostid"], status="1"), HAN_GAN_MAU)
        return bool(h)


def moc_so_lieu(ma_may):
    """`lastclock` lon nhat cua cac muc agent (type 7) cua may; 0 neu chua co host / chua co so lieu. Do TRUOC khi cai roi doi no TANG:
    khong dua vao active_available (co the con gia tri cu) va khong so voi gio Console (dong ho may tram co the lech)."""
    h = _host(ma_may)
    if not h:
        return 0
    return max([int(i.get("lastclock") or 0) for i in _api("item.get", {"output": ["lastclock"], "hostids": [h["hostid"]], "filter": {"type": "7"}})] or [0])


def bao_dam_co_so():
    """Mot lan khi bat va moi lan khoi dong: dua Zabbix ve luat cua Console. Loi -> nem LoiZabbix (bat that bai, don sach)."""
    _api("authentication.update", {"http_auth_enabled": "1", "http_login_form": "1", "http_strip_domains": "", "http_case_sensitive": "1"})
    ep_luu_so_lieu()
    _NHO["vai_xem"] = bao_dam_vai_tro()
    _NHO["vai_qt"] = _vai_tro_quan_tri()
    bao_dam_may_console()


def cho_va_dong_bo(han):
    """Cho Zabbix tra loi API (server nhap CSDL ~30 giay lan dau), dua co so ve dung, roi MO CUA (san sang). Tra (ok, loi)."""
    het = time.monotonic() + han
    xoa_nho()
    loi, hong_tu, da_do = "Zabbix chưa trả lời", None, False
    while time.monotonic() < het:
        try:
            _rpc("apiinfo.version")
            if not ZB.may_chu_nghe():
                raise LoiZabbix("Máy chủ Zabbix không trả lời ở cổng %d" % ZB.CONG_AGENT)
            if not da_do:
                da_do = True
                ZB.phan_tich_db()
            bao_dam_co_so()
            ZB._dat_san_sang(True)
            return True, ""
        except LoiZabbix as e:
            loi = str(e)
            # dang nhap CSDL lan dau: web da tra loi nhung bao thieu bang (thu that 22/12/2026). Chi coi la hong khi loi keo dai
            hong_tu = None if "không trả lời" in loi or "dbversion" in loi else hong_tu or time.monotonic()
            if hong_tu and time.monotonic() - hong_tu > HAN_LOI_CAU_HINH:
                return False, "Zabbix lên nhưng Console không đưa được cấu hình về đúng: %s (xem: docker logs %s)." % (loi[:200], ZB.container("server"))
        time.sleep(3)
    return False, "Zabbix không lên sau %d phút (%s). Xem: docker logs %s." % (han // 60, loi, ZB.container("server"))


# ------------------------------------------------------------------------------------------------- nhom may (doc tu Zabbix)
def nhom_may(moi=False):
    """[{id, ten}] nhom may dang co trong Zabbix; nho 15 giay. Zabbix khong tra loi -> LoiZabbix."""
    with _KHOA:
        if not moi and _NHO["nhom"] is not None and time.monotonic() - _NHO["luc_nhom"] < TTL_NHOM:
            return _NHO["nhom"]
    kq = sorted(({"id": str(g["groupid"]), "ten": str(g["name"])[:120]} for g in _api("hostgroup.get", {"output": ["groupid", "name"]})), key=lambda g: g["ten"].casefold())
    with _KHOA:
        _NHO.update(nhom=kq, luc_nhom=time.monotonic())
    with contextlib.suppress(OSError):
        ghi_nguyen_tu(ZB._f("zabbix-nhom.json"), json.dumps(kq).encode(), 0o600)          # ten nhom may (co the la ten khach hang): chi root doc
    return kq


def nhom_da_biet():
    """Cho Role Management: tu Zabbix, hoac ban nho gan nhat khi Zabbix tat. Tra ([{id, ten}], dang doc duoc that)."""
    try:
        if not (dang_bat() and ZB.san_sang()):
            raise LoiZabbix("dang tat")
        return nhom_may(), True
    except LoiZabbix:
        try:
            with open(ZB._f("zabbix-nhom.json"), encoding="utf-8") as f:
                return [x for x in json.load(f) if MAU_NHOM.fullmatch(str(x["id"]))], False
        except (OSError, ValueError, KeyError, TypeError):
            return [], False


# ------------------------------------------------------------------------------------------------- tai khoan Zabbix cho tung nguoi Console
def dong_bo_nguoi(ten, nhom_ids):
    """Dam bao tai khoan cs-<ten> co dung vai tro + dung quyen. nhom_ids=None -> Super Admin (toan quyen); tap (co the rong) -> chi xem cac nhom do. Idempotent; tra userid.
    Moi nguoi mot nhom nguoi dung RIENG (cs-ug-<ten>): quyen luu theo MA nhom may; ma khong con ton tai bi bo."""
    if not MAU_TEN.fullmatch(ten):
        raise LoiZabbix("Tên người dùng không hợp lệ.")
    ten_zb = TIEN_TO + ten
    ten_ug = "cs-ug-" + ten
    with _KHOA:
        qt = nhom_ids is None
        co = {g["id"] for g in nhom_may()}
        quyen = [] if qt else [{"id": i, "permission": "2"} for i in sorted(set(nhom_ids) & co, key=int)]
        vai = _NHO["vai_qt"] if qt else _NHO["vai_xem"]
        if not vai:
            bao_dam_co_so()
            vai = _NHO["vai_qt"] if qt else _NHO["vai_xem"]
        ug = _api("usergroup.get", {"output": ["usrgrpid"], "filter": {"name": [ten_ug]}, "selectHostGroupRights": "extend"})
        if not ug:
            ugid = _api("usergroup.create", {"name": ten_ug, "hostgroup_rights": quyen})["usrgrpids"][0]
        else:
            ugid = ug[0]["usrgrpid"]
            hien = sorted((str(x["id"]), str(x["permission"])) for x in ug[0].get("hostgroup_rights") or [])
            if hien != sorted((x["id"], x["permission"]) for x in quyen):
                _api("usergroup.update", {"usrgrpid": ugid, "hostgroup_rights": quyen})
        u = _api("user.get", {"output": ["userid", "roleid"], "filter": {"username": [ten_zb]}, "selectUsrgrps": ["usrgrpid"]})
        if not u:
            uid = _api("user.create", {"username": ten_zb, "passwd": secrets.token_urlsafe(24) + "aA1!", "roleid": vai, "usrgrps": [{"usrgrpid": ugid}]})["userids"][0]
        else:
            uid = u[0]["userid"]
            if str(u[0]["roleid"]) != str(vai) or {str(x["usrgrpid"]) for x in u[0].get("usrgrps") or []} != {str(ugid)}:
                _api("user.update", {"userid": uid, "roleid": vai, "usrgrps": [{"usrgrpid": ugid}]})
        return uid


def go_nguoi(ten):
    """Nguoi bi khoa/xoa/mat quyen: xoa tai khoan Zabbix + nhom rieng (phien cu chet ngay)."""
    with _KHOA:
        u = _api("user.get", {"output": ["userid"], "filter": {"username": [TIEN_TO + ten]}})
        if u:
            _api("user.delete", [x["userid"] for x in u])
        ug = _api("usergroup.get", {"output": ["usrgrpid"], "filter": {"name": ["cs-ug-" + ten]}})
        if ug:
            _api("usergroup.delete", [x["usrgrpid"] for x in ug])
        _NHO["dong_bo"].pop(ten, None)


def _ten_tu_cookie(cookie):
    """sessionid trong cookie zbx_session (base64 cua JSON). Khong doc duoc -> None."""
    try:
        v = base64.b64decode(urllib.parse.unquote(cookie) + "=" * (-len(cookie) % 4))
        s = json.loads(v).get("sessionid", "")
        return s if re.fullmatch(r"[0-9a-f]{32}", s) else None
    except (ValueError, AttributeError, TypeError):
        return None


def cookie_dung_nguoi(cookie, ten):
    """Cookie phien Zabbix con lai tren trinh duyet: DUNG la cua cs-<ten> thi giu, khac/khong doc duoc thi nginx bo (Zabbix dang nhap lai). Khong co cookie -> dung (khong co gi de bo)."""
    if not cookie:
        return True
    sid = _ten_tu_cookie(cookie)
    if not sid:
        return False
    with _KHOA:
        chu = _NHO["phien"].get(sid)
    if chu is None:
        try:
            r = _rpc("user.checkAuthentication", {"sessionid": sid})
            chu = str(r.get("username", "")) if isinstance(r, dict) else ""
        except LoiZabbix:
            chu = ""
        with _KHOA:
            if len(_NHO["phien"]) > 2000:
                _NHO["phien"].clear()
            if chu:
                _NHO["phien"][sid] = chu
    return chu == TIEN_TO + ten


# ------------------------------------------------------------------------------------------------- cong (nginx auth_request)
def nhom_cho(n):
    """(ma, ten, nhom_ids | None). FAIL-CLOSED: 401 chua dang nhap, 403 khong quyen/chua 2 lop/khong co nhom may nao, 503 Zabbix chua san sang hoac khong dong bo duoc quyen.
    nhom_ids None = Super Admin."""
    from consolesystem.core import nguoidung as ND
    if n is None or n.get("cuc_bo") or n.get("hong"):
        return 401, "", set()
    nc = n.get("nc")
    ten = str(n.get("ten") or "")
    if n.get("cai_mfa") or nc is None or not MAU_TEN.fullmatch(ten):
        return 403, "", set()
    if not nc.super_admin and (nc.quyen.get(CHUC_NANG) != "toan" or not n.get("mfa_da_cai")):
        return 403, "", set()
    if not (dang_bat() and ZB.san_sang()):
        return 503, "", set()
    if nc.super_admin:
        return 200, ten, None
    duoc = ND.zabbix_hieu_luc(n.get("uid")) & {g["id"] for g in nhom_may()}
    return (200, ten, duoc) if duoc else (403, "", set())


def quyet_dinh_cong(n, cookie_zbx=""):
    """Tra (ma, ten_tai_khoan_zabbix, khop): khop '1' = cookie Zabbix con lai la cua dung nguoi nay (hoac khong co), '0' = nginx phai bo cookie. Moi loi -> khong vao."""
    try:
        ma, ten, nhom = nhom_cho(n)
        if ma != 200:
            return ma, "", "0"
        with _KHOA:
            da = _NHO["dong_bo"].get(ten)
            khoa = (n.get("uid"), None if nhom is None else tuple(sorted(nhom)))
            if not da or da[0] != khoa or time.monotonic() - da[1] > TTL_DONG_BO:
                dong_bo_nguoi(ten, nhom)
                _NHO["dong_bo"][ten] = (khoa, time.monotonic())
        return 200, TIEN_TO + ten, "1" if cookie_dung_nguoi(cookie_zbx, ten) else "0"
    except LoiZabbix as e:
        _bo_qua(e, "zabbix.cong")
        return 503, "", "0"


# ------------------------------------------------------------------------------------------------- doi quyen
def nguoi_vao_duoc(d):
    """{uid: (ver, ten, tap nhom may da tick | None = Super Admin)}. Chi doc ban ghi, KHONG goi Zabbix (dang giu khoa kho nguoi dung)."""
    from consolesystem.core import nguoidung as ND
    kq = {}
    for uid, u in d["nguoi_dung"].items():
        if u["trang_thai"] != "hoat_dong":
            continue
        if u["super_admin"]:
            kq[uid] = (u.get("ver"), u["ten"], None)
        elif ND.quyen_hieu_luc(uid, d)[0].get(CHUC_NANG) == "toan":
            kq[uid] = (u.get("ver"), u["ten"], frozenset(ND.zabbix_hieu_luc(uid, d)))
    return kq


def _mat_quyen(cu, moi):
    if cu[2] == frozenset():
        return False                        # truoc do khong xem duoc gi
    if moi is None or moi[0] != cu[0]:
        return True
    return moi[2] is not None and (cu[2] is None or bool(cu[2] - moi[2]))


def sau_khi_doi_nguoi_dung(truoc, sau):
    """Luong nen: ai bi khoa/xoa/mat quyen -> go tai khoan Zabbix (phien chet); ai doi tap nhom -> dong bo lai; ai mat quyen -> cat ket noi dang mo. Cong con kiem lai MOI yeu cau
    nen mat quyen la tuc thoi du viec nay cham."""
    mat = [v[1] for k, v in truoc.items() if k not in sau]
    doi = [(sau[k][1], sau[k][2]) for k, v in truoc.items() if k in sau and v != sau[k]]
    if mat or doi:
        _chay_nen(_xu_ly_doi, mat, doi, any(_mat_quyen(v, sau.get(k)) for k, v in truoc.items()))


def _xu_ly_doi(mat, doi, cat):
    try:
        for ten in mat:
            go_nguoi(ten)
        for ten, nhom in doi:
            with _KHOA:
                _NHO["dong_bo"].pop(ten, None)          # lan toi cong dong bo lai ngay
            dong_bo_nguoi(ten, nhom)
    except LoiZabbix as e:
        _bo_qua(e, "zabbix.doi_quyen")
        xoa_dong_bo()
    if cat:
        cat_ket_noi()


def _chay_nen(f, *a):
    threading.Thread(target=f, args=a, daemon=True).start()


def xoa_dong_bo():
    with _KHOA:
        _NHO["dong_bo"].clear()


def cat_ket_noi(ip=None):
    from consolesystem.core import frigate as FG
    with contextlib.suppress(OSError, ValueError):
        return FG.cat_ket_noi(ip, ZB.CONG_WEB)


def thu_quyen():
    """Khong biet ai doi quyen: xoa nho dong bo (moi nguoi dong bo lai o yeu cau ke tiep) va cat ket noi dang mo."""
    xoa_dong_bo()
    cat_ket_noi()


def khi_dang_xuat(ip):
    with contextlib.suppress(Exception):
        if dang_bat():
            cat_ket_noi(ip)
