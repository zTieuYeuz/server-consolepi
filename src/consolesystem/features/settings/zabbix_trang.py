# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Zabbix trong "He thong dich vu" (chi Super Admin bat/tat/go) + muc menu /zabbix (khung tro nguon rieng cong 8448, theo quyen "zabbix" va nhom may duoc tick). Logic: core/zabbix.py, core/zabbix_quyen.py."""
import html

from flask import request, session

from consolesystem.core import wazuh as WZ
from consolesystem.core import zabbix as ZB
from consolesystem.core import zabbix_quyen as ZQ
from consolesystem.features.settings import wazuh_trang as WT
from consolesystem.web import csrf as CSRF
from ui.layout import render_page

_E = html.escape


def _form(hanh_dong, nut, cls="btn", hoi=""):
    return ('<form method="post" action="/he-thong-dich-vu/zabbix/%s" style="display:inline"%s><input type="hidden" name="csrf" value="%s"><button class="%s" type="submit">%s</button></form>'
            % (hanh_dong, ' onsubmit="return confirm(this.dataset.hoi);" data-hoi="%s"' % _E(hoi, quote=True) if hoi else "", _E(CSRF.token()), cls, nut))


def _gb(b):
    return "%.1f GB" % (b / 1024 ** 3) if b >= 1024 ** 3 else "%d MB" % (b // 1024 ** 2)


def the():
    t = ZB.trang_thai()
    td = t["tien_do"]
    if not td.get("xong", True):
        return ('<meta http-equiv="refresh" content="5;url=/he-thong-dich-vu?tab=zabbix"><div class="card"><h3>Zabbix · đang xử lý</h3><p>%s (%s%%)</p><progress max="100" value="%d"></progress></div>'
                % (_E(str(td.get("buoc", ""))), td.get("pct", 0), int(td.get("pct", 0))))
    loi = '<div class="msg err">Zabbix: lần gần nhất lỗi ở bước “%s”: %s</div>' % (_E(str(td.get("buoc", ""))), _E(str(td.get("tb", "")))) if not td.get("ok", True) else ""
    go = _form("go", "Gỡ hẳn Zabbix", "btn gray", "Gỡ hẳn Zabbix? Toàn bộ dữ liệu giám sát (số liệu, máy, nhóm máy, tài khoản Zabbix) sẽ bị XÓA và không khôi phục được. Wazuh, Uptime Kuma, Camera và Docker của bạn không bị đụng tới.")
    if t["bat"]:
        tt = "Đang bật, <b>%s</b>. Zabbix %s." % ("chạy bình thường" if t["san_sang"] and t["nginx_ok"] else "đang khởi động hoặc lỗi (xem: docker logs %s)" % ZB.container("server"), _E(t["phien_ban"]))
        than = ('<p>Mở mục <b>Zabbix</b> trong menu để tạo nhóm máy và thêm máy. Cấp cho người xem: <b>Role Management</b>, chức năng Zabbix, tick từng nhóm máy (mặc định không ai có).</p>'
                '<p>Số liệu giữ chi tiết 90 ngày, tổng hợp theo giờ 1 năm (khoảng 1 GB mỗi máy cho 90 ngày).%s</p>' % (" Cơ sở dữ liệu đang dùng <b>%s</b>." % _gb(t["db_byte"]) if t["db_byte"] else ""))
        if t["canh_bao_o"]:
            than += '<div class="msg err">%s</div>' % _E(t["canh_bao_o"])
        nut = _form("tat", "Tắt Zabbix (giữ dữ liệu)", "btn gray") + " " + go
    else:
        tt = "Đang tắt (mặc định). Giám sát sâu từng máy (CPU, RAM, ổ đĩa, dịch vụ), mỗi người chỉ thấy nhóm máy được cấp."
        ly = t["dieu_kien"]
        than = '<div class="msg err">Chưa bật được:<ul>%s</ul></div>' % "".join("<li>%s</li>" % _E(x) for x in ly) if ly else ""
        nut = "" if ly else _form("bat", "Bật Zabbix")
        if t["pi"]:
            than = '<p>Zabbix không chạy trên Raspberry Pi (máy arm64), nên nút Bật bị ẩn.</p>'
        elif ZB.os.path.isdir(ZB.dir_du_lieu_lon()):
            nut += " " + go          # da tung bat: con du lieu, cho phep go han
    return '%s<div class="card"><h3>Zabbix · chỉ Super Admin</h3><p>%s</p>%s<p>%s</p></div>' % (loi, tt, than, nut)


def bat():
    def f():
        ok, tb = ZB.bat()
        if ok:
            session["zb_cho_bat"] = 1
        return ok, tb + (" Khi cài xong, Console sẽ tự đăng xuất và nhắc đăng nhập lại." if ok else "")
    return WT._hanh_dong(f, "zabbix")


def tat():
    return WT._hanh_dong(ZB.tat, "zabbix")


def go():
    return WT._hanh_dong(ZB.go_han, "zabbix")


def vao():
    """Muc menu Zabbix. nginx cua nguon Zabbix kiem lai quyen o MOI request; day chi de bao ro ly do."""
    from consolesystem.web import auth as _auth
    if (r := WT.dang_xuat_sau_bat()) is not None:
        return r
    n = _auth.nguoi_hien_tai()
    tb = lambda tt, nd: render_page('<div class="card"><h3>%s</h3><p>%s</p></div>' % (tt, nd), active="/zabbix", title="Zabbix")      # noqa: E731
    if n is not None and n.get("cuc_bo"):
        return tb("Zabbix", "Màn hình gắn trên thiết bị không mở được Zabbix (cần đăng nhập). Hãy mở Console bằng trình duyệt trên máy khác.")
    if not ZB.dang_bat():
        return tb("Zabbix đang tắt", "Zabbix chưa được bật trên máy này." + (' Super Admin bật tại <a href="/he-thong-dich-vu">Hệ thống dịch vụ</a>.' if _auth.la_quan_tri() else " Liên hệ Super Admin."))
    if request.headers.get("Cf-Ray") or request.headers.get("Cf-Connecting-Ip"):
        return tb("Zabbix", "Bản này chỉ mở Zabbix trong mạng nội bộ. Hãy mở Console bằng địa chỉ IP của máy.")
    try:
        ma, _, _g = ZQ.nhom_cho(n)
    except ZQ.LoiZabbix:
        ma = 503
    if ma == 503:
        return tb("Zabbix đang khởi động", "Chờ khoảng 30 giây rồi tải lại trang. Nếu vẫn lỗi, báo quản trị viên (Console chưa đồng bộ được quyền với Zabbix nên không cho vào).")
    if ma != 200:
        if n and n.get("nc") and not n["nc"].super_admin and not n.get("mfa_da_cai"):
            return tb("Zabbix", 'Cần bật xác thực hai lớp trước khi xem Zabbix: <a href="/tai-khoan">Tài khoản</a>.')
        return tb("Chưa được cấp nhóm máy nào", "Nhờ quản trị tick nhóm máy cho nhóm của bạn trong Role Management.")
    if (r := WT.chuyen_https()) is not None:
        return r
    origin = WZ.url_khung(request.host, cong=ZB.CONG_WEB)[0]
    return WT.khung_nguon_rieng(origin, origin + "/", "/zabbix", "Zabbix")


def register_zabbix(app):
    for ten, fn in (("bat", bat), ("tat", tat), ("go", go)):
        app.add_url_rule("/he-thong-dich-vu/zabbix/" + ten, "zabbix_" + ten, fn, methods=["POST"])
    app.add_url_rule("/zabbix", "zabbix_vao", vao)
