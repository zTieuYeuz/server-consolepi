"""T4 (2.2.2): mat khau tai khoan local khong nam trong unattend.xml / deploy.cmd (con lai tren may sau cai)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

MK = "Zq9#Kx'7!Tl"


def _cauhinh(**kw):
    from consolesystem.features.deploy_os import dos_kichban as K
    d = K._cauhinh_mac_dinh("chay")
    d.update(os_ho="windows", os_id="w11", ten_may="PC-T4", mk_admin="Admin#Pass1", username="Administrator",
             ul_ten="nhanvien", ul_mk=MK, ul_quyen="Users")
    d.update(kw)
    return d


def test_t4_mat_khau_khong_o_unattend_va_deploy_cmd():
    from consolesystem.features.deploy_os.un_nhung import sinh_file_nhung
    bo = sinh_file_nhung(_cauhinh(), "192.168.98.1")
    for ten, nd in bo.items():
        if ten != "tao-user.ps1":
            assert "Zq9#Kx" not in nd, ten
    assert MK.replace("'", "''") in bo["tao-user.ps1"]


def test_t4_script_tu_xoa_ke_ca_khi_loi_va_deploy_cmd_chep_dung():
    from consolesystem.features.deploy_os.un_nhung import sinh_file_nhung
    bo = sinh_file_nhung(_cauhinh(), "192.168.98.1")
    ps = bo["tao-user.ps1"]
    assert ps.index("finally") < ps.index("Remove-Item -LiteralPath $PSCommandPath")
    assert "tao-user.ps1" in bo["deploy.cmd"] and "tao-user.ps1" in bo["unattend.xml"]


def test_t4_khong_dat_tai_khoan_thi_khong_co_script():
    from consolesystem.features.deploy_os.un_nhung import sinh_file_nhung
    bo = sinh_file_nhung(_cauhinh(ul_ten="", ul_mk=""), "192.168.98.1")
    assert "tao-user.ps1" not in bo and all("tao-user" not in v for v in bo.values())


def test_t4_ghi_ra_dia_ps1_co_bom():
    import tempfile
    from consolesystem.features.deploy_os.un_nhung import ghi_file_nhung
    with tempfile.TemporaryDirectory() as t:
        out = os.path.join(t, "n")
        assert ghi_file_nhung(_cauhinh(), "192.168.98.1", out)[0]
        assert open(os.path.join(out, "tao-user.ps1"), "rb").read().startswith(b"\xef\xbb\xbf")
