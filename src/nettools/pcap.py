# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""
Console Pi Network Tools - PCAP Capture (netool.io Phan 8)

Bat goi tin bang tcpdump, uu tien ghi ra USB drive neu co cam, khong thi
ghi vao thu muc local. Cho phep xem lai bang tshark (convert sang text).
"""
from consolesystem.core import taisan as _taisan
from consolesystem.core.lienket import mo_moi, thu_muc_usb
import os
import re
import shutil
import signal
import stat
import subprocess
import time

from flask import request, render_template_string, send_file, abort

from . import nettools_bp
from ui import duongdan as _DD


def _cong_mac_dinh():
    """Cong mac dinh cho o chon - cong co day that cua may nay (xem
    ui/phancung.py). Truoc day viet cung "eth0" nen chi dung tren Pi."""
    from ui.phancung import cong_mac_dinh
    return cong_mac_dinh()


def _o_chon_cong(dang_chon=""):
    """Cac the <option> liet ke dung cac cong THAT dang co tren may."""
    from ui.phancung import o_chon_cong
    return o_chon_cong(dang_chon)

LOCAL_CAPTURE_DIR = _DD.DIR_CAPTURES
MAX_DURATION_SEC = 600  # 10 phut, chan runaway capture lam day dia
MIN_FREE_MB = 200
MAX_GOI_TEXT = 100000   # P2: chuyen sang van ban toi da chung nay goi (tep .txt khong phinh vo han)
MAX_FILE_MB = 200   # V5-3: vuot dung luong nay thi tu dung (khong day the nho du chua het gio)
MAU_CONG = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.:@-]{0,14}$")           # ten giao dien Linux (<= 15 ky tu), khong bat dau bang "-"
MAU_LOC = re.compile(r"^[A-Za-z0-9 .:/()!&|<>=\[\]_,+*%-]{0,200}$")      # cu phap BPF thong dung; khong co ky tu dac biet cua shell/nhay

# Trang thai capture dang chay (chi 1 phien tai 1 thoi diem cho don gian)
CAPTURE_STATE = {"proc": None, "pid": None, "file": None, "started": None}


def _ensure_local_dir():
    os.makedirs(LOCAL_CAPTURE_DIR, exist_ok=True)


def find_usb_capture_dir():
    """Neu co USB drive dang mount, tra ve thu muc tren do; khong thi None."""
    try:
        out = subprocess.run(
            ["lsblk", "-o", "NAME,TRAN,MOUNTPOINT", "-P"],
            capture_output=True, text=True, timeout=5
        ).stdout
    except Exception:
        return None

    for line in out.splitlines():
        fields = dict(
            kv.split("=", 1) for kv in line.replace('" ', '"\x00').split("\x00") if "=" in kv
        )
        tran = fields.get("TRAN", "").strip('"')
        mnt = fields.get("MOUNTPOINT", "").strip('"')
        if tran == "usb" and mnt:
            try:
                d = thu_muc_usb(mnt, "console-pi-captures")
                if d:
                    return d
            except Exception:
                continue
    return None


def get_capture_dir():
    return find_usb_capture_dir() or (_ensure_local_dir() or LOCAL_CAPTURE_DIR)


def _mo_thu_muc(d):
    """Giu thu muc capture bang descriptor: moi thao tac sau do di theo dung thu muc nay, khong tra lai duong dan."""
    if d == LOCAL_CAPTURE_DIR:
        d = os.path.realpath(d)          # thu muc trong may: quan tri co the tro sang dia khac
    return os.open(d, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)


def _mo_doc(dir_fd, ten):
    """Mo tep thuong de doc; None neu khong co, la lien ket hoac khong phai tep thuong."""
    try:
        fd = os.open(ten, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    except (OSError, ValueError):       # ValueError: ten co ky tu rong
        return None
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        return None
    return os.fdopen(fd, "rb")


def _bo_tep_rong(dir_fd, ten, ra):
    """tcpdump khong ghi duoc gi (bo loc sai, thieu tcpdump...): bo tep minh vua tao."""
    try:
        cua_minh = os.fstat(ra.fileno())
        if not cua_minh.st_size and os.stat(ten, dir_fd=dir_fd, follow_symlinks=False).st_ino == cua_minh.st_ino:
            os.remove(ten, dir_fd=dir_fd)
    except OSError:
        pass


def free_space_mb(path):
    try:
        usage = shutil.disk_usage(path)
        return usage.free // (1024 * 1024)
    except Exception:
        return 0


def is_capturing():
    proc = CAPTURE_STATE.get("proc")
    return proc is not None and proc.poll() is None


def start_capture(iface=None, bpf_filter="", duration=60):
    if iface is None:
        iface = _cong_mac_dinh()
    if is_capturing():
        return {"ok": False, "error": "Đã có 1 phiên capture đang chạy."}

    if not MAU_CONG.fullmatch(iface or ""):
        return {"ok": False, "error": "Tên cổng mạng không hợp lệ."}
    # C2 (2.2.2): CHI cong that cua may (day/WiFi). `lo`/`any`/so thu tu/nflog/usbmon... bat duoc phien va mat khau Super Admin di qua loopback giua nginx va Flask.
    from consolesystem.core.phancung import danh_sach_cong
    if iface not in {c["ten"] for c in danh_sach_cong()}:
        return {"ok": False, "error": "Chỉ được bắt gói trên cổng mạng thật của máy (dây hoặc WiFi), không bắt trên cổng nội bộ như lo/any hay cổng không có trong danh sách."}
    bpf_filter = (bpf_filter or "").strip()
    if not MAU_LOC.fullmatch(bpf_filter) or any(t.startswith("-") for t in bpf_filter.split()):      # them lop phong thu: khong token nao giong tuy chon
        return {"ok": False, "error": "Bộ lọc chứa ký tự không hợp lệ (chỉ nhận cú pháp BPF thông thường, tối đa 200 ký tự)."}
    try:
        duration = max(5, min(int(duration or 60), MAX_DURATION_SEC))
    except (TypeError, ValueError):
        return {"ok": False, "error": "Thời lượng không hợp lệ."}
    capture_dir = get_capture_dir()

    if free_space_mb(capture_dir) < MIN_FREE_MB:
        return {"ok": False, "error": f"Không đủ dung lượng trống ({capture_dir})."}

    fname = f"capture_{iface}_{time.strftime('%Y%m%d_%H%M%S')}.pcap"
    fpath = os.path.join(capture_dir, fname)

    cmd = ["tcpdump", "-i", iface, "-w", "-"]      # ghi vao tep ta mo san: tcpdump (root) khong tu mo duong dan tren USB
    if shutil.which("prlimit"):
        # P1: gioi han KICH THUOC TEP o nhan (RLIMIT_FSIZE): tcpdump bi dung dung o MAX_FILE_MB, ke ca link nhanh. (Khong dung -C/-W: -W doi ten tep thanh *.pcap0
        # lam hong danh sach/tai ve.) _auto_stop ben duoi chi la du phong khi may khong co prlimit.
        cmd = ["prlimit", "--fsize=%d" % (MAX_FILE_MB * 1024 * 1024)] + cmd
    if bpf_filter:
        cmd += ["--", bpf_filter]       # mot doi so sau "--": khong the chen tuy chon tcpdump (vd -z chay lenh, -w ghi tep khac)

    try:
        dir_fd = _mo_thu_muc(capture_dir)
        try:
            ra = mo_moi(fname, "xb", dir_fd)
        except OSError:
            os.close(dir_fd)
            raise
    except OSError as e:
        return {"ok": False, "error": f"Không ghi được vào {capture_dir}: {e.strerror}."}
    try:
        proc = subprocess.Popen(cmd, stdout=ra, stderr=subprocess.PIPE)
    except OSError as e:
        _bo_tep_rong(dir_fd, fname, ra)
        ra.close()
        os.close(dir_fd)
        return {"ok": False, "error": "Chưa cài tcpdump." if isinstance(e, FileNotFoundError) else f"Không chạy được tcpdump: {e.strerror}."}

    CAPTURE_STATE.update(proc=proc, pid=proc.pid, file=fpath, started=time.time())

    def _auto_stop():
        het = time.time() + duration
        while time.time() < het and CAPTURE_STATE.get("pid") == proc.pid and proc.poll() is None:
            try:
                if os.fstat(ra.fileno()).st_size > MAX_FILE_MB * 1024 * 1024:
                    break                                     # V5-3: gioi han kich thuoc tep
            except OSError:
                pass
            time.sleep(1)
        if CAPTURE_STATE.get("pid") == proc.pid and proc.poll() is None:
            stop_capture()
        if proc.poll() is not None:
            _bo_tep_rong(dir_fd, fname, ra)
        ra.close()
        os.close(dir_fd)

    import threading
    threading.Thread(target=_auto_stop, daemon=True).start()

    return {"ok": True, "file": fpath, "duration": duration}


def stop_capture():
    proc = CAPTURE_STATE.get("proc")
    if proc is None or proc.poll() is not None:
        return {"ok": False, "error": "Không có phiên capture nào đang chạy."}
    try:
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
    fpath = CAPTURE_STATE.get("file")
    CAPTURE_STATE.update(proc=None, pid=None)
    return {"ok": True, "file": fpath}


def list_captures():
    capture_dir = get_capture_dir()
    files, co = [], {}
    try:
        dir_fd = _mo_thu_muc(capture_dir)
    except OSError:
        return capture_dir, files
    try:
        with os.scandir(dir_fd) as muc:
            for m in muc:
                try:
                    if m.is_file(follow_symlinks=False):
                        co[m.name] = m.stat(follow_symlinks=False).st_size
                except OSError:
                    continue
    finally:
        os.close(dir_fd)
    for ten in sorted(co, reverse=True):
        if ten.endswith(".pcap") and not ten.startswith("."):
            files.append({"name": ten, "size_kb": co[ten] // 1024, "has_text": ten + ".txt" in co})
    return capture_dir, files


def convert_to_text(filename):
    capture_dir = get_capture_dir()
    if filename != os.path.basename(filename or "") or not (filename or "").endswith(".pcap"):
        return {"ok": False, "error": "File không hợp lệ."}          # chan "../" va duong dan tuyet doi
    try:
        dir_fd = _mo_thu_muc(capture_dir)
    except OSError:
        return {"ok": False, "error": "File không hợp lệ."}
    txt = filename + ".txt"
    try:
        vao = _mo_doc(dir_fd, filename)
        if vao is None:
            return {"ok": False, "error": "File không hợp lệ."}
        with vao, mo_moi(txt, "x", dir_fd) as f:             # ghi thang ra tep (khong giu ca ket qua trong bo nho)
            r = subprocess.run(["tshark", "-r", "-", "-c", str(MAX_GOI_TEXT), "-T", "text"], stdin=vao, stdout=f, stderr=subprocess.DEVNULL, timeout=60)
            hong = r.returncode and not os.fstat(f.fileno()).st_size    # tep bi cat o gioi han: tshark bao loi nhung van doc duoc phan dau
        if hong:
            os.remove(txt, dir_fd=dir_fd)
            return {"ok": False, "error": f"Không đọc được tệp bắt gói (tshark mã {r.returncode})."}
        return {"ok": True, "file": txt}
    except FileNotFoundError:
        return {"ok": False, "error": "Chưa cài tshark."}
    except Exception as e:
        return {"ok": False, "error": str(e)}
    finally:
        os.close(dir_fd)


PCAP_TEMPLATE = _taisan.doc("nettools/pcap.PCAP_TEMPLATE.html")


def _render(msg="", ok=True):
    capture_dir, files = list_captures()
    return render_template_string(
        PCAP_TEMPLATE, o_chon_cong=_o_chon_cong(), capture_dir=capture_dir, is_usb=("console-pi-captures" in capture_dir and capture_dir != LOCAL_CAPTURE_DIR),
        files=files, capturing=is_capturing(), current_file=CAPTURE_STATE.get("file"),
        msg=msg, ok=ok,
    )


@nettools_bp.route("/nettools/pcap")
def pcap_route():
    return _render()


@nettools_bp.route("/nettools/pcap/start", methods=["POST"])
def pcap_start_route():
    iface = request.form.get("iface") or _cong_mac_dinh()
    bpf_filter = (request.form.get("filter") or "").strip()
    duration = request.form.get("duration", 60)
    res = start_capture(iface=iface, bpf_filter=bpf_filter, duration=duration)
    if res["ok"]:
        return _render(msg=f"Đã bắt đầu capture: {res['file']} (tối đa {res['duration']} giây).", ok=True)
    return _render(msg=res["error"], ok=False)


@nettools_bp.route("/nettools/pcap/stop", methods=["POST"])
def pcap_stop_route():
    res = stop_capture()
    if res["ok"]:
        return _render(msg=f"Đã dừng capture: {res['file']}", ok=True)
    return _render(msg=res["error"], ok=False)


@nettools_bp.route("/nettools/pcap/convert", methods=["POST"])
def pcap_convert_route():
    filename = request.form.get("filename", "")
    res = convert_to_text(filename)
    if res["ok"]:
        return _render(msg=f"Đã chuyển đổi: {res['file']}", ok=True)
    return _render(msg=res["error"], ok=False)


@nettools_bp.route("/nettools/pcap/download/<path:filename>")
def pcap_download_route(filename):
    capture_dir = get_capture_dir()
    if filename != os.path.basename(filename):
        abort(404)
    try:
        dir_fd = _mo_thu_muc(capture_dir)
    except OSError:
        abort(404)
    try:
        f = _mo_doc(dir_fd, filename)
    finally:
        os.close(dir_fd)
    if f is None:
        abort(404)
    st = os.fstat(f.fileno())
    resp = send_file(f, as_attachment=True, download_name=filename, last_modified=st.st_mtime)     # phat tu tep da mo, khong mo lai theo ten
    resp.content_length = st.st_size
    return resp.make_conditional(request, accept_ranges=True, complete_length=st.st_size)


if __name__ == "__main__":
    import sys
    print("Capture dir:", get_capture_dir())
    print(start_capture(iface=sys.argv[1] if len(sys.argv) > 1 else _cong_mac_dinh(), duration=5))
    time.sleep(6)
    print("Files:", list_captures())
