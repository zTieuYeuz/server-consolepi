# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Mat khau thiet bi mang LUU RIENG TUNG USER (2.0.10 GD6): ma hoa AES-256-GCM bang khoa secrets/nguoi-dung.key (cung khoa bi mat MFA), AAD = 'chu:ma' -> chep goi ma hoa
sang thiet bi khac hoac user khac khong giai ma duoc. KHONG API nao tra mat khau ra ngoai; chi dung de go vao phien tmux cua CHINH chu.
Gioi han noi thang: root tren Pi van doc duoc tep va khoa (khong co giao dien/API/Super Admin Console nao doc duoc mat khau nguoi khac)."""
import base64
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from consolesystem.core import nguoidung as ND

TOI_DA = 200


def _aad(chu, ma):
    return ("%s:%s" % (chu, ma)).encode("utf-8")


def ma_hoa(chu, ma, mk):
    mk = (mk or "")[:TOI_DA]
    nonce = secrets.token_bytes(12)
    return base64.b64encode(nonce + AESGCM(ND._khoa_ma_hoa()).encrypt(nonce, mk.encode("utf-8"), _aad(chu, ma))).decode("ascii")


def giai_ma(chu, ma, goi):
    """Mat khau ro hoac '' neu khong co/hong/khong dung chu-thiet bi (khong bao gio nem ra mat khau trong loi)."""
    if not goi:
        return ""
    try:
        raw = base64.b64decode(goi)
        return AESGCM(ND._khoa_ma_hoa()).decrypt(raw[:12], raw[12:], _aad(chu, ma)).decode("utf-8")
    except (InvalidTag, ValueError, TypeError, ND.LoiNguoiDung):
        return ""
