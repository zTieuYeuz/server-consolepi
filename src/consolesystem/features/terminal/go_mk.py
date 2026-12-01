"""2.0.11 (NV8 Trung, anh Thoai duyet 01/12): go mat khau thiet bi vao 1 phien tmux MA KHONG de mat khau trong argv.

`tmux send-keys -l <mk>` dat mat khau tren dong lenh: ai doc duoc /proc/<pid>/cmdline (ps) deu thay, va khi tmux treo thi
subprocess.TimeoutExpired mang TOAN BO argv trong thong diep -> lot vao cau bao loi va nhat ky /logs.
Cach moi: `tmux load-buffer -b <ten ngau nhien> -` doc mat khau tu STDIN, `paste-buffer -d` dan roi xoa buffer, sau do send-keys Enter.
Loi o bat ky buoc nao: tra cau chung (khong kem e / argv), va luon xoa buffer neu chua dan xong.
"""
import secrets
import subprocess

from consolesystem.core.tmuxten import chinh_xac as _tx

LOI_CHUNG = "Lỗi khi gửi mật khẩu vào phiên (tmux không phản hồi). Nhập tay trong khung terminal."
LOI_PHIM = "Gửi phím thất bại (tmux không phản hồi)."
LOI_XUONG_DONG = ("Mật khẩu có ký tự xuống dòng (Enter). Không gõ tự động được: phần sau dấu xuống dòng sẽ bị gõ như LỆNH trên thiết bị. "
                  "Sửa lại mật khẩu, hoặc nhập tay trong khung terminal.")


def co_xuong_dong(mk):
    """paste-buffer doi LF -> CR: mat khau co CR/LF thi phan sau bi go nhu lenh tren thiet bi -> khong cho luu/go (NV8 soat gop)."""
    return "\r" in (mk or "") or "\n" in (mk or "")


def _tmux(*doi_so, nhap=None):
    """Chay 1 lenh tmux; doi_so KHONG bao gio chua mat khau (chi nhap= di qua stdin)."""
    return subprocess.run(["tmux", *doi_so], input=nhap, capture_output=True, text=True, encoding="utf-8", timeout=5)


def _dan(phien, chuoi, enter, loi):
    """Dan `chuoi` vao phien tmux qua buffer nap tu STDIN (khong argv); enter=True thi nhan Enter sau do. Tra (ok, thong_bao_chung)."""
    buf = "cs-mk-" + secrets.token_hex(8)
    dich = _tx(phien)
    da_dan = False
    try:
        if _tmux("load-buffer", "-b", buf, "-", nhap=chuoi).returncode != 0:
            return False, loi
        if _tmux("paste-buffer", "-d", "-b", buf, "-t", dich).returncode != 0:   # -d: dan xong xoa buffer; khong -p (dau nhac mk khong hieu bracketed paste)
            return False, loi
        da_dan = True
        if enter and _tmux("send-keys", "-t", dich, "Enter").returncode != 0:
            return False, loi
        return True, ""
    except (subprocess.SubprocessError, OSError):
        return False, loi
    finally:
        if not da_dan:
            try:
                _tmux("delete-buffer", "-b", buf)
            except (subprocess.SubprocessError, OSError):
                pass                                        # tmux chet han thi buffer cung mat theo server tmux


def go_vao_tmux(phien, mk):
    """Go `mk` + Enter vao phien tmux `phien` (ten phien, chua chuan hoa). Tra (ok, thong_bao) - thong bao khong bao gio chua mk."""
    if co_xuong_dong(mk):
        return False, LOI_XUONG_DONG
    return _dan(phien, mk, True, LOI_CHUNG)


def dan_nguyen_van(phien, chuoi):
    """Go nguyen van `chuoi` (ban phim ao /api/send-keys - co the la mat khau dang go) vao phien, KHONG nhan Enter, khong qua argv."""
    return _dan(phien, chuoi, False, LOI_PHIM)
