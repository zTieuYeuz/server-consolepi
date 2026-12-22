# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Trang "Agent" trong Quan ly may tram: bang may x (Console, Wazuh, RustDesk, Zabbix), Cai / Go hang loat, va CAP NHAT 2 BUOC (may thu -> cac may con lai).
Moi route duoi /uem/quan-ly-agent (KHONG dung /uem/agent: do la duong cua chinh agent, cong khai). Quyen rieng 'may-tram.quan-ly-agent' kiem o phan_quyen.quyet_dinh
(before_request) VA kiem lai trong tung ham (_chan). Giao dien: bang + form + nut thuong, dung duoc bang ban phim."""
from flask import abort, request, session

from consolesystem.core import phan_quyen as PQ
from consolesystem.features.uem import uem_agent_dm as DM
from consolesystem.features.uem import uem_agent_ql as QL
from ui import tk_dulieu as DL
from ui import uem_agent as UA
from ui.uem_trang import Raw, _esc, chuyen, gio, ten_may, trang

GOC = "/uem/quan-ly-agent"
_MAU = {"xanh": "xanh", "vang": "vang", "do": "do", "": ""}
_CSS = """<style>.qa-ct th:first-child,.qa-ct td:first-child{width:34px}.qa-nhom{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:12px}
.qa-nhom select{height:42px;max-width:260px;margin:0}.qa-ghi{display:block;font-size:12px;opacity:.8;margin-top:2px}.qa-the{margin-bottom:14px}</style>"""
_JS = """<script>(function(){function chay(){var t=document.getElementById('qa-tat');if(t)t.addEventListener('change',function(){
 [].slice.call(document.querySelectorAll('input[name=may].qa-chon:not(:disabled)')).forEach(function(i){i.checked=t.checked;});});
 [].slice.call(document.querySelectorAll('button[data-hoi]')).forEach(function(b){b.addEventListener('click',function(ev){
  var f=b.form,n=f.querySelectorAll('input[name=may].qa-chon:checked').length,k=b.dataset.can;
  if(k==='may'&&!n){alert(document.getElementById('qa-hoi-chua-chon').textContent);ev.preventDefault();return;}
  var ag=f.querySelector('select[name=agent]'),ten=ag?ag.options[ag.selectedIndex].text:'';
  if(!confirm(document.getElementById(b.dataset.hoi).textContent+(k==='may'?' '+ten+' ('+n+')':'')))ev.preventDefault();});});}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',chay);else chay();})();</script>"""


def _chan():
    """Kiem lai quyen TRONG ham (ngoai before_request): None / khong xac dinh = tu choi."""
    from consolesystem.web.auth import nguoi_cho_menu
    nc = nguoi_cho_menu()
    if nc is None or not PQ.quyet_dinh(nc, request.method, request.path)[0]:
        abort(403)


def _nguoi():
    return session.get("user") or "-"


def _o(m, ma):
    x = QL.tinh_o(m, ma)
    nhan = f'<span>Lỗi</span>: {_esc(x["nhan"][5:])}' if x["tt"] == "loi" else f'<span>{_esc(x["nhan"])}</span>'
    if x.get("lan_cuoi"):
        nhan = f'<span>Lần cuối</span>: {nhan} · {_esc(x["lan_cuoi"])}'
    phu = "".join(f'<span class="qa-ghi">{t}</span>' for t in ((_esc(x["ban"]),) if x["ban"] else ()) + ((f'<span>{_esc(x["ghi"])}</span>',) if x["ghi"] else ()))
    return Raw(f'<span class="tk-chip {_MAU.get(x["mau"], "")}">{nhan}</span>{phu}'), x


def _o_console(m):
    tt, mt = UA.trang_thai(m)
    mau = {"online": "xanh", "offline": "vang"}.get(tt, "")
    nhan = f"<span>{_esc(mt)}</span>" if tt != "offline" else f'<span>Lần cuối</span>: {_esc(gio(UA.luc_cuoi(m)) if UA.luc_cuoi(m) else "chưa có")} · <span>{_esc(mt)}</span>'
    return Raw(f'<span class="tk-chip {mau}">{nhan}</span><span class="qa-ghi">{_esc(UA.thong_tin(m).get("ban", ""))}</span>')


def _khoi_cap_nhat(ma):
    a = DM.lay(ma)
    r = QL.tinh_trang_cd(ma)
    if not r["co_ban_moi"]:
        return ""
    ten_may_thu = {m["id"]: ten_may(m) for m in DL.MAY.doc()}
    tieu = f'<b><span>Có bản mới</span>: {_esc(a["ten"])} {_esc(a["ban"])}, {r["so_may"]} <span>máy</span></b>'
    buoc = r["buoc"]
    opts = "".join(f'<option value="{_esc(i)}"{" selected" if i == r["thu_may"] else ""}>{_esc(ten_may_thu.get(i, i))}</option>' for i in r["may"])
    thu = (f'<form method="POST" action="{GOC}/nang/thu" class="qa-nhom"><input type="hidden" name="agent" value="{ma}">'
           f'<label for="qa-thu-{ma}"><span>Máy chạy thử</span></label><select id="qa-thu-{ma}" name="may">{opts}</select>'
           f'<button class="tk-nut chinh" type="submit"{" disabled" if buoc in ("dang_thu", "thu_dat", "da_chay_con_lai") or not r["may"] else ""}>Cập nhật: chạy thử một máy</button></form>')
    ly_do = {"chua_thu": "Bước 1: chọn một máy chạy thử. Chưa chạy thử thì chưa cập nhật được các máy còn lại.",
             "dang_thu": "Máy thử đang chạy. Tải lại trang để xem kết quả.",
             "thu_dat": "Máy thử ĐẠT. Bấm nút bên dưới nếu muốn cập nhật các máy còn lại.",
             "da_chay_con_lai": "Đã ra lệnh cho các máy còn lại. Xem mục Đợt gần đây."}.get(buoc)
    nut2 = (f'<form method="POST" action="{GOC}/nang/con-lai" class="qa-nhom"><input type="hidden" name="agent" value="{ma}">'
            f'<button class="tk-nut chinh" type="submit"{"" if buoc == "thu_dat" and r["con_lai"] else " disabled"} data-hoi="qa-hoi-con-lai" data-can="">'
            f'<span>Cập nhật các máy còn lại</span> ({len(r["con_lai"]) if r["thu_may"] else r["con_lai_du_kien"]})</button></form>')
    return (f'<div class="card qa-the"><p style="margin-top:0">{tieu}</p>{thu}<p class="tk-ghi" role="status">{_esc(ly_do) if ly_do else "<span>Máy thử LỖI</span>: " + _esc(r["ly_do"])}</p>{nut2}</div>')


def _dot_gan_day():
    from ui import uem_trienkhai as UT
    ds = [(k, v) for k, v in UT.danh_sach_dot() if v["hanh_dong"] == "agent"][:8]
    if not ds:
        return '<p class="tk-ghi">Chưa có đợt nào.</p>'
    hang = ""
    for k, v in ds:
        may = "".join(f'<li>{_esc(x["ten"])}: <b>{_esc(x["nhan"])}</b>{(" · " + _esc(x["tb"])) if x.get("tb") else ""}</li>' for x in v["may"].values())
        huy = (f'<form method="POST" action="{GOC}/dot/{_esc(k)}/huy" style="display:inline"><button class="tk-nut" type="submit">Hủy các máy đang chờ</button></form>'
               if v["cho"] else "")
        hang += f'<div class="card qa-the"><p style="margin-top:0"><b>{_esc(v["ten_goi"])}</b> · {_esc(gio(v["bat_dau"]))} · {v["xong"]}/{v["tong"]}</p><ul>{may}</ul>{huy}</div>'
    return hang


def trang_chinh():
    _chan()
    ds = [m for m in DL.MAY.doc() if UA.co_agent(m)]
    ds.sort(key=lambda m: ten_may(m).lower())
    hang = ""
    for m in ds:
        o_w, xw = _o(m, "wazuh")
        o_r, xr = _o(m, "rustdesk")
        o_z, _ = _o(m, "zabbix")
        chon = any(x["chon_duoc"] for x in (xw, xr))
        hang += (f'<tr><td><input type="checkbox" class="qa-chon" name="may" value="{_esc(m["id"])}" aria-label="{_esc(ten_may(m))}"{"" if chon else " disabled"}></td>'
                 f'<td>{_esc(ten_may(m))}</td><td>{_o_console(m)}</td><td>{o_w}</td><td>{o_r}</td><td>{o_z}</td></tr>')
    bang = (f'<div style="overflow-x:auto"><table class="tk-bang qa-ct"><tr><th><input type="checkbox" id="qa-tat" aria-label="Chọn tất cả"></th><th>Máy</th><th>Console</th><th>Wazuh</th><th>RustDesk</th><th>Zabbix</th></tr>{hang}</table></div>'
            if hang else '<p class="tk-ghi">Chưa có máy nào cài agent Console.</p>')
    pi = (f'<p class="tk-ghi" role="note">{_esc(DM.DANH_MUC["wazuh"]["khong_tren_pi"])}</p>' if QL.tren_pi() else "")
    khoi = "".join(_khoi_cap_nhat(ma) for ma in DM.DANH_MUC)
    opts = "".join(f'<option value="{ma}">{_esc(a["ten"])} {_esc(a["ban"])}</option>' for ma, a in DM.DANH_MUC.items())
    body = (_CSS + khoi + f"""<div class="card qa-the"><form method="POST" action="{GOC}/cai">
      <p class="tk-ghi" style="margin-top:0">Chỉ Console tự cài, cập nhật, gỡ các agent này. Máy đã có sẵn agent không do Console cài hiện "Có sẵn, chưa quản": Console không đụng vào. Cập nhật không tự chạy: phải chạy thử một máy trước. CHƯA kiểm trên Windows thật.</p>{pi}
      <span hidden id="qa-hoi-chua-chon">Chưa chọn máy nào.</span><span hidden id="qa-hoi-cai">Cài lên các máy đã chọn:</span><span hidden id="qa-hoi-go">GỠ khỏi các máy đã chọn:</span>
      <span hidden id="qa-hoi-con-lai">Cập nhật tất cả các máy còn lại?</span>
      {bang}
      <div class="qa-nhom"><label for="qa-agent"><span>Agent</span></label><select id="qa-agent" name="agent">{opts}</select>
        <button class="tk-nut chinh" type="submit" data-hoi="qa-hoi-cai" data-can="may">Cài</button>
        <button class="tk-nut" type="submit" formaction="{GOC}/go" data-hoi="qa-hoi-go" data-can="may">Gỡ</button>
        <button class="tk-nut" type="submit" formaction="{GOC}/kiem-tra" formnovalidate>Làm mới tình trạng</button></div></form></div>
      <h2>Đợt gần đây</h2>{_dot_gan_day()}""")
    return trang(body, None, tieu_de="Agent máy trạm", active=GOC, cuoi=_JS)


def _ra_lenh(ham):
    ma = request.form.get("agent", "")
    if ma not in DM.DANH_MUC:
        return chuyen(GOC, "Chọn agent.", False)
    dot, bo, loi = ham(ma)
    tb = (loi or "Đã ra lệnh. Máy đang tắt sẽ chạy khi bật lại.") + ("".join(" Bỏ qua %s: %s" % (b["ten"], b["ly_do"]) for b in bo))
    return chuyen(GOC, tb, bool(dot))


def cai():
    _chan()
    return _ra_lenh(lambda ma: QL.bat_dau(ma, "cai", request.form.getlist("may"), _nguoi()))


def go():
    _chan()
    return _ra_lenh(lambda ma: QL.bat_dau(ma, "go", request.form.getlist("may"), _nguoi()))


def kiem_tra():
    _chan()
    n = QL.lam_moi([m["id"] for m in DL.MAY.doc() if UA.co_agent(m)])
    return chuyen(GOC, "Đang hỏi tình trạng %d máy đang bật. Tải lại trang sau vài giây." % n)


def nang_thu():
    _chan()
    dot, loi = QL.bat_dau_thu(request.form.get("agent", ""), request.form.get("may", ""), _nguoi())
    return chuyen(GOC, loi or "Đang chạy thử trên một máy. Đạt thì nút cập nhật các máy còn lại mới bật.", bool(dot))


def nang_con_lai():
    _chan()
    dot, loi = QL.nang_con_lai(request.form.get("agent", ""), _nguoi())
    return chuyen(GOC, loi or "Đã ra lệnh cập nhật các máy còn lại.", bool(dot))


def huy(dot):
    _chan()
    from ui import uem_trienkhai as UT
    d = UT.DOT_TK.doc().get(dot)
    if not d or d["hanh_dong"] != "agent":
        abort(404)
    n = UT.huy_cho(dot, ca_agent=True)
    return chuyen(GOC, "Đã hủy %d máy đang chờ." % n)


def dang_ky(app):
    app.add_url_rule(GOC, "uem_ql_agent", trang_chinh)
    for ten, ham in (("cai", cai), ("go", go), ("kiem-tra", kiem_tra), ("nang/thu", nang_thu), ("nang/con-lai", nang_con_lai)):
        app.add_url_rule(f"{GOC}/{ten}", "uem_ql_agent_" + ten.replace("/", "_").replace("-", "_"), ham, methods=["POST"])
    app.add_url_rule(GOC + "/dot/<dot>/huy", "uem_ql_agent_huy", huy, methods=["POST"])
