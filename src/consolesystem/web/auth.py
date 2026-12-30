# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""
Console Pi - Dang nhap bang tai khoan Linux cua chinh may (qua PAM)

Vi sao can: tab Terminal va SSH cho quyen root day du qua web. Neu khong
co dang nhap, bat ky ai vao duoc mang (hoac bat duoc song AP "ConsolePi")
deu chiem duoc may.

Dung PAM nen KHONG luu mat khau o dau ca - moi lan dang nhap deu hoi lai
he dieu hanh. Tai khoan chinh la tai khoan Linux (vd: administrator).
"""
from consolesystem.core import taisan as _taisan
from consolesystem.core.nhatky import bo_qua as _bo_qua
import sys as _sys
_sys.modules["ui.auth"] = _sys.modules[__name__]   # B2: ten cu tro toi chinh module nay ngay tu dau (vong import)
import ipaddress
import os
import re as _re
import secrets

from flask import request, redirect, session, render_template_string, Response, abort

# Duong dan cac trang khong can dang nhap
from ui.gioithieu import DUONG_CONG_KHAI as _LOGO
from ui import duongdan as _DD
from consolesystem.core import token_tai as _TT
# Logo/favicon cong khai: trang dang nhap phai hien duoc logo truoc khi dang nhap
PUBLIC_PATHS = {"/login", "/login/mfa", "/vkeyboard.js", "/dashboard.js", "/healthz", "/_auth", "/_auth-giamsat", "/_auth-wazuh", "/_auth-wazuh-doi", "/_auth-frigate", "/_frigate-cau-hinh", "/_auth-zabbix"} | _LOGO

SECRET_FILE = _DD.FILE_FLASK_SECRET


def _ngu_canh_yeu_cau():
    """(nguoi, ip) cua yeu cau Flask dang xu ly - dang ky cho core.errlog (core khong import flask)."""
    from flask import request, session
    return (session.get("user") or "-"), (request.remote_addr or "-")


from consolesystem.core import errlog as _errlog  # noqa: E402
_errlog.dat_ngu_canh(_ngu_canh_yeu_cau)


def get_or_create_secret():
    """Khoa ky session - giu nguyen qua cac lan restart de khong bi dang xuat."""
    try:
        with open(SECRET_FILE, "rb") as f:
            data = f.read().strip()
            if len(data) >= 32:
                return data
    except FileNotFoundError:
        pass                         # lan chay dau: chua co khoa phien, tao moi ben duoi
    except Exception as _loi:
        _bo_qua(_loi)

    key = secrets.token_bytes(48)
    try:
        old = os.umask(0o077)          # chi root doc duoc
        with open(SECRET_FILE, "wb") as f:
            f.write(key)
        os.umask(old)
    except Exception as _loi:
        _bo_qua(_loi)
    return key


def check_login(username, password):
    """Xac thuc kem chong doan mat khau (2.0.8 V2-1): thu sai nhieu lan thi bi khoa TAM theo ten/IP, khi khoa khong goi PAM."""
    if not username or not password:
        return False, "Chưa nhập đầy đủ."
    from consolesystem.core import chongdoan as _cd
    try:
        ip = _cd.ip_khach(request.remote_addr, request.headers)
    except RuntimeError:                      # ngoai ngu canh yeu cau (goi tu script/test)
        ip = ""
    cho, the = _cd.thu(username, ip)
    if cho:
        return False, "Thử sai quá nhiều lần. Vui lòng đợi %d giây rồi thử lại." % cho
    try:
        ok, msg = _xac_thuc(username, password)
    except Exception:
        _cd.xong(the, "loi")
        raise
    if ok:
        _cd.xong(the, "dung")
    elif msg.startswith("Sai tài khoản"):     # that bai that su cua mat khau: giu nguyen la mot lan doan
        _cd.xong(the, "sai")
    else:                                     # loi he thong (thieu PAM...): khong tinh la doan
        _cd.xong(the, "loi")
    return ok, msg


def _xac_thuc(username, password):
    """2.0.10: user `local` (mat khau bam scrypt trong kho) xac thuc bang kho; moi truong hop khac (tai khoan he thong `linux`, root/sudo chua co ban ghi) bang PAM.
    Ten da co ban ghi `local` KHONG BAO GIO roi xuong PAM (tranh nham voi tai khoan he thong cung ten). User bi chan: that bai nhu sai mat khau."""
    from consolesystem.core import nguoidung as _nd
    try:
        _uid, rec = _nd.tim_theo_ten(username)
    except Exception:
        rec = None
    if rec and rec["loai"] == "local":
        ok = _nd.xac_thuc(username, password) is not None
        return (True, "") if ok else (False, "Sai tài khoản hoặc mật khẩu.")
    if rec and rec["trang_thai"] != "hoat_dong":
        return False, "Sai tài khoản hoặc mật khẩu."
    return _xac_thuc_pam(username, password)


def _xac_thuc_pam(username, password):
    """
    Xac thuc voi PAM (tai khoan Linux cua chinh may). Tra ve (ok, thong_bao).

    Ho tro 2 thu vien vi ten module khac nhau tuy ban phan phoi:
      - "PAM" (chu hoa): goi Debian python3-pam - dung API conversation kieu cu
      - "pam"  (chu thuong): goi python-pam tren PyPI - API gon hon
    Uu tien cai nao co san, khong bat nguoi dung phai cai them.
    """
    if not username or not password:
        return False, "Chưa nhập đầy đủ."

    # --- Cach 1: goi Debian python3-pam (module ten PAM) ---
    try:
        import PAM as _PAM

        def _conv(auth, query_list, user_data=None):
            # Tra loi moi cau hoi cua PAM bang mat khau nguoi dung nhap
            resp = []
            for query, qtype in query_list:
                if qtype in (_PAM.PAM_PROMPT_ECHO_OFF, _PAM.PAM_PROMPT_ECHO_ON):
                    resp.append((password, 0))
                else:
                    resp.append(("", 0))
            return resp

        auth = _PAM.pam()
        auth.start("login")
        auth.set_item(_PAM.PAM_USER, username)
        auth.set_item(_PAM.PAM_CONV, _conv)
        try:
            auth.authenticate()
            auth.acct_mgmt()
            return True, ""
        except _PAM.error:
            return False, "Sai tài khoản hoặc mật khẩu."
        except Exception as e:
            return False, f"Lỗi xác thực: {e}"
    except ImportError:
        pass

    # --- Cach 2: goi python-pam tren PyPI (module ten pam) ---
    try:
        import pam as _pam
        p = _pam.pam()
        if p.authenticate(username, password, service="login"):
            return True, ""
        return False, "Sai tài khoản hoặc mật khẩu."
    except ImportError:
        pass
    except Exception as e:
        return False, f"Lỗi xác thực: {e}"

    return False, ("Máy thiếu thư viện PAM cho Python. Cài bằng: "
                   "sudo apt install python3-pam")

def _rbac_dang_chan_an_toan():
    """Co dang o che do CHAN khong - khi chinh viec kiem quyen loi thi mac dinh la CHAN (True) neu khong doc duoc trang thai."""
    try:
        from consolesystem.core import phan_quyen as _pq
        return bool(_pq.dang_chan())
    except Exception:
        return True


def _tu_choi_rbac(thong_diep):
    """Tra 403: JSON cho API/fetch, HTML cho trang. Khong dung gi co the hong de dung trang loi (fail-closed ca khi render loi)."""
    from flask import jsonify
    if request.path.startswith("/api/") or "/api/" in request.path or request.headers.get("X-Console-Pi") == "fetch" or "application/json" in (request.headers.get("Accept") or ""):
        return jsonify({"ok": False, "loi": thong_diep}), 403
    try:
        from ui.layout import render_page
        return Response(render_page('<div class="msg err">%s</div>' % thong_diep, title="Không có quyền"), status=403, mimetype="text/html")
    except Exception:
        return Response(thong_diep, status=403, mimetype="text/plain")


def local_bypass_enabled():
    """
    Co cho phep man hinh gan tren Pi vao thang khong can dang nhap?
    Doi thanh false trong /opt/console-pi/config.json neu muon that chat.
    """
    try:
        import json
        with open(_DD.FILE_CONFIG) as f:
            return bool(json.load(f).get("local_screen_no_login", True))
    except Exception:
        return True


def _linux_quan_tri(ten):
    """root hoac thanh vien nhom sudo/wheel/admin that cua he dieu hanh. Loi tra nhom (NSS/LDAP) BAY RA: cong quyen fail-closed, ve menu bat loi roi an muc."""
    from consolesystem.core import nguoidung as _nd
    return _nd.linux_quan_tri(ten)


def _tinh_nguoi_hien_tai():
    """2.0.10: danh tinh + quyen cua yeu cau dang xu ly. None = chua dang nhap. {"hong": True} = phien khong con hop le (bi chan/xoa/doi mat khau/dat lai MFA/kho mat).
    Dict hop le: ten, uid (None = tai khoan he thong chua co ban ghi), nc (core.phan_quyen.NguCanh), cuc_bo, cai_mfa (phai cai MFA truoc khi dung tiep)."""
    from consolesystem.core import nguoidung as _nd
    from consolesystem.core import phan_quyen as _pq
    ten = session.get("user")
    if not ten:
        if _is_local_screen():
            return {"ten": "", "uid": None, "nc": _pq.ngu_canh_cuc_bo(), "cuc_bo": True, "cai_mfa": False}
        return None
    return _nguoi_tu_phien(ten, session.get("uid"), session.get("ver"), session.get("mfa_ok"))


THONG_BAO_LOGIN = {"wazuh-xong": "Wazuh đã cài đặt xong. Console vừa đăng xuất để áp dụng, hãy đăng nhập lại rồi mở mục Wazuh trong menu.",
                   "camera-xong": "Camera đã cài đặt xong. Console vừa đăng xuất để áp dụng, hãy đăng nhập lại rồi mở mục Camera trong menu.",
                   "zabbix-xong": "Zabbix đã cài đặt xong. Console vừa đăng xuất để áp dụng, hãy đăng nhập lại rồi mở mục Zabbix trong menu."}


DICH_DICH_VU = ("/wazuh-vao", "/camera", "/zabbix")          # CHI ba duong nay (khong nhan URL tu do: chong open redirect)
THONG_BAO_HTTPS = "Wazuh, Camera và Zabbix cần kết nối https, đăng nhập lại một lần."


def _dich_dv(v):
    return v if v in DICH_DICH_VU else None


def ket_thuc_phien(ly_do):
    """Dang xuat phien nay (thu hoi ca cookie Wazuh), sang trang dang nhap kem thong bao CO SAN (khoa trong THONG_BAO_LOGIN)."""
    from ui.errlog import ghi_thao_tac
    ghi_thao_tac("Đăng xuất", ly_do)
    _thu_hoi_phien_wazuh()
    session.clear()
    return redirect("/login?tb=" + ly_do)


def _thu_hoi_phien_wazuh():
    """Dang xuat/doi phien Console: cookie Wazuh (ten phu) gan phien nay vo hieu NGAY; hinh camera dang mo tu may do bi cat. Loi kho khong chan dang xuat nhung duoc ghi nhat ky."""
    sid = session.get("wz_sid")
    if sid:
        try:
            from consolesystem.core import wazuh_phien as _wp
            _wp.thu_hoi_sid(sid)
        except Exception as e:        # noqa: BLE001
            _bo_qua(e, "wazuh.thu_hoi_phien")
    if session.get("user"):
        from consolesystem.core import chongdoan as _cd
        from consolesystem.core import frigate as _fg
        _fg.khi_dang_xuat(_cd.ip_khach(request.remote_addr, request.headers))
        from consolesystem.core import zabbix_quyen as _zq
        _zq.khi_dang_xuat(_cd.ip_khach(request.remote_addr, request.headers))


def _nguoi_tu_phien(ten, uid, ver, mfa_ok):
    """Nguoi dung THAT theo (ten, uid, ver, mfa_ok) cua mot phien (cookie Console, hoac phien chuyen sang Wazuh): kiem lai ban ghi MOI LAN nen khoa/doi mat khau/doi MFA co hieu luc ngay."""
    from consolesystem.core import nguoidung as _nd
    from consolesystem.core import phan_quyen as _pq
    d = _nd.doc()
    rec = None
    if uid:
        rec = d["nguoi_dung"].get(uid)
        if not rec or rec["trang_thai"] != "hoat_dong" or rec["ver"] != ver or (rec["mfa"]["da_cai"] and not mfa_ok):
            return {"hong": True}
    else:
        uid, rec = _nd.tim_theo_ten(ten, d)
        if rec and (rec["trang_thai"] != "hoat_dong" or rec["mfa"]["da_cai"] or rec["mfa"]["bat_buoc"]):
            return {"hong": True}                     # phien cu 2.0.9 (khong co uid/ver) khong the thay buoc MFA: dang nhap lai qua luong moi
    nang = (rec is None or rec["loai"] == "linux") and _linux_quan_tri(ten)
    if rec:
        nc = _pq.ngu_canh_tu_doc(d, uid, them_super=nang)
    else:
        nc = _pq.NguCanh(True) if nang else _pq.NguCanh()      # tai khoan he thong chua co ban ghi: root/sudo = Super Admin ao, nguoi khac khong co quyen
    return {"ten": ten, "uid": uid if rec else None, "nc": nc, "cuc_bo": False, "cai_mfa": bool(rec and _nd.can_cai_mfa(rec)), "mfa_da_cai": bool(rec and rec["mfa"]["da_cai"])}      # khong dua vao mfa_ok: phien tao truoc khi nang cap (mfa_ok=True) cua root chua cai MFA van bi dan vao cai


def nguoi_hien_tai():
    """Nhu _tinh_nguoi_hien_tai nhung tinh MOT lan / request (flask.g). Loi bay ra (khong nho)."""
    from flask import g
    if "_cs_nguoi" in g.__dict__:
        return g._cs_nguoi
    kq = _tinh_nguoi_hien_tai()
    g._cs_nguoi = kq
    return kq


def la_quan_tri(user=None):
    """SUPER ADMIN: ban ghi super_admin dang hoat dong, hoac root/sudo that cua he dieu hanh (tai khoan he thong). Khong tham so = nguoi dang goi; man hinh cuc bo KHONG tinh.
    Co tham so `user` = theo TEN (khong xet MFA/phien)."""
    from flask import has_request_context
    if user is None:
        if not has_request_context():
            return False
        n = nguoi_hien_tai()
        return bool(n and not n.get("hong") and n["nc"] is not None and n["nc"].super_admin)
    from consolesystem.core import nguoidung as _nd
    uid, rec = _nd.tim_theo_ten(user)
    if rec:
        return rec["trang_thai"] == "hoat_dong" and (rec["super_admin"] or (rec["loai"] == "linux" and _linux_quan_tri(rec["ten"])))
    return _linux_quan_tri(user)


def la_quan_tri_menu():
    """Dung de VE MENU: loi bat ky khi tra nhom (NSS/LDAP) -> False (an muc, trang van hien thi). Cong quyen KHONG dung ham nay (van fail-closed)."""
    try:
        return bool(la_quan_tri())
    except Exception:
        return False


_MAU_ARG_SERIAL = _re.compile(r"serial-tty(USB|ACM)[0-9]+")
_MAU_ARG_SSH = _re.compile(r"(ssh|xem)-[0-9a-f]{16}")


def _ve_phien_hop_le(n, uri):
    """Cong /term-phien: moi `arg` phai la (a) `local` (da duoc cong quyen gioi han Super Admin), (b) cong serial (cong quyen da kiem o tick), (c) ve 'v<16hex>' cua phien
    THUOC nguoi dang vao (che 'ro' chi Super Admin), (d) ma 'ssh-/xem-' cua tinh nang /ssh gan voi dung nguoi dung. Mac dinh TU CHOI (ma thiet bi tran khong con hop le)."""
    from urllib.parse import parse_qs

    from consolesystem.core import phan_quyen as _pq
    from consolesystem.core import phien_co_chu as _pv
    duong, query, _lat = _pq.RB.chuan_uri(uri)
    if _pq.RB._khop(duong, "/uem-vnc-ws"):
        # 2.0.11 T-1: ma phien Remote Desktop (dang ky o core/ws_cau kem chu) chi dung duoc boi CHINH nguoi tao. Ma VNC cu (khong dang ky) giu co che cu.
        from consolesystem.core import ws_cau as _ws
        chu_tok = _ws.chu_cua(duong.rstrip("/").rsplit("/", 1)[-1])
        if chu_tok is not None and chu_tok != chu_phien(n):
            return False, "ma-rdp-khong-thuoc-nguoi-vao"
        return True, ""
    if not _pq.RB._khop(duong, "/term-phien"):
        return True, ""
    if ";" in query:
        return False, "query-la"                              # lws tach ca o ';' con parse_qs thi khong
    args = parse_qs(query, keep_blank_values=True).get("arg", [])
    if not args:
        return True, ""
    if len(args) != 1:
        return False, "nhieu-arg"                             # ttyd dua MOI arg cho phien-mo.sh nhung script chi dung $1: chi chap nhan dung 1 arg                                       # ttyd tai trang/tai nguyen tinh (chua mo phien); ket noi phien that luon kem ?arg=
    chu = chu_phien(n)
    for a in args:
        if a == "local" or _MAU_ARG_SERIAL.fullmatch(a):
            continue
        if _pv.MAU_VE.fullmatch(a):
            p = _pv.tra_ve(a)
            if not p or not chu or p["chu"] != chu:
                return False, "ve-phien-khong-thuoc-ban"
            if p.get("che") == "ro" and not n["nc"].super_admin:
                return False, "ve-xem-chi-super-admin"
            continue
        if _MAU_ARG_SSH.fullmatch(a):
            p = _pv.tra_ma_ssh(a)
            nguoi = (p or {}).get("cho") if (p or {}).get("chi_xem") else (p or {}).get("chu")
            if not p or nguoi != n.get("ten"):
                return False, "ma-ssh-khong-thuoc-ban"
            if p.get("chi_xem") and not n["nc"].super_admin:
                return False, "ma-xem-chi-super-admin"     # L6: ma xem cap truoc khi bi ha quyen cung het hieu luc
            continue
        return False, "ma-phien-khong-hop-le"
    return True, ""


_MAU_TERM_CONSOLE = _re.compile(r"/term-console/(tty(?:USB|ACM)[0-9]+)(?:/.*)?")


def ten_hien_nguoi(n):
    """Ten hien cho nguoi khac thay ('man hinh cuc bo' khi kiosk khong dang nhap)."""
    return (n.get("ten") or "") or "màn hình cục bộ"


def _cong_serial_hop_le(n, uri):
    """Khoa cong console (core/khoa_serial): /term-console/<cong> va /term-phien/?arg=serial-<cong> CHI cho nguoi giu cong (nguoi dau tien xin duoc thi giu).
    Ly do 'serial-dang-dung' luon bi chan, ke ca khi CONSOLE_RBAC_GHI_NHAN=1 (day la quyen rieng tu, khong phai phan quyen)."""
    from urllib.parse import parse_qs, unquote

    from consolesystem.core import khoa_serial as _ks
    from consolesystem.core import phan_quyen as _pq
    duong, query, lat = _pq.RB.chuan_uri(uri)
    duong = "/" + duong.lstrip("/")                 # nginx gop '//' dau duong dan; chuan_uri giu nguyen -> '//term-console/..' khong duoc lot khoi khoa
    dev = None
    if _pq.RB._khop(duong, "/term-console"):
        m = _MAU_TERM_CONSOLE.fullmatch(duong)
        if not m:
            return False, "cong-serial-la"
        dev = m.group(1)
    elif _pq.RB._khop(duong, "/term-phien"):
        args = parse_qs(query, keep_blank_values=True).get("arg", [])
        if len(args) > 1 or ";" in query:                 # ttyd chi dua $1 cho phien-mo.sh nhung gom MOI arg: khong the khoa het -> tu choi (nguoi that chi gui 1 arg)
            return False, "cong-serial-la"
        if args and _MAU_ARG_SERIAL.fullmatch(args[0]):
            dev = args[0][len("serial-"):]
        elif "serial-" in unquote(unquote(query)).lower():   # '%26', '%3d'...: parse_qs va lws co the tach khac nhau -> khong chac = tu choi
            return False, "cong-serial-la"
    if dev is None:
        low = (uri or "").lower()
        return (False, "cong-serial-la") if lat and ("term-console" in low or "serial-" in low) else (True, "")
    chu = chu_phien(n)
    ok, giu = _ks.chiem(dev, chu, ten_hien_nguoi(n))
    return (True, "") if ok else (False, "serial-dang-dung")


def chu_phien(n):
    """Id CHU cua phien/thiet bi (2.0.10 GD6): uid; 'cuc-bo' cho man hinh cuc bo tren Pi (khong dang nhap); 'ao-<ten>' cho tai khoan he thong chua co ban ghi. None neu khong xac dinh."""
    import re
    if not n or n.get("hong"):
        return None
    if n.get("uid"):
        return n["uid"]
    if n.get("cuc_bo"):
        return "cuc-bo"
    ten = re.sub(r"[^a-z0-9]", "", (n.get("ten") or "").lower())[:30]
    return "ao-" + ten if ten else None


def nguoi_cho_menu():
    """NguCanh de loc menu (None neu khong xac dinh duoc: menu chi con muc ai cung thay). Bat moi loi."""
    try:
        n = nguoi_hien_tai()
        return n["nc"] if n and not n.get("hong") else None
    except Exception:
        return None


def _is_local_screen():
    """
    Man hinh cam ung gan tren Pi duoc vao thang khong can dang nhap - go mat
    khau tren man hinh cam ung rat bat tien.

    Danh doi ve bao mat chap nhan duoc: ai cham duoc vao man hinh nay thi da
    dung TRUOC MAT thiet bi, luc do ho rut duoc ca the nho ra doc, tuc la da
    toan quyen roi. Truy cap TU MANG van phai dang nhap binh thuong.

    ---------------------------------------------------------------------
    LO HONG DA SUA (nghiem trong)
    ---------------------------------------------------------------------
    Truoc day dieu kien la `request.remote_addr in ("127.0.0.1", "::1")`.

    Sai o cho: cloudflared chay NGAY TREN Pi va cung goi vao 127.0.0.1:80.
    Nen MOI NGUOI di qua duong ham Cloudflare deu duoc cham nham la man hinh
    tai cho, va vao thang dashboard + terminal quyen root KHONG CAN MAT KHAU.
    Da kiem chung that: goi tu 127.0.0.1 kem X-Forwarded-For tra ve 200 thay
    vi 302. Bat ky ai biet ten mien deu chiem duoc thiet bi.

    Cach vas: khong tin dia chi IP nua, vi tren cung mot may thi trinh duyet
    kiosk va cloudflared khong the phan biet bang IP. Thay vao do dua vao
    CONG ma request di vao:
      - cong 80   : duong cong cong (LAN / WiFi / Cloudflare) -> phai dang nhap
      - cong 8880 : chi lang nghe loopback, danh rieng cho trinh duyet kiosk
    nginx dat header X-ConsolePi-Local=1 CHI o cong 8880, va GHI DE header do
    (thanh rong) o cong 80 - nen nguoi ngoai co tu gui cung vo tac dung.
    """
    if not local_bypass_enabled():
        return False
    return request.headers.get("X-ConsolePi-Local") == "1"


def _mang_cuc_bo():
    """Cac mang IPv4 cua chinh may nay (de nhan ra khach PXE trong cung mang, ke ca khi mang dung
    dai IP cong khai). Nho 30 giay - ham nay duoc goi moi lan may khach tai 1 file."""
    import json
    import subprocess
    import time
    c = _mang_cuc_bo.__dict__
    if time.time() - c.get("luc", 0) < 30:
        return c.get("ds", [])
    ds = []
    try:
        ra = subprocess.run(["ip", "-j", "-4", "addr"], capture_output=True, text=True, timeout=3).stdout
        for nic in json.loads(ra or "[]"):
            for a in nic.get("addr_info", []):
                if a.get("local") and a.get("prefixlen") is not None:
                    ds.append(ipaddress.ip_network(f"{a['local']}/{a['prefixlen']}", strict=False))
    except Exception:
        ds = []
    c["luc"], c["ds"] = time.time(), ds
    return ds


def _khach_trong_mang_noi_bo():
    """
    True khi request den TRUC TIEP tu 1 may trong mang noi bo (khach PXE / may vua cai xong).

    Vi sao can: /deployos/pxeboot/* va /api/tiendo/* khong can dang nhap (may dang boot chua co gi de
    dang nhap), ma file kich ban co chua mat khau Administrator. Truoc day chi can PXE dang bat la AI toi
    duoc cong 80 cung tai duoc - ke ca nguoi di qua duong ham Cloudflare (cloudflared goi tu 127.0.0.1).
    Nay tu choi khi:
      - co dau vet cua Cloudflare/proxy (CF-Connecting-IP, CF-Ray, X-Forwarded-For nhieu hon 1 phan tu -
        nginx chi them 1 phan tu la dia chi nguoi goi);
      - dia chi nguoi goi khong thuoc mang rieng/loopback/link-local VA khong cung mang voi cong nao cua Pi.
    """
    h = request.headers
    if h.get("CF-Connecting-IP") or h.get("CF-Ray") or h.get("CF-Visitor"):
        return False
    xff = [x for x in (h.get("X-Forwarded-For") or "").split(",") if x.strip()]
    if len(xff) > 1:
        return False
    try:
        ip = ipaddress.ip_address((h.get("X-Real-IP") or request.remote_addr or "").strip())
    except ValueError:
        return False
    if ip.is_private or ip.is_loopback or ip.is_link_local:
        return True
    return any(ip in n for n in _mang_cuc_bo() if n.version == ip.version)


def _pxe_boot_cong_khai():
    """
    Duong /deployos/pxeboot/<file> phai KHONG can dang nhap - may dang boot
    qua mang (PC hong dang duoc cai lai) chua co gi de dang nhap ca luc do.

    An toan: CHI mo khi tinh nang PXE dang that su duoc bat (kiem tra qua
    ui.pxe.dang_bat() - doc file co/khong /run/console-pi-pxe.flag), va
    route pxe.py tu no cung kiem tra lai lan nua + gioi han duoi file +
    chi phuc vu dung BOOT_DIR - hai lop kiem tra doc lap. Giong het mo hinh
    rui ro cua TFTP/AP dnsmasq da co san (mac dinh tat, chi bat khi nguoi
    dung chu dong yeu cau, khong xac thuc vi thiet bi dau xa chua dang nhap
    duoc), khong phai mo rong dien rui ro moi.
    """
    if not request.path.startswith("/deployos/pxeboot/"):
        return False
    if not _khach_trong_mang_noi_bo():
        return False
    try:
        return _DD.pxe_dang_bat()
    except Exception:
        return False


def _tk_tai_cong_khai():
    """
    /tk/tai/<token>/<ten>: may Windows dich (dang duoc Trien khai phan mem cai dat) tu tai goi cai ve - no khong co tai
    khoan dashboard. An toan vi: (1) token ngau nhien 128 bit do tien trinh trien khai tao cho DUNG file do, het han
    sau 2 gio; (2) chi cho client o mang noi bo (IP rieng); (3) khong liet ke duoc gi, doan token la khong kha thi.
    """
    if not request.path.startswith("/tk/tai/"):
        return False
    if not _khach_trong_mang_noi_bo():
        return False
    try:
        _, _, _, tok, ten = request.path.split("/", 4)
        return _TT.tra_token(tok, ten) is not None
    except Exception:
        return False


def _uem_agent_cong_khai():
    """
    /uem/agent/*: agent Windows (Quan ly may tram) tu bao nhip / nhan viec / tra ket qua - khong co tai khoan dashboard.
    An toan vi: (1) chi nhan tu mang noi bo, khong qua Cloudflare/proxy (cung kiem tra voi /tk/tai); (2) MOI duong deu tu doi
    token rieng cua tung may (256 bit, chi luu ma bam, compare_digest) trong ui/uem_agent_trang.py - sai token tra 403.
    """
    return request.path.startswith("/uem/agent/") and _khach_trong_mang_noi_bo()


def _bao_tien_trinh_cong_khai():
    """
    /api/tiendo/* phai KHONG can dang nhap: may vua duoc cai xong tu bao
    tien trinh ve (xem ui/tiendo.py) - no la may Windows moi tinh, khong
    co tai khoan nao cua dashboard de dang nhap.

    Vi sao chap nhan duoc:
      - CHI cho POST ghi tien trinh, KHONG doc duoc bat ky du lieu nao cua
        Pi qua duong nay (cac route deu tra ve {"ok": true}).
      - CHI mo khi PXE dang bat, tuc la dang trong mot dot trien khai that
        su - het dot thi tat PXE la duong nay dong lai.
      - Du lieu ghi vao bi cat ngan (ten may 64 ky tu, toi da 60 buoc) nen
        khong the nhoi cho day dia.
    Rieng /api/tiendo/data (doc, de trang tu lam moi) KHONG nam trong day -
    van phai dang nhap nhu moi trang khac.
    """
    if not request.path.startswith("/api/tiendo/"):
        return False
    if request.path == "/api/tiendo/data":
        return False
    if not _khach_trong_mang_noi_bo():
        return False
    try:
        return _DD.pxe_dang_bat()
    except Exception:
        return False


LOGIN_TEMPLATE = _taisan.doc("web/auth.LOGIN_TEMPLATE.html")
MFA_TEMPLATE = _taisan.doc("web/auth.MFA_TEMPLATE.html")
_DUOC_PHEP_KHI_CHUA_CAI_MFA = ("/tai-khoan", "/logout", "/login", "/thuong-hieu", "/favicon.ico", "/static")


GHI_MOC_GIAY = 60              # ghi moc hoat dong toi da 1 lan/phut (khong viet lai cookie moi yeu cau)
NHAN_ROI_GIAY = 8 * 3600       # 2.0.15: khong thao tac 8 gio thi het phien (tran tuyet doi van 7 ngay o permanent_session_lifetime)


def _la_thao_tac_that():
    """Thao tac cua nguoi dung (bam lien ket, gui bieu mau, chuyen trang kieu SPA). Poll/tu lam moi chay nen (fetch Accept */*) thi KHONG tinh."""
    return request.method != "GET" or bool(request.headers.get("X-CS-Nav")) or "text/html" in request.headers.get("Accept", "")


def _qua_han_nhan_roi():
    """Chi DOC: phien da bo khong qua 8 gio? Phien cu chua co moc: coi nhu vua hoat dong (khong da ai ra hang loat khi nang cap)."""
    import time as _t
    truoc = session.get("hoat_dong")
    return isinstance(truoc, (int, float)) and _t.time() - truoc > NHAN_ROI_GIAY


def _het_nhan_roi():
    """True = phien da bo khong 8 gio (da xoa phien)."""
    import time as _t
    bay_gio, truoc = _t.time(), session.get("hoat_dong")
    if _qua_han_nhan_roi():
        _thu_hoi_phien_wazuh()
        session.clear()
        return True
    if not isinstance(truoc, (int, float)) or (_la_thao_tac_that() and bay_gio - truoc > GHI_MOC_GIAY):
        session["hoat_dong"] = bay_gio                    # ghi toi da 1 lan/phut: khong viet lai cookie moi yeu cau
        if session.get("wz_sid"):                         # cookie Wazuh (ten phu) song theo phien Console: cung moc nhan roi
            try:
                from consolesystem.core import wazuh_phien as _wp
                _wp.ghi_hoat_dong(session["wz_sid"], bay_gio)
            except Exception as e:        # noqa: BLE001 - loi kho chi lam cookie Wazuh het som (an toan), khong chan Console
                _bo_qua(e, "wazuh.ghi_hoat_dong")
    return False


def _hoan_tat_phien(uid, ten=None, rec=None, dich=None):
    """Tao phien Flask moi {user, uid, ver, mfa_ok} (uid=None: tai khoan he thong chua co ban ghi). Tra redirect: /tai-khoan/cai-mfa neu phai cai MFA, nguoc lai '/'."""
    from consolesystem.core import nguoidung as _nd
    from ui.errlog import ghi_thao_tac
    _thu_hoi_phien_wazuh()
    session.clear()
    session.permanent = True
    session["hoat_dong"] = __import__("time").time()
    session["xac_thuc_luc"] = __import__("time").time()      # 2.0.15: moc xac thuc de trang Console may khach doi nhap lai ma 2 lop sau 30 phut
    if uid:
        rec = _nd.doc()["nguoi_dung"][uid]
        session.update(user=rec["ten"], uid=uid, ver=rec["ver"], mfa_ok=not _nd.can_cai_mfa(rec))
        _nd.ghi_dang_nhap(uid)
        ghi_thao_tac("Đăng nhập thành công", nguoi=rec["ten"])
        return redirect("/tai-khoan/cai-mfa" if _nd.can_cai_mfa(rec) else dich or "/")
    session["user"] = ten
    ghi_thao_tac("Đăng nhập thành công", nguoi=ten)
    return redirect(dich or "/")


def _bat_dau_phien(username, dich=None):
    """Sau khi MAT KHAU DUNG: quyet buoc tiep. Tra redirect (vao thang / sang buoc MFA) hoac chuoi thong bao tu choi.
    Tai khoan he thong chua co ban ghi: chi root/sudo duoc vao (tu tao ban ghi goc de co uid); nguoi khac chua duoc cap quyen -> tu choi (2.0.9 cho vao roi 403 het)."""
    import time as _t

    from consolesystem.core import nguoidung as _nd
    uid, rec = _nd.tim_theo_ten(username)
    if rec is None:
        try:
            la_qt = _linux_quan_tri(username)
        except Exception as _loi:
            _bo_qua(_loi)
            return "Không kiểm tra được quyền của tài khoản lúc này, thử lại sau."
        if not la_qt:
            return "Tài khoản này chưa được cấp quyền. Nhờ quản trị thêm vào Quản lý người dùng."
        try:
            _nd.khoi_tao_mac_dinh()
            uid = _nd.tao_user(username, "linux", mfa_bat_buoc=True, goc=True, super_admin=True)
        except Exception as _loi:           # kho hong/ghi loi: KHONG cho root/sudo vao thang khong 2 lop (cuu ho tai may: nguoidung-cuu-ho.py --ve-mac-dinh)
            _bo_qua(_loi)
            return "Kho người dùng đang lỗi nên chưa tạo được hồ sơ xác thực hai lớp cho tài khoản quản trị, đăng nhập bị từ chối. Cần xử lý tại máy: nguoidung-cuu-ho.py --ve-mac-dinh."
        rec = _nd.doc()["nguoi_dung"][uid]
    if rec["trang_thai"] != "hoat_dong":
        return "Sai tài khoản hoặc mật khẩu."
    if rec["mfa"]["da_cai"]:
        session.clear()
        session["cho_mfa"] = {"uid": uid, "ten": rec["ten"], "het": _t.time() + 300, "dich": dich}
        return redirect("/login/mfa")
    return _hoan_tat_phien(uid, dich=dich)


def register_auth(app):
    """Gan co che dang nhap vao app Flask."""
    app.secret_key = get_or_create_secret()
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.permanent_session_lifetime = __import__("datetime").timedelta(days=7)
    from consolesystem.web import header_bao_mat as _hbm
    _hbm.dang_ky(app)               # 2.0.15: header bao mat + cookie phien Secure rieng cho https (http giu cookie cu)
    from consolesystem.web import chi_xem as _chi_xem
    _chi_xem.dang_ky(app)           # 2.0.11: nut/bieu mau ghi mo di khi nguoi dung chi co muc Chi xem (lop giao dien; backend van la chot chinh)

    @app.before_request
    def _require_login():
        if request.path in PUBLIC_PATHS:
            return None
        # Tep boot PXE co mat khau: ke ca da dang nhap cung chi phat cho may trong mang noi bo.
        if request.path.startswith("/deployos/pxeboot/") and not _khach_trong_mang_noi_bo():
            abort(404)
        if session.get("user"):
            if _het_nhan_roi():
                return redirect("/login")
            try:
                n = nguoi_hien_tai()      # 2.0.10: phien phai CON HIEU LUC (user khong bi chan/xoa, ver khop, MFA da qua) - Chan/xoa/doi mat khau/dat lai MFA co hieu luc ngay
            except Exception as e:        # loi xac dinh nguoi dung (NSS/LDAP...): FAIL-CLOSED 403, khong 500
                print("[phan-quyen] loi xac dinh nguoi dung: %s" % type(e).__name__, flush=True)
                return _tu_choi_rbac("Hệ thống kiểm quyền gặp lỗi tạm thời, thao tác bị chặn để an toàn.") if _rbac_dang_chan_an_toan() else None
            if n and n.get("hong"):
                session.clear()
                return redirect("/login")
            if n and n.get("cai_mfa") and not request.path.startswith(_DUOC_PHEP_KHI_CHUA_CAI_MFA):
                return redirect("/tai-khoan/cai-mfa")       # MFA bat buoc chua cai: khong dung duoc gi khac
            return None
        if _is_local_screen():
            return None          # man hinh gan trren Pi - xem muc dich o duoi
        if _pxe_boot_cong_khai():
            return None          # may dang boot qua PXE - xem muc dich o duoi
        if _bao_tien_trinh_cong_khai():
            return None          # may vua cai xong bao tien trinh - xem duoi
        if _tk_tai_cong_khai():
            return None          # may dich tai goi cai (Trien khai phan mem) - xem duoi
        if _uem_agent_cong_khai():
            return None          # agent Windows cua Quan ly may tram - xem muc dich o duoi

        return redirect("/login?vao=" + request.path if request.path in DICH_DICH_VU else "/login")      # tu http sang https: dang nhap xong ve dung trang dich vu

    @app.before_request
    def _phan_quyen_kiem_quyen():
        """PHAN QUYEN 2.0.10: MOT diem quyet dinh (core/phan_quyen.quyet_dinh) cho moi yeu cau da dang nhap hoac tu man hinh cuc bo. FAIL-CLOSED: loi luc kiem quyen = 403,
        chi che do ghi nhan (CONSOLE_RBAC_GHI_NHAN=1, cuu ho) moi cho qua - va che do do KHONG bo qua dang nhap/MFA. Loi vao cong khai co dieu kien (PXE, agent...) nam trong CONG_KHAI."""
        if request.path in PUBLIC_PATHS or request.endpoint == "static":
            return None
        try:
            from consolesystem.core import phan_quyen as _pq
            n = nguoi_hien_tai()
            if n is None or n.get("hong"):
                return None                    # chua dang nhap: _require_login lo
            ghi = request.method in ("POST", "PUT", "PATCH", "DELETE")
            ok, ly = _pq.quyet_dinh(n["nc"], request.method, request.path, lambda k: (request.form.get(k) if ghi else request.args.get(k)) or "")
        except Exception as e:
            # FAIL-CLOSED (R1 2.0.8, giu nguyen): loi trong luc kiem quyen KHONG duoc dan den cho qua
            print("[phan-quyen] loi kiem quyen: %s" % type(e).__name__, flush=True)
            if _rbac_dang_chan_an_toan():
                return _tu_choi_rbac("Hệ thống kiểm quyền gặp lỗi tạm thời, thao tác bị chặn để an toàn.")
            return None
        if ok:
            return None
        _pq.ghi_tu_choi(n["ten"], request.method, request.path, ly)
        if not _pq.dang_chan():
            return None
        return _tu_choi_rbac("Bạn không có quyền thực hiện thao tác này (%s). Nhờ quản trị cấp quyền ở Quản lý người dùng." % ly)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        error = ""
        username = ""
        if request.method == "POST":
            username = (request.form.get("username") or "").strip()
            password = request.form.get("password") or ""
            ok, msg = check_login(username, password)
            from ui.errlog import ghi_thao_tac
            if ok:
                kq = _bat_dau_phien(username, _dich_dv(request.args.get("vao")))
                if isinstance(kq, str):                 # thong bao tu choi (chua duoc cap quyen...)
                    ghi_thao_tac("Đăng nhập bị từ chối", f"tên: {username[:40]}: {kq}", nguoi="-")
                    error = kq
                else:
                    return kq
            else:
                # Chi ghi TEN dang nhap da thu, KHONG BAO GIO ghi mat khau
                ghi_thao_tac("Đăng nhập THẤT BẠI", f"tên thử: {username[:40]}", nguoi="-")
                error = msg
        from ui.gioithieu import dau_an_an
        return render_template_string(LOGIN_TEMPLATE, error=error, thong_bao=THONG_BAO_LOGIN.get(request.args.get("tb"), "") or (THONG_BAO_HTTPS if _dich_dv(request.args.get("vao")) else ""), username=username, dau_an=dau_an_an())

    @app.route("/login/mfa", methods=["GET", "POST"])
    def login_mfa():
        """Buoc 2 cua dang nhap: nhap ma TOTP (sau khi mat khau da dung). Sai nhieu lan -> khoa tam (core/nguoidung.kiem_ma_mfa qua chongdoan)."""
        import time as _t
        cho = session.get("cho_mfa") or {}
        if not cho or cho.get("het", 0) < _t.time():
            session.pop("cho_mfa", None)
            return redirect("/login")
        error = ""
        if request.method == "POST":
            from consolesystem.core import chongdoan as _cd
            from consolesystem.core import nguoidung as _nd
            try:
                ip = _cd.ip_khach(request.remote_addr, request.headers)
                if _nd.kiem_ma_mfa(cho["uid"], request.form.get("ma") or "", ip):
                    session.pop("cho_mfa", None)
                    return _hoan_tat_phien(cho["uid"], dich=_dich_dv(cho.get("dich")))
                error = "Mã không đúng. Kiểm tra giờ trên điện thoại và máy (lệch giờ làm mã sai)."
            except _nd.LoiNguoiDung as e:
                error = str(e)
        return render_template_string(MFA_TEMPLATE, error=error, ten=cho.get("ten", ""))

    @app.route("/logout")
    def logout():
        from ui.errlog import ghi_thao_tac
        if session.get("user"):
            ghi_thao_tac("Đăng xuất")
        _thu_hoi_phien_wazuh()
        session.clear()
        return redirect("/login")

    @app.route("/healthz")
    def healthz():
        """
        LOI THAT DA GAP khi lam man hinh cho cua kiosk
        (scripts/kiosk-loading.html): trang do dung fetch() che do "no-cors"
        de kiem tra dashboard san sang - nhung che do nay KHONG DOC DUOC ma
        trang thai that su (response "opaque"), nen khi nginx da chay
        nhung Flask (backend that su) CHUA XONG (nginx tra ve 502), fetch()
        van resolve() BINH THUONG y het luc thanh cong that - trang cho
        tuong nham la da xong va chuyen trang som, van thay trang loi y het
        truoc khi sua.

        Sua: route nay tra CORS header rieng (chi minh no) de trang
        kiosk-loading.html doc duoc bang fetch() CHE DO THUONG (khong phai
        no-cors) va kiem tra dung response.ok - phan biet duoc 200 that su
        (Flask da song) voi 502/503 (nginx song nhung Flask chua xong).
        An toan de mo CORS o day vi noi dung tra ve khong co gi nhay cam
        (chi {"ok": true}), va route nay von da mien dang nhap
        (PUBLIC_PATHS) tu truoc.
        """
        from flask import jsonify
        from flask import request as _rq
        kq = {"ok": True}
        # Bo nang cap (cung may) can biet BAN DANG CHAY that su de xac nhan nang cap xong; chi tra cho truy cap tu chinh may (loopback)
        if _rq.remote_addr in ("127.0.0.1", "::1") and not _rq.headers.get("X-Forwarded-For") and not _rq.headers.get("X-Real-IP"):    # nginx luon them X-Real-IP
            try:
                kq["phien_ban"] = open(_DD.FILE_VERSION, encoding="utf-8").read().strip()
            except OSError:
                pass
        resp = jsonify(kq)
        resp.headers["Access-Control-Allow-Origin"] = "*"
        return resp

    @app.route("/_auth")
    def nginx_auth_check():
        """
        nginx goi vao day truoc khi cho vao cac duong dan terminal.
        Tra 200 = duoc phep, 401 = chua dang nhap (nginx se chuyen ve /login).

        Nho vay terminal dung CHUNG phien dang nhap cua dashboard, khong can
        mat khau rieng nua.
        """
        # Chi DOC moc hoat_dong (subrequest khong lam moi duoc cookie): terminal dang go khong bi dut vi trang terminal gui nhip /tai-khoan/api/nhip khi co phim/chuot that.
        if session.get("user") and _qua_han_nhan_roi():
            return "", 401
        try:
            n = nguoi_hien_tai()
        except Exception as e:
            print("[phan-quyen] loi xac dinh nguoi dung cong vao: %s" % type(e).__name__, flush=True)
            return ("", 403) if _rbac_dang_chan_an_toan() else ("", 200)
        if n is None or n.get("hong"):
            return "", 401
        if n.get("cai_mfa"):
            return "", 403                      # MFA bat buoc chua cai: khong vao terminal
        goc = request.headers.get("X-Original-URI", "")
        if goc:
            # Cong vao terminal / VNC di thang toi ttyd, khong qua route Flask -> kiem quyen o day BANG CUNG MOT HAM (core/phan_quyen)
            try:
                from consolesystem.core import phan_quyen as _pq
                ok, ly = _pq.quyet_dinh_uri(n["nc"], goc)
            except Exception as e:
                print("[phan-quyen] loi kiem quyen cong vao: %s" % type(e).__name__, flush=True)
                return ("", 403) if _rbac_dang_chan_an_toan() else ("", 200)     # fail-closed
            if ok:
                ok, ly = _ve_phien_hop_le(n, goc)           # 2.0.10 GD6: ve/ma phien PHAI thuoc ve nguoi dang vao (khong con la bearer token)
            if ok or not _pq.dang_chan():                   # che do chi-ghi-nhan: RBAC khong chan, nhung khoa cong van phai chay
                ok2, ly2 = _cong_serial_hop_le(n, goc)      # 2.0.14: cong console chi cho nguoi giu (khoa theo cong vat ly)
                if not ok2:
                    ok, ly = False, ly2
            if not ok:
                _pq.ghi_tu_choi(n["ten"], "GET", goc, ly)
                if ly in ("serial-dang-dung", "cong-serial-la") or _pq.dang_chan():
                    return "", 403
        return "", 200

    @app.route("/_auth-giamsat")
    def nginx_auth_giamsat():
        """nginx cong Giam sat (Uptime Kuma) hoi truoc MOI request: 200 vao, 401 chua dang nhap/het han 8 gio, 403 khong quyen hoac chua cai MFA, 503 Kuma chua thiet lap xong. Loi bat ky -> 403 (fail-closed)."""
        from consolesystem.core import giamsat as _gs
        if session.get("user") and _qua_han_nhan_roi():                 # nhu /_auth: chi doc moc hoat dong
            return "", 401
        try:
            return "", _gs.quyet_dinh_cong(nguoi_hien_tai())
        except Exception as e:        # noqa: BLE001 - kho nguoi dung/nhom he thong loi: khong bao gio mo cong
            print("[giam-sat] loi xac dinh quyen: %s" % type(e).__name__, flush=True)
            return "", 403

    @app.route("/_auth-wazuh")
    def nginx_auth_wazuh():
        """nginx (nguon rieng cua Wazuh) hoi truoc MOI request: 200 + X-CS-Wazuh-User/Roles (nginx chuyen thanh x-proxy-user/roles), 401, 403, 503. Loi bat ky -> 403 (fail-closed).
        Danh tinh: cookie phien Console (cung may khac cong: cookie toi duoc) HOAC, khong co, cookie rieng cua nguon Wazuh (ten phu/Cloudflare, do /_auth-wazuh-doi cap)
        -> ban ghi phien chuyen, duoc kiem quyen/khoa/doi mat khau/MFA THAT lai moi lan."""
        from consolesystem.core import wazuh as _wz
        from consolesystem.core import wazuh_phien as _wp
        if session.get("user") and _qua_han_nhan_roi():
            return "", 401
        try:
            n = nguoi_hien_tai()
            if n is None:
                ck, host = request.cookies.get(_wp.TEN_COOKIE), _wz.ten_phu_cua_host(request.headers.get("X-CS-Wz-Host"))
                r = _wp.tra_phien(ck, host, NHAN_ROI_GIAY) if ck and host else None
                n = _nguoi_tu_phien(r["ten"], r["uid"], r["ver"], r["mfa_ok"]) if r else None
            ma, ten, vt = _wz.quyet_dinh_cong(n)
        except Exception as e:        # noqa: BLE001 - kho nguoi dung hong: khong bao gio mo cong
            print("[wazuh] loi xac dinh quyen: %s" % type(e).__name__, flush=True)
            return "", 403
        return "", ma, ({"X-CS-Wazuh-User": ten, "X-CS-Wazuh-Roles": vt} if ma == 200 else {})

    @app.route("/_auth-frigate")
    def nginx_auth_frigate():
        """nginx (nguon Camera, cong 8447) hoi truoc MOI request, kem duong dan goc: 200 + X-CS-Fg-User/Role, 401, 403, 503. Loi bat ky -> 403 (fail-closed)."""
        from consolesystem.core import frigate as _fg
        if session.get("user") and _qua_han_nhan_roi():
            return "", 401
        try:
            ma, ten, vai = _fg.quyet_dinh_cong(nguoi_hien_tai(), request.headers.get("X-CS-Uri", "%"), request.headers.get("X-CS-Method", ""))
        except (OSError, ValueError):          # Frigate dang khoi dong lai / khong tra loi
            return "", 503
        except Exception as e:        # noqa: BLE001 - kho nguoi dung hong: khong bao gio mo cong
            print("[camera] loi xac dinh quyen: %s" % type(e).__name__, flush=True)
            return "", 403
        return "", ma, ({"X-CS-Fg-User": ten, "X-CS-Fg-Role": vai} if ma == 200 else {})

    @app.route("/_auth-zabbix")
    def nginx_auth_zabbix():
        """nginx (nguon Zabbix, cong 8448) hoi truoc MOI request: 200 + X-CS-Zb-User (cs-<ten>) + X-CS-Zb-Khop (1 = cookie Zabbix con lai la cua dung nguoi nay), 401, 403, 503. Loi bat ky -> 403 (fail-closed)."""
        from consolesystem.core import zabbix_quyen as _zq
        if session.get("user") and _qua_han_nhan_roi():
            return "", 401
        try:
            ma, ten, khop = _zq.quyet_dinh_cong(nguoi_hien_tai(), request.headers.get("X-CS-Zb-Cookie", "").partition("=")[2])          # dung cookie ma nginx se chuyen (khong doc Cookie goc)
        except Exception as e:        # noqa: BLE001 - kho nguoi dung hong: khong bao gio mo cong
            print("[zabbix] loi xac dinh quyen: %s" % type(e).__name__, flush=True)
            return "", 403
        return "", ma, ({"X-CS-Zb-User": ten, "X-CS-Zb-Khop": khop} if ma == 200 else {})

    @app.route("/_frigate-cau-hinh")
    def frigate_cau_hinh():
        """nginx chuyen /api/config cua Frigate vao day: tra cau hinh da bo moi camera nguoi nay khong duoc cap. Tu kiem lai phien + quyen (goi thang vao Console cung khong lo gi hon)."""
        from flask import jsonify

        from consolesystem.core import frigate as _fg
        if session.get("user") and _qua_han_nhan_roi():
            return "", 401
        try:
            ma, _, cams = _fg.camera_cho(nguoi_hien_tai())
            if ma != 200:
                return "", ma
            return jsonify(_fg.cau_hinh_da_loc(cams))
        except (OSError, ValueError):
            return "", 503
        except Exception as e:        # noqa: BLE001
            print("[camera] loi loc cau hinh: %s" % type(e).__name__, flush=True)
            return "", 403

    @app.route("/_auth-wazuh-doi")
    def nginx_auth_wazuh_doi():
        """nginx (nguon Wazuh, ten phu) doi MA chuyen phien (tham so `ma` trong URI goc, header X-CS-Wz-Uri; dung 1 lan, <= 60 giay) lay cookie rieng cua nguon Wazuh: 200 + X-CS-Wz-Cookie/X-CS-Wz-Giay, khac -> 403."""
        from consolesystem.core import wazuh_phien as _wp
        from consolesystem.core import wazuh as _wz
        m = _re.search(r"[?&]ma=([0-9a-f]{64})(?:&|$)", request.headers.get("X-CS-Wz-Uri", ""))
        try:
            host = _wz.ten_phu_cua_host(request.headers.get("X-CS-Wz-Host"))
            kq = _wp.doi_ma(m.group(1), host, NHAN_ROI_GIAY) if m and host else None
        except Exception as e:        # noqa: BLE001 - loi kho: tu choi
            print("[wazuh] loi doi ma chuyen phien: %s" % type(e).__name__, flush=True)
            return "", 403
        return ("", 200, {"X-CS-Wz-Cookie": kq[0], "X-CS-Wz-Giay": str(kq[1]), "Cache-Control": "no-store"}) if kq else ("", 403, {"Cache-Control": "no-store"})

    return app
