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
    from consolesystem.features.settings import camera_trang as CT
    from consolesystem.features.settings import zabbix_trang as ZT
    from consolesystem.features.settings import wazuh_trang as WT
    t = GS.trang_thai()
    m = '<div class="msg %s">%s</div>' % ("ok" if ok else "err", _E(msg)) if msg else ""
    if t["bat"]:
        if not t["nginx_ok"]:       # nginx hong luc khoi dong -> conf bi go: Kuma van chay nhung menu Giam sat khong vao duoc
            tt = "Đang bật nhưng <b>LỖI</b>: thiếu tệp cấu hình nginx của Uptime Kuma (nginx báo lỗi lúc khởi động nên đã bị gỡ). Menu Uptime Kuma chưa vào được: bấm <b>Tắt</b> rồi <b>Bật</b> lại, hoặc xem <code>nginx -t</code>."
        else:
            tt = ("Đang bật, dịch vụ <b>%s</b>." % ("chạy bình thường" if t["chay"] and t["san_sang"] else "KHÔNG chạy hoặc chưa sẵn sàng (xem nhật ký: <code>journalctl -u %s</code>)" % GS.DICH_VU))
        nut = _form("tat", "Tắt Uptime Kuma", "btn gray")
        ghi = '<p>Mở: <b>menu Uptime Kuma</b> (hiện ngay trong Console, không mở cổng hay tên miền khác).</p>'
    else:
        tt = "Đang tắt (mặc định)."
        ly = t["dieu_kien"]
        td = GS.doc_tien_do()
        if td.get("dang"):      # cai Kuma o nen (may chua co Kuma): trang tu tai lai moi 10 giay
            tt = '<b>Đang cài Uptime Kuma:</b> %s <meta http-equiv="refresh" content="10">' % _E(td.get("buoc", ""))
            ly = ["Đang cài, vui lòng chờ."]
        elif td.get("buoc") and not td.get("ok", True):
            m = '<div class="msg err">%s</div>' % _E(td.get("tb", "")) + m
        nut = _form("bat", "Bật Uptime Kuma") if not ly else ""
        ghi = ('<div class="msg err">Chưa bật được:<ul>%s</ul></div>' % "".join("<li>%s</li>" % _E(x) for x in ly)) if ly and not td.get("dang") else ""
    return render_page(m + WT.the(them) + f"""<div class="card"><h3>Uptime Kuma · chỉ Super Admin</h3>
<p>{tt}</p>{ghi}<p>{nut}</p></div>""" + CT.the() + ZT.the(), active="/he-thong-dich-vu", title="Tổng quan dịch vụ")


def xem():
    from consolesystem.features.settings import wazuh_trang as WT
    r = WT.dang_xuat_sau_bat()
    return trang() if r is None else r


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
        '<iframe src="/giam-sat/app/" title="Uptime Kuma" allowfullscreen '
        'onload="try{var p=this.contentWindow.location.pathname;if(p.indexOf(\'/giam-sat/app/\')!==0){location.href=p.indexOf(\'/login\')===0?\'/login\':\'/giam-sat\'}}catch(e){}"></iframe></div>')


def _thong_bao(tieu_de, noi_dung):
    return render_page('<div class="card"><h3>%s</h3><p>%s</p></div>' % (tieu_de, noi_dung), active="/giam-sat", title="Uptime Kuma")


def vao():
    """Muc menu: trang Console (co menu) chua khung cung nguon tro /giam-sat/app/. Quyen da kiem boi bang quyen (chuc nang 'giam-sat'); nginx kiem lai o MOI request vao /giam-sat/app/.
    Tat / Kuma chua chay / man hinh Pi: thong bao ro (khong co khung nen khong lap tai)."""
    from consolesystem.web import auth as _auth
    n = _auth.nguoi_hien_tai()
    if n is not None and n.get("cuc_bo"):
        return _thong_bao("Uptime Kuma", "Màn hình gắn trên thiết bị không mở được Uptime Kuma (cần đăng nhập). Hãy mở Console bằng trình duyệt trên máy khác.")
    if not GS.dang_bat():
        mo = ' Super Admin bật tại <a href="/he-thong-dich-vu">Hệ thống dịch vụ → Tổng quan dịch vụ</a>.' if _auth.la_quan_tri() else " Liên hệ Super Admin để bật."
        return _thong_bao("Uptime Kuma đang tắt", "Uptime Kuma chưa được bật trên máy này." + mo)
    if not GS.san_sang():
        return _thong_bao("Uptime Kuma chưa sẵn sàng", "Dịch vụ Uptime Kuma đang khởi động hoặc đã dừng. Chờ ít phút rồi tải lại trang; nếu vẫn lỗi, báo quản trị viên (xem nhật ký <code>journalctl -u %s</code>)." % GS.DICH_VU)
    return render_page(_VAO, active="/giam-sat", title="Uptime Kuma", extra_css=_CSS, an_tieu_de=True)


def register_giam_sat(app):
    app.add_url_rule("/he-thong-dich-vu", "giam_sat_trang", xem)
    app.add_url_rule("/he-thong-dich-vu/giam-sat/bat", "giam_sat_bat", bat, methods=["POST"])
    app.add_url_rule("/he-thong-dich-vu/giam-sat/tat", "giam_sat_tat", tat, methods=["POST"])
    # duong cu (kuma-1..7): GET chuyen huong, POST van chay (nut/cong cu cu); van SUPER trong phan_quyen
    app.add_url_rule("/settings/giam-sat", "giam_sat_cu", lambda: redirect("/he-thong-dich-vu", 302))
    app.add_url_rule("/settings/giam-sat/bat", "giam_sat_bat_cu", bat, methods=["POST"])
    app.add_url_rule("/settings/giam-sat/tat", "giam_sat_tat_cu", tat, methods=["POST"])
    app.add_url_rule("/giam-sat", "giam_sat_vao", vao)
