"""L2: dich vu SYSTEM cua agent khong duoc xoa / ghi truc tiep tep trong nd\\ (Users ghi duoc) va pub\\ ; moi thao tac qua XoaAnToan / GhiAnToan (kiem tren tay cam, khong theo lien ket)."""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))


def _nguon():
    from consolesystem.features.uem import uem_agent_cs as C
    return C.SOURCE


def test_khong_con_xoa_ghi_truc_tiep_o_thu_muc_nguoi_dung():
    s = _nguon()
    for xau in ("File.Delete(flag)", "File.Delete(dflag)", "File.WriteAllText(Path.Combine(PubDir", "File.Delete(f); File.Move(t, f)"):
        assert xau not in s, xau
    # moi dong xoa/ghi co nhac toi NdDir / PubDir (hoac wu.json) phai di qua ham chung
    for dong in s.splitlines():
        if re.search(r"File\.(Delete|WriteAll\w+|AppendAll\w+|Move|Copy|Create)\(", dong) and re.search(r"NdDir|PubDir|wu\.json|\.flag", dong):
            if "Path.Combine(NdDir, \"diag.flag\"), \"1\"" in dong or "Path.Combine(NdDir, \"sync.flag\"), \"1\"" in dong or "wu-\" + Process" in dong:
                continue                                                   # phia NGUOI DUNG (khay, chay quyen user) ghi tep bao hieu cua chinh no
            assert False, dong.strip()


def test_ham_chung_kiem_tren_tay_cam():
    s = _nguon()
    x = s[s.index("static bool XoaAnToan"):s.index("static void GhiAnToan")]
    for y in ("CreateFileW(", "0x00200000", "GetFileInformationByHandle", "i.Links != 1", "0x400", "GetFinalPathNameByHandleW", "SetFileInformationByHandle(h, 4"):
        assert y in x, y
    assert "File.Delete" not in x
    g = s[s.index("static void GhiAnToan"):s.index("// Chi chep tep CUA QUAN TRI")]
    assert "FileMode.CreateNew" in g and "LaLienKet(thuMuc)" in g


def test_cac_cho_dung_ham_chung():
    s = _nguon()
    assert s.count('XoaAnToan(NdDir, "sync.flag")') == 1 and s.count('XoaAnToan(NdDir, "diag.flag")') == 1
    assert 'GhiAnToan(PubDir, "log.txt"' in s and 'XoaAnToan(PubDir, "wu.json")' in s and "XoaAnToan(NdDir, Path.GetFileName(f))" in s
    assert "static void SaveJson(string f, object o) { GhiAnToan(" in s


def test_dau_agent_tang_ban():
    from consolesystem.features.uem import uem_agent_cs as C
    assert C.VER_FILE == "2.4.4" and C.nguon().count("2.4.4") >= 1
