"""2.0.10 GD1: TOTP RFC 6238 (vector chinh thuc SHA-1, bi mat '12345678901234567890'), cua so +-1 buoc, chong phat lai."""
import base64
import os
import sys

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))

from consolesystem.core import totp as T  # noqa: E402

BI_MAT = base64.b32encode(b"12345678901234567890").decode()
# RFC 6238 Appendix B (SHA-1), lay 6 chu so cuoi cua ma 8 chu so
VECTOR = {59: "287082", 1111111109: "081804", 1111111111: "050471", 1234567890: "005924", 2000000000: "279037", 20000000000: "353130"}


def test_vector_rfc6238():
    for t, ma in VECTOR.items():
        assert T.ma_tai_buoc(BI_MAT, t // 30) == ma, t


def test_xac_nhan_cua_so_va_phat_lai():
    t = 1111111109
    b = t // 30
    assert T.xac_nhan(BI_MAT, "081804", 0, t) == b
    assert T.xac_nhan(BI_MAT, "081804", b, t) is None                        # da dung buoc nay -> tu choi phat lai
    ma_truoc = T.ma_tai_buoc(BI_MAT, b - 1)
    assert T.xac_nhan(BI_MAT, ma_truoc, 0, t) == b - 1                       # lech -1 buoc van nhan
    assert T.xac_nhan(BI_MAT, T.ma_tai_buoc(BI_MAT, b + 1), 0, t) == b + 1    # +1 buoc
    assert T.xac_nhan(BI_MAT, T.ma_tai_buoc(BI_MAT, b + 2), 0, t) is None     # ngoai cua so
    assert T.xac_nhan(BI_MAT, T.ma_tai_buoc(BI_MAT, b - 2), 0, t) is None
    # da dung buoc b+1 roi thi ma cua buoc b (cu hon) cung khong dung lai duoc
    assert T.xac_nhan(BI_MAT, "081804", b + 1, t) is None


def test_ma_sai_dinh_dang():
    for x in ("", None, "12345", "1234567", "abcdef", "０８１８０４", "08 18 04x"):
        assert T.xac_nhan(BI_MAT, x, 0, 1111111109) is None
    assert T.xac_nhan(BI_MAT, " 081 804 ", 0, 1111111109) == 1111111109 // 30      # khoang trang do nguoi go duoc bo


def test_bi_mat_va_uri():
    a, b = T.tao_bi_mat(), T.tao_bi_mat()
    assert a != b and len(a) == 32 and a.isalnum() and a == a.upper()
    assert len(T.ma_tai_buoc(a, 1)) == 6
    u = T.otpauth_uri("long.vd@x", a)
    assert u.startswith("otpauth://totp/Console%20System%3Along.vd%40x?secret=" + a + "&issuer=Console%20System")
