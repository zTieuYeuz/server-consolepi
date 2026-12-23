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
    z = DM.DANH_MUC["zabbix"]                                             # giai doan 2: Console quan agent Zabbix 2
    from consolesystem.core import zabbix as ZB
    assert z["ban"] == "8.0.0" and z["dich_vu"] == "Zabbix Agent 2" and z["hang_ky"] == "Zabbix SIA"
    assert z["sha256"] == "fce3ee0c5921b124ab6d8481bae5d3b822f0cb84ee761428c9db29ec0be7a237"
    assert z["url"] == "https://cdn.zabbix.com/zabbix/binaries/stable/8.0/8.0.0/zabbix_agent2-8.0.0-windows-amd64-openssl.msi"
    assert z["tep_ban"] == r"C:\Program Files\Zabbix Agent 2\zabbix_agent2.exe" and z["dich_vu_nhan"] == ("Zabbix Agent 2", "Zabbix Agent")
    assert z["don_sau_go"] == [r"C:\Program Files\Zabbix Agent 2", r"C:\Program Files\Zabbix Agent 2\psk.key"] and not hasattr(DM, "CHI_NHAN_RA")
    assert not DM.cu_hon(ZB.PHIEN_BAN, z["ban"]) and not DM.cu_hon(z["ban"], ZB.PHIEN_BAN) and "Zabbix Agent (" not in z["ten_go"] and "Plugins" not in z["ten_go"]      # agent khong moi hon may chu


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
    assert "Invoke-WebRequest" not in sc and "$exe = '%s'" % tep in sc and "Copy-Item" not in sc          # chay tai cho, khong chep sang %TEMP%
    assert sc.index("Get-AuthenticodeSignature") < sc.index("Invoke-CimMethod") and sc.index("-not $mk -and -not $quan") < sc.index("Invoke-CimMethod")
    with pytest.raises(RuntimeError):
        RD.script_client("mkabcdef1234", tep="C:\\x'; calc; '", kiem="")


def test_cai_wazuh_bi_chan_tren_pi(monkeypatch):
    from consolesystem.features.uem import uem_agent_ql as QL
    from consolesystem.integrations import rustdesk_may_chu as RD
    monkeypatch.setattr(QL, "tren_pi", lambda: True)
    monkeypatch.setattr(RD, "_may_chu", lambda *a: {})
    assert "Raspberry Pi" in QL.loi_khong_cai_duoc("wazuh", "cai") and QL.loi_khong_cai_duoc("wazuh", "go") == "" and QL.loi_khong_cai_duoc("rustdesk", "cai") == ""


def _mo_gia(du_lieu_agents, xoa):
    import io

    class Ph(io.BytesIO):
        pass

    def mo(r, timeout=0, context=None):
        u, m = r.full_url, r.get_method()
        if "authenticate" in u:
            return Ph(b"jwt")
        if m == "DELETE":
            xoa.append(u)
            return Ph(b"{}")
        return Ph(json.dumps({"data": {"affected_items": du_lieu_agents}}).encode())
    return mo


def test_xoa_ban_ghi_wazuh_chi_dung_ten_da_luu_ip_khop_khong_bao_gio_000(monkeypatch):
    import ssl
    from consolesystem.core import wazuh as WZ
    monkeypatch.setattr(ssl, "create_default_context", lambda **k: None)
    xoa = []
    ok, tb = WZ.xoa_agent_theo_ten("PC1", "mk", ip="10.0.0.5", mo=_mo_gia([{"id": "007", "ip": "10.0.0.5"}, {"id": "008", "ip": "10.9.9.9"}], xoa))
    assert ok and len(xoa) == 1 and xoa[0].endswith("agents_list=007") and "status=all" in xoa[0]
    xoa.clear()
    ok, tb = WZ.xoa_agent_theo_ten("PC1", "mk", ip="10.0.0.5", mo=_mo_gia([{"id": "009", "ip": "10.7.7.7"}], xoa))
    assert not ok and not xoa and "IP không khớp" in tb                    # ten bi gia / IP khac: khong xoa
    ok, tb = WZ.xoa_agent_theo_ten("manager", "mk", mo=_mo_gia([{"id": "000", "ip": "127.0.0.1"}], xoa))
    assert ok and not xoa                                                  # 000 la chinh manager
    ok, tb = WZ.xoa_agent_theo_ten("PC1", "mk", mo=_mo_gia([], xoa))
    assert ok and not xoa and "không có bản ghi" in tb


def test_script_chong_thu_muc_gia_va_dau_gia():
    from consolesystem.features.uem import uem_agent_ps as PS
    s = PS.ps_chuan_bi("0123456789abcdef")
    assert "S-1-5-18" in s and "ReparsePoint" in s and "throw 'Thư mục làm việc" in s and s.index("AnToan $g") < s.index("icacls.exe")
    for sc in (PS.ps_tham_do(), PS.ps_go("wazuh", False), PS.ps_cai_msi("wazuh", "0123456789abcdef", "nang", False)):
        assert "AnToan" in sc                                              # dau 'da quan' chi tin khi thu muc an toan
    assert "AnToan 'C:\\ProgramData\\ConsoleSystem\\agent-ql') -and (Test-Path" in PS.ps_go("rustdesk", False)


def test_go_wazuh_loi_xoa_manager_thi_giu_ten_agent(tmp_path, monkeypatch):
    monkeypatch.setenv("CONSOLE_PI_DATA", str(tmp_path))
    from consolesystem.core import wazuh as WZ
    from consolesystem.features.uem import uem_agent_ql as QL
    from ui import tk_dulieu as DL
    DL.MAY.sua(lambda ds: ds.append({"id": "mx", "ip": "10.0.0.5", "ten": "MX"}))
    QL._sua(lambda d: d["quan"].setdefault("mx", {}).__setitem__("wazuh", {"ban": "5.0.0", "luc": 1, "ten_agent": "MX"}))
    monkeypatch.setattr(WZ, "bao_dam_bi_mat", lambda: {"WAZUH_MANAGER_API_PASSWORD": "x"})
    monkeypatch.setattr(WZ, "xoa_agent_theo_ten", lambda *a, **k: (False, "loi gia"))
    ok, tb = QL._cap_nhat_sau("mx", "wazuh", "go", "MX", "")
    assert not ok and QL._doc()["quan"]["mx"]["wazuh"]["ten_agent"] == "MX"     # con ten de thu lai
    monkeypatch.setattr(WZ, "xoa_agent_theo_ten", lambda *a, **k: (True, ""))
    assert QL._cap_nhat_sau("mx", "wazuh", "go", "MX", "")[0] and "wazuh" not in QL._doc()["quan"]["mx"]


def test_go_rustdesk_xet_ket_qua_tren_may_khong_tin_ma_thoat():
    """Thu that 22/12/2026: bo go RustDesk 1.5.0 tra ma 1 du da go sach."""
    from consolesystem.features.uem import uem_agent_ps as PS
    s = PS.ps_go("rustdesk", True)
    assert s.index("--uninstall") < s.index("if ($con)") < s.index("$c = 0\n}") and "vẫn còn trên máy" in s
    assert "-not $co -and -not $mk" in s and "if ($co) {" in s
    assert s.count("{") == s.count("}")
