"""2.2.3: kho USB khong di theo lien ket, nhat ky tach ISO va phu de trang phai thoat HTML. Chay ma that (Flask / node)."""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import time

import pytest

from test_v208_xss import app  # noqa: F401  (fixture Flask that; test_v208_xss them src vao sys.path)

DOC = "<img src=x onerror=alert(1)>"


@pytest.fixture(autouse=True)
def _tai_khoan_rieng(monkeypatch, tmp_path):
    """Phien gia chi co "user": may da co ban ghi root buoc MFA thi bi dan sang dang nhap. Moi test mot kho tai khoan rong."""
    from consolesystem.core import nguoidung as ND
    monkeypatch.setattr(ND, "FILE", str(tmp_path / "nguoi-dung.json"))
    monkeypatch.setattr(ND, "FILE_KHOA", str(tmp_path / "nguoi-dung.key"))


def _client(app):
    c = app.test_client()
    with c.session_transaction() as s:
        s["user"] = "root"
    return c


# ---------------------------------------------------------------- 1. kho USB
@pytest.fixture
def usb(monkeypatch, tmp_path):
    """USB gia: lsblk tra ve diem mount trong thu muc tam; 'ngoai' la thu muc he thong khong duoc dung toi."""
    from consolesystem.features.files import storage
    mnt, ngoai, the_nho = tmp_path / "mnt", tmp_path / "ngoai", tmp_path / "the-nho"
    mnt.mkdir(), ngoai.mkdir()
    (ngoai / "shadow").write_text("bi-mat")
    monkeypatch.setattr(storage, "LOCAL_DIR", str(the_nho))
    monkeypatch.setattr(storage.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        a, 0, stdout='TRAN="usb" MOUNTPOINT="%s"\n' % mnt))
    return storage, mnt / "console-pi-storage", ngoai


def _tep(ten, noi_dung=b"moi"):
    f = io.BytesIO(noi_dung)
    f.filename = ten
    return f


def test_usb_binh_thuong_van_dung(usb):
    st, kho, _ = usb
    assert st.save_upload(_tep("a.txt"))[0]
    assert st.storage_dir() == (str(kho), True)
    assert (kho / "a.txt").read_bytes() == b"moi"
    assert [f["name"] for f in st.list_files()[2]] == ["a.txt"]
    assert st.delete_file("a.txt")[0]
    assert not list(kho.iterdir())


def test_thu_muc_kho_la_lien_ket_thi_khong_dung_usb(usb):
    st, kho, ngoai = usb
    kho.symlink_to(ngoai)
    assert st.storage_dir()[1] is False
    assert not st.delete_file("shadow")[0]
    assert (ngoai / "shadow").exists()


@pytest.mark.parametrize("duoi", [".part", ".sha256"])
def test_tai_len_khong_ghi_theo_lien_ket(usb, duoi):
    st, kho, ngoai = usb
    kho.mkdir()
    (kho / ("a.txt" + duoi)).symlink_to(ngoai / "shadow")
    assert st.save_upload(_tep("a.txt", b"ghi-de"))[0]
    assert (ngoai / "shadow").read_text() == "bi-mat"
    assert (kho / "a.txt").read_bytes() == b"ghi-de" and not (kho / "a.txt").is_symlink()


def test_part_do_dang_con_sot_khong_chan_tai_lai(usb):
    st, kho, _ = usb
    kho.mkdir()
    (kho / "a.txt.part").write_bytes(b"do dang")
    assert st.save_upload(_tep("a.txt"))[0]
    assert (kho / "a.txt").read_bytes() == b"moi"


def test_tep_lien_ket_khong_liet_ke_khong_tai_khong_doc_sha(usb, app):
    st, kho, ngoai = usb
    kho.mkdir()
    (kho / "lk.txt").symlink_to(ngoai / "shadow")
    (kho / "b.txt").write_text("x")
    (kho / "b.txt.sha256").symlink_to(ngoai / "shadow")
    ds = st.list_files()[2]
    assert [(f["name"], f["sha"]) for f in ds] == [("b.txt", "")]
    assert _client(app).get("/storage/tai/lk.txt").status_code == 404
    assert not st.delete_file("lk.txt")[0]


# ---------------------------------------------------------------- 2. nhat ky tach ISO
@pytest.mark.skipif(not shutil.which("node"), reason="can node")
def test_trang_tach_iso_thoat_ten_tep_trong_iso(app, monkeypatch, tmp_path):
    from consolesystem.features.deploy_os import dosui_os
    monkeypatch.setattr(dosui_os, "lay_os", lambda i: {"id": i, "ten_hien_thi": "Win"})
    h = _client(app).get("/deployos/os/win/tach").get_data(as_text=True)
    js = next(s for s in re.findall(r"<script>(.*?)</script>", h, re.S) if "tach/tien-do" in s)
    ten = DOC + ".wim"
    t = {"phan_tram": 1, "ten_buoc": ten, "buoc": 1, "tong_buoc": 2, "nhat_ky": [[ten, "ok", ten]],
         "chay": False, "xong": False, "loi": ten, "giay": 1}
    tep = tmp_path / "t.js"
    tep.write_text("""var o = {};
global.document = { getElementById: function(i) { return o[i] || (o[i] = {style: {}}); } };
global.fetch = function() { return Promise.resolve({json: function() { return %s; }}); };
%s
setTimeout(function() { console.log(o['nhat-ky'].innerHTML + o['ket-qua'].innerHTML); process.exit(0); }, 50);
""" % (json.dumps(t), js))
    ra = subprocess.run(["node", str(tep)], capture_output=True, text=True, timeout=30)
    assert ra.returncode == 0, ra.stderr
    assert "&lt;img" in ra.stdout and "<img" not in ra.stdout


# ---------------------------------------------------------------- 3. phu de trang
def test_render_page_thoat_phu_de(app):
    from consolesystem.web.layout import render_page
    with app.test_request_context("/"):
        h = render_page("", title="T", subtitle=f"Driver - {DOC}")
    assert DOC not in h and "Driver - &lt;img" in h


# ---------------------------------------------------------------- 4. tep kich ban PXE (phan khong doi thao tac cai)
@pytest.mark.parametrize("dau", [{"environ_overrides": {"REMOTE_ADDR": "8.8.8.8"}},
                                 {"headers": {"CF-Connecting-IP": "203.0.113.9"}}])
def test_tai_khoan_dang_nhap_tu_ngoai_khong_tai_duoc_tep_pxe(app, monkeypatch, tmp_path, dau):
    from consolesystem.core import duongdan
    from consolesystem.features.deploy_os import pxe
    (tmp_path / "_pxe" / "kb").mkdir(parents=True)
    (tmp_path / "_pxe" / "kb" / "unattend.xml").write_text("<x/>")
    monkeypatch.setattr(duongdan, "BOOT_DIR", str(tmp_path))
    monkeypatch.setattr(pxe, "dang_bat", lambda: True)
    url = "/deployos/pxeboot/_pxe/kb/unattend.xml"
    assert _client(app).get(url, **dau).status_code == 404
    assert _client(app).get(url, environ_overrides={"REMOTE_ADDR": "192.168.1.50"}).status_code == 200


def test_thu_muc_kich_ban_dong_voi_tftp(monkeypatch, tmp_path):
    """dnsmasq (TFTP, tftp-root=BOOT_DIR) chay bang tai khoan thuong: thu muc 0700 cua root thi khong doc duoc."""
    from consolesystem.features.deploy_os import un_nhung
    monkeypatch.setattr(un_nhung, "sinh_file_nhung", lambda d, ip: {"unattend.xml": "<x/>"})
    dich = tmp_path / "kb"
    cu = os.umask(0o022)                                    # nhu may that; umask chat se che loi
    try:
        assert un_nhung.ghi_file_nhung({}, "192.168.1.1", str(dich))[0]
    finally:
        os.umask(cu)
    assert dich.stat().st_mode & 0o777 == 0o700


def test_thu_muc_kich_ban_cu_duoc_dong_khi_khoi_dong(monkeypatch, tmp_path):
    from flask import Flask
    from consolesystem.core import duongdan
    from consolesystem.features.deploy_os import pxe
    cu = tmp_path / "_pxe" / "cu"
    cu.mkdir(parents=True)
    cu.chmod(0o755)
    monkeypatch.setattr(duongdan, "BOOT_DIR", str(tmp_path))
    pxe.register_pxe(Flask("t"))
    assert cu.stat().st_mode & 0o777 == 0o700


# ---------------------------------------------------------------- 5. PCAP tren USB (cung kieu loi 1)
@pytest.fixture
def usb_pcap(usb, monkeypatch, tmp_path):
    from nettools import pcap
    _, kho, ngoai = usb                                   # cung lsblk gia voi kho USB
    monkeypatch.setattr(pcap, "LOCAL_CAPTURE_DIR", str(tmp_path / "bat-goi"))
    return pcap, kho.parent / "console-pi-captures", ngoai


def test_pcap_thu_muc_la_lien_ket_thi_khong_dung_usb(usb_pcap):
    pc, thu_muc, ngoai = usb_pcap
    assert pc.get_capture_dir() == str(thu_muc)           # USB binh thuong van dung
    thu_muc.rmdir()
    thu_muc.symlink_to(ngoai)
    assert pc.get_capture_dir() == pc.LOCAL_CAPTURE_DIR


def test_pcap_chuyen_van_ban_khong_ghi_theo_lien_ket(usb_pcap, monkeypatch):
    pc, thu_muc, ngoai = usb_pcap
    thu_muc.mkdir()
    (thu_muc / "a.pcap").write_bytes(b"x")
    (thu_muc / "a.pcap.txt").symlink_to(ngoai / "shadow")
    that = pc.subprocess.run

    def chay(cmd, **k):
        if cmd[0] != "tshark":
            return that(cmd, **k)
        k["stdout"].write("noi dung goi")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(pc.subprocess, "run", chay)
    assert pc.convert_to_text("a.pcap")["ok"]
    assert (ngoai / "shadow").read_text() == "bi-mat"
    assert (thu_muc / "a.pcap.txt").read_text() == "noi dung goi"


def test_pcap_tep_lien_ket_khong_liet_ke_khong_tai_khong_chuyen(usb_pcap, app):
    pc, thu_muc, ngoai = usb_pcap
    thu_muc.mkdir()
    (thu_muc / "lk.pcap").symlink_to(ngoai / "shadow")
    (thu_muc / "b.pcap").write_bytes(b"x")
    (thu_muc / "b.pcap.txt").symlink_to(ngoai / "shadow")
    assert [(f["name"], f["has_text"]) for f in pc.list_captures()[1]] == [("b.pcap", False)]
    assert not pc.convert_to_text("lk.pcap")["ok"]
    c = _client(app)
    for ten in ("lk.pcap", "b.pcap.txt"):
        assert c.get("/nettools/pcap/download/" + ten).status_code == 404
    assert c.get("/nettools/pcap/download/b.pcap").status_code == 200


def _ghi_nhu_tcpdump(cmd, k):
    """tcpdump gia: ghi vao stdout khi "-w -", con lai mo tep theo ten nhu that."""
    ra = cmd[cmd.index("-w") + 1]
    if ra == "-":
        k["stdout"].write(b"goi")
        k["stdout"].flush()
    else:
        with open(ra, "wb") as f:
            f.write(b"goi")


@pytest.fixture
def bat_goi(usb_pcap, monkeypatch):
    """start_capture chay duoc voi tcpdump gia; dat['truoc'] chay dung luc tien trinh khoi dong (sau moi buoc kiem)."""
    pc, thu_muc, ngoai = usb_pcap
    thu_muc.mkdir()
    monkeypatch.setattr(pc.time, "strftime", lambda *a: "20260101_000000")
    from consolesystem.core import phancung
    monkeypatch.setattr(phancung, "danh_sach_cong", lambda: [{"ten": "eth0"}])
    monkeypatch.setattr(pc, "free_space_mb", lambda p: 10**6)
    monkeypatch.setitem(pc.CAPTURE_STATE, "proc", None)
    dat = {"truoc": lambda: None, "ghi": _ghi_nhu_tcpdump}

    class Gia:
        pid = 1

        def __init__(self, cmd, **k):
            dat["truoc"]()
            dat["ghi"](cmd, k)

        def poll(self):
            return 0

    monkeypatch.setattr(pc.subprocess, "Popen", Gia)
    return pc, thu_muc, ngoai, thu_muc / "capture_eth0_20260101_000000.pcap", dat


def test_pcap_bat_goi_khong_ghi_theo_lien_ket_dat_san(bat_goi):
    pc, _, ngoai, dich, _ = bat_goi
    dich.symlink_to(ngoai / "shadow")
    assert pc.start_capture(iface="eth0")["ok"]
    assert (ngoai / "shadow").read_text() == "bi-mat"
    assert dich.read_bytes() == b"goi" and not dich.is_symlink()


def test_pcap_bat_goi_doi_tep_thanh_lien_ket_sau_khi_kiem(bat_goi):
    pc, _, ngoai, dich, dat = bat_goi

    def doi():
        if os.path.lexists(dich):
            dich.unlink()
        dich.symlink_to(ngoai / "shadow")

    dat["truoc"] = doi
    pc.start_capture(iface="eth0")
    assert (ngoai / "shadow").read_text() == "bi-mat"


def test_pcap_dia_chi_doc_bao_loi_khong_nem_ngoai_le(bat_goi, monkeypatch, app):
    pc = bat_goi[0]
    from consolesystem.core import lienket

    def chi_doc(*a, **k):
        raise OSError(30, "Read-only file system")

    monkeypatch.setattr(lienket, "bo_muc_cu", chi_doc)
    monkeypatch.setattr(pc, "bo_muc_cu", chi_doc, raising=False)
    r = pc.start_capture(iface="eth0")
    assert not r["ok"] and "Read-only" in r["error"]
    assert not pc.CAPTURE_STATE["proc"]


def test_pcap_tcpdump_khong_chay_duoc_khong_de_lai_tep_rong(bat_goi):
    pc, thu_muc, _, _, dat = bat_goi
    dat["ghi"] = lambda cmd, k: None                       # tcpdump thoat ngay, chua ghi gi
    pc.start_capture(iface="eth0")
    het = time.time() + 3
    while time.time() < het and list(thu_muc.iterdir()):
        time.sleep(0.05)
    assert not list(thu_muc.iterdir())


@pytest.mark.parametrize("viec", ["liet_ke", "tai", "chuyen", "bat"])
def test_pcap_doi_thu_muc_thanh_lien_ket_sau_khi_chon(bat_goi, monkeypatch, app, viec):
    """Khoang dua: thu muc capture bi thay bang lien ket ngay sau khi chon xong."""
    pc, thu_muc, ngoai, dich, _ = bat_goi
    (thu_muc / "a.pcap").write_bytes(b"x")
    (ngoai / "a.pcap").write_text("bi-mat")
    chon = pc.get_capture_dir

    def chon_roi_doi():
        d = chon()
        thu_muc.rename(thu_muc.with_name("cu"))
        thu_muc.symlink_to(ngoai)
        return d

    monkeypatch.setattr(pc, "get_capture_dir", chon_roi_doi)
    if viec == "liet_ke":
        assert pc.list_captures()[1] == []
    elif viec == "tai":
        assert _client(app).get("/nettools/pcap/download/a.pcap").status_code == 404
    elif viec == "chuyen":
        assert not pc.convert_to_text("a.pcap")["ok"]
        assert not (ngoai / "a.pcap.txt").exists()
    else:
        assert not pc.start_capture(iface="eth0")["ok"]
        assert not (ngoai / dich.name).exists()


def test_pcap_chuyen_doc_dung_tep_da_kiem(usb_pcap, monkeypatch):
    pc, thu_muc, ngoai = usb_pcap
    thu_muc.mkdir()
    (thu_muc / "a.pcap").write_bytes(b"goi that")

    def chay(cmd, **k):
        if cmd[0] != "tshark":
            return subprocess.CompletedProcess(cmd, 0, stdout='TRAN="usb" MOUNTPOINT="%s"\n' % thu_muc.parent)
        (thu_muc / "a.pcap").unlink()
        (thu_muc / "a.pcap").symlink_to(ngoai / "shadow")
        ten = cmd[cmd.index("-r") + 1]
        k["stdout"].write((k["stdin"].read() if ten == "-" else open(ten, "rb").read()).decode())
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(pc.subprocess, "run", chay)
    assert pc.convert_to_text("a.pcap")["ok"]
    assert (thu_muc / "a.pcap.txt").read_text() == "goi that"


@pytest.mark.parametrize("ra,ok", [("", False), ("mot goi\n", True)])
def test_pcap_tshark_loi(usb_pcap, monkeypatch, ra, ok):
    """Tep sai dinh dang: bao loi, khong de .txt rong. Tep bi cat (cham gioi han) van giu phan doc duoc."""
    pc, thu_muc, _ = usb_pcap
    thu_muc.mkdir()
    (thu_muc / "a.pcap").write_bytes(b"x")

    def chay(cmd, **k):
        if cmd[0] != "tshark":
            return subprocess.CompletedProcess(cmd, 0, stdout='TRAN="usb" MOUNTPOINT="%s"\n' % thu_muc.parent)
        k["stdout"].write(ra)
        k["stdout"].flush()
        return subprocess.CompletedProcess(cmd, 2)

    monkeypatch.setattr(pc.subprocess, "run", chay)
    assert pc.convert_to_text("a.pcap")["ok"] is ok
    assert (thu_muc / "a.pcap.txt").exists() is ok


def test_pcap_tai_ve_du_tep_va_tai_tiep_duoc(usb_pcap, app):
    _, thu_muc, _ = usb_pcap
    thu_muc.mkdir()
    (thu_muc / "a.pcap").write_bytes(b"0123456789" * 100)
    c = _client(app)
    r = c.get("/nettools/pcap/download/a.pcap")
    assert r.status_code == 200 and r.content_length == 1000 == len(r.data)
    assert r.headers["Content-Disposition"].startswith("attachment") and "a.pcap" in r.headers["Content-Disposition"]
    assert c.get("/nettools/pcap/download/a%00.pcap").status_code == 404
    r = c.get("/nettools/pcap/download/a.pcap", headers={"Range": "bytes=10-19"})
    assert r.status_code == 206 and r.data == b"0123456789"


# ---------------------------------------------------------------- 6. kho USB: khoang dua kiem/mo
@pytest.mark.parametrize("viec", ["liet_ke", "tai_len", "tai_ve", "xoa"])
def test_kho_doi_thu_muc_thanh_lien_ket_sau_khi_chon(usb, app, monkeypatch, viec):
    st, kho, ngoai = usb
    kho.mkdir()
    (kho / "a.txt").write_text("x")
    (ngoai / "a.txt").write_text("bi-mat")
    chon = st.storage_dir

    def chon_roi_doi():
        ra = chon()
        kho.rename(kho.with_name("cu"))
        kho.symlink_to(ngoai)
        return ra

    monkeypatch.setattr(st, "storage_dir", chon_roi_doi)
    if viec == "liet_ke":
        assert st.list_files()[2] == []
    elif viec == "tai_len":
        assert not st.save_upload(_tep("moi.txt"))[0]
        assert not list(ngoai.glob("moi*"))
    elif viec == "tai_ve":
        assert _client(app).get("/storage/tai/a.txt").status_code == 404
    else:
        assert not st.delete_file("a.txt")[0]
        assert (ngoai / "a.txt").read_text() == "bi-mat"


def test_kho_hai_luot_tai_cung_ten_khong_dam_len_nhau(usb):
    st, kho, _ = usb
    ket = []

    class Chen:                                            # dang doc do thi mot luot khac tai cung ten len xong
        filename = "a.txt"
        buoc = 0

        def read(self, n):
            self.buoc += 1
            if self.buoc == 1:
                return b"mot"
            if self.buoc == 2:
                ket.append(st.save_upload(_tep("a.txt", b"hai")))
            return b""

    ket.append(st.save_upload(Chen()))
    assert [k[0] for k in ket] == [True, True], ket
    ds = st.list_files()[2]
    assert sorted((kho / f["name"]).read_bytes() for f in ds) == [b"hai", b"mot"]
    for f in ds:
        assert f["sha"] == hashlib.sha256((kho / f["name"]).read_bytes()).hexdigest()[:16]


def test_kho_tai_ve_du_tep_va_tai_tiep_duoc(usb, app):
    st, _, _ = usb
    assert st.save_upload(_tep("a b.txt", b"0123456789"))[0]
    c = _client(app)
    r = c.get("/storage/tai/a b.txt")
    assert r.status_code == 200 and r.data == b"0123456789" and r.content_length == 10
    assert r.headers["Content-Disposition"].startswith("attachment") and r.headers.get("ETag")
    assert c.get("/storage/tai/a b.txt", headers={"Range": "bytes=2-3"}).data == b"23"


def test_kho_trong_may_la_lien_ket_cua_quan_tri_van_dung(usb, monkeypatch, tmp_path):
    st = usb[0]
    (tmp_path / "dia-khac").mkdir()
    (tmp_path / "kho-may").symlink_to(tmp_path / "dia-khac")
    monkeypatch.setattr(st, "LOCAL_DIR", str(tmp_path / "kho-may"))
    monkeypatch.setattr(st, "_usb_dir", lambda: None)
    assert st.save_upload(_tep("a.txt"))[0]
    assert [f["name"] for f in st.list_files()[2]] == ["a.txt"]


def test_kho_tep_sha_khong_lo_chi_doc_phan_dau(usb):
    st, kho, _ = usb
    kho.mkdir()
    (kho / "a.txt").write_text("x")
    (kho / "a.txt.sha256").write_text(" " * 4096 + "qua-xa")      # tep khong lo tren o: khong duoc nap ca vao RAM
    assert st.list_files()[2][0]["sha"] == ""


# ---------------------------------------------------------------- 7. tai xuong: tep phai dong o moi duong
@pytest.fixture(params=["kho", "pcap"])
def tai_xuong(request, usb_pcap, app, monkeypatch):
    """Ca hai cho goi ham gui tep; 'mo' giu moi tep da mo de soi (con tham chieu nen GC khong dong ho)."""
    from consolesystem.web import gui_tep
    _, thu_muc, _ = usb_pcap
    if request.param == "kho":
        thu_muc = thu_muc.with_name("console-pi-storage")
    thu_muc.mkdir()
    (thu_muc / "a.pcap").write_bytes(b"0123456789")
    mo, that = [], gui_tep.mo_doc

    def ghi_lai(*a):
        mo.append(that(*a))
        return mo[-1]

    monkeypatch.setattr(gui_tep, "mo_doc", ghi_lai)
    url = ("/storage/tai/" if request.param == "kho" else "/nettools/pcap/download/") + "a.pcap"
    return _client(app), url, mo


@pytest.mark.parametrize("cach,dau,ma", [
    ("get", {"Range": "bytes=100-"}, 416),
    ("get", {"Range": "bytes=abc"}, 416),
    ("get", {"Range": "bytes=2-3"}, 206),
    ("get", {"If-Modified-Since": "Fri, 01 Jan 2100 00:00:00 GMT"}, 304),
    ("get", {"If-Match": '"khac"'}, 412),
    ("head", {}, 200),
])
def test_tai_xuong_dong_tep(tai_xuong, cach, dau, ma):
    c, url, mo = tai_xuong
    r = getattr(c, cach)(url, headers=dau)
    assert r.status_code == ma
    r.close()                                             # may chu WSGI goi close() sau khi gui xong
    assert len(mo) == 1 and mo[0].closed


@pytest.mark.parametrize("hong", ["send_file", "fstat"])
def test_tai_xuong_loi_giua_chung_van_dong_tep(tai_xuong, monkeypatch, hong):
    from consolesystem.web import gui_tep
    c, url, mo = tai_xuong

    def nem(*a, **k):
        raise OSError(5, "I/O error")                     # vd rut USB giua chung

    if hong == "send_file":
        monkeypatch.setattr(gui_tep, "send_file", nem)
    else:
        that = gui_tep.mo_doc

        def mo_roi_hong(*a):
            f = that(*a)
            monkeypatch.setattr(gui_tep.os, "fstat", nem)
            return f

        monkeypatch.setattr(gui_tep, "mo_doc", mo_roi_hong)
    try:
        assert c.get(url).status_code == 500
    except OSError:
        pass                                              # Flask o che do chay thu nem thang loi ra
    monkeypatch.undo()
    assert len(mo) == 1 and mo[0].closed


def test_mo_doc_fstat_loi_khong_ro_descriptor(tmp_path, monkeypatch):
    from consolesystem.core import lienket
    (tmp_path / "a").write_text("x")
    d = os.open(tmp_path, os.O_RDONLY)
    truoc = len(os.listdir("/proc/self/fd"))

    def nem(fd):
        raise OSError(5, "I/O error")

    monkeypatch.setattr(lienket.os, "fstat", nem)
    with pytest.raises(OSError):
        lienket.mo_doc(d, "a")
    monkeypatch.undo()
    assert len(os.listdir("/proc/self/fd")) == truoc
    os.close(d)


def test_tai_xuong_etag_cu_thi_gui_lai_du_ngay_chua_doi(tai_xuong):
    """Tep doi noi dung trong cung mot giay: ETag phai duoc xet truoc If-Modified-Since."""
    c, url, mo = tai_xuong
    r = c.get(url, headers={"If-None-Match": '"etag-cu"', "If-Modified-Since": "Fri, 01 Jan 2100 00:00:00 GMT"})
    assert r.status_code == 200 and r.data == b"0123456789"
    r.close()
    r = c.get(url, headers={"If-None-Match": r.headers["ETag"]})
    assert r.status_code == 304
    r.close()
    assert all(f.closed for f in mo)
