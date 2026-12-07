"""2.0.13: bon mau bao cao may tram lam san (may lau khong bao cao, o gan day, van de bao mat, o chua bat BitLocker) - chi dung du lieu may dang gui."""
import csv
import io
import os
import sys
import time

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from test_v2011_rdp_phien import ENV, app, dn, kho  # noqa: E402,F401

MOI = ("lau-khong-bao-cao", "o-gan-day", "van-de-bao-mat", "chua-bitlocker")


def o(label, usage, bl="Encrypted", kieu=3):
    return {"label": label, "usage": usage, "bitlocker_status": bl, "size_in_units": "100 GB", "remaining_space_in_units": "%d GB" % (100 - usage),
            "filesystem": "NTFS", "drive_type": kieu}


def may(ten, ngay_truoc=0, disks=(), av=None, fw=(), smb1="Disabled", **them):
    d = {"id": ten, "ten": ten, "ip": "10.0.0.1", "tai_khoan_id": "tk", "bao_cao_luc": time.time() - ngay_truoc * 86400,
         "bao_cao": {"hostname": ten, "logicaldisks": list(disks), "firewall": list(fw), "smb1": smb1,
                     "antivirus": {"name": "Defender", "is_active": True, "is_updated": True} if av is None else av}}
    d.update(them)
    return d


MAY = [
    may("TOT", disks=[o("C:", 50)]),
    may("CU", ngay_truoc=3, disks=[o("C:", 40)]),
    may("CHUA-BAO", bao_cao=None, bao_cao_luc=0),
    may("TAT", ngay_truoc=30, giam_sat=False, disks=[o("C:", 99, "Unencrypted")], av={"name": "", "is_active": False}),
    may("DAY", disks=[o("C:", 90, "Unencrypted"), o("D:", 95), o("E:", 100, "Unknown", kieu=5)]),
    may("HO", av={"name": "Defender", "is_active": False, "is_updated": True}, fw=[{"ten": "Public", "bat": False}], smb1="Enabled", disks=[o("C:", 10, "Unknown")]),
]


@pytest.fixture
def uem(app, monkeypatch):
    from ui import tk_dulieu as DL
    monkeypatch.setattr(DL.MAY, "doc", lambda: [dict(m) for m in MAY])
    c, _ = dn(app, "sa.root", [], super_admin=True)
    return c


def tai(c, ten):
    r = c.get("/uem/bao-cao/%s.csv" % ten, environ_overrides=ENV)
    assert r.status_code == 200 and r.mimetype == "text/csv"
    dong = list(csv.reader(io.StringIO(r.get_data(as_text=True).lstrip("﻿"))))
    return dong[0], dong[1:]


def test_trang_bao_cao_co_du_mau_moi_va_ban_tieng_anh(uem):
    t = uem.get("/uem/bao-cao", environ_overrides=ENV).get_data(as_text=True)
    for ten in MOI:
        assert "/uem/bao-cao/%s.csv" % ten in t
    uem.set_cookie("cs-lang", "en")
    en = uem.get("/uem/bao-cao", environ_overrides=ENV).get_data(as_text=True)
    assert "Machines not reporting" in en and "Drives without BitLocker" in en


def test_lau_khong_bao_cao(uem):
    cot, hang = tai(uem, "lau-khong-bao-cao")
    assert cot[0] == "Máy" and {h[0] for h in hang} == {"CU", "CHUA-BAO"}
    theo = {h[0]: h for h in hang}
    assert theo["CHUA-BAO"][2] == "Chưa từng báo cáo" and theo["CU"][3] == "3"


def test_o_gan_day_tu_90_phan_tram_bo_o_dia_quang(uem):
    _, hang = tai(uem, "o-gan-day")
    assert [(h[0], h[1]) for h in hang] == [("DAY", "D:"), ("DAY", "C:")]


def test_van_de_bao_mat(uem):
    _, hang = tai(uem, "van-de-bao-mat")
    assert [h[0] for h in hang] == ["HO"]
    assert "Diệt virus đang tắt" in hang[0][2] and "Public" in hang[0][2] and "SMB1" in hang[0][2]


def test_o_chua_bat_bitlocker(uem):
    _, hang = tai(uem, "chua-bitlocker")
    assert [(h[0], h[1]) for h in hang] == [("DAY", "C:")]
