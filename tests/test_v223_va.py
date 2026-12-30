"""2.2.3: kho USB khong di theo lien ket, nhat ky tach ISO va phu de trang phai thoat HTML. Chay ma that (Flask / node)."""
import io
import json
import os
import re
import shutil
import subprocess

import pytest

from test_v208_xss import app  # noqa: F401  (fixture Flask that; test_v208_xss them src vao sys.path)

DOC = "<img src=x onerror=alert(1)>"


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
