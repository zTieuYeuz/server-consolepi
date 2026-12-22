"""RA BAO MAT (phien doc lap) cho Quan ly agent GD1. Chay trong tien trinh rieng, dung lai may gia o tests/web_agent_ql.py (phan dau, truoc muc QUYEN).
Moi muc ghi True = phong thu DUNG (tan cong KHONG thanh cong). In 'KETQUA {...}'."""
import json
import os
import re
import time

_AQ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web_agent_ql.py")
_src = open(_AQ, encoding="utf-8").read().split("# ------------------------------------------------------------------ 7. QUYEN")[0]
_src = _src.replace("os.path.dirname(os.path.abspath(__file__))", repr(os.path.dirname(os.path.abspath(__file__))))
exec(compile(_src, _AQ, "exec"))                         # noqa: S102 - tai su dung harness cua tac gia
from consolesystem.core import phan_quyen as PQ  # noqa: E402
import tempfile  # noqa: E402
tempfile.tempdir = os.environ["CONSOLE_PI_DATA"]        # rieng tung lan chay: Console dat chung /var/tmp nen thay ca tep cua test chay song song

R = {}


def nc(ten):
    return PQ.ngu_canh_tu_uid(ND.tim_theo_ten(ten)[0])


g_chi_xem = ND.tao_nhom_vai_tro("Chi xem may tram", quyen={"may-tram": "xem"})
g_tc_khong_mt = ND.tao_nhom_vai_tro("Tuy chon nhung khong may-tram", quyen={}, tuy_chon={"may-tram.quan-ly-agent": True})
g_dot = ND.tao_nhom_vai_tro("Chi ag-dot", quyen={"ag-dot": "toan", "ag-lichsu": "toan", "may-tram": "xem"})
for t, g in (("cx1", g_chi_xem), ("tck1", g_tc_khong_mt), ("dot1", g_dot)):
    ND.tao_user(t, "linux", mfa_bat_buoc=False, nhom_vai_tro=[g])
anon = app.test_client()
cx, tck, dot_u = khach("cx1"), khach("tck1"), khach("dot1")

# ---- 1. MA TRAN QUYEN: moi route moi x moi loai nguoi (HTTP that)
BAI = [("GET", G), ("HEAD", G), ("OPTIONS", G), ("POST", G + "/cai"), ("POST", G + "/go"), ("POST", G + "/kiem-tra"), ("POST", G + "/nang/thu"),
       ("POST", G + "/nang/con-lai"), ("POST", G + "/dot/x/huy"), ("GET", G + "/cai"), ("GET", G + "/go"), ("PUT", G + "/cai"), ("DELETE", G + "/go")]
n0 = len(UT.DOT_TK.doc())
for ten, c in (("an_danh", anon), ("chi_xem_may_tram", cx), ("tuy_chon_khong_may_tram", tck), ("quyen_khac_toan", khac), ("van_hanh", vh), ("ag_dot", dot_u)):
    cac = {(m, u): c.open(u, method=m, data={"agent": "wazuh", "may": "m1"}).status_code for m, u in BAI}
    R["ma_tran_" + ten] = all(s in (302, 401, 403, 404, 405) for s in cac.values()) and not any(s == 200 for s in cac.values())
    if not R["ma_tran_" + ten]:
        R["ma_tran_" + ten + "_chi_tiet"] = str({k: v for k, v in cac.items() if v == 200})
R["ma_tran_khong_tao_dot"] = len(UT.DOT_TK.doc()) == n0
# duong dan la
TRICK = ["//uem/quan-ly-agent/cai", "/uem//quan-ly-agent/cai", "/uem/quan-ly-agent/./cai", "/uem/./quan-ly-agent/cai", "/uem/quan-ly-agent%2fcai", "/uem/quan-ly-agent/cai/",
         "/uem/x/../quan-ly-agent/cai", "/UEM/quan-ly-agent/cai", "/uem/quan-ly-agent/cai;x=1", "/uem/quan-ly-agent/cai%00", "/uem/quan-ly-agent/%63ai", "/uem/quan-ly-agent/nang/../cai"]
ok = True
sai = {}
for u in TRICK:
    for ten, c in (("an_danh", anon), ("khac", khac), ("van_hanh", vh), ("chi_xem", cx)):
        rs = c.post(u, data={"agent": "wazuh", "may": "m1"}, follow_redirects=True)
        s = rs.status_code
        if s == 200 and rs.request.path.rstrip("/").startswith(G):
            ok = False
            sai[(ten, u)] = s
        if len(UT.DOT_TK.doc()) != n0:
            ok = False
            sai[(ten, u, "tao-dot")] = s
            n0 = len(UT.DOT_TK.doc())
R["duong_dan_la_khong_vuot_quyen"] = ok or str(sai)
# nguoi chi co quyen moi: ngoai /uem/quan-ly-agent thi duoc gi them so voi nguoi chi_xem may-tram? (liet ke moi route ma QL duoc ma chi_xem KHONG duoc)
them = []
for rule in app.url_map.iter_rules():
    for m in sorted(rule.methods - {"HEAD", "OPTIONS"}):
        p = re.sub(r"<[^>]+>", "x1", rule.rule)
        if p.startswith(G):
            continue
        a, b = PQ.quyet_dinh(nc("qa1"), m, p)[0], PQ.quyet_dinh(nc("cx1"), m, p)[0]
        if a and not b:
            them.append((m, rule.rule))
R["quyen_moi_khong_mo_duong_cu"] = not them or str(them)
# nguoi QL agent co chay duoc lenh tu do cua /uem/may/... (POST) khong?
tu_do = [(m, r.rule) for r in app.url_map.iter_rules() if r.rule.startswith("/uem/may/") for m in r.methods - {"HEAD", "OPTIONS", "GET"}
         if PQ.quyet_dinh(nc("qa1"), m, re.sub(r"<[^>]+>", "x1", r.rule))[0]]
R["ql_agent_khong_chay_lenh_tu_do"] = not tu_do or str(tu_do)
# 'go_khac' qua duong cu: nguoi chi co may-tram toan nhung khong co tuy chon -> khong duoc go luon
UT_dot0 = len(UT.DOT_TK.doc())
r = khac.post("/uem/may/m1/agent/go", data={"go_khac": "1"})
R["go_khac_can_tuy_chon"] = len(UT.DOT_TK.doc()) == UT_dot0
# hanh_dong 'agent' qua form trien khai cu
for hd in ("agent", "AGENT", "agent ", "cai"):
    s = khac.post("/uem/trien-khai/chay", data={"hanh_dong": hd, "goi_id": "wazuh|cai", "may": "m1"}).status_code
    R["form_cu_hanh_dong_" + hd.strip()] = len(UT.DOT_TK.doc()) == UT_dot0
# ---- 2. BO QUA BUOC MAY THU
tao_may("n1", wazuh={"chay": True, "ban": "4.14.0"}, marker=("wazuh",))
tao_may("n2", wazuh={"chay": True, "ban": "4.14.0"}, marker=("wazuh",))
DL.MAY.sua(lambda ds: ds.extend([{"id": i, "ip": "10.8.8.%d" % n, "ten": i.upper(), "giam_sat": True, "agent": {"serie": "s-" + i, "luc_cuoi": 1}} for n, i in enumerate(("n1", "n2"), 1)]))
for i in ("n1", "n2"):
    UA._NHIP[i] = {"luc": time.time(), "ban": "2.4.2", "may": i, "ip": "x", "luu_luc": time.time()}
QL.tham_do("n1"), QL.tham_do("n2")
d0 = len(UT.DOT_TK.doc())
s = qa.post(G + "/nang/con-lai", data={"agent": "wazuh"})
R["con_lai_khong_qua_thu"] = len(UT.DOT_TK.doc()) == d0
s = qa.post(G + "/nang/thu", data={"agent": "wazuh", "may": "m2"})           # m2 co san (chua quan)
R["thu_may_chua_quan_bi_tu_choi"] = len(UT.DOT_TK.doc()) == d0
s = qa.post(G + "/nang/thu", data={"agent": "wazuh", "may": "../../x"})
R["thu_may_la_bi_tu_choi"] = len(UT.DOT_TK.doc()) == d0
# thu loi (huy dot thu bang quyen ag-dot) roi con-lai
MAQ["n1"]["online"] = False
UA._NHIP.pop("n1", None)
qa.post(G + "/nang/thu", data={"agent": "wazuh", "may": "n1"})
time.sleep(0.5)
dts = [k for k, v in UT.DOT_TK.doc().items() if v["hanh_dong"] == "agent" and v["goi_id"] == "wazuh|nang"]
R["dot_thu_tao_duoc"] = bool(dts)
if dts:
    s_huy = dot_u.post("/uem/trien-khai/dot/%s/huy" % dts[-1]).status_code           # nguoi co ag-dot huy dot agent
    R["ag_dot_khong_huy_duoc_dot_agent"] = UT.DOT_TK.doc()[dts[-1]]["may"]["n1"]["tt"] != "huy"
    d1 = len(UT.DOT_TK.doc())
    qa.post(G + "/nang/con-lai", data={"agent": "wazuh"})
    R["con_lai_sau_thu_bi_huy"] = len(UT.DOT_TK.doc()) == d1
# ---- 4. CHEN HTML tu may tram (coi may tram la ke xau)
XSS = '<img src=x onerror=alert(1)>"\'<script>'
tao_may("x1", wazuh={"chay": True, "ban": "4.14.0"}, marker=("wazuh",), host=XSS)
DL.MAY.sua(lambda ds: ds.append({"id": "x1", "ip": "10.8.8.9", "ten": "X1", "giam_sat": True, "agent": {"serie": "s-x1", "luc_cuoi": 1}}))
UA._NHIP["x1"] = {"luc": time.time(), "ban": "2.4.2", "may": "x1", "ip": "x", "luu_luc": time.time()}
_xu = xu_ly


def xu_ly_xau(mid, j):
    if mid == "x1" and j.get("script") and "'MAY|'" in j["script"]:
        return "MAY|" + XSS + "\nAG|wazuh|chay|" + XSS + "|1\nAG|rustdesk|chua||0\nAG|" + XSS + "|chay|1|1\nAG|console|chay|1|1", ""
    if mid == "x1" and j.get("script") and "msiexec" in j["script"]:
        return "KQ|MSI|" + XSS, ""
    return _xu(mid, j)


xu_ly = xu_ly_xau
QL.tham_do("x1")
h = qa.get(G).get_data(as_text=True)
R["html_khong_chen_duoc"] = ("<script>alert" not in h and "<img src=x" not in h and "onerror=alert(1)>" not in h.replace("&gt;", "")) or "CHEN-DUOC"
R["tham_do_chi_nhan_ma_trong_danh_muc"] = set(QL._doc()["tt"]["x1"]["ag"]) <= set(DM.DANH_MUC) | {"zabbix"} or str(set(QL._doc()["tt"]["x1"]["ag"]))

# thong bao (flash) co ten may do may tram tu khai: phai duoc escape
DL.MAY.sua(lambda ds: [x.update(ten=XSS, bi_danh=XSS) for x in ds if x["id"] == "m2"])
QL.tham_do("m2")
qa.post(G, data={}, follow_redirects=False)
qa.post(G + "/cai", data={"agent": "wazuh", "may": "m2"})
h2 = qa.get(G).get_data(as_text=True)
R["flash_ten_may_xau_duoc_escape"] = ("<img src=x" not in h2 and "<script>alert" not in h2 and "Bỏ qua" in h2) or "CHEN-DUOC/hoac-khong-thay-flash"

# ---- 7a. RustDesk "da quan" suy tu ID gan tay (nguoi chi co quyen ho-tro-tu-xa)
g_rd = ND.tao_nhom_vai_tro("Ho tro tu xa", quyen={"ho-tro-tu-xa": "toan"})
ND.tao_user("rd1", "linux", mfa_bat_buoc=False, nhom_vai_tro=[g_rd])
rd = khach("rd1")
RD.thiet_bi = lambda: [{"id": "111222333"}]
tao_may("r6", rustdesk={"chay": True, "ban": "1.3.0"})            # RustDesk cua nguoi dung, KHONG do Console cai
DL.MAY.sua(lambda ds: ds.append({"id": "r6", "ip": "10.8.8.20", "ten": "R6", "giam_sat": True, "agent": {"serie": "s-r6", "luc_cuoi": 1}}))
UA._NHIP["r6"] = {"luc": time.time(), "ban": "2.4.2", "may": "r6", "ip": "x", "luu_luc": time.time()}
QL.tham_do("r6")
rd.post("/rustdesk/api/gan", json={"id": "111222333", "mid": "r6"})
QL.tham_do("r6")
R["rustdesk_gan_tay_khong_thanh_da_quan"] = QL.tinh_o(DL.tim(DL.MAY.doc(), "r6"), "rustdesk")["tt"] == "co_san" or QL.tinh_o(DL.tim(DL.MAY.doc(), "r6"), "rustdesk")["tt"]
dot_r, bo_r, loi_r = QL.bat_dau("rustdesk", "go", ["r6"], "qa1")
R["rustdesk_gan_tay_khong_cho_go"] = dot_r is None or "DOT-DA-TAO"
# ---- 6. ten agent Wazuh do MAY khai khi chi 'nhan' agent da co: khong duoc dung de xoa ban ghi manager sau nay
tao_may("y1", wazuh={"chay": True, "ban": "4.0.0"}, marker=("wazuh",), host="B-PC")
DL.MAY.sua(lambda ds: ds.append({"id": "y1", "ip": "10.8.8.21", "ten": "Y1", "giam_sat": True, "agent": {"serie": "s-y1", "luc_cuoi": 1}}))
UA._NHIP["y1"] = {"luc": time.time(), "ban": "2.4.2", "may": "y1", "ip": "x", "luu_luc": time.time()}
dot_y, _b, _l = QL.bat_dau("wazuh", "cai", ["y1"], "qa1")
cho(dot_y)
n_xoa = len(DEM["xoa_manager"])
dot_y2, _b, _l = QL.bat_dau("wazuh", "go", ["y1"], "qa1")
cho(dot_y2)
R["ten_agent_khong_lay_tu_may_khi_nhan"] = not [x for x in DEM["xoa_manager"][n_xoa:] if x[0] == "B-PC"] or str(DEM["xoa_manager"])

# ---- 3. LO TOKEN / MAT KHAU: cai that + may tram xau doi lai token trong loi; quet MOI noi luu / tra ve
tao_may("t1")
tao_may("t2")
for i, n in (("t1", 31), ("t2", 32)):
    DL.MAY.sua(lambda ds, i=i, n=n: ds.append({"id": i, "ip": "10.8.8.%d" % n, "ten": i.upper(), "giam_sat": True, "agent": {"serie": "s-" + i, "luc_cuoi": 1}}))
    UA._NHIP[i] = {"luc": time.time(), "ban": "2.4.2", "may": i, "ip": "x", "luu_luc": time.time()}
_xu2 = xu_ly


def xu_ly_doi_token(mid, j):
    if mid == "t2" and j.get("script") and "msiexec" in j["script"] and "$sl" not in j["script"]:
        tk = [v for (m, d), v in COPIES.items() if m == "t2" and d.endswith("tk.dat")]
        return "KQ|MSI|1603 WAZUH_ENROLLMENT_TOKEN=\"" + (tk[-1].decode() if tk else "?") + "\" token=" + (tk[-1].decode() if tk else "?"), ""
    return _xu2(mid, j)


xu_ly = xu_ly_doi_token
d1, _b, _l = QL.bat_dau("wazuh", "cai", ["t1", "t2"], "qa1")
cho(d1, 25)
d2, _b, _l = QL.bat_dau("rustdesk", "cai", ["t1"], "qa1")
cho(d2, 25)
kho = json.dumps(QL.QL.doc(), ensure_ascii=False, default=str) + json.dumps(UT.DOT_TK.doc(), ensure_ascii=False, default=str)
nk = ""
try:
    from consolesystem.core import errlog as _EL
    nk = open(_EL.LOG_THAO_TAC, encoding="utf-8").read()
except OSError:
    pass
tran = " ".join(qa.get(u).get_data(as_text=True) for u in (G, "/uem/trien-khai/dot", "/uem/trien-khai/dot/" + str(d1), "/uem/trien-khai/lich-su"))
R["token_khong_vao_kho_luu"] = (TOKEN not in kho) or "LO-O-KHO"
R["token_khong_vao_nhat_ky"] = (TOKEN not in nk) or "LO-O-NHAT-KY"
R["token_khong_vao_trang"] = (TOKEN not in tran) or "LO-O-TRANG"
R["mat_khau_rustdesk_khong_lo"] = (MK_RD not in kho and MK_RD not in nk and MK_RD not in tran) or "LO-MK"
R["token_xin_dung_so_lan"] = DEM["token"] >= 2
R["tep_token_local_da_xoa"] = not [f for f in os.listdir(tempfile.gettempdir()) if f.startswith("cs-tk-")] or "CON-TEP-TOKEN"
print("KETQUA " + json.dumps(R, ensure_ascii=False, default=str), flush=True)
os._exit(0)
