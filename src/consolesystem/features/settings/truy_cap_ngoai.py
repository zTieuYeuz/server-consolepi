# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Trang /truy-cap-ngoai (2.0.15): huong dan 4 duong vao tu ngoai nha + (Super Admin) ten mien va chung chi Let's Encrypt. Logic: core/ten_mien.py.
Route khai SUPER trong core/phan_quyen.py (ca GET lan POST)."""
import html

from flask import request

from consolesystem.core import ten_mien
from consolesystem.web import csrf as CSRF
from ui.layout import render_page

_E = html.escape


def _form(hanh_dong, nut, them="", cls="btn"):
    return ('<form method="post" action="/truy-cap-ngoai/%s" style="display:inline"><input type="hidden" name="csrf" value="%s">%s<button class="%s" type="submit">%s</button></form>'
            % (hanh_dong, _E(CSRF.token()), them, cls, nut))


def _khoi_ten_mien():
    t = ten_mien.thong_tin()
    tt = ""
    if t["bat"] and t["het_han"]:
        mau = "ok" if (t["con_lai"] or 0) > 20 else "err"
        tt = ('<div class="msg %s">Đang bật: <b>https://%s/</b> · chứng chỉ hết hạn <b>%s</b> (còn %s ngày) · tự gia hạn: %s</div>'
              % (mau, _E(t["ten"]), _E(t["het_han"]), t["con_lai"], "đang chạy" if t["timer"] else "<b>chưa chạy</b> (certbot.timer tắt: <code>sudo systemctl enable --now certbot.timer</code>)"))
    elif t["bat"]:
        tt = '<div class="msg err">Đã bật nhưng không đọc được chứng chỉ.</div>'
    loi = '<div class="msg err">%s</div>' % _E(t["loi"]) if t["loi"] else ""
    if not t["certbot"]:
        return ('<div class="card"><h3>Tên miền và chứng chỉ Let\'s Encrypt</h3><div class="msg err">Chưa cài gói <code>certbot</code>. Chạy <code>sudo apt install certbot</code> '
                "(máy cần Internet) rồi tải lại trang. Chưa cài thì tính năng này chỉ tắt, không ảnh hưởng gì khác.</div></div>")
    nut = _form("tat", "Tắt và gỡ chứng chỉ", cls="btn gray") if t["bat"] or t["hong"] else ""
    return f"""<div class="card"><h3>Tên miền và chứng chỉ Let's Encrypt (chỉ Super Admin)</h3>{tt}{loi}
<p>Điều kiện: tên miền đã trỏ về IP công cộng của modem, và modem chuyển cổng <b>80 và 443</b> về máy này. <b>Chỉ mở 443 mà không mở 80 thì Let's Encrypt (HTTP-01) không chạy được.</b></p>
<p>Khi bật, cổng 80 nhận từ IP công cộng chỉ trả <code>/.well-known/acme-challenge/</code>, mọi thứ khác chuyển sang https (mật khẩu không đi dạng rõ từ Internet).
LAN, VPN, Tailscale và Cloudflare Tunnel dùng cổng 80 như cũ. Vào bằng IP vẫn dùng chứng chỉ nội bộ; chỉ vào bằng tên miền mới có chứng chỉ thật.</p>
<p><b>Công khai:</b> khi lấy chứng chỉ Let's Encrypt, tên miền sẽ xuất hiện trên nhật ký chứng chỉ công khai (Certificate Transparency) và ai cũng tra được.</p>
<form method="post" action="/truy-cap-ngoai/lay-chung-chi"><input type="hidden" name="csrf" value="{_E(CSRF.token())}">
<input name="ten" value="{_E(t['ten'])}" placeholder="console.congty.vn" maxlength="253" style="width:280px" required>
<button class="btn" type="submit">{"Lấy lại chứng chỉ / bật lại" if t["hong"] else "Lấy chứng chỉ"}</button> {nut}</form>
<p style="color:#8b93a1;font-size:13px">Bấm nút là đồng ý <a href="https://letsencrypt.org/repository/" rel="noopener noreferrer" target="_blank">điều khoản Let's Encrypt</a>; không đăng ký email nên sẽ không có thư báo hết hạn (máy tự gia hạn). Có thể mất tới 1-2 phút.</p></div>"""


_HD = """
<div class="card"><h3>Truy cập từ bên ngoài: chọn một trong bốn đường</h3>
<table style="max-width:900px">
<tr><th style="width:190px">1. Cloudflare Tunnel</th><td>Không mở cổng nào trên modem. Cài <code>cloudflared</code> trên máy này, trỏ tới <code>http://127.0.0.1:80</code>; Cloudflare lo https và tên miền.
Console nhận ra người đi qua tunnel (kết nối từ loopback) nên vẫn bắt đăng nhập. Cổng 80 giữ nguyên.</td></tr>
<tr><th>2. Mở cổng modem</th><td>Dùng tên miền riêng + chứng chỉ thật ở khung bên dưới. Modem chuyển <b>cả 80 và 443</b> về máy này. Mở càng ít càng tốt: chỉ dùng khi hai đường kia không hợp.</td></tr>
<tr><th>3. VPN</th><td>Máy khách nối VPN (OpenVPN/WireGuard) vào mạng nhà rồi mở <code>https://</code> bằng địa chỉ IP của máy này như trong LAN.
Nếu máy này chính là máy chạy VPN: địa chỉ giao diện <code>wg*</code> (dạng <code>inet A/mask</code>) được chứng chỉ nội bộ bao trùm; địa chỉ <code>tun*</code> điểm-điểm của OpenVPN (dạng <code>inet A peer B/32</code>) <b>không</b> được bao trùm, hãy mở bằng địa chỉ LAN của máy.</td></tr>
<tr><th>4. Tailscale</th><td>Cài Tailscale trên máy này và máy khách; mở <code>https://100.x.y.z/</code> (địa chỉ của <code>tailscale0</code>). Dùng địa chỉ 100.x, không dùng tên MagicDNS (<code>*.ts.net</code>) vì chứng chỉ nội bộ không có tên đó.</td></tr>
</table>
<p><b>Khi nào phải cài lại CA nội bộ:</b> chứng chỉ nội bộ bao trùm mọi địa chỉ IPv4 đang có trên các giao diện của máy (trừ docker/ảo hóa). Cài VPN/Tailscale <i>sau</i> khi đã cài CA,
hoặc địa chỉ của giao diện đó đổi: ở lần khởi động lại dịch vụ tiếp theo Console cấp CA <b>mới</b> và trang <a href="/cai-ca">/cai-ca</a> báo; khi đó tải và cài lại CA trên các máy khách
(xóa CA cũ). Địa chỉ IPv6 và địa chỉ <code>tun*</code> điểm-điểm (<code>peer</code>) không được bao trùm. Chứng chỉ theo tên miền (đường 2) không liên quan tới CA nội bộ nên không bao giờ buộc cài lại.
Console không tự cài Cloudflare, Tailscale hay VPN.</p></div>"""


def trang(msg="", ok=True):
    m = '<div class="msg %s">%s</div>' % ("ok" if ok else "err", _E(msg)) if msg else ""
    return render_page(m + _khoi_ten_mien() + _HD, active="/settings", title="Truy cập từ bên ngoài")


def lay():
    if not CSRF.hop_le():
        return CSRF.tu_choi()
    ok, tb = ten_mien.lay_chung_chi(request.form.get("ten", ""))
    return trang(tb, ok)


def tat():
    if not CSRF.hop_le():
        return CSRF.tu_choi()
    ok, tb = ten_mien.tat()
    return trang(tb, ok)


def register_truy_cap_ngoai(app):
    app.add_url_rule("/truy-cap-ngoai", "truy_cap_ngoai", trang)
    app.add_url_rule("/truy-cap-ngoai/lay-chung-chi", "truy_cap_ngoai_lay", lay, methods=["POST"])
    app.add_url_rule("/truy-cap-ngoai/tat", "truy_cap_ngoai_tat", tat, methods=["POST"])
