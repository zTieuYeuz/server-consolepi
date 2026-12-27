"""A4 (2.0.6): tai khoan local them + muc quyen rieng tu trong unattend."""
import os
import sys
import xml.dom.minidom as md

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))


def _cauhinh(**kw):
    from consolesystem.features.deploy_os import dos_kichban as K
    d = K._cauhinh_mac_dinh("chay")
    d.update(os_ho="windows", os_id="w11", ten_may="PC-A4", mk_admin="Admin#Pass1", username="Administrator")
    d.update(kw)
    return d


def test_user_local_vao_unattend():
    from consolesystem.features.deploy_os.un_offline import sinh_unattend_offline_xml
    from consolesystem.features.deploy_os.un_offline import sinh_ps_tao_user
    d = _cauhinh(ul_ten="nhanvien", ul_mk="Mk'1234", ul_quyen="Users")
    x = sinh_unattend_offline_xml(d)
    md.parseString(x.encode("utf-8"))                      # XML hop le
    assert "tao-user.ps1" in x                             # T4: unattend chi goi script, khong chua mat khau
    ps = sinh_ps_tao_user(d)
    assert "New-LocalUser -Name $ten" in ps and "$ten = 'nhanvien'" in ps and "Mk''1234" in ps  # nhay don nhan doi
    assert "S-1-5-32-545" in ps and "S-1-5-32-544" not in ps               # nhom theo SID, khong theo ten
    ps2 = sinh_ps_tao_user(_cauhinh(ul_ten="quantri", ul_mk="abc12345", ul_quyen="Administrators"))
    assert "S-1-5-32-544" in ps2


def test_khong_dien_ten_thi_khong_tao():
    from consolesystem.features.deploy_os.un_offline import sinh_unattend_offline_xml
    assert "New-LocalUser" not in sinh_unattend_offline_xml(_cauhinh())


def test_kiem_tra_ten_va_mat_khau():
    from consolesystem.features.deploy_os.dos_kichban import loi_user_local as L
    assert L("", "") == ""
    assert L("nhanvien", "abc12345") == ""
    for ten, mk in [("a" * 21, "x"), ("a/b", "x"), ("Administrator", "x"), ("pc-a4", "x"), ("...", "x"), ("ok", ""),
                    ("ok", 'a"b'), ("ok", "a%b"), ("ok", "x" * 61)]:
        assert L(ten, mk, "PC-A4"), (ten, mk)


def test_lenh_du_ngan_cho_windows_setup():
    from consolesystem.features.deploy_os.un_offline import _lenh_tao_user_local
    lenh = _lenh_tao_user_local(_cauhinh(ul_ten="u" * 20, ul_mk="p" * 60))
    assert lenh
    for c in lenh:
        assert len("cmd /c " + c) <= 259


def test_muc_rieng_tu_co_trong_danh_sach():
    from consolesystem.features.deploy_os.un_tuychon import TUY_CHON_WINDOWS
    rt = [m for m in TUY_CHON_WINDOWS if m[0].startswith("rt_")]
    assert len(rt) == 6 and all(m[1].startswith("Quyền riêng tư") for m in rt)
    from consolesystem.features.deploy_os.un_offline import sinh_unattend_offline_xml
    x = sinh_unattend_offline_xml(_cauhinh(tuy_chon=[m[0] for m in rt]))
    md.parseString(x.encode("utf-8"))
    assert "AdvertisingInfo" in x and "ContentDeliveryManager" in x


def test_ten_user_chan_ky_tu_nguy_hiem():
    from consolesystem.features.deploy_os.dos_kichban import loi_user_local as L
    for ten in ("a&b", "a`b", "a'b", "a^b", "a$b", "a!b"):
        assert L(ten, "abc12345"), ten
    assert L("nhan.vien-01_x", "abc12345") == ""


def test_loi006_iso_chi_co_esd_duoc_doi_sang_wim(tmp_path, monkeypatch):
    """ISO chi co install.esd -> sau khi tach phai co install.wim (khong con esd) va OS 'san_sang'."""
    import shutil
    import subprocess
    import time
    if not (shutil.which("wimlib-imagex") and shutil.which("xorriso") and shutil.which("7z")):
        import pytest
        pytest.skip("thieu wimlib-imagex/xorriso/7z")
    nguon = tmp_path / "iso" / "sources"
    nguon.mkdir(parents=True)
    for ten, co_solid in (("boot.wim", False), ("install.esd", True)):
        thu = tmp_path / ("c_" + ten)
        thu.mkdir()
        (thu / "f.txt").write_text("noi dung " + ten)
        subprocess.run(["wimlib-imagex", "capture", str(thu), str(nguon / ten), "--quiet"] + (["--solid"] if co_solid else []), check=True)
    os.makedirs(str(tmp_path / "os" / "w10"))
    iso = tmp_path / "os" / "w10" / "w.iso"
    subprocess.run(["xorriso", "-as", "mkisofs", "-o", str(iso), str(tmp_path / "iso")], check=True, capture_output=True)
    from consolesystem.features.deploy_os import isotach as T
    monkeypatch.setattr(T, "OS_DIR", str(tmp_path / "os"))
    ok, _ = T.bat_dau_tach("w10", str(iso), xoa_iso_sau_khi_xong=False)
    assert ok
    for _ in range(300):
        if not T.dang_chay():
            break
        time.sleep(0.2)
    tt = T.trang_thai()
    assert tt.get("xong"), tt
    ra = os.listdir(str(tmp_path / "os" / "w10"))
    assert "install.wim" in ra and "install.esd" not in ra, ra
