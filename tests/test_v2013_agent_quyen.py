# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Thu muc du lieu cua agent (%ProgramData%\\ConsoleSystem) phai duoc lay lai quyen TRUOC khi dung.

Loi that: nguoi dung thuong tao san thu muc nay thi van la CHU so huu sau khi cai (icacls khong doi chu), tu cap lai quyen ghi
bat cu luc nao trong khi dich vu SYSTEM bien dich va chay tep tu do. Kiem tren chuoi script/ma nguon (may chay test khong phai Windows).
"""
import re
import shutil
import subprocess

import pytest

from consolesystem.features.uem import uem_agent as UA
from consolesystem.features.uem import uem_agent_cs as CS
from consolesystem.features.uem import uem_agent_goi as UG

CERT = {"pfx": b"pfx", "mat_khau": "x" * 16}


def _cai():
    return UA.ps_cai("https://192.0.2.10:8443", "abc123", CERT, ca_pem="CA-GIA")


def _than_cai():
    """Script cai, bo phan ma C# nhung (de tim lenh PowerShell khong dinh chuoi trong C#)."""
    s = _cai()
    a = s.index("$cs = @'\n") + len("$cs = @'\n")
    return s[:a] + s[s.index("\n'@\n", a):]


def test_khoa_thu_muc_truoc_moi_lan_ghi():
    """Thu muc moi tao o ten rieng roi DOI TEN vao cho: CreateDirectory tren ten dang co khong ap quyen (bi chiem cho)."""
    s = _than_cai()
    assert "[IO.Directory]::CreateDirectory($data" not in s
    vao_cho = s.index("[IO.Directory]::Move($tam, $data)")
    assert s.index("[IO.Directory]::CreateDirectory($tam, $ds)") < vao_cho
    for ghi in ("[IO.File]::WriteAll", "& $csc", "New-Item -ItemType Directory"):
        assert vao_cho < s.index(ghi), ghi
    assert "O:BAD:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)" in s


def test_tu_choi_lien_ket_truoc_khi_dung_toi():
    s = _than_cai()
    kiem = s.index("if (LaLienKet $data)")
    assert kiem < s.index("[IO.Directory]::CreateDirectory($tam, $ds)")
    assert kiem < s.index("icacls")
    assert "ST=LOI" in s[kiem:kiem + 300]


def test_thu_muc_co_san_luon_bi_thay_khong_sua_tai_cho():
    s = _than_cai()
    assert "[IO.Directory]::Move($data, $c)" in s
    assert "S-1-5-18" in s and "S-1-5-32-544" in s
    assert not re.search(r"Remove-Item[^\n]*\$data[^\n]*-Recurse", s)
    assert "/T " not in s and "/reset" not in s   # khong quet cay do nguoi khac dung
    # ban cu chi xoa khi von thuoc quan tri (chua khoa rieng); cua nguoi khac thi de nguyen
    assert re.search(r"if \(\$cu -and \(ChuTin \$cu\)\)[^\n]*Delete\(\$cu, \$true\)", s)


def test_go_agent_khong_xoa_xuyen_lien_ket():
    assert not re.search(r"Remove-Item[^\n]*ProgramData[^\n]*-Recurse", UA.PS_GO)
    assert "[IO.Directory]::Delete((Join-Path $env:ProgramData 'ConsoleSystem'), $true)" in UA.PS_GO


def test_passkey_chi_doc_tep_cua_quan_tri():
    s = UG._script("https://192.0.2.10:8443", "A" * 64, "m" * 24, "thu", pk="p1:1000:" + "a" * 32 + ":" + "b" * 64)
    doc = next(d for d in s.splitlines() if "$need = (Get-Content" in d)
    assert "GetOwner" in doc and doc.index("GetOwner") < doc.index("Get-Content")
    assert "S-1-5-32-544" in doc
    cs = CS.nguon()
    than = cs[cs.index("static string LocalPk()"):][:400]
    assert than.index("if (!ChuTin(f)) return") < than.index("LoadJson(f)")


def _khoi_khoa():
    cs = CS.nguon()
    return cs[cs.index("static bool KhoaDuLieu()"):cs.index("static void Init()")]


def test_agent_da_cai_lay_lai_thu_muc_truoc_khi_dung():
    cs = CS.nguon()
    start = cs[cs.index("protected override void OnStart"):][:900]
    assert start.index("!KhoaDuLieu()") < start.index("Init()")
    khoa = _khoi_khoa()
    assert khoa.index("LaLienKet(Data)") < khoa.index("Directory.CreateDirectory")
    for can in ("Directory.Move(Data, cu)", "Directory.Move(moi, Data)", "(OI)(CI)(W)", "(OI)(CI)(RX)", "File.Delete(f)"):
        assert can in khoa, can


def test_agent_kiem_ca_cay_khong_chi_chu_goc():
    cs = CS.nguon()
    sach = cs[cs.index("static bool Sach()"):cs.index("static bool KhoaDuLieu()")]
    for can in ("!Directory.Exists(Data)", "ChuTin(Data)", "AreAccessRulesProtected", "S-1-5-32-544", "LaLienKet(c)", '"tmp", "profiles"'):
        assert can in sach, can
    assert '"nd"' not in sach   # nd\\ do nguoi dung ghi, khong phai dau hieu bi chiem


def test_agent_khong_lam_gi_may_lanh_va_khong_xoa_thu_muc_cu():
    khoa = _khoi_khoa()
    assert "if (Sach()) return true;" in khoa
    assert "Directory.Delete(Data" not in khoa and "Directory.Delete(cu" not in khoa


def _chep():
    cs = CS.nguon()
    return cs[cs.index("static void Chep("):cs.index("static bool Sach()")]


def test_tep_chep_sang_phai_cua_quan_tri_ke_ca_cau_hinh_va_chung_chi():
    """config/ca/pfx quyet dinh agent nghe may chu nao: tep cua nguoi dung thuong ma chep sang la ho dieu khien dich vu SYSTEM."""
    chep = _chep()
    assert "fs.GetAccessControl()" in chep and "FileShare.Read" in chep      # xet chu tren dung tep da mo, khong xet ten roi doc sau
    assert chep.index("ChuDuocTin(") < chep.index("fs.CopyTo(")
    assert "phaiTinChu" not in chep
    khoa = _khoi_khoa()
    for t in ("config.json", "ca.pem", "client.pfx", "passkey.json", "agent-user.ps1", "state.dat"):
        assert t in khoa, t
    assert khoa.index("can cai lai agent") < khoa.index("Directory.Move(Data, cu)")   # thieu bo ba tin duoc thi khong doi gi
    assert "(R)" in khoa


def test_tai_khoan_quan_tri_rieng_da_cai_van_duoc_tin():
    """Chu tep trong Program Files\\ConsoleSystem (nguoi dung thuong khong ghi duoc vao do) cung la chu hop le: khong lam chet agent lanh."""
    cs = CS.nguon()
    tin = cs[cs.index("static bool ChuDuocTin("):][:700]
    assert "SpecialFolder.ProgramFiles" in tin
    s_ = _than_cai()
    assert re.search(r"\$tin \+= [^\n]*\$prog", s_)


def test_doi_ten_khong_ngu_giua_doi_ke_chen_va_doi_vao_cho():
    khoa = _khoi_khoa()
    vong = khoa[khoa.index("for (int i = 0; ; i++)"):][:500]
    assert re.search(r"if \(Directory\.Exists\(Data\)\) Directory\.Move\(Data, [^;]+;\s*Directory\.Move\(moi, Data\);", vong)
    assert vong.index("Directory.Move(moi, Data)") < vong.index("Thread.Sleep")


def test_hong_giua_chung_thi_tra_thu_muc_cu_ve():
    khoa = _khoi_khoa()
    assert "Directory.Move(cu, Data)" in khoa and '".moi-*"' in khoa
    assert khoa.index("client.pfx.bak") < len(khoa)
    s_ = _than_cai()
    xoa = s_.index("[IO.Directory]::Delete($cu, $true)")
    assert s_.index("Start-Service ConsoleSystemAgent\nStart-ScheduledTask") < xoa < s_.index("'ST=DA_LAM")
    assert "} finally {" in s_ and "[IO.Directory]::Move($cu, $data)" in s_[s_.index("} finally {"):]


@pytest.mark.skipif(not shutil.which("mcs"), reason="khong co mcs")
def test_ma_agent_bien_dich_duoc_voi_csharp_5(tmp_path):
    src = tmp_path / "agent.cs"
    src.write_text(CS.nguon(), encoding="utf-8")
    r = subprocess.run(["mcs", "-langversion:5", "-target:winexe", "-out:%s" % (tmp_path / "a.exe"), "-r:System.ServiceProcess.dll",
                        "-r:System.Web.Extensions.dll", "-r:System.Windows.Forms.dll", "-r:System.Drawing.dll", str(src)],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
