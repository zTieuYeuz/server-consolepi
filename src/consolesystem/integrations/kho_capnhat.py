# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Ket noi toi kho trung tam cho viec CAP NHAT (C3/C4): hoi danh muc, tai goi (tai tiep bang Range), lay khoa goi, bao ket qua.
`cau_hinh_fn()` tra {"url","token"} hoac None; `headers_fn()` tra header Cloudflare Access (neu co). Khong import tinh nang nao."""
import os

import requests

from consolesystem.core.capnhat.may import LoiKho

TIMEOUT = 20


def _la_loi_token_cua_kho(r):
    """Chi 401/403 do KHO tra (JSON co truong loi noi ve token) moi kich hoat tu dang ky lai. 401/403 cua Cloudflare Access / proxy (HTML, het han dich vu...) KHONG
    (rà soát bảo mật-05): neu khong Console se dang ky them 'may moi' moi 10 phut va lam rac danh sach thiet bi cua kho."""
    try:
        j = r.json()
    except ValueError:
        return False
    loi = str(j.get("loi", "")) if isinstance(j, dict) else ""
    return "token" in loi.lower()


class KhoCapNhat:
    def __init__(self, cau_hinh_fn, headers_fn=lambda: {}, phien_ban_fn=lambda: "", hoi_phuc_fn=None):
        """hoi_phuc_fn() -> True neu vua lay lai duoc token moi (kho tra 401/403 vi mat/thu hoi token): _get thu lai MOT lan voi cau hinh moi."""
        self._cau_hinh, self._headers_fn, self._pb, self._hoi_phuc = cau_hinh_fn, headers_fn, phien_ban_fn, hoi_phuc_fn

    def _co(self):
        c = self._cau_hinh()
        if not c:
            raise LoiKho("chua ket noi kho trung tam")
        return c

    def _h(self, c):
        import socket
        return {"X-Token": c["token"], "X-Pi-Ten": socket.gethostname(), "X-Pi-Phienban": self._pb(), **self._headers_fn()}

    def _get(self, duong, **kw):
        c = self._co()
        thu_lai = True
        while True:
            try:
                r = requests.get(c["url"] + duong, headers={**self._h(c), **kw.get("headers", {})}, timeout=kw.get("timeout", TIMEOUT),
                                 **{k: v for k, v in kw.items() if k not in ("headers", "timeout")})
            except (requests.ConnectionError, requests.Timeout) as e:
                raise LoiKho("khong toi duoc kho (%s)" % type(e).__name__)
            except requests.RequestException as e:
                raise LoiKho("loi mang: %s" % type(e).__name__)
            if r.status_code in (401, 403) and thu_lai and self._hoi_phuc is not None and _la_loi_token_cua_kho(r):
                thu_lai = False                       # chi thu lai MOT lan moi yeu cau: khong lap vo han
                try:
                    ok = bool(self._hoi_phuc())
                except Exception:
                    ok = False
                if ok:
                    c = self._co()
                    continue
            return r

    def danh_muc(self, kenh):
        r = self._get("/api/cap-nhat/danh-muc", params={"kenh": kenh})
        if r.status_code != 200:
            try:
                msg = r.json().get("loi", "")
            except ValueError:
                msg = ""
            raise LoiKho("kho tra %s %s" % (r.status_code, msg), r.status_code)
        try:
            return r.json()
        except ValueError:
            raise LoiKho("kho tra noi dung khong phai JSON", r.status_code)

    def khoa_goi(self, pb, kt, kenh):
        r = self._get("/api/cap-nhat/khoa-goi/%s/%s" % (pb, kt), params={"kenh": kenh})
        if r.status_code != 200:
            raise LoiKho("kho khong cap khoa goi (%s)" % r.status_code, r.status_code)
        return r.json()

    def tai_goi(self, pb, kt, kenh, dich_part, bao_tien_do=None, dung=None):
        """Tai ve `dich_part`, TIEP TUC neu da co mot phan (Range). `dung()` -> True de huy giua chung."""
        have = os.path.getsize(dich_part) if os.path.exists(dich_part) else 0
        r = self._get("/api/cap-nhat/goi/%s/%s" % (pb, kt), params={"kenh": kenh}, stream=True, timeout=60,
                      headers={"Range": "bytes=%d-" % have} if have else {})
        if r.status_code == 416:                                   # da du roi
            return
        if r.status_code not in (200, 206):
            raise LoiKho("kho khong cho tai goi (%s)" % r.status_code, r.status_code)
        if r.status_code == 200:
            have = 0
        tong = have + int(r.headers.get("Content-Length") or 0)
        with open(dich_part, "ab" if have else "wb") as f:
            for kh in r.iter_content(1 << 20):
                if dung and dung():
                    raise LoiKho("da huy tai goi")
                f.write(kh)
                have += len(kh)
                if bao_tien_do:
                    bao_tien_do(have, tong)
            f.flush()
            os.fsync(f.fileno())

    def bao_cao(self, hanh_dong, tu="", den="", ket_qua=""):
        try:
            c = self._co()
            requests.post(c["url"] + "/api/cap-nhat/bao-cao", json={"hanh_dong": hanh_dong, "tu": tu, "den": den, "ket_qua": ket_qua},
                          headers=self._h(c), timeout=10)
        except (LoiKho, requests.RequestException):
            pass                                                    # bao cao la phu - khong duoc lam hong viec chinh
