# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Trang "Console may khach" (2.0.15): cam day console vao may CUA NGUOI DUNG, go lenh ngay tren web bang Web Serial (xterm.js). Pi chi nhan nhat ky
(core/serial_may_khach.py). Khac hoan toan voi "khoa cong serial" (cong cam vao Pi).
Quyen: tuy chon nhom `thiet-bi-mang.serial-may-khach` (mac dinh TAT; Super Admin luon co), kiem boi core/phan_quyen. Them o day: BAT BUOC xac thuc 2 lop
(ke ca Super Admin) va nhap lai ma 2 lop neu qua 30 phut ke tu lan xac thuc gan nhat. Nhat ky: chi Super Admin xem."""
import html
import os
import re
import time

from flask import Response, jsonify, request, send_from_directory, session

from consolesystem.core import serial_may_khach as SK
from consolesystem.web import csrf as CSRF
from ui.layout import render_page

HAN_XAC_THUC = 30 * 60
TINH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "nettools", "static")
TEP_TINH = {"xterm/xterm.js": "application/javascript", "xterm/addon-fit.js": "application/javascript", "xterm/xterm.css": "text/css",
            "serial-may-khach.js": "application/javascript"}
BANG_CHIP = (("0403", "FTDI", "Tự nhận trên Windows, macOS, Linux."),
             ("05a6", "Cisco USB console", "Win10/11 tự nhận; Win7/8 cần driver Cisco. macOS, Linux tự nhận."),
             ("10c4", "Silicon Labs CP210x", "Windows thường tự nhận qua Windows Update; macOS tùy bản, có thể cần driver."),
             ("1a86", "WCH CH340/CH341", "Windows thường tự nhận, đôi khi cần driver WCH; macOS thường cần driver; Linux (Ubuntu) có thể bị brltty chiếm cổng."),
             ("067b", "Prolific PL2303", "Hay lỗi: chip giả/cũ không chạy với driver mới trên Win10/11 (cần driver cũ); macOS cần driver."))


def _nguoi():
    """(uid, ten, rec) cua nguoi dang dang nhap bang tai khoan co ho so; None neu khong (kiosk cuc bo, tai khoan he thong chua co ho so)."""
    from consolesystem.core import nguoidung as ND
    from consolesystem.web.auth import nguoi_hien_tai
    n = nguoi_hien_tai()
    if not n or n.get("hong") or n.get("cuc_bo") or not n.get("uid"):
        return None
    return n["uid"], n["ten"], ND.doc()["nguoi_dung"].get(n["uid"])


def _cong(json_loi):
    """None = duoc vao. Nguoc lai (ma, ma-loi, thong diep): chua cai 2 lop / het han xac thuc / khong co ho so."""
    n = _nguoi()
    if n is None or n[2] is None:
        return 403, "khong-ho-so", "Tính năng này cần tài khoản có hồ sơ trong Quản lý người dùng (không dùng được ở màn hình Pi hay tài khoản hệ thống chưa có hồ sơ)."
    if not n[2]["mfa"]["da_cai"]:
        return 403, "can-cai-mfa", "Cần bật xác thực 2 lớp cho tài khoản của bạn (vào Tài khoản → Xác thực 2 lớp) rồi quay lại."
    if time.time() - (session.get("xac_thuc_luc") or 0) > HAN_XAC_THUC:
        return 401, "het-han", "Đã quá 30 phút kể từ lần xác thực gần nhất: nhập lại mã xác thực 2 lớp để tiếp tục."
    return None


def _ghi_thao_tac(viec, ct=""):
    try:
        from ui.errlog import ghi_thao_tac
        ghi_thao_tac(viec, ct)
    except Exception as _loi:
        from consolesystem.core.nhatky import bo_qua
        bo_qua(_loi)


def _api(f):
    """Bo bao ve cho API JSON: 2 lop + het han + CSRF."""
    def g(*a, **k):
        loi = _cong(True)
        if loi:
            return jsonify(ok=False, loi=loi[2], can=loi[1]), loi[0]
        if not CSRF.hop_le():
            return CSRF.tu_choi()
        return f(*a, **k)
    g.__name__ = f.__name__
    return g


def _bang_chip():
    return "".join("<tr data-vid='%s'><td><code>%s</code></td><td>%s</td><td>%s</td></tr>" % (v, v, html.escape(t), html.escape(m)) for v, t, m in BANG_CHIP)


def trang():
    loi = _cong(False)
    if loi and loi[1] != "het-han":
        return render_page('<div class="card"><div class="msg err">%s</div><p><a class="btn" href="/tai-khoan">Mở trang Tài khoản</a></p></div>' % html.escape(loi[2]),
                           active="/serial-may-khach", title="Console máy khách"), loi[0]
    body = """
<link rel="stylesheet" href="/serial-may-khach/tinh/xterm/xterm.css">
<div class="card" id="smk" data-csrf="%(csrf)s" data-het-han="%(het)d">
  <h3>Console máy khách</h3>
  <p style="margin:0 0 8px">Cắm dây console vào <b>máy của bạn</b>, bấm <i>Kết nối</i>, chọn cổng COM trong hộp thoại của Chrome/Edge rồi gõ lệnh ngay ở đây.
  Cần Chrome hoặc Edge bản mới, và trang mở bằng <code>https://</code> (chưa cài chứng chỉ: xem <a href="/cai-ca">Cài chứng chỉ</a>).</p>
  <p style="color:#8b93a1;font-size:13px;margin:0 0 10px">Chữ thiết bị trả về được ghi nhật ký trên Console (giữ 30 ngày, chỉ Super Admin xem; có thể chứa thông tin nhạy cảm). Phím bạn gõ chỉ đi vào dây, không gửi lên Console.</p>
  <div id="smk-loi" class="msg err" style="display:none"></div>
  <div id="smk-auth" class="msg err" style="display:none">Đã quá 30 phút kể từ lần xác thực gần nhất. Nhập mã xác thực 2 lớp:
    <input id="smk-ma" inputmode="numeric" autocomplete="one-time-code" maxlength="8" style="width:110px"> <button type="button" id="smk-auth-gui">Xác nhận</button></div>
  <div class="row" style="gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
    <button type="button" id="smk-noi">Kết nối</button><button type="button" class="gray" id="smk-ngat" disabled>Ngắt</button>
    <label>Baud <select id="smk-baud"><option>9600</option><option>19200</option><option>38400</option><option>57600</option><option>115200</option></select></label>
    <button type="button" class="gray" id="smk-break" disabled>Gửi BREAK</button><button type="button" class="gray" id="smk-luu" disabled>Lưu nhật ký (máy bạn)</button>
    <span id="smk-tt" style="color:#8b93a1">Chưa kết nối</span>
  </div>
  <div id="smk-term" style="height:480px;background:#000;padding:4px"></div>
  <details style="margin-top:12px"><summary><b>Không thấy cổng?</b></summary>
    <p>Trình duyệt chỉ thấy cổng mà hệ điều hành đã tạo (COMx, /dev/ttyUSBx). Không có driver = không thấy gì. Tìm dòng đúng chip của dây (mã VID hiện sau khi chọn cổng, hoặc xem trong Device Manager):</p>
    <table><tr><th>VID</th><th>Chip</th><th>Cần làm gì</th></tr>%(chip)s</table>
    <p>Linux: tài khoản phải thuộc nhóm <code>dialout</code> (<code>sudo usermod -aG dialout $USER</code>, đăng nhập lại), nếu không sẽ báo "Permission denied".
    Tải driver từ trang chính hãng của chip.</p></details>
</div>
<script src="/serial-may-khach/tinh/xterm/xterm.js"></script><script src="/serial-may-khach/tinh/xterm/addon-fit.js"></script><script src="/serial-may-khach/tinh/serial-may-khach.js"></script>
""" % {"csrf": html.escape(CSRF.token()), "het": 1 if (loi and loi[1] == "het-han") else 0, "chip": _bang_chip()}
    r = Response(render_page(body, active="/serial-may-khach", title="Console máy khách"))
    r.headers["Permissions-Policy"] = "serial=(self)"          # CHI trang nay duoc dung Web Serial; cac trang khac serial=()
    return r


def tinh(ten):
    if ten not in TEP_TINH:
        return Response("", 404)
    r = send_from_directory(os.path.abspath(TINH), ten, mimetype=TEP_TINH[ten], max_age=3600)
    r.headers["X-Content-Type-Options"] = "nosniff"
    return r


def xac_thuc():
    from consolesystem.core import chongdoan as CD
    from consolesystem.core import nguoidung as ND
    n = _nguoi()
    if n is None or n[2] is None or not n[2]["mfa"]["da_cai"]:
        return jsonify(ok=False, loi="Cần bật xác thực 2 lớp.", can="can-cai-mfa"), 403
    if not CSRF.hop_le():
        return CSRF.tu_choi()
    try:
        ok = ND.kiem_ma_mfa(n[0], str((request.get_json(silent=True) or {}).get("ma") or ""), CD.ip_khach(request.remote_addr, request.headers))
    except ND.LoiNguoiDung as e:
        return jsonify(ok=False, loi=str(e)), 429
    if not ok:
        return jsonify(ok=False, loi="Mã không đúng."), 403
    session["xac_thuc_luc"] = time.time()
    _ghi_thao_tac("Nhập lại mã 2 lớp (Console máy khách)")
    return jsonify(ok=True)


def _ip():
    from consolesystem.core import chongdoan as CD
    return CD.ip_khach(request.remote_addr, request.headers)


def mo():
    d = request.get_json(silent=True) or {}
    uid, ten, _ = _nguoi()
    try:
        sid, canh_bao = SK.mo(uid, ten, _ip(), d.get("baud"), d.get("vid"), d.get("pid"))
    except SK.LoiNhatKy as e:
        return jsonify(ok=False, loi=str(e)), 400
    _ghi_thao_tac("Mở cổng console máy khách", "baud %s" % int(d["baud"]))
    return jsonify(ok=True, sid=sid, canh_bao=canh_bao)


def ghi(sid):
    d = request.get_json(silent=True) or {}
    uid, _, _ = _nguoi()
    try:
        kq = SK.ghi(uid, sid, d.get("seq"), d.get("d", ""), d.get("ev") or [])
    except SK.LoiNhatKy as e:
        return jsonify(ok=False, loi=str(e)), (404 if str(e) == "khong co phien" else 400)
    return jsonify(ok=True, **kq)


def dong(sid):
    uid, _, _ = _nguoi()
    try:
        SK.dong(uid, sid)
    except SK.LoiNhatKy as e:
        return jsonify(ok=False, loi=str(e)), 404
    _ghi_thao_tac("Đóng cổng console máy khách")
    return jsonify(ok=True)


# ---------------------------------------------------------------- nhat ky (Super Admin; phan_quyen khoa theo duong dan)
def _tho(chu):
    """Chu thuan: thoat HTML va hien ky tu dieu khien (ESC...) o dang \\xNN de khong lam roi/an noi dung."""
    return html.escape(re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", lambda m: "\\x%02x" % ord(m.group()), chu))


def ds_nhat_ky():
    from consolesystem.core import nguoidung as ND
    ten = {u: r["ten"] for u, r in ND.doc()["nguoi_dung"].items()}
    dong_ = "".join("<tr><td>%s</td><td>%s</td><td>%d KB</td><td><a href='/serial-may-khach/nhat-ky/%s/%s'>Xem</a></td></tr>" % (
        html.escape(ten.get(x["uid"], x["uid"])), time.strftime("%d/%m/%Y %H:%M", time.localtime(x["luc"])), x["bytes"] // 1024, x["uid"], x["tep"]) for x in SK.liet_ke())
    return render_page('<div class="card"><h3>Nhật ký Console máy khách</h3><p style="color:#8b93a1">Giữ %d ngày. Có thể chứa khóa/mật khẩu do thiết bị in ra: không chia sẻ.</p>'
                       '<table><tr><th>Người dùng</th><th>Lần ghi cuối</th><th>Cỡ</th><th></th></tr>%s</table></div>' % (SK.GIU_NGAY, dong_ or "<tr><td colspan=4>Chưa có.</td></tr>"),
                       active="/serial-may-khach", title="Nhật ký Console máy khách")


def xem_nhat_ky(uid, tep):
    try:
        nd = SK.doc(uid, tep)
    except SK.LoiNhatKy:
        return Response("Không có nhật ký.", 404, mimetype="text/plain; charset=utf-8")
    _ghi_thao_tac("Xem nhật ký console máy khách", "%s/%s" % (uid, tep))
    r = Response(render_page('<div class="card"><p><a href="/serial-may-khach/nhat-ky">← Danh sách</a></p><pre style="white-space:pre-wrap;word-break:break-all">%s</pre></div>' % _tho(nd),
                             active="/serial-may-khach", title="Nhật ký Console máy khách"))
    r.headers["Cache-Control"] = "no-store"
    return r


def register_serial_may_khach(app):
    R = app.add_url_rule
    R("/serial-may-khach", "smk_trang", trang)
    R("/serial-may-khach/tinh/<path:ten>", "smk_tinh", tinh)
    R("/serial-may-khach/xac-thuc", "smk_xac_thuc", xac_thuc, methods=["POST"])
    R("/serial-may-khach/phien/mo", "smk_mo", _api(mo), methods=["POST"])
    R("/serial-may-khach/phien/<sid>/ghi", "smk_ghi", _api(ghi), methods=["POST"])
    R("/serial-may-khach/phien/<sid>/dong", "smk_dong", _api(dong), methods=["POST"])
    R("/serial-may-khach/nhat-ky", "smk_ds", ds_nhat_ky)
    R("/serial-may-khach/nhat-ky/<uid>/<tep>", "smk_xem", xem_nhat_ky)
    try:                                                         # don nhat ky >30 ngay khi dich vu len (khong tao thu muc neu chua co)
        import threading
        threading.Thread(target=SK.don_dep, daemon=True).start()
    except Exception as _loi:
        from consolesystem.core.nhatky import bo_qua
        bo_qua(_loi)
