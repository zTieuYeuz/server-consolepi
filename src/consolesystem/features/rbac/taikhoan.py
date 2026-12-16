# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Trang TAI KHOAN cua chinh minh (2.0.10 GD4, backend + khung don gian de giao diện thay giao dien): doi mat khau (chi user local), MFA TOTP (cai, xac nhan, doi).
API theo 2.0.10/API-QUAN-LY.md. Moi POST can token CSRF. Ban than moi user da dang nhap; khong can quyen chuc nang."""
from flask import jsonify, request, session

from consolesystem.core import chongdoan as CD
from consolesystem.core import nguoidung as ND
from consolesystem.features.rbac import khung as KHUNG
from consolesystem.web import csrf as CSRF
from consolesystem.web.auth import nguoi_hien_tai


def _loi(msg, ma=400):
    return jsonify({"ok": False, "loi": msg}), ma


def _toi():
    """(uid, ban_ghi) cua nguoi dang goi, hoac (None, None) (tai khoan he thong chua co ban ghi / man hinh cuc bo)."""
    n = nguoi_hien_tai()
    if not n or n.get("hong") or not n.get("uid") or n.get("cuc_bo"):
        return None, None
    return n["uid"], ND.doc()["nguoi_dung"].get(n["uid"])


def _lam_moi_phien(uid):
    """Sau khi tu doi MAT KHAU / MFA cua chinh minh, ver tang (dang xuat phien khac) -> giu phien NAY bang cach cap nhat ver."""
    u = ND.doc()["nguoi_dung"].get(uid)
    if u:
        session["ver"] = u["ver"]
        session["mfa_ok"] = not ND.can_cai_mfa(u)


def _ip():
    try:
        return CD.ip_khach(request.remote_addr, request.headers)
    except RuntimeError:
        return ""


CANH_BAO_GOC = ("Tài khoản gốc này chưa bật xác thực hai bước (MFA), hiện chỉ được bảo vệ bằng mật khẩu. "
                "Nên bấm “Cài MFA” bên dưới, nhất là khi cho truy cập qua Internet.")


def _canh_bao_goc():
    """Dong canh bao (khong chan gi) khi chinh tai khoan goc dang xem chua bat MFA. HTML do may chu viet de duoc dich theo ngon ngu."""
    try:
        u = _toi()[1]
        if u and u.get("goc") and not u["mfa"]["da_cai"]:
            return '<div class="msg warn" id="ql-canh-goc" role="alert">%s</div>' % CANH_BAO_GOC
    except Exception as e:                      # noqa: BLE001 - canh bao hong thi trang van mo nhu cu
        print("[tai-khoan] khong kiem duoc canh bao MFA: %s" % type(e).__name__, flush=True)
    return ""


def register_taikhoan(app):
    @app.route("/tai-khoan")
    def tai_khoan_trang():
        return KHUNG.trang("tai-khoan", "Tài khoản", "/tai-khoan", canh_bao=_canh_bao_goc())

    @app.route("/tai-khoan/cai-mfa")
    def tai_khoan_cai_mfa():
        """Man hinh cai MFA BAT BUOC (giao dien giao diện; QR dung qrcode-generator o trinh duyet)."""
        return KHUNG.trang("cai-mfa", "Cài xác thực hai bước", "/tai-khoan")

    @app.route("/tai-khoan/api/nhip", methods=["POST"])
    def tai_khoan_nhip():
        """Nhip giu phien: trang terminal gui khi co phim/chuot that. Moc hoat_dong duoc lam moi o before_request (POST = thao tac that)."""
        return "", 204

    @app.route("/tai-khoan/api")
    def tai_khoan_api():
        uid, u = _toi()
        if not u:
            return _loi("Tài khoản này chưa có hồ sơ.", 404)
        return jsonify({"ok": True, "ten": u["ten"], "loai": u["loai"], "doi_mat_khau_duoc": u["loai"] == "local", "csrf": CSRF.token(),
                        "mfa": {"da_cai": u["mfa"]["da_cai"], "bat_buoc": u["mfa"]["bat_buoc"], "cai_luc": u["mfa"].get("cai_luc", 0), "cai_ip": u["mfa"].get("cai_ip", "")}, "cho_cai_mfa": ND.can_cai_mfa(u)})

    def _can_post():
        if not CSRF.hop_le():
            return None, CSRF.tu_choi()
        uid, u = _toi()
        if not u:
            return None, _loi("Tài khoản này chưa có hồ sơ.", 404)
        return (uid, u), None

    @app.route("/tai-khoan/api/mat-khau", methods=["POST"])
    def tai_khoan_mat_khau():
        t, loi = _can_post()
        if loi:
            return loi
        uid, u = t
        if u["loai"] != "local":
            return _loi("Tài khoản hệ thống đổi mật khẩu bằng hệ điều hành.")
        b = request.get_json(silent=True) or {}
        cho, the = CD.thu("mk:" + uid, _ip())
        if cho:
            return _loi("Thử sai quá nhiều lần, đợi %d giây." % cho, 429)
        if ND.xac_thuc(u["ten"], str(b.get("cu") or "")) != uid:
            CD.xong(the, "sai")
            return _loi("Mật khẩu hiện tại không đúng.")
        CD.xong(the, "dung")
        try:
            if u["mfa"]["da_cai"] and not ND.kiem_ma_mfa(uid, str(b.get("ma_mfa") or ""), _ip()):
                return _loi("Mã MFA không đúng.")
            ND.dat_mat_khau(uid, str(b.get("moi") or ""))
        except ND.LoiNguoiDung as e:
            return _loi(str(e))
        _lam_moi_phien(uid)
        _ghi_nhat_ky("Đổi mật khẩu của chính mình", u["ten"])
        return jsonify({"ok": True})

    @app.route("/tai-khoan/api/mfa/cai", methods=["POST"])
    def tai_khoan_mfa_cai():
        t, loi = _can_post()
        if loi:
            return loi
        uid, u = t
        if u["mfa"]["da_cai"]:
            return _loi("MFA đã bật. Muốn đổi mã hãy dùng 'Đổi mã'.")
        try:
            bm, uri = ND.bat_dau_cai_mfa(uid, (request.get_json(silent=True) or {}).get("ma_ghi_danh"), _ip())
        except ND.LoiNguoiDung as e:
            if ND.can_ma_ghi_danh(u):
                return jsonify({"ok": False, "loi": str(e), "can_ma": True}), 400
            return _loi(str(e))
        return jsonify({"ok": True, "bi_mat": bm, "uri": uri})

    @app.route("/tai-khoan/api/mfa/xac-nhan", methods=["POST"])
    def tai_khoan_mfa_xac_nhan():
        t, loi = _can_post()
        if loi:
            return loi
        uid, u = t
        try:
            ok = ND.xac_nhan_cai_mfa(uid, str((request.get_json(silent=True) or {}).get("ma") or ""), _ip())
        except ND.LoiNguoiDung as e:
            return _loi(str(e))
        if not ok:
            return _loi("Mã không đúng. Kiểm tra giờ trên điện thoại và trên thiết bị.")
        _lam_moi_phien(uid)
        _ghi_nhat_ky("Bật/đổi MFA của chính mình (từ IP %s)" % _ip(), u["ten"])
        return jsonify({"ok": True})

    @app.route("/tai-khoan/api/mfa/doi", methods=["POST"])
    def tai_khoan_mfa_doi():
        t, loi = _can_post()
        if loi:
            return loi
        uid, u = t
        if not u["mfa"]["da_cai"]:
            return _loi("MFA chưa bật.")
        try:
            if not ND.kiem_ma_mfa(uid, str((request.get_json(silent=True) or {}).get("ma_hien_tai") or ""), _ip()):
                return _loi("Mã MFA hiện tại không đúng.")
            bm, uri = ND.bat_dau_cai_mfa(uid)
        except ND.LoiNguoiDung as e:
            return _loi(str(e))
        return jsonify({"ok": True, "bi_mat": bm, "uri": uri})


def _ghi_nhat_ky(viec, ten):
    try:
        from consolesystem.core.errlog import ghi_thao_tac
        ghi_thao_tac(viec, nguoi=ten)
    except Exception as e:                      # noqa: BLE001
        print("[tai-khoan] khong ghi duoc nhat ky: %s" % type(e).__name__, flush=True)
