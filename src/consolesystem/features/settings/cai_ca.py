# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Trang /cai-ca: tai CA cua web Console (HTTPS cong 443) + huong dan cai ngan. Moi nguoi da dang nhap deu vao duoc (ai cung phai cai CA tren may minh).
CA chi gia tri cho dung cac IP/ten ghi trong chung chi (nameConstraints), xem core/web_tls.py."""
import html
import time

from flask import Response, abort, request

from consolesystem.core import web_tls
from ui.layout import render_page

_HD = """
<div class="card"><h3>Cài chứng chỉ (làm một lần trên máy của bạn)</h3>
<p><b>Windows:</b> mở file vừa tải → <i>Install Certificate</i> → <i>Local Machine</i> → <i>Place all certificates in the following store</i> →
<i>Trusted Root Certification Authorities</i> → Finish. Hoặc PowerShell (Admin): <code>certutil -addstore -f Root console-system-web-ca.crt</code>. Mở lại Chrome/Edge.</p>
<p><b>macOS:</b> bấm đúp file → Keychain Access → mở chứng chỉ → <i>Trust</i> → <i>Always Trust</i>.</p>
<p><b>Linux:</b> <code>sudo cp console-system-web-ca.crt /usr/local/share/ca-certificates/ &amp;&amp; sudo update-ca-certificates</code>.
Chrome còn dùng kho riêng: <code>certutil -d sql:$HOME/.pki/nssdb -A -t "C,," -n console-system -i console-system-web-ca.crt</code>. Firefox: Settings → Certificates → Import.</p>
<p>Cài xong, mở <code>https://%(host)s/</code>: không còn cảnh báo. Trước khi cài, so dấu vân tay SHA-256 ở trên với file tải về
(<code>openssl x509 -in console-system-web-ca.crt -noout -fingerprint -sha256</code>).</p>
<p style="color:#8b93a1;font-size:13px">Chứng chỉ này chỉ có hiệu lực cho đúng các địa chỉ liệt kê ở trên; nó không dùng để tin trang web nào khác.
Đường http (cổng 80) vẫn dùng được như cũ.</p></div>"""


def trang():
    tt = web_tls.thong_tin()
    if not tt:
        return render_page('<div class="card"><div class="msg err">HTTPS chưa được bật trên máy này (chưa có chứng chỉ). Nhờ quản trị chạy lại cài đặt.</div></div>',
                           active="/settings", title="Chứng chỉ HTTPS")
    e = html.escape
    doi = ""
    if tt["da_doi"]:
        cap = time.strftime("%d/%m/%Y %H:%M", time.localtime(tt["cap_luc"])) if tt["cap_luc"] else "?"
        doi = ('<div class="msg err">Console đã đổi địa chỉ nên chứng chỉ được cấp MỚI lúc %s (%s). Hãy tải và cài lại file bên dưới, '
               'và xóa chứng chỉ "Console System Web CA" cũ khỏi máy.</div>' % (e(cap), e(str(tt["ly_do"]))))
    if not tt["dang_nghe"]:
        doi += '<div class="msg err">Cổng 443 chưa mở trên máy này (nginx chưa nạp HTTPS). Cổng 80 vẫn dùng được.</div>'
    host = request.host.split(":")[0]
    body = f"""{doi}<div class="card"><h3>Chứng chỉ HTTPS của Console</h3>
<table style="max-width:760px"><tr><th style="width:170px">Dấu vân tay SHA-256</th><td><code style="word-break:break-all">{e(tt['sha256'])}</code></td></tr>
<tr><th>Hợp lệ cho</th><td><code>{e(', '.join(tt['ips'] + tt['dns']))}</code></td></tr><tr><th>Hết hạn</th><td>{e(tt['het_han'])}</td></tr></table>
<p><a class="btn" href="/cai-ca/ca.crt" download>⬇ Tải chứng chỉ (console-system-web-ca.crt)</a></p></div>""" + _HD % {"host": e(host)}
    return render_page(body, active="/settings", title="Chứng chỉ HTTPS")


def tai_ve():
    p = web_tls.ca_pem()
    if not p:
        abort(404)
    return Response(p, mimetype="application/x-x509-ca-cert", headers={"Content-Disposition": 'attachment; filename="console-system-web-ca.crt"',
                                                                        "X-Content-Type-Options": "nosniff"})


def register_cai_ca(app):
    app.add_url_rule("/cai-ca", "cai_ca_trang", trang)
    app.add_url_rule("/cai-ca/ca.crt", "cai_ca_tai", tai_ve)
