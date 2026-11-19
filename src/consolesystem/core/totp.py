# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""TOTP (RFC 6238, HMAC-SHA1, 6 chu so, 30 giay) bang thu vien chuan (hmac/hashlib), khong them goi. 2.0.10 giai doan 1.
Chong phat lai: xac_nhan() chi nhan buoc LON HON buoc_cuoi da dung va tra buoc moi de nguoi goi luu lai."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

BUOC = 30
SO_CHU_SO = 6
LECH = 1          # chap nhan +-1 buoc (dong ho lech toi da ~30 giay)


def tao_bi_mat():
    """Bi mat ngau nhien 160 bit, ma hoa base32 (khong dem '=') - dang ung dung xac thuc doc duoc."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _giai_ma(bi_mat):
    s = (bi_mat or "").replace(" ", "").replace("-", "").upper()
    return base64.b32decode(s + "=" * (-len(s) % 8))


def ma_tai_buoc(bi_mat, buoc):
    """Ma 6 chu so cua buoc thoi gian `buoc` (RFC 4226 HOTP voi bo dem = buoc)."""
    h = hmac.new(_giai_ma(bi_mat), struct.pack(">Q", buoc), hashlib.sha1).digest()
    o = h[-1] & 0x0F
    n = (struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % (10 ** SO_CHU_SO)
    return "%0*d" % (SO_CHU_SO, n)


def buoc_hien_tai(bay_gio=None):
    return int((time.time() if bay_gio is None else bay_gio) // BUOC)


def xac_nhan(bi_mat, ma, buoc_cuoi=0, bay_gio=None):
    """Tra buoc (int) neu `ma` dung trong cua so +-LECH VA buoc > buoc_cuoi (chua dung); nguoc lai None. So sanh hang so thoi gian."""
    ma = (ma or "").strip().replace(" ", "")
    if len(ma) != SO_CHU_SO or not ma.isascii() or not ma.isdigit():
        return None
    b0 = buoc_hien_tai(bay_gio)
    kq = None
    for b in range(b0 - LECH, b0 + LECH + 1):                 # luon duyet het (khong thoat som)
        if hmac.compare_digest(ma_tai_buoc(bi_mat, b), ma) and b > buoc_cuoi and (kq is None or b > kq):
            kq = b
    return kq


def otpauth_uri(ten, bi_mat, issuer="Console System"):
    nhan = "%s:%s" % (issuer, ten)
    return "otpauth://totp/%s?secret=%s&issuer=%s&algorithm=SHA1&digits=%d&period=%d" % (quote(nhan, safe=""), bi_mat, quote(issuer, safe=""), SO_CHU_SO, BUOC)
