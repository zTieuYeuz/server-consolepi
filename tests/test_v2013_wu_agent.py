# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Phan "Cap nhat Windows ngay" cua AGENT: chay THAT cac ham quyet dinh C# bang mono (mcs, C# 5, dung bon /r: cua agent).

Registry cua mono la gia lap (MONO_REGISTRY_PATH), khong phai Windows. WUA, bang hoi, phien nguoi dung va viec Windows co tu khoi dong
lai hay khong KHONG kiem duoc o day.
"""
import json
import os
import re
import shutil
import subprocess

import pytest

from consolesystem.features.uem import uem_agent as UA
from consolesystem.features.uem import uem_agent_cs as CS
from consolesystem.features.uem import uem_wu as WU

CO_MONO = bool(shutil.which("mcs") and shutil.which("mono"))
can_mono = pytest.mark.skipif(not CO_MONO, reason="can mcs/mono")
THAM_CHIEU = ["-r:System.ServiceProcess.dll", "-r:System.Web.Extensions.dll", "-r:System.Windows.Forms.dll", "-r:System.Drawing.dll"]
POL = r"SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate"
AU = POL + r"\AU"
NOW = 1_900_000_000

GIA = r"""using System; using System.Collections.Generic; using System.Reflection; using System.Web.Script.Serialization; using Microsoft.Win32;
public static class H {
  public static void Main() {
    JavaScriptSerializer js = new JavaScriptSerializer();
    object[] ds = (object[])js.DeserializeObject(Console.In.ReadToEnd());
    Dictionary<string, object> bien = new Dictionary<string, object>();
    List<object> ra = new List<object>();
    foreach (object o in ds) {
      Dictionary<string, object> c = (Dictionary<string, object>)o;
      string f = (string)c["f"]; object[] a = (object[])c["a"]; object kq = null;
      if (f == "dat") { bien[(string)a[0]] = a[1]; }
      else if (f == "reg_ghi") { using (RegistryKey k = Registry.LocalMachine.CreateSubKey((string)a[0])) k.SetValue((string)a[1], a[2]); }
      else if (f == "reg_doc") { using (RegistryKey k = Registry.LocalMachine.OpenSubKey((string)a[0])) kq = k == null ? null : k.GetValue((string)a[1]); }
      else if (f == "reg_co") { using (RegistryKey k = Registry.LocalMachine.OpenSubKey((string)a[0])) kq = k != null; }
      else if (f == "reg_xoa") { using (RegistryKey k = Registry.LocalMachine.OpenSubKey((string)a[0], true)) k.DeleteValue((string)a[1]); }
      else if (f == "reg_tao") { Registry.LocalMachine.CreateSubKey((string)a[0]).Close(); }
      else {
        MethodInfo m = typeof(CsAgent).GetMethod(f, BindingFlags.NonPublic | BindingFlags.Static);
        if (m == null) throw new Exception("khong co ham " + f);
        ParameterInfo[] ps = m.GetParameters(); object[] vao = new object[ps.Length];
        for (int i = 0; i < ps.Length; i++) {
          object v = a[i]; string s = v as string;
          if (s != null && s.StartsWith("@")) v = bien[s.Substring(1)];
          Type t = ps[i].ParameterType;
          vao[i] = t == typeof(long) || t == typeof(int) ? Convert.ChangeType(v, t) : (t == typeof(List<object>) ? new List<object>((object[])v) : v);
        }
        kq = m.Invoke(null, vao);
      }
      Dictionary<string, object> r = new Dictionary<string, object>(); r["kq"] = kq; r["bien"] = bien; ra.Add(js.DeserializeObject(js.Serialize(r)));
    }
    Console.Write(js.Serialize(ra));
  }
}
"""


@pytest.fixture(scope="module")
def dung(tmp_path_factory):
    d = tmp_path_factory.mktemp("wu-agent")
    (d / "a.cs").write_text(CS.nguon(), encoding="utf-8")
    (d / "h.cs").write_text(GIA, encoding="utf-8")
    mcs = ["mcs", "-langversion:5", "-nologo"] + THAM_CHIEU
    for lenh in (mcs + ["-target:library", "-out:" + str(d / "agent.dll"), str(d / "a.cs")],
                 mcs + ["-out:" + str(d / "h.exe"), "-r:" + str(d / "agent.dll"), str(d / "h.cs")]):
        r = subprocess.run(lenh, capture_output=True, text=True, timeout=90)
        assert r.returncode == 0, r.stdout + r.stderr
    return d


@pytest.fixture
def chay(dung, tmp_path):
    """chay([("Ham", doi_so...), ...]) -> danh sach {kq, bien}; moi test mot registry rieng, giu giua cac lan goi."""
    def _chay(lenh):
        env = dict(os.environ, MONO_REGISTRY_PATH=str(tmp_path / "reg"), TZ="UTC")
        r = subprocess.run(["mono", str(dung / "h.exe")], input=json.dumps([{"f": c[0], "a": list(c[1:])} for c in lenh]),
                           capture_output=True, text=True, timeout=60, env=env)
        assert r.returncode == 0, r.stderr[-3000:]
        return json.loads(r.stdout)
    return _chay


def _lenh(**doi):
    c = {"kieu": "wu_lenh", "dot": "ab12", "hen": 0, "dem": 600, "hoan_phut": 240, "hoan_toi_da": 2, "het_han": NOW + 14 * 86400, "gio_nhac": 990}
    c.update(doi)
    return c


def _nhan(**doi):
    return [("dat", "st", {}), ("WuNhanLenh", "@st", _lenh(**doi), NOW, "")]


def _buoc(luc, co_nguoi=True, tra_loi="", cho_kd=False, dv=NOW - 3600, boot=NOW - 7200, dang_chay=False):
    return ("WuBuoc", "@st", luc, dv, co_nguoi, tra_loi, cho_kd, boot, dang_chay)


def _st(ds):
    return ds[-1]["bien"]["st"]


def _hoi(chay, them, **doi):
    return chay(_nhan(**doi) + [_buoc(NOW)] + them)


# ------------------------------------------------------------ nhan lenh

@can_mono
def test_nhan_lenh_kep_khoang_va_tu_choi_ma_dot_la(chay):
    st = _st(chay(_nhan(dem=1, hoan_phut=99999, hoan_toi_da=50, het_han=NOW + 999 * 86400, gio_nhac=-5, hen=NOW + 999 * 86400)))
    assert (st["dem"], st["hoan_phut"], st["hoan_toi_da"], st["luot"], st["gio_nhac"]) == (60, 240, 2, 2, 0)
    assert st["het_han"] == NOW + 30 * 86400 and st["hen"] == NOW + 30 * 86400
    ds = chay(_nhan(dot="x'; shutdown"))
    assert ds[-1]["kq"] is False and _st(ds) == {}


@can_mono
def test_ket_qua_dung_khuon_console_va_ack(chay):
    ds = chay(_nhan())
    (k,) = _st(ds)["kq"]
    assert (k["dot"], k["tt"], k["hoan"], k["kb"], k["loi"]) == ("ab12", "da_hen", 0, [], "") and isinstance(k["luc"], int)
    assert k["tt"] in WU.TU_AGENT
    ds = chay(_nhan() + [("WuAck", "@st", ["ab12|%d" % NOW])])
    assert _st(ds)["kq"] == []


@can_mono
def test_may_khong_ho_tro_thi_bo_qua_kem_ly_do(chay):
    st = _st(chay([("dat", "st", {}), ("WuNhanLenh", "@st", _lenh(), NOW, "chinh sach cong ty")]))
    assert st["tt"] == "bo_qua" and st["kq"][0]["loi"] == "chinh sach cong ty"


# ------------------------------------------------------------ hoi / hoan / het gio

@can_mono
def test_khong_ai_dang_nhap_thi_cai_luon(chay):
    ds = chay(_nhan() + [_buoc(NOW, co_nguoi=False)])
    assert ds[-1]["kq"] == "cai" and _st(ds)["tt"] == "dang_cai"


@can_mono
def test_chua_toi_gio_hen_va_vua_bat_may_thi_chua_hoi(chay):
    ds = chay(_nhan(hen=NOW + 100) + [_buoc(NOW)])
    assert ds[-1]["kq"] == "" and _st(ds)["tt"] == "da_hen"
    ds = chay(_nhan() + [_buoc(NOW, dv=NOW - 60)])
    assert ds[-1]["kq"] == "" and _st(ds)["tt"] == "da_hen"


@can_mono
def test_hoan_toi_da_hai_lan_lan_ba_van_cai(chay):
    them, t = [], NOW
    for _ in range(2):
        t += 1
        them += [_buoc(t, tra_loi="hoan"), _buoc(t + 240 * 60), _buoc(t + 240 * 60 + 1)]
        t += 240 * 60 + 1
    ds = _hoi(chay, them + [_buoc(t + 1, tra_loi="hoan")])
    assert _st(ds)["luot"] == 0 and _st(ds)["tt"] == "dang_hoi"          # het luot: bam hoan khong co tac dung
    ds = _hoi(chay, them + [_buoc(t + 600)])
    assert ds[-1]["kq"] == "cai"
    assert _st(ds)["kq"][-1]["hoan"] == 2


@can_mono
def test_het_dem_nguoc_thi_cai(chay):
    ds = _hoi(chay, [_buoc(NOW + 599)])
    assert ds[-1]["kq"] == ""
    ds = _hoi(chay, [_buoc(NOW + 600)])
    assert ds[-1]["kq"] == "cai"


@can_mono
def test_tat_may_qua_han_dem_thi_bao_ngan_mot_lan_roi_cai(chay):
    bat = NOW + 5000
    ds = _hoi(chay, [_buoc(bat + 400, dv=bat)])
    assert ds[-1]["kq"] == "hoi" and _st(ds)["han_hoi"] == bat + 400 + 120 and _st(ds)["luot"] == 2
    ds = _hoi(chay, [_buoc(bat + 400, dv=bat), _buoc(bat + 9000, dv=bat + 8000)])     # lai tat may giua bao ngan
    assert ds[-1]["kq"] == "cai"


@can_mono
def test_gia_tri_hong_thi_het_luot_hoan(chay):
    ds = chay([("WuDoc", "{khong phai json")])
    assert ds[0]["kq"] == {"het_luot": True}
    ds = chay([("dat", "st", {"het_luot": True}), ("WuNhanLenh", "@st", _lenh(), NOW, ""), _buoc(NOW)])
    assert _st(ds)["luot"] == 0


@can_mono
def test_lenh_het_han_truoc_khi_cai(chay):
    ds = chay(_nhan() + [_buoc(NOW + 15 * 86400)])
    assert _st(ds)["tt"] == "het_han" and ds[-1]["kq"] == ""


# ------------------------------------------------------------ ket qua cai

def _cai(chay, ra, them=()):
    return chay(_nhan() + [_buoc(NOW, co_nguoi=False), ("WuKetQua", "@st", ra, False, NOW + 100)] + list(them))


@can_mono
def test_ket_qua_cai(chay):
    st = _st(_cai(chay, "rac\nCSWU KQ=xong KB=KB5001,KB5002 MA=\n"))
    assert st["tt"] == "xong" and st["kq"][-1]["kb"] == ["KB5001", "KB5002"]
    assert _st(_cai(chay, "CSWU KQ=khong_co KB= MA="))["tt"] == "khong_co_ban"
    st = _st(_cai(chay, "CSWU KQ=loi KB=KB5001 MA=0x80070005"))
    assert st["tt"] == "loi" and "0x80070005" in st["kq"][-1]["loi"]


@can_mono
def test_ban_hoac_mat_mang_thi_thu_lai_khong_phai_loi_va_qua_4_gio_hoi_lai(chay):
    for ra in ("CSWU KQ=ban KB= MA=", "", "CSWU KQ=loi_tam KB= MA=0x80072EE2"):
        ds = _cai(chay, ra, [_buoc(NOW + 200, co_nguoi=False)])
        assert ds[-1]["kq"] == "" and _st(ds)["tt"] == "thu_lai"
        assert _st(ds)["kq"][-1]["tt"] == "da_hen"
    ds = _cai(chay, "CSWU KQ=ban KB= MA=", [_buoc(NOW + 100 + 3600, co_nguoi=False)])
    assert ds[-1]["kq"] == "cai"
    ds = _cai(chay, "CSWU KQ=ban KB= MA=", [_buoc(NOW + 5 * 3600)])
    assert _st(ds)["tt"] == "da_hen"


@can_mono
def test_dang_cai_ma_dich_vu_khoi_dong_lai_thi_quet_lai_khong_dat_lai_luot(chay):
    truoc = _nhan() + [_buoc(NOW), _buoc(NOW + 1, tra_loi="hoan"), _buoc(NOW + 20000), _buoc(NOW + 20001), _buoc(NOW + 20002, tra_loi="tiep")]
    ds = chay(truoc + [_buoc(NOW + 30000, dang_chay=False)])
    assert ds[-1]["kq"] == "quet"
    ds = chay(truoc + [_buoc(NOW + 30000), ("WuKetQua", "@st", "CSWU KQ=con KB=KB1 MA=", True, NOW + 30100)])
    assert _st(ds)["tt"] == "da_hen" and _st(ds)["luot"] == 1


@can_mono
def test_cho_khoi_dong_nhac_moi_ngay_va_xong_khi_da_khoi_dong(chay):
    ngay0 = (NOW // 86400 + 1) * 86400                 # 00:00 UTC (test chay voi TZ=UTC)
    truoc = _nhan() + [_buoc(NOW, co_nguoi=False), ("WuKetQua", "@st", "CSWU KQ=cho_kd KB=KB1 MA=", False, NOW + 100)]
    gio_nhac = ngay0 + 990 * 60
    ds = chay(truoc + [_buoc(gio_nhac - 60, cho_kd=True)])
    assert ds[-1]["kq"] == "" or _st(ds)["tt"] == "cho_khoi_dong"
    ds = chay(truoc + [_buoc(gio_nhac, cho_kd=True)])
    assert ds[-1]["kq"] == "nhac"
    ds = chay(truoc + [_buoc(gio_nhac, cho_kd=True), _buoc(gio_nhac + 600, cho_kd=True)])
    assert ds[-1]["kq"] == ""
    ds = chay(truoc + [_buoc(gio_nhac, cho_kd=True), _buoc(gio_nhac + 86400, cho_kd=True)])
    assert ds[-1]["kq"] == "nhac"
    ds = chay(truoc + [_buoc(gio_nhac + 999, cho_kd=False, boot=NOW + 500)])
    assert _st(ds)["tt"] == "xong"
    ds = chay(truoc + [_buoc(NOW + 999, cho_kd=False, boot=NOW - 7200)])      # khoi dong lai DICH VU chua phai khoi dong lai may
    assert _st(ds)["tt"] == "cho_khoi_dong"


@can_mono
def test_huy_va_lenh_moi_khi_dang_cai(chay):
    ds = chay(_nhan() + [("WuHuy", "@st", "ab12", NOW)])
    assert _st(ds).get("dot", "") == "" and _st(ds)["kq"][-1]["tt"] == "da_huy"
    ds = chay(_nhan() + [_buoc(NOW, co_nguoi=False), ("WuHuy", "@st", "ab12", NOW), ("WuNhanLenh", "@st", _lenh(dot="cd34"), NOW, "")])
    assert _st(ds)["dot"] == "ab12" and _st(ds)["tt"] == "dang_cai"


@can_mono
def test_tran_4_gio_cho_dang_cai(chay):
    ds = chay(_nhan() + [_buoc(NOW, co_nguoi=False), ("WuDangCai", "@st", NOW + 3 * 3600), ("WuDangCai", "@st", NOW + 4 * 3600)])
    assert ds[-2]["kq"] is True and ds[-1]["kq"] is False


# ------------------------------------------------------------ chinh sach

GHI = [("reg_doc", AU, "AUOptions"), ("reg_doc", AU, "NoAutoRebootWithLoggedOnUsers")]


@can_mono
def test_dat_roi_tra_chinh_sach(chay):
    ds = chay([("WuDatChinhSach", NOW), ("WuDatChinhSach", NOW)] + GHI + [("reg_doc", r"SOFTWARE\ConsoleSystem\WuGoc", "Goc")])
    assert [d["kq"] for d in ds[:4]] == ["", "", 2, 1]
    assert json.loads(ds[4]["kq"])["goc"] == {"AUOptions": None, "NoAutoRebootWithLoggedOnUsers": None}
    ds = chay([("WuKhoiPhuc",)] + GHI + [("reg_doc", r"SOFTWARE\ConsoleSystem\WuGoc", "Goc")])
    assert [d["kq"] for d in ds] == [True, None, None, None]


@can_mono
def test_gia_tri_nguoi_khac_sua_thi_giu_nguyen(chay):
    ds = chay([("WuDatChinhSach", NOW), ("reg_ghi", AU, "AUOptions", 4), ("WuKhoiPhuc",)] + GHI)
    assert [d["kq"] for d in ds[-2:]] == [4, None]


@can_mono
@pytest.mark.parametrize("khoa,ten", [(AU, "AUOptions"), (AU, "NoAutoUpdate"), (POL, "SetComplianceDeadline")])
def test_chinh_sach_cong_ty_thi_khong_ghi_de(chay, khoa, ten):
    ds = chay([("reg_ghi", khoa, ten, 4), ("WuDatChinhSach", NOW), ("reg_doc", khoa, ten), ("reg_doc", r"SOFTWARE\ConsoleSystem\WuGoc", "Goc")])
    assert ds[1]["kq"] != "" and ds[2]["kq"] == 4 and ds[3]["kq"] is None


@can_mono
def test_chi_tro_wsus_thi_van_lam(chay):
    ds = chay([("reg_ghi", POL, "WUServer", "http://wsus"), ("reg_ghi", POL, "WUStatusServer", "http://wsus"), ("reg_ghi", AU, "UseWUServer", 1), ("WuDatChinhSach", NOW)])
    assert ds[-1]["kq"] == ""


@can_mono
def test_co_khoa_go_thi_khong_ghi_chinh_sach_va_tu_het_sau_10_phut(chay):
    ds = chay([("WuKhoaGhi", NOW), ("WuDatChinhSach", NOW + 599), ("reg_doc", AU, "AUOptions")])
    assert ds[1]["kq"] != "" and ds[2]["kq"] is None
    assert chay([("WuDatChinhSach", NOW + 601)])[0]["kq"] == ""


@can_mono
def test_mat_lien_lac_45_ngay_thi_tra_va_khong_nhan_lai_dot_cu(chay):
    ds = chay(_nhan() + [("WuQua45", "@st", NOW + 45 * 86400 - 1, 0), ("WuQua45", "@st", NOW + 45 * 86400 + 1, 0)])
    assert [d["kq"] for d in ds[-2:]] == [False, True]
    ds = chay(_nhan() + [("WuBoLenh", "@st", "tu tra", NOW), ("WuNhanLenh", "@st", _lenh(), NOW, "")])
    assert _st(ds)["tt"] == "da_tra" and _st(ds)["bo"] == ["ab12"]
    assert chay([("dat", "st", {}), ("WuQua45", "@st", NOW, 0)])[-1]["bien"]["st"]["luc_ok"] == NOW


@can_mono
def test_biet_ban_ha_cap(chay):
    ds = chay([("LaHaBan", "2.3.9"), ("LaHaBan", "2.10.0"), ("LaHaBan", CS.VER_FILE), ("LaHaBan", "bay")])
    assert [d["kq"] for d in ds] == [True, False, False, False]


@can_mono
def test_cau_tra_loi_cua_khay_chi_nhan_dung_ma_va_tu_khoa(chay):
    ds = chay([("WuLocTraLoi", "ab hoan", "ab"), ("WuLocTraLoi", "ab tiep", "ab"), ("WuLocTraLoi", "cd tiep", "ab"),
               ("WuLocTraLoi", "ab khoi_dong", "ab"), ("WuLocTraLoi", "ab hoan\nthem", "ab")])
    assert [d["kq"] for d in ds] == ["hoan", "tiep", "", "", ""]


# ------------------------------------------------------------ ma nguon

def _ham(ten):
    cs = CS.nguon()
    a = cs.index(ten)
    b = cs.find("\n    static ", a + len(ten))
    return cs[a:b if b > 0 else len(cs)]


def test_chi_khay_moi_goi_khoi_dong_lai():
    """Dich vu (SYSTEM) khong co lenh khoi dong lai nao: shutdown.exe chi nam trong ham cua khay, khong /f, khong cho dem."""
    cs = CS.nguon()
    assert cs.count("shutdown.exe") == 1
    khay = _ham("static void WuKhoiDongLai()")
    assert "shutdown.exe" in khay and '"/r /t 0"' in khay
    assert not re.search(r"Restart-Computer|ExitWindowsEx|InitiateSystemShutdown|InitiateShutdown|\.Reboot\(", cs)
    assert cs.count("WuKhoiDongLai()") == 2                                 # khai bao + mot cho goi (nut tren bang cua khay)


def test_script_wua_la_hang_khong_ghep_chuoi_tu_lenh():
    cs = CS.nguon()
    ps = cs[cs.index("const string WuPs = @\""):]
    ps = ps[:ps.index('";\n')]
    assert "IsInstalled=0 and IsHidden=0 and Type='Software' and BrowseOnly=0" in ps
    assert "0fa1201d-4330-4fa8-8ae9-b877473b6441" in ps and "CanRequestUserInput" in ps
    assert re.findall(r"WuPs\.Replace\(([^)]*)\)", cs) == ['"__CHE__", quet ? "quet" : "cai"']


def test_nhip_bao_dot_dang_giu_va_dang_cai_khong_tu_cap_nhat():
    vong = _ham("static void Loop()")
    vao = _ham("static void WuVaoNhip(")
    assert 'body["wu"]' in vao and 'body["kq_wu"]' in vao and 'body["dang_cai"] = true' in vao
    assert vong.index("WuVaoNhip(body)") < vong.index('PostJson("/uem/agent/nhip"') < vong.index("WuSauNhip(r)") < vong.index('r.ContainsKey("capnhat")')
    assert 'r.ContainsKey("ack_wu")' in _ham("static void WuSauNhip(")
    assert vong.index("WuDangCai(") < vong.index("SelfUpdate(")
    assert "LaHaBan(ban)" in _ham("static void SelfUpdate(")


def test_dong_ho_45_ngay_chay_truoc_va_doc_lap_voi_init():
    s = _ham("protected override void OnStart(")
    assert s.index("Wu45Loop") < s.index("KhoaDuLieu")


def test_go_agent_tra_chinh_sach_sau_khi_dung_dich_vu():
    s = _ham("static void Teardown()")
    assert s.index("sc.Stop()") < s.index("WuKhoiPhuc()") < s.index("Directory.Delete(Data")
    assert "--wu-khoi-phuc" in _ham("public static void Main(")


def test_ps_go_tra_chinh_sach_dong_bo_truoc_khi_bao_xong():
    s = UA.PS_GO
    assert s.index(r"HKLM:\SOFTWARE\ConsoleSystem\WuGoc") < s.index("--wu-khoi-phuc") < s.index("Start-Process -FilePath \"$env:SystemRoot")
    assert "-Wait -PassThru" in s and "$wu" in s[s.index("'ST=DA_LAM"):]


def test_msi_go_chay_bang_he_thong():
    goc = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    wxs = open(os.path.join(goc, "src", "ui", "agent_bin", "ConsoleSystemAgent.wxs.tpl"), encoding="utf-8").read()
    assert re.search(r'<CustomAction Id="CsGoAgent"[^>]*Impersonate="no"', wxs)


def test_che_do_thu_an_tren_may_chu(monkeypatch, tmp_path):
    """De thu tren may ao ma khong cho 4 gio: bien moi truong CS_WU_THU="giay_dem,phut_hoan"; khong co tren giao dien."""
    may = {"d1": {"loai": "cai", "bat_dau": 1.0, "hen": 0, "gio_nhac": 990, "het_han": 2 ** 33, "may": {"m1": {"tt": "cho", "tb": ""}}}}
    monkeypatch.setattr(WU.DOT, "doc", lambda: may)
    assert (WU.viec_cho("m1", {"dot": ""})["dem"], WU.viec_cho("m1", {"dot": ""})["hoan_phut"]) == (600, 240)
    monkeypatch.setenv("CS_WU_THU", "90,2")
    v = WU.viec_cho("m1", {"dot": ""})
    assert (v["dem"], v["hoan_phut"], v["hoan_toi_da"]) == (90, 2, 2)
    monkeypatch.setenv("CS_WU_THU", "bay ba")
    assert WU.viec_cho("m1", {"dot": ""})["dem"] == 600


@can_mono
def test_may_dang_cho_khoi_dong_thi_noi_ro_mot_lan(chay):
    ds = chay(_nhan() + [_buoc(NOW, cho_kd=True), ("WuAck", "@st", ["ab12|%d" % NOW, "ab12|%d" % (NOW + 1)]), _buoc(NOW + 3, cho_kd=True)])
    assert _st(ds)["tt"] == "da_hen" and _st(ds)["kq"] == []
    ds = chay(_nhan() + [_buoc(NOW, cho_kd=True)])
    assert "khởi động lại" in _st(ds)["kq"][-1]["loi"]


@can_mono
def test_may_sach_tra_xong_khong_con_khoa_chinh_sach(chay):
    ds = chay([("WuDatChinhSach", NOW), ("WuKhoiPhuc",), ("reg_co", AU), ("reg_co", POL)])
    assert [d["kq"] for d in ds[1:]] == [True, False, False]


@can_mono
def test_khoa_co_san_hoac_con_gia_tri_nguoi_khac_thi_giu(chay):
    ds = chay([("reg_tao", AU), ("WuDatChinhSach", NOW), ("WuKhoiPhuc",), ("reg_co", AU)])
    assert ds[-1]["kq"] is True


@can_mono
def test_khoa_do_console_tao_nhung_co_them_gia_tri_thi_giu(chay):
    ds = chay([("WuDatChinhSach", NOW), ("reg_ghi", POL, "WUServer", "http://wsus"), ("WuKhoiPhuc",), ("reg_co", AU), ("reg_co", POL)])
    assert [d["kq"] for d in ds[-2:]] == [False, True]


def test_go_agent_don_khoa_registry_rong():
    assert "WuDonKhoaRong(" in _ham("static void Teardown()")


def test_cho_khoi_dong_khong_bi_doi_thanh_het_han():
    d = {"het_han": 1, "may": {"a": {"tt": "cho_khoi_dong"}, "b": {"tt": "cho"}}}
    assert [x["tt"] for x in WU._han(d)["may"].values()] == ["cho_khoi_dong", "het_han"]


@can_mono
def test_bo_qua_vi_chinh_sach_la_thi_tra_gia_tri_cua_console(chay):
    """May da nhan lenh roi cong ty them chinh sach: khong duoc de may o che do "chi bao" mai ma khong ai va."""
    ds = chay([("WuDatChinhSach", NOW), ("reg_ghi", POL, "SetComplianceDeadline", 1), ("WuDatChinhSach", NOW)] + GHI
              + [("reg_doc", r"SOFTWARE\ConsoleSystem\WuGoc", "Goc"), ("reg_doc", POL, "SetComplianceDeadline")])
    assert ds[2]["kq"] != "" and [d["kq"] for d in ds[3:]] == [None, None, None, 1]


@can_mono
def test_truoc_khi_cai_dat_lai_lop_giu(chay):
    them = [("reg_xoa", AU, "AUOptions"), ("WuTruocKhiCai", "@st", NOW), ("reg_doc", AU, "AUOptions")]
    ds = chay(_nhan() + [("WuDatChinhSach", NOW), _buoc(NOW, co_nguoi=False)] + them)
    assert ds[-2]["kq"] is True and ds[-1]["kq"] == 2
    ds = chay([("reg_ghi", AU, "NoAutoUpdate", 1)] + _nhan() + [_buoc(NOW, co_nguoi=False), ("WuTruocKhiCai", "@st", NOW)])
    assert ds[-1]["kq"] is False and _st(ds)["tt"] == "bo_qua"
    assert "WuTruocKhiCai(" in _ham("static void WuLoop()")


def test_hop_xac_nhan_khoi_dong_lai_mac_dinh_la_khong():
    assert "MessageBoxDefaultButton.Button2" in _ham("static void WuKhoiDongLai()")


@pytest.mark.parametrize("tt", [["xong"], {"a": 1}, 5, None])
def test_ket_qua_co_trang_thai_khong_phai_chuoi_thi_bo(tt):
    assert WU.nhan_ket_qua({"id": "m1"}, [{"dot": "ab", "tt": tt, "luc": 3}]) == ["ab|3"]
