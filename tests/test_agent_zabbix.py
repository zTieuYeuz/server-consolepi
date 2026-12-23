"""Quan ly agent GD2: Zabbix agent 2 tren may tram. Script PowerShell kiem bang van ban (CHUA chay tren Windows that); luong Console kiem voi may Windows GIA
(doc script, tra 'KQ|...') va Zabbix GIA (ZabbixGia o test_v214_zabbix). Docker that: xem BAO-CAO."""
import fnmatch
import os
import re
import sys
import threading

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from consolesystem.core import zabbix_quyen as ZQ  # noqa: E402
from consolesystem.features.uem import uem_agent_dm as DM  # noqa: E402
from consolesystem.features.uem import uem_agent_ps as PS  # noqa: E402
from consolesystem.features.uem import uem_agent_ql as QL  # noqa: E402
from test_v214_zabbix import ZabbixGia, zb  # noqa: E402,F401
from ui import tk_dulieu as DL  # noqa: E402
from ui import uem_agent as UA  # noqa: E402

RID = "0123456789abcdef"
Z = DM.DANH_MUC["zabbix"]


# ------------------------------------------------------------------------------------------------- script (van ban)
def test_script_cai_khoa_qua_tep_khoa_quyen_truoc_khi_ghi_msi_nhan_duong_dan():
    s = PS.ps_cai_msi("zabbix", RID, "cai", False, PS.tham_so_moi(Z, "10.0.0.5", "ab12cd34ef"))
    assert "/l*" not in s and "/lv" not in s and "TLSPSKVALUE" not in s and "ConsoleSystem\\zabbix" not in s
    assert 'TLSPSKFILE="C:\\Program Files\\Zabbix Agent 2\\psk.key"' in s          # duong dan co dau cach: boc nhay
    assert "/norestart SKIP=fw" in s and s.count("SKIP=fw") == 1
    assert "SERVER=127.0.0.1 SERVERACTIVE=10.0.0.5:10051 HOSTNAME=cs-ab12cd34ef LISTENIP=127.0.0.1 TLSCONNECT=psk TLSACCEPT=psk TLSPSKIDENTITY=cs-ab12cd34ef" in s
    assert "ProgramData\\ConsoleSystem\\psk" not in s          # khoa KHONG nam trong thu muc bi xoa khi go agent Console
    i = s.index
    assert i("Get-FileHash") < i("New-Item -ItemType Directory -Path $kd") < i("icacls.exe $kd /inheritance:r") < i("Copy-Item") < i("Remove-Item -LiteralPath 'C:\\ProgramData\\ConsoleSystem\\agent-ql\\%s\\tk.dat'" % RID) < i("Start-Process")
    assert "S-1-5-18" in s and "S-1-5-32-544" in s
    assert i("Start-Process") < i("TLSPSKFile") < i("Start-Service") and "KQ|CAU_HINH" in s          # conf phai co dong TLSPSKFile dung
    assert "if ($xoaKhoa) { Remove-Item -LiteralPath $kt -Force" in s and i("$xoaKhoa = $true") < i("Start-Process") < s.rindex("$xoaKhoa = $false")          # MSI loi -> xoa tep khoa


def test_script_nang_khong_dung_toi_khoa_sao_luu_conf_va_so_dong():
    s = PS.ps_cai_msi("zabbix", RID, "nang", True)
    assert "/norestart SKIP=fw'" in s          # nang ma thieu SKIP=fw thi bo cai mo luat tuong lua 10050
    assert "tk.dat" not in s and "icacls.exe $kd" not in s and "Copy-Item -LiteralPath $cf" in s and "TLSPSKVALUE" not in s and "SERVER=" not in s
    assert s.index("Copy-Item -LiteralPath $cf") < s.index("Start-Process") < s.index("DongCH $cf")
    assert "KQ|OK_MAT_DONG|' + $mat.Count + '|' + $bk" in s and "-cnotcontains" in s and "KQ|CAU_HINH" in s
    assert "xoaKhoa" not in s.replace("$xoaKhoa", "")          # nang khong xoa thu muc khoa trong bat ky truong hop nao
    assert "Remove-Item -LiteralPath $kd" not in s


@pytest.mark.parametrize("ip", ["", "10.0.0.5; calc", "300.1.1.1", "::1", "10.0.0.5 ", "a.b.c.d", "10.0.0"])
def test_tham_so_msi_chan_ip_sai(ip):
    with pytest.raises(ValueError):
        PS.tham_so_moi(Z, ip, "ab12")


@pytest.mark.parametrize("ma", ["", "a b", "x'; calc #", "a" * 17, "../x", "m\"1", "é1"])
def test_tham_so_msi_chan_ma_may_sai(ma):
    with pytest.raises(ValueError):
        PS.tham_so_moi(Z, "10.0.0.5", ma)


def test_ten_go_khong_khop_agent_ban_1_hay_goi_plugin():
    khop = lambda ten: fnmatch.fnmatchcase(ten.lower(), Z["ten_go"].lower())          # noqa: E731 - PowerShell -like khong phan biet hoa thuong
    assert khop("Zabbix Agent 2 (64-bit)") and not khop("Zabbix Agent (64-bit)") and not khop("Zabbix Agent 2 Plugins (64-bit)") and not khop("Zabbix Agent")


def test_khoa_nam_dung_cho_mac_dinh_cua_bo_cai():
    """Nang ban: MSI luon chep khoa ve <thu muc agent>\\psk.key. De khoa noi khac = ban chep do thua ke quyen Program Files, nguoi dung thuong doc duoc."""
    assert Z["khoa_tep"] == Z["tep_ban"].rsplit("\\", 1)[0] + "\\psk.key"


def test_go_don_thu_muc_khoa_han_con_thu_muc_agent_chi_khi_rong():
    s = PS.ps_go("zabbix", True)
    a, k = "C:\\Program Files\\Zabbix Agent 2", "C:\\Program Files\\Zabbix Agent 2\\psk.key"
    assert "if ($true) { if (-not (Get-ChildItem -LiteralPath '%s'" % a in s          # thu muc agent: chi xoa neu khong con tep
    assert "if ($false) {" in s and "Remove-Item -LiteralPath '%s' -Recurse -Force" % k in s and s.index("msiexec") < s.index(k)
    assert "Zabbix Agent 2 (*" in s


def test_nhan_ra_agent_ban_1_va_khong_cai_chong():
    t = PS.ps_tham_do()
    assert "Doc 'zabbix' @('Zabbix Agent 2','Zabbix Agent')" in t
    for che in ("cai", "nang", "go"):
        assert "@('Zabbix Agent 2','Zabbix Agent')" in PS.chan_co_san("zabbix", False, che)
    assert "KQ|CO_SAN" in PS.chan_co_san("zabbix", False, "cai") and "KQ|DA_CO" in PS.chan_co_san("zabbix", True, "cai")
    ten, ag = PS.doc_tham_do("MAY|PC1\nAG|zabbix|chay||0")          # chi co dich vu 'Zabbix Agent' (ban 1): khong thay tep ban 2
    assert ag["zabbix"] == {"tt": "chay", "ban": "", "da_quan": False}


def test_ket_qua_moi_cua_script_duoc_doc():
    assert PS.doc_kq("KQ|OK_MAT_DONG|2|C:\\x\\sl") == ("OK_MAT_DONG", "2|C:\\x\\sl") and PS.doc_kq("KQ|CAU_HINH|sai")[0] == "CAU_HINH"
    tt, tb = QL._doi_chieu("zabbix", "OK_MAT_DONG", "2|C:\\x\\sl", "nang", "", "8.0.0")
    assert tt == "da_lam" and "MẤT 2 dòng" in tb and "C:\\x\\sl" in tb and "không tự ghép" in tb


# ------------------------------------------------------------------------------------------------- luong Console voi may Windows gia
class MayGia:
    """May Windows gia: doc script (cua PS) va tra giao thuc 'KQ|...'. Khoa nhan qua tep (copy) duoc doi chieu voi PSK that o Zabbix gia."""

    def __init__(self, zb, mid, ten="PC"):
        self.zb, self.mid, self.ten = zb, mid, ten
        self.tt, self.ban, self.quan = "chua", "", False
        self.khoa = None
        self.gui = True          # co gui so lieu ve khi da cai dung khoa
        self.scripts, self.sua_msi = [], 0
        self.dong_mat = 0
        self.ngat_giua_chung = False

    def copy(self, nguon, dich):
        if dich.endswith("tk.dat"):
            with open(nguon, encoding="ascii") as f:
                self.khoa = f.read().strip()

    def _gui(self):
        h = self.zb.hosts.get("cs-" + self.mid)
        if self.gui and h and h["status"] == "0" and self.khoa == h["tls_psk"]:
            self.zb.items.setdefault(h["hostid"], [])
            self.zb.items[h["hostid"]] = [max(self.zb.items[h["hostid"]] or [1_700_000_000]) + 60]

    def chay(self, mid, s, timeout=0):
        self.scripts.append(s)
        if "'MAY|'" in s:
            return "MAY|%s\nAG|wazuh|chua||0\nAG|rustdesk|chua||0\nAG|zabbix|%s|%s|%d" % (self.ten, self.tt, self.ban, int(self.quan)), ""
        if ".Replace('{MA}'" in s:          # go
            self.tt, self.ban, self.quan, self.khoa = "chua", "", False, None
            return "KQ|OK|0", ""
        if "Start-Process -FilePath msiexec.exe" in s:
            if self.ngat_giua_chung:
                raise RuntimeError("Agent mất liên lạc khi đang chạy việc")
            if "TLSPSKFILE" in s:          # cai moi
                self.tt, self.ban, self.quan = "chay", "8.0.0", True
                self._gui()
                return "KQ|OK|0", ""
            self.sua_msi += 1          # nang
            self.ban = "8.0.0"
            self._gui()
            return ("KQ|OK_MAT_DONG|%d|C:\\sl" % self.dong_mat if self.dong_mat else "KQ|OK|0"), ""
        return "KQ|OK|", ""          # chuan bi / kiem SHA + chu ky / don tam


@pytest.fixture
def mt(zb, tmp_path, monkeypatch):
    monkeypatch.setenv("CONSOLE_PI_DATA", str(tmp_path / "cs"))
    monkeypatch.setattr(QL, "tren_pi", lambda: False)
    monkeypatch.setattr(QL, "_ip_console", lambda m: "10.9.9.1")
    monkeypatch.setattr(QL, "HAN_SO_LIEU", 0)
    tep = tmp_path / "bo-cai.msi"
    tep.write_bytes(b"msi")
    monkeypatch.setattr(QL, "bao_dam_bo_cai", lambda ma: (str(tep), ""))
    DL.MAY.sua(lambda ds: ds.clear())          # kho la doi tuong dung chung giua cac test: dua ve rong
    QL._sua(lambda d: [v.clear() for v in d.values()])
    may = {}

    def them(mid, ten="PC", bi_danh=""):
        m = {"id": mid, "ip": "10.0.0.%d" % (len(may) + 5), "ten": ten, "bi_danh": bi_danh}
        DL.MAY.sua(lambda ds: ds.append(m))
        may[mid] = MayGia(zb, mid, ten)
        return m
    monkeypatch.setattr(QL, "_NGU", lambda s: [x._gui() for x in may.values() if x.tt == "chay"])          # thoi gian troi: agent dang chay gui tiep
    monkeypatch.setattr(UA, "chay_ps", lambda mid, s, timeout=0: may[mid].chay(mid, s, timeout))

    def lam(mid, viec, nguoi="t"):
        m = DL.tim(DL.MAY.doc(), mid)
        c = type("C", (), {"loai": "agent", "copy": lambda self, a, b: may[mid].copy(a, b)})()
        return QL.thuc_hien(c, m, {"goi_id": "zabbix|" + viec, "boi": nguoi})
    return type("MT", (), {"them": staticmethod(them), "may": may, "lam": staticmethod(lam), "zb": zb})


def _het_han(monkeypatch):
    monkeypatch.setattr(QL, "HAN_SO_LIEU", 0)


def test_chan_o_may_chu_zabbix_chua_bat_va_raspberry_pi(mt, monkeypatch):
    from consolesystem.core import zabbix as ZB
    monkeypatch.setattr(ZB, "dang_bat", lambda: False)
    assert "chưa bật" in QL.loi_khong_cai_duoc("zabbix", "cai") and "chưa bật" in QL.loi_khong_cai_duoc("zabbix", "nang") and QL.loi_khong_cai_duoc("zabbix", "go") == ""
    mt.them("m1")
    tt, tb = mt.lam("m1", "cai")
    assert tt == "loi" and "chưa bật" in tb and mt.may["m1"].scripts == [] and "cs-m1" not in mt.zb.hosts          # chua dong vao may, chua tao khoa
    monkeypatch.setattr(QL, "tren_pi", lambda: True)
    assert "Raspberry Pi" in QL.loi_khong_cai_duoc("zabbix", "cai")


def test_cai_thanh_cong_khoa_toi_may_bang_tep_dung_psk_va_khong_lo(mt):
    mt.them("ab12cd34ef", "May Ke Toan")
    QL.HAN_SO_LIEU = 5
    tt, tb = mt.lam("ab12cd34ef", "cai")
    may, h = mt.may["ab12cd34ef"], mt.zb.hosts["cs-ab12cd34ef"]
    assert tt == "da_lam", tb
    assert may.khoa == h["tls_psk"] and len(may.khoa) == 64 and h["name"] == "May Ke Toan"
    assert not any(may.khoa in s for s in may.scripts) and may.khoa not in tb          # khoa chi di bang tep
    assert QL._doc()["quan"]["ab12cd34ef"]["zabbix"] and QL.da_quan("ab12cd34ef", "zabbix")
    assert len(mt.zb.hosts) == 2          # may Console + may nay: dung mot host cho may nay


def test_khong_co_so_lieu_bao_loi_dung_cau_van_ghi_so_de_go_duoc(mt):
    mt.them("m1")
    mt.may["m1"].gui = False
    tt, tb = mt.lam("m1", "cai")
    assert tt == "loi" and tb == QL.KHONG_SO_LIEU and "10051" in tb
    assert QL.da_quan("m1", "zabbix")          # van ghi so: go duoc
    tt, tb = mt.lam("m1", "go")
    assert tt == "da_lam" and mt.zb.hosts["cs-m1"]["status"] == "1"


def test_thu_lai_sau_mat_mang_khong_xoay_khoa_va_van_kiem_so_lieu(mt):
    mt.them("m1")
    may = mt.may["m1"]
    may.gui = False
    assert mt.lam("m1", "cai")[0] == "loi"
    khoa1 = mt.zb.hosts["cs-m1"]["tls_psk"]
    n_update = mt.zb.goi.count("host.update")
    tt, tb = mt.lam("m1", "cai")          # nhanh 'da cai san': chua co so lieu thi VAN loi, khong bao 'dat'
    assert tt == "loi" and tb == QL.KHONG_SO_LIEU and mt.zb.hosts["cs-m1"]["tls_psk"] == khoa1 and mt.zb.goi.count("host.update") == n_update
    assert QL._doc()["kq"]["m1"]["zabbix"]["ok"] is False
    h = mt.zb.hosts["cs-m1"]
    mt.zb.items[h["hostid"]] = [1_800_000_000]          # may gui duoc roi
    QL.HAN_SO_LIEU = 5

    def tang(_):
        mt.zb.items[h["hostid"]] = [max(mt.zb.items[h["hostid"]]) + 60]
    QL._NGU = tang
    tt, tb = mt.lam("m1", "cai")
    assert tt == "da_dat" and "đã cài sẵn" in tb and mt.zb.hosts["cs-m1"]["tls_psk"] == khoa1 and QL._doc()["kq"]["m1"]["zabbix"]["ok"] is True


def test_ngat_mang_giua_chung_cai_thanh_thu_lai_khong_dat_khi_chua_cai(mt):
    mt.them("m1")
    mt.may["m1"].ngat_giua_chung = True
    tt, tb = mt.lam("m1", "cai")
    assert tt == "loi" and "mất liên lạc" in tb and not mt.may["m1"].quan and "zabbix" not in QL._doc()["quan"].get("m1", {})


def test_may_la_co_agent_ban_1_khong_bi_cai_chong_chi_bao_co_san(mt):
    mt.them("m1")
    mt.may["m1"].tt = "chay"          # chi co dich vu ban 1: khong dau 'da quan'
    tt, tb = mt.lam("m1", "cai")
    assert tt == "loi" and "không do Console cài" in tb and "cs-m1" not in mt.zb.hosts and not any("Start-Process" in s for s in mt.may["m1"].scripts)
    for viec in ("nang", "go"):
        assert mt.lam("m1", viec)[0] == "loi"


def test_nang_dat_khi_so_lieu_tang_va_bao_dong_mat(mt, monkeypatch):
    mt.them("m1")
    QL.HAN_SO_LIEU = 5
    assert mt.lam("m1", "cai")[0] == "da_lam"
    may = mt.may["m1"]
    may.ban = "7.0.5"
    khoa = mt.zb.hosts["cs-m1"]["tls_psk"]
    tt, tb = mt.lam("m1", "nang")
    assert tt == "da_lam" and may.sua_msi == 1 and mt.zb.hosts["cs-m1"]["tls_psk"] == khoa          # khong doi khoa
    may.ban, may.dong_mat = "7.0.5", 3
    tt, tb = mt.lam("m1", "nang")
    assert tt == "da_lam" and "MẤT 3 dòng" in tb and "C:\\sl" in tb
    may.ban, may.gui = "7.0.5", False
    tt, tb = mt.lam("m1", "nang")
    assert tt == "loi" and tb.startswith(QL.KHONG_SO_LIEU)          # nang xong ma khong thay so lieu = KHONG dat


def test_nang_khong_chay_khi_khong_hoi_duoc_zabbix(mt, monkeypatch):
    mt.them("m1")
    QL.HAN_SO_LIEU = 5
    mt.lam("m1", "cai")
    mt.may["m1"].ban = "7.0.5"
    n = len(mt.may["m1"].scripts)
    mt.zb.chet = True
    tt, tb = mt.lam("m1", "nang")
    assert tt == "loi" and "Zabbix" in tb and mt.may["m1"].sua_msi == 0
    assert not any("msiexec" in s for s in mt.may["m1"].scripts[n:])          # khong dong vao may khi khong the chung minh dat


def test_go_thu_khoa_giu_lich_su_va_zabbix_loi_thi_bam_lai_lam_tiep(mt):
    mt.them("m1")
    QL.HAN_SO_LIEU = 5
    mt.lam("m1", "cai")
    h = mt.zb.hosts["cs-m1"]
    ls = list(mt.zb.items[h["hostid"]])
    khoa = h["tls_psk"]
    mt.zb.chet = True
    tt, tb = mt.lam("m1", "go")          # agent da go khoi may nhung Zabbix dang loi
    assert tt == "loi" and "Gỡ lần nữa" in tb and QL.da_quan("m1", "zabbix") and h["status"] == "0"
    mt.zb.chet = False
    tt, tb = mt.lam("m1", "go")
    assert tt in ("da_lam", "da_dat") and h["status"] == "1" and h["tls_psk"] != khoa and mt.zb.items[h["hostid"]] == ls and not QL.da_quan("m1", "zabbix")          # may da sach: lan nay chi con thu khoa


def test_go_khi_zabbix_tat_van_xong_kem_nhac_va_khong_ket_go_het(mt, monkeypatch):
    mt.them("m1")
    QL.HAN_SO_LIEU = 5
    mt.lam("m1", "cai")
    from consolesystem.core import zabbix as ZB
    monkeypatch.setattr(ZB, "dang_bat", lambda: False)
    tt, tb = mt.lam("m1", "go")
    assert tt == "da_lam" and "cs-m1" in tb and "bật lại Zabbix" in tb and not QL.da_quan("m1", "zabbix")
    mt.zb.hosts["cs-m1"]["status"] = "0"
    monkeypatch.setattr(ZB, "dang_bat", lambda: True)
    mt.zb.hosts.clear()          # Zabbix da go han roi bat moi
    tt, tb = mt.lam("m1", "cai")
    assert tt == "da_lam"          # cai lai chay duoc: tao host moi, khoa moi
    assert mt.zb.hosts["cs-m1"]["status"] == "0"


def test_zabbix_go_han_roi_bat_moi_thi_go_va_cai_lai_van_chay(mt):
    mt.them("m1")
    QL.HAN_SO_LIEU = 5
    assert mt.lam("m1", "cai")[0] == "da_lam"
    mt.zb.hosts.clear()          # Zabbix moi, khong con host cua may nay
    assert mt.lam("m1", "go")[0] == "da_lam"
    assert not QL.da_quan("m1", "zabbix")
    tt, tb = mt.lam("m1", "cai")
    assert tt == "da_lam" and mt.zb.hosts["cs-m1"]["tls_psk"] == mt.may["m1"].khoa


def test_go_het_van_thu_khoa_khi_may_bao_agent_da_mat_nhung_so_con_ghi(mt):
    mt.them("m1")
    QL.HAN_SO_LIEU = 5
    mt.lam("m1", "cai")
    mt.may["m1"].tt, mt.may["m1"].quan = "chua", False          # nguoi dung go tay tren may
    m = DL.tim(DL.MAY.doc(), "m1")
    QL.UA.go_agent = lambda mid: (True, "ok")
    c = type("C", (), {"loai": "agent", "copy": lambda self, a, b: None})()
    tt, tb = QL._go_het(c, m, "t")
    assert tt == "da_lam" and mt.zb.hosts["cs-m1"]["status"] == "1"


def test_hai_may_trung_ten_cai_song_song(mt):
    ten = "May Ke Toan"
    ids = ["m%d" % i for i in range(6)]
    for i in ids:
        mt.them(i, ten)
    QL.HAN_SO_LIEU = 5
    kq = {}
    ts = [threading.Thread(target=lambda i=i: kq.__setitem__(i, mt.lam(i, "cai"))) for i in ids]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert all(v[0] == "da_lam" for v in kq.values()), kq
    names = [mt.zb.hosts["cs-" + i]["name"] for i in ids]
    assert len(set(names)) == 6 and sum(1 for n in mt.zb.nhom.values() if n == ZQ.NHOM_MAY_TRAM) == 1
    assert all(mt.may[i].khoa == mt.zb.hosts["cs-" + i]["tls_psk"] for i in ids) and len({mt.may[i].khoa for i in ids}) == 6


def test_bang_agent_cot_zabbix_hoat_dong_nhu_hai_cot_kia(mt, monkeypatch):
    m = mt.them("m1")
    m["agent"] = {"serie": "x"}
    monkeypatch.setattr(UA, "con_song", lambda m: True)
    QL.tham_do("m1")
    o = QL.tinh_o(m, "zabbix")
    assert o["tt"] == "chua_cai" and o["nhan"] == "Chưa cài" and o["chon_duoc"]
    mt.may["m1"].tt = "chay"          # agent ban 1 co san: chi bao 'Co san, chua quan'
    QL.tham_do("m1")
    o = QL.tinh_o(m, "zabbix")
    assert o["tt"] == "co_san" and o["nhan"] == "Có sẵn, chưa quản"
    QL.HAN_SO_LIEU = 5
    mt.may["m1"].tt = "chua"
    assert mt.lam("m1", "cai")[0] == "da_lam"
    QL.tham_do("m1")
    assert QL.tinh_o(m, "zabbix")["nhan"] == "Đang chạy"
    QL._sua(lambda d: d["tt"]["m1"]["ag"]["zabbix"].__setitem__("ban", "7.0.5"))
    assert QL.tinh_o(m, "zabbix")["tt"] == "ban_moi"


def test_msi_loi_chac_chan_chua_cai_thi_thu_lai_khoa_vua_tao(mt, monkeypatch):
    mt.them("m1")
    cu = mt.may["m1"].chay
    mt.may["m1"].chay = lambda mid, s, timeout=0: ("KQ|MSI|1603", "") if "TLSPSKFILE" in s else cu(mid, s, timeout)
    tt, tb = mt.lam("m1", "cai")
    assert tt == "loi" and "1603" in tb and mt.zb.hosts["cs-m1"]["status"] == "1" and not QL.da_quan("m1", "zabbix")
    mt.may["m1"].ngat_giua_chung = True          # mat lien lac giua chung: may co the da cai xong, KHONG thu khoa
    mt.may["m1"].chay = cu
    mt.lam("m1", "cai")
    assert mt.zb.hosts["cs-m1"]["status"] == "0"


def test_script_nang_dung_neu_khong_sao_luu_duoc_conf_va_cai_kiem_tep_khoa():
    n = PS.ps_cai_msi("zabbix", RID, "nang", True)
    assert n.index("Không sao lưu được cấu hình") < n.index("Start-Process")
    assert "-not (Test-Path -LiteralPath $kt)" in PS.ps_cai_msi("zabbix", RID, "cai", False, PS.tham_so_moi(Z, "10.0.0.5", "ab12"))


def test_nang_hong_khong_dat_nho_so_lieu_agent_cu_gui_luc_chep_bo_cai(mt):
    mt.them("m1")
    QL.HAN_SO_LIEU = 1
    assert mt.lam("m1", "cai")[0] == "da_lam"
    may = mt.may["m1"]
    may.ban, chep = "7.0.5", may.copy

    def copy(a, b):
        may._gui()          # agent CU con chay
        may.gui = False          # ban moi khong gui duoc
        chep(a, b)
    may.copy = copy
    may.dong_mat = 2
    tt, tb = mt.lam("m1", "nang")
    assert tt == "loi" and tb.startswith(QL.KHONG_SO_LIEU) and "MẤT 2 dòng" in tb


def test_phan_biet_zabbix_loi_voi_may_khong_gui(mt):
    mt.them("m1")
    mt.zb.chet = True
    tt, tb = QL._sau_khi_cai_zabbix("m1", "da_lam", "x")
    assert tt == "loi" and tb.startswith(QL.KHONG_SO_LIEU) and "không hỏi được Zabbix" in tb


def test_nang_thu_lai_khi_may_da_o_ban_moi_van_kiem_so_lieu_khong_bao_da_dung_san(mt):
    """RA bao mat: nang hong (khong co so lieu) roi thu lai -> may bao da 8.0.0 -> khong duoc doi 'loi' thanh 'da dung san' (che mat loi)."""
    mt.them("m1")
    QL.HAN_SO_LIEU = 1
    assert mt.lam("m1", "cai")[0] == "da_lam"
    may = mt.may["m1"]
    may.ban, may.gui = "7.0.5", False
    assert mt.lam("m1", "nang")[0] == "loi"
    tt, tb = mt.lam("m1", "nang")
    assert tt == "loi" and tb.startswith(QL.KHONG_SO_LIEU)
    may.gui = True
    assert mt.lam("m1", "nang")[0] == "da_dat"          # khoe lai: van 'da dung san'


def test_loi_zabbix_khong_lo_khoa_psk_neu_zabbix_tra_lai_cau_sql(mt, monkeypatch):
    """RA bao mat: Zabbix co the tra loi CSDL kem cau SQL co gia tri (khoa deadlock/lock da gap that): khoa PSK vua tao khong duoc lot vao LoiZabbix -> thong bao/nhat ky."""
    thay = {}

    def post(body, token=None, han=15):
        p = body["params"]
        if body["method"] in ("host.create", "host.update") and isinstance(p, dict) and p.get("tls_psk"):
            thay["khoa"] = p["tls_psk"]
            return {"error": {"message": "Application error.", "data": "SQL statement execution has failed \"UPDATE hosts SET tls_psk='%s'\"" % p["tls_psk"]}}
        return mt.zb(body, token, han)
    monkeypatch.setattr(ZQ, "_post", post)
    m = mt.them("m1")
    khoa, loi = QL._xin_khoa_zabbix(m, "")
    assert khoa is None and thay["khoa"] and thay["khoa"] not in loi and "***" in loi


def test_ba_may_lien_khong_co_so_lieu_thi_may_sau_cho_ngan_va_ve_lai_khi_co_may_dat(monkeypatch):
    from consolesystem.core import zabbix_quyen as ZQ
    gio, moc = [0.0], [lambda: 7]
    monkeypatch.setattr(QL.time, "monotonic", lambda: gio[0])
    monkeypatch.setattr(QL, "_NGU", lambda s: gio.__setitem__(0, gio[0] + s))
    monkeypatch.setattr(QL, "_LIEN_HONG", 0)
    monkeypatch.setattr(QL, "HAN_SO_LIEU", 180)
    monkeypatch.setattr(ZQ, "moc_so_lieu", lambda m: moc[0]())

    def cho():
        t = gio[0]
        return QL._sau_khi_cai_zabbix("m1", "da_lam", "x")[0], gio[0] - t
    assert [cho() for _ in range(4)] == [("loi", 180), ("loi", 180), ("loi", 180), ("loi", 60)]
    t0 = gio[0]
    moc[0] = lambda: 7 + (gio[0] - t0 >= 45)          # may tot nhung cham 45 giay: van dat trong han ngan
    assert cho() == ("da_lam", 45)
    moc[0] = lambda: 7
    assert cho() == ("loi", 180)          # mot may dat la cho du lai nhu cu
