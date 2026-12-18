# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Wazuh trong "He thong dich vu" (chi Super Admin bat/tat/cap nhat) + muc menu /wazuh-vao (khung tro /wazuh/, theo quyen 'wazuh'). Logic: core/wazuh.py."""
import html
import ipaddress
import socket

from flask import request

from consolesystem.core import wazuh as WZ
from consolesystem.web import csrf as CSRF
from ui.layout import render_page

_E = html.escape


def _form(hanh_dong, nut, cls="btn", them=""):
    return ('<form method="post" action="/he-thong-dich-vu/wazuh/%s" style="display:inline"><input type="hidden" name="csrf" value="%s">%s<button class="%s" type="submit">%s</button></form>'
            % (hanh_dong, _E(CSRF.token()), them, cls, nut))


def _ip_may():
    h = (request.host or "").rsplit(":", 1)[0].strip("[]")
    try:
        return str(ipaddress.ip_address(h))
    except ValueError:
        pass
    try:                                    # dia chi nguon khi di ra mang (khong gui goi nao)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
    except OSError:
        return ""


def the(lenh=""):
    """The Wazuh trong trang Tong quan dich vu. `lenh` = khoi lenh cai agent vua tao (HTML da escape)."""
    t = WZ.trang_thai()
    td = t["tien_do"]
    dang_chay_nen = not td.get("xong", True)
    if dang_chay_nen:
        return ('<meta http-equiv="refresh" content="5"><div class="card"><h3>Wazuh · đang xử lý</h3><p>%s (%s%%)</p><progress max="100" value="%s"></progress></div>'
                % (_E(str(td.get("buoc", ""))), td.get("pct", 0), int(td.get("pct", 0))))
    loi_job = '<div class="msg err">Lần gần nhất lỗi ở bước “%s”: %s</div>' % (_E(str(td.get("buoc", ""))), _E(str(td.get("tb", "")))) if not td.get("ok", True) else ""
    if t["bat"]:
        tt = "Đang bật, <b>%s</b>. Phiên bản %s." % ("chạy bình thường" if t["san_sang"] and t["nginx_ok"] else "CHƯA sẵn sàng (xem docker logs)", _E(t["phien_ban"] or "?"))
        from consolesystem.core import wazuh_syslog as SL
        sy = SL.trang_thai()
        sys_bat, dai = sy["bat"], sy["dai"]
        sl = ('<p>Nhận syslog (514 UDP/TCP): <b>%s</b>%s. %s %s<br><small>Cách làm (Wazuh 5.0 không nhận syslog trực tiếp): rsyslog chính thức trong container nhận từ switch, ghi ra tệp; agent Wazuh cục bộ đọc tệp gửi về manager. '
              'Không đụng rsyslog/journald của máy. Sự kiện thấy trong Wazuh Dashboard (agent “console-syslog”, IP switch nằm trong dòng log).</small></p>'
              % ("BẬT từ " + _E(dai) if sys_bat else "tắt", (" · rsyslog: %s · agent: %s" % ("chạy" if sy["rsyslog"] else "<b>KHÔNG chạy</b>", "chạy" if sy["agent"] else "<b>KHÔNG chạy</b>")) if sys_bat else "",
                 _form("syslog-bat", "Bật syslog", "btn", '<input name="dai" placeholder="IP hoặc dải, vd 192.168.1.0/24" required maxlength="50"> '),
                 _form("syslog-tat", "Tắt syslog", "btn gray") if sys_bat else ""))
        nut = (_form("tat", "Tắt Wazuh (giữ dữ liệu)", "btn gray") + " " + _form("cap-nhat", "Kiểm tra và cập nhật Wazuh") + " " +
               _form("lenh-agent", "Tạo lệnh cài agent", "btn", '<input name="ip" value="%s" maxlength="45" size="16"> ' % _E(_ip_may())))
        ghi = sl + lenh
    else:
        tt = "Đang tắt (mặc định). Dữ liệu cũ (nếu có) vẫn được giữ."
        ly = t["dieu_kien"]
        nut = _form("bat", "Bật Wazuh") if not ly else ""
        ghi = ('<div class="msg err">Chưa bật được:<ul>%s</ul></div>' % "".join("<li>%s</li>" % _E(x) for x in ly)) if ly else ""
    return f"""{loi_job}<div class="card"><h3>Wazuh (an ninh, SIEM) · chỉ Super Admin</h3><p>{tt}</p>{ghi}<p>{nut}</p>
<ul><li>Bật sẽ <b>tải Docker và ảnh Wazuh từ Internet</b> (nhiều GB), cần máy từ 8 GB RAM. Mở qua mục <b>Wazuh</b> trong menu (cùng đăng nhập Console).</li>
<li>Dữ liệu ở <code style="overflow-wrap:anywhere">{_E(t["du_lieu"])}</code> (cấu hình, khóa agent, chứng chỉ: có trong sao lưu) và <code style="overflow-wrap:anywhere">{_E(t["du_lieu_lon"])}</code> (Indexer: lớn, <b>không</b> có trong sao lưu).</li>
<li>Cổng mở ra mạng: 1514, 1517 (agent), 514 chỉ khi bật syslog. Các cổng 9200, 5601, 55000 chỉ dùng nội bộ.</li></ul></div>"""


def _hanh_dong(fn):
    from consolesystem.features.settings import giam_sat as GSP
    if not CSRF.hop_le():
        return CSRF.tu_choi()
    ok, tb = fn()
    return GSP.trang(tb, ok)


def bat():
    return _hanh_dong(WZ.bat)


def tat():
    return _hanh_dong(WZ.tat)


def cap_nhat():
    def f():
        moi, loi = WZ.kiem_ban_moi()
        if loi:
            return False, loi
        if not moi:
            return True, "Wazuh đã là bản mới nhất cùng dòng chính (%s)." % WZ.ban_dang_chay()
        return (True, "Đang cập nhật lên %s ở nền (có lưu cấu hình trước; hỏng sẽ tự quay về bản cũ)." % moi) if WZ.cap_nhat_nen(moi) else (False, "Đang có việc khác chạy.")
    return _hanh_dong(f)


def syslog_bat():
    return _hanh_dong(lambda: WZ.dat_syslog(True, (request.form.get("dai") or "").strip()))


def syslog_tat():
    return _hanh_dong(lambda: WZ.dat_syslog(False))


def lenh_agent():
    from consolesystem.features.settings import giam_sat as GSP
    if not CSRF.hop_le():
        return CSRF.tu_choi()
    ip = (request.form.get("ip") or "").strip()
    bm = WZ.bao_dam_bi_mat()
    tok, loi = WZ.tao_token_agent(ip, bm["WAZUH_MANAGER_API_PASSWORD"]) if _ip_ok(ip) else (None, "Địa chỉ máy Console không hợp lệ.")
    if not tok:
        return GSP.trang(loi, False)
    w, l = WZ.lenh_cai_agent(ip, WZ.ban_dang_chay() or WZ.PHIEN_BAN, tok)
    khoi = ('<div class="card"><h4>Lệnh cài agent (token dùng 1 lần, hết hạn sau 24 giờ, chứa địa chỉ %s)</h4><p>Windows (PowerShell quản trị):</p><pre style="white-space:pre-wrap;overflow-wrap:anywhere">%s</pre>'
            '<p>Linux (deb):</p><pre style="white-space:pre-wrap;overflow-wrap:anywhere">%s</pre></div>' % (_E(ip), _E(w), _E(l)))
    return GSP.trang("", True, khoi)


def _ip_ok(ip):
    try:
        ipaddress.ip_address(ip)
        return True
    except ValueError:
        return False


_CSS = (".gs-khung{display:flex;flex-direction:column;height:calc(100vh - 130px);height:calc(100dvh - 130px);min-height:420px;border-radius:10px;overflow:hidden}"
        ".gs-khung iframe{flex:1;width:100%;border:0;background:#fff}")


def vao():
    """Muc menu Wazuh: trang Console co khung cung nguon tro /wazuh/. Quyen kiem boi bang quyen; nginx kiem lai o MOI request."""
    from consolesystem.web import auth as _auth
    n = _auth.nguoi_hien_tai()
    tb = lambda tt, nd: render_page('<div class="card"><h3>%s</h3><p>%s</p></div>' % (tt, nd), active="/wazuh-vao", title="Wazuh")      # noqa: E731
    if n is not None and n.get("cuc_bo"):
        return tb("Wazuh", "Màn hình gắn trên thiết bị không mở được Wazuh (cần đăng nhập). Hãy mở Console bằng trình duyệt trên máy khác.")
    if not WZ.dang_bat():
        return tb("Wazuh đang tắt", "Wazuh chưa được bật trên máy này." + (' Super Admin bật tại <a href="/he-thong-dich-vu">Hệ thống dịch vụ</a>.' if _auth.la_quan_tri() else " Liên hệ Super Admin."))
    if not WZ.san_sang():
        return tb("Wazuh chưa sẵn sàng", "Wazuh đang khởi động hoặc đã dừng. Chờ ít phút rồi tải lại.")
    return render_page('<div class="gs-khung"><iframe src="/wazuh/" title="Wazuh"></iframe></div>', active="/wazuh-vao", title="Wazuh", extra_css=_CSS, an_tieu_de=True)


def register_wazuh(app):
    for ten, fn in (("bat", bat), ("tat", tat), ("cap-nhat", cap_nhat), ("syslog-bat", syslog_bat), ("syslog-tat", syslog_tat), ("lenh-agent", lenh_agent)):
        app.add_url_rule("/he-thong-dich-vu/wazuh/" + ten, "wazuh_" + ten.replace("-", "_"), fn, methods=["POST"])
    app.add_url_rule("/wazuh-vao", "wazuh_vao", vao)
