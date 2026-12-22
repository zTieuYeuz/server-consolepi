# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""QUAN LY NGUOI DUNG 2.0.10 (GD5): trang khung (giao dien giao diện) + API JSON /quan-ly-nguoi-dung/api/* theo 2.0.10/API-QUAN-LY.md. CHI Super Admin (cong quyen core/phan_quyen
da chan nguoi khac; moi handler kiem lai). Moi POST: token CSRF; xoa user / dat lai MFA / cap-ha Super Admin / dat mat khau nguoi khac: nhap lai mat khau cua nguoi thao tac
(`mat_khau_cua_toi`). Moi thay doi ghi nhat ky thao tac (ten nguoi lam + doi tuong, KHONG mat khau)."""
import os

from flask import jsonify, redirect, request

from consolesystem.core import chongdoan as CD
from consolesystem.core import duongdan as DD
from consolesystem.core import frigate as FG
from consolesystem.core import zabbix_quyen as ZQ
from consolesystem.core import nguoidung as ND
from consolesystem.core import phien_co_chu as PV
from consolesystem.features.rbac import khung as KHUNG
from consolesystem.web import csrf as CSRF
from consolesystem.web.auth import la_quan_tri, nguoi_hien_tai

R = "/quan-ly-nguoi-dung"

# Thong tin hien thi cua tung chuc nang (id lay tu core.nguoidung.CHUC_NANG - test do khi thieu): (ten, nhom hien thi, cha, ghi chu)
HIEN_THI = {
    "thiet-bi-mang": ("Kết nối thiết bị", "Kết nối thiết bị", None, "Phiên kết nối SSH/Telnet/RDP, thư viện lệnh. Toàn quyền gồm xóa."),
    "may-tram": ("Quản lý máy trạm (phần chung)", "Quản lý máy trạm", None, "Toàn quyền = chạy được lệnh trên mọi máy trạm."),
    "ag-winget": ("Cài bằng WinGet", "Quản lý máy trạm", "ag", ""),
    "ag-kho": ("Cài từ kho phần mềm", "Quản lý máy trạm", "ag", ""),
    "ag-kichban": ("Kịch bản", "Quản lý máy trạm", "ag", "Khi lưu kịch bản chỉ chọn được bước thuộc tab bạn có Toàn quyền."),
    "ag-dot": ("Trạng thái triển khai", "Quản lý máy trạm", "ag", ""),
    "ag-lichsu": ("Lịch sử", "Quản lý máy trạm", "ag", ""),
    "ho-tro-tu-xa": ("Hỗ trợ từ xa", "Quản lý máy trạm", None, ""),
    "cau-hinh-profile": ("Cấu hình profile", "Quản lý máy trạm", None, ""),
    "ag-capnhatwin": ("Cập nhật Windows", "Quản lý máy trạm", None, "Ra lệnh cài bản vá bảo mật Windows trên máy trạm. Mặc định chỉ quản trị."),
    "uem-quan-tri": ("Quản trị máy trạm", "Quản lý máy trạm", None, "Gói agent, chứng chỉ, cài đặt máy trạm."),
    "cong-cu-mang": ("Công cụ mạng", "Công cụ hệ thống", None, ""),
    "cai-windows": ("Cài Windows qua mạng", "Công cụ hệ thống", None, ""),
    "cai-phan-mem-lan": ("Cài phần mềm qua LAN", "Công cụ hệ thống", None, ""),
    "kho-luu-tru": ("Kho lưu trữ", "Công cụ hệ thống", None, ""),
    "ket-noi-console": ("Kết nối vào Console (WiFi, Bluetooth, Internet)", "Khác", None, ""),
    "nhat-ky": ("Nhật ký", "Khác", None, ""),
    "cai-dat-chung": ("Cài đặt chung", "Khác", None, ""),
    "wazuh": ("Wazuh (an ninh/SIEM)", "Khác", None, "Xem cảnh báo, FIM, lỗ hổng của máy trạm. “Toàn quyền” = quản trị Wazuh (xóa agent, chạy lệnh trên agent): ngang quyền quản trị. Không có trong nhóm tạo sẵn; phải tick riêng; người không phải Super Admin phải bật 2 lớp."),
    "camera": ("Camera (Frigate)", "Khác", None, "Chỉ xem trực tiếp các camera được tick bên dưới. Thêm hoặc sửa camera: chỉ Super Admin. Cần xác thực hai lớp."),
    "zabbix": ("Zabbix (giám sát sâu)", "Khác", None, "Chỉ xem các nhóm máy được tick bên dưới (không sửa, không chạy lệnh, không gọi API). Tạo nhóm máy và thêm máy: chỉ Super Admin. Mặc định TẮT, kể cả nhóm tạo sẵn; nhóm máy mới tạo chỉ Super Admin thấy đến khi được tick. Cần xác thực hai lớp."),
    "giam-sat": ("Giám sát (Uptime Kuma)", "Khác", None, "Vào là toàn quyền trong Uptime Kuma: thêm/xóa giám sát và xem khóa gửi cảnh báo (Telegram, email...). Không có trong nhóm tạo sẵn, kể cả Quản trị; phải tick riêng."),
}
HIEN_THI_TUY_CHON = {"thiet-bi-mang.serial": ("Gồm cổng console (serial)", "thiet-bi-mang",
                                              "Nhiều thiết bị mạng không có mật khẩu console: cổng serial tương đương quyền quản trị thiết bị đó."),
                     "thiet-bi-mang.remote-file": ("Truyền file qua Remote Desktop", "thiet-bi-mang",
                                                   "File đi hai chiều giữa máy người dùng và máy remote: có thể mang mã độc. Mọi file được ghi nhật ký (tên, cỡ, SHA-256)."),
                     "thiet-bi-mang.serial-may-khach": ("Console máy khách (cắm dây vào máy người dùng)", "thiet-bi-mang",
                                                        "Gõ lệnh vào thiết bị mạng qua dây console cắm ở máy của chính người dùng. Bắt buộc xác thực 2 lớp, nhập lại mã sau 30 phút. Chữ thiết bị trả về được ghi nhật ký trên Console, chỉ Super Admin xem.")}
HIEN_THI_TUY_CHON["may-tram.quan-ly-agent"] = ("Quản lý agent (cài, cập nhật, gỡ Wazuh, RustDesk trên máy trạm)", "may-tram",
                                                "Cài, cập nhật, gỡ phần mềm trên MỌI máy trạm có agent Console: ngang quyền quản trị máy trạm. Mặc định tắt, kể cả nhóm tạo sẵn. Chỉ có tác dụng khi nhóm có ít nhất quyền Xem máy trạm (không cần quyền Quản lý máy trạm); không cho chạy lệnh tự do.")
CO_DINH_SUPER_ADMIN = ["Cập nhật", "Sao lưu / khôi phục", "Nguồn điện", "Terminal máy này", "Quản lý người dùng"]


def _loi(msg, ma=400):
    return jsonify({"ok": False, "loi": msg}), ma


def _ma_loi(e):
    m = str(e)
    return 404 if m.startswith("Không có") else 409 if ("đã tồn tại" in m or m.startswith("Đã có")) else 400


def _ghi(viec, chi_tiet=""):
    try:
        from consolesystem.core.errlog import ghi_thao_tac
        n = nguoi_hien_tai() or {}
        ghi_thao_tac(viec, chi_tiet, nguoi=n.get("ten") or "-")
    except Exception as e:                                           # noqa: BLE001
        print("[quan-ly-nguoi-dung] khong ghi duoc nhat ky: %s" % type(e).__name__, flush=True)


def _ip():
    try:
        return CD.ip_khach(request.remote_addr, request.headers)
    except RuntimeError:
        return ""


def _nhap_lai_mat_khau(b):
    """None neu mat khau cua NGUOI THAO TAC dung; nguoc lai response loi. Qua chongdoan (sai nhieu lan -> khoa tam)."""
    from consolesystem.web import auth as A
    n = nguoi_hien_tai()
    ten = n["ten"]
    mk = b.get("mat_khau_cua_toi")
    if not isinstance(mk, str) or not mk:
        return _loi("Nhập lại mật khẩu của bạn để xác nhận.", 403)
    cho, the = CD.thu("reauth:" + (n.get("uid") or ten), _ip())
    if cho:
        return _loi("Thử sai quá nhiều lần, đợi %d giây." % cho, 429)
    uid = n.get("uid")
    rec = ND.doc()["nguoi_dung"].get(uid) if uid else None
    ok = (ND.xac_thuc(rec["ten"], mk) == uid) if (rec and rec["loai"] == "local") else A._xac_thuc_pam(ten, mk)[0]
    CD.xong(the, "dung" if ok else "sai")
    return None if ok else _loi("Mật khẩu của bạn không đúng.", 403)


def _vao():
    """Cong chung cho moi API: Super Admin + CSRF (POST). Tra (n, loi_response)."""
    if not la_quan_tri():
        return None, _loi("Chỉ Super Admin dùng được chức năng này.", 403)
    if request.method == "POST" and not CSRF.hop_le():
        return None, CSRF.tu_choi()
    return nguoi_hien_tai(), None


def _body():
    b = request.get_json(silent=True)
    return b if isinstance(b, dict) else {}


def _danh_muc():
    cn = []
    for i, so in ND.CHUC_NANG.items():
        ten, nhom, cha, gc = HIEN_THI[i]
        e = {"id": i, "ten": ten, "so_muc": so, "nhom": nhom, "cha": cha}
        if gc:
            e["ghi_chu"] = gc
        cn.append(e)
    tc = [{"id": i, "ten": HIEN_THI_TUY_CHON[i][0], "thuoc": HIEN_THI_TUY_CHON[i][1], "mac_dinh": False, "canh_bao": HIEN_THI_TUY_CHON[i][2]} for i in ND.TUY_CHON]
    cam, _ = FG.camera_da_biet()
    zb, zb_doc_duoc = ZQ.nhom_da_biet()
    return {"chuc_nang": cn, "tuy_chon": tc, "co_dinh_super_admin": CO_DINH_SUPER_ADMIN, "camera": cam, "zabbix": zb, "zabbix_doc_duoc": zb_doc_duoc}


def _dong_phien(uid, ten):
    """Dong moi terminal dang mo cua nguoi dung: phien thiet bi (PV) va terminal SSH rieng (ssh_phien)."""
    PV.dong_tat_ca_cua(uid)
    PV.dong_theo_ten(ten)


def _xoa_du_lieu_phien(uid):
    f = os.path.join(DD.THU_MUC_DU_LIEU, "phien", uid + ".json")
    try:
        os.remove(f)
    except FileNotFoundError:
        pass
    except OSError as e:
        print("[quan-ly-nguoi-dung] khong xoa duoc danh sach thiet bi cua user: %s" % type(e).__name__, flush=True)


def register_quanly(app):
    # ---- trang khung (giao dien giao diện)
    @app.route(R)
    def ql_goc():
        return redirect(R + "/users")

    @app.route(R + "/users")
    def ql_trang_users():
        return KHUNG.trang("users", "Users", R + "/users", "Quản lý người dùng")

    @app.route(R + "/nhom-nguoi-dung")
    def ql_trang_nhom_nguoi_dung():
        return KHUNG.trang("nhom-nguoi-dung", "User Groups", R + "/nhom-nguoi-dung", "Quản lý người dùng")

    @app.route(R + "/nhom-vai-tro")
    def ql_trang_nhom_vai_tro():
        return KHUNG.trang("nhom-vai-tro", "Role Management", R + "/nhom-vai-tro", "Quản lý người dùng")

    # ---- danh muc
    @app.route(R + "/api/danh-muc")
    def ql_api_danh_muc():
        n, e = _vao()
        if e:
            return e
        return jsonify(dict(_danh_muc(), ok=True, csrf=CSRF.token()))

    # ---- users
    @app.route(R + "/api/users", methods=["GET", "POST"])
    def ql_api_users():
        n, e = _vao()
        if e:
            return e
        if request.method == "GET":
            d = ND.doc()
            return jsonify({"ok": True, "users": [ND.mo_ta_cong_khai(u, d) for u in sorted(d["nguoi_dung"], key=lambda k: d["nguoi_dung"][k]["ten"].casefold())]})
        b = _body()
        if b.get("loai", "local") != "local" and b.get("loai") != "azure":
            return _loi("Chỉ tạo được tài khoản Local ở phiên bản này (tài khoản hệ thống được chuyển từ bản cũ).")
        try:
            uid = ND.tao_user(str(b.get("ten") or ""), b.get("loai", "local"), b.get("mat_khau"), bool(b.get("mfa_bat_buoc", True)), list(b.get("nhom_vai_tro") or []))
        except ND.LoiNguoiDung as ex:
            return _loi(str(ex), _ma_loi(ex))
        _ghi("Quản lý người dùng: tạo user", ND.doc()["nguoi_dung"][uid]["ten"])
        return jsonify({"ok": True, "uid": uid})

    @app.route(R + "/api/users/<uid>/quyen")
    def ql_api_user_quyen(uid):
        n, e = _vao()
        if e:
            return e
        d = ND.doc()
        u = d["nguoi_dung"].get(uid)
        if not u:
            return _loi("Không có người dùng này.", 404)
        q, nguon = ND.quyen_hieu_luc(uid, d)
        return jsonify({"ok": True, "super_admin": u["super_admin"], "quyen": {cn: {"muc": m, "nguon": nguon.get(cn, "")} for cn, m in q.items()},
                        "tuy_chon": {k: bool(ND.tuy_chon_hieu_luc(uid, d).get(k)) for k in ND.TUY_CHON}, "camera": sorted(ND.camera_hieu_luc(uid, d)), "zabbix": sorted(ND.zabbix_hieu_luc(uid, d), key=int)})

    @app.route(R + "/api/users/<uid>/<hanh_dong>", methods=["POST"])
    def ql_api_user_hanh_dong(uid, hanh_dong):
        n, e = _vao()
        if e:
            return e
        d = ND.doc()
        u = d["nguoi_dung"].get(uid)
        if not u:
            return _loi("Không có người dùng này.", 404)
        b = _body()
        ten = u["ten"]
        tu_minh = bool(n and n.get("uid") == uid)
        if hanh_dong in ("xoa", "dat-lai-mfa", "super-admin", "mat-khau", "cap-ma-ghi-danh"):
            e = _nhap_lai_mat_khau(b)
            if e:
                return e
        try:
            if hanh_dong == "sua":
                ND.sua_user(uid, ten=b.get("ten"), nhom_vai_tro=b.get("nhom_vai_tro"), mfa_bat_buoc=b.get("mfa_bat_buoc"))
            elif hanh_dong == "chan":
                if tu_minh:
                    return _loi("Không tự chặn chính mình.")
                ND.chan(uid)
                _dong_phien(uid, ten)                           # chan = dong moi phien dang mo cua ho (muc 6.2 (7))
            elif hanh_dong == "mo-chan":
                ND.mo_chan(uid)
            elif hanh_dong == "xoa":
                if tu_minh:
                    return _loi("Không tự xóa chính mình.")
                ND.xoa_user(uid)
                _dong_phien(uid, ten)
                _xoa_du_lieu_phien(uid)
            elif hanh_dong == "dat-lai-mfa":
                ND.dat_lai_mfa(uid)
                _dong_phien(uid, ten)                           # rà soát bảo mật L-10: phien terminal dang chay cua ho cung bi dong
            elif hanh_dong == "cap-ma-ghi-danh":
                ma, het = ND.cap_ma_ghi_danh(uid)
                _ghi("Quản lý người dùng: cấp mã ghi danh MFA", ten)               # KHONG ghi ma vao nhat ky
                return jsonify({"ok": True, "ma": ma, "het_luc": het})
            elif hanh_dong == "super-admin":
                bat = bool(b.get("bat"))
                if tu_minh and not bat:
                    return _loi("Không tự hạ quyền Super Admin của chính mình.")
                ND.dat_super_admin(uid, bat)
            elif hanh_dong == "mat-khau":
                ND.dat_mat_khau(uid, b.get("mat_khau"))
                _dong_phien(uid, ten)
            else:
                return _loi("Hành động không hợp lệ.", 404)
        except ND.LoiNguoiDung as ex:
            return _loi(str(ex), _ma_loi(ex))
        _ghi("Quản lý người dùng: %s" % hanh_dong, ten)
        return jsonify({"ok": True})

    # ---- nhom nguoi dung
    @app.route(R + "/api/nhom-nguoi-dung", methods=["GET", "POST"])
    def ql_api_nhom_nguoi_dung():
        n, e = _vao()
        if e:
            return e
        if request.method == "GET":
            d = ND.doc()
            return jsonify({"ok": True, "nhom": [{"gid": g, "ten": x["ten"], "mo_ta": x["mo_ta"], "thanh_vien": list(x["thanh_vien"]), "nhom_vai_tro": list(x["nhom_vai_tro"])}
                                                 for g, x in sorted(d["nhom_nguoi_dung"].items(), key=lambda kv: kv[1]["ten"].casefold())]})
        b = _body()
        try:
            gid = ND.tao_nhom_nguoi_dung(str(b.get("ten") or ""), b.get("mo_ta", ""), list(b.get("nhom_vai_tro") or []))
        except ND.LoiNguoiDung as ex:
            return _loi(str(ex), _ma_loi(ex))
        _ghi("Quản lý người dùng: tạo nhóm người dùng", str(b.get("ten"))[:64])
        return jsonify({"ok": True, "gid": gid})

    @app.route(R + "/api/nhom-nguoi-dung/<gid>/<hanh_dong>", methods=["POST"])
    def ql_api_nhom_nguoi_dung_hd(gid, hanh_dong):
        n, e = _vao()
        if e:
            return e
        d = ND.doc()
        g = d["nhom_nguoi_dung"].get(gid)
        if not g:
            return _loi("Không có nhóm người dùng này.", 404)
        b = _body()
        try:
            if hanh_dong == "thanh-vien":
                for uid in b.get("them") or []:
                    ND.them_thanh_vien(gid, str(uid))
                for uid in b.get("bot") or []:
                    ND.bot_thanh_vien(gid, str(uid))
            elif hanh_dong == "vai-tro":
                ND.gan_nhom_vai_tro_cho_nhom(gid, list(b.get("nhom_vai_tro") or []))
            elif hanh_dong == "xoa":
                ND.xoa_nhom_nguoi_dung(gid)
            else:
                return _loi("Hành động không hợp lệ.", 404)
        except ND.LoiNguoiDung as ex:
            return _loi(str(ex), _ma_loi(ex))
        _ghi("Quản lý người dùng: nhóm người dùng %s" % hanh_dong, g["ten"])
        return jsonify({"ok": True})

    # ---- nhom vai tro
    @app.route(R + "/api/nhom-vai-tro", methods=["GET", "POST"])
    def ql_api_nhom_vai_tro():
        n, e = _vao()
        if e:
            return e
        if request.method == "GET":
            d = ND.doc()
            return jsonify({"ok": True, "nhom": [{"rid": r, "ten": x["ten"], "mo_ta": x["mo_ta"], "tao_san": x.get("tao_san") or "", "quyen": dict(x["quyen"]),
                                                  "tuy_chon": {k: bool(x.get("tuy_chon", {}).get(k)) for k in ND.TUY_CHON}, "camera": list(x.get("camera") or []), "zabbix": list(x.get("zabbix") or [])}
                                                 for r, x in sorted(d["nhom_vai_tro"].items(), key=lambda kv: (not kv[1].get("tao_san"), kv[1]["ten"].casefold()))]})
        b = _body()
        try:
            rid = ND.tao_nhom_vai_tro(str(b.get("ten") or ""), b.get("mo_ta", ""), b.get("quyen"), b.get("tuy_chon"), b.get("camera"), b.get("zabbix"))
        except ND.LoiNguoiDung as ex:
            return _loi(str(ex), _ma_loi(ex))
        _ghi("Quản lý người dùng: tạo nhóm vai trò", str(b.get("ten"))[:64])
        return jsonify({"ok": True, "rid": rid})

    @app.route(R + "/api/nhom-vai-tro/<rid>/<hanh_dong>", methods=["POST"])
    def ql_api_nhom_vai_tro_hd(rid, hanh_dong):
        n, e = _vao()
        if e:
            return e
        d = ND.doc()
        r = d["nhom_vai_tro"].get(rid)
        if not r:
            return _loi("Không có nhóm vai trò này.", 404)
        b = _body()
        try:
            if hanh_dong == "luu":
                ND.sua_nhom_vai_tro(rid, ten=b.get("ten"), mo_ta=b.get("mo_ta"), quyen=b.get("quyen"), tuy_chon=b.get("tuy_chon"), camera=b.get("camera"), zabbix=b.get("zabbix"))
            elif hanh_dong == "xoa":
                ND.xoa_nhom_vai_tro(rid)
            else:
                return _loi("Hành động không hợp lệ.", 404)
        except ND.LoiNguoiDung as ex:
            return _loi(str(ex), _ma_loi(ex))
        _ghi("Quản lý người dùng: nhóm vai trò %s" % hanh_dong, r["ten"])
        return jsonify({"ok": True})
