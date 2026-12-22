"""Quan ly agent may tram (giai doan 1): danh muc, bo dung PowerShell, loc khoa; kich ban HTTP + kenh viec o tests/web_agent_ql.py (tien trinh rieng)."""
import json
import os
import re
import subprocess
import sys

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))


def test_kich_ban_web_quan_ly_agent(tmp_path):
    from ui import dichuyen as DM
    goc = str(tmp_path / "cs")
    DM.tao_bo_cuc_moi(goc)
    r = subprocess.run([sys.executable, os.path.join(GOC, "tests", "web_agent_ql.py")], capture_output=True, text=True,
                       env=dict(os.environ, CONSOLE_PI_DATA=goc), timeout=400)
    dong = [x for x in r.stdout.splitlines() if x.startswith("KETQUA ")]
    assert dong, r.stdout[-1500:] + r.stderr[-1500:]
    kq = json.loads(dong[0][7:])
    sai = {k: v for k, v in kq.items() if v is not True}
    assert not sai, (sai, r.stderr[-800:])
    assert len(kq) >= 70


def test_danh_muc_day_du_va_dung_ban_ghim():
    from consolesystem.core import wazuh as WZ
    from consolesystem.features.uem import uem_agent_dm as DM
    from consolesystem.integrations import rustdesk_may_chu as RD
    assert DM.kiem_danh_muc() == []
    w, r = DM.DANH_MUC["wazuh"], DM.DANH_MUC["rustdesk"]
    assert w["ban"] == WZ.PHIEN_BAN == "5.0.0" and w["dich_vu"] == "WazuhSvc" and w["hang_ky"] == "Wazuh, Inc"
    assert w["sha256"] == "c20319cc6a33f226e7562367c41f362c24f53c2ebc8d1eda6ac6642d9f962be0" and w["url"].endswith("/5.x/windows/wazuh-agent-5.0.0.msi")
    assert r["ban"] == RD.VER_CLIENT and r["sha256"] == RD.SHA_CLIENT and r["url"] == RD.URL_CLIENT and r["hang_ky"] == "Purslane" and r["dich_vu"] == "RustDesk"
    assert r["don_sau_go"] == [r"C:\Windows\ServiceProfiles\LocalService\AppData\Roaming\RustDesk"]
    assert 3010 in w["ma_thoat_ok"] and 1641 in w["ma_thoat_ok"] and 1603 not in w["ma_thoat_ok"]
    assert "zabbix" not in DM.DANH_MUC                                    # giai doan 1: Zabbix chi nhan ra


def test_so_sanh_ban():
    from consolesystem.features.uem import uem_agent_dm as DM
    assert DM.cu_hon("4.14.0", "5.0.0") and DM.cu_hon("5.0.0.123", "5.0.1") and not DM.cu_hon("5.0.0.999", "5.0.0") and not DM.cu_hon("", "5.0.0") and not DM.cu_hon("v5.1.0", "5.0.0")


def test_script_khong_chua_khoa_khong_bat_nhat_ky_chi_tiet():
    from consolesystem.features.uem import uem_agent_ps as PS
    rid = "0123456789abcdef"
    for ma in ("wazuh", "rustdesk"):
        for s in (PS.ps_go(ma, True), PS.ps_go(ma, False), PS.ps_tham_do(), PS.ps_chuan_bi(rid), PS.ps_don_tam(rid)):
            assert "/l*" not in s and "WAZUH_ENROLLMENT_TOKEN=" not in s
    for che in ("cai", "nang"):
        s = PS.ps_cai_msi("wazuh", rid, che, False)
        assert "/l*" not in s and "/lv" not in s
        assert ("tk.dat" in s) == (che == "cai")                    # khoa MSI chi doc tu TEP (roi xoa), khong nam trong script
        assert s.index("Get-FileHash") < s.index("Start-Process") and "Valid" in s and "StartsWith('Wazuh, Inc'" in s
        assert "Remove-Item -LiteralPath $f -Force" in s            # sai bam / chu ky: xoa tep
    c = PS.ps_cai_msi("wazuh", rid, "cai", False)
    assert c.index("Remove-Item -LiteralPath 'C:\\ProgramData\\ConsoleSystem\\agent-ql\\%s\\tk.dat'" % rid) < c.index("Start-Process")
    assert "S-1-5-18" in PS.ps_chuan_bi(rid) and "S-1-5-32-544" in PS.ps_chuan_bi(rid) and "inheritance:r" in PS.ps_chuan_bi(rid)


@pytest.mark.parametrize("xau", ["x'; calc #", "../..", "0123456789abcdeg", "", "0123456789ABCDEF", "0123456789abcde"])
def test_ten_thu_muc_tam_chong_chen_lenh(xau):
    from consolesystem.features.uem import uem_agent_ps as PS
    with pytest.raises(ValueError):
        PS.thu_muc_tam(xau)


def test_doc_ket_qua_chiu_duoc_rac():
    from consolesystem.features.uem import uem_agent_ps as PS
    assert PS.doc_kq("abc\nKQ|OK|0\n") == ("OK", "0")
    assert PS.doc_kq("KQ|HACK|x")[0] == "LOI" and PS.doc_kq("", "loi gi do")[0] == "LOI"
    assert PS.doc_kq("KQ|OK|1\nrac cuoi\nKQ|MSI|1603")[0] == "MSI"
    ten, ag = PS.doc_tham_do("MAY|PC1\nAG|wazuh|chay|5.0.0|1\nAG|x|bay|1|1\nrac\nAG|rustdesk|chua||0")
    assert ten == "PC1" and set(ag) == {"wazuh", "rustdesk"} and ag["wazuh"] == {"tt": "chay", "ban": "5.0.0", "da_quan": True}
    for ma in (1603, 1618, 1619, 1620):
        assert str(ma) in PS.noi_dung_msi("wazuh", str(ma))
    assert "khởi động lại" not in PS.noi_dung_msi("wazuh", "1603")


def test_loc_khoa_khoi_chuoi():
    from consolesystem.features.uem import uem_agent_ql as QL
    t = "eyJhbGciOi.abcdefghijklmnop.qrstuv"
    assert t not in QL.sach('msiexec WAZUH_ENROLLMENT_TOKEN="%s"' % t) and t not in QL.sach("loi " + t, t)
    assert "abc12345" not in QL.sach("x --password 'abc12345'") and "abc12345" not in QL.sach("mat khau abc12345 sai", "abc12345")
    assert QL.sach("binh thuong") == "binh thuong"


def test_script_rustdesk_dung_tep_da_kiem_khong_tai_tu_mang(monkeypatch):
    from consolesystem.features.uem import uem_agent_ps as PS
    from consolesystem.integrations import rustdesk_may_chu as RD
    monkeypatch.setattr(RD, "_may_chu", lambda h=None, r=None, k=None: {"host": "h", "khoa": "K" * 43, "ghi": "N", "hw": "Y", "rv": "h:1", "id": "h", "relay": "h"})
    tep = PS.thu_muc_tam("0123456789abcdef") + "\\bo-cai.exe"
    kiem = PS.chan_co_san("rustdesk", False, "cai") + PS.kiem_doan(tep, "a" * 64, "Purslane")
    sc = RD.script_client("mkabcdef1234", url=RD.URL_CLIENT, sha=RD.SHA_CLIENT, tep=tep, kiem=kiem)
    assert "Invoke-WebRequest" not in sc and "Copy-Item -LiteralPath '%s'" % tep in sc
    assert sc.index("Get-AuthenticodeSignature") < sc.index("Invoke-CimMethod") and sc.index("-not $mk -and -not $quan") < sc.index("Invoke-CimMethod")
    with pytest.raises(RuntimeError):
        RD.script_client("mkabcdef1234", tep="C:\\x'; calc; '", kiem="")


def test_cai_wazuh_bi_chan_tren_pi(monkeypatch):
    from consolesystem.features.uem import uem_agent_ql as QL
    monkeypatch.setattr(QL, "tren_pi", lambda: True)
    assert "Raspberry Pi" in QL.loi_khong_cai_duoc("wazuh", "cai") and QL.loi_khong_cai_duoc("wazuh", "go") == "" and QL.loi_khong_cai_duoc("rustdesk", "cai") == ""
