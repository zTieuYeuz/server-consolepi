"""Ra soat bao mat doc lap (Quan ly agent GD1): tan cong that o tests/web_agent_ql_ra.py (tien trinh rieng) + kiem chuoi cho cac script PowerShell
(CHUA chay tren Windows that: chi kiem noi dung script sinh ra)."""
import json
import os
import subprocess
import sys

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))


GIA = {"host": "h", "khoa": "K" * 43, "ghi": "N", "hw": "Y", "rv": "h:1", "id": "h", "relay": "h"}


def _ps():
    from consolesystem.features.uem import uem_agent_ps as PS
    return PS


def test_kich_ban_tan_cong_web(tmp_path):
    from ui import dichuyen as DM
    goc = str(tmp_path / "cs")
    DM.tao_bo_cuc_moi(goc)
    r = subprocess.run([sys.executable, os.path.join(GOC, "tests", "web_agent_ql_ra.py")], capture_output=True, text=True,
                       env=dict(os.environ, CONSOLE_PI_DATA=goc, TMPDIR=str(tmp_path)), timeout=400)      # TMPDIR rieng: muc kiem "tep token da xoa" khong thay tep cua test chay song song
    dong = [x for x in r.stdout.splitlines() if x.startswith("KETQUA ")]
    assert dong, r.stdout[-1500:] + r.stderr[-1500:]
    kq = json.loads(dong[0][7:])
    sai = {k: v for k, v in kq.items() if v is not True}
    assert not sai, sai
    assert len(kq) >= 25


def test_kiem_tep_kiem_ca_chuoi_thu_muc_cha_va_khong_lien_ket(monkeypatch):
    PS = _ps()
    from consolesystem.integrations import rustdesk_may_chu as RD
    monkeypatch.setattr(RD, "_may_chu", lambda h=None, r=None, k=None: GIA)
    tep = PS.DM.THU_MUC_MAY + "\\" + "0123456789abcdef" + "\\bo-cai.msi"
    for s in (PS.ps_kiem_tep(tep, "a" * 64, "Wazuh, Inc"), PS.ps_cai_msi("wazuh", "0123456789abcdef", "cai", False),
              RD.script_client("mk12345678", tep=tep, kiem=PS.chan_co_san("rustdesk", False, "cai") + PS.kiem_doan(tep, "a" * 64, "Purslane"))):
        assert "function AnToanTep" in s
        assert s.index("AnToanTep $f") < s.index("Get-FileHash")          # chuoi thu muc tin cay phai duoc kiem TRUOC khi bam / chay


def test_chuan_bi_kiem_thu_muc_cha():
    PS = _ps()
    s = PS.ps_chuan_bi("0123456789abcdef")
    assert "Split-Path -LiteralPath $g)" in s and s.index("Split-Path -LiteralPath $g)") < s.index("New-Item")


def test_rustdesk_chay_tai_cho_khong_chep_sang_temp(monkeypatch):
    PS = _ps()
    from consolesystem.integrations import rustdesk_may_chu as RD
    monkeypatch.setattr(RD, "_may_chu", lambda h=None, r=None, k=None: GIA)
    tep = PS.DM.THU_MUC_MAY + "\\" + "0123456789abcdef" + "\\bo-cai.exe"
    s = RD.script_client("mk12345678", tep=tep, kiem=PS.kiem_doan(tep, "a" * 64, "Purslane"))
    assert "$env:TEMP" not in s and "Copy-Item" not in s
    assert "$exe = '%s'" % tep in s


def test_don_tam_bao_loi_that_va_don_thu_muc_mo_coi():
    PS = _ps()
    s = PS.ps_don_tam("0123456789abcdef")
    assert "Test-Path" in s and "KQ|LOI|" in s
    c = PS.ps_chuan_bi("0123456789abcdef")
    assert "AddHours" in c and "Remove-Item" in c and c.index("AddHours") < c.index("New-Item -ItemType Directory -Path $d")


def test_dau_da_quan_ghi_ngay_sau_msiexec_truoc_khi_cho_dich_vu():
    s = _ps().ps_cai_msi("wazuh", "0123456789abcdef", "cai", False)
    assert s.index("Set-Content -LiteralPath $dau") < s.index("Start-Service")


def test_tham_do_khong_nhan_ma_la_tu_may_tram():
    PS = _ps()
    ten, ag = PS.doc_tham_do("MAY|x\nAG|wazuh|chay|1|1\nAG|<b>|chay|1|1\nAG|console|chay|1|1\nAG|zabbix|chua||0")
    assert set(ag) == {"wazuh", "zabbix"}


def test_ghi_may_giu_dau_gan_tay_va_khong_ha_cap_may_da_quan(monkeypatch):
    from consolesystem.integrations import rustdesk_may_chu as RD
    cfg = {"may": {}}
    monkeypatch.setattr(RD, "doc_cfg", lambda: cfg)
    monkeypatch.setattr(RD, "luu_cfg", lambda c: None)
    monkeypatch.setattr(RD, "mk_chung", lambda: "")
    RD.ghi_may("a", "111222333", tay=True)
    RD.ghi_may("a", "111222333")                      # ghi lai khong tay: van la gan tay
    assert cfg["may"]["a"].get("tay")
    cfg["may"]["b"] = {"id": "999888777", "mk": "x"}  # Console da cai
    RD.ghi_may("b", "999888777", tay=True)            # gan tay de len: khong ha cap
    assert not cfg["may"]["b"].get("tay")


def test_split_path_dung_cu_phap_powershell_5_1():
    """-LiteralPath va -Parent khac nhom tham so: PowerShell 5.1 bao loi, moi lan cai deu dung."""
    PS = _ps()
    rid = "0123456789abcdef"
    for s in (PS.ps_tham_do(), PS.ps_chuan_bi(rid), PS.ps_cai_msi("wazuh", rid, "cai", False), PS.ps_go("wazuh", True), PS.ps_dau_da_quan("rustdesk", rid)):
        assert "Split-Path" in s
        assert not [d for d in s.splitlines() if "Split-Path -LiteralPath" in d and "-Parent" in d]
