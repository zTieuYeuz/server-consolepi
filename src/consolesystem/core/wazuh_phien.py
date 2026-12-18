# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Wazuh qua ten phu (Cloudflare): cookie Console KHONG sang ten khac nen Console CHUYEN PHIEN mot lan.
  1) Console (nguoi da dang nhap + du quyen) sinh MA ngan han (<= 60 giay, dung 1 lan) gan nguoi dung + phien Console (sid);
  2) nginx cua nguon Wazuh doi ma lay COOKIE rieng cua nguon Wazuh (ngau nhien, chi luu bam SHA-256 o day);
  3) moi request toi Wazuh nginx van hoi Console (auth_request) -> tra_phien() + kiem quyen THAT lai (quyen/khoa/doi mat khau/MFA doi -> vo hieu ngay);
  4) dang xuat Console / thu quyen -> thu_hoi_*() xoa ban ghi;
  5) song THEO phien Console: ma/cookie chi hop le voi DUNG ten phu (Host) da cap, va het khi phien Console nhan roi qua `nhan_roi` giay (Console bao hoat dong qua ghi_hoat_dong) hoac sau tran HAN_TUYET_DOI.
Kho la TEP JSON co khoa tep (flock): nhieu tien trinh/luong deu an toan, 'dung 1 lan' la nguyen tu. Chi luu bam, khong luu ma/cookie goc."""
import contextlib
import fcntl
import hashlib
import json
import os
import re
import secrets
import time

from consolesystem.core import duongdan as DD
from consolesystem.core.store import ghi_nguyen_tu

HAN_MA = 60                      # giay
HAN_TUYET_DOI = 7 * 86400        # tran cung cua mot phien chuyen (= permanent_session_lifetime cua Console); han thuc te la nhan roi cua phien Console
TEN_COOKIE = "__Host-cs-wz"
_HEX = re.compile(r"[0-9a-f]{64}")
_MAX = 2000                      # chan do day kho toan cuc: day thi bo cai CU NHAT (khong tu choi nguoi moi)
TOI_DA_MA_UID = 5                # moi nguoi: toi da 5 ma cung luc, 20 phien (qua thi bo cai cu nhat): mot nguoi khong lam day kho cua nguoi khac


def _tep():
    return os.path.join(DD.THU_MUC_DU_LIEU, "wazuh-phien.json")


def _bam(x):
    return hashlib.sha256(x.encode()).hexdigest()


@contextlib.contextmanager
def _kho(bay_gio=None, ghi=True):
    """Khoa tep -> doc -> (yield dict) -> ghi lai. Tep hong/khong co -> kho rong (an toan: moi ma/phien cu mat, nguoi dung xin lai)."""
    os.makedirs(os.path.dirname(_tep()), mode=0o755, exist_ok=True)
    fd = os.open(_tep() + ".khoa", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if ghi else fcntl.LOCK_SH)
        try:
            with open(_tep(), encoding="utf-8") as f:
                d = json.load(f)
            if not isinstance(d, dict) or not isinstance(d.get("ma"), dict) or not isinstance(d.get("phien"), dict):
                raise ValueError("sai dang")
        except (OSError, ValueError):
            d = {"ma": {}, "phien": {}}
        bay_gio = bay_gio or time.time()
        d["ma"] = {k: v for k, v in d["ma"].items() if v.get("het", 0) > bay_gio}
        d["phien"] = {k: v for k, v in d["phien"].items() if v.get("het", 0) > bay_gio}
        truoc = json.dumps(d, sort_keys=True)
        yield d
        if ghi and json.dumps(d, sort_keys=True) != truoc:      # chi ghi khi co doi: tra_phien (moi request) va ghi_hoat_dong (moi phut) khong fsync vo ich, tranh bi lam nghen bang cookie gia
            ghi_nguyen_tu(_tep(), json.dumps(d).encode(), 0o600)
    finally:
        os.close(fd)


def tao_ma(uid, ten, ver, mfa_ok, sid, host, bay_gio=None):
    """Ma dung 1 lan (hex 64 ky tu) gan nguoi dung + phien Console `sid` + ten phu `host` (chi doi duoc tai dung host nay). Tra ma, hoac None neu kho day."""
    t = bay_gio or time.time()
    ma = secrets.token_hex(32)
    with _kho(t) as d:
        _xoa(d, lambda r: r.get("sid") == sid, ("ma",))          # phien Console nay xin ma moi -> ma cu cua no (chua dung) bo
        _chen(d, "ma", _bam(ma), {"uid": uid, "ten": ten, "ver": ver, "mfa_ok": bool(mfa_ok), "sid": sid, "host": host, "hd": t, "het": t + HAN_MA}, TOI_DA_MA_UID)
    return ma


def doi_ma(ma, host, nhan_roi, bay_gio=None):
    """Nguyen tu: ma hop le, chua dung, chua het han, DUNG host da cap, phien Console chua nhan roi qua `nhan_roi` -> XOA ma, tao phien, tra (cookie, Max-Age giay); khac -> None.
    Ma sai host van bi xoa (da lo ra o noi khac = coi nhu hong)."""
    if not isinstance(ma, str) or not _HEX.fullmatch(ma):
        return None
    t = bay_gio or time.time()
    with _kho(t) as d:
        r = d["ma"].pop(_bam(ma), None)
        if r is None or r["het"] <= t or r["host"] != host or t - r["hd"] > nhan_roi:
            return None
        ck = secrets.token_hex(32)
        _chen(d, "phien", _bam(ck), {**{k: r[k] for k in ("uid", "ten", "ver", "mfa_ok", "sid", "host", "hd")}, "het": t + HAN_TUYET_DOI}, 20)
    return ck, HAN_TUYET_DOI          # Max-Age cua cookie = tran cung; han thuc (nhan roi) do server kiem moi request


def tra_phien(cookie, host, nhan_roi, bay_gio=None):
    """Ban ghi phien {uid, ten, ver, mfa_ok, sid} hoac None (khong co/het han/sai dang/sai host/phien Console nhan roi qua `nhan_roi`). Chi DOC (kiem quyen that nam o auth.py)."""
    if not isinstance(cookie, str) or not _HEX.fullmatch(cookie):
        return None
    t = bay_gio or time.time()
    with _kho(t, ghi=False) as d:
        r = d["phien"].get(_bam(cookie))
    if r is None or r["het"] <= t or r["host"] != host or t - r["hd"] > nhan_roi:
        return None
    return {k: r[k] for k in ("uid", "ten", "ver", "mfa_ok", "sid")}


def ghi_hoat_dong(sid, bay_gio=None):
    """Console bao: phien `sid` vua co thao tac that -> keo dai moc nhan roi cua ma/cookie Wazuh gan no (khong co ban ghi thi khong ghi gi)."""
    t = bay_gio or time.time()
    with _kho(t) as d:
        for loai in ("ma", "phien"):
            for r in d[loai].values():
                if r.get("sid") == sid:
                    r["hd"] = t


def thu_hoi_sid(sid):
    """Dang xuat Console: xoa moi ma + phien gan phien Console nay. Tra so ban ghi da xoa."""
    if not sid:
        return 0
    with _kho() as d:
        return _xoa(d, lambda r: r.get("sid") == sid)


def thu_hoi_uid(uid):
    """Thu quyen/khoa/xoa nguoi dung: xoa moi ma + phien cua nguoi do."""
    with _kho() as d:
        return _xoa(d, lambda r: r.get("uid") == uid)


def thu_het():
    with _kho() as d:
        return _xoa(d, lambda r: True)


def _chen(d, loai, khoa, rec, toi_da_uid):
    """Them ban ghi; vuot gioi han cua nguoi do (roi cua ca kho) thi bo cai het han SOM NHAT (ban ghi moi co han muon nhat nen o lai)."""
    d[loai][khoa] = rec
    for loc, toi_da in ((lambda v: v["uid"] == rec["uid"], toi_da_uid), (lambda v: True, _MAX)):
        ds = sorted((k for k, v in d[loai].items() if loc(v)), key=lambda k: d[loai][k]["het"])
        for k in ds[:max(0, len(ds) - toi_da)]:
            d[loai].pop(k, None)


def _xoa(d, dieu_kien, loai_xoa=("ma", "phien")):
    n = 0
    for loai in loai_xoa:
        for k in [k for k, v in d[loai].items() if dieu_kien(v)]:
            del d[loai][k]
            n += 1
    return n
