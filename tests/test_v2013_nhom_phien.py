"""2.0.13: nhom phien SSH/Telnet/Serial va nhom Remote Desktop tach rieng; hop quan ly nhom cua tab Remote Desktop mo ngay trong tab do."""
import io
import json
import os
import re
import sys

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from test_v2011_phien_csv import TIEU_DE, nhap  # noqa: E402
from test_v2011_rdp_phien import ENV, app, dn, doc_kho, kho, luu_rdp, pj, vh  # noqa: E402,F401
from test_v2011_rdp_tep import _co_chromium  # noqa: E402


def luu_ssh(c, ten="SW1", host="10.0.0.5", **kw):
    j = {"loai": "ssh", "ten": ten, "host": host, "user": "admin"}
    j.update(kw)
    r = pj(c, "/phien/api/luu", j).get_json()
    assert r["ok"], r
    return r["ma"]


def ds(c, loai=""):
    return c.get("/phien/api/ds" + ("?loai=" + loai if loai else ""), environ_overrides=ENV).get_json()


def tao(c, ten, loai=None):
    j = pj(c, "/phien/api/nhom/tao", dict({"ten": ten}, **({"loai": loai} if loai else {}))).get_json()
    assert j["ok"], j


def phien_theo_ma(tmp_path, uid):
    return {p["ma"]: p for p in doc_kho(tmp_path, uid)["phien"]}


def ghi_kho_cu(tmp_path, uid, d):
    f = tmp_path / "data" / "phien" / (uid + ".json")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(d), encoding="utf-8")


KHO_CU = {"nhom_ds": ["Chung", "Trong"], "phien": [
    {"ma": "sw1", "ten": "SW1", "loai": "ssh", "host": "10.0.0.5", "port": 22, "user": "admin", "nhom": "Chung"},
    {"ma": "pc1", "ten": "PC1", "loai": "rdp", "host": "10.0.0.33", "port": 3389, "user": "kt", "nhom": "Chung"},
    {"ma": "pc2", "ten": "PC2", "loai": "rdp", "host": "10.0.0.34", "port": 3389, "user": "kt", "nhom": "Ke toan"}]}


# ---------------------------------------------------------------------------------- hai danh sach rieng
def test_tao_nhom_ben_nao_chi_hien_ben_do(app):
    a, _ = dn(app, "anh.a", [vh()])
    tao(a, "Switch")
    tao(a, "Van phong", "rdp")
    assert ds(a)["nhom"] == ["Switch"]
    assert ds(a, "rdp")["nhom"] == ["Van phong"]


def test_nhom_cua_may_di_theo_loai_may(app):
    a, _ = dn(app, "anh.a", [vh()])
    luu_ssh(a, nhom="Loi")
    luu_rdp(a, nhom="Ke toan")
    assert ds(a)["nhom"] == ["Loi"] and ds(a)["nhom_dem"] == {"Loi": 1}
    assert ds(a, "rdp")["nhom"] == ["Ke toan"] and ds(a, "rdp")["nhom_dem"] == {"Ke toan": 1}


@pytest.mark.parametrize("ben,con_lai", [("rdp", "ssh"), ("ssh", "rdp")])
def test_doi_ten_va_xoa_nhom_khong_dong_toi_ben_kia(app, tmp_path, ben, con_lai):
    a, ua = dn(app, "anh.a", [vh()])
    ma = {"ssh": luu_ssh(a, nhom="Ke toan"), "rdp": luu_rdp(a, nhom="Ke toan")}
    loai = {"loai": ben} if ben == "rdp" else {}
    assert pj(a, "/phien/api/nhom/doi-ten", dict(loai, cu="Ke toan", moi="KT moi")).get_json()["ok"]
    p = phien_theo_ma(tmp_path, ua)
    assert p[ma[ben]]["nhom"] == "KT moi" and p[ma[con_lai]]["nhom"] == "Ke toan"
    r = pj(a, "/phien/api/nhom/xoa", dict(loai, ten="KT moi")).get_json()
    assert r["ok"] and r["so_phien"] == 1
    p = phien_theo_ma(tmp_path, ua)
    assert p[ma[ben]]["nhom"] == "" and p[ma[con_lai]]["nhom"] == "Ke toan"
    assert ds(a, con_lai if con_lai == "rdp" else "")["nhom"] == ["Ke toan"]
    assert ds(a, ben if ben == "rdp" else "")["nhom"] == []


# ---------------------------------------------------------------------------------- nang cap tu ban dung chung
def test_nang_cap_tu_kho_chung_moi_nhom_ve_dung_ben(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    ghi_kho_cu(tmp_path, ua, KHO_CU)
    assert ds(a)["nhom_dem"] == {"Chung": 1, "Trong": 0}                      # "Trong" khong ro cua ben nao: giu ca hai
    assert ds(a, "rdp")["nhom_dem"] == {"Chung": 1, "Ke toan": 1, "Trong": 0}
    assert {p["ma"]: p["nhom"] for p in ds(a, "rdp")["phien"]} == {"pc1": "Chung", "pc2": "Ke toan"}
    assert {p["ma"]: p["nhom"] for p in ds(a)["phien"] if p["loai"] != "local"} == {"sw1": "Chung"}


def test_don_nhom_bi_ban_2013_chep_thua_mot_lan(app, tmp_path):
    """2.0.13-2.1.2 da ghi moi ten nhom vao ca hai danh sach. Don ben trong; khong mat may, khong mat nhom co may, nhom tao sau do khong bi don."""
    a, ua = dn(app, "anh.a", [vh()])
    chep = ["Chung", "Ke toan", "Loi", "Trong"]
    ghi_kho_cu(tmp_path, ua, {"nhom_ds": chep, "nhom_rdp_ds": chep + ["Rieng RDP"], "phien": KHO_CU["phien"] + [
        {"ma": "sw2", "ten": "SW2", "loai": "telnet", "host": "10.0.0.6", "port": 23, "user": "", "nhom": "loi"}]})
    assert ds(a)["nhom"] == ["Chung", "Loi", "Trong"]
    assert ds(a, "rdp")["nhom"] == ["Chung", "Ke toan", "Rieng RDP", "Trong"]
    tao(a, "Ke toan")                                                        # co y tao o tab Terminal, trung ten nhom RDP
    luu_ssh(a, ten="SW9", host="10.0.0.9")
    assert "Ke toan" in ds(a)["nhom"] and "Ke toan" in ds(a, "rdp")["nhom"]
    p = phien_theo_ma(tmp_path, ua)
    assert {k: p[k]["nhom"] for k in ("sw1", "pc1", "pc2", "sw2")} == {"sw1": "Chung", "pc1": "Chung", "pc2": "Ke toan", "sw2": "loi"}


def test_nang_cap_roi_xoa_ngay_mot_ben_ben_kia_van_con(app, tmp_path):
    a, ua = dn(app, "anh.a", [vh()])
    ghi_kho_cu(tmp_path, ua, KHO_CU)
    assert pj(a, "/phien/api/nhom/xoa", {"ten": "Trong"}).get_json()["ok"]
    assert "Trong" not in ds(a)["nhom"] and "Trong" in ds(a, "rdp")["nhom"]


def test_kho_moi_tinh_khong_chep_lan_sang_ben_kia(app):
    a, _ = dn(app, "anh.a", [vh()])
    luu_ssh(a, nhom="Chi SSH")
    pj(a, "/phien/api/nhanh", {"chuoi": "ssh admin@10.0.0.9"})
    assert ds(a, "rdp")["nhom"] == []


# ---------------------------------------------------------------------------------- CSV
def test_nhap_csv_nhom_vao_dung_ben(app, tmp_path):
    a, _ = dn(app, "anh.a", [vh()])
    j = nhap(a, TIEU_DE + "PC,Nhom may,rdp,10.0.0.40,,kt,,,,\r\nSW,Nhom mang,ssh,10.0.0.5,,admin,,,,\r\n", "ghi").get_json()
    assert j["ok"] and j["so_da_ghi"] == 2
    assert ds(a, "rdp")["nhom"] == ["Nhom may"] and ds(a)["nhom"] == ["Nhom mang"]
    t = a.get("/phien/api/csv/xuat", environ_overrides=ENV).get_data()
    b, _ = dn(app, "anh.b", [vh()])
    assert nhap(b, t, "ghi").get_json()["so_da_ghi"] == 2
    assert ds(b, "rdp")["nhom"] == ["Nhom may"] and ds(b)["nhom"] == ["Nhom mang"]


# ---------------------------------------------------------------------------------- hai tab tach han
def test_moi_tab_chi_co_may_cua_minh(app):
    a, _ = dn(app, "anh.a", [vh()])
    luu_rdp(a, ten="PC", nhom="Ke toan")
    luu_ssh(a, nhom="Loi")
    pj(a, "/phien/api/nhanh", {"chuoi": "ssh admin@10.0.0.9"})
    assert {p["loai"] for p in ds(a)["phien"]} == {"ssh"} and "Remote Desktop" not in str(ds(a))
    assert [p["ten"] for p in ds(a, "rdp")["phien"]] == ["PC"]


def test_csv_tung_ben(app):
    a, _ = dn(app, "anh.a", [vh()])
    luu_rdp(a, ten="PC")
    luu_ssh(a)
    xuat = lambda b: a.get("/phien/api/csv/xuat?loai=" + b, environ_overrides=ENV).get_data(as_text=True)  # noqa: E731
    assert "SW1" in xuat("ssh") and "PC" not in xuat("ssh") and "PC" in xuat("rdp") and "SW1" not in xuat("rdp")
    from consolesystem.features.terminal import phien as P
    tep = (TIEU_DE + "M1,,rdp,10.0.0.40,,kt,,,,\r\nM2,,ssh,10.0.0.41,,admin,,,,\r\nM3,,,10.0.0.42,,u,,,,\r\n").encode()
    for ben, tt in (("rdp", ["hop_le", "loi", "hop_le"]), ("ssh", ["loi", "hop_le", "hop_le"])):
        loi, kq, _so = P.nhap_csv("kiem-thu", tep, ben=ben)
        assert loi is None and [x["trang_thai"] for x in kq] == tt and kq[2]["loai"] == ben


@pytest.mark.skipif(not _co_chromium(), reason="khong co playwright/chromium")
def test_nhap_csv_o_tab_terminal(app, tmp_path):
    f = tmp_path / "sw.csv"
    f.write_text(TIEU_DE + "SW-CSV,Tang 5,,10.0.0.77,,admin,,,,\r\nPC-CSV,,rdp,10.0.0.78,,kt,,,,\r\n", encoding="utf-8")

    def lam(pg):
        truoc = pg.inner_text("#ds")
        pg.click("#nut-csv")
        pg.set_input_files("#rd-csv-file", str(f))
        pg.wait_for_selector("#rd-csv-ok:visible")
        xem = pg.inner_text("#rd-csv-tb")
        pg.click("#rd-csv-ok")
        pg.wait_for_selector("#rd-csv-b3:visible")
        pg.wait_for_timeout(500)
        return truoc, xem, pg.inner_text("#ds")
    c, _, (truoc, xem, sau) = _mo_trang_phien(app, lam, f.read_bytes())
    assert "Nhom SSH" in truoc and "RDP" not in truoc and "hãy nhập ở tab Remote Desktop" in xem
    assert "SW-CSV" in sau and "Tang 5".lower() in sau.lower() and "PC-CSV" not in sau
    assert "SW-CSV" not in str(ds(c, "rdp"))


# ---------------------------------------------------------------------------------- trinh duyet that
def _mo_trang_phien(app, hanh_dong, tep_csv=None):
    """Chromium that, moi yeu cau chuyen vao test client cua Flask (giu phien dang nhap)."""
    from urllib.parse import urlsplit

    from playwright.sync_api import sync_playwright
    c, uid = dn(app, "anh.a", [vh()])
    luu_ssh(c, nhom="Nhom SSH")
    luu_rdp(c, nhom="Nhom RDP")

    def noi(route):
        r = route.request
        u = urlsplit(r.url)
        h = {k: v for k, v in r.headers.items() if k.lower() in ("content-type", "x-csrf-token", "x-console-pi")}
        if u.path == "/phien/api/csv/nhap":          # playwright khong dua noi dung tep vao post_data: ghep lai tep that, giu cac truong khac cua trang
            than = (r.post_data_buffer or b"").decode("utf-8", "replace")
            gui = dict(re.findall(r'name="(loai|che_do|trung)"\r\n\r\n(\w+)', than), tep=(io.BytesIO(tep_csv), "ds.csv"))
            h.pop("content-type", None)
            k = c.post(u.path, headers=h, data=gui, environ_overrides=ENV)
        else:
            k = c.open(u.path + ("?" + u.query if u.query else ""), method=r.method, headers=h, data=r.post_data_buffer, environ_overrides=ENV)
        route.fulfill(status=k.status_code, headers={"content-type": k.content_type}, body=k.get_data())
    loi = []
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        pg = br.new_context(viewport={"width": 1366, "height": 800}).new_page()
        pg.on("pageerror", lambda e: loi.append(str(e)))
        pg.route("http://pi.test/**", noi)
        pg.goto("http://pi.test/phien")
        pg.wait_for_timeout(800)
        kq = hanh_dong(pg)
        br.close()
    assert not loi, loi
    return c, uid, kq


@pytest.mark.skipif(not _co_chromium(), reason="khong co playwright/chromium")
def test_hop_nhom_cua_tab_rdp_hien_ngay_trong_tab_rdp(app):
    def lam(pg):
        pg.click("#pt-t-rdp")
        pg.wait_for_timeout(500)
        pg.click("#rd-nhom")
        pg.wait_for_timeout(500)
        kq = {"hop": pg.is_visible("#rd-pop-nhom"), "term": pg.is_visible("#pt-term"), "ds": pg.inner_text("#rd-nh-ds")}
        pg.fill("#rd-nh-ten", "Tang 2")
        pg.click("#rd-nh-them")
        pg.wait_for_timeout(600)
        kq["ds_sau"] = pg.inner_text("#rd-nh-ds")
        pg.click("#rd-pop-nhom [data-dong]")
        pg.wait_for_timeout(400)
        kq["con_mo"] = pg.is_visible("#rd-pop-nhom")
        kq["rdp"] = pg.inner_text("#rd-ds")
        pg.click("#pt-t-term")
        pg.click("#nut-nhom")
        pg.wait_for_timeout(300)
        kq["ds_term"] = pg.inner_text("#nh-ds")
        return kq
    c, _, kq = _mo_trang_phien(app, lam)
    assert kq["hop"] and not kq["term"] and not kq["con_mo"]
    assert "Nhom RDP" in kq["ds"] and "Nhom SSH" not in kq["ds"]
    assert "Tang 2" in kq["ds_sau"] and "Tang 2" in kq["rdp"]
    assert "Nhom SSH" in kq["ds_term"] and "Tang 2" not in kq["ds_term"] and "Nhom RDP" not in kq["ds_term"]
    assert ds(c, "rdp")["nhom"] == ["Nhom RDP", "Tang 2"]


@pytest.mark.skipif(not _co_chromium(), reason="khong co playwright/chromium")
def test_hop_nhom_rdp_doi_ten_va_xoa(app, tmp_path):
    def lam(pg):
        pg.click("#pt-t-rdp")
        pg.wait_for_timeout(500)
        pg.click("#rd-nhom")
        pg.once("dialog", lambda d: d.accept("Phong KT"))
        pg.click("#rd-nh-ds [data-doi]")
        pg.wait_for_timeout(600)
        sau_doi = pg.inner_text("#rd-nh-ds")
        pg.click("#rd-nh-ds [data-xoa-nhom]")
        pg.click("#rd-xnh-ok", timeout=3000)
        pg.wait_for_timeout(600)
        return sau_doi, pg.inner_text("#rd-nh-ds")
    c, uid, (sau_doi, sau_xoa) = _mo_trang_phien(app, lam)
    assert "Phong KT" in sau_doi and "Phong KT" not in sau_xoa
    assert ds(c, "rdp")["nhom"] == [] and ds(c)["nhom"] == ["Nhom SSH"]


# ---------------------------------------------------------------------------------- trang agent, o chon
def test_o_chay_powershell_co_nhan_tieng_viet_gia_tri_giu_nguyen():
    from consolesystem.features.uem import uem_buoc as UB
    from consolesystem.features.uem import uem_profiles_trang as PT
    from consolesystem.web import ngonngu as NN
    truong = next(f for f in UB.CAC_LOAI["powershell"][2] if f[0] == "chay")
    assert [v for v, _n in UB.gia_tri_chon(truong[2])] == ["mot_lan", "luon"]
    h = PT._o_nhap(truong)
    assert ">Chạy một lần<" in h and ">Chạy lại mỗi chu kỳ<" in h
    assert "mot_lan =" not in h and "luon =" not in h
    en = NN.dich_html(h, "en")
    assert ">Run once<" in en and ">Run again every cycle<" in en and "Chạy một lần" not in en


def test_o_chon_ifthen_khong_hien_ma_tho():
    from consolesystem.core import taisan
    h = taisan.doc("nettools/ifthen.IFTHEN_TEMPLATE.html")
    for ma in ("mgmt_ip", "port_descr", "cisco_ios", "cisco_xe", "arista_eos", "hp_comware", "juniper_junos", "mikrotik_routeros"):
        assert 'value="%s"' % ma in h and ">%s</option>" % ma not in h


def test_trang_agent_khong_con_the_agent_lam_gi():
    from consolesystem.core import taisan
    with open(os.path.join(GOC, "src", "consolesystem", "features", "uem", "uem_agent_trang.py"), encoding="utf-8") as f:
        assert "Agent làm gì" not in f.read()
    assert "Agent làm gì" not in taisan.doc("i18n/en.json")
