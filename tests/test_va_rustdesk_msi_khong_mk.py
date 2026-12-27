"""L1: goi MSI RustDesk khong duoc chua mat khau chung o bat ky tep nao (MSI duoc chep nguyen ban sang C:\\Windows\\Installer, ai cung doc)."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
MK = "MatKhauChung#9x"


def _gia(monkeypatch, tmp_path):
    from consolesystem.integrations import rustdesk_may_chu as RD
    monkeypatch.setattr(RD, "mk_chung", lambda: MK)
    monkeypatch.setattr(RD, "_may_chu", lambda h=None, r=None, k=None: {"host": "h", "khoa": "K" * 43, "ghi": "N", "hw": "Y", "rv": "h:1", "id": "h", "relay": "h"})
    monkeypatch.setattr(RD, "dia_chi", lambda: {"id": "id.test", "relay": "rl.test"})
    exe = tmp_path / "rd.exe"
    exe.write_bytes(b"MZ")
    monkeypatch.setattr(RD, "_exe_client", lambda: str(exe))
    return RD


def _dau(f):
    """Ghi dau .v2 dung nhu tao_msi: SHA-256 cua noi dung."""
    import hashlib
    open(str(f) + ".v2", "w").write(hashlib.sha256(f.read_bytes()).hexdigest())


def test_msi_khong_chua_mat_khau_o_tep_nao(monkeypatch, tmp_path):
    RD = _gia(monkeypatch, tmp_path)
    thay = {}

    def wixl_gia(cmd, cwd=None, **kw):                                  # gom moi tep dua vao goi (wixl that khong co o may build)
        if cmd[0].endswith("msibuild"):
            thay["msibuild"] = " ".join(cmd).encode()
            return subprocess.CompletedProcess(cmd, 0, "", "")
        for ten in os.listdir(cwd):
            thay[ten] = open(os.path.join(cwd, ten), "rb").read()
        open(os.path.join(cwd, "out.msi"), "wb").write(b"msi")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr("shutil.which", lambda n: "/usr/bin/" + n)
    monkeypatch.setattr(subprocess, "run", wixl_gia)
    RD.tao_msi(str(tmp_path / "ra" / "x.msi"))
    import hashlib
    assert open(str(tmp_path / "ra" / "x.msi") + ".v2").read() == hashlib.sha256(b"msi").hexdigest()   # dau .v2 = bam noi dung
    assert "rd-cai.ps1" in thay and "rd.wxs" in thay and b"'RdCai'" in thay["msibuild"]
    for ten, nd in thay.items():
        assert MK.encode() not in nd, ten
    wxs = thay["rd.wxs"].decode()
    assert 'MsiHiddenProperties" Value="RDMK"' in wxs and '-MK &quot;[RDMK]&quot;' in wxs and "cai-rustdesk.ps1" not in wxs.split("</Product>")[0].replace("Name=\"cai-rustdesk.ps1\"", "")


def test_script_nhan_mat_khau_qua_tham_so_va_don_ban_cu(monkeypatch, tmp_path):
    RD = _gia(monkeypatch, tmp_path)
    sc = RD.script_tep_cai()
    assert MK not in sc and "--password $MK" in sc and "param([string]$MK" in sc
    assert sc.index("param(") < sc.index("Start-Transcript")
    assert "cai-rustdesk.ps1" in sc and "Remove-Item -LiteralPath" in sc          # don ban cu co mat khau o Program Files
    monkeypatch.setattr(RD, "mk_chung", lambda: "")
    import pytest
    with pytest.raises(RuntimeError):
        RD.script_tep_cai()


def test_trien_khai_phan_mem_tu_dien_rdmk(monkeypatch):
    from consolesystem.integrations import tk_dongco as DC
    src = open(DC.__file__, encoding="utf-8").read()
    assert 'RDMK="{RD.mk_chung()}"' in src and "ten == RD.TEN_MSI" in src


def test_nhat_ky_cai_che_mat_khau(monkeypatch, tmp_path):
    RD = _gia(monkeypatch, tmp_path)
    sc = RD.script_tep_cai()
    assert sc.index("Stop-Transcript") < sc.index(".Replace($MK, '********')") and "Remove-Item -LiteralPath $lg" in sc   # Start-Transcript ghi ca dong lenh co -MK


def test_msi_cu_chua_mat_khau_bi_xoa_khong_phuc_vu(monkeypatch, tmp_path):
    RD = _gia(monkeypatch, tmp_path)
    monkeypatch.setattr(RD._DD, "APPS_DIR", str(tmp_path))
    monkeypatch.setattr(RD._DD, "GOC", str(tmp_path / "goc"))
    f = tmp_path / RD.TEN_MSI
    f.write_bytes(b"msi cu co " + MK.encode())                          # ban dung truoc khi va, khong co dau ban moi
    assert RD.tep_kho_tt()["co"] is False and not f.exists()
    f.write_bytes(b"msi moi")
    _dau(f)
    assert RD.tep_kho_tt()["co"] is True


def test_duong_tai_chung_khong_tra_msi_cu(monkeypatch, tmp_path):
    """/deployos/console/apps/tai/<ten> gui thang tep tu APPS_DIR, khong duoc tra ban MSI cu con mat khau."""
    from flask import Flask
    from consolesystem.features.deploy_os import dosui_console as DC
    RD = _gia(monkeypatch, tmp_path)
    monkeypatch.setattr(RD._DD, "APPS_DIR", str(tmp_path))
    monkeypatch.setattr(DC, "APPS_DIR", str(tmp_path))
    app = Flask(__name__)
    DC.register_console(app)
    c = app.test_client()
    f = tmp_path / RD.TEN_MSI
    f.write_bytes(b"msi cu co " + MK.encode())                          # ban truoc khi va, khong co dau .v2
    r = c.get("/deployos/console/apps/tai/" + RD.TEN_MSI)
    assert r.status_code == 404 and MK.encode() not in r.data and f.exists()   # chan, khong xoa tep
    (tmp_path / "khac.msi").write_bytes(b"app khac")
    assert c.get("/deployos/console/apps/tai/khac.msi").data == b"app khac"    # tep khac van tai duoc
    f.write_bytes(b"msi moi")
    _dau(f)
    assert c.get("/deployos/console/apps/tai/" + RD.TEN_MSI).data == b"msi moi"


def test_dau_phai_khop_bam_noi_dung(monkeypatch, tmp_path):
    RD = _gia(monkeypatch, tmp_path)
    monkeypatch.setattr(RD._DD, "APPS_DIR", str(tmp_path))
    f = tmp_path / RD.TEN_MSI
    f.write_bytes(b"msi cu co " + MK.encode())
    open(str(f) + ".v2", "w").close()                                   # dau rong (kieu cu) khong du
    assert RD.la_msi_cu(RD.TEN_MSI) is True
    f.write_bytes(b"msi moi")
    _dau(f)
    assert RD.la_msi_cu(RD.TEN_MSI) is False
    f.write_bytes(b"msi bi thay")                                       # thay noi dung, giu dau cu -> bi chan
    assert RD.la_msi_cu(RD.TEN_MSI) is True


def test_msi_cu_duoc_chuyen_sang_cach_ly_khong_xoa(monkeypatch, tmp_path, capsys):
    RD = _gia(monkeypatch, tmp_path)
    apps = tmp_path / "deploy" / "apps"
    apps.mkdir(parents=True)
    monkeypatch.setattr(RD._DD, "APPS_DIR", str(apps))
    monkeypatch.setattr(RD._DD, "GOC", str(tmp_path))
    f = apps / RD.TEN_MSI
    f.write_bytes(b"msi cu co " + MK.encode())
    RD.don_msi_cu()
    assert not f.exists()
    cl = [p for p in (tmp_path / "cach-ly").rglob("*") if p.is_file()]
    assert len(cl) == 1 and cl[0].read_bytes() == b"msi cu co " + MK.encode()   # con nguyen, nam NGOAI deploy/ (share Samba)
    assert "deploy" not in os.path.relpath(str(cl[0]), str(tmp_path)).split(os.sep)
    f.write_bytes(b"msi moi")                                           # tao/tai goi moi van duoc
    _dau(f)
    RD.don_msi_cu()
    assert f.exists() and RD.tep_kho_tt()["co"] is True


def test_khoi_dong_goi_don_msi_cu():
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "consolesystem", "features", "rustdesk", "rustdesk.py"), encoding="utf-8").read()
    assert "RD.don_msi_cu()" in src.split("def register_rustdesk(app):")[1].split("@app.route")[0]


def _samba_doc_duoc(f, uid=65534, gid=65534):
    """Share [deploy] co `force user = nobody`: smbd doc tep voi uid/gid nobody. Tinh theo quyen + chu tep that tren dia."""
    st = os.stat(f)
    if st.st_uid == uid:
        return bool(st.st_mode & 0o400)
    if st.st_gid == gid:
        return bool(st.st_mode & 0o040)
    return bool(st.st_mode & 0o004)


def _goi_cu_khong_chuyen_duoc(monkeypatch, tmp_path):
    RD = _gia(monkeypatch, tmp_path)
    apps = tmp_path / "deploy" / "apps"
    apps.mkdir(parents=True)
    monkeypatch.setattr(RD._DD, "APPS_DIR", str(apps))
    monkeypatch.setattr(RD._DD, "GOC", str(tmp_path))
    f = apps / RD.TEN_MSI
    f.write_bytes(b"msi cu co " + MK.encode())
    os.chmod(f, 0o644)
    assert _samba_doc_duoc(f)                                           # truoc: nobody doc duoc
    def hong(*a, **k):
        raise OSError("gia: khong chuyen duoc")
    monkeypatch.setattr("shutil.move", hong)
    return RD, f


def test_chuyen_cach_ly_loi_thi_khoa_quyen_khong_xoa(monkeypatch, tmp_path, capsys):
    RD, f = _goi_cu_khong_chuyen_duoc(monkeypatch, tmp_path)
    RD.don_msi_cu()
    assert f.exists() and f.read_bytes().startswith(b"msi cu")          # khong xoa
    assert (os.stat(f).st_mode & 0o777) == 0o600
    assert os.stat(f).st_uid != 65534                                   # chu la nobody thi 0600 khong chan duoc Samba: phai bao lai
    assert not _samba_doc_duoc(f)
    assert "KHONG chuyen duoc" in capsys.readouterr().out and RD.la_msi_cu(RD.TEN_MSI)


def test_chmod_loi_thi_ghi_log(monkeypatch, tmp_path, capsys):
    RD, f = _goi_cu_khong_chuyen_duoc(monkeypatch, tmp_path)
    that = os.chmod

    def chmod_hong(p, m, *a, **k):
        if str(p) == str(f):
            raise PermissionError("gia")
        return that(p, m, *a, **k)
    monkeypatch.setattr(os, "chmod", chmod_hong)
    RD.don_msi_cu()
    assert "KHONG chmod" in capsys.readouterr().out and f.exists()


def test_trien_khai_tu_choi_goi_cu(monkeypatch, tmp_path):
    from consolesystem.integrations import tk_dongco as DC
    from consolesystem.features.uem import uem_buoc as UB
    RD, f = _goi_cu_khong_chuyen_duoc(monkeypatch, tmp_path)
    monkeypatch.setattr(DC._DD, "APPS_DIR", str(f.parent))
    monkeypatch.setattr(DC, "url_tai", lambda ip, d: "http://x/" + os.path.basename(d))
    ok, tb = DC._b_phanmem(object(), "10.0.0.1", {"ref": RD.TEN_MSI}, {})
    assert ok is False and "RustDesk" in tb
    kb = UB.tao_kich_ban("msi_cai", {"duong_dan": RD.TEN_MSI, "product_id": "{X}", "tham_so": ""}, "10.0.0.1")
    assert "ST=LOI" in kb and "http://" not in kb
    f.write_bytes(b"msi moi")                                           # goi moi can RDMK
    _dau(f)
    kb = UB.tao_kich_ban("msi_cai", {"duong_dan": RD.TEN_MSI, "product_id": "{X}", "tham_so": ""}, "10.0.0.1")
    assert "ST=LOI" in kb and "http://" not in kb and RD.LOI_MSI_RDMK in kb
    other = f.with_name("other.msi")
    other.write_bytes(b"ordinary")
    kb = UB.tao_kich_ban("msi_cai", {"duong_dan": other.name, "product_id": "{X}"}, "192.0.2.1")
    assert "http://" in kb and "msiexec" in kb and "RDMK" not in kb


def test_cau_sql_msibuild_khong_co_phep_tinh(monkeypatch, tmp_path):
    """msibuild that bao "failed to open query" voi `Type` = `Type` + 8192: cau UPDATE chi duoc gan hang so (tinh san 3122 + 8192)."""
    import re
    RD = _gia(monkeypatch, tmp_path)
    cau = []

    def gia(cmd, cwd=None, **kw):
        if cmd[0].endswith("msibuild"):
            cau.append(cmd[3])
        else:
            open(os.path.join(cwd, "out.msi"), "wb").write(b"msi")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr("shutil.which", lambda n: "/usr/bin/" + n)
    monkeypatch.setattr(subprocess, "run", gia)
    RD.tao_msi(str(tmp_path / "x.msi"))
    assert len(cau) == 1
    tran = re.sub(r"'[^']*'|`[^`]*`", "", cau[0])                       # bo chuoi va ten cot
    assert not re.search(r"[-+*/<>]", tran), cau[0]                    # khong cong/tru/so sanh trong SQL
    assert re.search(r"SET `Type` = 11314 ", cau[0]) and "'RdCai'" in cau[0]
