# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Noi bo nang cap voi HE THONG THAT: kho trung tam, systemd, nginx, sao luu/khoi phuc, kiem suc khoe. Moi ham la mot HOOK cua MoiNangCap
(test dung gia lap, xem tests/capnhat_gia.py)."""
import json
import os
import re
import subprocess
import sys
import time

import requests

from consolesystem.core import duongdan as DD
from consolesystem.core import phathanh as PH
from consolesystem.core.capnhat import nangcap as N
from consolesystem.core.lenh import chay as chay_lenh
from consolesystem.integrations.kho_capnhat import KhoCapNhat

DICH_VU_CHINH = "console-system-dashboard"
DICH_VU_KHAC = ("console-system-tftp",)
# V1-2 (2.0.8): don vi PHAI chay sau nang cap neu da duoc bat (is-enabled); khong bat thi khong doi hoi. Sai -> suc_khoe false -> thu lai den het gio -> hoan tac.
DICH_VU_KIEM_SAU_NANG_CAP = ("nginx", "console-system-term-local", "console-system-term-phien")
CONG_NOI_BO = 5000


def _kt():
    from consolesystem.features.deploy_os import khotrungtam as KT
    return KT


def kho_thuc():
    """Kho dung de cap nhat: mac dinh kho trung tam (cung token/Cloudflare Access); co the chi dinh KHO RIENG trong updates/cau-hinh.json
    (kho_url + kho_token) - dung cho kenh thu nghiem qua LAN va cho thu nghiem."""
    KT = _kt()
    from consolesystem.core.capnhat import may as M
    try:
        cfg = M.cau_hinh(M.Moi())
    except Exception:
        cfg = {}
    if cfg.get("kho_url") and cfg.get("kho_token"):
        return KhoCapNhat(lambda: {"url": KT.chuan_hoa_url(cfg["kho_url"]), "token": cfg["kho_token"]}, lambda: {}, KT._phien_ban)
    return KhoCapNhat(KT.doc_cauhinh, KT.cf_access_headers, KT._phien_ban, KT.tu_hoi_phuc_token)


def _py(duong_script, *args, timeout=900):
    r = chay_lenh(["python3", duong_script, *args], timeout=timeout)
    if not r.ok:
        raise N.LoiNangCap("%s that bai (rc=%s): %s" % (os.path.basename(duong_script), r.rc, (r.err or r.out)[-300:]))
    return r.out


def sao_luu(duong):
    from consolesystem.features.backup import saoluu as SL
    SL.tao_goi(DD.GOC, "cauhinh", duong)
    SL.kiem_goi(duong)                                        # sao luu phai doc lai duoc moi coi la co


def kho_bi_chan():
    """True neu lan tu dang ky lai gan nhat (trong 24 gio) duoc kho tra loi 'may bi chan': tu phuc hoi da DUNG, can quan tri kho mo chan."""
    try:
        import time
        KT = _kt()
        return bool(KT.HOI_PHUC.get("chan")) and time.time() - KT.HOI_PHUC.get("luc", 0) < 86400
    except Exception:
        return False


def khoi_phuc(duong):
    from consolesystem.features.backup import saoluu as SL
    for s in (DICH_VU_CHINH,) + DICH_VU_KHAC:
        chay_lenh(["systemctl", "stop", s], timeout=60)
    SL.khoi_phuc(duong, DD.GOC)
    SL.hau_khoi_phuc(DD.GOC)


def ap_dung(ban_dir):
    # V1-1: --khoi-dong-lai = try-restart dung cac dich vu manifest cua ban liet ke khi tep don vi doi (dashboard do bo nang cap tu khoi dong lai sau)
    out = _py(os.path.join(ban_dir, "scripts", "console-system-apply.py"), "--ban", os.path.basename(ban_dir.rstrip("/")), "--khoi-dong-lai")
    for dong in (out or "").splitlines():
        if "CANH BAO" in dong:
            print("[nang-cap] " + dong.strip(), flush=True)


def migration(ban_dir):
    _py(os.path.join(ban_dir, "scripts", "dichuyen.py"), "chay", "--thu-muc", DD.GOC)


def schema(ban_dir):
    m = re.search(r"ma biet toi: (\d+)", _py(os.path.join(ban_dir, "scripts", "dichuyen.py"), "trangthai", "--thu-muc", DD.GOC))
    return int(m.group(1)) if m else 0


def khoi_dong_lai_may():
    """Khoi dong lai CA MAY (nguoi dung da xac nhan tren tab Cap nhat). Chay tach rieng de trang web kip tra loi."""
    chay_lenh(["systemd-run", "--on-active=3", "--unit=console-system-reboot-" + str(int(time.time())), "systemctl", "reboot"], timeout=30)


def khoi_dong_lai():
    chay_lenh(["systemctl", "daemon-reload"], timeout=60)
    for s in DICH_VU_KHAC:
        chay_lenh(["systemctl", "try-restart", s], timeout=60)
    r = chay_lenh(["systemctl", "restart", DICH_VU_CHINH], timeout=120)
    if not r.ok:
        raise N.LoiNangCap("khong khoi dong lai duoc dashboard: %s" % (r.err or r.out)[-200:], hoan_tac=True)
    chay_lenh(["systemctl", "reload", "nginx"], timeout=60)


def suc_khoe(ten_ban):
    """(ok, ly do): dashboard tra loi 200 tu chinh may, dung PHIEN BAN cua ban `ten_ban`, nginx hop le."""
    try:
        mong = open(os.path.join(PH.GOC_OPT, "releases", ten_ban, "VERSION"), encoding="utf-8").read().strip()
        r = requests.get("http://127.0.0.1:%d/healthz" % CONG_NOI_BO, timeout=5)
        if r.status_code != 200:
            return False, "healthz tra %s" % r.status_code
        dang = r.json().get("phien_ban")
        if dang != mong:
            return False, "dashboard dang chay ban %s, mong %s" % (dang, mong)
    except (requests.RequestException, OSError, ValueError) as e:
        return False, "%s: %s" % (type(e).__name__, e)
    if not chay_lenh(["nginx", "-t"], timeout=20).ok:
        return False, "nginx -t loi"
    # Di QUA nginx (cong 80) toi dashboard: nginx -t chi kiem cu phap, khong chung to nginx dang chay va proxy duoc
    try:
        r2 = requests.get("http://127.0.0.1/healthz", timeout=5)
        if r2.status_code != 200:
            return False, "qua nginx (cong 80) healthz tra %s" % r2.status_code
    except (requests.RequestException, OSError) as e:
        return False, "khong goi duoc dashboard qua nginx: %s" % type(e).__name__
    # rà soát bảo mật C4: don vi manifest bao GO (vd terminal SSH root cu) ma van chay = viec go loi (chi canh bao luc ap_dung) -> KHONG de nang cap bao thanh cong
    try:
        mf = PH.doc_hethong(os.path.join(PH.GOC_OPT, "releases", ten_ban))
        for dv in ((mf or {}).get("don_vi") or {}).get("go") or []:
            if PH.ten_don_vi_hop_le(dv) and chay_lenh(["systemctl", "is-active", "--quiet", dv], timeout=15).ok:
                return False, "dich vu %s phai bi go nhung van dang chay" % dv
    except OSError:
        pass
    for dv in DICH_VU_KIEM_SAU_NANG_CAP:
        if chay_lenh(["systemctl", "is-enabled", "--quiet", dv], timeout=15).ok and not chay_lenh(["systemctl", "is-active", "--quiet", dv], timeout=15).ok:
            return False, "dich vu %s da bat nhung khong chay" % dv
    # C3 (2.2.2): nginx cua ban nay proxy toi UNIX socket cua ttyd: don vi dang chay ma socket khong ket noi duoc = terminal chet (nginx khong bao gi) -> hoan tac
    try:
        with open(os.path.join(PH.GOC_OPT, "releases", ten_ban, "system", "config", "nginx-console-pi.conf"), encoding="utf-8") as f:
            ng = f.read()
    except OSError:
        ng = ""
    for ten, dv in (("local", "console-system-term-local"), ("phien", "console-system-term-phien")):
        duong = "/run/console-system-term/%s.sock" % ten
        if "unix:" + duong in ng and chay_lenh(["systemctl", "is-active", "--quiet", dv], timeout=15).ok:
            import socket
            try:
                with socket.socket(socket.AF_UNIX) as k:
                    k.settimeout(5)
                    k.connect(duong)
                q, cha = os.stat(duong), os.stat(os.path.dirname(duong))       # ham nay chay root nen connect luon duoc: phai xem nhom nginx co ghi duoc socket khong
                if q.st_gid != cha.st_gid or not q.st_mode & 0o020:
                    raise PermissionError
            except OSError as e:
                return False, "terminal %s: dich vu chay nhung socket %s khong ket noi duoc (%s)" % (dv, duong, type(e).__name__)
    return True, "ok"


def token():
    from consolesystem.core.capnhat import may as M
    cfg = M.cau_hinh(M.Moi())
    if cfg.get("kho_url") and cfg.get("kho_token"):
        return cfg["kho_token"]
    c = _kt().doc_cauhinh()
    if not c:
        raise N.LoiNangCap("chua ket noi kho")
    return c["token"]


def bi_mat_nho():
    """Cac file bi mat NHO se bi ma hoa khi may bi khoa (C6)."""
    return [DD.FILE_FLASK_SECRET, DD.FILE_KHOA_SAMBA, DD.FILE_KHO_TRUNGTAM, DD.FILE_CF_ACCESS, DD.FILE_KHOA_MAY, DD.FILE_TK_KHOA]


def moi_thuc():
    moi = _moi_thuc()
    from consolesystem.core.capnhat import khoa_lenh as KL

    def xu_ly_lenh(cac_lenh, khoa_lenh_hop_le):
        kq = KL.xu_ly_lenh(moi, cac_lenh, khoa_lenh_hop_le, token(), bi_mat_nho(), bao_cao_fn=moi.kho.bao_cao if moi.kho is not None else None)
        moi.kho_json("lenh-gan-day.json", {}).ghi({"luc": int(moi.gio()), "ket_qua": kq})
    moi.xu_ly_lenh_fn = xu_ly_lenh
    return moi


def _moi_thuc():
    return N.MoiNangCap(kho=kho_thuc(), sao_luu_fn=sao_luu, khoi_phuc_fn=khoi_phuc, pxe_dang_bat_fn=DD.pxe_dang_bat, suc_khoe_fn=suc_khoe,
                        khoi_dong_lai_fn=khoi_dong_lai, ap_dung_fn=ap_dung, migration_fn=migration, schema_fn=schema, token_fn=token)


def khoi_chay_bo_nang_cap():
    """Chay bo nang cap o MOT DON VI systemd RIENG (song sot khi dashboard khoi dong lai). Dev khong co systemd-run -> tien trinh tach roi."""
    script = os.path.join(PH.GOC_OPT, "current", "scripts", "console-system-nang-cap.py")
    if not os.path.exists(script):
        script = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "scripts", "console-system-nang-cap.py")
    ten = "console-system-nang-cap-%d" % int(time.time())
    r = chay_lenh(["systemd-run", "--unit=" + ten, "--collect", "--description=Console System: nang cap", sys.executable, script, "chay"], timeout=30)
    if not r.ok:
        subprocess.Popen([sys.executable, script, "chay"], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return ten


def mo_ta_job(job):
    """Phan cua job an toan de gui ra giao dien (khong khoa, khong duong dan nhay cam)."""
    if not job:
        return None
    return {k: job.get(k) for k in ("id", "loai", "tu", "den", "buoc", "trang_thai", "ly_do", "bat_dau", "ket_thuc", "canh_bao", "nhat_ky")}
