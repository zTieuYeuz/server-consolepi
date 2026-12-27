#!/usr/bin/env python3
# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""
Console Pi - Dashboard web

File nay chi LAP RAP: tao app Flask roi gan cac nhom chuc nang.
    ui/        - giao dien: Tong quan, WiFi, Bluetooth, Terminal, SSH,
                 Thu vien lenh, Cai dat, Tai lieu, dang nhap
    nettools/  - 9 cong cu chan doan mang (port tu netool.io Pro2)

KIEN TRUC MANG:
    trinh duyet -> nginx :80 -> Flask 127.0.0.1:5000   (giao dien)
                             -> ttyd 127.0.0.1:801x    (terminal, WebSocket)

Flask KHONG mo ra mang truc tiep nua - nginx dung truoc. Ly do: trinh duyet
cam iframe khac origin hien hop thoai nhap mat khau, nen terminal chay cong
rieng se luon loi. Qua nginx thi moi thu chung cong 80, cung origin, va
terminal dung luon phien dang nhap cua dashboard.

Chay duoi quyen root (systemd khong khai User=) vi can raw socket cho cac
cong cu bat goi tin va quyen sua cau hinh mang.
"""
from consolesystem.core.nhatky import bo_qua as _bo_qua
import json
import os
import sys
import tempfile
from urllib.parse import urlparse

sys.path.insert(0, "/opt/console-pi")

# ---------------------------------------------------------------------------
# File tam PHAI nam tren THE NHO, KHONG duoc nam trong RAM
#
# LOI THAT DA GAP (kiem chung bang phep thu that, khong doan): tai 1 file
# 2.2GB len qua tab Deployment OS thi nhan HTTP 500 sau khi da gui xong
# 2.3GB. Nguyen nhan: Werkzeug (tang duoi Flask) doc file tai len bang
# SpooledTemporaryFile - moi file lon hon 500KB deu bi do ra FILE TAM trong
# thu muc tam cua Python, ma mac dinh thu muc do la /tmp. Tren Pi OS, /tmp
# la tmpfs - tuc la NAM TRONG RAM, chi 1.9GB. Da nhin tan mat /tmp phinh
# dan trong luc tai (35M -> 451M -> 563M -> ...) roi vo khi cham tran.
#
# Hau qua neu khong sua: moi file lon hon ~1.9GB deu KHONG tai len duoc -
# dung cai co lon nhat ma tinh nang nay can (bo cai Windows ~5-6GB), va con
# an het RAM cua may trong luc do. Tab "Kho file" (ui/storage.py) cung dinh
# y het loi nay du no da can than ghi theo luong ra dia - vi cho nghen nam
# o tang Werkzeug phia truoc, truoc khi ma cua minh duoc chay.
#
# Sua tan goc bang cach doi thu muc tam cua ca tien trinh sang /var/tmp
# (nam tren the nho, con 20GB) - 1 dong nay chua duoc cho ca hai tab va moi
# cho tai file len sau nay, khong phai sua tung noi.
try:
    os.makedirs("/var/tmp", exist_ok=True)
    tempfile.tempdir = "/var/tmp"
except Exception as _loi:
    _bo_qua(_loi)          # khong duoc de viec nay lam hong ca dashboard

# ---------------------------------------------------------------------------
# Bao tien do khoi dong THAT (khong phai doan theo thoi gian).
#
# LOI THAT DA GAP (quản trị viên bao thanh tien trinh cua man hinh cho kiosk
# "chay den 92% roi dung, bao lau hon binh thuong" - xem scripts/kiosk-loading.html):
# ban dau thanh do CHI doan % theo THOI GIAN DA TROI QUA (khong biet gi ve
# viec Flask thuc su dang lam gi), nen khi khoi dong cham hon binh thuong no
# dung ngay tai muc tran da dat san, nhin y het bi treo du Flask van dang
# nap binh thuong.
#
# Sua bang cach ghi tien do THAT ngay tai day - phan cham nhat khi khoi dong
# la nap cac thu vien nang (scapy, cryptography, netmiko va toan bo module
# nettools) o dong "from nettools import..." ben duoi. Ghi 1 moc truoc va 1
# moc sau dong do la biet duoc dang "ket" o buoc nao that su, khong doan.
BOOT_STATUS_FILE = "/run/console-pi-boot-status.json"   # ngoai le co y: dat TRUOC khi nap ui/nettools (xem ui/duongdan.py FILE_BOOT_STATUS)


def _bao_tien_do(phan_tram, thong_diep):
    try:
        tmp = BOOT_STATUS_FILE + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"phan_tram": phan_tram, "thong_diep": thong_diep}, f)
        os.chmod(tmp, 0o644)   # kiosk-loading.html doc file nay voi quyen user thuong
        os.replace(tmp, BOOT_STATUS_FILE)
    except Exception as _loi:
        _bo_qua(_loi)   # khong duoc de loi ghi tien do lam hong ca dashboard


_bao_tien_do(10, "Đang nạp khung giao diện...")

from flask import Flask, redirect, request
from werkzeug.middleware.proxy_fix import ProxyFix

_bao_tien_do(25, "Đang nạp các công cụ chẩn đoán mạng (có thể mất vài chục giây)...")
from nettools import nettools_bp, register_no_cache_json, register_vkeyboard

_bao_tien_do(70, "Đang nạp giao diện các tab...")
from ui import register_all

_bao_tien_do(90, "Đang khởi động máy chủ web...")

app = Flask(__name__)

# 2.0.10 GD3 - LUOI AN TOAN: con rbac.json (2.0.9) ma chua co kho nguoi dung moi (OTA/khoi phuc du lieu khong qua dichuyen) -> chuyen lai (idempotent) TRUOC
# yeu cau dau tien; neu khong, moi tai khoan Van hanh/Chi xem cu mat quyen ngay. Loi o day khong duoc lam hong khoi dong (root/sudo van vao duoc bang PAM).
try:
    from consolesystem.core import chuyen_nguoidung as _chuyen_nd
    from consolesystem.core import duongdan as _dd_nd
    if _chuyen_nd.can_chuyen(_dd_nd.GOC):
        _chuyen_nd.chuyen(_dd_nd.GOC)
except Exception as _loi:
    _bo_qua(_loi)

# ---- LOC NHAT KY TRUY CAP (19/10/2026): tren Pi that, ~23.000 dong/24 gio cua journal la dong
# "GET /api/suckhoe 200" (trang tu hoi moi 10 giay), file tinh, kiem tra suc khoe... vung lay het cho
# hien 1500 dong cua trang Nhat ky, che mat cac su kien that. Bo cac dong GET THANH CONG (2xx/3xx) cua
# nhom nay; GIU NGUYEN moi yeu cau xem trang, moi thao tac POST va moi dong loi (4xx/5xx).
import logging as _logging
import re as _re


class _LocTruyCap(_logging.Filter):
    _ANSI = _re.compile(r"\x1b\[[0-9;]*m")
    _RE = _re.compile(r'"(?:GET|HEAD) (\S+) HTTP/[\d.]+" (\d{3})')
    _DUOI = (".js", ".css", ".png", ".svg", ".woff2", ".woff", ".ico", ".jpg", ".map")
    _CHINH = ("/healthz", "/_auth", "/favicon.ico", "/phien/api/ds")

    _BI_MAT = _re.compile(r"(/tu-xa/vnc/|[?&](?:arg|xem|ma)=)([A-Za-z0-9_-]{6,})")

    def filter(self, record):
        # Che token phien VNC / ma phien terminal trong nhat ky truy cap (rà soát bảo mật-06): /logs doc duoc boi nhieu vai tro
        try:
            msg = record.getMessage()
            if self._BI_MAT.search(msg):
                record.msg, record.args = self._BI_MAT.sub(r"\1***", msg), ()
        except Exception:
            return True
        try:
            # Werkzeug to mau dong truy cap (ma ANSI quanh "GET /x HTTP/1.1") khi chay duoi systemd -> bo truoc khi so khop
            m = self._RE.search(self._ANSI.sub("", record.getMessage()))
        except Exception:
            return True
        if not m or m.group(2)[0] not in "23":
            return True
        p = m.group(1).split("?", 1)[0]
        return not (p in self._CHINH or "/api/" in p or p.endswith("/tien-do") or p.endswith(self._DUOI))


_logging.getLogger("werkzeug").addFilter(_LocTruyCap())

# Doc IP that cua nguoi dung tu header nginx dat.
# Neu khong co buoc nay, MOI request deu thay la 127.0.0.1 (vi nginx dung
# tren cung may) -> ngoai le "man hinh tai cho khong can dang nhap" se ap
# dung cho ca nguoi tu mang vao = mat het bao mat.
# An toan vi Flask chi lang nghe 127.0.0.1, khong ai ngoai nginx goi duoc.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

app.register_blueprint(nettools_bp)
register_all(app)
register_vkeyboard(app)
register_no_cache_json(app)
from consolesystem.features.deploy_os.dosui_chung import dang_ky_cong_cuoi   # noqa: E402
dang_ky_cong_cuoi(app)      # C1: PHAI la before_request cuoi cung (sau moi cong dang nhap/quyen)

# 2.0.15: HTTPS cong 443 - cap CA/chung chi neu thieu hoac IP doi, nap nginx. Chay nen; loi gi cung khong lam hong dashboard va cong 80.
try:
    import threading as _th

    from consolesystem.core import web_tls as _web_tls
    from consolesystem.core import giamsat as _giamsat    # 2.0.16: Giam sat dang bat -> dung lai nginx (conf nhung trong trang chinh) sau web_tls
    from consolesystem.core import wazuh as _wazuh        # 2.1.0
    from consolesystem.core import frigate as _frigate    # 2.1.3
    from consolesystem.core import zabbix as _zabbix
    _th.Thread(target=lambda: (_web_tls.khoi_dong(), _giamsat.khoi_dong(), _wazuh.khoi_dong(), _frigate.khoi_dong(), _zabbix.khoi_dong()), daemon=True).start()
except Exception as _loi:
    _bo_qua(_loi)

# Tu dang ky kho trung tam neu ISO co kem khoa (xem ui/khotrungtam.py) -
# chay nen, khong lam cham khoi dong, khong lam gi neu khong co khoa.
try:
    import threading

    from ui.khotrungtam import tu_dang_ky_nen
    threading.Thread(target=tu_dang_ky_nen, daemon=True).start()
except Exception as _loi:
    _bo_qua(_loi)

# Nap san driver VirtIO nhung trong ISO (neu co) - khong can mang, chay nen, khong lam gi tren Pi.
try:
    from ui.goidriver import nap_san, tai_ngam

    def _driver_nen():
        nap_san()           # truoc: VirtIO nhung san (khong can mang)
        tai_ngam()          # sau: cac goi con thieu, tu tai khi co Internet

    threading.Thread(target=_driver_nen, daemon=True).start()
except Exception as _loi:
    _bo_qua(_loi)


@app.errorhandler(405)
def _loi_sai_phuong_thuc(e):
    """
    LOI THAT DA GAP: rat nhieu route POST (bt-connect, bt-unpair, wifi-*,
    bt-scan...) hien trang HTML thang ra sau khi xu ly xong, KHONG chuyen
    huong. Vi vay dia chi tren trinh duyet VAN DUNG NGUYEN o duong dan POST
    do sau khi bam nut. Tren man hinh cam ung, chi can cu chi keo xuong lam
    moi (pull-to-refresh) la trinh duyet gui lai dung request do nhung bang
    GET - Flask tu choi (route chi cho POST), Werkzeug hien trang loi trang
    boc xau xi "Method Not Allowed", lam nguoi dung tuong ca dashboard bi vo
    (da gap dung tinh huong nay: man hinh Pi "trang boc" sau khi thu ket noi
    Bluetooth).

    Sua tan goc (doi tat ca route POST sang chuyen huong sau khi xu ly) la
    thay doi lon dung vao rat nhieu file, rui ro cao. Cach nay an toan hon:
    bat loi 405 O TOAN APP, dua nguoi dung VE LAI TRANG TRUOC DO (Referer)
    thay vi hien trang loi. Hanh dong that su da chay xong tu lan POST that
    truoc do; lan GET nham chi la du gay, khong can bao gi them.
    """
    dich = "/"
    try:
        p = urlparse(request.referrer or "")
        # Chi tin duong dan CUNG GOC (khong netloc, hoac netloc trung host
        # hien tai) - tranh bi dan huong sang trang la neu Referer bi gia.
        if p.path and (not p.netloc or p.netloc == request.host):
            dich = p.path
    except Exception as _loi:
        _bo_qua(_loi)
    return redirect(dich)


@app.errorhandler(Exception)
def _ghi_loi_toan_cuc(e):
    """
    Ghi MOI loi Python khong duoc bat (unhandled exception) vao nhat ky
    tap trung truoc khi tra loi 500 binh thuong cho trinh duyet - xem
    trang /logs.

    VI SAO CAN: truoc day 1 loi bat ngo trong bat ky route nao chi hien 1
    trang loi chung chung roi BIEN MAT khong con dau vet - ngoai hien truong
    (cong ty, mang la, khong co ai de hoi ngay) khong con cach nao biet
    chuyen gi da xay ra. Nay moi loi deu duoc ghi lai kem traceback day du,
    xem lai duoc bat cu luc nao qua /logs, khong can nho lenh journalctl.

    LOI THAT DA GAP KHI VIET HAM NAY (bat duoc truoc khi trien khai, khong
    phai sau khi hong that): ban dau ham nay "ghi log roi raise lai nguyen
    van loi" voi y dinh "chi them, khong doi hanh vi". NHUNG Flask goi
    @app.errorhandler(Exception) o HAI CHO khac nhau - mot lan trong luc
    dispatch (handle_user_exception), MOT LAN NUA o tang WSGI cuoi cung
    (handle_exception, khi khong con noi nao bat duoc nua). raise lai o
    LAN GOI THU HAI se thoat hang ra NGOAI CA TANG WSGI - khong con la loi
    Python o trong app nua ma la loi ơ tang server, ket qua la TRINH DUYET
    NHAN DUOC KET NOI BI NGAT thay vi trang loi 500 binh thuong (da kiem
    chung that qua HTTP that truoc khi sua, khong doan mo). Neu trien khai
    ban dau do thi MOI loi khong duoc bat trong toan bo dashboard se lam
    nguoi dung thay trang trang/mat ket noi thay vi trang loi ro rang - te
    hon ca truoc khi co tinh nang ghi log nay.

    Sua: KHONG raise lai o CA HAI nhanh. Nhanh HTTPException (404, 403...)
    cung KHONG duoc raise - da kiem chung that: raise lai o day khien Flask
    coi day la loi khong xu ly duoc, bien 1 loi 404 binh thuong thanh 500 -
    tra ve `e.get_response()` moi giu dung nguyen ma trang thai va noi dung
    goc cua loi HTTP do (405 van do handler rieng ben tren xu ly truoc vi
    Flask uu tien handler dang ky cho DUNG ma trang thai hon la handler
    dang ky cho Exception noi chung).
    """
    from werkzeug.exceptions import HTTPException, InternalServerError
    if isinstance(e, HTTPException):
        return e.get_response()
    try:
        from ui.errlog import ghi_loi
        import subprocess as _sp
        if isinstance(e, _sp.SubprocessError):
            # (2.0.11): str(TimeoutExpired/CalledProcessError) chua TOAN BO argv (co the co mat khau) -> chi ghi ten chuong trinh
            lenh = getattr(e, "cmd", None)
            ct = (lenh[0] if isinstance(lenh, (list, tuple)) and lenh else str(lenh or "?").split(" ")[0])[:40]
            ghi_loi(request.path, f"{type(e).__name__}: lenh {ct} (da an doi so)", ngoai_le=e, an_thong_diep=True)
        else:
            ghi_loi(request.path, f"{type(e).__name__}: {e}", ngoai_le=e)
    except Exception as _loi:
        _bo_qua(_loi)
    return InternalServerError().get_response()


if __name__ == "__main__":
    # threaded=True: cac cong cu quet mang co the block vai giay,
    # khong duoc de treo ca dashboard
    app.run(host="127.0.0.1", port=5000, threaded=True)
