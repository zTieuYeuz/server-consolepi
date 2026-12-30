# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""
Console Pi - Kho file cai dat (ISO / firmware / image).

Muc dich: mang theo bo cai OS, firmware switch, image router... de cam vao
laptop tai xuong ngay tai cho khi khong co internet.

Ba diem phai lam dung, khong thi Pi chet hoac day dia:
  1. GHI THEO LUONG ra dia, KHONG nap ca file vao RAM. Pi 4 co 4GB, mot file
     ISO 5GB nap vao RAM la het may.
  2. CHAN TRUOC khi sap day dia - the nho day co the lam hong he thong file.
  3. nginx phai nang client_max_body_size, mac dinh 64m thi ISO nao cung truot.

Uu tien ghi ra USB neu co cam (giong co che cua PCAP), vi the nho cua Pi be.
"""
from consolesystem.core.nhatky import bo_qua as _bo_qua
import sys as _sys
_sys.modules["ui.storage"] = _sys.modules[__name__]   # B2: ten cu tro toi chinh module nay ngay tu dau (vong import)
import hashlib
import os
import re
import shutil
import subprocess
import time

# Duong dan du lieu tap trung - xem ui/duongdan.py
from ui.duongdan import STORAGE_DIR as LOCAL_DIR
# Con lai duoi muc nay thi khong cho tai len nua
MIN_FREE_GB = 3

# Duoi file cho phep. Khong nhan .sh/.py/... de trang nay khong tro thanh
# cho nap ma tuy y len thiet bi.
ALLOWED_EXT = {".iso", ".img", ".bin", ".tar", ".gz", ".xz", ".zip", ".zst",
               ".pkg", ".ova", ".vmdk", ".qcow2", ".rom", ".fw", ".spa",
               ".conf", ".cfg", ".txt", ".pcap", ".pdf"}


def _usb_dir():
    """Thu muc tren USB dang cam, neu co."""
    try:
        out = subprocess.run(["lsblk", "-o", "TRAN,MOUNTPOINT", "-P"],
                             capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return None
    for line in out.splitlines():
        tran = re.search(r'TRAN="([^"]*)"', line)
        mnt = re.search(r'MOUNTPOINT="([^"]*)"', line)
        if tran and mnt and tran.group(1) == "usb" and mnt.group(1):
            d = os.path.join(mnt.group(1), "console-pi-storage")
            try:
                os.makedirs(d, exist_ok=True)
                # USB co the dat san lien ket tro ve /etc...; dich vu chay root nen khong di theo.
                if os.path.realpath(d) == os.path.join(os.path.realpath(mnt.group(1)), "console-pi-storage"):
                    return d
            except OSError:
                continue
    return None


def storage_dir():
    d = _usb_dir()
    if d:
        return d, True
    os.makedirs(LOCAL_DIR, exist_ok=True)
    return LOCAL_DIR, False


def disk_stats(path):
    """(da_dung_GB, tong_GB, con_lai_GB, phan_tram)"""
    try:
        u = shutil.disk_usage(path)
        g = 1024 ** 3
        return u.used // g, u.total // g, u.free // g, round(u.used * 100 / u.total)
    except Exception:
        return 0, 0, 0, 0


def safe_name(name):
    """
    Chi giu ten file tran, bo moi thanh phan duong dan. Chan ca '..' lan
    duong dan tuyet doi - khong thi nguoi ta ghi de duoc file he thong.
    """
    name = os.path.basename(name or "").strip()
    name = re.sub(r"[^A-Za-z0-9._+ -]", "_", name)
    name = name.lstrip(".")          # khong cho file an
    return name[:150]


def ext_ok(name):
    return os.path.splitext(name)[1].lower() in ALLOWED_EXT


def list_files():
    d, on_usb = storage_dir()
    out = []
    try:
        for n in sorted(os.listdir(d)):
            p = os.path.join(d, n)
            if os.path.islink(p) or not os.path.isfile(p) or n.endswith(".sha256"):
                continue
            st = os.stat(p)
            sha = ""
            sp = p + ".sha256"
            if os.path.exists(sp) and not os.path.islink(sp):
                try:
                    sha = open(sp).read().split()[0][:16]
                except Exception as _loi:
                    _bo_qua(_loi)
            out.append({"name": n, "size": st.st_size,
                        "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime)),
                        "sha": sha})
    except OSError:
        pass
    return d, on_usb, out


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024.0
    return f"{n:.1f} GB"


def _mo_moi(path, mode):
    """Bo muc cu (ke ca lien ket) roi tao moi bang O_EXCL: khong bao gio ghi xuyen qua lien ket."""
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    return open(path, mode)


def save_upload(fileobj):
    """
    Ghi theo tung khoi 1MB ra dia. Vua khong ton RAM, vua kiem tra dung luong
    trong LUC ghi - file 8GB gui len o nua duong het cho thi phai dung ngay,
    khong doi den cuoi.
    """
    d, _ = storage_dir()
    name = safe_name(getattr(fileobj, "filename", ""))
    if not name:
        return False, "Chưa chọn file."
    if not ext_ok(name):
        return False, (f"Không nhận đuôi file này. Cho phép: "
                       f"{', '.join(sorted(ALLOWED_EXT))}")

    _, _, free_gb, _ = disk_stats(d)
    if free_gb < MIN_FREE_GB:
        return False, (f"Chỉ còn {free_gb} GB trống - cần ít nhất {MIN_FREE_GB} GB. "
                       "Xóa bớt file hoặc cắm USB.")

    dest = os.path.join(d, name)
    if os.path.exists(dest):
        stem, ext = os.path.splitext(name)
        name = f"{stem}_{time.strftime('%H%M%S')}{ext}"
        dest = os.path.join(d, name)

    tmp = dest + ".part"
    sha = hashlib.sha256()
    written = 0
    try:
        with _mo_moi(tmp, "xb") as f:
            while True:
                chunk = fileobj.read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                sha.update(chunk)
                written += len(chunk)
                # Kiem tra moi 200MB, khong phai moi khoi (goi statvfs ton kem)
                if written % (200 * 1024 * 1024) < 1024 * 1024:
                    if disk_stats(d)[2] < 1:
                        raise OSError("Hết dung lượng trong lúc đang ghi")
        os.replace(tmp, dest)
    except Exception as e:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False, f"Lỗi khi lưu: {e}"

    try:
        with _mo_moi(dest + ".sha256", "x") as f:
            f.write(f"{sha.hexdigest()}  {name}\n")
    except OSError:
        pass
    return True, f"Đã lưu {name} ({human_size(written)}). SHA256: {sha.hexdigest()[:16]}..."


def delete_file(name):
    d, _ = storage_dir()
    name = safe_name(name)
    p = os.path.join(d, name)
    # Kiem tra lai sau khi giai duong dan that - chan moi kieu vuot thu muc
    if not name or os.path.realpath(p) != os.path.join(os.path.realpath(d), name):
        return False, "Tên file không hợp lệ."
    if not os.path.isfile(p):
        return False, "Không tìm thấy file."
    try:
        os.remove(p)
        if os.path.exists(p + ".sha256"):
            os.remove(p + ".sha256")
    except OSError as e:
        return False, f"Không xóa được: {e}"
    return True, f"Đã xóa {name}."


# =============================================================== giao dien web
def register_storage(app):
    from flask import request, send_from_directory, abort, jsonify
    from ui.layout import render_page
    from ui.home import _esc

    def page(msg="", ok=True):
        d, on_usb, files = list_files()
        used, total, free, pct = disk_stats(d)

        msg_html = f'<div class="msg {"ok" if ok else "err"}">{_esc(msg)}</div>' if msg else ""

        bar_color = "var(--xanh)" if pct < 75 else ("var(--vang)" if pct < 90 else "var(--do)")
        noi_luu = (f"USB đang cắm &mdash; <code>{_esc(d)}</code>" if on_usb
                   else f"Thẻ nhớ của Pi &mdash; <code>{_esc(d)}</code>"
                        " <span style='color:#8b93a1;'>(cắm USB vào sẽ tự chuyển sang ghi ra USB)</span>")

        rows = ""
        for f in files:
            rows += f"""
            <tr>
              <td><strong>{_esc(f['name'])}</strong>
                  {f'<br><small style="color:#8b93a1;">SHA256 {_esc(f["sha"])}...</small>' if f['sha'] else ''}</td>
              <td>{human_size(f['size'])}</td>
              <td style="color:#8b93a1;">{f['mtime']}</td>
              <td>
                <a class="btn small" href="/storage/tai/{_esc(f['name'])}">Tải về</a>
                <form method="POST" action="/storage/xoa" style="display:inline;"
                      onsubmit="return confirm(this.dataset.hoi);" data-hoi="Xóa {_esc(f['name'])}?">
                  <input type="hidden" name="name" value="{_esc(f['name'])}">
                  <button type="submit" class="red small">Xóa</button>
                </form>
              </td>
            </tr>"""

        du_cho = free >= MIN_FREE_GB
        upload_html = """
        <form method="POST" action="/storage/len" enctype="multipart/form-data" id="form-len">
          <label>Chọn file (ISO, IMG, firmware, cấu hình...)</label>
          <input type="file" name="file" id="o-file-len" required>
          <div class="row" style="margin-top:13px;">
            <button type="submit" id="nut-len">⬆ Tải lên</button>
            <span style="color:#8b93a1;font-size:13px;margin-left:10px;" id="goi-y-len">
              File lớn mất vài phút. Có thanh tiến độ bên dưới, đừng đóng trang cho đến khi xong.</span>
          </div>
          <div id="khung-len" hidden style="margin-top:14px;">
            <div style="display:flex;justify-content:space-between;gap:10px;font-size:14px;">
              <strong id="ten-len"></strong><span id="pt-len" style="font-family:monospace;">0%</span></div>
            <div style="background:#0B0E14;border:1px solid #1F2733;border-radius:6px;height:14px;overflow:hidden;margin:7px 0;">
              <div id="thanh-len" style="height:100%;width:0%;background:#38BDF8;transition:width .3s;"></div></div>
            <div id="chu-len" style="color:#8A94A6;font-size:13px;"></div>
            <button type="button" class="gray small" id="nut-huy-len" style="margin-top:8px;">Huỷ tải lên</button>
          </div>
        </form>
        <script>
        (function() {
          var f = document.getElementById('form-len'), o = document.getElementById('o-file-len');
          var khung = document.getElementById('khung-len'), xhr = null, dang = false;
          function co(n) { var d = ['B','KB','MB','GB'], i = 0; while (n >= 1024 && i < 3) { n /= 1024; i++; }
            return (i < 2 ? n.toFixed(0) : n.toFixed(1)) + ' ' + d[i]; }
          function gio(g) { g = Math.max(1, Math.round(g)); if (g < 60) return g + ' giây';
            var m = Math.floor(g / 60); return m + ' phút ' + (g % 60) + ' giây'; }
          try {
            var tb = sessionStorage.getItem('kho_len_tb');
            if (tb) { sessionStorage.removeItem('kho_len_tb'); tb = JSON.parse(tb);
              var d = document.createElement('div'); d.className = 'msg ' + (tb.ok ? 'ok' : 'err'); d.textContent = tb.msg;
              f.closest('.card').parentNode.insertBefore(d, f.closest('.card').previousElementSibling || f.closest('.card')); }
          } catch (e) {}
          window.addEventListener('beforeunload', function(e) { if (dang) { e.preventDefault(); e.returnValue = ''; } });
          document.getElementById('nut-huy-len').addEventListener('click', function() {
            if (xhr && confirm('Huỷ tải lên? File đang tải dở sẽ bị xoá.')) xhr.abort(); });
          f.addEventListener('submit', function(e) {
            e.preventDefault(); e.stopImmediatePropagation();
            var file = o.files[0]; if (!file || dang) return;
            var fd = new FormData(); fd.append('file', file);
            xhr = new XMLHttpRequest(); xhr.open('POST', '/storage/len');
            xhr.setRequestHeader('X-Requested-With', 'xhr'); xhr.responseType = 'json';
            var t0 = Date.now(), ten = document.getElementById('ten-len'), thanh = document.getElementById('thanh-len'),
                pt = document.getElementById('pt-len'), chu = document.getElementById('chu-len');
            ten.textContent = file.name; khung.hidden = false; dang = true;
            document.getElementById('nut-len').disabled = true; o.disabled = true;
            xhr.upload.onprogress = function(ev) {
              if (!ev.lengthComputable) return;
              var p = 100 * ev.loaded / ev.total, g = (Date.now() - t0) / 1000, toc = g > 0.5 ? ev.loaded / g : 0;
              thanh.style.width = p + '%'; pt.textContent = p.toFixed(0) + '%';
              chu.textContent = co(ev.loaded) + ' / ' + co(ev.total) + (toc ? ' · ' + co(toc) + '/s' : '')
                + (toc && ev.total > ev.loaded ? ' · còn khoảng ' + gio((ev.total - ev.loaded) / toc) : '');
            };
            xhr.upload.onload = function() {
              thanh.style.width = '100%'; pt.textContent = '100%';
              chu.textContent = 'Đã gửi xong, máy đang ghi file và tính SHA-256... (file lớn có thể mất thêm ít phút)';
              document.getElementById('nut-huy-len').hidden = true;
            };
            function xong(ok, msg) {
              dang = false;
              try { sessionStorage.setItem('kho_len_tb', JSON.stringify({ok: ok, msg: msg})); } catch (e) {}
              location.href = '/storage';
            }
            xhr.onload = function() {
              var r = xhr.response;
              if (r && typeof r.ok !== 'undefined') xong(r.ok, r.msg);
              else xong(false, 'Máy chủ trả về lỗi ' + xhr.status + ' (file quá lớn hoặc hết dung lượng?).');
            };
            xhr.onerror = function() { xong(false, 'Mất kết nối khi tải lên. Kiểm tra mạng rồi thử lại.'); };
            xhr.onabort = function() { xong(false, 'Đã huỷ tải lên.'); };
            xhr.send(fd);
          }, true);
        })();
        </script>""" if du_cho else f"""
        <div class="msg err">Chỉ còn {free} GB trống. Xóa bớt file hoặc cắm USB
        trước khi tải thêm (cần ít nhất {MIN_FREE_GB} GB để hệ thống chạy an toàn).</div>"""

        body = f"""
        {msg_html}
        <div class="card">
          <h3>Nơi đang lưu</h3>
          <p style="margin:0 0 11px;">{noi_luu}</p>
          <div style="background:#20242c;border-radius:5px;height:19px;overflow:hidden;max-width:520px;">
            <div style="background:{bar_color};height:100%;width:{pct}%;"></div>
          </div>
          <p style="color:#8b93a1;font-size:13px;margin:7px 0 0;">
            Đã dùng {used} GB / {total} GB &nbsp;&middot;&nbsp; còn trống <strong>{free} GB</strong></p>
        </div>

        <h2>Tải file lên</h2>
        <div class="card">{upload_html}</div>

        <h2>File đang có ({len(files)})</h2>
        <table>
          <tr><th>Tên file</th><th style="width:110px;">Kích thước</th>
              <th style="width:140px;">Ngày lưu</th><th style="width:170px;">Thao tác</th></tr>
          {rows}
        </table>
        {'<p style="color:#8b93a1;">Chưa có file nào. Tải bộ cài OS, firmware switch, hay file cấu hình lên để mang theo dùng khi không có internet.</p>' if not files else ''}"""

        return render_page(body, active="/storage", title="Kho file",
                           subtitle="Mang theo bộ cài OS, firmware, cấu hình")

    @app.route("/storage")
    def storage_page():
        return page()

    @app.route("/storage/len", methods=["POST"])
    def storage_upload():
        f = request.files.get("file")
        xhr = request.headers.get("X-Requested-With") == "xhr"
        if not f:
            return jsonify(ok=False, msg="Chưa chọn file.") if xhr else page(msg="Chưa chọn file.", ok=False)
        ok_u, msg = save_upload(f)
        if xhr:
            return jsonify(ok=ok_u, msg=msg)
        return page(msg=msg, ok=ok_u)

    @app.route("/storage/xoa", methods=["POST"])
    def storage_delete():
        ok_d, msg = delete_file(request.form.get("name", ""))
        return page(msg=msg, ok=ok_d)

    @app.route("/storage/tai/<path:name>")
    def storage_download(name):
        d, _ = storage_dir()
        n = safe_name(name)
        if not n or os.path.realpath(os.path.join(d, n)) != os.path.join(os.path.realpath(d), n):
            abort(404)
        if not os.path.isfile(os.path.join(d, n)):
            abort(404)
        return send_from_directory(d, n, as_attachment=True)
