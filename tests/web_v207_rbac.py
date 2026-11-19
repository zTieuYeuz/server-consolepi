"""Phan quyen (2.0.7 buoc 2, viet lai 2.0.10 GD4) trong tien trinh rieng: moi route da khai; CHAN that theo nhom quyen tao san (Van hanh 2.0.9 / Chi xem 2.0.9 / chua co quyen); cong khai + agent khong phien khong bi chan; cong tac CONSOLE_RBAC_GHI_NHAN."""
import json
import os
import re
import runpy
import sys
import threading

os.environ.setdefault("CONSOLE_PI_LOG", __import__("tempfile").mkdtemp(prefix="cs-test-log-"))
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
sys.path.insert(0, SRC)
os.chdir(SRC)
_goc = threading.Thread.start
threading.Thread.start = lambda self: None if getattr(getattr(self, "_target", None), "__name__", "") in ("tu_dang_ky_nen", "_driver_nen", "vong", "vong_kiem_tra_nen") else _goc(self)
app = runpy.run_path(os.path.join(SRC, "app.py"), run_name="dev")["app"]
from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import phan_quyen as PQ  # noqa: E402
from consolesystem.core import rbac as RB  # noqa: E402

kq = {}
chua = []
for rule in app.url_map.iter_rules():
    p = re.sub(r"<[^>]+>", "x", rule.rule)
    if not RB.la_cong_khai(p) and PQ.chuc_nang_cua(p) is None:
        chua.append(p)
kq["moi_route_da_khai"] = not chua or chua


def khach(ten):
    """Phien Flask HOP LE (uid + ver) cua user trong kho; ten khong co trong kho = phien cu chi co ten (tai khoan he thong chua co ban ghi)."""
    c = app.test_client()
    uid, u = ND.tim_theo_ten(ten)
    with c.session_transaction() as ss:
        ss["user"] = ten
        if u:
            ss["uid"], ss["ver"], ss["mfa_ok"] = uid, u["ver"], True
    return c


_p = ND.khoi_tao_mac_dinh()
ND.tao_user("vh1", "linux", mfa_bat_buoc=False, nhom_vai_tro=[_p["vanhanh"]])
ND.tao_user("xem1", "linux", mfa_bat_buoc=False, nhom_vai_tro=[_p["chixem"]])
ND.tao_user("qt1", "linux", mfa_bat_buoc=False, super_admin=True)
ND.tao_user("khongvaitro", "linux", mfa_bat_buoc=False)
# 1) chua co quyen: bi chan ca xem lan ghi
kq["logout_nguoi_chua_vai_tro"] = khach("khongvaitro").get("/logout").status_code != 403
c = khach("khongvaitro")
kq["tiendo_data_can_vai_tro"] = c.get("/api/tiendo/data").status_code == 403
kq["chua_vai_tro_chan_xem"] = c.get("/logs").status_code == 403
kq["chua_vai_tro_chan_ghi"] = c.post("/ssh/xin", data={"may": "10.0.0.1:22"}).status_code == 403
kq["chua_vai_tro_json_403"] = c.get("/api/x", headers={"Accept": "application/json"}).status_code in (403, 404) and \
    c.post("/ssh/xin", headers={"Accept": "application/json"}).get_json().get("ok") is False
kq["da_ghi_nhan_su_kien"] = any(x["nguoi"] == "khongvaitro" and x["path"] == "/ssh/xin" for x in PQ.su_kien_gan_day())
# 2) Van hanh: khong vao Cap nhat / Sao luu / Nguoi dung; nhung vao duoc muc khac
c = khach("vh1")
kq["van_hanh_khong_cap_nhat"] = c.get("/cap-nhat").status_code == 403
kq["van_hanh_khong_nguoi_dung"] = c.get("/nguoi-dung").status_code == 403
kq["van_hanh_khong_xem_power"] = c.get("/power").status_code == 403
kq["van_hanh_khong_power_post"] = c.post("/power/reboot").status_code == 403
kq["van_hanh_xoa_may_duoc_toan_quyen_gom_xoa"] = c.post("/uem/may/m1/xoa").status_code != 403                    # 2.0.10 (cau 1): Toan quyen GOM xoa
kq["van_hanh_get_log_terminal_403"] = c.get("/phien/api/local/log").status_code == 403 and c.get("/phien/api/serial-ttyUSB0/log").status_code == 403   # local/serial van cam (o tick serial TAT)
kq["van_hanh_vao_logs"] = c.get("/logs").status_code != 403
# 3) Chi xem: GET duoc, POST khong
c = khach("xem1")
kq["chi_xem_get"] = c.get("/logs").status_code != 403
kq["chi_xem_get_nhay_cam_403"] = all(c.get(u).status_code == 403 for u in ("/phien/api/local/log", "/phien/api/serial-ttyUSB0/log", "/nettools/pcap", "/logs/tai", "/nettools/console-backup"))
kq["chi_xem_post_chan"] = c.post("/ssh/xin", data={"may": "10.0.0.1:22"}).status_code == 403
c = khach("qt1")
# 5) cong khai / agent khong co phien: khong bi chan
a = app.test_client()
from consolesystem.web.auth import la_quan_tri  # noqa: E402
kq["quan_tri_gan_la_quan_tri"] = la_quan_tri("qt1") is True and la_quan_tri("vh1") is False
kq["quan_tri_gan_vao_cap_nhat"] = khach("qt1").get("/cap-nhat").status_code != 403
kq["cong_khai_login"] = a.get("/login").status_code == 200
kq["healthz"] = a.get("/healthz").status_code == 200
kq["agent_khong_phien_khong_bi_rbac"] = a.get("/uem/agent/x").status_code != 403
# 5b) cong vao terminal/VNC qua nginx auth_request (/_auth + X-Original-URI): kiem vai tro o day
def auth(user, uri):
    return khach(user).get("/_auth", headers={"X-Original-URI": uri}).status_code


kq["cv_van_hanh_terminal"] = auth("vh1", "/term-ssh/ws?arg=x") == 403 and auth("vh1", "/term-phien/") == 200
kq["cv_van_hanh_vnc"] = auth("vh1", "/uem-vnc-ws/abc") == 200
kq["cv_chi_xem_bi_chan"] = auth("xem1", "/term-local/") == 403 and auth("xem1", "/uem-vnc-ws/abc") == 403
kq["cv_chua_vai_tro_bi_chan"] = auth("khongvaitro", "/term-console/ttyUSB0/") == 403
kq["cv_quan_tri_vao"] = auth("qt1", "/term-ssh/") == 200 and auth("vh1", "/term-ssh/") == 403
kq["cv_lach_duong_dan_van_hanh_403"] = all(auth("vh1", u) == 403 for u in ("/term-phien/../term-local/", "/term-phien/%2e%2e/term-local/", "/term-phien/./../term-local/", "/term-phien/..%2fterm-local/"))
kq["cv_lach_duong_dan_quan_tri_van_vao"] = auth("qt1", "/term-phien/../term-local/") == 200
kq["cv_phien_local_van_hanh_403"] = auth("vh1", "/term-phien/?arg=local") == 403 and auth("vh1", "/term-phien/?arg=abc") == 200
kq["cv_uri_la_bi_chan"] = auth("vh1", "/term-khong-khai-bao/") == 403
kq["cv_khong_dang_nhap_401"] = app.test_client().get("/_auth", environ_overrides={"REMOTE_ADDR": "10.1.2.3"}).status_code == 401
# 6) cong tac quay ve ghi nhan
os.environ["CONSOLE_RBAC_GHI_NHAN"] = "1"
kq["cong_tac_ghi_nhan"] = khach("khongvaitro").get("/logs").status_code != 403
kq["cong_tac_cong_vao"] = auth("xem1", "/term-local/") == 200
del os.environ["CONSOLE_RBAC_GHI_NHAN"]
print("KETQUA " + json.dumps(kq, ensure_ascii=False))
