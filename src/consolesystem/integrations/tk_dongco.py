# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""
Trien khai phan mem - DONG CO CHAY (WinRM) + BO LAP LICH.

Moi "kich ban" = danh sach BUOC (cai phan mem, ung dung nhieu file, script, WinGet, bat/tat/khoi dong lai, kiem tra
bao mat) chay tuan tu tren tung MAY (tu nhom may / may le), theo LICH hoac chay ngay. Bam "Chay" la KICH HOAT: kich ban
duoc ghi nho va tu chay lai theo lich cho den khi bam "Dung" (ke ca khi dich vu khoi dong lai - trang thai luu o dia).
Moi may thu toi da 3 lan, cach nhau 5 phut (may tat/mat mang hoac buoc cai bi loi); qua 3 lan thi may do la 'Khong thanh cong'.

KENH: WinRM (PowerShell Remoting, Microsoft ho tro chinh thuc) bang thu vien pypsrp trong venv rieng
(/opt/console-pi-venv/winrm, xem tools/cai-winrm.sh). File lon (Office...) KHONG day qua WinRM (rat cham): may dich
tu TAI tu Console System qua duong dan 1 lan (token ngau nhien, het han sau 2 gio, chi cho may trong mang noi bo).

MAT KHAU: lay tu kho tai khoan ma hoa (tk_dulieu), chi nam trong RAM luc dang chay, khong ghi log.
"""
from consolesystem.core.nhatky import bo_qua as _bo_qua
import sys as _sys
from consolesystem.core.token_tai import _TOKEN, tao_token, tra_token  # noqa: F401  (B3)
_sys.modules["ui.tk_dongco"] = _sys.modules[__name__]   # B2: ten cu tro toi chinh module nay ngay tu dau (vong import)
import glob
import json
import os
import re
import shutil
import socket
import sys
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from ui import tk_dulieu as DL
from consolesystem.core import duongdan as _DD
from consolesystem.core import magic_packet as _MP
from consolesystem.integrations import rustdesk_may_chu as RD

TOI_DA_SONG_SONG = 10
CONG_TAI = int(os.environ.get("TK_CONG_TAI", "80"))      # cong Console System phuc vu file (nginx 80)
THU_LAI_MAY_TAT = 300                                     # may tat / mat mang: thu lai moi 5 phut
THU_LAI_LOI_BUOC = 300                                    # buoc cai loi: thu lai sau 5 phut (toi da 3 lan)
TOI_DA_THU = 3
CUA_SO_BU = 6 * 3600                                      # bo lo gio hen toi da 6 gio van chay bu
_EX = ThreadPoolExecutor(max_workers=TOI_DA_SONG_SONG)
_KHOA = threading.RLock()
_DANG = set()                                             # (kb_id, ip) dang chay
_ZIP = {}                                                 # ung dung -> (chu ky, duong zip)
_BO_LAP_DA_CHAY = False


# ----------------------------------------------------------------- pypsrp (venv rieng)
def them_venv_vao_path():
    for g in glob.glob("/opt/console-pi-venv/winrm/lib/python3.*/site-packages"):
        if g not in sys.path:
            sys.path.append(g)     # cuoi: thu vien he thong (cryptography, textfsm...) thang ban trong venv
    try:
        import pypsrp  # noqa: F401
        return True
    except ImportError:
        return False


def co_san():
    return them_venv_vao_path()


# ----------------------------------------------------------------- phuc vu file cho may dich (token 1 lan)
def ip_pi_toi(ip_may):
    """Dia chi cua Console System nhin tu may dich (card nao di toi may do)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((ip_may, 9))
        return s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()






def _noi_bo(addr):
    import ipaddress
    try:
        a = ipaddress.ip_address(addr)
        return a.is_private or a.is_loopback
    except ValueError:
        return False


def url_tai(ip_may, duong):
    pi = ip_pi_toi(ip_may)
    if not pi:
        raise RuntimeError("Không xác định được địa chỉ Console System để máy đích tải file.")
    tok = tao_token(duong)
    cong = "" if CONG_TAI == 80 else f":{CONG_TAI}"
    return f"http://{pi}{cong}/tk/tai/{tok}/{os.path.basename(duong)}"


# ----------------------------------------------------------------- may dich
class LoiKetNoi(Exception):
    """Khong vao duoc may (tat, mat mang, WinRM chua bat, sai tai khoan) - se thu lai ve sau."""


def _ket_noi(ip, user, mat_khau):
    if not them_venv_vao_path():
        raise LoiKetNoi("Chưa cài thư viện WinRM (chạy: sudo bash /opt/console-pi/tools/cai-winrm.sh).")
    from pypsrp.client import Client
    return Client(ip, username=user, password=mat_khau, ssl=False, auth="ntlm",
                  cert_validation=False, connection_timeout=12, read_timeout_sec=3600)


from consolesystem.core.chuoi_ps import ps_chuoi as _q  # noqa: E402


def _loi_dep(e, mat_khau=""):
    th = str(e)
    if mat_khau and mat_khau in th:
        th = th.replace(mat_khau, "***")
    tl = th.lower()
    if "401" in tl or "access is denied" in tl or "credentials were rejected" in tl or "failed to authenticate" in tl or "authentication" in tl:
        return "Sai tài khoản/mật khẩu hoặc tài khoản không phải quản trị viên trên máy đó."
    if any(k in tl for k in ("actively refused", "connection refused", "timed out", "max retries", "failed to establish",
                             "no route to host", "winrmtransport", "name or service not known", "unreachable")):
        return "Không kết nối được WinRM: máy đang tắt, mất mạng, chưa bật WinRM hoặc tường lửa chặn cổng 5985."
    return th[:300]


def _chay_ps(c, script):
    out, streams, loi = c.execute_ps(script)
    err = "; ".join(str(e) for e in streams.error)[:500] if loi else ""
    return out or "", err


def _tai_ve_may(c, ip, duong_local, dich):
    """May dich tu tai file ve `dich`. File nho (<30 MB) ma tai loi thi day thang qua WinRM."""
    if getattr(c, "loai", "") == "agent":      # agent: day thang qua kenh agent (may co the khong toi duoc Console System bang HTTP)
        _chay_ps(c, f"New-Item -ItemType Directory -Force (Split-Path {_q(dich)}) | Out-Null")
        c.copy(duong_local, dich)
        return
    try:
        url = url_tai(ip, duong_local)
        out, err = _chay_ps(c, "$ProgressPreference='SilentlyContinue'; "
                               f"New-Item -ItemType Directory -Force (Split-Path {_q(dich)}) | Out-Null; "
                               f"Invoke-WebRequest -UseBasicParsing -Uri {_q(url)} -OutFile {_q(dich)}; "
                               f"if (Test-Path {_q(dich)}) {{ 'TAI_OK' }}")
        if "TAI_OK" in out:
            return
    except LoiKetNoi:
        raise
    except Exception as _loi:
        _bo_qua(_loi)
    if os.path.getsize(duong_local) < 30 * 1024 * 1024:
        _chay_ps(c, f"New-Item -ItemType Directory -Force (Split-Path {_q(dich)}) | Out-Null")
        c.copy(duong_local, dich)
        return
    raise RuntimeError("Máy đích không tải được file từ Console System (tường lửa chặn?) và file quá lớn để đẩy qua WinRM.")


_CAI_BANG = threading.local()       # .tk = (user, mk) khi kich ban Agent chon "cai bang tai khoan" (Run As User kieu Endpoint Central)


def _chay_bang_tai_khoan(c, tep, doi_so, don, user, mk):
    """Chay file bang tai khoan rieng qua Scheduled Task (agent chay SYSTEM). Mat khau day thanh file tam, doc xong xoa ngay
    (khong nam trong noi dung script de khong lot vao nhat ky PowerShell / dong lenh tien trinh)."""
    d = don or _dir_tep("runas")
    tam = os.path.join(DL.DIR, "cache", "rp-" + uuid.uuid4().hex)
    os.makedirs(os.path.dirname(tam), exist_ok=True)
    try:
        with os.fdopen(os.open(tam, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            f.write(mk)
        _chay_ps(c, f"New-Item -ItemType Directory -Force {_q(d)} | Out-Null")
        c.copy(tam, d + "\\p.txt")
    finally:
        try:
            os.remove(tam)
        except OSError:
            pass
    tham = f" -Argument {_q(doi_so)}" if (doi_so or "").strip() else ""
    out, err = _chay_ps(c, f"""$d = {_q(d)}; $pf = Join-Path $d 'p.txt'
$p = (Get-Content -Raw -LiteralPath $pf).TrimEnd("`r", "`n"); Remove-Item -Force -LiteralPath $pf
$u = {_q(user)}; if ($u -notmatch '[\\\\@]') {{ $u = "$env:COMPUTERNAME\\$u" }}
$n = 'cs-tk-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
try {{
  $a = New-ScheduledTaskAction -Execute {_q(tep)}{tham}
  Register-ScheduledTask -TaskName $n -Action $a -User $u -Password $p -RunLevel Highest -Force | Out-Null
  $p = $null; $t0 = Get-Date; Start-ScheduledTask -TaskName $n; $het = $t0.AddHours(1)
  do {{ Start-Sleep 2; $i = Get-ScheduledTaskInfo -TaskName $n; $s = (Get-ScheduledTask -TaskName $n).State }}
  while ((Get-Date) -lt $het -and ($s -eq 'Running' -or $i.LastRunTime -lt $t0.AddSeconds(-5)))
  "MA_THOAT=$($i.LastTaskResult)"
}} catch {{ 'LOI_RUNAS=' + $_.Exception.Message }}
finally {{ Unregister-ScheduledTask -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue; $p = $null
  {"Remove-Item -Recurse -Force $d -ErrorAction SilentlyContinue" if don else ""} }}""")
    m = re.search(r"LOI_RUNAS=(.*)", out or "")
    if m:
        tb = m.group(1).strip()
        if re.search(r"password|mật khẩu|2147943726|0x8007052E", tb, re.I):
            tb = "Sai tên hoặc mật khẩu của tài khoản cài (" + user + ")."
        return None, tb
    m = re.search(r"MA_THOAT=(-?\d+)", out or "")
    return (int(m.group(1)) if m else None), err


def _chay_tien_trinh(c, tep, doi_so, don=""):
    """Chay 1 file/lenh va cho xong, tra ve (ma_thoat, loi_ps)."""
    tk = getattr(_CAI_BANG, "tk", None)
    if tk:
        return _chay_bang_tai_khoan(c, tep, doi_so, don, tk[0], tk[1])
    tham = f" -ArgumentList {_q(doi_so)}" if (doi_so or "").strip() else ""
    out, err = _chay_ps(c, f"$p = Start-Process -FilePath {_q(tep)}{tham} -Wait -PassThru -WindowStyle Hidden; "
                           + (f"Remove-Item -Recurse -Force {_q(don)} -ErrorAction SilentlyContinue; " if don else "")
                           + '"MA_THOAT=$($p.ExitCode)"')
    m = re.search(r"MA_THOAT=(-?\d+)", out)
    return (int(m.group(1)) if m else None), err


def _ket_qua_ma(ma, err, ten):
    if err and ma is None:
        return False, f"{ten}: {err}"
    if ma in (0, 3010, 1641):
        return True, f"{ten}: xong (mã thoát {ma})" + (", cần khởi động lại máy" if ma in (3010, 1641) else "")
    return False, f"{ten}: mã thoát {ma if ma is not None else '?'} {err}".strip()


def _dir_tep(ten):
    return "C:\\Windows\\Temp\\cs-tk-" + uuid.uuid4().hex[:8]


# ----------------------------------------------------------------- tung loai buoc
def _b_phanmem(c, ip, b, may):
    from ui import deployos as D
    ten = os.path.basename(b["ref"])
    RD.don_msi_cu()
    if RD.la_msi_cu(ten):
        return False, f"{ten} là gói RustDesk cũ chưa đạt kiểm (có thể còn mật khẩu), Console System từ chối triển khai. Tạo lại gói ở trang RustDesk."
    duong = os.path.join(_DD.APPS_DIR, ten)
    if not os.path.isfile(duong):
        return False, f"Không còn file phần mềm {ten} trong Tài nguyên máy."
    meta = D.doc_thongtin_app()
    if RD.la_bo_cai_rustdesk(ten) and not (meta.get(ten) or "").strip():
        # Bo cai RustDesk trong Tai nguyen: cai bang chinh file nay (kiem SHA-256) va dien san May chu ID / chuyen tiep / Key cua Console System
        return _b_rustdesk(c, ip, b, may, url=url_tai(ip, duong), sha=RD.sha256_tep(duong))
    doi = (meta.get(ten) or "").strip() or D.tham_so_mac_dinh_app(ten)
    doi_msi = doi or "/qn /norestart"
    if ten.lower().endswith(".msi"):
        # MSI agent tao o Quan ly may tram co passkey: tu dien PASSKEY neu da luu; neu chua thi bao ro thay vi loi 1603 kho hieu
        from ui import uem_agent_goi as UG
        g = UG.tim_theo_file(duong)
        if g and g.get("co_passkey") and "passkey=" not in doi_msi.lower():
            pk = UG.passkey_trien_khai(g)
            if not pk:
                return False, (f"{ten} là gói agent có passkey nhưng Console System chưa lưu passkey này cho Triển khai phần mềm. "
                               "Vào Quản lý máy trạm, Quản trị, Agent, bấm \"Lưu passkey cho triển khai\" ở gói này rồi chạy lại.")
            doi_msi += f' PASSKEY="{pk}"'
    if ten == RD.TEN_MSI and "rdmk=" not in doi_msi.lower():
        # Goi RustDesk cua Console khong chua mat khau (MSI nam o C:\Windows\Installer, ai cung doc duoc): mat khau chung chi di vao luc cai
        if not RD.mk_chung():
            return False, f"{ten} cần mật khẩu chung RustDesk: chưa đặt ở trang RustDesk, bước 2."
        doi_msi += f' RDMK="{RD.mk_chung()}"'
    d = _dir_tep(ten)
    dich = d + "\\" + ten
    _tai_ve_may(c, ip, duong, dich)
    if ten.lower().endswith(".msi"):
        ma, err = _chay_tien_trinh(c, "msiexec.exe", f'/i "{dich}" {doi_msi}', d)
    else:
        ma, err = _chay_tien_trinh(c, dich, doi, d)
    ok, tb = _ket_qua_ma(ma, err, ten)
    if ok and ten == RD.TEN_MSI:                # goi RustDesk cua trang RustDesk: ghi ID de tab Ho tro tu xa ket noi duoc
        out, _e = _chay_ps(c, "& (Join-Path $env:ProgramFiles 'RustDesk\\rustdesk.exe') --get-id | Out-String")
        ma_id = re.search(r"\b(\d{6,12})\b", out or "")
        if ma_id:
            RD.ghi_may(may.get("id", ""), ma_id.group(1))
            tb += f", ID RustDesk {ma_id.group(1)}"
    return ok, tb


def danh_sach_kho():
    """Phan mem (.exe/.msi) trong Tai nguyen may, kem tham so cai im lang."""
    from ui import deployos as D
    RD.don_msi_cu()
    return [{"ten": a["ten"], "tham_so": (a.get("tham_so") or D.tham_so_mac_dinh_app(a["ten"]) or "")} for a in D.danh_sach_app()]


def danh_sach_script():
    """Script (.ps1/.bat/.cmd) trong Tai nguyen may: [ten]."""
    from ui import deployos as D
    return [x["ten"] for x in D._liet_ke(_DD.SCRIPTS_DIR, _DD.EXT_SCRIPT)]


def danh_sach_ungdung():
    """Ung dung nhieu file (bo cai kem goi, tai tu kho ve Tai nguyen may) de chon lam buoc cai: [{id, ten_hien_thi, so_file, kich_thuoc, lenh_cai}]."""
    from ui import deployos as D
    return D.danh_sach_ungdung()


def cai_tu_kho(c, ip, ten, may):
    """Cai 1 phan mem trong kho len may (c: client WinRM hoac agent). (ok, thong bao)"""
    return _b_phanmem(c, ip, {"ref": ten}, may)


def cai_ungdung(c, ip, ung_id, ten, may):
    """Cai 1 ung dung nhieu file (dot cai tu kho) len may. (ok, thong bao)"""
    return _b_ungdung(c, ip, {"ref": ung_id, "ten": ten}, may)


def _chu_ky_thu_muc(p):
    tong, moi = 0, 0
    for goc, _d, fs in os.walk(p):
        for f in fs:
            try:
                st = os.stat(os.path.join(goc, f))
                tong += st.st_size
                moi = max(moi, int(st.st_mtime))
            except OSError:
                pass
    return f"{tong}-{moi}"


def _zip_ungdung(ung_id, thu_muc):
    with _KHOA:
        cs = _chu_ky_thu_muc(thu_muc)
        c = _ZIP.get(ung_id)
        if c and c[0] == cs and os.path.isfile(c[1]):
            return c[1]
        os.makedirs(os.path.join(DL.DIR, "cache"), exist_ok=True)
        duong = os.path.join(DL.DIR, "cache", f"{ung_id}.zip")
        with zipfile.ZipFile(duong, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
            for goc, _d, fs in os.walk(thu_muc):
                for f in fs:
                    if goc == thu_muc and f == "_thongtin.json":
                        continue
                    p = os.path.join(goc, f)
                    z.write(p, os.path.relpath(p, thu_muc))
        _ZIP[ung_id] = (cs, duong)
        return duong


def _b_ungdung(c, ip, b, may):
    from ui import deployos as D
    u = D.lay_ungdung(b["ref"])
    if not u:
        return False, f"Không còn ứng dụng '{b.get('ten') or b['ref']}' trong Tài nguyên máy."
    if not (u.get("lenh_cai") or "").strip():
        return False, "Ứng dụng chưa có dòng lệnh cài đặt (điền  ở Tài nguyên máy, Ứng dụng nhiều file)."
    z = _zip_ungdung(u["id"], os.path.join(_DD.UNGDUNG_DIR, u["id"]))
    d = _dir_tep(u["id"])
    _tai_ve_may(c, ip, z, d + "\\ungdung.zip")
    _chay_ps(c, f"Expand-Archive -Force -Path {_q(d + chr(92) + 'ungdung.zip')} -DestinationPath {_q(d + chr(92) + 'src')}; "
                f"Remove-Item -Force {_q(d + chr(92) + 'ungdung.zip')}")
    lenh = u["lenh_cai"].strip()
    ma, err = _chay_tien_trinh(c, "cmd.exe", f'/c cd /d "{d}\\src" && {lenh}', d)
    return _ket_qua_ma(ma, err, u.get("ten_hien_thi") or u["id"])


def _b_script(c, ip, b, may):
    from ui import deployos as D
    ten = os.path.basename(b["ref"])
    duong = os.path.join(_DD.SCRIPTS_DIR, ten)
    if not os.path.isfile(duong):
        return False, f"Không còn script {ten} trong Tài nguyên máy."
    if ten.lower().endswith(".ps1"):
        with open(duong, encoding="utf-8-sig", errors="replace") as f:
            out, err = _chay_ps(c, f.read())
        if err:
            return False, f"{ten}: lỗi: {err}"
        ma = re.search(r"RUSTDESK_ID=(\d{6,12})", out)
        if ma:                                  # file cai RustDesk (trang RustDesk luu vao kho): ghi ID de tab Ho tro tu xa ket noi duoc
            RD.ghi_may(may.get("id", ""), ma.group(1))
            return True, f"{ten}: chạy xong, ID RustDesk {ma.group(1)}."
        return True, f"{ten}: chạy xong. {out.strip()[:300]}".strip()
    d = _dir_tep(ten)
    dich = d + "\\" + ten
    _tai_ve_may(c, ip, duong, dich)
    ma, err = _chay_tien_trinh(c, "cmd.exe", f'/c "{dich}"', d)
    return _ket_qua_ma(ma, err, ten)


def _b_winget(c, ip, b, may):
    id_ = (b.get("ref") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9._+-]{2,100}", id_):
        return False, f"Mã WinGet không hợp lệ: {id_}"
    out, err = _chay_ps(c, (
        "$ProgressPreference='SilentlyContinue'; "
        "$w = Get-ChildItem \"$env:ProgramFiles\\WindowsApps\\Microsoft.DesktopAppInstaller_*__8wekyb3d8bbwe\\winget.exe\" "
        "-ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1 -ExpandProperty FullName; "
        "if (-not $w) { $g = Get-Command winget -ErrorAction SilentlyContinue; if ($g) { $w = $g.Source } }; "
        "if (-not $w) { 'KHONG_CO_WINGET'; return }; "
        f"$o = & $w install --id {id_} -e --scope machine --silent --accept-package-agreements --accept-source-agreements "
        "--disable-interactivity 2>&1 | Out-String; $o.Substring([Math]::Max(0,$o.Length-600)); \"MA_THOAT=$LASTEXITCODE\""))
    if "KHONG_CO_WINGET" in out:
        return False, "Máy này chưa có WinGet (App Installer). Windows 11 và Windows 10 bản mới thường có sẵn."
    m = re.search(r"MA_THOAT=(-?\d+)", out)
    ma = int(m.group(1)) if m else None
    if ma == 0:
        return True, f"WinGet {id_}: cài xong."
    if ma in (-1978335189, 2316632107):
        return True, f"WinGet {id_}: máy đã có bản mới nhất."
    return False, f"WinGet {id_}: mã thoát {ma}. " + re.sub(r"\s+", " ", out)[-250:]


def _b_rustdesk(c, ip, b, may, url=None, sha=None):
    def chay(sc):
        out, err = _chay_ps(c, sc)
        return not err or "RUSTDESK_ID=" in out, (out + " " + err).strip()
    ok, tb, _id = RD.cai_va_ghi(chay, may.get("id", ""), url=url, sha=sha)
    return ok, tb


def _b_nguon(c, ip, b, may):
    hd = b.get("ref")
    if hd == "tat":
        _chay_ps(c, 'shutdown /s /t 10 /f /c "Console System: tắt máy theo kịch bản"')      # execute_ps: kênh agent chỉ có execute_ps (LỖI-008)
        return True, "Đã gửi lệnh tắt máy (sau 10 giây)."
    if hd == "khoi_dong_lai":
        _chay_ps(c, 'shutdown /r /t 10 /f /c "Console System: khởi động lại theo kịch bản"')
        return True, "Đã gửi lệnh khởi động lại (sau 10 giây)."
    return False, "Hành động nguồn không hợp lệ."


SCRIPT_BAO_MAT = r"""
$ErrorActionPreference='SilentlyContinue'
$r=[ordered]@{}
$os=Get-CimInstance Win32_OperatingSystem
$r.os=$os.Caption; $r.build=$os.BuildNumber; $r.khoi_dong=$os.LastBootUpTime.ToString('s')
$r.ten_may=$env:COMPUTERNAME
$mp=Get-MpComputerStatus
if($mp){$r.av=[ordered]@{ten="Windows Defender";bat=[bool]$mp.AntivirusEnabled; realtime=[bool]$mp.RealTimeProtectionEnabled; mau_tuoi_ngay=[int]$mp.AntivirusSignatureAge}}
else{$sc=Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct | Select-Object -First 1
  if($sc){$on=(($sc.productState -band 0xF000) -eq 0x1000);$r.av=[ordered]@{ten=[string]$sc.displayName;bat=$on;realtime=$on;mau_tuoi_ngay=$null}}else{$r.av=$null}}
$bl=Get-BitLockerVolume
if($bl){$r.bitlocker=@($bl|ForEach-Object{[ordered]@{o=[string]$_.MountPoint;bao_ve=[string]$_.ProtectionStatus;phan_tram=[int]$_.EncryptionPercentage}})}else{$r.bitlocker=$null}
$r.tuong_lua=@(Get-NetFirewallProfile|ForEach-Object{[ordered]@{ten=[string]$_.Name;bat=[bool]$_.Enabled}})
try{$s=New-Object -ComObject Microsoft.Update.Session;$k=$s.CreateUpdateSearcher().Search("IsInstalled=0 and IsHidden=0");$r.cap_nhat_cho=[int]$k.Updates.Count}catch{$r.cap_nhat_cho=$null}
$d=Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3"
$r.o_dia=@($d|ForEach-Object{[ordered]@{o=[string]$_.DeviceID;tong_gb=[math]::Round($_.Size/1GB,1);trong_gb=[math]::Round($_.FreeSpace/1GB,1)}})
"BAOMAT_JSON=" + ($r | ConvertTo-Json -Depth 5 -Compress)
"""


def _b_baomat(c, ip, b, may):
    out, err = _chay_ps(c, SCRIPT_BAO_MAT)
    m = re.search(r"BAOMAT_JSON=(\{.*\})", out)
    if not m:
        return False, f"Không đọc được thông tin bảo mật. {err}"
    try:
        d = json.loads(m.group(1))
    except ValueError:
        return False, "Thông tin bảo mật trả về không đọc được."
    d["luc"] = time.time()

    def luu(ds):
        for x in ds:
            if x.get("ip") == ip:
                x["bao_mat"] = d
    DL.MAY.sua(luu)
    return True, tom_tat_bao_mat(d)


def tom_tat_bao_mat(d):
    p = []
    av = d.get("av")
    p.append("Diệt virus: " + ("không đọc được" if av is None else ("bật" if av.get("bat") and av.get("realtime") else "TẮT/không bảo vệ thời gian thực")))
    if d.get("cap_nhat_cho") is not None:
        p.append(f"{d['cap_nhat_cho']} bản cập nhật đang chờ")
    tl = d.get("tuong_lua") or []
    if tl:
        p.append("tường lửa " + ("bật" if all(x.get("bat") for x in tl) else "có profile TẮT"))
    return "; ".join(p)


SCRIPT_KIEM_KE = r"""
$ErrorActionPreference='SilentlyContinue'
$r=[ordered]@{}
$cs=Get-CimInstance Win32_ComputerSystem; $bios=Get-CimInstance Win32_BIOS; $os=Get-CimInstance Win32_OperatingSystem
$r.ten_may=$env:COMPUTERNAME; $r.hang=[string]$cs.Manufacturer; $r.model=[string]$cs.Model; $r.serial=[string]$bios.SerialNumber
$r.cpu=[string](Get-CimInstance Win32_Processor | Select-Object -First 1 -ExpandProperty Name)
$r.ram_gb=[math]::Round($cs.TotalPhysicalMemory/1GB,1); $r.os=[string]$os.Caption; $r.build=[string]$os.BuildNumber
$r.ip=@(Get-NetIPAddress -AddressFamily IPv4 | Where-Object {$_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*'} | ForEach-Object {[string]$_.IPAddress})
$r.o_dia=@(Get-CimInstance Win32_LogicalDisk -Filter "DriveType=3" | ForEach-Object {[ordered]@{o=[string]$_.DeviceID;tong_gb=[math]::Round($_.Size/1GB,1);trong_gb=[math]::Round($_.FreeSpace/1GB,1)}})
$k=@('HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*')
$a=@{}
foreach($p in $k){Get-ItemProperty $p | Where-Object {$_.DisplayName -and -not $_.SystemComponent} | ForEach-Object {$a[[string]$_.DisplayName]=[ordered]@{ten=[string]$_.DisplayName;pb=[string]$_.DisplayVersion;nsx=[string]$_.Publisher}}}
$r.phan_mem=@($a.Values | Sort-Object {$_.ten} | Select-Object -First 800)
"KIEMKE_JSON=" + ($r | ConvertTo-Json -Depth 5 -Compress)
"""


def _b_kiemke(c, ip, b, may):
    out, err = _chay_ps(c, SCRIPT_KIEM_KE)
    m = re.search(r"KIEMKE_JSON=(\{.*\})", out, re.S)
    if not m:
        return False, f"Không đọc được thông tin kiểm kê. {err}"
    try:
        d = json.loads(m.group(1))
    except ValueError:
        return False, "Thông tin kiểm kê trả về không đọc được."
    d["luc"] = time.time()

    def luu(ds):
        for x in ds:
            if x.get("ip") == ip:
                x["kiem_ke"] = d
    DL.MAY.sua(luu)
    return True, f"{d.get('hang', '')} {d.get('model', '')}, RAM {d.get('ram_gb')} GB, {len(d.get('phan_mem', []))} phần mềm."


_BUOC = {"kiemke": _b_kiemke, "phanmem": _b_phanmem, "ungdung": _b_ungdung, "script": _b_script, "winget": _b_winget,
         "nguon": _b_nguon, "baomat": _b_baomat, "rustdesk": _b_rustdesk}
TEN_LOAI_BUOC = {"phanmem": "Phần mềm", "ungdung": "Ứng dụng nhiều file", "script": "Script", "winget": "WinGet", "rustdesk": "RustDesk",
                 "nguon": "Nguồn điện", "baomat": "Kiểm tra bảo mật", "kiemke": "Kiểm kê máy", "nhom": "Nhóm phần mềm"}
TEN_NGUON = {"bat": "Bật máy (Wake-on-LAN)", "tat": "Tắt máy", "khoi_dong_lai": "Khởi động lại"}


def nhan_buoc(b):
    if b["loai"] == "nguon":
        return TEN_NGUON.get(b.get("ref"), "Nguồn điện")
    if b["loai"] == "baomat":
        return "Kiểm tra bảo mật"
    if b["loai"] == "kiemke":
        return "Kiểm kê phần cứng và phần mềm"
    if b["loai"] == "rustdesk":
        return "Cài RustDesk (kèm máy chủ ID / chuyển tiếp)"
    return b.get("ten") or b.get("ref") or "?"


def giai_buoc(kb):
    """Buoc cua kich ban -> danh sach PHANG (nhom tai nguyen duoc trai ra)."""
    ra = []
    for b in kb.get("buoc", []):
        if b.get("loai") == "nhom":
            g = DL.tim(DL.NHOM_TN.doc(), b.get("ref"))
            for m in (g or {}).get("muc", []):
                ra.append({"loai": m["loai"], "ref": m["ref"], "ten": m.get("ten", m["ref"]), "mot_lan": bool(b.get("mot_lan"))})
        else:
            ref = b.get("ref", "")
            if b["loai"] == "rustdesk":       # "chi cai mot lan" tinh theo dia chi may chu: doi may chu ID / chuyen tiep / khoa thi lan sau cai lai
                ref = "%s|%s|%s" % (RD.host_hieu_luc(), RD.relay_hieu_luc(), RD.khoa_cong_khai()[:12])
            ra.append({"loai": b["loai"], "ref": ref, "ten": b.get("ten", ""), "mot_lan": bool(b.get("mot_lan"))})
    return ra


def _cho_wol(ip, mac):
    if cong_mo(ip, 5985, 1.5):
        return True, "Máy đã bật sẵn (WinRM sẵn sàng), không cần gửi Wake-on-LAN."
    mac = _MP.chuan_mac(mac)
    if not mac:
        return False, "Máy chưa có địa chỉ MAC hợp lệ để bật bằng Wake-on-LAN (thêm MAC ở Máy - nhóm máy, bấm Kiểm tra để tự lấy)."
    _MP.gui([mac])
    het = time.time() + 240
    while time.time() < het:
        if cong_mo(ip, 5985, 1.0):
            return True, "Máy đã bật và sẵn sàng."
        time.sleep(5)
    return False, "Đã gửi Wake-on-LAN nhưng máy chưa lên sau 4 phút (kiểm tra BIOS có bật Wake on LAN không)."


def cong_mo(ip, cong, giay=0.5):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(giay)
    try:
        return s.connect_ex((ip, cong)) == 0
    except OSError:
        return False
    finally:
        s.close()


# ----------------------------------------------------------------- trang thai kich ban
def _luu(ham):
    return DL.TRANG_THAI.sua(ham)


def _nhat_ky(st, ip, tb):
    st.setdefault("nhat_ky", []).append(f"{time.strftime('%H:%M:%S')}  {ip}  {tb}")
    del st["nhat_ky"][:-120]


def may_cua_kich_ban(kb):
    """[{ip, ten, mac, id}] khong trung (nhom may + may le)."""
    ds_may = DL.MAY.doc()
    ids = list(kb.get("may", []))
    for gid in kb.get("nhom_may", []):
        g = DL.tim(DL.NHOM_MAY.doc(), gid)
        ids += (g or {}).get("may", [])
    ra, thay = [], set()
    for i in ids:
        m = DL.tim(ds_may, i)
        k = khoa_may(kb, m) if m else None
        if m and k not in thay:
            thay.add(k)
            ra.append(m)
    return ra


MAY_BAN_NGOAI = set()     # id may dang chay "dot cai" cua Cai phan mem qua Agent (uem_trienkhai) - kich ban Agent cho may ranh (tranh msiexec 1618)
_KENH_AGENT = [None]       # module agent (con_song, Client) - Quan ly may tram dang ky luc khoi dong (integrations khong import features)


def dat_kenh_agent(mod):
    _KENH_AGENT[0] = mod


def la_agent(kb):
    return (kb or {}).get("kenh") == "agent"


def khoa_may(kb, m):
    """Khoa cua may trong TRANG_THAI: kich ban Agent theo id may (IP co the doi do DHCP), kich ban LAN theo IP."""
    return m["id"] if la_agent(kb) else m["ip"]


def _khoi_tao_lan_chay(kb, slot):
    buoc = giai_buoc(kb)
    may = may_cua_kich_ban(kb)

    def ghi(tt):
        st = tt.setdefault(kb["id"], {})
        st.update(slot=slot, bat_dau=time.time(), xong_luc=0, buoc_ten=[nhan_buoc(b) for b in buoc])
        st["may"] = {khoa_may(kb, m): {"id": m["id"], "ten": m.get("bi_danh") or m.get("ten") or m["ip"], "tt": "cho", "thu": 0, "tiep": 0, "cap_nhat": 0,
                               "buoc": [{"ten": nhan_buoc(b), "loai": b["loai"], "tt": "cho", "tb": "", "luc": 0} for b in buoc]}
                     for m in may}
        _nhat_ky(st, "-", f"Bắt đầu lượt chạy mới ({len(may)} máy, {len(buoc)} bước).")
    _luu(ghi)


def kich_hoat(kb_id):
    kb = DL.tim(DL.KICH_BAN.doc(), kb_id)
    if not kb:
        return False, "Không tìm thấy kịch bản."
    if not may_cua_kich_ban(kb):
        return False, "Kịch bản chưa có máy nào (chọn nhóm máy hoặc máy ở bước sửa kịch bản)."
    if not giai_buoc(kb):
        return False, "Kịch bản chưa có bước nào."
    if la_agent(kb):
        if kb.get("tai_khoan_id") and DL.lay_tai_khoan(kb["tai_khoan_id"])[0] is None:
            return False, "Tài khoản cài của kịch bản đã bị xóa, sửa kịch bản để chọn lại."
    elif not kb.get("tai_khoan_id") or DL.lay_tai_khoan(kb["tai_khoan_id"])[0] is None:
        return False, "Kịch bản chưa chọn tài khoản quản trị (tạo ở Máy - nhóm máy, Tài khoản quản trị)."

    def ghi(tt):
        st = tt.setdefault(kb_id, {})
        st.update(bat=True, kich_hoat=time.time(), slot="")
        _nhat_ky(st, "-", "Đã bấm CHẠY: kịch bản được kích hoạt, chạy theo lịch cho đến khi bấm Dừng.")
    _luu(ghi)
    khoi_dong_bo_lap_lich()
    return True, "Đã kích hoạt kịch bản."


def dung(kb_id):
    def ghi(tt):
        st = tt.setdefault(kb_id, {})
        st["bat"] = False
        _nhat_ky(st, "-", "Đã bấm DỪNG.")
    _luu(ghi)
    return True, "Đã dừng kịch bản."


def tiep_tuc(kb_id):
    """Tiep tuc sau khi Dung (Resume kieu Endpoint Central): giu nguyen tien do, may nao xong buoc nao thi bo qua buoc do.
    Chua chay lan nao / da xong luot -> kich hoat nhu bam Chay."""
    st = DL.TRANG_THAI.doc().get(kb_id) or {}
    if not st.get("slot") or st.get("xong_luc"):
        return kich_hoat(kb_id)

    def ghi(tt):
        s = tt.setdefault(kb_id, {})
        s["bat"] = True
        _nhat_ky(s, "-", "Đã bấm TIẾP TỤC: chạy tiếp từ chỗ đã dừng.")
    _luu(ghi)
    khoi_dong_bo_lap_lich()
    return True, "Đã tiếp tục kịch bản."


def xoa_kich_ban(kb_id):
    dung(kb_id)
    DL.KICH_BAN.sua(lambda ds: ds.__setitem__(slice(None), [x for x in ds if x["id"] != kb_id]))
    DL.TRANG_THAI.sua(lambda t: t.pop(kb_id, None))


def _buoc_cap_nhat(kb_id, ip, i, **kw):
    def ghi(tt):
        m = tt.get(kb_id, {}).get("may", {}).get(ip)
        if m and i < len(m["buoc"]):
            m["buoc"][i].update(kw)
            m["cap_nhat"] = time.time()
    _luu(ghi)


def _may_cap_nhat(kb_id, ip, **kw):
    def ghi(tt):
        m = tt.get(kb_id, {}).get("may", {}).get(ip)
        if m:
            m.update(kw)
            m["cap_nhat"] = time.time()
    _luu(ghi)


def _chay_mot_may(kb_id, ip):
    try:
        kb = DL.tim(DL.KICH_BAN.doc(), kb_id)
        if not kb:
            return
        buoc = giai_buoc(kb)
        agent = la_agent(kb)
        if agent:                                  # khoa = id may
            may = DL.tim(DL.MAY.doc(), ip) or {"id": ip, "ip": "", "mac": ""}
        else:
            may = next((m for m in may_cua_kich_ban(kb) if m["ip"] == ip), {"ip": ip, "mac": ""})
        ip_may = may.get("ip", "")
        user, mk = DL.lay_tai_khoan(kb.get("tai_khoan_id"))
        tt_truoc = DL.TRANG_THAI.doc().get(kb_id, {}).get("may", {}).get(ip, {}).get("tt")
        _may_cap_nhat(kb_id, ip, tt="dang")
        st0 = DL.TRANG_THAI.doc().get(kb_id, {}).get("may", {}).get(ip, {})
        c = None
        _CAI_BANG.tk = (user, mk) if (agent and kb.get("tai_khoan_id") and user is not None) else None
        for i, b in enumerate(buoc):
            if not DL.TRANG_THAI.doc().get(kb_id, {}).get("bat"):
                _may_cap_nhat(kb_id, ip, tt="dung")
                return
            if i < len(st0.get("buoc", [])) and st0["buoc"][i]["tt"] == "ok":
                continue
            khoa_buoc = f'{b["loai"]}|{b["ref"]}'
            if b.get("mot_lan") and khoa_buoc in DL.TRANG_THAI.doc().get(kb_id, {}).get("da_xong", {}).get(ip, []):
                _buoc_cap_nhat(kb_id, ip, i, tt="ok", tb="Đã cài xong ở lượt trước, bỏ qua (kịch bản đặt 'chỉ cài một lần').", luc=time.time())
                continue
            if agent and b["loai"] == "nguon" and b["ref"] == "khoi_dong_lai":
                kq = _khoi_dong_lai_agent(kb_id, ip, i, buoc, may, tt_truoc)
                if kq == "cho":
                    return
                if kq == "loi":
                    thu = st0.get("thu", 0) + 1
                    cuoi = thu >= TOI_DA_THU
                    _may_cap_nhat(kb_id, ip, tt="loi" if cuoi else "cho_thu_lai", thu=thu, tiep=0 if cuoi else time.time() + THU_LAI_LOI_BUOC)
                    _ghi_nk(kb_id, ip, f"Bước {i + 1}/{len(buoc)} LỖI (lần {thu}/{TOI_DA_THU}): khởi động lại không thành công."
                            + (" Không thành công." if cuoi else " Thử lại sau 5 phút."))
                    return
                c = None                           # sau khi may khoi dong lai, ket noi cu khong con dung
                _ghi_nk(kb_id, ip, f"Bước {i + 1}/{len(buoc)} xong: {DL.TRANG_THAI.doc()[kb_id]['may'][ip]['buoc'][i].get('tb', '')}")
                continue
            _buoc_cap_nhat(kb_id, ip, i, tt="dang", tb="Đang chạy...", luc=time.time())
            try:
                if agent:
                    if kb.get("tai_khoan_id") and user is None:
                        raise RuntimeError("Tài khoản cài của kịch bản đã bị xóa, sửa kịch bản để chọn lại.")
                    if c is None:
                        UA = _KENH_AGENT[0]
                        if UA is None:
                            raise RuntimeError("Chưa nạp chức năng Quản lý máy trạm (agent).")
                        if not UA.con_song(may):
                            _cho_may_bat(kb_id, ip, i, tt_truoc)
                            return
                        c = UA.Client(may["id"])
                    ok, tb = _BUOC[b["loai"]](c, ip_may, b, may)
                elif b["loai"] == "nguon" and b["ref"] == "bat":
                    ok, tb = _cho_wol(ip, may.get("mac", ""))
                else:
                    if user is None:
                        raise LoiKetNoi("Tài khoản quản trị đã bị xóa.")
                    if c is None:
                        if not cong_mo(ip, 5985, 3.0):
                            raise LoiKetNoi("Không kết nối được WinRM: máy đang tắt, mất mạng, chưa bật WinRM hoặc tường lửa chặn cổng 5985.")
                        c = _ket_noi(ip, user, mk)
                    ok, tb = _BUOC[b["loai"]](c, ip, b, may)
            except LoiKetNoi as e:
                _thu_ket_noi(kb_id, ip, i, st0, str(e), "Chưa vào được máy")
                return
            except Exception as e:                  # loi khi chay buoc (ke ca mat ket noi giua chung)
                tb_loi = _loi_dep(e, mk)
                if agent and "mất liên lạc" in tb_loi:
                    _cho_may_bat(kb_id, ip, i, tt_truoc)
                    return
                if not agent and "WinRM" in tb_loi or "tài khoản" in tb_loi:
                    _thu_ket_noi(kb_id, ip, i, st0, tb_loi, "Mất kết nối")
                    return
                ok, tb = False, tb_loi
            if ok:
                if b.get("mot_lan"):
                    def ghi_da(tt, kb_id=kb_id, ip=ip, k=khoa_buoc):
                        d = tt.get(kb_id, {}).setdefault("da_xong", {}).setdefault(ip, [])
                        if k not in d:
                            d.append(k)
                    _luu(ghi_da)
                _buoc_cap_nhat(kb_id, ip, i, tt="ok", tb=tb, luc=time.time())
                _ghi_nk(kb_id, ip, f"Bước {i + 1}/{len(buoc)} xong: {tb}")
            else:
                _buoc_cap_nhat(kb_id, ip, i, tt="loi", tb=tb, luc=time.time())
                thu = st0.get("thu", 0) + 1
                cuoi = thu >= TOI_DA_THU
                _may_cap_nhat(kb_id, ip, tt="loi" if cuoi else "cho_thu_lai", thu=thu,
                              tiep=0 if cuoi else time.time() + THU_LAI_LOI_BUOC)
                _ghi_nk(kb_id, ip, f"Bước {i + 1}/{len(buoc)} LỖI (lần {thu}/{TOI_DA_THU}): {tb}"
                        + (" Không thành công." if cuoi else " Thử lại sau 5 phút."))
                return
        _may_cap_nhat(kb_id, ip, tt="xong")
        _ghi_nk(kb_id, ip, "Hoàn tất tất cả các bước.")
    except Exception as e:
        _may_cap_nhat(kb_id, ip, tt="loi", tiep=0)
        _ghi_nk(kb_id, ip, f"Lỗi bất ngờ: {str(e)[:200]}")
    finally:
        _CAI_BANG.tk = None
        with _KHOA:
            _DANG.discard((kb_id, ip))


LUC_TOI_THIEU_KHOI_DONG = 15          # lenh shutdown /t 10: truoc moc nay may chua tat, dung kiem tra vo ich
CHO_KHOI_DONG_TOI_DA = 1800           # 30 phut ma may khong tro lai
CHO_KHOI_DONG_KHONG_DOI = 300         # may van song sau 5 phut va gio khoi dong khong doi = lenh khong co tac dung
_PS_GIO_KHOI_DONG = "(Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToString('o')"


def _co_viec_truoc(kb_id, ip, i):
    """Co buoc nao that su chay (khong phai bo qua 'chi cai mot lan') ke tu lan khoi dong lai truoc do khong."""
    bs = DL.TRANG_THAI.doc().get(kb_id, {}).get("may", {}).get(ip, {}).get("buoc", [])
    for j in range(i - 1, -1, -1):
        b = bs[j]
        if b.get("loai") == "nguon":
            break
        if b.get("tt") == "ok" and not (b.get("tb") or "").startswith("Đã cài xong ở lượt trước"):
            return True
    return False


def _khoi_dong_lai_agent(kb_id, ip, i, buoc, may, tt_truoc):
    """Buoc 'Khoi dong lai' cua kich ban Agent: gui lenh, roi cho MAY THAT SU khoi dong lai (gio khoi dong doi) moi tinh la xong.
    Khong chan luong: moi lan quet (20 giay) xem lai, nho vay Console System khoi dong lai giua chung van chay tiep dung cho.
    Tra ve 'xong' | 'cho' (da dat lich xem lai) | 'loi'."""
    UA = _KENH_AGENT[0]
    if UA is None:
        _buoc_cap_nhat(kb_id, ip, i, tt="loi", tb="Chưa nạp chức năng Quản lý máy trạm (agent).", luc=time.time())
        return "loi"
    cur = DL.TRANG_THAI.doc().get(kb_id, {}).get("may", {}).get(ip, {}).get("buoc", [{}] * (i + 1))[i]
    gui = cur.get("gui_luc", 0)
    bay_gio = time.time()
    if not gui:
        if any(x.get("mot_lan") for x in buoc) and not _co_viec_truoc(kb_id, ip, i):
            _buoc_cap_nhat(kb_id, ip, i, tt="ok", tb="Bỏ qua khởi động lại: các bước trước đã làm xong ở lượt trước.", luc=bay_gio)
            return "xong"
        if not UA.con_song(may):
            _cho_may_bat(kb_id, ip, i, tt_truoc)
            return "cho"
        try:
            c = UA.Client(may["id"])
            boot0, _e = _chay_ps(c, _PS_GIO_KHOI_DONG)
            ok, tb = _b_nguon(c, ip, {"ref": "khoi_dong_lai"}, may)
        except Exception as e:
            _buoc_cap_nhat(kb_id, ip, i, tt="loi", tb=_loi_dep(e, ""), luc=bay_gio)
            return "loi"
        if not ok:
            _buoc_cap_nhat(kb_id, ip, i, tt="loi", tb=tb, luc=bay_gio)
            return "loi"
        _buoc_cap_nhat(kb_id, ip, i, tt="dang", tb="Đã gửi lệnh khởi động lại, đang chờ máy bật lại...", luc=bay_gio,
                       gui_luc=bay_gio, boot0=(boot0 or "").strip())
        _ghi_nk(kb_id, ip, f"Bước {i + 1}/{len(buoc)}: đã gửi lệnh khởi động lại, chờ máy bật lại rồi chạy tiếp.")
        gui, cur = bay_gio, dict(cur, boot0=(boot0 or "").strip())
    boot0 = cur.get("boot0", "")
    cho = bay_gio - gui
    if cho >= LUC_TOI_THIEU_KHOI_DONG and UA.con_song(may):
        try:
            boot1, _e = _chay_ps(UA.Client(may["id"]), _PS_GIO_KHOI_DONG)
        except Exception:
            boot1 = ""
        boot1 = (boot1 or "").strip()
        if boot1 and boot0 and boot1 != boot0:
            _buoc_cap_nhat(kb_id, ip, i, tt="ok", tb=f"Máy đã khởi động lại và trực tuyến trở lại (sau {int(cho)} giây).", luc=bay_gio)
            return "xong"
        if boot1 and not boot0:                       # khong doc duoc gio khoi dong truoc do: dua vao viec agent da mat nhip roi quay lai
            if cur.get("thay_tat"):
                _buoc_cap_nhat(kb_id, ip, i, tt="ok", tb=f"Máy đã trực tuyến trở lại (sau {int(cho)} giây).", luc=bay_gio)
                return "xong"
        if boot1 and cho >= CHO_KHOI_DONG_KHONG_DOI:
            _buoc_cap_nhat(kb_id, ip, i, tt="loi", tb="Máy không khởi động lại sau lệnh (giờ khởi động không đổi, có thể đang bị chặn bởi chương trình).", luc=bay_gio)
            return "loi"
    elif cho >= LUC_TOI_THIEU_KHOI_DONG and not cur.get("thay_tat"):
        _buoc_cap_nhat(kb_id, ip, i, thay_tat=True)
    if cho >= CHO_KHOI_DONG_TOI_DA:
        _buoc_cap_nhat(kb_id, ip, i, tt="loi", tb="Máy không trở lại sau 30 phút kể từ lệnh khởi động lại.", luc=bay_gio)
        return "loi"
    _may_cap_nhat(kb_id, ip, tt="offline", tiep=bay_gio + 20)
    return "cho"


def _cho_may_bat(kb_id, khoa, i, tt_truoc):
    """Kich ban Agent: may tat / agent mat lien lac -> cho (khong tinh la 1 lan thu), 20 giay sau xem lai (Yet to Apply)."""
    _buoc_cap_nhat(kb_id, khoa, i, tt="cho", tb="Chờ máy bật")
    _may_cap_nhat(kb_id, khoa, tt="offline", tiep=time.time() + 20)
    if tt_truoc != "offline":
        _ghi_nk(kb_id, khoa, "Máy đang tắt hoặc mất mạng: chờ máy bật rồi tự chạy tiếp.")


def _thu_ket_noi(kb_id, ip, i, st0, tb, tien_to):
    """Khong vao duoc may: tinh la 1 lan thu; du TOI_DA_THU lan thi 'Khong thanh cong', chua du thi 5 phut sau thu lai."""
    thu = st0.get("thu", 0) + 1
    cuoi = thu >= TOI_DA_THU
    _buoc_cap_nhat(kb_id, ip, i, tt="loi" if cuoi else "cho", tb=tb)
    _may_cap_nhat(kb_id, ip, tt="loi" if cuoi else "offline", thu=thu,
                  tiep=0 if cuoi else time.time() + THU_LAI_MAY_TAT)
    _ghi_nk(kb_id, ip, f"{tien_to} (lần {thu}/{TOI_DA_THU}). {tb} "
            + ("Không thành công." if cuoi else "Thử lại sau 5 phút."))


def _ghi_nk(kb_id, ip, tb):
    def ghi(tt):
        st = tt.get(kb_id)
        if st is not None:
            _nhat_ky(st, ip, tb)
    _luu(ghi)


# ----------------------------------------------------------------- bo lap lich (tick moi 15 giay)
def _slot_hien_tai(kb, st, bay_gio):
    lich = DL.tim(DL.LICH.doc(), kb.get("lich_id")) if kb.get("lich_id") else None
    if not lich:
        return f"ngay-{int(st.get('kich_hoat', 0))}"
    t = DL.lan_hen_gan_nhat(lich, bay_gio)
    # Chi tinh cac lan hen SAU luc bam Chay (hen luc 02:00 ma bam Chay luc 03:00 thi cho toi hom sau, khong chay ngay);
    # lo gio hen vi Console System tat thi chay bu neu chua qua 6 gio.
    if t and t.timestamp() >= st.get("kich_hoat", 0) and (bay_gio - t).total_seconds() <= CUA_SO_BU:
        return t.isoformat()
    return st.get("slot", "") if st.get("slot", "").startswith("2") else ""


def tick():
    bay_gio = datetime.now()
    tt = DL.TRANG_THAI.doc()
    kbs = {k["id"]: k for k in DL.KICH_BAN.doc()}
    for kb_id, st in tt.items():
        kb = kbs.get(kb_id)
        if not kb or not st.get("bat"):
            continue
        slot = _slot_hien_tai(kb, st, bay_gio)
        if slot and slot != st.get("slot"):
            if not may_cua_kich_ban(kb) or not giai_buoc(kb):
                continue
            _khoi_tao_lan_chay(kb, slot)
            st = DL.TRANG_THAI.doc().get(kb_id, {})
        if not st.get("slot"):
            continue
        xong_het = True
        for ip, m in st.get("may", {}).items():
            if m["tt"] in ("xong", "loi", "dung") and not (m["tt"] == "dung"):
                continue
            xong_het = False
            with _KHOA:
                if (kb_id, ip) in _DANG:
                    continue
                if m["tt"] in ("offline", "cho_thu_lai") and m.get("tiep", 0) > time.time():
                    continue
                if la_agent(kb) and ip in MAY_BAN_NGOAI:      # may dang cai dot khac: luot quet sau (15 giay)
                    continue
                if m["tt"] == "dang":                      # dich vu khoi dong lai giua chung: chay lai tu buoc dang do
                    pass
                _DANG.add((kb_id, ip))
            _EX.submit(_chay_mot_may, kb_id, ip)
        if xong_het and not st.get("xong_luc"):
            def ghi(t, kb_id=kb_id):
                s = t.get(kb_id)
                if s is not None:
                    s["xong_luc"] = time.time()
                    ok = sum(1 for m in s["may"].values() if m["tt"] == "xong")
                    _nhat_ky(s, "-", f"Xong lượt chạy: {ok}/{len(s['may'])} máy thành công.")
                    if (kbs.get(kb_id) or {}).get("tam"):
                        s["bat"] = False          # chay nhanh: lam 1 lan roi tu tat, khong de 'dang kich hoat' mai
            _luu(ghi)
    # don kich ban tam (chay nhanh) cu hon 1 ngay
    try:
        cu = [k["id"] for k in DL.KICH_BAN.doc() if k.get("tam") and time.time() - k.get("tao", 0) > 3600
              and not DL.TRANG_THAI.doc().get(k["id"], {}).get("bat")]
        if cu:
            DL.KICH_BAN.sua(lambda ds: ds.__setitem__(slice(None), [k for k in ds if k["id"] not in cu]))
            DL.TRANG_THAI.sua(lambda t: [t.pop(i, None) for i in cu])
    except Exception as _loi:
        _bo_qua(_loi)


def khoi_dong_bo_lap_lich():
    global _BO_LAP_DA_CHAY
    with _KHOA:
        if _BO_LAP_DA_CHAY:
            return
        _BO_LAP_DA_CHAY = True

    def vong():
        # khoi dong lai giua luot chay: may dang "dang" ma khong co luong nao giu -> cho chay lai
        try:
            def sua(tt):
                for st in tt.values():
                    for m in st.get("may", {}).values():
                        if m.get("tt") == "dang":
                            m["tt"] = "cho"
            DL.TRANG_THAI.sua(sua)
        except Exception as _loi:
            _bo_qua(_loi)
        while True:
            try:
                tick()
            except Exception as _loi:
                _bo_qua(_loi)
            time.sleep(15)
    threading.Thread(target=vong, daemon=True, name="tk-lap-lich").start()


def chay_nhanh(ten, buoc, ids_may, tai_khoan_id):
    """Chay ngay 1 viec le (khong luu thanh kich ban). Tra ve (kb_id, loi)."""
    kb = {"id": "nhanh-" + DL.moi_id(), "ten": ten, "tam": True, "tao": time.time(), "buoc": buoc, "nhom_may": [],
          "may": ids_may, "lich_id": "", "tai_khoan_id": tai_khoan_id}
    DL.KICH_BAN.sua(lambda ds: ds.append(kb))
    ok, tb = kich_hoat(kb["id"])
    return (kb["id"], "") if ok else (None, tb)


# ----------------------------------------------------------------- quet mang
_QUET = {"dang": False, "xong": 0, "tong": 0, "ket_qua": []}
CONG_QUET = ((5985, "WinRM"), (445, "SMB"), (3389, "RDP"))


def _mang_cuc_bo():
    import ipaddress
    import subprocess
    ra = []
    try:
        out = subprocess.run(["ip", "-j", "-4", "addr"], capture_output=True, text=True, timeout=5).stdout
        for c in json.loads(out or "[]"):
            ten = c.get("ifname", "")
            if ten == "lo" or ten.startswith(("docker", "veth", "br-", "virbr")):
                continue
            for a in c.get("addr_info", []):
                if a.get("family") == "inet" and a.get("prefixlen", 32) <= 30:
                    n = ipaddress.ip_network(f"{a['local']}/{a['prefixlen']}", strict=False)
                    if n.num_addresses <= 1024:
                        ra.append(n)
    except Exception as _loi:
        _bo_qua(_loi)
    return ra


def mac_tu_arp(ip):
    import subprocess
    try:
        out = subprocess.run(["ip", "neigh", "show", ip], capture_output=True, text=True, timeout=3).stdout
        m = re.search(r"lladdr ([0-9a-f:]{17})", out)
        return m.group(1) if m else ""
    except Exception:
        return ""


def _ten_dns(ip):
    try:
        return socket.gethostbyaddr(ip)[0].split(".")[0]
    except (OSError, socket.herror):
        return ""


def bat_dau_quet(cidr_them=""):
    import ipaddress
    with _KHOA:
        if _QUET["dang"]:
            return False, "Đang quét dở, chờ xong rồi quét lại."
        mang = _mang_cuc_bo()
        if cidr_them:
            try:
                n = ipaddress.ip_network(cidr_them, strict=False)
                if n.num_addresses > 1024:
                    return False, "Dải mạng tự nhập quá rộng (tối đa /22)."
                mang.append(n)
            except ValueError:
                return False, f'Dải mạng "{cidr_them}" không hợp lệ, viết kiểu 192.168.1.0/24.'
        if not mang:
            return False, "Không tìm thấy mạng LAN nào đang có địa chỉ IP."
        dia_chi = sorted({str(h) for n in mang for h in n.hosts()})
        _QUET.update(dang=True, xong=0, tong=len(dia_chi), ket_qua=[])

    def viec(ip):
        mo = [ten for cong, ten in CONG_QUET if cong_mo(ip, cong, 0.4)]
        if mo:
            with _KHOA:
                _QUET["ket_qua"].append({"ip": ip, "ten": _ten_dns(ip), "mac": mac_tu_arp(ip), "cong": mo})
        with _KHOA:
            _QUET["xong"] += 1

    def chay():
        bua = []
        for ip in dia_chi:
            while threading.active_count() > 64:
                time.sleep(0.05)
            t = threading.Thread(target=viec, args=(ip,), daemon=True)
            t.start()
            bua.append(t)
        for t in bua:
            t.join()
        with _KHOA:
            _QUET["dang"] = False
            _QUET["ket_qua"].sort(key=lambda x: tuple(int(p) for p in x["ip"].split(".")))
    threading.Thread(target=chay, daemon=True).start()
    return True, f"Đang quét {len(dia_chi)} địa chỉ..."


def trang_thai_quet():
    with _KHOA:
        return json.loads(json.dumps(_QUET))


def passkey_agent_msi(duong):
    """Passkey da luu cua goi agent MSI (co passkey) trung voi file nay, hoac '' (khong phai goi agent / chua luu).
    Dung cho cai Windows (un_goapp_font) - cung kho goi voi Trien khai phan mem LAN o tren."""
    from ui import uem_agent_goi as UG
    g = UG.tim_theo_file(duong)
    return UG.passkey_trien_khai(g) if g and g.get("co_passkey") else ""


def dien_tham_so_app_neu_trong(ten, cai, go):
    """Dien san tham so cai / lenh go cho 1 file trong Tai nguyen, Phan mem neu dang trong (khong de len gia tri nguoi dung da sua).
    Dung khi Quan ly may tram dua goi agent MSI vao kho."""
    from ui import deployos as D
    meta = D.doc_thongtin_app()
    if not (meta.get(ten) or "").strip():
        meta[ten] = cai
    if not (meta.get(ten + D.HAU_TO_GO) or "").strip():
        meta[ten + D.HAU_TO_GO] = go
    D.ghi_thongtin_app(meta)
