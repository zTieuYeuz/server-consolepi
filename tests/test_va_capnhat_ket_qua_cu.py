"""Sau khi nang/ha ban, trang Cap nhat phai noi theo ban DANG CHAY, khong doi nguoi dung bam "Kiem tra ngay"."""
from capnhat_gia import He, M, N


def test_nang_roi_ha_khong_con_ket_qua_cu(tmp_path):
    he = He(tmp_path)
    moi = he.moi()
    M.kiem_tra(moi, bat_buoc=True)
    N.bat_dau_nang_cap(moi, {})
    assert N.chay_job(moi)["trang_thai"] == "xong"
    ts = M.trang_thai(moi)                                   # trang doc qua ham nay: len 2.0.1 thi ban ke tiep la 2.0.2
    assert ts["ban_ke_tiep"]["phien_ban"] == "2.0.2" and ts["co_ban_moi"]
    N.bat_dau_ha_cap(moi, {})
    assert N.chay_job(moi)["trang_thai"] == "xong"
    tep = moi.kho_json("trang-thai.json", {}).doc()          # trang cua ban CU doc thang tep nay: tep phai dung san
    assert tep["ban_ke_tiep"]["phien_ban"] == "2.0.1" and tep["co_ban_moi"]


def test_len_ban_moi_nhat_thi_tat_chuong(tmp_path):
    he = He(tmp_path)
    moi = he.moi()
    M.kiem_tra(moi, bat_buoc=True)
    for _ in range(2):
        N.bat_dau_nang_cap(moi, {})
        assert N.chay_job(moi)["trang_thai"] == "xong"
    ts = M.trang_thai(moi)
    assert not ts["co_ban_moi"] and not ts.get("ban_ke_tiep") and not M.co_ban_moi(moi)
