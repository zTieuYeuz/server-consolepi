# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Trang "Cap nhat Windows": ra dot, xem trang thai, huy, chay lai, tra Windows Update ve nhu cu. Moi route nam duoi tien to rieng
/uem/cap-nhat-windows (quyen ag-capnhatwin); khong dat duoi /uem/trien-khai hay /uem/may/<mid> de quyen khac khong di vong vao."""
import time
from datetime import datetime, timedelta

from flask import abort, request, session

from ui import tk_dulieu as DL
from ui import uem_agent as UA
from consolesystem.features.uem import uem_wu as WU
from consolesystem.features.uem.uem_trienkhai_trang import JS_CHON, _chon_may_nhom_html, may_tu_form
from ui.uem_trang import Raw, _esc, bc, chuyen, gio, ten_may, trang

GOC = "/uem/cap-nhat-windows"
QUA_HAN_VA_NGAY = 40
_DINH_NGHIA = ("defender", "security intelligence", "kb2267602")      # dinh nghia diet virus cap nhat hang ngay, khong phai ban va Windows
_MAU = {"xong": "xanh", "khong_co_ban": "xanh", "da_tra": "xanh", "loi": "do", "het_han": "do", "cho_khoi_dong": "vang", "hoan": "vang"}
_CHAY_LAI = ("loi", "het_han", "da_huy")


_CSS = """<style>#wu-hen,#wu-nhac{height:42px;padding:0 10px;border:1px solid var(--vien);border-radius:10px;background:var(--the);color:var(--chu)}
.wu-nut{display:flex;gap:10px;flex-wrap:wrap}
.wu-ct th:first-child,.wu-ct td:first-child{position:sticky;left:0;z-index:1;background:var(--the)}</style>"""

# Cau hoi xac nhan nam trong the an (bo dich chi dich chu trong the, khong dich data-*). Gio hen chi hien khi chon "Hen gio".
_JS = """<script>(function(){function $(i){return document.getElementById(i);}
function wuHen(){var hen=$('wu-kieu').value==='hen';$('wu-o-hen').hidden=!hen;$('wu-hen').disabled=!hen;$('wu-hen').required=hen;}
$('wu-kieu').addEventListener('change',wuHen);wuHen();
$('wu-bat-dau').addEventListener('click',function(ev){var f=ev.target.form,ids={};
 [].slice.call(f.querySelectorAll('#cg-may input:checked')).forEach(function(i){ids[i.value]=1;});
 [].slice.call(f.querySelectorAll('#cg-nhom input:checked')).forEach(function(i){JSON.parse(i.dataset.may||'[]').forEach(function(x){ids[x]=1;});});
 var n=Object.keys(ids).length,hen=$('wu-kieu').value==='hen';if(!n||!f.checkValidity())return;
 var hoi=$(hen?'wu-hoi-hen':'wu-hoi-ngay').textContent+'\\n'+$('wu-hoi-so').textContent+' '+n;
 if(hen)hoi+='\\n'+$('wu-hen').value.replace('T',' ');
 if(!confirm(hoi))ev.preventDefault();});})();</script>"""


def _bang(cot, hang, trong="", lop=""):
    """Bang cuon ngang tren dien thoai. KHONG dung bang() cua UEM: CSS .uem-bang-cuon o man hep an cot 4-6 (mat nut Huy/Chay lai)."""
    if not hang:
        return f'<p class="tk-ghi">{_esc(trong)}</p>'
    dau = "".join(f"<th>{_esc(c)}</th>" for c in cot)
    than = "".join("<tr>" + "".join(f"<td>{c if isinstance(c, Raw) else _esc(c)}</td>" for c in r) + "</tr>" for r in hang)
    return f'<table class="tk-bang{lop}"><tr>{dau}</tr>{than}</table>'


def _so_ngay(s):
    try:
        return (datetime.now() - datetime.fromisoformat(str(s)[:19])).days
    except ValueError:
        return None


def _ngay_chua_va(m):
    """So ngay ke tu ban va gan nhat; None = khong ro. `last_install` gom ca dinh nghia diet virus nen chi la MOC SOM NHAT:
    no cu thi chac chan qua han, no moi thi chua noi duoc gi."""
    r = bc(m)
    that = [_so_ngay(h.get("date")) for h in r.get("updates") or [] if not any(x in str(h.get("title", "")).lower() for x in _DINH_NGHIA)]
    that = [n for n in that if n is not None]
    if that:
        return min(that)
    n = _so_ngay((r.get("systemupdate") or {}).get("last_install"))
    return n if n is not None and n > QUA_HAN_VA_NGAY else None


def _vua_va_boi_console():
    """May ma mot dot cua Console bao xong / khong con ban moi trong han: lich su Windows trong bao cao khong ghi ban do agent cai."""
    moc = time.time() - QUA_HAN_VA_NGAY * 86400
    return {mid for _k, d in WU.danh_sach() for mid, x in d["may"].items() if x["tt"] in ("xong", "khong_co_ban") and x.get("luc", 0) > moc}


def _liet_ke(ten):
    return ", ".join(ten[:30]) + (f" … (+{len(ten) - 30})" if len(ten) > 30 else "")


def _canh_bao_qua_han():
    cu, khong_ro, da_va = [], [], _vua_va_boi_console()
    for m in DL.MAY.doc():
        if m.get("an") or not m.get("giam_sat", True) or WU.ly_do_bo_qua(m) or m["id"] in da_va:
            continue
        n = _ngay_chua_va(m)
        if n is None:
            if m.get("bao_cao"):
                khong_ro.append(_esc(ten_may(m)))
        elif n > QUA_HAN_VA_NGAY:
            cu.append((n, _esc(ten_may(m))))
    ra = ""
    if cu:
        cu.sort(reverse=True)
        ra += (f'<div class="msg warn" id="wu-qua-han"><b>Máy quá {QUA_HAN_VA_NGAY} ngày chưa có bản vá:</b> '
               f'{_liet_ke([f"{t} ({n} <span>ngày</span>)" for n, t in cu])}</div>')
    if khong_ro:
        ra += (f'<details class="tk-ghi" id="wu-khong-ro"><summary><b>Chưa rõ ngày vá gần nhất:</b> <span>{len(khong_ro)}</span></summary>'
               f'<p>{_liet_ke(khong_ro)}</p></details>')
    return ra


def _dem_html(d):
    dem = {}
    for x in d["may"].values():
        dem[x["tt"]] = dem.get(x["tt"], 0) + 1
    return "".join(f'<span class="tk-chip {_MAU.get(t, "")}" style="margin-right:6px;"><span>{_esc(n)}</span>: {dem[t]}</span>' for t, n in WU.TRANG_THAI.items() if t in dem)


def _ten_loai(d):
    return "Trả Windows Update về như cũ" if d["loai"] == "khoi_phuc" else "Cập nhật Windows"


def trang_chinh():
    nhac = "%02d:%02d" % divmod(WU.GIO_NHAC_MAC, 60)
    hang = [[gio(d["bat_dau"]), _ten_loai(d), d.get("boi") or "—", gio(d["hen"]) if d.get("hen") else "Ngay", Raw(_dem_html(d)),
             Raw(f'<a class="tk-nut" href="{GOC}/{_esc(k)}">Chi tiết</a>')] for k, d in WU.danh_sach()]
    chon = [i for i in request.args.getlist("may")]
    nay = datetime.now()
    tu, den = (t.strftime("%Y-%m-%dT%H:%M") for t in (nay + timedelta(minutes=1), nay + timedelta(days=30, minutes=-1)))
    body = f"""{_CSS}{_canh_bao_qua_han()}<div class="card"><h3 style="margin-top:0;">Cập nhật Windows ngay</h3>
      <p class="tk-ghi">Máy tải và cài bản vá bảo mật. Người đang dùng máy được hỏi trước và được hoãn tối đa {WU.HOAN_TOI_DA} lần; Console không gửi lệnh khởi động lại, người dùng tự bấm.
      Khi nhận lệnh, agent đặt Windows Update thành chỉ báo, không tự cài: máy chỉ được vá khi Console ra lệnh hoặc người dùng tự bấm.
      Cần agent bản mới; Windows Home và Windows Server bị bỏ qua.</p>
      <p class="tk-ghi">CHƯA KIỂM trên Windows thật: chính sách này có giữ được Windows không tự khởi động lại sau khi cài hay không, nhất là Windows 11.</p>
      <form method="POST" action="{GOC}/tao" class="tk-f">
      <div class="tk-hang" style="gap:14px;flex-wrap:wrap;">
        <div><label for="cg-loai">Áp dụng cho</label><select id="cg-loai" style="max-width:220px;margin:0;"><option value="may">Chọn máy</option><option value="nhom">Chọn group</option></select></div>
        <div><label for="wu-kieu">Thời điểm</label><select id="wu-kieu" name="kieu" style="max-width:220px;margin:0;"><option value="ngay">Cài ngay</option><option value="hen">Hẹn giờ</option></select></div>
        <div id="wu-o-hen"><label for="wu-hen">Giờ hẹn (giờ của Console)</label><input type="datetime-local" id="wu-hen" name="hen_luc" min="{tu}" max="{den}" style="max-width:240px;margin:0;"></div>
        <div><label for="wu-nhac">Nhắc khởi động lại lúc</label><input type="time" id="wu-nhac" name="gio_nhac" value="{nhac}" style="max-width:160px;margin:0;"></div>
      </div>
      {_chon_may_nhom_html(chon)}
      <div style="margin-top:12px;display:flex;gap:10px;flex-wrap:wrap;">
        <button class="tk-nut chinh" type="submit" id="wu-bat-dau">Bắt đầu</button>
        <span id="wu-hoi-ngay" hidden>Cập nhật Windows NGAY trên các máy đã chọn?</span><span id="wu-hoi-hen" hidden>Hẹn giờ cập nhật Windows trên các máy đã chọn?</span><span id="wu-hoi-so" hidden>Số máy:</span><span id="wu-hoi-tra" hidden>Trả cài đặt Windows Update của các máy đã chọn về như trước khi Console đổi? Máy đang chờ khởi động lại có thể bị Windows tự khởi động sau khi trả (CHƯA KIỂM).</span>
        <button class="tk-nut" type="submit" formaction="{GOC}/khoi-phuc" onclick="return confirm(document.getElementById('wu-hoi-tra').textContent);">Trả Windows Update về như cũ</button>
      </div></form></div>
      <h2>Các đợt đã ra lệnh</h2><div class="card">{_bang(["Lúc", "Việc", "Người ra lệnh", "Hẹn", "Trạng thái", ""], hang, "Chưa có đợt nào.")}</div>"""
    return trang(body, None, tieu_de="Cập nhật Windows", active=GOC, cuoi=JS_CHON + _JS)


def _nut(dot, viec, nhan, may=None, hoi=None, ten=""):
    """hoi = id cua the an chua cau hoi xac nhan."""
    an = f'<input type="hidden" name="may" value="{_esc(may)}">' if may else ""
    hoi_attr = f' data-ten="{_esc(ten)}" onsubmit="return confirm(document.getElementById(\'{hoi}\').textContent+\' \'+this.dataset.ten);"' if hoi else ""
    return f'<form method="POST" action="{GOC}/{_esc(dot)}/{viec}" style="display:inline;"{hoi_attr}>{an}<button class="tk-nut" type="submit">{_esc(nhan)}</button></form>'


def trang_dot_ct(dot):
    d = WU.chi_tiet(dot)
    if not d:
        abort(404)
    hang = []
    for mid, x in d["may"].items():
        ten_tt, duoi = WU.TRANG_THAI.get(x["tt"], x["tt"]), ""
        if x["tt"] == "hoan":
            duoi = f" {x.get('hoan', 0)}/{WU.HOAN_TOI_DA}"
        nhan = Raw(f'<span class="tk-chip {_MAU.get(x["tt"], "")}"><span>{_esc(ten_tt)}</span>{duoi}</span>')
        nut = _nut(dot, "huy", "Hủy", mid, "wu-hoi-huy", x["ten"]) if x["tt"] not in WU.CUOI else _nut(dot, "chay-lai", "Chạy lại", mid) if x["tt"] in _CHAY_LAI else ""
        hang.append([x["ten"], nhan, x.get("tb") or "—", ", ".join(x.get("kb") or []) or "—", gio(x.get("luc")), Raw(nut)])
    chung = ""
    if any(x["tt"] not in WU.CUOI for x in d["may"].values()):
        chung += _nut(dot, "huy", "Hủy cả đợt", hoi="wu-hoi-huy-dot")
    if any(x["tt"] in _CHAY_LAI for x in d["may"].values()):
        chung += " " + _nut(dot, "chay-lai", "Chạy lại máy lỗi, hết hạn, đã hủy")
    hen = gio(d["hen"]) if d.get("hen") else "Ngay"
    muc = (("Ra lệnh lúc", gio(d["bat_dau"])), ("Người ra lệnh", d.get("boi") or "—"), ("Thời điểm", hen), ("Hết hạn lúc", gio(d["het_han"])))
    dau = " · ".join(f"<span>{n}</span>: <span>{_esc(v)}</span>" for n, v in muc)
    body = (_CSS + f'<p><a href="{GOC}">← Cập nhật Windows</a></p><div class="card"><p class="tk-ghi" style="margin-top:0;"><b>{_esc(_ten_loai(d))}</b> · {dau}</p>'
            '<p class="tk-ghi">Máy đang tắt nhận lệnh khi bật lại. Tải lại trang để xem trạng thái mới.</p>'
            '<span id="wu-hoi-huy" hidden>Hủy cập nhật trên máy này?</span><span id="wu-hoi-huy-dot" hidden>Hủy các máy chưa cài trong đợt này? Máy đang cài dở vẫn cài tiếp.</span>'
            f'<div class="wu-nut">{chung}</div></div><div class="card">{_bang(["Máy", "Trạng thái", "Ghi chú", "Bản vá", "Lúc", ""], hang, lop=" wu-ct")}</div>')
    return trang(body, None, tieu_de="Cập nhật Windows: chi tiết đợt", active=GOC)


def _gio_nhac(s):
    try:
        t = datetime.strptime(s or "", "%H:%M")
    except ValueError:
        return WU.GIO_NHAC_MAC
    return t.hour * 60 + t.minute


def _ra_dot(ham, *a, **kw):
    try:
        dot = ham(*a, nguoi=session.get("user") or "", **kw)
    except ValueError as e:
        return chuyen(GOC, str(e), False)
    may = WU.chi_tiet(dot)["may"].values()
    bo = sum(1 for x in may if x["tt"] == "bo_qua")
    if bo == len(may):
        return chuyen(f"{GOC}/{dot}", "Không máy nào nhận lệnh: tất cả bị bỏ qua, xem lý do ở bảng bên dưới.", False)
    if bo:
        return chuyen(f"{GOC}/{dot}", "Đã ra lệnh, có máy bị bỏ qua: xem lý do ở bảng bên dưới.")
    return chuyen(f"{GOC}/{dot}", "Đã ra lệnh. Máy nhận ở nhịp liên lạc kế tiếp.")


def tao():
    f = request.form
    kieu, hen = f.get("kieu"), 0
    if kieu == "hen":
        try:
            hen = int(datetime.strptime(f.get("hen_luc") or "", "%Y-%m-%dT%H:%M").timestamp())
        except (ValueError, OverflowError, OSError):
            return chuyen(GOC, "Chọn giờ hẹn.", False)
        if not time.time() < hen <= time.time() + 30 * 86400:
            return chuyen(GOC, "Giờ hẹn phải ở tương lai, trong vòng 30 ngày.", False)
    elif kieu != "ngay":
        return chuyen(GOC, "Chọn cài ngay hoặc hẹn giờ.", False)
    elif f.get("hen_luc"):
        return chuyen(GOC, "Đã điền giờ hẹn nhưng đang chọn Cài ngay: chọn Hẹn giờ hoặc xóa giờ hẹn.", False)
    return _ra_dot(WU.tao, may_tu_form(f), gio_nhac=_gio_nhac(f.get("gio_nhac")), hen=hen)


def khoi_phuc():
    return _ra_dot(WU.khoi_phuc, may_tu_form(request.form))


def huy(dot):
    if not WU.chi_tiet(dot):
        abort(404)
    WU.huy(dot, request.form.get("may") or None)
    return chuyen(f"{GOC}/{dot}", "Đã hủy. Máy đang bật nhận lệnh hủy ở nhịp kế tiếp.")


def chay_lai(dot):
    d = WU.chi_tiet(dot)
    if not d:
        abort(404)
    mot = request.form.get("may")
    ids = [mid for mid, x in d["may"].items() if x["tt"] in _CHAY_LAI and (not mot or mid == mot)]
    if d["loai"] == "khoi_phuc":
        return _ra_dot(WU.khoi_phuc, ids)
    return _ra_dot(WU.tao, ids, gio_nhac=d["gio_nhac"])


def dang_ky(app):
    app.add_url_rule(GOC, "uem_wu", trang_chinh)
    app.add_url_rule(GOC + "/tao", "uem_wu_tao", tao, methods=["POST"])
    app.add_url_rule(GOC + "/khoi-phuc", "uem_wu_khoi_phuc", khoi_phuc, methods=["POST"])
    app.add_url_rule(GOC + "/<dot>", "uem_wu_dot", trang_dot_ct)
    app.add_url_rule(GOC + "/<dot>/huy", "uem_wu_huy", huy, methods=["POST"])
    app.add_url_rule(GOC + "/<dot>/chay-lai", "uem_wu_chay_lai", chay_lai, methods=["POST"])
