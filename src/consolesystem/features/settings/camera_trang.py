# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Camera (Frigate) trong "He thong dich vu" (chi Super Admin bat/tat) + muc menu /camera (khung tro nguon rieng cong 8447, theo quyen "camera" va camera duoc tick). Logic: core/frigate.py."""
import html

from flask import request, session

from consolesystem.core import frigate as FG
from consolesystem.core import wazuh as WZ
from consolesystem.features.settings import wazuh_trang as WT
from consolesystem.web import csrf as CSRF
from ui.layout import render_page

_E = html.escape


def _form(hanh_dong, nut, cls="btn"):
    return ('<form method="post" action="/he-thong-dich-vu/camera/%s" style="display:inline"><input type="hidden" name="csrf" value="%s"><button class="%s" type="submit">%s</button></form>'
            % (hanh_dong, _E(CSRF.token()), cls, nut))


def the():
    t = FG.trang_thai()
    td = t["tien_do"]
    if not td.get("xong", True):
        return ('<meta http-equiv="refresh" content="5;url=/he-thong-dich-vu?tab=camera"><div class="card"><h3>Camera · đang xử lý</h3><p>%s (%s%%)</p><progress max="100" value="%d"></progress></div>'
                % (_E(str(td.get("buoc", ""))), td.get("pct", 0), int(td.get("pct", 0))))
    loi = '<div class="msg err">Camera: lần gần nhất lỗi ở bước “%s”: %s</div>' % (_E(str(td.get("buoc", ""))), _E(str(td.get("tb", "")))) if not td.get("ok", True) else ""
    if t["bat"]:
        tt = "Đang bật, <b>%s</b>. Frigate %s." % ("chạy bình thường" if t["san_sang"] and t["nginx_ok"] else "đang khởi động hoặc lỗi (xem: docker logs %s)" % FG.CONTAINER, _E(t["phien_ban"]))
        than = ('<p>Thêm camera: mở mục <b>Camera</b>, vào Settings (bánh răng), <b>Camera management</b>, bấm <b>Add New Camera</b>. Cấp cho người xem: <b>Role Management</b>, chức năng Camera, tick từng camera.</p>'
                '<details><summary>Cách điền cho Hikvision và EZVIZ</summary><ul>'
                '<li><b>Hikvision</b>: chọn Manual selection, hãng Hikvision, điền IP và tài khoản camera. Muốn nhẹ máy, dùng luồng phụ: chọn hãng Other rồi điền <code>rtsp://TÊN:MẬT_KHẨU@IP:554/Streaming/Channels/102</code> (đầu ghi: số đầu là kênh, ví dụ kênh 3 là <code>302</code>).</li>'
                '<li><b>EZVIZ</b>: chọn Manual selection, hãng Other. Tên thường là <code>admin</code>, mật khẩu là mã xác nhận trên tem camera; bật RTSP trong ứng dụng EZVIZ nếu máy có mục này. Địa chỉ thường là <code>rtsp://admin:MÃ@IP:554/h264/ch1/sub/av_stream</code>.</li></ul></details>')
        nut = _form("tat", "Tắt Camera (giữ cấu hình)", "btn gray")
    else:
        tt = "Đang tắt (mặc định). Xem camera trực tiếp ngay trong Console, mỗi người chỉ thấy camera được cấp."
        ly = t["dieu_kien"]
        than = '<div class="msg err">Chưa bật được:<ul>%s</ul></div>' % "".join("<li>%s</li>" % _E(x) for x in ly) if ly else ""
        nut = "" if ly else _form("bat", "Bật Camera")
    if t["thieu_ram"]:
        than += '<p>Máy đang chạy cả Wazuh và có dưới 12 GB RAM: Camera vẫn chạy nhưng có thể chậm, nhất là lúc thêm camera.</p>'
    return '%s<div class="card"><h3>Camera (Frigate) · chỉ Super Admin</h3><p>%s</p>%s<p>%s</p></div>' % (loi, tt, than, nut)


def bat():
    def f():
        ok, tb = FG.bat()
        if ok:
            session["fg_cho_bat"] = 1
        return ok, tb + (" Khi cài xong, Console sẽ tự đăng xuất và nhắc đăng nhập lại." if ok else "")
    return WT._hanh_dong(f, "camera")


def tat():
    return WT._hanh_dong(FG.tat, "camera")


def vao():
    """Muc menu Camera. nginx cua nguon Camera kiem lai quyen o MOI request; day chi de bao ro ly do."""
    from consolesystem.web import auth as _auth
    if (r := WT.dang_xuat_sau_bat()) is not None:
        return r
    n = _auth.nguoi_hien_tai()
    tb = lambda tt, nd: render_page('<div class="card"><h3>%s</h3><p>%s</p></div>' % (tt, nd), active="/camera", title="Camera")      # noqa: E731
    if n is not None and n.get("cuc_bo"):
        return tb("Camera", "Màn hình gắn trên thiết bị không mở được Camera (cần đăng nhập). Hãy mở Console bằng trình duyệt trên máy khác.")
    if not FG.dang_bat():
        return tb("Camera đang tắt", "Camera chưa được bật trên máy này." + (' Super Admin bật tại <a href="/he-thong-dich-vu">Hệ thống dịch vụ</a>.' if _auth.la_quan_tri() else " Liên hệ Super Admin."))
    if request.headers.get("Cf-Ray") or request.headers.get("Cf-Connecting-Ip"):
        return tb("Camera", "Bản này chỉ xem camera trong mạng nội bộ. Hãy mở Console bằng địa chỉ IP của máy.")
    try:
        ma, _, _c = FG.camera_cho(n)
    except (OSError, ValueError):
        ma = 503
    if ma == 503:
        return tb("Camera đang khởi động", "Chờ khoảng 30 giây rồi tải lại trang.")
    if ma != 200:
        if n and n.get("nc") and not n["nc"].super_admin and not n.get("mfa_da_cai"):
            return tb("Camera", 'Cần bật xác thực hai lớp trước khi xem camera: <a href="/tai-khoan">Tài khoản</a>.')
        return tb("Chưa được cấp camera nào", "Nhờ quản trị tick camera cho nhóm của bạn trong Role Management.")
    if (r := WT.chuyen_https()) is not None:
        return r
    origin = WZ.url_khung(request.host, cong=FG.CONG_WEB)[0]
    return WT.khung_nguon_rieng(origin, origin + "/", "/camera", "Camera")


def register_camera(app):
    for ten, fn in (("bat", bat), ("tat", tat)):
        app.add_url_rule("/he-thong-dich-vu/camera/" + ten, "camera_" + ten, fn, methods=["POST"])
    app.add_url_rule("/camera", "camera_vao", vao)
