"""Va bao mat C1/T8: mot ham quote PowerShell chung, nhan doi ca nhay cong U+2018..U+201B."""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")), "src"))

CONG = "\u2018\u2019\u201a\u201b"


def _bo(s):
    return s


def _khong_thoat(s):
    """Trong chuoi PS nhay don, moi dau nhay (thuong/cong) phai di theo cap."""
    thân = s[1:-1]
    return re.sub("(['" + CONG + "])\\1", "", thân) == re.sub("['" + CONG + "]", "", thân)


def test_ps_chuoi_chung():
    from consolesystem.core.chuoi_ps import ps_chuoi
    for q in "'" + CONG:
        s = ps_chuoi("a" + q + ";calc;" + q)
        assert s[0] == s[-1] == "'" and s.count(q) >= 4 or q == "'"
        assert re.sub("(['" + CONG + "])\\1", "", s[1:-1]) == "a;calc;"
    # ca hop le: dau cach, tieng Viet, nhay thuong
    assert ps_chuoi("C:\\Tai lieu\\Báo cáo.txt") == "'C:\\Tai lieu\\Báo cáo.txt'"
    assert ps_chuoi("it's") == "'it''s'"


def test_moi_cho_dung_ham_chung():
    from consolesystem.integrations import tk_dongco as DC
    from consolesystem.features.uem import uem_sualoi as SL
    from consolesystem.features.deploy_os import un_kiemtra as KT
    for f in (DC._q, SL._q, KT._ps_chuoi):
        assert f("a\u2019b") == "'a\u2019\u2019b'"
        assert f("a'b") == "'a''b'"
        assert f("Tên file có dấu cách.txt") == "'Tên file có dấu cách.txt'"


def test_un_offline_tai_khoan_nhay_cong():
    from consolesystem.features.deploy_os import un_offline as O
    d = {"ul_ten": "ab\u2019;calc;\u2019", "ul_mk": "p\u2018w", "ul_quyen": "Users"}
    lenh = " ".join(O._lenh_tao_user_local(d))
    assert "ab\u2019\u2019;calc;\u2019\u2019" in lenh and "p\u2018\u2018w" in lenh
    # ca hop le
    ok = " ".join(O._lenh_tao_user_local({"ul_ten": "nguoi dung", "ul_mk": "Mk-1 2", "ul_quyen": "Users"}))
    assert "-Name 'nguoi dung'" in ok and "'Mk-1 2'" in ok
