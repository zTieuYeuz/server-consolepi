# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Trang /he-thong-dich-vu "Tong quan dich vu" (chi Super Admin; duong cu /settings/giam-sat chuyen huong): bat/tat Giam sat (Uptime Kuma) + /giam-sat (muc menu): trang Console co khung tro /giam-sat/app/ (Kuma NAM TRONG Console). Logic: core/giamsat.py."""
import html

from flask import redirect

from consolesystem.core import giamsat as GS
from consolesystem.web import csrf as CSRF
from ui.layout import render_page

_E = html.escape


def _form(hanh_dong, nut, cls="btn"):
    return ('<form method="post" action="/he-thong-dich-vu/giam-sat/%s" style="display:inline"><input type="hidden" name="csrf" value="%s"><button class="%s" type="submit">%s</button></form>'
            % (hanh_dong, _E(CSRF.token()), cls, nut))


def trang(msg="", ok=True, them=""):
    from consolesystem.features.settings import wazuh_trang as WT
    t = GS.trang_thai()
    m = '<div class="msg %s">%s</div>' % ("ok" if ok else "err", _E(msg)) if msg else ""
    if t["bat"]:
        if not t["nginx_ok"]:       # nginx hong luc khoi dong -> conf bi go: Kuma van chay nhung menu Giam sat khong vao duoc
            tt = "Đang bật nhưng <b>LỖI</b>: thiếu tệp cấu hình nginx của Giám sát (nginx báo lỗi lúc khởi động nên đã bị gỡ). Menu Giám sát chưa vào được: bấm <b>Tắt</b> rồi <b>Bật</b> lại, hoặc xem <code>nginx -t</code>."
        else:
            tt = ("Đang bật, dịch vụ <b>%s</b>." % ("chạy bình thường" if t["chay"] and t["san_sang"] else "KHÔNG chạy hoặc chưa sẵn sàng (xem nhật ký: <code>journalctl -u %s</code>)" % GS.DICH_VU))
        nut = _form("tat", "Tắt Giám sát", "btn gray")
        ghi = '<p>Mở: <b>menu Giám sát</b> (hiện ngay trong Console, không mở cổng hay tên miền khác).</p>'
    else:
        tt = "Đang tắt (mặc định)."
        ly = t["dieu_kien"]
        td = GS.doc_tien_do()
        if td.get("dang"):      # cai Kuma o nen (may chua co Kuma): trang tu tai lai moi 10 giay
            tt = '<b>Đang cài Uptime Kuma:</b> %s <meta http-equiv="refresh" content="10">' % _E(td.get("buoc", ""))
            ly = ["Đang cài, vui lòng chờ."]
        elif td.get("buoc") and not td.get("ok", True):
            m = '<div class="msg err">%s</div>' % _E(td.get("tb", "")) + m
        nut = _form("bat", "Bật Giám sát") if not ly else ""
        ghi = ('<div class="msg err">Chưa bật được:<ul>%s</ul></div>' % "".join("<li>%s</li>" % _E(x) for x in ly)) if ly and not td.get("dang") else ""
    return render_page(m + WT.the(them) + f"""<div class="card"><h3>Giám sát (Uptime Kuma) · chỉ Super Admin</h3>
<p>{tt}</p>{ghi}<p>{nut}</p></div>
<div class="card"><h3>Cần biết trước khi bật</h3><ul>
<li>Uptime Kuma <b>nằm trong Console</b> (cùng địa chỉ, cùng đăng nhập): bấm mục <b>Giám sát</b> trong menu. Không có cổng hay tên miền riêng; mở được qua cổng nào của Console thì Giám sát mở được qua cổng đó.</li>
<li>Uptime Kuma không có phân quyền: <b>ai vào được là toàn quyền</b> (thêm, xóa giám sát, xem khóa gửi cảnh báo, và vì cùng địa chỉ với Console nên coi như ngang quyền quản trị máy). Chỉ Super Admin và người được tick quyền
<b>“Giám sát”</b> trong Role Management mới vào được (nhóm Quản trị tạo sẵn <b>không</b> có quyền này); người không phải Super Admin <b>phải bật xác thực 2 lớp</b>. Phiên đăng nhập hết sau 8 giờ không thao tác.</li>
<li>Trang Uptime Kuma <b>đang mở vẫn chạy</b> sau khi đăng xuất Console hoặc quá 8 giờ cho tới khi tải lại (chỉ kiểm quyền lúc mở kết nối; tải lại trang sẽ bị đưa về đăng nhập). Khi thu quyền, khóa hoặc xóa người dùng,
Console khởi động lại Uptime Kuma để cắt ngay (riêng việc gỡ khỏi nhóm sudo/root của hệ điều hành thì chưa phát hiện).</li>
<li>Duy nhất <code>/giam-sat/app/api/push/&lt;mã&gt;</code> không cần đăng nhập (để máy khác tự báo còn sống). Trang trạng thái công khai và huy hiệu <b>không</b> mở ra ngoài: cần đăng nhập Console. Kuma chạy dưới đường dẫn con nên: ô “Primary Base URL” trong Cài đặt Kuma nên là địa chỉ Console (ví dụ <code>https://may-chu</code>); đường dẫn <code>/giam-sat/app</code> tự được thêm khi tạo liên kết.</li>
<li>Lần bật đầu tiên Console tự cài Uptime Kuma (cần Internet, vài phút; cài thêm Node.js bằng apt nếu thiếu). Giao diện Kuma bị CSP chặt (không script nội tuyến/eval); vì vậy Kuma bản gốc không dùng được ở đây — dùng bản đã vá do <code>tools/cai-uptime-kuma.sh</code> dựng. Tính năng <b>Analytics</b> của trang trạng thái bị tắt.</li>
<li>Dữ liệu ở <code style="overflow-wrap:anywhere">{_E(t["du_lieu"])}</code>, nằm trong sao lưu của Console. <b>Gói sao lưu này chứa khóa/mã gửi cảnh báo của Uptime Kuma</b> (Telegram, email, webhook...): cất như mật khẩu.</li>
<li>Kiểu giám sát cần trình duyệt Chromium hoặc Docker không có sẵn. Uptime Kuma gọi được mọi địa chỉ mà máy này gọi được (trừ các cổng nội bộ của Console).</li>
</ul></div>""", active="/he-thong-dich-vu", title="Tổng quan dịch vụ")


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


_CSS = (".content:has(.gs-khung),body.cd-cu .content:has(.gs-khung){max-width:none!important}"
        ".gs-khung{display:flex;flex-direction:column;height:calc(100vh - 130px);height:calc(100dvh - 130px);min-height:420px;background:var(--nen-the,#0b0e14);border-radius:10px;overflow:hidden}"
        ".gs-bar{display:flex;align-items:center;gap:8px;padding:6px 8px;justify-content:flex-end}"
        ".gs-khung iframe{flex:1;width:100%;border:0;background:#fff}"
        ".gs-khung:fullscreen{height:100vh;border-radius:0}")
_VAO = ('<div class="gs-khung" id="gs-khung"><div class="gs-bar"><button type="button" class="btn gray" id="gs-fs" title="Toàn màn hình"'
        ' onclick="var k=document.getElementById(\'gs-khung\');if(k.requestFullscreen){k.requestFullscreen()}else{location.href=\'/giam-sat/app/\'}">⛶ Toàn màn hình</button></div>'
        # khung doi sang trang khac nguon app (phien het han -> /login): dua ca trang ve do, khong long Console trong khung
        '<iframe src="/giam-sat/app/" title="Giám sát (Uptime Kuma)" allowfullscreen '
        'onload="try{var p=this.contentWindow.location.pathname;if(p.indexOf(\'/giam-sat/app/\')!==0){location.href=p.indexOf(\'/login\')===0?\'/login\':\'/giam-sat\'}}catch(e){}"></iframe></div>')


def _thong_bao(tieu_de, noi_dung):
    return render_page('<div class="card"><h3>%s</h3><p>%s</p></div>' % (tieu_de, noi_dung), active="/giam-sat", title="Giám sát")


def vao():
    """Muc menu: trang Console (co menu) chua khung cung nguon tro /giam-sat/app/. Quyen da kiem boi bang quyen (chuc nang 'giam-sat'); nginx kiem lai o MOI request vao /giam-sat/app/.
    Tat / Kuma chua chay / man hinh Pi: thong bao ro (khong co khung nen khong lap tai)."""
    from consolesystem.web import auth as _auth
    n = _auth.nguoi_hien_tai()
    if n is not None and n.get("cuc_bo"):
        return _thong_bao("Giám sát", "Màn hình gắn trên thiết bị không mở được Giám sát (cần đăng nhập). Hãy mở Console bằng trình duyệt trên máy khác.")
    if not GS.dang_bat():
        mo = ' Super Admin bật tại <a href="/he-thong-dich-vu">Hệ thống dịch vụ → Tổng quan dịch vụ</a>.' if _auth.la_quan_tri() else " Liên hệ Super Admin để bật."
        return _thong_bao("Giám sát đang tắt", "Uptime Kuma chưa được bật trên máy này." + mo)
    if not GS.san_sang():
        return _thong_bao("Giám sát chưa sẵn sàng", "Dịch vụ Uptime Kuma đang khởi động hoặc đã dừng. Chờ ít phút rồi tải lại trang; nếu vẫn lỗi, báo quản trị viên (xem nhật ký <code>journalctl -u %s</code>)." % GS.DICH_VU)
    return render_page(_VAO, active="/giam-sat", title="Giám sát", extra_css=_CSS, an_tieu_de=True)


def register_giam_sat(app):
    app.add_url_rule("/he-thong-dich-vu", "giam_sat_trang", trang)
    app.add_url_rule("/he-thong-dich-vu/giam-sat/bat", "giam_sat_bat", bat, methods=["POST"])
    app.add_url_rule("/he-thong-dich-vu/giam-sat/tat", "giam_sat_tat", tat, methods=["POST"])
    # duong cu (kuma-1..7): GET chuyen huong, POST van chay (nut/cong cu cu); van SUPER trong phan_quyen
    app.add_url_rule("/settings/giam-sat", "giam_sat_cu", lambda: redirect("/he-thong-dich-vu", 302))
    app.add_url_rule("/settings/giam-sat/bat", "giam_sat_bat_cu", bat, methods=["POST"])
    app.add_url_rule("/settings/giam-sat/tat", "giam_sat_tat_cu", tat, methods=["POST"])
    app.add_url_rule("/giam-sat", "giam_sat_vao", vao)
