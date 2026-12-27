# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""
Console Pi - Terminal local (yeu cau so 5) va SSH tuong tac (mot phan yeu cau 7)

Kien truc:
  ttyd (co xac thuc co ban) chay dinh vao 1 phien tmux co dinh:
      Terminal local : tmux session "consolepi-local"  -> UNIX socket /run/console-system-term/local.sock (2.2.2; truoc la cong 8010)
      SSH            : tmux session "consolepi-ssh"    -> cong 8011

Dung tmux vi 2 ly do:
  1. Phien khong mat khi dong trinh duyet / mat mang giua chung
  2. Cho phep "dan lenh tu thu vien" bang `tmux send-keys` tu phia server
     (yeu cau so 7: copy tap lenh, sua, xac nhan roi dan vao chay)

BAO MAT: 2 cong nay cho quyen root day du nen ttyd chay kem xac thuc co ban
(-c user:pass). Mat khau sinh ngau nhien luc cai dat, luu tai
/opt/console-pi/config.json (chmod 600) va chi hien cho nguoi da dang nhap
dashboard.
"""
import sys as _sys
from consolesystem.core.tmuxten import chinh_xac as _tx
_sys.modules["ui.terminal"] = _sys.modules[__name__]   # B2: ten cu tro toi chinh module nay ngay tu dau (vong import)
import json
import os
import secrets
import subprocess

from flask import request


from ui.layout import render_page, gan_phien_tmux
from ui import duongdan as _DD
from consolesystem.core.cauhinh import load_config, save_config, get_term_credential  # noqa: F401

CONFIG_FILE = _DD.FILE_CONFIG

LOCAL_SESSION = "consolepi-local"
SSH_SESSION = "consolepi-ssh"
SSH_PORT = 8011


# load_config / save_config / get_term_credential: dich vu dung chung o consolesystem/core/cauhinh.py (B3), giu ten o day cho noi goi cu


def tmux_session_exists(name):
    try:
        r = subprocess.run(["tmux", "has-session", "-t", _tx(name)],
                           capture_output=True, timeout=5)
        return r.returncode == 0
    except Exception:
        return False


def service_active(name):
    try:
        r = subprocess.run(["systemctl", "is-active", name],
                           capture_output=True, text=True, timeout=5)
        return r.stdout.strip() == "active"
    except Exception:
        return False


# Ten phim dac biet ma vkeyboard.js gui khi bam phim chuc nang (Enter, Xoa,
# Tab...) - PHAI khop dung chuoi ben JS. tmux hieu day la LENH DIEU KHIEN
# (nhan phim tuong ung), khong phai chu can go.
_PHIM_DAC_BIET = {"Enter", "BSpace", "Tab", "Escape", "Space",
                  "Up", "Down", "Left", "Right", "C-c"}


def send_keys(session_name, keys):
    """
    Gui 1 lan go phim (ky tu thuong hoac phim dac biet) vao phien tmux -
    dung boi ban phim ao (vkeyboard.js) khi trang la Console/Terminal/SSH
    (khung terminal khong phai o nhap <input> nen khong the go thang vao).

    LOI THAT DA GAP (quản trị viên bao "go hoai khong an vao terminal", chup man
    hinh ban phim qua lon che mat man hinh): ham nay duoc GOI o /api/send-keys
    (ui/terminal.py) nhung CHUA TUNG DUOC DINH NGHIA O DAU CA trong toan bo
    ma nguon - moi lan bam phim ao deu goi ham khong ton tai, Flask nem
    NameError (loi 500), va vkeyboard.js lai NUOT LOI ay bang .catch(()=>{})
    nen nguoi dung khong thay bao gi ca, chi thay go khong an. Day la loi co
    san tu truoc, khong phai do thay doi gan day.

    Phim dac biet (Enter, Tab...) gui bang send-keys de tmux hieu la LENH.
    Ky tu thuong: 2.0.11 dan qua buffer nap tu stdin (go_mk.dan_nguyen_van),
    KHONG con `send-keys -l <chu>` - chu go co the la mat khau (lo qua argv),
    va buffer cung khong bi tmux hieu ';' thanh dau tach lenh.
    """
    session_name = (session_name or "").strip()
    if not session_name:
        return False, "Thiếu tên phiên tmux."
    if keys is None or keys == "":
        return False, "Thiếu nội dung cần gửi."
    if not tmux_session_exists(session_name):
        return False, f"Chưa có phiên terminal '{session_name}'."

    if keys not in _PHIM_DAC_BIET:
        # (2.0.11): chu go tu ban phim ao co the la MAT KHAU -> khong dat vao argv `send-keys -l` (ps, TimeoutExpired).
        # Dan qua buffer nap tu stdin (go_mk). Buffer cung giai quyet luon loi ";" cu (tmux hieu ";" la dau tach lenh).
        from consolesystem.features.terminal.go_mk import dan_nguyen_van
        ok, loi = dan_nguyen_van(session_name, keys)
        return (True, "ok") if ok else (False, loi)
    try:
        r = subprocess.run(["tmux", "send-keys", "-t", _tx(session_name), keys], capture_output=True, text=True, timeout=5)
        if r.returncode != 0:
            return False, "Gửi phím thất bại."
        return True, "ok"
    except (subprocess.SubprocessError, OSError):
        return False, "Gửi phím thất bại (tmux không phản hồi)."   # khong tra str(e) len giao dien


NHIP_JS = """<script>(function(){var t=0,E=['keydown','mousedown'];
function n(){var b=Date.now();if(b-t<120000)return;t=b;fetch('/tai-khoan/api/nhip',{method:'POST',credentials:'same-origin',keepalive:true}).catch(function(){});}
function g(f){try{E.forEach(function(e){f.contentDocument.addEventListener(e,n,true);});}catch(x){}}
E.forEach(function(e){addEventListener(e,n,true);});
window.__csNhipGan=function(f){g(f);f.addEventListener('load',function(){g(f);});};
document.querySelectorAll('iframe').forEach(window.__csNhipGan);})();</script>"""     # 2.0.15: chi phim/chuot that (khong dung timer) moi giu phien; iframe ttyd cung goc nen gan duoc


def _terminal_body(kind, base_path, session_name, service_name, warn_html):
    running = service_active(service_name)
    has_session = tmux_session_exists(session_name)

    # 1 dong duy nhat (thay vi 2 banner rieng canh bao + trang thai) - danh
    # cho man hinh nho/cua so trinh duyet thap thi khung terminal van con
    # nhieu khong gian de nhin, khong bi choan het boi phan chu thich.
    if running:
        status = (f'{warn_html} &middot; tmux <code>{session_name}</code> '
                  f'{"đang mở" if has_session else "sẽ tự tạo khi mở"}')
        banner = f'<div class="msg warn">{status}</div>'
    else:
        banner = (f'<div class="msg err">{warn_html} &middot; Dich vu '
                 f'<code>{service_name}</code> chua chay. '
                 f'Chay: <code>sudo systemctl start {service_name}</code></div>')

    from ui.soanlenh import khoi_soan_lenh, khoi_copy_terminal

    return f"""
    {banner}
    <div id="bao_server" class="msg ok" style="display:none;"></div>
    <div class="card" style="padding:0;overflow:hidden;margin-bottom:12px;">
      <iframe src="{base_path}/" title="{kind}"
              style="width:100%;height:calc(100vh - 330px);min-height:360px;border:0;display:block;background:#000;"></iframe>
    </div>
    <div class="row" style="margin-bottom:12px;">
      <a class="btn gray" href="{base_path}/">↗ Mở terminal toàn màn hình</a>
    </div>
    {khoi_copy_terminal()}
    {khoi_soan_lenh("/terminal/paste", "consolepi-local-o-lenh")}{NHIP_JS}"""


def register_terminal(app):
    @app.route("/terminal")
    def terminal_page():
        warn = ('<strong>Lưu ý:</strong> Terminal của chính Pi với <strong>quyền root</strong> '
               '- gõ lệnh cẩn thận')
        body = _terminal_body("Terminal tại chỗ", "/term-local", LOCAL_SESSION,
                              "console-system-term-local.service", warn)
        html = render_page(body, active="/terminal", title="Terminal",
                           subtitle="Dòng lệnh trực tiếp trên Pi (phiên tmux giữ nguyên khi đóng trình duyệt)")
        # Bao cho ban phim ao biet go phim vao phien tmux nao
        return gan_phien_tmux(html, LOCAL_SESSION)

    @app.route("/terminal/paste", methods=["POST"])
    def terminal_paste():
        """
        Dan noi dung o soan vao khung Terminal.

        Goi tu fetch thi tra JSON de trang KHONG tai lai - khung terminal giu
        nguyen phien va khong dinh hop thoai "Leave site?" cua ttyd. Goi kieu
        form thuong (JS loi/bi tat) thi van ra trang binh thuong.
        """
        from ui.commands import dan_thong_minh
        noi_dung = request.form.get("noi_dung", "")
        if not noi_dung.strip():
            ok, msg = False, "Ô lệnh đang trống - chưa có gì để dán."
        else:
            ok, msg = dan_thong_minh(LOCAL_SESSION, noi_dung)

        if request.headers.get("X-Console-Pi") == "fetch":
            from flask import jsonify
            return jsonify({"ok": ok, "msg": msg})

        warn = ('<strong>Lưu ý:</strong> Terminal của chính Pi với <strong>quyền root</strong> '
                '- gõ lệnh cẩn thận')
        body = _terminal_body("Terminal tại chỗ", "/term-local", LOCAL_SESSION,
                              "console-system-term-local.service", warn)
        html = render_page(f'<div class="msg {"ok" if ok else "err"}">{msg}</div>' + body,
                           active="/terminal", title="Terminal", subtitle="")
        return gan_phien_tmux(html, LOCAL_SESSION)

    @app.route("/api/send-keys", methods=["POST"])
    def api_send_keys():
        from flask import request as _rq, jsonify
        data = _rq.get_json(silent=True) or {}
        ten = (data.get("session") or "").strip().lstrip("=")
        if ten.startswith("console-"):
            # Cong console: chi NGUOI GIU gui phim duoc (khoa cong, core/khoa_serial); ten la -> tu choi
            from consolesystem.core import khoa_serial as _ks
            from consolesystem.web.auth import chu_phien, nguoi_hien_tai
            if not _ks.la_chu(ten[len("console-"):].rstrip(":"), chu_phien(nguoi_hien_tai())):
                return jsonify({"ok": False, "error": "Cổng console đang do người khác giữ hoặc bạn chưa mở cổng."}), 423
        ok, msg = send_keys(data.get("session", ""), data.get("keys", ""))
        return jsonify({"ok": ok, "error": msg}), (200 if ok else 400)

    return app
