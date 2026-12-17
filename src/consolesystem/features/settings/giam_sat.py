# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Trang /settings/giam-sat (chi Super Admin): bat/tat Giam sat (Uptime Kuma goc) + /giam-sat (muc menu) chuyen sang cong ngoai. Logic: core/giamsat.py."""
import html
from urllib.parse import urlsplit

from flask import abort, redirect, request

from consolesystem.core import giamsat as GS
from consolesystem.web import csrf as CSRF
from ui.layout import render_page

_E = html.escape


def _form(hanh_dong, nut, cls="btn"):
    return ('<form method="post" action="/settings/giam-sat/%s" style="display:inline"><input type="hidden" name="csrf" value="%s"><button class="%s" type="submit">%s</button></form>'
            % (hanh_dong, _E(CSRF.token()), cls, nut))


def trang(msg="", ok=True):
    t = GS.trang_thai()
    m = '<div class="msg %s">%s</div>' % ("ok" if ok else "err", _E(msg)) if msg else ""
    if t["bat"]:
        tt = ("Đang bật, dịch vụ <b>%s</b>." % ("chạy bình thường" if t["chay"] and t["san_sang"] else "KHÔNG chạy hoặc chưa sẵn sàng (xem nhật ký: <code>journalctl -u %s</code>)" % GS.DICH_VU))
        nut = _form("tat", "Tắt Giám sát", "btn gray")
        ghi = '<p>Mở: <b>menu Giám sát</b> (thẻ mới) hoặc cổng <code>https://&lt;địa chỉ máy này&gt;:%d/</code>.</p>' % t["cong"]
    else:
        tt = "Đang tắt (mặc định)."
        ly = t["dieu_kien"]
        nut = _form("bat", "Bật Giám sát") if not ly else ""
        ghi = ('<div class="msg err">Chưa bật được:<ul>%s</ul></div>' % "".join("<li>%s</li>" % _E(x) for x in ly)) if ly else ""
    return render_page(m + f"""<div class="card"><h3>Giám sát (Uptime Kuma) · chỉ Super Admin</h3>
<p>{tt}</p>{ghi}<p>{nut}</p></div>
<div class="card"><h3>Cần biết trước khi bật</h3><ul>
<li>Chạy <b>Uptime Kuma nguyên bản</b> (không sửa mã), cổng <b>{t["cong"]}</b> HTTPS. <b>Phải bật HTTPS cho Console trước</b>; đăng nhập Console bằng https rồi mới mở Giám sát.</li>
<li>Uptime Kuma không có phân quyền: <b>ai vào được là toàn quyền</b> (thêm, xóa giám sát, xem khóa gửi cảnh báo). Chỉ Super Admin và người được tick quyền
<b>“Giám sát”</b> trong Role Management mới vào được (nhóm Quản trị tạo sẵn <b>không</b> có quyền này). Cần bật xác thực 2 lớp theo cài đặt Console; phiên hết hạn sau 8 giờ không thao tác.</li>
<li>Trang Uptime Kuma <b>đang mở vẫn chạy</b> sau khi đăng xuất Console hoặc quá 8 giờ (chỉ kiểm quyền lúc mở kết nối). Khi thu quyền, khóa hoặc xóa người dùng,
Console khởi động lại Uptime Kuma để cắt ngay (riêng việc gỡ khỏi nhóm sudo/root của hệ điều hành thì chưa phát hiện).</li>
<li>Duy nhất <code>/api/push/&lt;mã&gt;</code> không cần đăng nhập (để máy khác tự báo còn sống). Trang trạng thái công khai và huy hiệu <b>không</b> mở.</li>
<li>Dữ liệu ở <code>{_E(t["du_lieu"])}</code>, nằm trong sao lưu của Console. <b>Gói sao lưu này chứa khóa/mã gửi cảnh báo của Uptime Kuma</b> (Telegram, email, webhook...): cất như mật khẩu.</li>
<li>Kiểu giám sát cần trình duyệt Chromium hoặc Docker không có sẵn. Uptime Kuma gọi được mọi địa chỉ mà máy này gọi được.</li>
</ul></div>""", active="/settings", title="Giám sát")


def bat():
    if not CSRF.hop_le():
        return CSRF.tu_choi()
    ok, tb = GS.bat()
    return trang(tb, ok)


def tat():
    if not CSRF.hop_le():
        return CSRF.tu_choi()
    ok, tb = GS.tat()
    return trang(tb, ok)


def vao():
    """Muc menu: sang cong ngoai cung host. Quyen da kiem boi bang quyen (chuc nang 'giam-sat'); tat thi khong co gi de mo."""
    if not GS.dang_bat():
        abort(404)
    host = urlsplit("//" + request.host).hostname or ""
    return redirect("https://%s:%d/" % (("[%s]" % host) if ":" in host else host, GS.CONG_NGOAI))


def register_giam_sat(app):
    app.add_url_rule("/settings/giam-sat", "giam_sat_trang", trang)
    app.add_url_rule("/settings/giam-sat/bat", "giam_sat_bat", bat, methods=["POST"])
    app.add_url_rule("/settings/giam-sat/tat", "giam_sat_tat", tat, methods=["POST"])
    app.add_url_rule("/giam-sat", "giam_sat_vao", vao)
