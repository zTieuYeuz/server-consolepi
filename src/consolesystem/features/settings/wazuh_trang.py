# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Wazuh trong "He thong dich vu" (chi Super Admin bat/tat/cap nhat) + muc menu /wazuh-vao (khung tro NGUON RIENG cua Wazuh, cong 8446 hoac ten phu Cloudflare; theo quyen 'wazuh'). Logic: core/wazuh.py."""
import html
import ipaddress
import socket

from flask import make_response, redirect, request, session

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
        return ('<meta http-equiv="refresh" content="5;url=/he-thong-dich-vu?tab=wazuh"><div class="card"><h3>Wazuh · đang xử lý</h3><p>%s (%s%%)</p><progress max="100" value="%s"></progress></div>'
                % (_E(str(td.get("buoc", ""))), td.get("pct", 0), int(td.get("pct", 0))))
    loi_job = '<div class="msg err">Lần gần nhất lỗi ở bước “%s”: %s</div>' % (_E(str(td.get("buoc", ""))), _E(str(td.get("tb", "")))) if not td.get("ok", True) else ""
    if t["bat"]:
        tt = "Đang bật, <b>%s</b>. Phiên bản %s." % ("chạy bình thường" if t["san_sang"] and t["nginx_ok"] else "CHƯA sẵn sàng (xem docker logs)", _E(t["phien_ban"] or "?"))
        from consolesystem.core import wazuh_syslog as SL
        sy = SL.trang_thai()
        sys_bat, dai = sy["bat"], sy["dai"]
        canh = '<div class="msg err">Console đã TỰ TẮT bộ nhận syslog: %s</div>' % _E(sy["tu_tat"]) if sy.get("tu_tat") else ""
        sl = (canh + '<p>Nhận syslog (514 UDP/TCP): <b>%s</b>%s. %s %s<br><small>Cách làm (Wazuh 5.0 không nhận syslog trực tiếp): rsyslog chính thức trong container nhận từ switch, ghi ra tệp; agent Wazuh cục bộ đọc tệp gửi về manager. '
              'Không đụng rsyslog/journald của máy. Sự kiện thấy trong Wazuh Dashboard (agent “console-syslog”, IP switch nằm trong dòng log).</small></p>'
              % ("BẬT từ " + _E(dai) if sys_bat else "tắt", (" · rsyslog: %s · agent: %s" % ("chạy" if sy["rsyslog"] else "<b>KHÔNG chạy</b>", "chạy" if sy["agent"] else "<b>KHÔNG chạy</b>")) if sys_bat else "",
                 _form("syslog-bat", "Lưu danh sách IP" if sys_bat else "Bật syslog", "btn", '<input name="dai" value="%s" placeholder="vd 192.168.1.0/24, 10.0.5.2" title="Nhiều IP hoặc dải: cách nhau bằng dấu phẩy" size="44" required maxlength="1000"> ' % _E(dai or "")),
                 _form("syslog-tat", "Tắt syslog", "btn gray") if sys_bat else ""))
        nut = (_form("tat", "Tắt Wazuh (giữ dữ liệu)", "btn gray") + " " + _form("cap-nhat", "Kiểm tra và cập nhật Wazuh") + " " +
               _form("lenh-agent", "Tạo lệnh cài agent", "btn", '<input name="ip" value="%s" maxlength="45" size="16"> ' % _E(_ip_may())))
        ghi = sl + khoi_ten_phu() + lenh
    else:
        tt = "Đang tắt (mặc định). Dữ liệu cũ (nếu có) vẫn được giữ."
        ly = t["dieu_kien"]
        nut = _form("bat", "Bật Wazuh") if not ly else ""
        ghi = ('<div class="msg err">Chưa bật được:<ul>%s</ul></div>' % "".join("<li>%s</li>" % _E(x) for x in ly)) if ly else ""
    return f"""{loi_job}<div class="card"><h3>Wazuh (an ninh, SIEM) · chỉ Super Admin</h3><p>{tt}</p>{ghi}<p>{nut}</p>
<ul><li>Bật sẽ <b>tải Docker và ảnh Wazuh từ Internet</b> (nhiều GB), cần máy từ 8 GB RAM. Mở qua mục <b>Wazuh</b> trong menu (cùng đăng nhập Console).</li>
<li>Dữ liệu ở <code style="overflow-wrap:anywhere">{_E(t["du_lieu"])}</code> (cấu hình, khóa agent, chứng chỉ: có trong sao lưu) và <code style="overflow-wrap:anywhere">{_E(t["du_lieu_lon"])}</code> (Indexer: lớn, <b>không</b> có trong sao lưu).</li>
<li>Cổng mở ra mạng: 1514, 1517 (agent), <b>8446</b> (giao diện Wazuh, <b>sau đăng nhập Console</b>), 514 chỉ khi bật syslog. Các cổng 9200, 5601, 55000 chỉ dùng nội bộ.</li></ul></div>"""


def khoi_ten_phu():
    """Qua Cloudflare chi co cong 443/ten mien: cho nhap ten phu (vd wazuh.example.com) + dia chi Console, kem huong dan them vao cloudflared."""
    tp, tc = WZ.doc_ten_phu()
    tt = ('<div class="msg ok">Đang dùng tên phụ <b>%s</b> (Console: <b>%s</b>).</div>' % (_E(tp), _E(tc))) if tp else "<p>Chưa đặt tên phụ (chỉ dùng được trong mạng nội bộ: <code>https://IP-máy:%d/</code>).</p>" % WZ.CONG_WAZUH_WEB
    ct = (tp or "wazuh.example.com")
    return ('<div class="card"><h4>Truy cập Wazuh qua Cloudflare (tên phụ)</h4>%s'
            '<p>Cloudflare chỉ chuyển cổng 443 theo tên miền, nên Wazuh cần <b>một tên phụ riêng</b> cùng miền gốc với Console. Đăng nhập một lần vẫn hoạt động: Console cấp mã ngắn hạn (60 giây, dùng một lần) để đổi lấy cookie riêng của Wazuh.</p>'
            '<form method="post" action="/he-thong-dich-vu/wazuh/ten-phu"><input type="hidden" name="csrf" value="%s">'
            'Tên phụ của Wazuh: <input name="ten_phu" value="%s" placeholder="wazuh.example.com" maxlength="253" size="26"> '
            'Địa chỉ Console qua Cloudflare: <input name="ten_console" value="%s" placeholder="console.example.com" maxlength="253" size="26"> '
            '<button class="btn" type="submit">Lưu</button> <small>(để trống cả hai rồi Lưu = bỏ)</small></form>'
            '<p><b>Thêm vào cloudflared</b> (Zero Trust → Tunnels → tunnel của Console → Public hostname → Add): Hostname <code>%s</code>, Type <b>HTTPS</b>, URL <code>localhost:%d</code>, mục <i>Additional settings → TLS</i>: bật <b>No TLS Verify</b>; <b>không</b> đặt “HTTP Host Header”. '
            'Hoặc trong <code>config.yml</code>:</p><pre style="white-space:pre-wrap">ingress:\n  - hostname: %s\n    service: https://localhost:%d\n    originRequest:\n      noTLSVerify: true\n  # ... các hostname khác của Console, rồi dòng cuối: - service: http_status:404</pre></div>'
            % (tt, _E(CSRF.token()), _E(tp or ""), _E(tc or ""), _E(ct), WZ.CONG_WAZUH_WEB, _E(ct), WZ.CONG_WAZUH_WEB))


def ten_phu():
    return _hanh_dong(lambda: WZ.dat_ten_phu((request.form.get("ten_phu") or "").strip().lower(), (request.form.get("ten_console") or "").strip().lower()))


def _hanh_dong(fn, tab="wazuh"):
    from consolesystem.features.settings import giam_sat as GSP
    if not CSRF.hop_le():
        return CSRF.tu_choi()
    ok, tb = fn()
    return GSP.trang(tb, ok, tab=tab)


def bat():
    def f():
        ok, tb = WZ.bat()
        if ok:
            session["wz_cho_bat"] = 1
        return ok, tb + (" Khi cài xong, Console sẽ tự đăng xuất và nhắc đăng nhập lại." if ok else "")
    return _hanh_dong(f)


def dang_xuat_sau_bat():
    """Phien vua bam bat Wazuh/Camera: viec nen xong va tot -> dang xuat kem thong bao; con chay -> None; loi -> bo dau (trang hien loi nhu cu)."""
    from consolesystem.core import frigate as FG
    from consolesystem.core import zabbix as ZB
    for khoa, dv, ly_do in (("wz_cho_bat", WZ, "wazuh-xong"), ("fg_cho_bat", FG, "camera-xong"), ("zb_cho_bat", ZB, "zabbix-xong")):
        if not session.get(khoa):
            continue
        td = dv.doc_tien_do()
        if not td.get("xong", True):
            continue
        if not (td.get("ok", True) and dv.dang_bat()):
            session.pop(khoa, None)
            continue
        if request.headers.get("X-CS-Nav"):          # chuyen trang bang fetch: tra loi de trinh duyet tai ca trang, neu khong thong bao bi mat
            return make_response("", 409)
        from consolesystem.web import auth as _auth
        return _auth.ket_thuc_phien(ly_do)
    return None


def chuyen_https():
    """Khung Wazuh/Camera/Zabbix luon o https (cong rieng): trang http nhung khung https la khac site nen cookie phien khong toi duoc nginx -> 401. Chuyen ca trang sang https cung host.
    Khong chuyen khi qua Cloudflare (tunnel vao nginx cong 80: Flask thay http du trinh duyet dang https -> lap vo han). Menu fetch (X-CS-Nav) khong theo duoc sang https -> 409 de trinh duyet tai ca trang."""
    if request.is_secure or request.headers.get("Cf-Ray") or request.headers.get("Cf-Connecting-Ip"):
        return None
    if request.headers.get("X-CS-Nav"):
        return make_response("", 409)
    return redirect("https://" + WZ.host_khung(request.host) + request.path)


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
        return GSP.trang(loi, False, tab="wazuh")
    w, l = WZ.lenh_cai_agent(ip, WZ.ban_dang_chay() or WZ.PHIEN_BAN, tok)
    khoi = ('<div class="card"><h4>Lệnh cài agent (token dùng 1 lần, hết hạn sau 24 giờ, chứa địa chỉ %s)</h4><p>Windows (PowerShell quản trị):</p><pre style="white-space:pre-wrap;overflow-wrap:anywhere">%s</pre>'
            '<p>Linux (deb):</p><pre style="white-space:pre-wrap;overflow-wrap:anywhere">%s</pre></div>' % (_E(ip), _E(w), _E(l)))
    return GSP.trang("", True, khoi, tab="wazuh")


def _ip_ok(ip):
    try:
        ipaddress.ip_address(ip)
        return True
    except ValueError:
        return False


_CSS = (".content:has(.gs-khung),body.cd-cu .content:has(.gs-khung){max-width:none!important}"
        ".gs-khung{display:flex;flex-direction:column;height:calc(100vh - 130px);height:calc(100dvh - 130px);min-height:420px;border-radius:10px;overflow:hidden}"
        ".gs-khung iframe{flex:1;width:100%;border:0;background:#fff}")


def _khung(origin, chuyen):
    """Trang khung. CSP frame-src CHI cho dung nguon Wazuh. Qua ten phu: sinh ma chuyen phien (1 lan, 60 giay) gan nguoi dung + phien Console."""
    import secrets

    from consolesystem.core import wazuh_phien as WP
    src = origin + WZ.VAO_WAZUH
    if chuyen:
        from consolesystem.web import auth as _auth
        if WZ.quyet_dinh_cong(_auth.nguoi_hien_tai())[0] != 200:          # chi cap ma cho nguoi VAO DUOC Wazuh luc nay (quyen + 2 lop)
            return make_response(render_page('<div class="card"><h3>Wazuh</h3><p>Tài khoản này chưa được cấp quyền “Wazuh”, hoặc chưa bật xác thực hai lớp.</p></div>', active="/wazuh-vao", title="Wazuh"), 403)
        sid = session.get("wz_sid")
        if not sid:
            sid = session["wz_sid"] = secrets.token_hex(8)
        ma = WP.tao_ma(session.get("uid"), session.get("user"), session.get("ver"), session.get("mfa_ok"), sid, WZ.doc_ten_phu()[0])
        if ma is None:
            return None
        src = origin + "/_cs/chuyen?ma=" + ma
    return khung_nguon_rieng(origin, src, "/wazuh-vao", "Wazuh")


def khung_nguon_rieng(origin, src, muc, ten):
    """Trang Console co khung tro nguon rieng (cong khac); CSP frame-src CHI cho dung nguon do."""
    r = make_response(render_page('<div class="gs-khung"><iframe src="%s" title="%s" allowfullscreen referrerpolicy="no-referrer" sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-downloads"></iframe></div>' % (_E(src), _E(ten)), active=muc, title=ten, extra_css=_CSS, an_tieu_de=True))
    r.headers["Content-Security-Policy"] = "frame-src %s; frame-ancestors 'self'; base-uri 'self'; object-src 'none'; form-action 'self'" % origin
    r.headers["Cache-Control"] = "no-store"          # ma chuyen phien nam trong HTML: Back khong duoc dung lai ma cu
    return r


def vao():
    """Muc menu Wazuh: trang Console co khung tro NGUON RIENG cua Wazuh. Quyen kiem boi bang quyen; nginx cua Wazuh kiem lai o MOI request."""
    from consolesystem.web import auth as _auth
    n = _auth.nguoi_hien_tai()
    if (r := dang_xuat_sau_bat()) is not None:
        return r
    tb = lambda tt, nd: render_page('<div class="card"><h3>%s</h3><p>%s</p></div>' % (tt, nd), active="/wazuh-vao", title="Wazuh")      # noqa: E731
    if n is not None and n.get("cuc_bo"):
        return tb("Wazuh", "Màn hình gắn trên thiết bị không mở được Wazuh (cần đăng nhập). Hãy mở Console bằng trình duyệt trên máy khác.")
    if not WZ.dang_bat():
        return tb("Wazuh đang tắt", "Wazuh chưa được bật trên máy này." + (' Super Admin bật tại <a href="/he-thong-dich-vu">Hệ thống dịch vụ</a>.' if _auth.la_quan_tri() else " Liên hệ Super Admin."))
    if not WZ.san_sang():
        return tb("Wazuh chưa sẵn sàng", "Wazuh đang khởi động hoặc đã dừng. Chờ ít phút rồi tải lại.")
    if (r := chuyen_https()) is not None:
        return r
    origin, chuyen = WZ.url_khung(request.host, bool(request.headers.get("Cf-Ray") or request.headers.get("Cf-Connecting-Ip")))
    r = _khung(origin, chuyen)
    return r if r is not None else tb("Wazuh", "Hệ thống đang bận, tải lại sau ít giây.")


def register_wazuh(app):
    for ten, fn in (("bat", bat), ("tat", tat), ("cap-nhat", cap_nhat), ("syslog-bat", syslog_bat), ("syslog-tat", syslog_tat), ("lenh-agent", lenh_agent), ("ten-phu", ten_phu)):
        app.add_url_rule("/he-thong-dich-vu/wazuh/" + ten, "wazuh_" + ten.replace("-", "_"), fn, methods=["POST"])
    app.add_url_rule("/wazuh-vao", "wazuh_vao", vao)
