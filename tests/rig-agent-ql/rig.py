"""Rig tay cho trang Agent (thu bang Chromium that): may chu Flask that + may Windows gia o muc kenh viec. Dung: CONSOLE_PI_DATA=<thu muc moi> python3 rig.py <cong> <tep-cookie>
In 'SAN SANG' khi nghe. KHONG phai test tu dong (chay boi chromium.js)."""
import hashlib
import os
import re
import runpy
import sys
import threading
import time

os.environ.setdefault("CONSOLE_PI_LOG", __import__("tempfile").mkdtemp(prefix="cs-rig-log-"))
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src")
sys.path.insert(0, SRC)
os.chdir(SRC)
_goc = threading.Thread.start
threading.Thread.start = lambda self: None if getattr(getattr(self, "_target", None), "__name__", "") in ("tu_dang_ky_nen", "_driver_nen", "vong", "vong_kiem_tra_nen") else _goc(self)
app = runpy.run_path(os.path.join(SRC, "app.py"), run_name="dev")["app"]
from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.features.uem import uem_agent_dm as DM  # noqa: E402
from consolesystem.features.uem import uem_agent_ql as QL  # noqa: E402
from ui import tk_dulieu as DL, uem_agent as UA, uem_ketnoi as UK, uem_trienkhai as UT  # noqa: E402

GOI = b"goi-gia" * 100
DM.DANH_MUC["wazuh"]["sha256"] = DM.DANH_MUC["rustdesk"]["sha256"] = hashlib.sha256(GOI).hexdigest()
QL._tai = lambda url, dich: open(dich, "wb").write(GOI)
QL.XIN_KHOA["wazuh"] = lambda m: ("TOKEN-RIG-" + "z" * 30, "")
UK.ket_noi = lambda m, bat_buoc_winrm=False: (UA.Client(m["id"]), "", "agent")
UT.UBC.chay_nen = lambda mid: None
ST = {"m-moi": {"wazuh": None}, "m-cu1": {"wazuh": "4.14.0"}, "m-cu2": {"wazuh": "4.14.0"}, "m-sansang": {"wazuh": "4.9.0", "ngoai": True}, "m-tat": {"wazuh": None}}
ONLINE = {"m-moi", "m-cu1", "m-cu2", "m-sansang"}


def xu_ly(mid, j):
    x = ST[mid]
    if j["kieu"] == "tep_xuong":
        return "OK", ""
    s = j["script"]
    if "'MAY|'" in s:
        w = x["wazuh"]
        return "MAY|" + mid.upper() + "\nAG|wazuh|" + ("chua" if w is None else "chay") + "|" + (w or "") + "|" + ("0" if x.get("ngoai") else "1" if w else "0") + "\nAG|rustdesk|chua||0", ""
    if "icacls.exe" in s:
        return "KQ|OK|x", ""
    time.sleep(1.5)
    if "Start-Process -FilePath msiexec.exe" in s and "$sl" not in s:
        x["wazuh"] = "5.0.0"
        return "KQ|OK|0", ""
    if "$sl = Join-Path" in s:
        x["wazuh"] = None
        return "KQ|OK|0", ""
    return "KQ|OK|", ""


def may_gia():
    while True:
        for mid in ST:
            if mid in ONLINE:
                UA._NHIP[mid] = {"luc": time.time(), "ban": "2.4.2", "may": mid, "ip": "x", "luu_luc": time.time()}
                with UA._CV:
                    q = UA._HANG.get(mid)
                    j = q.popleft() if q else None
                if j:
                    out, err = xu_ly(mid, j)
                    UA.nhan_ket_qua(DL.tim(DL.MAY.doc(), mid), {"id": j["id"], "out": out, "err": err})
        time.sleep(0.05)


DL.MAY.sua(lambda ds: ds.extend([{"id": i, "ip": "10.5.5.%d" % n, "ten": i.upper(), "giam_sat": True, "agent": {"serie": "s-" + i, "luc_cuoi": time.time() - (0 if i in ONLINE else 7200)}} for n, i in enumerate(ST, 1)]))
threading.Thread(target=may_gia, daemon=True, name="may-gia").start()
time.sleep(0.3)
for mid in ST:
    if mid in ONLINE:
        QL.tham_do(mid)
QL.QL.sua(lambda d: d["tt"].__setitem__("m-tat", {"ten": "M-TAT", "luc": time.time() - 3600, "ag": {"wazuh": {"tt": "chay", "ban": "5.0.0", "da_quan": True}, "rustdesk": {"tt": "chua", "ban": "", "da_quan": False}}}))
QL.QL.sua(lambda d: [d["quan"].setdefault(m, {}).__setitem__("wazuh", {"ban": "4.14.0", "luc": 1, "ten_agent": m.upper()}) for m in ("m-cu1", "m-cu2")])
ND.khoi_tao_mac_dinh()
g = ND.tao_nhom_vai_tro("QL agent", quyen={"may-tram": "xem"}, tuy_chon={"may-tram.quan-ly-agent": True})
ND.tao_user("qa1", "linux", mfa_bat_buoc=False, nhom_vai_tro=[g])
c = app.test_client()
uid, u = ND.tim_theo_ten("qa1")
with c.session_transaction() as ss:
    ss["user"], ss["uid"], ss["ver"], ss["mfa_ok"] = "qa1", uid, u["ver"], True
c.get("/")
ck = c.get_cookie("session")
open(sys.argv[2], "w").write(ck.value if ck else "")
print("SAN SANG", flush=True)
app.run(host="127.0.0.1", port=int(sys.argv[1]), threaded=True, use_reloader=False)
