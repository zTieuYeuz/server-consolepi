"""Chay trong tien trinh rieng (CONSOLE_PI_DATA = bo cuc moi tam): Quan ly agent may tram (giai doan 1). May Windows GIA o muc KENH VIEC (hang doi viec cua agent):
mo phong giao thuc 'KQ|...' cua script PowerShell. Script that CHUA chay tren Windows (xem ~/hop-thu/agent-1/ps1/)."""
import hashlib
import json
import os
import re
import runpy
import sys
import threading
import time

os.environ.setdefault("CONSOLE_PI_LOG", __import__("tempfile").mkdtemp(prefix="cs-test-log-"))
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
sys.path.insert(0, SRC)
os.chdir(SRC)
_goc = threading.Thread.start
threading.Thread.start = lambda self: None if getattr(getattr(self, "_target", None), "__name__", "") in ("tu_dang_ky_nen", "_driver_nen", "vong", "vong_kiem_tra_nen") else _goc(self)
app = runpy.run_path(os.path.join(SRC, "app.py"), run_name="dev")["app"]
from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import wazuh as WZ  # noqa: E402
from consolesystem.features.uem import uem_agent_dm as DM  # noqa: E402
from consolesystem.features.uem import uem_agent_ps as PS  # noqa: E402
from consolesystem.features.uem import uem_agent_ql as QL  # noqa: E402
from consolesystem.integrations import rustdesk_may_chu as RD  # noqa: E402
from ui import tk_dulieu as DL, uem_agent as UA, uem_dulieu as UD, uem_ketnoi as UK, uem_trienkhai as UT  # noqa: E402

G = "/uem/quan-ly-agent"
kq = {}
TOKEN = "TOKEN-BI-MAT-" + "k" * 40
MK_RD = "mkrustdesk9A8b7c6d"
SU_KIEN, SCRIPTS, COPIES = [], [], {}
GOI = b"goi-msi-gia-" * 50
SHA = hashlib.sha256(GOI).hexdigest()
DM.DANH_MUC["wazuh"]["sha256"] = SHA
DM.DANH_MUC["rustdesk"]["sha256"] = SHA
DEM = {"token": 0, "xoa_manager": [], "tai": 0}
ND_KHONG_AN = {}


def _tai(url, dich):
    DEM["tai"] += 1
    with open(dich, "wb") as f:
        f.write(ND_KHONG_AN.get("noi_dung", GOI))


QL._tai = _tai


def _khoa(ip_pi, mk, han="24h"):
    DEM["token"] += 1
    SU_KIEN.append("token")
    return TOKEN, ""


WZ.tao_token_agent = _khoa
import ui.tk_dongco as _DC  # noqa: E402
_DC.ip_pi_toi = lambda ip: "10.9.9.1"
WZ.dang_bat = lambda: True
WZ.trang_thai_agent = lambda ten, mk: None
WZ.bao_dam_bi_mat = lambda: {"WAZUH_MANAGER_API_PASSWORD": "mat-khau-api-bi-mat"}
WZ.xoa_agent_theo_ten = lambda ten, mk, ip="": (DEM["xoa_manager"].append((ten, ip)), (True, "Đã xóa bản ghi agent ở manager."))[1]
RD._may_chu = lambda host=None, relay=None, khoa=None: {"host": "rd.test", "khoa": "K" * 43 + "=", "ghi": "N", "hw": "Y", "rv": "rd.test:21116", "id": "rd.test", "relay": "rd.test"}
RD.mk_chung = lambda: MK_RD
RD.dia_chi = lambda: {"id": "rd.test:21116", "relay": "rd.test:21117", "cong_id": 21116, "cong_relay": 21117}
UK.ket_noi = lambda m, bat_buoc_winrm=False: (UA.Client(m["id"]), "", "agent")
UT.UBC.chay_nen = lambda mid: None

MAQ = {}        # may_id -> trang thai may Windows gia


def tao_may(mid, wazuh=None, rustdesk=None, marker=(), online=True, host=None):
    MAQ[mid] = {"wazuh": wazuh, "rustdesk": rustdesk, "marker": set(marker), "online": online, "host": host or mid.upper(), "sha_ok": True, "sig_ok": True,
                "msi": [0], "cai": 0, "mat_sau_copy": False, "dirs": set()}


def _dich_vu_co(x, ma):
    return x[ma] is not None


def _chan_co_san(x, ma, script, che_do):
    quan = "$quan = $true" in script
    co = _dich_vu_co(x, ma)
    if co and ma not in x["marker"] and not quan:
        return "KQ|CO_SAN|co san"
    if che_do == "cai" and co:
        return "KQ|DA_CO|co san"
    if che_do == "go" and not co and ma not in x["marker"]:
        return "KQ|DA_GO|khong co"
    if che_do == "nang" and not co:
        return "KQ|LOI|chua cai"
    return ""


def xu_ly(mid, j):
    x = MAQ[mid]
    if j["kieu"] == "tep_xuong":
        with open(j["nguon_local"], "rb") as f:
            COPIES[(mid, j["duong"])] = f.read()
        SU_KIEN.append("copy:" + j["duong"].rsplit("\\", 1)[-1])
        if j["duong"].endswith("bo-cai.msi") or j["duong"].endswith("bo-cai.exe"):
            x["mat_sau_copy"] = x["mat_sau_copy"]
        return "OK", ""
    s = j["script"]
    SCRIPTS.append(s)
    if "'MAY|'" in s:
        SU_KIEN.append("probe")
        d = ["MAY|" + x["host"]]
        for ma in ("wazuh", "rustdesk", "zabbix"):
            v = x.get(ma)
            d.append("AG|%s|%s|%s|%d" % (ma, "chua" if v is None else ("chay" if v["chay"] else "dung"), (v or {}).get("ban", ""), int(ma in x["marker"])))
        return "\n".join(d), ""
    if "icacls.exe" in s and re.search(r"\$d = '([^']+)'", s):
        SU_KIEN.append("prep")
        x["dirs"].add(re.search(r"\$d = '([^']+)'", s).group(1))
        return "KQ|OK|" + re.search(r"\$d = '([^']+)'", s).group(1), ""
    if "RUSTDESK_ID" in s and "--password" in s:
        SU_KIEN.append("rd-script")
        ma = "rustdesk"
        che = "nang" if x[ma] else "cai"
        if "Get-FileHash" in s and not x["sha_ok"]:
            return "KQ|SAI_SHA|sai", ""
        if "Get-AuthenticodeSignature" in s and not x["sig_ok"]:
            return "KQ|SAI_CHU_KY|sai", ""
        c = _chan_co_san(x, ma, s, che if che == "nang" else "cai")
        if c.startswith("KQ|CO_SAN") or c.startswith("KQ|DA_CO"):
            return c, ""
        x[ma] = {"chay": True, "ban": DM.DANH_MUC[ma]["ban"]}
        return "RUSTDESK_ID=123456789", ""
    if "Start-Process -FilePath msiexec.exe" in s and "$sl" not in s:
        ma = "wazuh"
        che = "cai" if "WAZUH_ENROLLMENT_TOKEN" in s else "nang"
        c = _chan_co_san(x, ma, s, che)
        if c:
            return c, ""
        if not x["sha_ok"]:
            SU_KIEN.append("sai-sha")
            return "KQ|SAI_SHA|sai", ""
        if not x["sig_ok"]:
            SU_KIEN.append("sai-ky")
            return "KQ|SAI_CHU_KY|sai", ""
        SU_KIEN.append("install")
        x["cai"] += 1
        if x["mat_sau_copy"]:
            x["online"] = False
            x["wazuh"] = {"chay": True, "ban": "5.0.0"}
            x["marker"].add("wazuh")
            x["mat_sau_copy"] = False
            return "", "chua toi ket qua"
        code = x["msi"].pop(0) if len(x["msi"]) > 1 else x["msi"][0]
        if code in (0, 3010, 1641):
            x["wazuh"] = {"chay": not x.get("dv_hong"), "ban": "5.0.0"}
            x["marker"].add("wazuh")
            if x.get("dv_hong"):
                return "KQ|DV_HONG|Đã cài nhưng dịch vụ không tự chạy được.", ""
            return "KQ|%s|%d" % ("OK_KHOI_DONG" if code != 0 else "OK", code), ""
        return "KQ|MSI|%d" % code, ""
    if "Get-FileHash" in s and "msiexec" not in s:
        SU_KIEN.append("verify")
        if not x["sha_ok"]:
            return "KQ|SAI_SHA|sai", ""
        if not x["sig_ok"]:
            return "KQ|SAI_CHU_KY|sai", ""
        return "KQ|OK|", ""
    if "$sl = Join-Path" in s:
        ma = "wazuh" if "WazuhSvc" in s else "rustdesk"
        c = _chan_co_san(x, ma, s, "go")
        if c:
            return c, ""
        SU_KIEN.append("go:" + ma)
        x[ma] = None
        x["marker"].discard(ma)
        return "KQ|OK|0", ""
    if "Set-Content -LiteralPath $dau" in s:
        x["marker"].add("rustdesk")
        return "KQ|OK|", ""
    if "Remove-Item -LiteralPath" in s:
        SU_KIEN.append("don")
        return "KQ|OK|", ""
    return "KQ|LOI|khong hieu script", ""


def may_gia():
    while True:
        for mid, x in list(MAQ.items()):
            if x["online"]:
                UA._NHIP[mid] = {"luc": time.time(), "ban": "2.4.2", "may": mid, "ip": "x", "luu_luc": time.time()}
            else:
                UA._NHIP.pop(mid, None)
                continue
            with UA._CV:
                j = UA._HANG.get(mid)[0] if UA._HANG.get(mid) else None
                if j:
                    UA._HANG[mid].popleft()
            if j:
                try:
                    out, err = xu_ly(mid, j)
                except Exception as e:                       # noqa: BLE001
                    out, err = "", "fake loi " + repr(e)
                if x["online"]:
                    UA.nhan_ket_qua(DL.tim(DL.MAY.doc(), mid), {"id": j["id"], "out": out, "err": err})
        time.sleep(0.01)


threading.Thread(target=may_gia, daemon=True, name="may-gia").start()


def cho(dot, giay=15):
    het = time.time() + giay
    while time.time() < het:
        s = UT.trang_thai(dot)
        if s and s["dang"] == 0 and all(v["tt"] not in ("dang_chay", "cho") for v in s["may"].values()):
            return s
        time.sleep(0.05)
    return UT.trang_thai(dot)


def khach(ten):
    c = app.test_client()
    uid, u = ND.tim_theo_ten(ten)
    with c.session_transaction() as ss:
        ss["user"] = ten
        ss["uid"], ss["ver"], ss["mfa_ok"] = uid, u["ver"], True
    return c


def tt_may(mid):
    return UT.DOT_TK, mid


# ------------------------------------------------------------------ du lieu
for i in ("m1", "m2", "m3", "m4", "m5", "m6", "m7", "m8"):
    pass
tao_may("m1")
tao_may("m2", wazuh={"chay": True, "ban": "4.9.0"})                                          # co san, KHONG do Console cai
tao_may("m3", online=False)
tao_may("m4", wazuh={"chay": True, "ban": "4.14.0"}, marker=("wazuh",))                      # Console quan, ban cu
tao_may("m5", wazuh={"chay": True, "ban": "4.14.1"}, marker=("wazuh",))
tao_may("m6")
tao_may("m7", rustdesk={"chay": True, "ban": "1.4.0"})                                       # cai bang chuc nang cu cua Console
tao_may("m8")
DL.MAY.sua(lambda ds: ds.extend([{"id": i, "ip": "10.9.9.%d" % n, "ten": i.upper(), "giam_sat": True, "agent": {"serie": "s-" + i, "luc_cuoi": 1}} for n, i in enumerate(MAQ, 1)]))
for i in MAQ:
    UA._NHIP[i] = {"luc": time.time(), "ban": "2.4.2", "may": i, "ip": "x", "luu_luc": time.time()} if MAQ[i]["online"] else None
    if UA._NHIP[i] is None:
        del UA._NHIP[i]
cfg = RD.doc_cfg()
cfg["may"]["m7"] = {"id": "987654321", "mk": "mk-cu-m7", "luc": 1, "dong_bo": True}
RD.luu_cfg(cfg)

p = ND.khoi_tao_mac_dinh()
g_co = ND.tao_nhom_vai_tro("QL agent", quyen={"may-tram": "xem"}, tuy_chon={"may-tram.quan-ly-agent": True})
g_khong = ND.tao_nhom_vai_tro("Toan quyen khac", quyen={"may-tram": "toan", "ag-winget": "toan", "ag-kho": "toan", "ag-dot": "toan", "uem-quan-tri": "toan", "wazuh": "toan"})
ND.tao_user("qa1", "linux", mfa_bat_buoc=False, nhom_vai_tro=[g_co])
ND.tao_user("khac1", "linux", mfa_bat_buoc=False, nhom_vai_tro=[g_khong])
ND.tao_user("vh1", "linux", mfa_bat_buoc=False, nhom_vai_tro=[p["vanhanh"]])
ND.tao_user("qt1", "linux", mfa_bat_buoc=False, super_admin=True)
qa, khac, vh, qt = khach("qa1"), khach("khac1"), khach("vh1"), khach("qt1")
kq["danh_muc_hop_le"] = DM.kiem_danh_muc() == [] or DM.kiem_danh_muc()
kq["wazuh_dung_ban_ghim"] = DM.DANH_MUC["wazuh"]["ban"] == WZ.PHIEN_BAN and DM.DANH_MUC["rustdesk"]["ban"] == RD.VER_CLIENT

# ------------------------------------------------------------------ 7. QUYEN: goi thang API
BAI = [("GET", G), ("POST", G + "/cai"), ("POST", G + "/go"), ("POST", G + "/kiem-tra"), ("POST", G + "/nang/thu"), ("POST", G + "/nang/con-lai"), ("POST", G + "/dot/x/huy")]
dot_truoc = len(UT.DOT_TK.doc())
for ten, c in (("khac_toan_quyen_van_khac", khac), ("van_hanh_tao_san", vh)):
    kq["quyen_" + ten] = all(c.open(u, method=m, data={"agent": "wazuh", "may": "m1"}).status_code == 403 for m, u in BAI)
kq["quyen_khong_tao_dot"] = len(UT.DOT_TK.doc()) == dot_truoc
kq["quyen_co_tuy_chon_xem_duoc"] = qa.get(G).status_code == 200
kq["quyen_super_xem_duoc"] = qt.get(G).status_code == 200
kq["quyen_chi_co_tuy_chon_khong_chay_lenh_tu_do"] = all(qa.open(u, method=m, data={"x": "1"}).status_code == 403 for m, u in
                                                          (("POST", "/uem/may/m1/xoa"), ("POST", "/uem/trien-khai/chay"), ("GET", "/uem/may/m1/cli/lon"), ("POST", "/uem/may/m1/agent/go")))
kq["tuy_chon_mac_dinh_tat_nhom_tao_san"] = not any(ND.tuy_chon_hieu_luc(ND.tim_theo_ten(n)[0]).get("may-tram.quan-ly-agent") for n in ("vh1", "khac1"))
kq["hanh_dong_agent_khong_di_qua_form_cu"] = UT.bat_dau("agent", "wazuh|go", "x", ["m1"]) == (None, "Hành động không hợp lệ.") and \
    UT.bat_dau("agent", "wazuh|go", "x", ["m1"], noi_bo=False)[0] is None and UT.bat_dau("agent", "bay|ba", "x", ["m1"], noi_bo=True)[0] is None
r = qt.post("/uem/trien-khai/chay", data={"hanh_dong": "agent", "goi_id": "wazuh|go", "may": "m1"})
kq["form_cu_khong_tao_dot_agent"] = not any(d["goi_id"] == "wazuh|go" for d in UT.DOT_TK.doc().values())
UT.DOT_TK.sua(lambda ds: ds.clear())

# ------------------------------------------------------------------ 2. bo cai: bam sai tu may chu (chua toi may nao)
ND_KHONG_AN["noi_dung"] = b"goi-gia-mao"
SU_KIEN.clear()
dot, bo, loi = QL.bat_dau("wazuh", "cai", ["m1"], "qa1")
s = cho(dot)
kq["bam_sai_o_may_chu_dung_truoc_khi_gui"] = s["may"]["m1"]["tt"] == "loi" and "SHA-256" in s["may"]["m1"]["tb"] and "copy:bo-cai.msi" not in SU_KIEN and DEM["token"] == 0
kq["bam_sai_khong_thu_lai"] = s["may"]["m1"]["tt"] == "loi" and s["may"]["m1"].get("lan") == 1
kq["bam_sai_khong_giu_trong_kho"] = not os.path.exists(QL.duong_bo_cai("wazuh"))
ND_KHONG_AN.clear()
DEM["tai"] = 0

# ------------------------------------------------------------------ 2. may kiem lai bam / chu ky
for che, cot in (("sha_ok", "SHA"), ("sig_ok", "CHUKY")):
    SU_KIEN.clear()
    DEM["token"] = 0
    MAQ["m6"][che] = False
    dot, bo, loi = QL.bat_dau("wazuh", "cai", ["m6"], "qa1")
    s = cho(dot)
    kq["may_sai_%s_dung_xoa_tep" % cot] = (s["may"]["m6"]["tt"] == "loi" and MAQ["m6"]["wazuh"] is None and DEM["token"] == 0 and "install" not in SU_KIEN
                                           and ("SHA" in s["may"]["m6"]["tb"] or "Chữ ký" in s["may"]["m6"]["tb"]) and "don" in SU_KIEN)
    MAQ["m6"][che] = True
    QL._doc()
UT.DOT_TK.sua(lambda ds: ds.clear())

# ------------------------------------------------------------------ cai Wazuh thanh cong + token + may tat
SU_KIEN.clear()
DEM["token"] = 0
sc0 = len(SCRIPTS)
r = qa.post(G + "/cai", data={"agent": "wazuh", "may": ["m1", "m3"]})
dot = next(iter(UT.DOT_TK.doc()))
s = cho(dot)
kq["cai_wazuh_may_bat_xong"] = s["may"]["m1"]["tt"] == "da_lam" and MAQ["m1"]["wazuh"] == {"chay": True, "ban": "5.0.0"} and "wazuh" in MAQ["m1"]["marker"]
kq["cai_may_tat_cho_bat_chua_xin_token"] = s["may"]["m3"]["tt"] == "cho_online" and DEM["token"] == 1 and not [1 for (m, _d) in COPIES if m == "m3"]
ev = [e for e in SU_KIEN]
kq["thu_tu_kiem_roi_moi_xin_token"] = ev.index("verify") < ev.index("token") < ev.index("copy:tk.dat") < ev.index("install") and ev[-1] == "don"
kq["goi_cai_la_goi_da_kiem"] = COPIES[("m1", [d for (m, d) in COPIES if m == "m1" and d.endswith("bo-cai.msi")][0])] == GOI
kq["token_di_bang_tep_khong_trong_script"] = all(TOKEN not in x for x in SCRIPTS[sc0:]) and any(v == TOKEN.encode() for v in COPIES.values())
kq["script_khong_bat_nhat_ky_msi"] = all("/l*v" not in x and "/l*" not in x for x in SCRIPTS)
kq["may_tat_bat_len_tu_cai"] = (lambda: (MAQ["m3"].__setitem__("online", True), UA._NHIP.__setitem__("m3", {"luc": time.time(), "ban": "2.4.2", "may": "m3", "ip": "x", "luu_luc": time.time()}),
                                         UT._quet(), cho(dot))[-1]["may"]["m3"]["tt"] == "da_lam" and DEM["token"] == 2)()
kq["da_quan_ghi_nhan"] = "wazuh" in QL._doc()["quan"].get("m1", {})
kq["bo_cai_tai_mot_lan"] = DEM["tai"] == 1 or DEM["tai"]

# ------------------------------------------------------------------ 8. may co san: tu choi o may chu + kiem lai tren may
QL.tham_do("m2")
kq["co_san_hien_dung"] = QL.tinh_o(DL.tim(DL.MAY.doc(), "m2"), "wazuh")["nhan"].startswith("Có sẵn, chưa quản") and "bản sau" in QL.tinh_o(DL.tim(DL.MAY.doc(), "m2"), "wazuh")["ghi"]
sj = len(SCRIPTS)
for viec in ("cai", "go"):
    dot, bo, loi = QL.bat_dau("wazuh", viec, ["m2"], "qa1")
    kq["co_san_tu_choi_%s_o_may_chu" % viec] = dot is None and bo and "chưa quản" in bo[0]["ly_do"]
kq["co_san_khong_co_job_nao"] = len(SCRIPTS) == sj
kq["co_san_khong_nang_cap"] = QL.bat_dau_thu("wazuh", "m2", "qa1")[0] is None and "m2" not in QL.may_can_nang("wazuh")
QL.QL.sua(lambda d: d["tt"].pop("m2", None))                                              # cache cu / chua tham do: may chu chua biet -> phai bi chan tren MAY
dot, bo, loi = QL.bat_dau("wazuh", "cai", ["m2"], "qa1")
s = cho(dot)
kq["co_san_kiem_lai_tren_may"] = s["may"]["m2"]["tt"] == "loi" and "không do Console cài" in s["may"]["m2"]["tb"] and MAQ["m2"]["wazuh"]["ban"] == "4.9.0" and MAQ["m2"]["cai"] == 0
kq["co_san_khong_thu_lai"] = s["may"]["m2"]["lan"] == 1
QL.QL.sua(lambda d: d["tt"].pop("m2", None))
dot, bo, loi = QL.bat_dau("wazuh", "go", ["m2"], "qa1")
s = cho(dot)
kq["co_san_khong_go_dc"] = s["may"]["m2"]["tt"] == "loi" and MAQ["m2"]["wazuh"] is not None
kq["script_cai_chan_co_san_tren_may"] = "-not $mk -and -not $quan" in PS.ps_cai_msi("wazuh", "0123456789abcdef", "cai", False)

# ------------------------------------------------------------------ RustDesk: cai moi + may cai bang chuc nang cu = dang quan
SU_KIEN.clear()
sc0 = len(SCRIPTS)
dot, bo, loi = QL.bat_dau("rustdesk", "cai", ["m6"], "qa1")
s = cho(dot)
kq["cai_rustdesk_xong"] = s["may"]["m6"]["tt"] == "da_lam" and MAQ["m6"]["rustdesk"] is not None and "rustdesk" in MAQ["m6"]["marker"] and RD.doc_cfg()["may"]["m6"]["id"] == "123456789"
kq["rustdesk_khong_tai_tu_internet"] = all("Invoke-WebRequest" not in x for x in SCRIPTS[sc0:]) and any("Get-FileHash" in x for x in SCRIPTS[sc0:])
QL.tham_do("m7")
kq["rustdesk_cu_tinh_la_dang_quan"] = QL.tinh_o(DL.tim(DL.MAY.doc(), "m7"), "rustdesk")["nhan"].startswith("Có bản mới") or QL.tinh_o(DL.tim(DL.MAY.doc(), "m7"), "rustdesk")["nhan"].startswith("Đang chạy")

# may chu chua san sang: bao ngay, khong tao dot
nd0 = len(UT.DOT_TK.doc())
WZ.dang_bat = lambda: False
kq["wazuh_chua_bat_bao_ngay"] = "chưa bật" in QL.bat_dau("wazuh", "cai", ["m1"], "qa1")[2] and "chưa bật" not in QL.loi_khong_cai_duoc("wazuh", "go")
WZ.dang_bat = lambda: True


def _rd_hong(*a, **k):
    raise RuntimeError("Máy chủ RustDesk chưa sẵn sàng")


_rd_tot, RD._may_chu = RD._may_chu, _rd_hong
kq["rustdesk_chua_co_may_chu_bao_ngay"] = "chưa sẵn sàng" in QL.bat_dau("rustdesk", "cai", ["m6"], "qa1")[2] and "chưa sẵn sàng" in QL.bat_dau_thu("rustdesk", "m7", "qa1")[1] and len(UT.DOT_TK.doc()) == nd0
RD._may_chu = _rd_tot

# ------------------------------------------------------------------ 6. cap nhat 2 buoc (m4, m5 la Console quan, ban cu)
QL.tham_do("m4")
QL.tham_do("m5")
kq["tim_thay_ban_moi"] = sorted(QL.may_can_nang("wazuh")) == ["m4", "m5"] and QL.tinh_trang_cd("wazuh")["buoc"] == "chua_thu"
nd = len(UT.DOT_TK.doc())
r = qa.post(G + "/nang/con-lai", data={"agent": "wazuh", "may": ["m4", "m5"]})
kq["bo_qua_buoc_thu_bi_chan_o_may_chu"] = len(UT.DOT_TK.doc()) == nd and QL.nang_con_lai("wazuh", "qa1")[0] is None
kq["gia_mao_truc_tiep_chuyen_tt_khong_lay_duoc"] = QL.nang_con_lai("wazuh", "qt1")[0] is None
html = qa.get(G).get_data(as_text=True)
kq["trang_co_chu_co_ban_moi_va_nut_khoa"] = "Có bản mới" in html and "Wazuh 5.0.0, 2" in html and re.search(r"Cập nhật các máy còn lại</span> \(1\)", html) is not None
kq["nut_con_lai_khoa_khi_chua_thu"] = re.search(r"<button[^>]*disabled[^>]*>\s*<span>Cập nhật các máy còn lại", html) is not None
MAQ["m4"]["msi"] = [1603]
dot_t, loi = QL.bat_dau_thu("wazuh", "m4", "qa1")
s = cho(dot_t)
r = QL.tinh_trang_cd("wazuh")
kq["may_thu_loi_khoa_nut"] = s["may"]["m4"]["tt"] == "loi" and r["buoc"] == "thu_loi" and "1603" in r["ly_do"] and QL.nang_con_lai("wazuh", "qa1")[0] is None
html = qa.get(G).get_data(as_text=True)
kq["trang_hien_ly_do_may_thu_loi"] = "1603" in html and re.search(r"<button[^>]*disabled[^>]*>\s*<span>Cập nhật các máy còn lại", html) is not None
kq["may_thu_loi_may_khac_khong_bi_dung"] = MAQ["m5"]["wazuh"]["ban"] == "4.14.1" and QL.bat_dau_thu("wazuh", "zzz", "qa1")[0] is None
UT._quet()
MAQ["m4"]["msi"] = [3010]
UT.DOT_TK.sua(lambda ds: [x.__setitem__("tt", "huy") for x in ds[dot_t]["may"].values()])
dot_t2, loi = QL.bat_dau_thu("wazuh", "m4", "qa1")
s = cho(dot_t2)
kq["may_thu_dat_bao_can_khoi_dong_lai"] = s["may"]["m4"]["tt"] == "da_lam" and "khởi động lại" in s["may"]["m4"]["tb"] and "tự khởi động" not in s["may"]["m4"]["tb"].replace("không tự khởi động", "")
kq["may_thu_dat_mo_khoa"] = QL.tinh_trang_cd("wazuh")["buoc"] == "thu_dat" and QL.tinh_trang_cd("wazuh")["con_lai"] == ["m5"]
html = qa.get(G).get_data(as_text=True)
kq["nut_con_lai_sang_khi_thu_dat"] = re.search(r'name="agent" value="wazuh"><button class="tk-nut chinh" type="submit" data-hoi', html) is not None and "Máy thử ĐẠT" in html
n_cai_truoc = MAQ["m5"]["cai"]
r = qa.post(G + "/nang/con-lai", data={"agent": "wazuh", "may": ["m1", "m2"]})            # form nhet them may khac: bi bo qua
dot_c = [k for k, d in UT.DOT_TK.doc().items() if d["ten_goi"] == "Cập nhật Wazuh lên 5.0.0"][0]
s = cho(dot_c)
kq["con_lai_chi_may_chua_thu"] = list(s["may"]) == ["m5"] and s["may"]["m5"]["tt"] == "da_lam" and MAQ["m5"]["wazuh"]["ban"] == "5.0.0" and MAQ["m2"]["wazuh"]["ban"] == "4.9.0"
kq["bam_lan_hai_bi_tu_choi"] = QL.nang_con_lai("wazuh", "qa1")[0] is None
# may loi trong dot con lai: dang chay thi khoa, chay xong ma may van ban cu thi cap nhat lai duoc (khong khoa vinh vien)
MAQ["m5"]["wazuh"] = {"chay": True, "ban": "4.14.1"}
QL.tham_do("m5")
UT.DOT_TK.sua(lambda ds: ds[dot_c]["may"]["m5"].update(tt="thu_lai", tiep=time.time() + 999))
kq["dot_con_lai_dang_chay_thi_khoa"] = QL.tinh_trang_cd("wazuh")["buoc"] == "da_chay_con_lai" and QL.nang_con_lai("wazuh", "qa1")[0] is None
UT.DOT_TK.sua(lambda ds: ds[dot_c]["may"]["m5"].__setitem__("tt", "loi"))
dot_l, _loi = QL.nang_con_lai("wazuh", "qa1")
s = cho(dot_l) if dot_l else {"may": {}}
kq["may_loi_cap_nhat_lai_duoc"] = list(s["may"]) == ["m5"] and s["may"]["m5"]["tt"] == "da_lam" and MAQ["m5"]["wazuh"]["ban"] == "5.0.0"
kq["chay_lai_o_ag_dot_khong_di_vong"] = UT.chay_lai_loi(dot_c) == 0

# ------------------------------------------------------------------ cai xong nhung dich vu khong chay: van la agent Console quan, go duoc
tao_may("mdv")
MAQ["mdv"]["dv_hong"] = True
DL.MAY.sua(lambda ds: ds.append({"id": "mdv", "ip": "10.9.9.120", "ten": "MDV", "giam_sat": True, "agent": {"serie": "s-mdv", "luc_cuoi": 1}}))
UA._NHIP["mdv"] = {"luc": time.time(), "ban": "2.4.2", "may": "mdv", "ip": "x", "luu_luc": time.time()}
dot_h, _bo, _loi = QL.bat_dau("wazuh", "cai", ["mdv"], "qa1")
het_h = time.time() + 15
while time.time() < het_h and not UT.DOT_TK.doc()[dot_h]["may"]["mdv"].get("lan"):
    time.sleep(0.05)
x10 = UT.DOT_TK.doc()[dot_h]["may"]["mdv"]
kq["dich_vu_hong_bao_loi_va_nho_ten_agent"] = x10["tt"] in ("loi", "thu_lai") and "dịch vụ" in x10["tb"] and QL._doc()["quan"]["mdv"]["wazuh"]["ten_agent"] == "MDV"
UT.DOT_TK.sua(lambda ds: ds[dot_h]["may"]["mdv"].update(tiep=0) if ds[dot_h]["may"]["mdv"]["tt"] == "thu_lai" else None)
UT._quet()
het_h = time.time() + 15
while time.time() < het_h and UT.DOT_TK.doc()[dot_h]["may"]["mdv"].get("lan", 0) < 2:
    time.sleep(0.05)
x10 = UT.DOT_TK.doc()[dot_h]["may"]["mdv"]
kq["dich_vu_hong_lan_sau_khong_bao_dat"] = x10["tt"] != "da_dat" and "đang dừng" in x10["tb"] and MAQ["mdv"]["cai"] == 1
UT.huy_cho(dot_h, ca_agent=True)

# ------------------------------------------------------------------ agent da mat nhung con dau 'da quan' (go do dang): Go lan nua phai don dau
tao_may("msot", marker=("rustdesk",))
DL.MAY.sua(lambda ds: ds.append({"id": "msot", "ip": "10.9.9.121", "ten": "MSOT", "giam_sat": True, "agent": {"serie": "s-msot", "luc_cuoi": 1}}))
UA._NHIP["msot"] = {"luc": time.time(), "ban": "2.4.2", "may": "msot", "ip": "x", "luu_luc": time.time()}
QL.tham_do("msot")
kq["khong_co_va_khong_quan_thi_bo_qua_go"] = QL.bat_dau("wazuh", "go", ["msot"], "qa1")[0] is None
s = cho(QL.bat_dau("rustdesk", "go", ["msot"], "qa1")[0])
kq["go_do_dang_don_dau_da_quan"] = s["may"]["msot"]["tt"] == "da_lam" and not MAQ["msot"]["marker"]

# ------------------------------------------------------------------ manager con ban ghi trung ten: cua Console thi don, cua nguoi khac thi dung va bao
tao_may("mtrung")
DL.MAY.sua(lambda ds: ds.append({"id": "mtrung", "ip": "10.9.9.122", "ten": "MTRUNG", "giam_sat": True, "agent": {"serie": "s-mtrung", "luc_cuoi": 1}}))
UA._NHIP["mtrung"] = {"luc": time.time(), "ban": "2.4.2", "may": "mtrung", "ip": "x", "luu_luc": time.time()}
WZ.trang_thai_agent = lambda ten, mk: "disconnected"
_nt, _nx = DEM["token"], len(DEM["xoa_manager"])
s = cho(QL.bat_dau("wazuh", "cai", ["mtrung"], "qa1")[0])
kq["trung_ten_la_thi_dung_khong_xoa"] = s["may"]["mtrung"]["tt"] in ("loi", "thu_lai") and "MTRUNG" in s["may"]["mtrung"]["tb"] and DEM["token"] == _nt and len(DEM["xoa_manager"]) == _nx and not MAQ["mtrung"]["wazuh"]
QL._sua(lambda d: d["cho"].setdefault("mtrung", {}).__setitem__("wazuh", "MTRUNG"))
s = cho(QL.bat_dau("wazuh", "cai", ["mtrung"], "qa1")[0])
kq["trung_ten_cua_console_thi_don_roi_cai"] = s["may"]["mtrung"]["tt"] == "da_lam" and DEM["xoa_manager"][_nx:] == [("MTRUNG", "10.9.9.122")] and DEM["token"] == _nt + 1
WZ.trang_thai_agent = lambda ten, mk: None

# ------------------------------------------------------------------ 10. 1618 thu lai; mat lien lac giua chung
tao_may("m9")
MAQ["m9"]["msi"] = [1618, 0]
DL.MAY.sua(lambda ds: ds.append({"id": "m9", "ip": "10.9.9.99", "ten": "M9", "giam_sat": True, "agent": {"serie": "s-m9", "luc_cuoi": 1}}))
UA._NHIP["m9"] = {"luc": time.time(), "ban": "2.4.2", "may": "m9", "ip": "x", "luu_luc": time.time()}
dot, bo, loi = QL.bat_dau("wazuh", "cai", ["m9"], "qa1")
s = cho(dot)
kq["msi_1618_cho_thu_lai"] = s["may"]["m9"]["tt"] == "thu_lai" and "1618" in s["may"]["m9"]["tb"]
UT.DOT_TK.sua(lambda ds: ds[dot]["may"]["m9"].__setitem__("tiep", 0))
UT._quet()
s = cho(dot)
kq["msi_1618_thu_lai_xong"] = s["may"]["m9"]["tt"] == "da_lam" and MAQ["m9"]["cai"] == 2

tao_may("m10")
MAQ["m10"]["mat_sau_copy"] = True
DL.MAY.sua(lambda ds: ds.append({"id": "m10", "ip": "10.9.9.100", "ten": "M10", "giam_sat": True, "agent": {"serie": "s-m10", "luc_cuoi": 1}}))
UA._NHIP["m10"] = {"luc": time.time(), "ban": "2.4.2", "may": "m10", "ip": "x", "luu_luc": time.time()}
dot, bo, loi = QL.bat_dau("wazuh", "cai", ["m10"], "qa1")
s = cho(dot, 25)
kq["mat_lien_lac_giua_chung_cho_may_bat"] = s["may"]["m10"]["tt"] == "cho_online" and MAQ["m10"]["cai"] == 1
MAQ["m10"]["online"] = True
time.sleep(0.3)
UT._quet()
s = cho(dot)
kq["bat_lai_hoi_tinh_trang_that_khong_cai_chong"] = s["may"]["m10"]["tt"] == "da_dat" and MAQ["m10"]["cai"] == 1
kq["mat_mang_van_nho_ten_ghi_danh"] = QL._doc()["quan"]["m10"]["wazuh"]["ten_agent"] == "M10" and "wazuh" not in QL._doc()["cho"]["m10"]

# ------------------------------------------------------------------ 9. go: xoa ban ghi manager, don RustDesk
DEM["xoa_manager"].clear()
dot, bo, loi = QL.bat_dau("wazuh", "go", ["m1"], "qa1")
s = cho(dot)
kq["go_wazuh_xoa_ban_ghi_manager"] = s["may"]["m1"]["tt"] == "da_lam" and MAQ["m1"]["wazuh"] is None and DEM["xoa_manager"] == [("M1", "10.9.9.1")] and "wazuh" not in QL._doc()["quan"].get("m1", {})
kq["go_khong_dung_lich_su_canh_bao"] = not hasattr(WZ, "xoa_lich_su_canh_bao")
dot, bo, loi = QL.bat_dau("rustdesk", "go", ["m6"], "qa1")
s = cho(dot)
kq["go_rustdesk_thu_khoa_may"] = s["may"]["m6"]["tt"] == "da_lam" and MAQ["m6"]["rustdesk"] is None and "m6" not in RD.doc_cfg()["may"]

# ------------------------------------------------------------------ 11. Pi
QL.tren_pi = lambda: True
dot, bo, loi = QL.bat_dau("wazuh", "cai", ["m1"], "qa1")
kq["pi_khong_cai_wazuh_noi_ly_do"] = dot is None and "Raspberry Pi" in loi
html = qa.get(G).get_data(as_text=True)
kq["pi_trang_hien_ly_do"] = "Raspberry Pi" in html
dot, bo, loi = QL.bat_dau("rustdesk", "cai", ["m1"], "qa1")
kq["pi_rustdesk_van_cai_duoc"] = bool(dot)
cho(dot)
QL.tren_pi = lambda: False

# ------------------------------------------------------------------ 9. go agent Console: hoi go luon agent khac (mac dinh de nguyen)
g_gc = ND.tao_nhom_vai_tro("QL agent + quan tri UEM", quyen={"may-tram": "xem", "uem-quan-tri": "toan"}, tuy_chon={"may-tram.quan-ly-agent": True})
g_gk = ND.tao_nhom_vai_tro("Quan tri UEM", quyen={"may-tram": "xem", "uem-quan-tri": "toan"})
ND.tao_user("gc1", "linux", mfa_bat_buoc=False, nhom_vai_tro=[g_gc])
ND.tao_user("gk1", "linux", mfa_bat_buoc=False, nhom_vai_tro=[g_gk])
for i in ("m11", "m12", "m13"):
    tao_may(i, wazuh={"chay": True, "ban": "5.0.0"}, rustdesk={"chay": True, "ban": "1.5.0"}, marker=("wazuh", "rustdesk"))
    DL.MAY.sua(lambda ds, i=i: ([m.update(ip="10.9.8.%d" % int(i[1:])) for m in ds if m["id"] == i] or ds.append({"id": i, "ip": "10.9.8.%d" % int(i[1:]), "ten": i.upper(), "giam_sat": True, "agent": {"serie": "s-" + i, "luc_cuoi": 1}})))
    UA._NHIP[i] = {"luc": time.time(), "ban": "2.4.2", "may": i, "ip": "x", "luu_luc": time.time()}
    QL._sua(lambda d, i=i: d["quan"].setdefault(i, {}).__setitem__("wazuh", {"ban": "5.0.0", "luc": time.time(), "ten_agent": i.upper()}))
kq["go_console_form_co_hoi_go_luon_mac_dinh_khong_tick"] = 'name="go_khac" value="1">' in khach("gc1").get("/uem/may/m11/agent").get_data(as_text=True) and "checked" not in khach("gc1").get("/uem/may/m11/agent").get_data(as_text=True).split('name="go_khac"')[1][:80]
r = khach("gk1").post("/uem/may/m11/agent/go", data={"go_khac": "1"})
kq["go_luon_agent_khac_can_quyen_quan_ly_agent"] = MAQ["m11"]["wazuh"] is not None and DL.tim(DL.MAY.doc(), "m11").get("agent") and not [k for k, d in UT.DOT_TK.doc().items() if d["goi_id"] == "console|go-het"]
SU_KIEN.clear()
r = khach("gc1").post("/uem/may/m11/agent/go", data={"go_khac": "1"})
dot = [k for k, d in UT.DOT_TK.doc().items() if d["goi_id"] == "console|go-het"][0]
s = cho(dot)
kq["go_het_go_agent_khac_roi_moi_go_console"] = (s["may"]["m11"]["tt"] == "da_lam" and MAQ["m11"]["wazuh"] is None and MAQ["m11"]["rustdesk"] is None
                                                  and not DL.tim(DL.MAY.doc(), "m11").get("agent") and SU_KIEN.count("go:wazuh") == 1 and SU_KIEN.count("go:rustdesk") == 1)
r = khach("gc1").post("/uem/may/m12/agent/go", data={})
kq["go_console_mac_dinh_de_nguyen_agent_khac"] = MAQ["m12"]["wazuh"] is not None and MAQ["m12"]["rustdesk"] is not None and not DL.tim(DL.MAY.doc(), "m12").get("agent")
MAQ["m13"]["wazuh"]["ban"] = "5.0.0"
QL.QL.sua(lambda d: d["quan"].setdefault("m13", {}).update({"wazuh": {"ban": "5.0.0", "luc": 1}}))
MAQ["m13"]["marker"].discard("wazuh")
QL.QL.sua(lambda d: d["quan"]["m13"].pop("wazuh"))
MAQ["m13"]["rustdesk"] = {"chay": True, "ban": "1.5.0"}
khach("gc1").post("/uem/may/m13/agent/go", data={"go_khac": "1"})
dot = [k for k, d in UT.DOT_TK.doc().items() if d["goi_id"] == "console|go-het" and "m13" in d["may"]][0]
s = cho(dot)
kq["go_het_khong_dung_agent_co_san"] = MAQ["m13"]["wazuh"] is not None and s["may"]["m13"]["tt"] in ("da_lam", "loi")

# ------------------------------------------------------------------ 5. trang + nhat ky + KHONG LO token / mat khau
MAQ["m3"]["online"] = False
UA._NHIP.pop("m3", None)
html = qt.get(G).get_data(as_text=True)
kq["trang_co_bang_may_agent"] = all(x in html for x in ("Wazuh", "RustDesk", "Zabbix", "Đang chạy", "Console")) and "Chưa cài" in html
kq["trang_may_mat_lien_lac_ghi_lan_cuoi"] = "Lần cuối" in html or "Mất liên lạc" in html
kq["zabbix_co_trong_danh_sach_cai"] = 'value="zabbix"' in html and "Chưa hỗ trợ" not in html
tat_ca_log = ""
for d, _s, fs in os.walk(os.environ["CONSOLE_PI_LOG"]):
    for f in fs:
        try:
            tat_ca_log += open(os.path.join(d, f), encoding="utf-8", errors="replace").read()
        except OSError:
            pass
kq["nhat_ky_ghi_ai_lam_gi_may_nao"] = "Quản lý agent" in tat_ca_log and "qa1" in tat_ca_log and "M1" in tat_ca_log
du_lieu = json.dumps(UT.DOT_TK.doc(), ensure_ascii=False) + json.dumps(UD.TRIEN_KHAI.doc(), ensure_ascii=False) + json.dumps(QL._doc(), ensure_ascii=False)
for ten, b in (("token", TOKEN), ("mat_khau_api", "mat-khau-api-bi-mat"), ("mat_khau_rustdesk", MK_RD)):
    kq["khong_lo_%s_log_dot_lich_su" % ten] = b not in tat_ca_log and b not in du_lieu and b not in html
kq["token_khong_nam_o_kho_bo_cai"] = TOKEN.encode() not in open(QL.duong_bo_cai("wazuh"), "rb").read()
r = qa.post(G + "/cai", data={"agent": "wazuh", "may": "m6"})
kq["phan_hoi_trinh_duyet_khong_token"] = TOKEN not in r.get_data(as_text=True) and TOKEN not in str(r.headers)
kq["kho_bo_cai_chi_chu_so_huu"] = (os.stat(QL.duong_bo_cai("wazuh")).st_mode & 0o077) == 0
kq["scrub_loc_khoa"] = TOKEN not in QL.sach("loi " + TOKEN, TOKEN) and "mk-xyz-123" not in QL.sach("x --password 'mk-xyz-123'")

print("KETQUA " + json.dumps({k: (v if v is True else str(v)[:300]) for k, v in kq.items()}, ensure_ascii=False))
sys.stdout.flush()
os._exit(0)
