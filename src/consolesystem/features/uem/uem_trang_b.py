# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""
Quan ly may tram (UEM) - GIAO DIEN PHAN 2: Phan mem, Bao mat, Trien khai (WinGet), Profiles, Bao cao, Quan tri, Chua ho tro,
cac tab con lai cua tung may (duyet file, ho tro tu xa, nguon dien, trien khai, tac vu) va TOAN BO route /uem/*.
"""
import sys as _sys
_sys.modules["ui.uem_trang_b"] = _sys.modules[__name__]   # B2: ten cu tro toi chinh module nay ngay tu dau (vong import)
import csv
import io
import json
import os
import re
import tempfile
import time

from flask import Response, abort, jsonify, redirect, request, send_file

from ui import duongdan as _DD
from ui import tk_dongco as DC
from ui import tk_dulieu as DL
from consolesystem.core.esc import o_csv
from ui import uem_baocao as UBC
from ui import uem_buoc as UB
from ui import uem_dulieu as UD
from ui import uem_profiles as UP
from ui import uem_trang as T
from ui import uem_ketnoi as UK
from ui import uem_trienkhai as UT
from consolesystem.features.uem import uem_kichban as UKB
from consolesystem.features.uem import uem_agent_ql_trang as UQLT
from consolesystem.features.uem import uem_wu_trang as UWUT
from ui import uem_agent_trang as UAT
from ui import uem_agent as UA
from consolesystem.features.uem import uem_dieukhien as UDK
from consolesystem.features.uem import uem_sualoi as USL
from consolesystem.features.uem import uem_rustdesk as URD
from consolesystem.features.uem import uem_vnc_trang as UVT
from ui import uem_pki as PKI
from ui import uem_vnc as UV
from ui import uem_winget as UW
from ui.uem_trang import _esc, bc, bang, chip, chuyen, co_khong, gio, iso_gio, may_theo_id, ten_may, trang
from consolesystem.core import magic_packet as _MP

CON_QT = [("may", "Máy được giám sát"), ("agent", "Agent"), ("the", "Thẻ"), ("dia-diem", "Địa điểm"), ("metadata", "Thông tin thêm"), ("cai-dat", "Cài đặt chung"), ("nhat-ky", "Nhật ký tác vụ")]
CON_BM = [("", "Tổng hợp"), ("cap-nhat", "Cập nhật Windows")]


# ----------------------------------------------------------------- phan mem toan he thong
def _phan_mem_tong():
    pm = {}
    for m in DL.MAY.doc():
        for a in bc(m).get("applications", []):
            e = pm.setdefault(a["name"], {"nsx": a.get("publisher", ""), "ban": {}, "may": set()})
            e["ban"][a.get("version", "")] = e["ban"].get(a.get("version", ""), 0) + 1
            e["may"].add(m["id"])
    return pm


def trang_phan_mem():
    pm = _phan_mem_tong()
    ten_chon = request.args.get("ten", "")
    if ten_chon and ten_chon in pm:
        e = pm[ten_chon]
        ds_may = [m for m in DL.MAY.doc() if m["id"] in e["may"]]
        hang = []
        for m in ds_may:
            a = next((x for x in bc(m).get("applications", []) if x["name"] == ten_chon), {})
            hang.append([f'<a href="/uem/may/{m["id"]}/phan-mem">{_esc(ten_may(m))}</a>', m["ip"], a.get("version", ""), a.get("install_date") or "—"])
        return trang(f'<p><a class="tk-nut" href="/uem/phan-mem">Tất cả phần mềm</a></p><div class="card"><h3>{_esc(ten_chon)}</h3>'
                     f'<p class="tk-ghi">Nhà sản xuất: {_esc(e["nsx"]) or "—"} · cài trên {len(ds_may)} máy</p>{bang(["Máy", "IP", "Phiên bản", "Ngày cài"], hang)}</div>', "pm")
    ten_theo_id = {m["id"]: ten_may(m) for m in DL.MAY.doc()}

    def _o_may(v):
        ten = sorted(ten_theo_id.get(i, "") for i in v["may"])
        ten = [t for t in ten if t]
        return ", ".join(ten[:3]) + (f" … (+{len(ten) - 3})" if len(ten) > 3 else ""), " ".join(ten)

    hang = ""
    for k, v in sorted(pm.items(), key=lambda kv: (-len(kv[1]["may"]), kv[0].lower())):
        cot_may, loc_may = _o_may(v)
        hang += (f'<tr data-t="{_esc((k + " " + v["nsx"] + " " + loc_may).lower())}"><td><a href="/uem/phan-mem?ten={_esc(__import__("urllib.parse").parse.quote(k))}">{_esc(k)}</a></td>'
                 f'<td>{_esc(v["nsx"]) or "—"}</td><td>{len(v["ban"])}</td><td><b>{len(v["may"])}</b></td><td>{_esc(cot_may)}</td></tr>')
    if not pm:
        return trang('<div class="card"><p>Chưa có dữ liệu phần mềm. Gán tài khoản cho máy rồi bấm Lấy thông tin ở <a href="/uem/may">Máy tính</a>.</p></div>', "pm")
    return trang(f'<div class="card uem-ds" data-trang="20"><div class="uem-loc"><input type="text" class="uem-tim" placeholder="Tìm phần mềm, nhà sản xuất hoặc tên máy">'
                 f'<span class="tk-ghi"><b class="uem-dem"></b> phần mềm khác nhau</span><a class="tk-nut" href="/uem/bao-cao/phan-mem.csv">Tải CSV</a></div>'
                 f'<div class="uem-bang-cuon"><table class="tk-bang"><thead><tr><th>Phần mềm</th><th>Nhà sản xuất</th><th>Số phiên bản</th><th>Số máy</th><th>Máy</th></tr></thead><tbody>{hang}</tbody></table></div></div>', "pm")


# ----------------------------------------------------------------- bao mat
def nhan_bitlocker(st):
    """Encrypted = da bat; Unencrypted = may ho tro nhung chua bat; con lai (Unknown/trong) = khong ho tro hoac khong doc duoc."""
    if st == "Encrypted":
        return chip("Đã bật", "xanh")
    if st == "Unencrypted":
        return chip("Chưa bật", "vang")
    return chip("Không hỗ trợ / không đọc được", "")


def van_de_bao_mat(r):
    """Danh sach van de bao mat ro rang cua 1 bao cao: diệt virus tat/cu, tuong lua tat, SMB1 bat. (BitLocker khong tinh: nhieu may khong ho tro.)"""
    vd = []
    av = r.get("antivirus") or {}
    if not av.get("name"):
        vd.append("Không có diệt virus")
    elif not av.get("is_active"):
        vd.append("Diệt virus đang tắt")
    elif not av.get("is_updated"):
        vd.append("CSDL diệt virus cũ")
    tat = [x.get("ten", "?") for x in (r.get("firewall") or []) if not x.get("bat")]
    if tat:
        vd.append("Tường lửa tắt: " + ", ".join(tat))
    if str(r.get("smb1", "")).lower() == "enabled":
        vd.append("SMB1 đang bật")
    return vd


def trang_bao_mat(muc=""):
    ds = [m for m in DL.MAY.doc() if m.get("giam_sat", True) and bc(m)]
    con = '<div class="uem-con">' + "".join(f'<a href="/uem/bao-mat{("/" + k) if k else ""}" class="{"on" if k == muc else ""}">{n}</a>' for k, n in CON_BM) + "</div>"
    if not ds:
        return trang(con + '<div class="card"><p>Chưa có báo cáo của máy nào.</p></div>', "bm")
    hang = ""
    for m in ds:
        r = bc(m)
        if muc == "cap-nhat":
            su = r.get("systemupdate") or {}
            cho = len(r.get("pending_updates", []))
            hang += (f'<tr data-t="{_esc((ten_may(m) + " " + m["ip"]).lower())}"><td><a href="/uem/may/{m["id"]}/cap-nhat">{_esc(ten_may(m))}</a></td><td>{_esc(UBC.ten_cap_nhat_tu_dong(su.get("status")))}</td>'
                     f'<td>{_esc(iso_gio(su.get("last_search")))}</td><td>{_esc(iso_gio(su.get("last_install")))}</td><td>{chip(str(cho) + " bản chờ", "vang") if cho else chip("Đã cập nhật", "xanh")}</td></tr>')
        else:
            av, fw = r.get("antivirus") or {}, r.get("firewall") or []
            c = next((d for d in r.get("logicaldisks", []) if d.get("label") == "C:"), {})
            van_de = van_de_bao_mat(r)
            ghi_vd = f'<div class="tk-ghi" style="color:var(--do);">{_esc("; ".join(van_de))}</div>' if van_de else ""
            hang += (f'<tr data-t="{_esc((ten_may(m) + " " + m["ip"] + " " + av.get("name", "")).lower())}" data-vd="{"1" if van_de else ""}"><td><a href="/uem/may/{m["id"]}">{_esc(ten_may(m))}</a>{ghi_vd}</td>'
                     f'<td>{chip(av.get("name") or "Không có", "xanh" if av.get("is_active") else "do")}</td><td>{co_khong(av.get("is_updated"), "Mới", "Cũ")}</td>'
                     f'<td>{" ".join(chip(x["ten"], "xanh" if x["bat"] else "do") for x in fw) or "—"}</td>'
                     f'<td>{nhan_bitlocker(c.get("bitlocker_status"))}</td>'
                     f'<td>{co_khong(str(r.get("smb1", "")).lower() != "enabled", "Tắt", "BẬT")}</td>'
                     f'<td class="tk-ghi">{gio(m.get("bao_cao_luc"))}</td></tr>')
    cot = (["Máy", "Tự động cập nhật", "Tìm lần cuối", "Cài lần cuối", "Chờ cài"] if muc == "cap-nhat"
           else ["Máy", "Diệt virus", "CSDL", "Tường lửa (đang bật)", "BitLocker ổ C", "SMB1", "Báo cáo lúc"])
    loc_vd = ('<select class="uem-chon" data-k="vd"><option value="">Mọi máy</option><option value="1">Chỉ máy có vấn đề</option></select>'
              '<form method="POST" action="/uem/bao-mat/lam-moi" style="display:inline;margin:0;"><button class="tk-nut" type="submit" title="Lấy lại báo cáo của mọi máy để cột Tường lửa, Diệt virus... cập nhật ngay">Làm mới dữ liệu</button></form>'
              if muc != "cap-nhat" else "")
    return trang(con + f'<div class="card uem-ds" data-trang="20"><div class="uem-loc"><input type="text" class="uem-tim" placeholder="Tìm máy">{loc_vd}<span class="tk-ghi"><b class="uem-dem"></b> máy</span></div>'
                 f'<div class="uem-bang-cuon"><table class="tk-bang"><thead><tr>{"".join(f"<th>{c}</th>" for c in cot)}</tr></thead><tbody>{hang}</tbody></table></div></div>', "bm")


# ----------------------------------------------------------------- trien khai (uem_trienkhai_trang.py) + profiles (uem_profiles_trang.py)
from consolesystem.features.uem.uem_trienkhai_trang import (  # noqa: E402,F401  (uem_kichban dung TB._thanh_tab_cai, TB.JS_CHON...)
    JS_TIEN_DO, CSS_CHON, JS_CHON, _chon_may_nhom_html, may_tu_form, _thanh_tab_cai, trang_dot, trang_dot_ct, trang_kho,
    trang_trien_khai, trang_goi, trang_lich_su)
from consolesystem.features.uem.uem_profiles_trang import trang_profiles, trang_profile, _o_nhap  # noqa: E402,F401


# ----------------------------------------------------------------- bao cao
def _csv(ten, cot, hang):
    s = io.StringIO()
    w = csv.writer(s)
    w.writerow(cot)
    w.writerows([o_csv(v) for v in dong] for dong in hang)     # ten phan mem, may in... do may tram gui len
    return Response("﻿" + s.getvalue(), mimetype="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{ten}"'})


BAO_CAO = {
    "may": ("Danh sách máy", "may.csv"), "phan-mem": ("Phần mềm trên tất cả máy", "phan-mem.csv"), "o-dia": ("Ổ đĩa và BitLocker", "o-dia.csv"),
    "bao-mat": ("Bảo mật", "bao-mat.csv"), "cap-nhat": ("Cập nhật Windows đang chờ", "cap-nhat.csv"), "may-in": ("Máy in", "may-in.csv"), "mang": ("Card mạng", "mang.csv"),
    "lau-khong-bao-cao": ("Máy lâu không báo cáo (quá 24 giờ)", "lau-khong-bao-cao.csv"), "o-gan-day": ("Ổ đĩa gần đầy (dùng từ 90%)", "o-gan-day.csv"),
    "van-de-bao-mat": ("Máy có vấn đề bảo mật (diệt virus, tường lửa, SMB1)", "van-de-bao-mat.csv"), "chua-bitlocker": ("Ổ chưa bật BitLocker", "chua-bitlocker.csv")}


def _csv_canh_bao(loai):
    """Mau lam san chi liet ke may CAN XU LY: chi may dang giam sat (may da vo hieu khong tinh)."""
    gs = [m for m in DL.MAY.doc() if m.get("giam_sat", True)]
    co = [m for m in gs if bc(m)]
    if loai == "lau-khong-bao-cao":
        now = time.time()
        cu = sorted((m for m in gs if (m.get("tai_khoan_id") or UA.co_agent(m)) and now - (m.get("bao_cao_luc") or 0) > 86400), key=lambda m: m.get("bao_cao_luc") or 0)
        return _csv("lau-khong-bao-cao.csv", ["Máy", "IP", "Báo cáo lần cuối", "Số ngày chưa báo cáo"],
                    [[ten_may(m), m["ip"], gio(m["bao_cao_luc"]) if m.get("bao_cao_luc") else "Chưa từng báo cáo",
                      int((now - m["bao_cao_luc"]) // 86400) if m.get("bao_cao_luc") else ""] for m in cu])
    if loai == "o-gan-day":
        day = sorted(((m, d) for m in co for d in bc(m).get("logicaldisks", []) if d.get("usage", 0) >= 90 and d.get("drive_type") != 5),   # 5 = o dia quang: luon "day"
                     key=lambda x: -x[1]["usage"])
        return _csv("o-gan-day.csv", ["Máy", "Ổ", "Dung lượng", "Còn trống", "Mức dùng %"],
                    [[ten_may(m), d.get("label", ""), d.get("size_in_units", ""), d.get("remaining_space_in_units", ""), d["usage"]] for m, d in day])
    if loai == "van-de-bao-mat":
        return _csv("van-de-bao-mat.csv", ["Máy", "IP", "Vấn đề", "Báo cáo lúc"],
                    [[ten_may(m), m["ip"], "; ".join(vd), gio(m.get("bao_cao_luc"))] for m in co if (vd := van_de_bao_mat(bc(m)))])
    return _csv("chua-bitlocker.csv", ["Máy", "Ổ", "Dung lượng", "Báo cáo lúc"],
                [[ten_may(m), d.get("label", ""), d.get("size_in_units", ""), gio(m.get("bao_cao_luc"))]
                 for m in co for d in bc(m).get("logicaldisks", []) if d.get("bitlocker_status") == "Unencrypted"])


def csv_bao_cao(loai):
    if loai in ("lau-khong-bao-cao", "o-gan-day", "van-de-bao-mat", "chua-bitlocker"):
        return _csv_canh_bao(loai)
    ds = [m for m in DL.MAY.doc() if bc(m)]
    if loai == "may":
        return _csv("may.csv", ["Tên", "IP", "MAC", "Hệ điều hành", "Phiên bản", "Hãng", "Model", "Serial", "CPU", "RAM", "Người dùng", "Báo cáo lúc"],
                    [[ten_may(m), m["ip"], bc(m).get("mac", ""), (bc(m).get("operatingsystem") or {}).get("description", ""), (bc(m).get("operatingsystem") or {}).get("version", ""),
                      (bc(m).get("computer") or {}).get("manufacturer", ""), (bc(m).get("computer") or {}).get("model", ""), (bc(m).get("computer") or {}).get("serial", ""),
                      (bc(m).get("computer") or {}).get("processor", ""), (bc(m).get("computer") or {}).get("memory", ""), (bc(m).get("operatingsystem") or {}).get("username", ""), gio(m.get("bao_cao_luc"))] for m in ds])
    if loai == "phan-mem":
        return _csv("phan-mem.csv", ["Máy", "IP", "Phần mềm", "Phiên bản", "Nhà sản xuất", "Ngày cài"],
                    [[ten_may(m), m["ip"], a["name"], a.get("version", ""), a.get("publisher", ""), a.get("install_date", "")] for m in ds for a in bc(m).get("applications", [])])
    if loai == "o-dia":
        return _csv("o-dia.csv", ["Máy", "Ổ", "Hệ tập tin", "Dung lượng", "Còn trống", "Mức dùng %", "BitLocker"],
                    [[ten_may(m), d["label"], d["filesystem"], d["size_in_units"], d["remaining_space_in_units"], d["usage"], d["bitlocker_status"]] for m in ds for d in bc(m).get("logicaldisks", [])])
    if loai == "bao-mat":
        return _csv("bao-mat.csv", ["Máy", "Diệt virus", "Đang bật", "CSDL mới", "Tường lửa tắt", "SMB1", "Tự động cập nhật"],
                    [[ten_may(m), (bc(m).get("antivirus") or {}).get("name", ""), (bc(m).get("antivirus") or {}).get("is_active", ""), (bc(m).get("antivirus") or {}).get("is_updated", ""),
                      ", ".join(x["ten"] for x in bc(m).get("firewall", []) if not x["bat"]), bc(m).get("smb1", ""), UBC.ten_cap_nhat_tu_dong((bc(m).get("systemupdate") or {}).get("status"))] for m in ds])
    if loai == "cap-nhat":
        return _csv("cap-nhat.csv", ["Máy", "Tiêu đề", "KB"], [[ten_may(m), u["title"], u.get("kb", "")] for m in ds for u in bc(m).get("pending_updates", [])])
    if loai == "may-in":
        return _csv("may-in.csv", ["Máy", "Máy in", "Cổng", "Mặc định", "Mạng", "Chia sẻ"], [[ten_may(m), p["name"], p["port"], p["is_default"], p["is_network"], p["is_shared"]] for m in ds for p in bc(m).get("printers", [])])
    if loai == "mang":
        return _csv("mang.csv", ["Máy", "Card", "MAC", "IP", "Cổng mặc định", "DNS", "DHCP"], [[ten_may(m), n["name"], n["mac_address"], n["addresses"], n["default_gateway"], n["dns_servers"], n["dhcp_enabled"]] for m in ds for n in bc(m).get("networkadapters", [])])
    abort(404)


def trang_bao_cao():
    h = "".join(f'<tr><td><b>{n}</b></td><td><a class="tk-nut" href="/uem/bao-cao/{f}">Tải CSV</a></td></tr>' for k, (n, f) in BAO_CAO.items())
    return trang(f'<div class="card"><table class="tk-bang"><tr><th>Báo cáo</th><th></th></tr>{h}</table><p class="tk-ghi">Tệp CSV mở được bằng Excel (có dấu tiếng Việt). Số liệu lấy từ báo cáo gần nhất của từng máy.</p></div>', "bc")


# ----------------------------------------------------------------- quan tri
def trang_quan_tri(muc):
    con = '<div class="uem-con">' + "".join(f'<a href="/uem/quan-tri/{k}" class="{"on" if k == muc else ""}">{n}</a>' for k, n in CON_QT) + "</div>"
    if muc == "may":
        tk = DL.tai_khoan_cong_khai()
        opt = "".join(f'<option value="{t["id"]}">{_esc(t["ten"])} ({_esc(t["user"])})</option>' for t in tk)
        hang = ""
        for m in DL.MAY.doc():
            nhan, mau = T.trang_thai_may(m)
            hang += (f'<tr><td><a href="/uem/may/{m["id"]}"><b>{_esc(ten_may(m))}</b></a><div class="tk-ghi">{_esc(m["ip"])}</div></td><td><span class="uem-dot {mau}"></span>{_esc(nhan)}</td>'
                     f'<td>{_esc(next((t["ten"] for t in tk if t["id"] == m.get("tai_khoan_id")), "—"))}</td><td>{_esc(gio(m.get("bao_cao_luc")))}</td>'
                     f'<td style="white-space:nowrap;"><form method="POST" action="/uem/may/{m["id"]}/bao-cao-ngay" style="display:inline;"><button class="tk-nut">Lấy thông tin</button></form> '
                     f'<form method="POST" action="/uem/may/{m["id"]}/quan-ly" style="display:inline;"><input type="hidden" name="chi" value="giam_sat"><input type="hidden" name="giam_sat" value="{"" if m.get("giam_sat", True) else "1"}">'
                     f'<button class="tk-nut">{"Vô hiệu" if m.get("giam_sat", True) else "Bật lại"}</button></form></td></tr>')
        return trang(con + f'<div class="card">{("<table class=tk-bang><tr><th>Máy</th><th>Trạng thái</th><th>Tài khoản</th><th>Báo cáo lúc</th><th></th></tr>" + hang + "</table>") if hang else "<p class=tk-ghi>Chưa có máy nào.</p>"}'
                     f'<p class="tk-ghi">Danh sách máy dùng chung với <a href="/deployos/trienkhai/may">Triển khai phần mềm, Máy</a> và <a href="/deployos/trienkhai/may/quet">Quét mạng</a>. Máy chưa gán tài khoản quản trị thì chưa lấy được báo cáo: gán ở tab Quản lý của máy hoặc chọn nhiều máy ở trang Máy tính.</p></div>', "qt", tieu_de=dict(CON_QT).get(muc, "Quản trị"), phu_de="Quản lý máy trạm · Quản trị")
    if muc in ("the", "dia-diem", "metadata"):
        kho, ten = {"the": (UD.THE, "Thẻ"), "dia-diem": (UD.DIA_DIEM, "Địa điểm"), "metadata": (UD.METADATA, "Trường thông tin thêm")}[muc]
        ds = kho.doc()
        hang = ""
        for x in ds:
            dung = (sum(1 for m in DL.MAY.doc() if x["id"] in m.get("the", [])) if muc == "the" else
                    sum(1 for m in DL.MAY.doc() if m.get("dia_diem") == x["id"]) if muc == "dia-diem" else sum(1 for m in DL.MAY.doc() if (m.get("metadata") or {}).get(x["id"])))
            mau = f'<span class="uem-tag" style="background:{_esc(x.get("mau") or "#6366f1")}">{_esc(x["ten"])}</span>' if muc == "the" else f'<b>{_esc(x["ten"])}</b>'
            hang += (f'<tr><td>{mau}</td><td>{_esc(x.get("mo_ta", ""))}</td><td>{dung} máy</td><td style="white-space:nowrap;"><a class="tk-nut" href="/uem/quan-tri/{muc}?sua={x["id"]}">Sửa</a> '
                     f'<form method="POST" action="/uem/quan-tri/{muc}/xoa" style="display:inline;" onsubmit="return confirm(\'Xóa mục này?\');"><input type="hidden" name="id" value="{x["id"]}"><button class="tk-nut do">Xóa</button></form></td></tr>')
        sua = DL.tim(ds, request.args.get("sua", ""))
        mau_o = f'<label>Màu</label><input type="color" name="mau" value="{_esc((sua or {}).get("mau") or "#6366f1")}" style="height:42px;width:90px;padding:2px;">' if muc == "the" else ""
        return trang(con + f'<div class="card">{("<table class=tk-bang><tr><th>Tên</th><th>Mô tả</th><th>Đang dùng</th><th></th></tr>" + hang + "</table>") if hang else "<p class=tk-ghi>Chưa có mục nào.</p>"}</div>'
                     f'<h2>{"Sửa" if sua else "Thêm"} {ten.lower()}</h2><div class="card"><form method="POST" action="/uem/quan-tri/{muc}/luu" class="tk-f"><input type="hidden" name="id" value="{(sua or {}).get("id", "")}">'
                     f'<label>Tên</label><input type="text" name="ten" value="{_esc((sua or {}).get("ten", ""))}" required maxlength="60"><label>Mô tả</label><input type="text" name="mo_ta" value="{_esc((sua or {}).get("mo_ta", ""))}" maxlength="200">{mau_o}'
                     f'<div style="margin-top:12px;"><button class="tk-nut chinh" type="submit">Lưu</button></div></form></div>', "qt", tieu_de=dict(CON_QT).get(muc, "Quản trị"), phu_de="Quản lý máy trạm · Quản trị")
    if muc == "agent":
        return trang(con + UAT.trang_admin(), "qt", tieu_de=dict(CON_QT).get(muc, "Quản trị"), phu_de="Quản lý máy trạm · Quản trị")
    if muc == "cai-dat":
        cd = UD.cai_dat()
        return trang(con + f'''<div class="card"><form method="POST" action="/uem/quan-tri/cai-dat" class="tk-f">
          <label class="tk-o"><input type="checkbox" name="tu_dong_giam_sat" value="1"{" checked" if cd.get("tu_dong_giam_sat", True) else ""}><span><b>Tự động lấy báo cáo định kỳ</b><small>Tắt = chỉ lấy khi bấm Lấy thông tin</small></span></label>
          <label>Chu kỳ lấy báo cáo (phút, từ 5 đến 1440)</label><input type="text" name="tan_suat_bao_cao" value="{int(cd.get("tan_suat_bao_cao", 60))}" style="max-width:140px;">
          <label>Chu kỳ áp dụng profile (phút, từ 5 đến 1440)</label><input type="text" name="tan_suat_profile" value="{int(cd.get("tan_suat_profile", 30))}" style="max-width:140px;">
          <div style="margin-top:12px;"><button class="tk-nut chinh" type="submit">Lưu</button></div></form></div>
          <div class="card" style="margin-top:14px;"><h3>Danh mục WinGet</h3><p class="tk-ghi">{UW.so_goi():,} gói. Tự cập nhật mỗi 24 giờ khi có Internet.</p>
          <form method="POST" action="/uem/trien-khai/danh-muc"><button class="tk-nut">Cập nhật ngay</button></form></div>''', "qt", tieu_de=dict(CON_QT).get(muc, "Quản trị"), phu_de="Quản lý máy trạm · Quản trị")
    if muc == "nhat-ky":
        tong = []
        ten = {m["id"]: ten_may(m) for m in DL.MAY.doc()}
        for mid, ds in UD.BAO_CAO_TAC_VU.doc().items():
            for x in ds:
                tong.append((x["luc"], ten.get(mid, "(máy đã xóa)"), x))
        tong.sort(key=lambda t: -t[0])
        hang = [[gio(l), t, {"profile": "Profile", "trien_khai": "Triển khai", "tu_xa": "Điều khiển"}.get(x["nguon"], x["nguon"]), x["ten"], chip("Thành công" if x["ok"] else "Lỗi", "xanh" if x["ok"] else "do"), x["tb"]] for l, t, x in tong[:300]]
        return trang(con + f'<div class="card">{bang(["Lúc", "Máy", "Nguồn", "Tác vụ", "Kết quả", "Chi tiết"], hang, "Chưa có tác vụ nào.")}</div>', "qt", tieu_de=dict(CON_QT).get(muc, "Quản trị"), phu_de="Quản lý máy trạm · Quản trị")
    abort(404)


# ----------------------------------------------------------------- tab con lai cua may
def _ket_noi_may(m, bat_buoc_winrm=False):
    """(client, mat_khau) - qua agent neu dang song, khong thi WinRM. Loi -> UK.LoiMay (thong diep tieng Viet)."""
    c, mk, _loai = UK.ket_noi(m, bat_buoc_winrm=bat_buoc_winrm)
    return c, mk


def _duong_hop_le(p):
    return bool(p) and len(p) <= 400 and not re.search(r"[\x00-\x1f<>\"|?*]", p.replace("\\\\", "\\"))


def liet_ke_thu_muc(m, duong):
    c, mk = _ket_noi_may(m)
    if not duong:
        # Chi o co phuong tien (Size co gia tri): o DVD/USB rong khong co dia thi Windows van liet ke nhung bam vao se loi "khong ton tai"
        ps = ("$r = @(Get-CimInstance Win32_LogicalDisk | Where-Object { $_.Size } | ForEach-Object { [pscustomobject]@{Name=($_.DeviceID + '\\');Length=0;Dir=$true;Time=''} }); "
              "if ($r.Count -eq 0) { '[]' } else { ConvertTo-Json -InputObject $r -Compress }")
    else:
        ps = (f"$ErrorActionPreference='Stop'; $r = @(Get-ChildItem -LiteralPath {DC._q(duong)} -Force | Select-Object -First 1000 | ForEach-Object "
              "{ [pscustomobject]@{Name=$_.Name;Length=[int64]($(if($_.PSIsContainer){0}else{$_.Length}));Dir=[bool]$_.PSIsContainer;Time=$_.LastWriteTime.ToString('s')} }); "
              "if ($r.Count -eq 0) { '[]' } else { ConvertTo-Json -InputObject $r -Compress }")
    out, err = DC._chay_ps(c, ps)
    import json
    if err or not out.strip():
        raise RuntimeError(DC._loi_dep(err or "Không đọc được thư mục.", mk))
    d = json.loads(out)
    return [d] if isinstance(d, dict) else d


def _dung_luong(n):
    for d in ("B", "KB", "MB", "GB"):
        if n < 1024 or d == "GB":
            return f"{n:.0f} {d}" if d == "B" else f"{n:.1f} {d}"
        n /= 1024


def tab_duyet_file(m):
    duong = (request.args.get("p") or "").strip()
    if duong and not _duong_hop_le(duong):
        return T.khung_may(m, "duyet-file", '<div class="msg err">Đường dẫn không hợp lệ.</div>')
    if not UK.co_the_ket_noi(m):
        return T.khung_may(m, "duyet-file", T._chua_bao_cao(m))
    try:
        ds = liet_ke_thu_muc(m, duong)
    except Exception as e:
        return T.khung_may(m, "duyet-file", f'<div class="msg err">{_esc(DC._loi_dep(e))}</div>')
    import urllib.parse as up
    base = f"/uem/may/{m['id']}/duyet-file"
    lenh = ""
    if duong:
        cha = duong.rstrip("\\")
        cha = cha[:cha.rfind("\\")] if "\\" in cha else ""
        if len(cha) == 2 and cha[1] == ":":
            cha += "\\"
        lenh = f'<a class="tk-nut" href="{base}?p={up.quote(cha)}">Lên một cấp</a>'
    hang = ""
    for x in sorted(ds, key=lambda x: (not x["Dir"], x["Name"].lower())):
        day = (duong.rstrip("\\") + "\\" + x["Name"]) if duong else x["Name"]
        if x["Dir"]:
            ten = f'<a href="{base}?p={_esc(up.quote(day))}"><b>{_esc(x["Name"])}</b></a>'
            thao = (f'<form method="POST" action="{base}/xoa" style="display:inline;" onsubmit="return confirm(\'Xóa thư mục này và mọi thứ bên trong?\');">'
                    f'<input type="hidden" name="p" value="{_esc(day)}"><input type="hidden" name="cha" value="{_esc(duong)}"><button class="tk-nut do">Xóa</button></form>') if duong else ""
        else:
            ten = _esc(x["Name"])
            thao = (f'<a class="tk-nut" href="{base}/tai?p={_esc(up.quote(day))}">Tải về</a> '
                    f'<form method="POST" action="{base}/xoa" style="display:inline;" onsubmit="return confirm(\'Xóa file này?\');"><input type="hidden" name="p" value="{_esc(day)}"><input type="hidden" name="cha" value="{_esc(duong)}"><button class="tk-nut do">Xóa</button></form>')
        hang += f'<tr data-t="{_esc(x["Name"].lower())}"><td>{"📁" if x["Dir"] else "📄"} {ten}</td><td>{"" if x["Dir"] else _dung_luong(x["Length"])}</td><td>{_esc((x.get("Time") or "").replace("T", " "))}</td><td style="white-space:nowrap;">{thao}</td></tr>'
    tren = (f'<div class="card"><form method="POST" action="{base}/tao-thu-muc" class="tk-f tk-hang" style="margin-bottom:10px;"><input type="hidden" name="cha" value="{_esc(duong)}">'
            f'<input type="text" name="ten" placeholder="Tên thư mục mới" style="margin:0;height:40px;max-width:240px;" required><button class="tk-nut">Tạo thư mục</button></form>'
            f'<form method="POST" action="{base}/tai-len" enctype="multipart/form-data" class="tk-f tk-hang"><input type="hidden" name="cha" value="{_esc(duong)}">'
            f'<input type="file" name="tep" required style="margin:0;"><button class="tk-nut">Tải file lên (tối đa 200 MB)</button></form></div>') if duong else ""
    body = (f'<div class="uem-duong"><a href="{base}">Máy này</a>' + (f' <span>›</span> <b>{_esc(duong)}</b>' if duong else "") + f' {lenh}</div>{tren}'
            f'<div class="card uem-ds" data-trang="50"><div class="uem-loc"><input type="text" class="uem-tim" placeholder="Lọc trong thư mục này"><span class="tk-ghi"><b class="uem-dem"></b> mục</span></div>'
            f'<div class="uem-bang-cuon"><table class="tk-bang"><thead><tr><th>Tên</th><th>Dung lượng</th><th>Sửa lúc</th><th></th></tr></thead><tbody>{hang}</tbody></table></div></div>')
    return T.khung_may(m, "duyet-file", body)


def nginx_vnc_san_sang():
    """True neu nginx da co duong /uem-vnc-ws/ (hoac khong the kiem tra, vd may phat trien)."""
    try:
        with open("/etc/nginx/sites-available/console-pi.conf", encoding="utf-8") as f:
            return "uem-vnc-ws" in f.read()
    except OSError:
        return True


def tab_tu_xa(m):
    user, _ = DL.lay_tai_khoan(m.get("tai_khoan_id"))
    v = m.get("vnc") or {}
    ma = f"/uem/may/{m['id']}/tu-xa"
    canh = ("" if nginx_vnc_san_sang() else
            '<div class="msg warn">Chưa cấu hình nginx cho điều khiển từ xa. Chạy trong Terminal: <code>sudo bash /opt/console-pi/tools/cai-vnc.sh</code> rồi tải lại trang.</div>')
    trang_thai = (chip("Đã cài TightVNC " + _esc(v.get("ban", "")), "xanh") if v.get("da_cai") else chip("Chưa cài" if "da_cai" in v else "Chưa kiểm tra", "vang"))
    nut_tat = ("onsubmit=\"var b=this.querySelector('button');b.disabled=true;b.textContent='Đang xử lý, chờ khoảng 1 phút...';\"")
    return T.khung_may(m, "tu-xa", URD.khoi_tu_xa(m) + f'''{canh}<div class="card"><h3>Điều khiển màn hình ngay trong trình duyệt (VNC)</h3>
      <p>Thấy và điều khiển đúng màn hình đang hiện trên máy, kể cả màn hình đăng nhập. Mỗi phiên dùng mã PIN ngẫu nhiên, đóng tab là tự tắt. <b>Máy có agent</b>: kết nối đi ngược qua mTLS, TightVNC chỉ nghe 127.0.0.1 (không mở cổng ra mạng). <b>Máy chỉ có WinRM</b>: Console System kết nối thẳng tới cổng 5900, chỉ cho đúng IP Console System.</p>
      <p>Trạng thái: {trang_thai}</p>
      <p class="tk-ghi">Cài / kiểm tra / gỡ TightVNC: vào <a href="/rustdesk/vnc">Phần mềm remote, Remote VNC</a> (chọn được nhiều máy một lần).</p>
      <form method="POST" action="{ma}/vnc/mo" class="tk-f" style="margin-top:14px;" {nut_tat}>
        <label class="tk-o"><input type="checkbox" name="bao" value="1" checked><span><b>Hiện thông báo cho người đang dùng máy</b><small>Cửa sổ nhỏ trên màn hình máy đó trước khi kết nối</small></span></label>
        <label class="tk-o"><input type="checkbox" name="phep" value="1"><span><b>Xin phép người đang ngồi trước máy</b><small>Hiện hộp Có/Không trên màn hình máy đó (chỉ khi máy có agent); họ từ chối hoặc 40 giây không trả lời thì không kết nối</small></span></label>
        <div style="margin-top:10px;"><button class="tk-nut chinh" type="submit">Mở màn hình</button></div></form>
      <p class="tk-ghi">Cần cài TightVNC một lần ở trang <a href="/rustdesk/vnc">Remote VNC</a>: dịch vụ thủ công, luôn tắt khi không có phiên.</p></div>
      <div class="card" style="margin-top:14px;"><h3>Remote Desktop (RDP)</h3>
      <p>Tải tệp .rdp rồi mở bằng Remote Desktop Connection. Tệp không chứa mật khẩu. Máy đích cần bật Remote Desktop.</p>
      <p class="tk-ghi">Địa chỉ: {_esc(m["ip"])}{" · tài khoản " + _esc(user) if user else ""}</p>
      <a class="tk-nut" href="{ma}/rdp">Tải tệp RDP</a></div>
      <div class="card" style="margin-top:14px;"><h3>Chạy lệnh PowerShell</h3>
      <form method="POST" action="/uem/may/{m["id"]}/lenh" class="tk-f"><label>Lệnh chạy trên máy</label>
        <textarea name="lenh" rows="4" style="width:100%;max-width:none;font-family:var(--mono);" required placeholder="Get-Service | Where-Object Status -eq Running | Select-Object -First 5"></textarea>
        <div style="margin-top:10px;"><button class="tk-nut chinh" type="submit">Chạy lệnh</button></div></form>
      {('<pre style="white-space:pre-wrap;margin-top:14px;max-height:420px;overflow:auto;">' + _esc(KET_QUA_LENH.pop(m["id"], "")) + "</pre>") if m["id"] in KET_QUA_LENH else ""}</div>''')


KET_QUA_LENH = {}


def _loi_shutdown(out, err, mk):
    if "no shutdown was in progress" in out:
        return "Không có lệnh tắt/khởi động lại nào đang chờ để hủy."
    dong = re.sub(r"^shutdown\.exe\s*:\s*", "", out.split("At line:")[0].strip())
    return dong[:200] or DC._loi_dep(err, mk)


def tab_nguon(m):
    return T.khung_may(m, "nguon", f'''<div class="uem-2"><div class="card"><h3>Bật máy (Wake-on-LAN)</h3>
      <p class="tk-ghi">MAC: {_esc(m.get("mac") or "chưa có, nhập ở tab Quản lý")}. Máy phải bật Wake-on-LAN trong BIOS và cùng mạng LAN với Console System.</p>
      <form method="POST" action="/uem/may/{m["id"]}/nguon"><input type="hidden" name="viec" value="bat"><button class="tk-nut xanh" type="submit">Gửi gói đánh thức</button></form></div>
      <div class="card"><h3>Tắt / khởi động lại</h3><form method="POST" action="/uem/may/{m["id"]}/nguon" class="tk-f"><label>Hành động</label>
        <select name="viec" style="max-width:260px;"><option value="khoi_dong_lai">Khởi động lại</option><option value="tat">Tắt máy</option><option value="ngu_dong">Ngủ đông</option><option value="huy">Hủy lệnh tắt/khởi động lại đang chờ</option></select>
        <label>Sau bao nhiêu giây (0 đến 86400)</label><input type="text" name="sau" value="30" style="max-width:140px;">
        <label>Thông báo hiện trên màn hình máy đó</label><input type="text" name="tin" value="Quản trị viên yêu cầu khởi động lại/tắt máy." maxlength="200">
        <div style="margin-top:12px;"><button class="tk-nut do" type="submit" onclick="return confirm('Chắc chắn thực hiện trên máy này?');">Thực hiện</button></div></form></div></div>''')


def tab_trien_khai_may(m):
    ls = [x for x in reversed(UD.TRIEN_KHAI.doc()) if x.get("may_id") == m["id"]][:50]
    hang = [[gio(x["luc"]), UT.TEN_HANH_DONG.get(x.get("hanh_dong"), ""), x.get("ten_goi", ""), chip({"da_dat": "Đã đúng sẵn", "da_lam": "Hoàn tất"}.get(x.get("tt"), "Lỗi"), "do" if x.get("tt") == "loi" else "xanh"), x.get("tb", "")] for x in ls]
    return T.khung_may(m, "trien-khai", f'''<div class="card"><h3>Cài / gỡ phần mềm WinGet trên máy này</h3>
      <form method="GET" action="/uem/trien-khai" class="tk-f tk-hang"><input type="text" name="q" placeholder="Tìm phần mềm" style="margin:0;height:42px;max-width:300px;" required><button class="tk-nut chinh">Tìm trong danh mục</button></form>
      <p class="tk-ghi">Chọn gói rồi tick máy này ở bước chọn máy.</p></div><h2>Lịch sử triển khai của máy</h2><div class="card">{bang(["Lúc", "Hành động", "Phần mềm", "Kết quả", "Chi tiết"], hang, "Chưa có.")}</div>''')


def tab_tac_vu(m):
    ls = list(reversed(UD.BAO_CAO_TAC_VU.doc().get(m["id"], [])))[:100]
    hang = [[gio(x["luc"]), {"profile": "Profile", "trien_khai": "Triển khai", "tu_xa": "Điều khiển"}.get(x["nguon"], x["nguon"]), x["ten"], chip("Thành công" if x["ok"] else "Lỗi", "xanh" if x["ok"] else "do"), x["tb"]] for x in ls]
    return T.khung_may(m, "tac-vu", f'<p class="tk-ghi">Cài/gỡ phần mềm: dùng trang <a href="/uem/trien-khai">Triển khai phần mềm, Triển khai từ WinGet</a> rồi tick máy này; lịch sử cài của máy nằm ở bảng dưới (nguồn "Triển khai").</p><div class="card">{bang(["Lúc", "Nguồn", "Tác vụ", "Kết quả", "Chi tiết"], hang, "Chưa có tác vụ nào chạy trên máy này.")}</div>')


def tab_may_b(m, tab):
    return {"duyet-file": tab_duyet_file, "tu-xa": tab_tu_xa, "nguon": tab_nguon, "trien-khai": tab_trien_khai_may, "tac-vu": tab_tac_vu}[tab](m)


# ----------------------------------------------------------------- dang ky route
def _ips_tu_chuoi(s):
    """'192.168.1.5, 192.168.1.10-20' -> list ip (toi da 256)."""
    import ipaddress
    ra = []
    for p in re.split(r"[\s,;]+", s.strip()):
        if not p:
            continue
        try:
            m = re.fullmatch(r"(\d+\.\d+\.\d+\.)(\d+)-(\d+)", p)
            if m:
                a, b = int(m.group(2)), int(m.group(3))
                if a > b or b > 255:
                    return None
                ra += [m.group(1) + str(i) for i in range(a, b + 1)]
            else:
                ra.append(str(ipaddress.ip_address(p)))
        except ValueError:
            return None
    return ra[:256]


NOVNC_DIR = _DD.DIR_NOVNC


def trang_vnc(m, tok, pin):
    import json as _j
    ten = ten_may(m)
    cau_hinh = _j.dumps({"tok": tok, "pin": pin, "mid": m["id"]})
    html = ("""<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Điều khiển từ xa</title><style>
html,body{margin:0;height:100%;background:#0b0e14;color:#e3e8ef;font-family:system-ui,sans-serif}
body{display:flex;flex-direction:column;height:100dvh}
.bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:8px 12px;background:#111826;border-bottom:1px solid #223049}
.bar b{font-size:15px}.bar .tt{color:#9aa8bd;font-size:13px}.sp{flex:1}
button,.nut{height:38px;padding:0 14px;border-radius:8px;border:1px solid #2f4a63;background:transparent;color:#e3e8ef;cursor:pointer;font:600 13.5px system-ui;display:inline-flex;align-items:center;text-decoration:none}
button:hover,.nut:hover{background:#18253a}button.do{border-color:#a33;color:#ff8a8a}
#man{flex:1;min-height:0;background:#000}
.loi{padding:12px 16px;background:#3a1b1b;color:#ffb4b4;display:none}
</style></head><body>
<div class="bar"><b>""" + _esc(ten) + """</b><span class="tt" id="tt">Đang kết nối...</span><span class="sp"></span>
<button id="cad" type="button">Ctrl+Alt+Del</button><button id="fs" type="button">Toàn màn hình</button><button id="kt" class="do" type="button">Kết thúc</button>
<a class="nut" href="/uem/may/""" + m["id"] + """/tu-xa">Quay lại</a></div>
<div class="loi" id="loi"></div><div id="man"></div>
<script type="module">
import RFB from '/uem/novnc/core/rfb.js';
const C = """ + cau_hinh + """;
const tt = document.getElementById('tt'), loi = document.getElementById('loi');
const dev = new URLSearchParams(location.search).get('ws');   // chi de thu tren may phat trien: noi thang cau noi 127.0.0.1:8895
const ws = (location.protocol === 'https:' ? 'wss://' : 'ws://') + (dev === '127.0.0.1:8895' ? dev : location.host) + '/uem-vnc-ws/' + C.tok;
let rfb, daNoi = false;
try {
  rfb = new RFB(document.getElementById('man'), ws, {credentials: {password: C.pin}, wsProtocols: ['binary']});
  rfb.scaleViewport = true; rfb.background = '#000'; rfb.focusOnClick = true;
  rfb.addEventListener('connect', () => { daNoi = true; tt.textContent = 'Đã kết nối'; });
  rfb.addEventListener('disconnect', e => { tt.textContent = e.detail.clean ? 'Đã ngắt kết nối' : 'Mất kết nối';
    if (!daNoi) { loi.style.display = 'block'; loi.textContent = 'Không kết nối được. Kiểm tra máy đang bật, TightVNC đã cài, và nginx đã có cấu hình /uem-vnc-ws/ (sudo bash /opt/console-pi/tools/cai-vnc.sh).'; } });
  rfb.addEventListener('securityfailure', e => { loi.style.display = 'block'; loi.textContent = 'Xác thực thất bại: ' + (e.detail.reason || ''); });
  rfb.addEventListener('credentialsrequired', () => rfb.sendCredentials({password: C.pin}));
} catch (e) { loi.style.display = 'block'; loi.textContent = 'Lỗi trình duyệt: ' + e; }
document.getElementById('cad').onclick = () => rfb && rfb.sendCtrlAltDel();
document.getElementById('fs').onclick = () => { const d = document.documentElement; if (document.fullscreenElement) document.exitFullscreen(); else if (d.requestFullscreen) d.requestFullscreen(); };
function xong() { try { navigator.sendBeacon('/uem/may/' + C.mid + '/tu-xa/vnc/' + C.tok + '/ket-thuc'); } catch (e) {} }
document.getElementById('kt').onclick = async () => {
  try { if (rfb) rfb.disconnect(); } catch (e) {}
  tt.textContent = 'Đang tắt dịch vụ trên máy...';
  try { await fetch('/uem/may/' + C.mid + '/tu-xa/vnc/' + C.tok + '/ket-thuc', {method: 'POST'}); } catch (e) {}
  location.href = '/uem/may/' + C.mid + '/tu-xa';
};
</script></body></html>""")
    return html


def register_uem(app):
    UBC.khoi_dong_bo_lap()
    UP.khoi_dong_bo_lap()
    UW.khoi_dong_bo_lap()
    UT.khoi_dong_bo_lap()
    DC.dat_kenh_agent(UA)                 # kich ban Agent (tk_dongco) vao may qua agent
    UKB.dang_ky(app)
    UWUT.dang_ky(app)
    UQLT.dang_ky(app)
    UV.khoi_dong_bridge()
    PKI.nap_lai_neu_doi()
    UAT.register_agent(app)
    UDK.register_dieukhien(app)
    USL.register_sualoi(app)
    URD.register_uem_rustdesk(app)
    UVT.register_vnc_trang(app)

    @app.route("/uem")
    def uem_tq():
        return T.trang_tong_quan()

    @app.route("/uem/may")
    def uem_may():
        return T.trang_may()

    @app.route("/uem/may/hang-loat", methods=["POST"])
    def uem_may_hl():
        ids = [i for i in request.form.getlist("may") if DL.tim(DL.MAY.doc(), i)]
        viec = request.form.get("viec", "")
        if not ids:
            return chuyen("/uem/may", "Chưa chọn máy nào.", False)
        tk, the, dd = request.form.get("tk"), request.form.get("the"), request.form.get("dd")
        if viec == "bao_cao":
            n = sum(1 for i in ids if UK.co_the_ket_noi(DL.tim(DL.MAY.doc(), i) or {}) and UBC.chay_nen(i))
            return chuyen("/uem/may", f"Đã xếp lịch lấy báo cáo cho {n} máy (máy chưa gán tài khoản bị bỏ qua). Tải lại trang sau ít giây.", n > 0)
        if viec == "gan_tk":
            if not DL.tim(DL.TAI_KHOAN.doc(), tk or ""):
                return chuyen("/uem/may", "Chọn tài khoản quản trị.", False)
            DL.MAY.sua(lambda ds: [x.update(tai_khoan_id=tk) for x in ds if x["id"] in ids])
            for i in ids:
                UBC.chay_nen(i)
            return chuyen("/uem/may", f"Đã gán tài khoản cho {len(ids)} máy và đang lấy báo cáo.")
        if viec in ("them_the", "bo_the"):
            if not DL.tim(UD.THE.doc(), the or ""):
                return chuyen("/uem/may", "Chọn thẻ.", False)

            def sua_the(ds):
                for x in ds:
                    if x["id"] in ids:
                        t = [k for k in x.get("the", []) if k != the]
                        x["the"] = t + [the] if viec == "them_the" else t
            DL.MAY.sua(sua_the)
            return chuyen("/uem/may", f"Đã {'thêm' if viec == 'them_the' else 'gỡ'} thẻ cho {len(ids)} máy.")
        if viec in ("them_nhom", "bo_nhom", "nhom_moi"):
            ten_moi = (request.form.get("nhom_moi") or "").strip()[:60]
            gid = request.form.get("nhom") or ""
            if viec == "nhom_moi":
                if not ten_moi:
                    return chuyen("/uem/may", "Nhập tên nhóm mới.", False)
                if any(g["ten"].lower() == ten_moi.lower() for g in DL.NHOM_MAY.doc()):
                    return chuyen("/uem/may", f"Đã có nhóm tên \"{ten_moi}\". Chọn nhóm đó rồi dùng Thêm vào nhóm.", False)
                DL.NHOM_MAY.sua(lambda ds: ds.append({"id": DL.moi_id(), "ten": ten_moi, "may": list(ids)}))
                return chuyen("/uem/may", f"Đã tạo nhóm \"{ten_moi}\" gồm {len(ids)} máy.")
            if not DL.tim(DL.NHOM_MAY.doc(), gid):
                return chuyen("/uem/may", "Chọn nhóm máy.", False)

            def sua_nhom(ds):
                g = DL.tim(ds, gid)
                cu = [i for i in g.get("may", []) if i not in ids]
                g["may"] = cu + list(ids) if viec == "them_nhom" else cu
            DL.NHOM_MAY.sua(sua_nhom)
            return chuyen("/uem/may", f"Đã {'thêm' if viec == 'them_nhom' else 'gỡ'} {len(ids)} máy {'vào' if viec == 'them_nhom' else 'khỏi'} nhóm.")
        if viec == "dia_diem":
            if dd and not DL.tim(UD.DIA_DIEM.doc(), dd):
                return chuyen("/uem/may", "Địa điểm không hợp lệ.", False)
            DL.MAY.sua(lambda ds: [x.update(dia_diem=dd or None) for x in ds if x["id"] in ids])
            return chuyen("/uem/may", f"Đã đặt địa điểm cho {len(ids)} máy.")
        if viec in ("bat", "tat"):
            DL.MAY.sua(lambda ds: [x.update(giam_sat=(viec == "bat")) for x in ds if x["id"] in ids])
            return chuyen("/uem/may", f"Đã {'bật' if viec == 'bat' else 'vô hiệu'} giám sát {len(ids)} máy.")
        if viec == "xoa":
            co_ag = {x["id"] for x in DL.MAY.doc() if x["id"] in ids and UA.co_agent(x)}
            DL.MAY.sua(lambda ds: [x.update(an=True) for x in ds if x["id"] in co_ag])
            ids = [i for i in ids if i not in co_ag] if not isinstance(ids, set) else ids - co_ag
            DL.MAY.sua(lambda ds: ds.__setitem__(slice(None), [x for x in ds if x["id"] not in ids]))
            DL.NHOM_MAY.sua(lambda gs: [g.update(may=[i for i in g.get("may", []) if i not in ids]) for g in gs])
            return chuyen("/uem/may", f"Đã xóa {len(ids)} máy khỏi danh sách.")
        return chuyen("/uem/may", "Hành động không hợp lệ.", False)

    @app.route("/uem/may/<mid>")
    @app.route("/uem/may/<mid>/")
    @app.route("/uem/may/<mid>/<tab>")
    def uem_may_ct(mid, tab=""):
        m = may_theo_id(mid)
        tab = tab or "tq"
        if tab == "trien-khai":                          # tab rieng tung may bi bo (5.3): cai/go phan mem lam o trang Trien khai WinGet chung
            return redirect("/uem/trien-khai")
        if tab not in {k for k, _ in T.TAB_MAY}:
            abort(404)
        if tab == "agent":
            return UAT.tab_agent(m)
        if tab in ("duyet-file", "tu-xa", "nguon", "trien-khai", "tac-vu"):
            return tab_may_b(m, tab)
        if tab in ("cli", "dich-vu", "tien-trinh", "sua-loi"):
            return {"cli": UDK.tab_cli, "dich-vu": UDK.tab_dich_vu, "tien-trinh": UDK.tab_tien_trinh, "sua-loi": USL.tab_sua_loi}[tab](m)
        return T.tab_may(m, tab)

    @app.route("/uem/may/<mid>/bao-cao-ngay", methods=["POST"])
    def uem_bao_cao_ngay(mid):
        m = may_theo_id(mid)
        if not UK.co_the_ket_noi(m):
            return chuyen(f"/uem/may/{mid}/quan-ly", "Gán tài khoản quản trị hoặc cài agent cho máy trước.", False)
        UBC.chay_nen(mid)
        return chuyen(request.referrer or f"/uem/may/{mid}", "Đang lấy báo cáo, mất khoảng 25 giây. Tải lại trang sau đó.")

    @app.route("/uem/may/<mid>/ghi-chu", methods=["POST"])
    def uem_ghi_chu(mid):
        may_theo_id(mid)
        UD.sua_may(mid, ghi_chu=(request.form.get("ghi_chu") or "")[:20000])
        return chuyen(f"/uem/may/{mid}/ghi-chu", "Đã lưu ghi chú.")

    @app.route("/uem/may/<mid>/metadata", methods=["POST"])
    def uem_metadata(mid):
        may_theo_id(mid)
        gt = {d["id"]: (request.form.get("md_" + d["id"]) or "").strip()[:300] for d in UD.METADATA.doc()}
        UD.sua_may(mid, metadata={k: v for k, v in gt.items() if v})
        return chuyen(f"/uem/may/{mid}/metadata", "Đã lưu.")

    @app.route("/uem/may/<mid>/quan-ly", methods=["POST"])
    def uem_quan_ly(mid):
        m = may_theo_id(mid)
        f = request.form
        if f.get("chi") == "giam_sat":
            UD.sua_may(mid, giam_sat=bool(f.get("giam_sat")))
            return chuyen(request.referrer or f"/uem/may/{mid}", "Đã đổi trạng thái giám sát.")
        ip = (f.get("ip") or "").strip()
        ips = _ips_tu_chuoi(ip)
        if not ips or len(ips) != 1:
            return chuyen(f"/uem/may/{mid}/quan-ly", "Địa chỉ IP không hợp lệ.", False)
        if any(x["ip"] == ips[0] and x["id"] != mid and not x.get("an") for x in DL.MAY.doc()):
            return chuyen(f"/uem/may/{mid}/quan-ly", "Đã có máy khác dùng IP này.", False)
        mac = (f.get("mac") or "").strip()
        mac_c = _MP.chuan_mac(mac) if mac else ""
        if mac and not mac_c:
            return chuyen(f"/uem/may/{mid}/quan-ly", "Địa chỉ MAC không hợp lệ.", False)
        tk = (f.get("tai_khoan_id") or None) if "tai_khoan_id" in f else m.get("tai_khoan_id")
        if tk and not DL.tim(DL.TAI_KHOAN.doc(), tk):
            tk = None
        the = [t for t in f.getlist("the") if DL.tim(UD.THE.doc(), t)]
        dd = f.get("dia_diem") or None
        if dd and not DL.tim(UD.DIA_DIEM.doc(), dd):
            dd = None
        UD.sua_may(mid, bi_danh=(f.get("bi_danh") or "").strip()[:60], ip=ips[0], mac=mac_c or "", loai=(f.get("loai") or "").strip()[:40], tai_khoan_id=tk, the=the, dia_diem=dd, giam_sat=bool(f.get("giam_sat")))
        if tk and tk != m.get("tai_khoan_id"):
            UBC.chay_nen(mid)
        return chuyen(f"/uem/may/{mid}/quan-ly", "Đã lưu.")

    @app.route("/uem/may/<mid>/xoa", methods=["POST"])
    def uem_may_xoa(mid):
        m = may_theo_id(mid)
        if UA.co_agent(m):
            # May da cai agent: chi AN khoi danh sach quan ly (giu chung chi). Khi agent bao nhip lai (may duoc bat len) se tu hien lai.
            UD.sua_may(mid, an=True)
            return chuyen("/uem/may", "Đã xóa máy khỏi quản lý. Khi máy được bật và agent kết nối lại, máy sẽ tự xuất hiện lại.")
        DL.MAY.sua(lambda ds: ds.__setitem__(slice(None), [x for x in ds if x["id"] != mid]))
        return chuyen("/uem/may", "Đã xóa máy khỏi danh sách.")

    @app.route("/uem/may/<mid>/phan-mem.csv")
    def uem_pm_csv(mid):
        m = may_theo_id(mid)
        return _csv("phan-mem-" + re.sub(r"[^A-Za-z0-9_.-]", "_", ten_may(m)) + ".csv", ["Tên", "Phiên bản", "Nhà sản xuất", "Ngày cài"],
                    [[a["name"], a.get("version", ""), a.get("publisher", ""), a.get("install_date", "")] for a in bc(m).get("applications", [])])

    @app.route("/uem/may/<mid>/may-in/xoa", methods=["POST"])
    def uem_xoa_may_in(mid):
        m = may_theo_id(mid)
        ten = (request.form.get("ten") or "").strip()
        if not any(p["name"] == ten for p in bc(m).get("printers", [])):
            return chuyen(f"/uem/may/{mid}/may-in", "Không thấy máy in này trong báo cáo.", False)
        try:
            c, mk = _ket_noi_may(m)
            out, err = DC._chay_ps(c, f"$ErrorActionPreference='Stop'; Remove-Printer -Name {DC._q(ten)}; 'OK'")
            ok = "OK" in out and not err
            tb = "Đã xóa máy in." if ok else DC._loi_dep(err or out, mk)
        except Exception as e:
            ok, tb = False, DC._loi_dep(e)
        UD.ghi_tac_vu(mid, "tu_xa", f"Xóa máy in {ten}", ok, tb)
        if ok:
            UBC.chay_nen(mid)
        return chuyen(f"/uem/may/{mid}/may-in", tb, ok)

    @app.route("/uem/may/<mid>/lenh", methods=["POST"])
    def uem_lenh(mid):
        m = may_theo_id(mid)
        lenh = (request.form.get("lenh") or "").strip()[:8000]
        if not lenh:
            return chuyen(f"/uem/may/{mid}/tu-xa", "Chưa nhập lệnh.", False)
        try:
            c, mk = _ket_noi_may(m)
            out, err = DC._chay_ps(c, lenh)
            KET_QUA_LENH[mid] = ((out or "") + ("\n[LỖI] " + err if err else ""))[:20000].replace(mk, "***") if mk else (out or "")[:20000]
            ok = not err
        except Exception as e:
            KET_QUA_LENH[mid] = DC._loi_dep(e)
            ok = False
        UD.ghi_tac_vu(mid, "tu_xa", "Chạy lệnh PowerShell: " + lenh.splitlines()[0][:60], ok, KET_QUA_LENH[mid][:300])
        return chuyen(f"/uem/may/{mid}/tu-xa", "Đã chạy lệnh." if ok else "Lệnh báo lỗi, xem kết quả bên dưới.", ok)

    @app.route("/uem/may/<mid>/tu-xa/rdp")
    def uem_rdp(mid):
        m = may_theo_id(mid)
        user, _ = DL.lay_tai_khoan(m.get("tai_khoan_id"))
        noi_dung = f"full address:s:{m['ip']}\r\nprompt for credentials:i:1\r\nauthentication level:i:2\r\n" + (f"username:s:{user}\r\n" if user and re.fullmatch(r"[\w .\\@-]{1,64}", user) else "")
        ten = re.sub(r"[^A-Za-z0-9_.-]", "_", ten_may(m)) or "may"
        return Response(noi_dung, mimetype="application/x-rdp", headers={"Content-Disposition": f'attachment; filename="{ten}.rdp"'})

    @app.route("/uem/may/<mid>/nguon", methods=["POST"])
    def uem_nguon(mid):
        m = may_theo_id(mid)
        viec = request.form.get("viec", "")
        if viec == "bat":
            mac = _MP.chuan_mac(m.get("mac", ""))
            if not mac:
                return chuyen(f"/uem/may/{mid}/nguon", "Máy chưa có địa chỉ MAC hợp lệ (nhập ở tab Quản lý).", False)
            n, _ct = _MP.gui([mac])
            UD.ghi_tac_vu(mid, "tu_xa", "Wake-on-LAN", True, mac)
            return chuyen(f"/uem/may/{mid}/nguon", f"Đã gửi gói đánh thức tới {mac}. Máy mất vài chục giây để khởi động.")
        if viec not in ("khoi_dong_lai", "tat", "ngu_dong", "huy"):
            return chuyen(f"/uem/may/{mid}/nguon", "Hành động không hợp lệ.", False)
        try:
            sau = max(0, min(86400, int(request.form.get("sau", "30"))))
        except ValueError:
            return chuyen(f"/uem/may/{mid}/nguon", "Số giây không hợp lệ.", False)
        tin = (request.form.get("tin") or "").replace('"', "'")[:200]
        lenh = {"khoi_dong_lai": f"shutdown.exe /r /f /t {sau} /c {DC._q(tin)}", "tat": f"shutdown.exe /s /f /t {sau} /c {DC._q(tin)}",
                "ngu_dong": "shutdown.exe /h", "huy": "shutdown.exe /a"}[viec]
        ten = {"khoi_dong_lai": "Khởi động lại", "tat": "Tắt máy", "ngu_dong": "Ngủ đông", "huy": "Hủy lệnh tắt máy"}[viec]
        try:
            c, mk = _ket_noi_may(m)
            out, err = DC._chay_ps(c, f"{lenh} 2>&1 | Out-String; 'RC=' + $LASTEXITCODE")
            ok = "RC=0" in out
            tb = (f"Đã gửi lệnh: {ten.lower()}" + (f" sau {sau} giây." if viec in ("khoi_dong_lai", "tat") else ".")) if ok else _loi_shutdown(out, err, mk)
        except Exception as e:
            ok, tb = False, DC._loi_dep(e)
        UD.ghi_tac_vu(mid, "tu_xa", ten, ok, tb)
        return chuyen(f"/uem/may/{mid}/nguon", tb, ok)

    # ---- duyet file
    @app.route("/uem/may/<mid>/duyet-file/tai")
    def uem_tai_file(mid):
        m = may_theo_id(mid)
        p = request.args.get("p", "")
        if not _duong_hop_le(p):
            abort(400)
        try:
            c, mk = _ket_noi_may(m)
            out, err = DC._chay_ps(c, f"$f = Get-Item -LiteralPath {DC._q(p)} -ErrorAction Stop; if ($f.PSIsContainer) {{ 'DIR' }} else {{ $f.Length }}")
            if out.strip() == "DIR" or not out.strip().isdigit():
                return chuyen(f"/uem/may/{mid}/duyet-file", "Không tải được (đây là thư mục hoặc không đọc được file).", False)
            if int(out.strip()) > 200 * 1024 * 1024:
                return chuyen(f"/uem/may/{mid}/duyet-file", "File lớn hơn 200 MB, không tải qua trang này.", False)
            tmp = tempfile.mkdtemp(prefix="uem-")
            dich = os.path.join(tmp, "f")
            c.fetch(p, dich)
        except Exception as e:
            return chuyen(f"/uem/may/{mid}/duyet-file", DC._loi_dep(e), False)
        UD.ghi_tac_vu(mid, "tu_xa", "Tải file " + p, True, "")
        resp = send_file(dich, as_attachment=True, download_name=p.rsplit("\\", 1)[-1] or "file")
        resp.call_on_close(lambda: (os.path.exists(dich) and os.remove(dich), os.path.isdir(tmp) and os.rmdir(tmp)))
        return resp

    @app.route("/uem/may/<mid>/duyet-file/tai-len", methods=["POST"])
    def uem_tai_len(mid):
        m = may_theo_id(mid)
        if (request.content_length or 0) > 210 * 1024 * 1024:       # V6-6: tu choi TRUOC khi doc/ghi bat ky byte nao (truoc day f.save roi moi kiem 200 MB)
            return chuyen(f"/uem/may/{mid}/duyet-file", "File lớn hơn 200 MB.", False)
        cha = (request.form.get("cha") or "").strip()
        f = request.files.get("tep")
        ten = os.path.basename((f.filename if f else "") or "").replace("\\", "_")
        if not cha or not _duong_hop_le(cha) or not f or not ten or re.search(r"[\x00-\x1f<>\"|?*:/]", ten):
            return chuyen(f"/uem/may/{mid}/duyet-file?p={cha}", "Tên file hoặc thư mục đích không hợp lệ.", False)
        tmp = tempfile.mkdtemp(prefix="uem-")
        nguon = os.path.join(tmp, "f")
        try:
            f.save(nguon)
            if os.path.getsize(nguon) > 200 * 1024 * 1024:
                raise RuntimeError("File lớn hơn 200 MB.")
            c, mk = _ket_noi_may(m)
            dich = cha.rstrip("\\") + "\\" + ten
            c.copy(nguon, dich)
            ok, tb = True, f"Đã tải lên {dich}"
        except Exception as e:
            ok, tb = False, DC._loi_dep(e)
        finally:
            try:
                os.remove(nguon)
                os.rmdir(tmp)
            except OSError:
                pass
        UD.ghi_tac_vu(mid, "tu_xa", "Tải file lên " + cha, ok, tb)
        return chuyen(f"/uem/may/{mid}/duyet-file?p={cha}", tb, ok)

    @app.route("/uem/may/<mid>/duyet-file/tao-thu-muc", methods=["POST"])
    def uem_tao_tm(mid):
        m = may_theo_id(mid)
        cha, ten = (request.form.get("cha") or "").strip(), (request.form.get("ten") or "").strip()
        if not cha or not _duong_hop_le(cha) or not ten or re.search(r"[\x00-\x1f<>\"|?*:/\\]", ten):
            return chuyen(f"/uem/may/{mid}/duyet-file?p={cha}", "Tên thư mục không hợp lệ.", False)
        try:
            c, mk = _ket_noi_may(m)
            out, err = DC._chay_ps(c, f"$ErrorActionPreference='Stop'; New-Item -ItemType Directory -Path {DC._q(cha.rstrip(chr(92)) + chr(92) + ten)} | Out-Null; 'OK'")
            ok = "OK" in out and not err
            tb = "Đã tạo thư mục." if ok else DC._loi_dep(err or out, mk)
        except Exception as e:
            ok, tb = False, DC._loi_dep(e)
        UD.ghi_tac_vu(mid, "tu_xa", f"Tạo thư mục {ten}", ok, tb)
        return chuyen(f"/uem/may/{mid}/duyet-file?p={cha}", tb, ok)

    @app.route("/uem/may/<mid>/duyet-file/xoa", methods=["POST"])
    def uem_xoa_file(mid):
        m = may_theo_id(mid)
        p, cha = (request.form.get("p") or "").strip(), (request.form.get("cha") or "").strip()
        if not _duong_hop_le(p) or len(p.rstrip("\\")) <= 3:
            return chuyen(f"/uem/may/{mid}/duyet-file", "Không được xóa đường dẫn này.", False)
        try:
            c, mk = _ket_noi_may(m)
            out, err = DC._chay_ps(c, f"$ErrorActionPreference='Stop'; Remove-Item -LiteralPath {DC._q(p)} -Recurse -Force; 'OK'")
            ok = "OK" in out and not err
            tb = "Đã xóa." if ok else DC._loi_dep(err or out, mk)
        except Exception as e:
            ok, tb = False, DC._loi_dep(e)
        UD.ghi_tac_vu(mid, "tu_xa", "Xóa " + p, ok, tb)
        return chuyen(f"/uem/may/{mid}/duyet-file?p={cha}", tb, ok)

    # ---- cac muc chinh
    @app.route("/uem/phan-mem")
    def uem_pm():
        return trang_phan_mem()

    @app.route("/uem/bao-mat")
    def uem_bm():
        return trang_bao_mat("")

    @app.route("/uem/bao-mat/lam-moi", methods=["POST"])
    def uem_bm_lam_moi():
        ids = [m["id"] for m in DL.MAY.doc() if m.get("giam_sat", True) and not m.get("an") and UK.co_the_ket_noi(m)]
        n = sum(1 for i in ids if UBC.chay_nen(i))
        return chuyen("/uem/bao-mat", f"Đã xếp lịch lấy lại báo cáo của {n} máy. Tải lại trang sau ít giây (cột Báo cáo lúc cho biết dữ liệu mới nhất).", n > 0)

    @app.route("/uem/bao-mat/cap-nhat")
    def uem_bm_cn():
        return trang_bao_mat("cap-nhat")

    @app.route("/uem/trien-khai")
    def uem_td():
        return trang_trien_khai()

    @app.route("/uem/trien-khai/dot")
    def uem_td_dot():
        return trang_dot()

    @app.route("/uem/trien-khai/dot/<dot>")
    def uem_td_dot_ct(dot):
        return trang_dot_ct(dot)

    @app.route("/uem/trien-khai/dot/<dot>/huy", methods=["POST"])
    def uem_td_dot_huy(dot):
        n = UT.huy_cho(dot)
        return chuyen(f"/uem/trien-khai/dot/{dot}", f"Đã hủy {n} máy đang chờ.", n > 0)

    @app.route("/uem/trien-khai/dot/<dot>/chay-lai", methods=["POST"])
    def uem_td_dot_lai(dot):
        n = UT.chay_lai_loi(dot)
        return chuyen(f"/uem/trien-khai/dot/{dot}", f"Đã đưa {n} máy vào hàng chờ chạy lại." if n else "Không có máy nào cần chạy lại.", n > 0)

    @app.route("/uem/trien-khai/kho")
    def uem_td_kho():
        return trang_kho()

    @app.route("/uem/trien-khai/goi")
    def uem_td_goi():
        return trang_goi()

    @app.route("/uem/trien-khai/lich-su")
    def uem_td_ls():
        return trang_lich_su()

    @app.route("/uem/trien-khai/danh-muc", methods=["POST"])
    def uem_td_dm():
        ok, tb = UW.cap_nhat(force=True)
        return chuyen("/uem/trien-khai", tb, ok)

    @app.route("/uem/trien-khai/chay", methods=["POST"])
    def uem_td_chay():
        f = request.form
        so = lambda k, md: int(f.get(k)) if (f.get(k) or "").isdigit() else md  # noqa: E731
        dot, loi = UT.bat_dau(f.get("hanh_dong", ""), (f.get("goi_id") or "").strip(), (f.get("ten_goi") or "").strip()[:120], may_tu_form(f),
                              thu_lai=so("thu_lai", 2), het_han_ngay=so("het_han_ngay", 7), wol=bool(f.get("wol")))
        if loi:
            return chuyen("/uem/trien-khai", loi, False)
        return redirect_dot(dot)

    @app.route("/uem/trien-khai/tt/<dot>")
    def uem_td_tt(dot):
        d = UT.trang_thai(dot)
        if d is None:
            return jsonify({"loi": "Không còn thông tin đợt này."})
        d["hanh_dong"] = UT.TEN_HANH_DONG.get(d["hanh_dong"], d["hanh_dong"])
        return jsonify(d)

    @app.route("/uem/profiles")
    def uem_pf():
        return trang_profiles()

    @app.route("/uem/profiles/tao", methods=["POST"])
    def uem_pf_tao():
        ten = (request.form.get("ten") or "").strip()[:80]
        if not ten:
            return chuyen("/uem/profiles", "Nhập tên profile.", False)
        pid = DL.moi_id()
        UD.PROFILES.sua(lambda ds: ds.append({"id": pid, "ten": ten, "mo_ta": (request.form.get("mo_ta") or "").strip()[:200], "bat": False, "ap_dung_tat_ca": False, "the": [], "tasks": []}))
        return chuyen(f"/uem/profiles/{pid}", "Đã tạo profile. Thêm tác vụ rồi bật profile.")

    @app.route("/uem/profiles/<pid>")
    def uem_pf_ct(pid):
        return trang_profile(pid)

    def _sua_pf(pid, ham):
        def ghi(ds):
            p = DL.tim(ds, pid)
            if p is None:
                return False
            ham(p)
            return True
        return UD.PROFILES.sua(ghi)

    @app.route("/uem/profiles/<pid>/luu", methods=["POST"])
    def uem_pf_luu(pid):
        f = request.form
        ten = (f.get("ten") or "").strip()[:80]
        if not ten:
            return chuyen(f"/uem/profiles/{pid}", "Nhập tên profile.", False)
        the = [t for t in f.getlist("the") if DL.tim(UD.THE.doc(), t)]
        nhom_may = [g for g in f.getlist("nhom_may") if DL.tim(DL.NHOM_MAY.doc(), g)]
        if not _sua_pf(pid, lambda p: p.update(ten=ten, mo_ta=(f.get("mo_ta") or "").strip()[:200], ap_dung_tat_ca=bool(f.get("ap_dung_tat_ca")), the=the, nhom_may=nhom_may, bat=bool(f.get("bat")))):
            abort(404)
        return chuyen(f"/uem/profiles/{pid}", "Đã lưu profile.")

    @app.route("/uem/profiles/<pid>/bat-tat", methods=["POST"])
    def uem_pf_bat_tat(pid):
        kq = {}
        if not _sua_pf(pid, lambda p: (p.__setitem__("bat", not p.get("bat")), kq.__setitem__("bat", p["bat"]))):
            abort(404)
        return chuyen(f"/uem/profiles/{pid}", "Đã bật profile." if kq.get("bat") else "Đã tắt profile (tạm dừng áp dụng).")

    @app.route("/uem/profiles/<pid>/xoa", methods=["POST"])
    def uem_pf_xoa(pid):
        UD.PROFILES.sua(lambda ds: ds.__setitem__(slice(None), [p for p in ds if p["id"] != pid]))
        UD.TRANG_THAI_PROFILE.sua(lambda d: d.pop(pid, None))
        return chuyen("/uem/profiles", "Đã xóa profile.")

    @app.route("/uem/profiles/<pid>/ap-dung", methods=["POST"])
    def uem_pf_ap(pid):
        p = DL.tim(UD.PROFILES.doc(), pid)
        if not p:
            abort(404)
        if not p.get("tasks"):
            return chuyen(f"/uem/profiles/{pid}", "Profile chưa có tác vụ nào.", False)
        n = UP.ap_dung_ngay(pid)
        return chuyen(f"/uem/profiles/{pid}", f"Đang áp dụng lên {n} máy ở nền. Tải lại trang sau ít phút để xem kết quả." if n else "Không có máy nào thuộc phạm vi (hoặc máy chưa gán tài khoản).", n > 0)

    @app.route("/uem/profiles/<pid>/task/luu", methods=["POST"])
    def uem_pf_task_luu(pid):
        p = DL.tim(UD.PROFILES.doc(), pid)
        if not p:
            abort(404)
        loai, tid = request.form.get("loai_tac_vu", ""), request.form.get("task_id", "")
        ts, loi = UB.kiem_tra(loai, request.form)
        if loi:
            return chuyen(f"/uem/profiles/{pid}?loai={loai}" + (f"&sua={tid}" if tid else "") + "#tac-vu", loi, False)
        bo_qua = bool(request.form.get("bo_qua_loi"))

        cu = []

        def ghi(pp):
            if tid:
                t = DL.tim(pp["tasks"], tid)
                if t:
                    cu.append(json.loads(json.dumps(t)))
                    if loai == "user_them" and not ts.get("mat_khau"):
                        ts["mat_khau"] = t["tham_so"].get("mat_khau", "")
                    t.update(tham_so=ts, bo_qua_loi=bo_qua, ver=DL.moi_id())
                    return
            pp["tasks"].append({"id": DL.moi_id(), "loai": loai, "tham_so": ts, "bat": True, "bo_qua_loi": bo_qua, "ver": DL.moi_id()})
        _sua_pf(pid, ghi)
        if cu and cu[0]["loai"] == "fw_quy_tac" and (loai != "fw_quy_tac" or cu[0]["tham_so"].get("ten") != ts.get("ten")):
            UP.lap_don_dep_task(pid, cu[0])        # doi ten quy tac = quy tac moi: go quy tac ten cu con sot tren may
        return chuyen(f"/uem/profiles/{pid}#tac-vu", "Đã lưu tác vụ.")

    @app.route("/uem/profiles/<pid>/task/<tid>/hanh-dong", methods=["POST"])
    def uem_pf_task_hd(pid, tid):
        viec = request.form.get("viec", "")
        bi_xoa = []

        def ghi(p):
            ds = p["tasks"]
            i = next((k for k, t in enumerate(ds) if t["id"] == tid), None)
            if i is None:
                return
            if viec == "xoa":
                bi_xoa.append(ds.pop(i))
            elif viec == "bat_tat":
                ds[i]["bat"] = not ds[i].get("bat", True)
            elif viec == "len" and i > 0:
                ds[i - 1], ds[i] = ds[i], ds[i - 1]
            elif viec == "xuong" and i < len(ds) - 1:
                ds[i + 1], ds[i] = ds[i], ds[i + 1]
        _sua_pf(pid, ghi)
        n_go = sum(UP.lap_don_dep_task(pid, t) for t in bi_xoa)
        if n_go:
            return chuyen(f"/uem/profiles/{pid}", f"Đã xóa tác vụ. Đang gỡ quy tắc tường lửa của tác vụ này khỏi {n_go} máy (máy tắt sẽ gỡ khi bật lại).")
        return chuyen(f"/uem/profiles/{pid}", "Đã cập nhật tác vụ.")

    @app.route("/uem/bao-cao")
    def uem_bc():
        return trang_bao_cao()

    @app.route("/uem/bao-cao/<ten>.csv")
    def uem_bc_csv(ten):
        return csv_bao_cao(ten)

    @app.route("/uem/quan-tri")
    def uem_qt():
        return trang_quan_tri("may")

    @app.route("/uem/quan-tri/<muc>")
    def uem_qt_muc(muc):
        return trang_quan_tri(muc)

    @app.route("/uem/quan-tri/<muc>/luu", methods=["POST"])
    def uem_qt_luu(muc):
        kho = {"the": UD.THE, "dia-diem": UD.DIA_DIEM, "metadata": UD.METADATA}.get(muc)
        if kho is None:
            abort(404)
        f = request.form
        ten = (f.get("ten") or "").strip()[:60]
        if not ten:
            return chuyen(f"/uem/quan-tri/{muc}", "Nhập tên.", False)
        mau = f.get("mau", "")
        mau = mau if re.fullmatch(r"#[0-9a-fA-F]{6}", mau) else "#6366f1"
        id_ = f.get("id", "")

        def ghi(ds):
            if any(x["ten"].lower() == ten.lower() and x["id"] != id_ for x in ds):
                return False
            x = DL.tim(ds, id_)
            if x is None:
                x = {"id": DL.moi_id()}
                ds.append(x)
            x.update(ten=ten, mo_ta=(f.get("mo_ta") or "").strip()[:200])
            if muc == "the":
                x["mau"] = mau
            return True
        if not kho.sua(ghi):
            return chuyen(f"/uem/quan-tri/{muc}", "Tên này đã có.", False)
        return chuyen(f"/uem/quan-tri/{muc}", "Đã lưu.")

    @app.route("/uem/quan-tri/<muc>/xoa", methods=["POST"])
    def uem_qt_xoa(muc):
        kho = {"the": UD.THE, "dia-diem": UD.DIA_DIEM, "metadata": UD.METADATA}.get(muc)
        if kho is None:
            abort(404)
        id_ = request.form.get("id", "")
        kho.sua(lambda ds: ds.__setitem__(slice(None), [x for x in ds if x["id"] != id_]))

        def don(ds):
            for m in ds:
                if muc == "the":
                    m["the"] = [t for t in m.get("the", []) if t != id_]
                elif muc == "dia-diem" and m.get("dia_diem") == id_:
                    m["dia_diem"] = None
                elif muc == "metadata":
                    (m.get("metadata") or {}).pop(id_, None)
        DL.MAY.sua(don)
        if muc == "the":
            UD.PROFILES.sua(lambda ds: [p.update(the=[t for t in p.get("the", []) if t != id_]) for p in ds])
        return chuyen(f"/uem/quan-tri/{muc}", "Đã xóa.")

    @app.route("/uem/quan-tri/cai-dat", methods=["POST"])
    def uem_qt_cai_dat():
        f = request.form
        try:
            a = max(5, min(1440, int(f.get("tan_suat_bao_cao", "60"))))
            b = max(5, min(1440, int(f.get("tan_suat_profile", "30"))))
        except ValueError:
            return chuyen("/uem/quan-tri/cai-dat", "Chu kỳ phải là số phút.", False)
        UD.luu_cai_dat(tan_suat_bao_cao=a, tan_suat_profile=b, tu_dong_giam_sat=bool(f.get("tu_dong_giam_sat")))
        return chuyen("/uem/quan-tri/cai-dat", "Đã lưu cài đặt.")

    # ---- dieu khien tu xa VNC (noVNC)
    @app.route("/uem/novnc/<path:p>")
    def uem_novnc(p):
        from flask import send_from_directory
        return send_from_directory(NOVNC_DIR, p, max_age=3600)

    @app.route("/uem/may/<mid>/tu-xa/vnc/cai", methods=["POST"])
    def uem_vnc_cai(mid):
        may_theo_id(mid)
        ok, tb = UV.cai(mid)
        return chuyen(f"/uem/may/{mid}/tu-xa", tb, ok)

    @app.route("/uem/may/<mid>/tu-xa/vnc/go", methods=["POST"])
    def uem_vnc_go(mid):
        may_theo_id(mid)
        ok, tb = UV.go(mid)
        return chuyen(f"/uem/may/{mid}/tu-xa", tb, ok)

    @app.route("/uem/may/<mid>/tu-xa/vnc/kiem-tra", methods=["POST"])
    def uem_vnc_kt(mid):
        may_theo_id(mid)
        ok, tb = UV.kiem_tra(mid)
        return chuyen(f"/uem/may/{mid}/tu-xa", tb, ok)

    @app.route("/uem/may/<mid>/tu-xa/vnc/mo", methods=["POST"])
    def uem_vnc_mo(mid):
        may_theo_id(mid)
        if not nginx_vnc_san_sang():
            return chuyen(f"/uem/may/{mid}/tu-xa", "Chưa cấu hình nginx cho điều khiển từ xa (chạy sudo bash /opt/console-pi/tools/cai-vnc.sh).", False)
        tok, tb = UV.mo_phien(mid, bool(request.form.get("bao")), bool(request.form.get("phep")))
        if not tok:
            return chuyen(f"/uem/may/{mid}/tu-xa", tb, False)
        from flask import redirect
        return redirect(f"/uem/may/{mid}/tu-xa/vnc/{tok}")

    @app.route("/uem/may/<mid>/tu-xa/vnc/<tok>")
    def uem_vnc_xem(mid, tok):
        m = may_theo_id(mid)
        p = UV.thong_tin_phien(tok)
        if not p or p["may_id"] != mid:
            return chuyen(f"/uem/may/{mid}/tu-xa", "Phiên điều khiển đã hết hạn hoặc đã kết thúc, hãy mở lại.", False)
        return trang_vnc(m, tok, p["pin"])

    @app.route("/uem/may/<mid>/tu-xa/vnc/<tok>/ket-thuc", methods=["POST"])
    def uem_vnc_ketthuc(mid, tok):
        p = UV.thong_tin_phien(tok)
        if p and p["may_id"] == mid:
            UV.ket_thuc(tok)
        return jsonify({"ok": True})


def redirect_dot(dot):
    from flask import redirect
    return redirect(f"/uem/trien-khai?dot={dot}")
