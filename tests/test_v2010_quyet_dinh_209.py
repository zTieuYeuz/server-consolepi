"""2.0.10 giai doan 0: tests/hop-dong/quyet-dinh-209.json = dap an goc phan quyen 2.0.9 (moi route x phuong thuc x 3 vai). Doi quyet dinh 2.0.9 ma khong sinh lai tep = do.
Giai doan 2 se dung tep nay de chung minh hai nhom quyen tao san cho ket qua y het."""
import json
import os
import subprocess
import sys

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _sinh(ra):
    r = subprocess.run([sys.executable, os.path.join(GOC, "tools", "xuat-quyet-dinh-209.py"), str(ra)], cwd=GOC, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-500:]


# Route 2.0.10 them moi / bo di so voi 2.0.9: tep hop dong LA DAP AN GOC 2.0.9 nen khong sinh lai de len (tu 2.0.10 core.rbac chi con la tham chieu dong bang).
MOI_2_0_10 = ("/tai-khoan", "/login/mfa", "/quan-ly-nguoi-dung", "/phien/api/dang-mo", "/phien/api/",
              "/remote-desktop/phien",                                     # 2.0.11: phien RDP da luu (cung chuc nang thiet-bi-mang)
              "/uem/cap-nhat-windows",                                     # 2.0.13: Cap nhat Windows (quyen rieng ag-capnhatwin, 2.0.9 khong co)
              "/uem/quan-ly-agent",                                        # Quan ly agent (GD1): tuy chon rieng, 2.0.9 khong co
              "/cai-ca", "/serial-may-khach", "/truy-cap-ngoai",
              "/settings/giam-sat", "/he-thong-dich-vu", "/giam-sat", "/_auth-giamsat",
              "/_auth-wazuh", "/wazuh-vao", "/he-thong-dich-vu/wazuh/", "/_auth-frigate", "/_frigate-cau-hinh", "/camera",
              "/_auth-zabbix", "/zabbix")   # 2.0.15: tai CA HTTPS, Console may khach, Truy cap ngoai; 2.0.16: Giam sat (Uptime Kuma)
BO_2_0_10 = ("/nguoi-dung/luu", "/nguoi-dung/xoa")


def test_sinh_lai_tat_dinh_va_khop_dap_an_goc_tru_route_doi_co_chu_y(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    _sinh(a)
    _sinh(b)
    assert a.read_bytes() == b.read_bytes()                                       # hai lan giong het
    moi = json.loads(a.read_text(encoding="utf-8"))
    goc = json.load(open(os.path.join(GOC, "tests", "hop-dong", "quyet-dinh-209.json"), encoding="utf-8"))
    assert moi["cong_vao"] == goc["cong_vao"]
    them = {k for k in moi["route"] if k not in goc["route"]}
    bot = {k for k in goc["route"] if k not in moi["route"]}
    assert all(k.split(" ", 1)[1].startswith(MOI_2_0_10) for k in them), sorted(them)
    assert all(k.split(" ", 1)[1].startswith(BO_2_0_10) for k in bot), sorted(bot)
    for k, v in goc["route"].items():
        if k in moi["route"]:
            assert moi["route"][k] == v, k                                         # moi route con lai: quyet dinh 2.0.9 y het


def test_tep_co_du_3_vai_va_cong_vao():
    d = json.load(open(os.path.join(GOC, "tests", "hop-dong", "quyet-dinh-209.json"), encoding="utf-8"))
    assert len(d["route"]) > 300 and len(d["cong_vao"]) == 8
    for v in d["route"].values():
        assert set(v) == {"quan_tri", "van_hanh", "chi_xem"}
    assert d["route"]["GET /nguoi-dung"]["van_hanh"][0] == 0 and d["route"]["GET /nguoi-dung"]["quan_tri"][0] == 1
    assert d["cong_vao"]["GET /term-local"]["van_hanh"][0] == 0
