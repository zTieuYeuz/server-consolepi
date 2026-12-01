"""2.0.11 NV8 (Trung, anh Thoai duyet 01/12): mat khau thiet bi KHONG duoc nam trong argv (ps / /proc/<pid>/cmdline), trong thong bao tra ve,
hay trong nhat ky /logs - ke ca khi tmux treo (TimeoutExpired) hoac loi. Go mat khau = `tmux load-buffer -` (stdin) + `paste-buffer -d`."""
import os
import subprocess
import sys

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from test_v2010_phien_rieng import ENV, app, dn, kho  # noqa: E402,F401

MK = "MkGia#Khong-Duoc-Lo_7731"          # mat khau GIA, chi dung trong test


class GiaTmux:
    """Gia subprocess.run: ghi lai argv + stdin; man hinh luon o dau nhac mat khau; `treo` = cac lenh tmux go phim/dan bi TimeoutExpired."""

    def __init__(self, treo=False):
        self.treo, self.goi = treo, []

    def __call__(self, args, **kw):
        self.goi.append((list(args), kw.get("input")))
        if "capture-pane" in args:
            return subprocess.CompletedProcess(args, 0, stdout="admin@10.0.0.5's password: ", stderr="")
        if self.treo and any(x in args for x in ("send-keys", "load-buffer", "paste-buffer")):
            raise subprocess.TimeoutExpired(args, 5)
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    def argv_co_mk(self):
        return [a for a, _ in self.goi if any(MK in str(x) for x in a)]


def _kiem_khong_lo(gia, kq):
    assert not gia.argv_co_mk(), gia.argv_co_mk()
    assert MK not in repr(kq), kq


@pytest.mark.parametrize("treo", [False, True])
def test_phien_go_mat_khau_qua_stdin(monkeypatch, treo):
    from consolesystem.features.terminal import phien as PH
    gia = GiaTmux(treo)
    monkeypatch.setattr(PH.subprocess, "run", gia)
    try:
        kq = PH.go_mat_khau("u1", "ab12cd34", mk=MK, cho_giay=2)
    except Exception as e:                                       # noqa: BLE001
        kq = ("NGOAI_LE", repr(e))
    _kiem_khong_lo(gia, kq)
    assert kq[0] is (not treo), kq
    if not treo:
        nap = [(a, i) for a, i in gia.goi if "load-buffer" in a]
        assert nap and nap[0][1] == MK and nap[0][0][-1] == "-"            # mat khau di qua stdin
        dan = [a for a, _ in gia.goi if "paste-buffer" in a]
        assert dan and "-d" in dan[0]                                       # dan xong xoa buffer
    else:
        assert "Lỗi" in kq[1] or "không" in kq[1].lower()
    ten = [a[a.index("-b") + 1] for a, _ in gia.goi if "load-buffer" in a]
    if ten:                                                                 # luon don buffer, ke ca khi loi
        assert any("delete-buffer" in a and ten[0] in a for a, _ in gia.goi) or (not treo), gia.goi


@pytest.mark.parametrize("treo", [False, True])
def test_ssh_tu_dien_mat_khau_qua_stdin(monkeypatch, treo):
    from consolesystem.features.terminal import ssh as S
    gia = GiaTmux(treo)
    monkeypatch.setattr(S.subprocess, "run", gia)
    monkeypatch.setattr(S.SP, "lay_khoa", lambda may, nguoi: ("dieu_khien", nguoi))
    monkeypatch.setattr(S.SP, "phien_cua", lambda nguoi, dang_chay=None: ("m1", "ssh-u1"))
    monkeypatch.setattr(S, "tmux_session_exists", lambda ten: True)
    monkeypatch.setattr(S, "lenh_hien_tai", lambda ten: "bash")
    monkeypatch.setattr(S, "ghi_yeu_cau", lambda *a: None)
    monkeypatch.setattr(S, "_chup_man_hinh", lambda ten: "")
    monkeypatch.setattr(S, "_cho_dau_nhac_mat_khau", lambda *a: True)
    try:
        kq = S.start_ssh_in_tmux("10.0.0.5", "admin", 22, MK, nguoi="u1")
    except Exception as e:                                       # noqa: BLE001
        kq = ("NGOAI_LE", repr(e))
    _kiem_khong_lo(gia, kq)
    assert kq[0] is (not treo), kq
    assert any(i == MK for a, i in gia.goi if "load-buffer" in a)


def test_handler_toan_cuc_khong_ghi_argv_cua_subprocess(app, tmp_path, monkeypatch):
    """Loi subprocess lot ra ngoai (TimeoutExpired/CalledProcessError): str(e) chua TOAN BO argv -> /logs khong duoc ghi argv do."""
    from consolesystem.core import errlog as EL
    log = tmp_path / "loi.log"
    monkeypatch.setattr(EL, "LOG_FILE", str(log))
    xu_ly = app.error_handler_spec[None][None][Exception]
    for loi in (subprocess.TimeoutExpired(["tmux", "send-keys", "-l", MK], 5),
                subprocess.CalledProcessError(1, ["tool", "--password", MK])):
        try:
            raise loi
        except subprocess.SubprocessError as e:
            with app.test_request_context("/phien/api/x/mk", environ_overrides=ENV):
                r = xu_ly(e)
        assert r.status_code == 500
    nd = log.read_text(encoding="utf-8")
    assert MK not in nd, nd
    assert "TimeoutExpired" in nd and "CalledProcessError" in nd and "tmux" in nd     # van du de dieu tra


@pytest.mark.skipif(not __import__("shutil").which("tmux"), reason="khong co tmux")
def test_tmux_that_mat_khau_toi_noi_va_buffer_bi_xoa(tmp_path):
    """tmux THAT (socket rieng): phien chay `read -s` ghi ra file; go qua load-buffer/paste-buffer -d -> file dung mat khau, khong con buffer."""
    from consolesystem.features.terminal import go_mk
    sock = str(tmp_path / "tmux.sock")
    ra = tmp_path / "nhan.txt"
    goc = subprocess.run

    def chay(args, **kw):                                         # cung lenh, nhung tren socket rieng (-S), khong dung phien that cua may
        if args and args[0] == "tmux":
            args = ["tmux", "-S", sock] + list(args[1:])
        return goc(args, **kw)
    ten = "cs-test-mk"
    goc(["tmux", "-S", sock, "new-session", "-d", "-s", ten, "bash", "--norc", "-c", "read -rs x; printf %%s \"$x\" > %s; sleep 5" % ra],
        check=True, timeout=10)
    try:
        go_mk.subprocess.run = chay
        ok, loi = go_mk.go_vao_tmux(ten, MK)
        import time
        for _ in range(30):
            if ra.exists() and ra.read_text():
                break
            time.sleep(0.1)
        bufs = goc(["tmux", "-S", sock, "list-buffers"], capture_output=True, text=True, timeout=5).stdout
    finally:
        go_mk.subprocess.run = goc
        goc(["tmux", "-S", sock, "kill-server"], capture_output=True, timeout=5)
    assert ok, loi
    assert ra.read_text() == MK
    assert "cs-mk-" not in bufs, bufs


# ---------------------------------------------------------------------------------- NV8 soat gop go_mk (anh duyet 01/12): 3 sua cung ho
@pytest.mark.parametrize("treo", [False, True])
def test_send_keys_ban_phim_ao_khong_qua_argv(monkeypatch, treo):
    """(1) /api/send-keys: chuoi go (-l) di qua go_mk (stdin), khong nam trong argv; loi -> cau chung, khong str(e)."""
    from consolesystem.features.terminal import terminal as TM
    gia = GiaTmux(treo)
    monkeypatch.setattr(TM.subprocess, "run", gia)
    monkeypatch.setattr(TM, "tmux_session_exists", lambda ten: True)
    ok, msg = TM.send_keys("term-local", MK)
    _kiem_khong_lo(gia, (ok, msg))
    assert ok is (not treo), msg
    assert "TimeoutExpired" not in msg and "tmux" not in msg.split("(")[0], msg
    if not treo:
        assert any(i == MK for a, i in gia.goi if "load-buffer" in a)
        assert not any("Enter" in a for a, _ in gia.goi)                          # chi go chu, khong tu nhan Enter
        gia.goi.clear()
        assert TM.send_keys("term-local", "Enter")[0] and ["tmux", "send-keys", "-t", "=term-local:", "Enter"] in [a for a, _ in gia.goi]
        gia.goi.clear()
        assert TM.send_keys("term-local", ";")[0] and any(i == ";" for a, i in gia.goi if "load-buffer" in a)


def test_bo_qua_loi_subprocess_khong_ghi_argv(caplog):
    """(2) nhatky.bo_qua: SubprocessError chi ghi ten loai + cmd[0] (journald -> /logs), khong str(loi)."""
    from consolesystem.core import nhatky
    nhatky._lan_cuoi.clear()
    for loi in (subprocess.TimeoutExpired(["tmux", "send-keys", "-l", MK], 5), subprocess.CalledProcessError(1, ["tool", "--password", MK])):
        try:
            raise loi
        except Exception as _loi:
            nhatky.bo_qua(_loi, moi_giay=0)
    assert MK not in caplog.text, caplog.text
    assert "TimeoutExpired" in caplog.text and "tmux" in caplog.text and "CalledProcessError" in caplog.text and "tool" in caplog.text


@pytest.mark.parametrize("xau", ["ab\ncd", "ab\rcd", "ab\r\n"])
def test_luu_mat_khau_chan_xuong_dong(app, xau):
    """(3) luu mat khau thiet bi (ssh/telnet) co CR/LF -> tu choi ro rang (paste doi LF->CR: phan sau bi go nhu LENH tren thiet bi)."""
    from consolesystem.features.terminal import phien as PH
    ok, loi, _ = PH.luu("u1", {"loai": "ssh", "ten": "SW", "host": "10.0.0.5", "user": "admin", "mat_khau": xau, "luu_mat_khau": "1"})
    assert ok is False and "xuống dòng" in loi, loi
    assert PH.luu("u1", {"loai": "ssh", "ten": "SW", "host": "10.0.0.5", "user": "admin", "mat_khau": "dung#1", "luu_mat_khau": "1"})[0]


def test_nhap_csv_mat_khau_xuong_dong_bi_loi_dong(app):
    from consolesystem.features.terminal import phien as PH
    csv = 'ten,loai,host,user,mat_khau\nSW,ssh,10.0.0.5,admin,"ab\ncd"\n'.encode()
    loi, ds, _ = PH.nhap_csv("u1", csv)
    assert ds[0]["trang_thai"] == "loi" and "xuống dòng" in ds[0]["loi"], ds


@pytest.mark.parametrize("xau", ["ab\ncd", "x\r"])
def test_go_mk_tu_choi_xuong_dong(monkeypatch, xau):
    """Phong thu: go_vao_tmux (ssh trang SSH, mk nhap tay o phien) cung tu choi CR/LF, khong go gi vao tmux."""
    from consolesystem.features.terminal import go_mk
    gia = GiaTmux()
    monkeypatch.setattr(go_mk.subprocess, "run", gia)
    ok, msg = go_mk.go_vao_tmux("p", xau)
    assert ok is False and "xuống dòng" in msg and not gia.goi


@pytest.mark.skipif(not __import__("shutil").which("tmux"), reason="khong co tmux")
def test_tmux_that_ban_phim_ao_go_tung_ky_tu(tmp_path):
    """Ban phim ao qua buffer: ky tu thuong (ke ca ';' va dau cach) toi dung, Enter van la phim dieu khien."""
    from consolesystem.features.terminal import terminal as TM
    sock = str(tmp_path / "tmux.sock")
    ra = tmp_path / "nhan.txt"
    goc = subprocess.run

    def chay(args, **kw):
        if args and args[0] == "tmux":
            args = ["tmux", "-S", sock] + list(args[1:])
        return goc(args, **kw)
    ten = "cs-test-vk"
    goc(["tmux", "-S", sock, "new-session", "-d", "-s", ten, "bash", "--norc", "-c", "read -rs x; printf %%s \"$x\" > %s; sleep 5" % ra],
        check=True, timeout=10)
    cu = TM.tmux_session_exists
    try:
        TM.subprocess.run = chay
        TM.tmux_session_exists = lambda t: True
        kq = [TM.send_keys(ten, k) for k in ("a", ";", "Space", "b", " ", "c", "Enter")]
        import time
        for _ in range(30):
            if ra.exists() and ra.read_text():
                break
            time.sleep(0.1)
    finally:
        TM.subprocess.run = goc
        TM.tmux_session_exists = cu
        goc(["tmux", "-S", sock, "kill-server"], capture_output=True, timeout=5)
    assert all(k[0] for k in kq), kq
    assert ra.read_text() == "a; b c"
