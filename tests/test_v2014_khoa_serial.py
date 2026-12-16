"""2.0.14: khoa cong console (serial) cho nguoi lay cong truoc. Chay THAT voi tmux (may chu tmux rieng, xem conftest) + cong gia (cap pty hdh, thay cho socat: may nay khong co socat/microcom/ttyd)."""
import os
import pty
import runpy
import subprocess
import sys
import tempfile
import tty
import textwrap
import threading
import time

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))

from consolesystem.core import chongdoan as CD  # noqa: E402
from consolesystem.core import khoa_serial as KS  # noqa: E402
from consolesystem.core import kho_phien as KP  # noqa: E402
from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import phien_co_chu as PV  # noqa: E402

ENV = {"REMOTE_ADDR": "192.168.1.50"}
MK = "mat-khau-thu-nghiem"
DEV = "ttyUSB0"
TMUX = "console-" + DEV
BI_MAT = "MAN-HINH-CUA-A-123"

MICROCOM_GIA = textwrap.dedent("""
    import os, select, sys
    fd = os.open(sys.argv[1], os.O_RDWR | os.O_NOCTTY)
    while True:
        r, _, _ = select.select([0, fd], [], [])
        if fd in r:
            d = os.read(fd, 4096)
            if not d: break
            os.write(1, d)
        if 0 in r:
            d = os.read(0, 4096)
            if not d: break
            os.write(fd, d)
""")


# ------------------------------------------------------------------------------------------ cong gia + tmux
class CongGia:
    """Cap pty: `master` = phia THIET BI (test ghi 'man hinh cua thiet bi', doc phim da go); `slave_path` = file /dev/pts/N ma microcom gia mo."""

    def __init__(self, tmp):
        self.master, self.slave = pty.openpty()
        tty.setraw(self.slave)                                              # raw ngay tu dau: du lieu thiet bi gui truoc khi microcom gia mo khong bi flush
        tty_path = os.ttyname(self.slave)
        self.script = os.path.join(tmp, "microcom_gia.py")
        open(self.script, "w").write(MICROCOM_GIA)
        self.lenh = "stty raw -echo; exec python3 %s %s" % (self.script, tty_path)

    def mo_phien(self, dev=DEV):
        subprocess.run(["tmux", "new-session", "-d", "-x", "100", "-y", "30", "-s", "console-" + dev, self.lenh], check=True)
        KS.dat_hook(dev)

    def thiet_bi_in(self, chu):
        os.write(self.master, chu.encode() + b"\r\n")

    def thiet_bi_nhan(self, cho=0.8):
        import select
        out = b""
        het = time.time() + cho
        while time.time() < het:
            r, _, _ = select.select([self.master], [], [], 0.1)
            if r:
                out += os.read(self.master, 4096)
        return out.decode(errors="replace")


def man_hinh(dev=DEV):
    r = subprocess.run(["tmux", "capture-pane", "-p", "-S", "-", "-t", "=console-%s:" % dev], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def co_phien(dev=DEV):
    return subprocess.run(["tmux", "has-session", "-t", "=console-%s:" % dev], capture_output=True).returncode == 0


def cho(dk, giay=6.0):
    het = time.time() + giay
    while time.time() < het:
        if dk():
            return True
        time.sleep(0.1)
    return dk()


class Khach:
    """Trinh duyet gia: `tmux attach` trong 1 pty (nhu ttyd moi tab)."""

    def __init__(self, dev=DEV):
        m, s = pty.openpty()
        self.p = subprocess.Popen(["tmux", "attach", "-t", "=console-%s:" % dev], stdin=s, stdout=s, stderr=s, env=dict(os.environ, TERM="xterm"))
        self.fds = (m, s)
        assert cho(lambda: KS._trang_thai(dev) and KS._trang_thai(dev)[0] >= 1)

    def dong(self):
        self.p.kill()
        self.p.wait()
        for f in self.fds:
            os.close(f)


@pytest.fixture
def gia(tmp_path):
    return CongGia(str(tmp_path))


@pytest.fixture
def dong_ho(monkeypatch):
    t = [time.time()]
    monkeypatch.setattr(KS, "_gio", lambda: t[0])
    return t


# ------------------------------------------------------------------------------------------ module khoa (tmux that)
def test_ai_lay_truoc_thi_nguoi_sau_bi_chan(gia, dong_ho):
    assert KS.chiem(DEV, "uid-a", "An") == (True, "An")
    assert KS.chiem(DEV, "uid-a", "An") == (True, "An")                    # cung nguoi (nhieu tab): van duoc
    assert KS.chiem(DEV, "uid-b", "Binh") == (False, "An")
    assert KS.nguoi_giu(DEV) == {"chu": "uid-a", "ten": "An"}
    assert KS.chiem("ttyUSB1", "uid-b", "Binh") == (True, "Binh")          # cong khac khong lien quan
    assert KS.chiem("khong-phai-cong", "uid-a", "An")[0] is False


def test_phut_9_con_chan_sau_10_phut_thi_duoc_va_man_hinh_cu_mat(gia, dong_ho):
    assert KS.chiem(DEV, "uid-a", "An")[0]
    gia.mo_phien()
    gia.thiet_bi_in(BI_MAT)
    assert cho(lambda: BI_MAT in (man_hinh() or ""))
    k = Khach()
    k.dong()                                                                # A dong trinh duyet; phien tmux van song
    assert co_phien() and cho(lambda: KS._trang_thai(DEV)[1] > 0)           # hook that da ghi moc luc ngat
    roi = KS._trang_thai(DEV)[1]
    dong_ho[0] = roi + 9 * 60
    assert KS.chiem(DEV, "uid-b", "Binh") == (False, "An")                  # phut thu 9: van chan
    assert BI_MAT in man_hinh()
    dong_ho[0] = roi + 10 * 60 + 1
    assert KS.chiem(DEV, "uid-b", "Binh") == (True, "Binh")                 # sau 10 phut: B duoc lay
    assert not co_phien()                                                   # ban giao: phien cu bi giet -> khong con man hinh cu
    assert KS.nguoi_giu(DEV)["chu"] == "uid-b"
    gia.mo_phien()                                                          # script mo tao phien moi
    assert BI_MAT not in (man_hinh() or "")


def test_con_tab_khac_cua_cung_nguoi_thi_khong_het_han(gia, dong_ho):
    KS.chiem(DEV, "uid-a", "An")
    gia.mo_phien()
    k1, k2 = Khach(), Khach()
    k1.dong()                                                               # dong 1 tab: con 1 tab -> van "dang ket noi"
    time.sleep(0.5)
    dong_ho[0] += 3600
    assert KS.chiem(DEV, "uid-b", "Binh") == (False, "An")
    k2.dong()
    assert cho(lambda: KS._trang_thai(DEV)[0] == 0)
    dong_ho[0] = time.time() + 3600 + 601                                    # moc "luc" cua A da bi day len +3600 ao khi B bi chan luc con xem
    assert KS.chiem(DEV, "uid-b", "Binh") == (True, "Binh")


def test_tmux_khong_tra_loi_thi_khong_cuop_cong(gia, dong_ho, monkeypatch):
    KS.chiem(DEV, "uid-a", "An")
    monkeypatch.setattr(KS, "_trang_thai", lambda dev: None)
    dong_ho[0] += 99999
    assert KS.chiem(DEV, "uid-b", "Binh") == (False, "An")


def test_chu_tu_nha_va_super_admin_thu_hoi_ngat_ket_noi_ngay(gia, dong_ho):
    KS.chiem(DEV, "uid-a", "An")
    gia.mo_phien()
    gia.thiet_bi_in(BI_MAT)
    k = Khach()
    assert KS.nha(DEV, "uid-b")[0] is False                                 # nguoi khac khong nha ho duoc
    assert KS.thu_hoi(DEV) == (True, "")
    assert k.p.wait(timeout=6) is not None                                  # ket noi dang mo cua A bi ngat
    assert not co_phien() and KS.nguoi_giu(DEV) is None
    assert KS.thu_hoi(DEV)[0] is False                                      # roi: khong co ai giu
    assert KS.chiem(DEV, "uid-b", "Binh")[0]
    # chu nha
    gia.mo_phien()
    k2 = Khach()
    assert KS.nha(DEV, "uid-b") == (True, "")
    assert k2.p.wait(timeout=6) is not None and not co_phien()
    k.dong() if False else None
    for f in k.fds + k2.fds:
        os.close(f)


def test_lay_cong_khi_khong_co_ban_ghi_thi_xoa_phien_va_nguoi_dang_xem_cu(gia, dong_ho):
    gia.mo_phien()                                                          # phien co san (vd. ttyd tao luc khoi dong) + 1 nguoi xem khong ro la ai
    gia.thiet_bi_in(BI_MAT)
    assert cho(lambda: BI_MAT in (man_hinh() or ""))
    k = Khach()
    assert KS.chiem(DEV, "uid-b", "Binh")[0]
    assert k.p.wait(timeout=6) is not None and not co_phien()
    for f in k.fds:
        os.close(f)


def test_tai_khoan_bi_khoa_xoa_thi_nha_cong(gia, dong_ho):
    KS.chiem(DEV, "uid-a", "An")
    KS.chiem("ttyUSB1", "uid-c", "Chi")
    gia.mo_phien()
    PV.dong_theo_ten("An")                                                  # moc dung chung khi khoa/xoa/doi mat khau/dat lai MFA
    assert KS.nguoi_giu(DEV) is None and KS.nguoi_giu("ttyUSB1")["ten"] == "Chi"


def test_hook_trong_script_giong_hook_trong_module():
    for tep in ("ttyd-one.sh", "phien-mo.sh"):
        s = open(os.path.join(GOC, "src", "scripts", tep), encoding="utf-8").read()
        dong = next(l for l in s.splitlines() if l.startswith("HOOK="))
        out = subprocess.run(["bash", "-c", dong + '\nprintf %s "$HOOK"'], capture_output=True, text=True).stdout
        assert out == KS.HOOK, tep


# ------------------------------------------------------------------------------------------ cac duong web (Flask that + tmux that)
@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("CONSOLE_PI_LOG", tempfile.mkdtemp(prefix="cs-test-log-"))
    cu = os.getcwd()
    os.chdir(os.path.join(GOC, "src"))
    goc = threading.Thread.start
    threading.Thread.start = lambda self: None
    try:
        return runpy.run_path(os.path.join(GOC, "src", "app.py"), run_name="dev")["app"]
    finally:
        threading.Thread.start = goc
        os.chdir(cu)


@pytest.fixture(autouse=True)
def kho(tmp_path, monkeypatch):
    monkeypatch.setattr(ND, "FILE", str(tmp_path / "data" / "nguoi-dung.json"))
    monkeypatch.setattr(ND, "FILE_KHOA", str(tmp_path / "secrets" / "nguoi-dung.key"))
    ND._CACHE.update(khoa=None, doc=None)
    CD.xoa_het()
    from consolesystem.web import auth
    monkeypatch.setattr(KP, "THU_MUC", str(tmp_path / "data" / "phien"))
    monkeypatch.setattr(PV, "_file", lambda: str(tmp_path / "data" / "phien-dang-mo.json"))
    monkeypatch.setattr(auth, "_linux_quan_tri", lambda ten: ten == "root")
    from consolesystem.features.terminal import phien as PH
    monkeypatch.setattr(PH, "_cong_serial", lambda: [{"ma": "serial-ttyUSB0", "loai": "serial", "cong": "ttyUSB0", "ten": "Cong"}])
    real = os.path.exists
    monkeypatch.setattr(os.path, "exists", lambda p: True if str(p).startswith("/dev/tty") else real(p))   # trang /console/<cong> doi /dev/ttyUSB0 ton tai
    yield
    CD.xoa_het()


def dn(app, ten, serial=True, super_admin=False):
    rid = next((k for k, v in ND.doc()["nhom_vai_tro"].items() if v["ten"] == "Co serial"), None) or \
        ND.tao_nhom_vai_tro("Co serial", quyen={"thiet-bi-mang": "toan"}, tuy_chon={"thiet-bi-mang.serial": True})
    ND.tao_user(ten, "local", MK, mfa_bat_buoc=False, nhom_vai_tro=[rid] if serial else [], super_admin=super_admin)
    c = app.test_client()
    assert c.post("/login", data={"username": ten, "password": MK}, environ_overrides=ENV).status_code == 302
    return c


def pj(c, url, body=None, che=None):
    c.get("/tai-khoan", environ_overrides=ENV)
    with c.session_transaction() as s:
        tok = s["csrf"]
    return c.post(url, json=body or {}, headers={"X-CSRF-Token": tok}, environ_overrides=ENV)


def auth_uri(c, uri):
    return c.get("/_auth", headers={"X-Original-URI": uri}, environ_overrides=ENV).status_code


DUONG_TTYD = ["/term-console/ttyUSB0/", "/term-console/ttyUSB0/ws", "/term-console/ttyUSB0/token",
              "/term-phien/?arg=serial-ttyUSB0", "/term-phien/ws?arg=serial-ttyUSB0"]


def test_nguoi_b_bi_chan_o_moi_duong_web(app, gia, dong_ho):
    a, b = dn(app, "anh.a"), dn(app, "anh.b")
    sb = dn(app, "sa.b", super_admin=True)                                  # ke ca Super Admin KHONG phai nguoi giu cung bi chan (chi duoc thu hoi)
    assert pj(a, "/phien/api/serial-ttyUSB0/mo").get_json()["ok"]
    gia.mo_phien()
    gia.thiet_bi_in(BI_MAT)
    assert cho(lambda: BI_MAT in (man_hinh() or ""))
    for u in DUONG_TTYD:
        assert auth_uri(a, u) == 200, u
        assert auth_uri(b, u) == 403, u
        assert auth_uri(sb, u) == 403, u
    # API phien
    for c in (b, sb):
        r = pj(c, "/phien/api/serial-ttyUSB0/mo")
        assert r.status_code == 423 and "anh.a" in r.get_json()["loi"] and not r.get_json().get("arg")
        assert pj(c, "/phien/api/serial-ttyUSB0/dan", {"noi_dung": "reload\n"}).status_code == 423
        assert pj(c, "/phien/api/serial-ttyUSB0/mk", {"mat_khau": "x"}).status_code == 423
        pj(c, "/phien/api/serial-ttyUSB0/ngat")                             # tra ok nhung KHONG giet duoc (kiem o cuoi)
        assert pj(c, "/phien/api/xoa", {"ma": "serial-ttyUSB0"}).status_code == 200      # chi xoa ban ghi cua minh
        r = c.get("/phien/api/serial-ttyUSB0/log", environ_overrides=ENV)
        assert r.status_code == 423 and BI_MAT not in r.get_data(as_text=True)
        sa_ = c is sb                                                       # nguoi thuong da bi RBAC chan (403) truoc; Super Admin khong giu cong bi khoa cong chan (423)
        assert pj(c, "/api/send-keys", {"session": TMUX, "keys": "x"}).status_code == (423 if sa_ else 403)
        assert pj(c, "/api/send-keys", {"session": "=console-ttyUSB0:", "keys": "x"}).status_code == (423 if sa_ else 403)
        assert pj(c, "/phien/api/serial/ttyUSB0/nha").status_code == 403
    assert pj(b, "/phien/api/serial/ttyUSB0/thu-hoi").status_code == 403    # khong phai Super Admin
    assert gia.thiet_bi_nhan() == ""                                        # khong gi toi duoc thiet bi
    assert co_phien() and BI_MAT in man_hinh() and KS.nguoi_giu(DEV)["ten"] == "anh.a"
    # B thay "dang duoc anh.a dung", khong thay khung terminal
    html = b.get("/console/ttyUSB0", environ_overrides=ENV).get_data(as_text=True)
    assert "anh.a" in html and "<iframe" not in html and "Thu hồi" not in html
    html = sb.get("/console/ttyUSB0", environ_overrides=ENV).get_data(as_text=True)
    assert "anh.a" in html and "<iframe" not in html and "Thu hồi" in html
    ds = {p["ma"]: p for p in b.get("/phien/api/ds", environ_overrides=ENV).get_json()["phien"]}["serial-ttyUSB0"]
    assert ds["giu_boi"] == "anh.a" and not ds["la_chu"] and not ds["thu_hoi_duoc"]
    # A van dung binh thuong (nhieu tab)
    assert pj(a, "/phien/api/serial-ttyUSB0/mo").get_json()["ok"]
    assert BI_MAT in a.get("/phien/api/serial-ttyUSB0/log", environ_overrides=ENV).get_data(as_text=True)
    assert "<iframe" in a.get("/console/ttyUSB0", environ_overrides=ENV).get_data(as_text=True)
    assert "Nhả cổng" in a.get("/console/ttyUSB0", environ_overrides=ENV).get_data(as_text=True)


def test_ban_phim_ao_cua_super_admin_giu_cong_gui_duoc_nguoi_khac_khong(app, gia, dong_ho):
    sa, sb = dn(app, "sa.a", super_admin=True), dn(app, "sa.b", super_admin=True)
    assert auth_uri(sa, "/term-console/ttyUSB0/") == 200
    gia.mo_phien()
    assert pj(sb, "/api/send-keys", {"session": TMUX, "keys": "B"}).status_code == 423
    assert pj(sa, "/api/send-keys", {"session": TMUX, "keys": "A"}).status_code == 200
    nhan = gia.thiet_bi_nhan()
    assert "A" in nhan and "B" not in nhan


def test_baud_nguoi_b_khong_khoi_dong_lai_microcom_cua_a(app, gia, dong_ho):
    a, b = dn(app, "anh.a"), dn(app, "anh.b")
    assert pj(a, "/phien/api/serial-ttyUSB0/mo").get_json()["ok"]
    gia.mo_phien()
    pid = subprocess.run(["tmux", "display-message", "-p", "-t", "=console-ttyUSB0:", "#{pane_pid}"], capture_output=True, text=True).stdout
    ma = pj(b, "/phien/api/luu", {"loai": "serial", "ten": "cong cua B", "cong": DEV, "baud": 115200}).get_json()["ma"]
    r = pj(b, "/phien/api/%s/baud" % ma)
    assert r.status_code == 423 and r.get_json()["ok"] is False
    assert subprocess.run(["tmux", "display-message", "-p", "-t", "=console-ttyUSB0:", "#{pane_pid}"], capture_output=True, text=True).stdout == pid
    assert subprocess.run(["tmux", "show-options", "-v", "-t", "=console-ttyUSB0:", "@baud"], capture_output=True, text=True).stdout.strip() == ""
    # chu cong thi doi baud duoc (cung phien da luu cua A)
    ma_a = pj(a, "/phien/api/luu", {"loai": "serial", "ten": "cong A", "cong": DEV, "baud": 9600}).get_json()["ma"]
    assert pj(a, "/phien/api/%s/baud" % ma_a).get_json()["ok"] is True


def test_super_admin_thu_hoi_ngat_a_ngay_roi_b_vao_khong_thay_man_hinh_cu(app, gia, dong_ho):
    a, b = dn(app, "anh.a"), dn(app, "anh.b")
    sa = dn(app, "sa.root", super_admin=True)
    assert auth_uri(a, "/term-console/ttyUSB0/ws") == 200
    gia.mo_phien()
    gia.thiet_bi_in(BI_MAT)
    assert cho(lambda: BI_MAT in (man_hinh() or ""))
    k = Khach()
    ds = {p["ma"]: p for p in sa.get("/phien/api/ds", environ_overrides=ENV).get_json()["phien"]}["serial-ttyUSB0"]
    assert ds["giu_boi"] == "anh.a" and ds["thu_hoi_duoc"]
    assert pj(sa, "/phien/api/serial/ttyUSB0/thu-hoi").get_json()["ok"]
    assert k.p.wait(timeout=6) is not None                                  # ket noi cua A bi ngat NGAY
    assert not co_phien()
    assert auth_uri(a, "/term-console/ttyUSB0/ws") == 200                   # A (chua ai lay) xin lai thi la nguoi giu moi: khong co dac quyen cu
    assert pj(sa, "/phien/api/serial/ttyUSB0/thu-hoi").status_code == 200
    assert auth_uri(b, "/term-console/ttyUSB0/ws") == 200
    gia.mo_phien()
    assert BI_MAT not in (man_hinh() or "")
    for f in k.fds:
        os.close(f)


def test_chu_bam_nha_cong_thi_nguoi_sau_vao_duoc(app, gia, dong_ho):
    a, b = dn(app, "anh.a"), dn(app, "anh.b")
    assert auth_uri(a, "/term-console/ttyUSB0/ws") == 200
    gia.mo_phien()
    assert auth_uri(b, "/term-console/ttyUSB0/ws") == 403
    r = pj(a, "/phien/api/serial/ttyUSB0/nha")
    assert r.get_json()["ok"] and not co_phien()
    assert auth_uri(b, "/term-console/ttyUSB0/ws") == 200
    assert auth_uri(a, "/term-console/ttyUSB0/ws") == 403                   # gio B giu


def test_het_10_phut_qua_web_b_vao_duoc_a_bi_chan(app, gia, dong_ho):
    a, b = dn(app, "anh.a"), dn(app, "anh.b")
    assert auth_uri(a, "/term-console/ttyUSB0/ws") == 200
    gia.mo_phien()
    Khach().dong()
    assert cho(lambda: KS._trang_thai(DEV)[1] > 0)
    roi = KS._trang_thai(DEV)[1]
    dong_ho[0] = roi + 540
    assert auth_uri(b, "/term-console/ttyUSB0/ws") == 403
    dong_ho[0] = roi + 601
    assert auth_uri(b, "/term-console/ttyUSB0/ws") == 200
    assert auth_uri(a, "/term-console/ttyUSB0/ws") == 403


def test_chan_ke_ca_khi_che_do_chi_ghi_nhan(app, gia, dong_ho, monkeypatch):
    a, b = dn(app, "anh.a"), dn(app, "anh.b")
    assert auth_uri(a, "/term-console/ttyUSB0/ws") == 200
    monkeypatch.setenv("CONSOLE_RBAC_GHI_NHAN", "1")                        # che do ghi nhan chi tha phan quyen, khong tha quyen rieng tu cua cong
    assert auth_uri(b, "/term-console/ttyUSB0/ws") == 403


def test_duong_dan_la_toi_term_console_khong_lach_duoc(app, gia, dong_ho):
    a, b = dn(app, "anh.a"), dn(app, "anh.b")
    assert auth_uri(a, "/term-console/ttyUSB0/ws") == 200
    for u in ("/term-console//ttyUSB0/ws", "/term-console/./ttyUSB0/ws", "/term-console/%74tyUSB0/ws", "/term-console/ttyUSB0%2fws", "/term-console/x/../ttyUSB0/ws"):
        assert auth_uri(b, u) in (403,), u


def test_man_hinh_cuc_bo_la_mot_tai_khoan_binh_thuong(app, gia, dong_ho, monkeypatch):
    """Kiosk khong dang nhap: chu = 'cuc-bo' (khong phai Super Admin). Giu cong nhu moi tai khoan; nguoi khac bi chan; kiosk khong bi nguoi khac chiem."""
    from consolesystem.core import phan_quyen as PQ
    monkeypatch.setattr(PQ, "ngu_canh_cuc_bo", lambda d=None: PQ.NguCanh(False, ND.quyen_mau("vanhanh"), {"thiet-bi-mang.serial": True}))   # nhom cua kiosk co o tick serial
    b = dn(app, "anh.b")
    kiosk = app.test_client()
    hd = {"X-Original-URI": "/term-console/ttyUSB0/ws", "X-ConsolePi-Local": "1"}
    assert kiosk.get("/_auth", headers=hd, environ_overrides={"REMOTE_ADDR": "127.0.0.1"}).status_code == 200
    assert KS.nguoi_giu(DEV)["chu"] == "cuc-bo"
    assert auth_uri(b, "/term-console/ttyUSB0/ws") == 403
    assert KS.nguoi_giu(DEV)["ten"] == "màn hình cục bộ"


def test_sao_luu_console_nguoi_khac_giu_thi_tu_choi(app, gia, dong_ho, monkeypatch):
    from nettools import console_backup as CB
    KS.chiem(DEV, "uid-a", "An")
    gia.mo_phien()
    ok, msg, _ = CB.chup_cau_hinh(DEV, chu="uid-b")
    assert not ok and "An" in msg
    ok, msg, _ = CB.chup_cau_hinh(DEV, chu=None)
    assert not ok
    # chu cong di tiep (qua cac buoc khoa); dung lai o buoc dau nhac vi thiet bi gia khong tra gi
    monkeypatch.setattr(CB, "_capture", lambda dev, tu=None: "Switch>")
    ok, msg, _ = CB.chup_cau_hinh(DEV, chu="uid-a")
    assert not ok and "Switch&gt;" in msg                                      # qua khoa cong, dung o buoc dau nhac
    assert gia.thiet_bi_nhan(0.3) == ""


def test_super_admin_khong_lach_khoa_bang_hai_dau_gach(app, gia, dong_ho):
    a, sb = dn(app, "anh.a"), dn(app, "sa.b", super_admin=True)
    assert auth_uri(a, "/term-console/ttyUSB0/ws") == 200
    for u in ("//term-console/ttyUSB0/ws", "//term-phien/ws?arg=serial-ttyUSB0", "/term-console//ttyUSB0/ws"):
        assert auth_uri(sb, u) == 403, u


def test_nha_cua_nguoi_khac_khong_xoa_khoa_nguoi_vua_lay(gia, dong_ho):
    KS.chiem(DEV, "uid-a", "An")
    assert KS.nha(DEV, "uid-b") == (False, "Bạn không phải người đang giữ cổng này.")
    assert KS.nguoi_giu(DEV)["chu"] == "uid-a"


def test_che_do_ghi_nhan_nguoi_khong_du_quyen_van_khong_lach_khoa(app, gia, dong_ho, monkeypatch):
    a, c = dn(app, "anh.a"), dn(app, "anh.c", serial=False)                 # c khong co quyen serial (RBAC se tu choi)
    assert auth_uri(a, "/term-console/ttyUSB0/ws") == 200
    monkeypatch.setenv("CONSOLE_RBAC_GHI_NHAN", "1")
    assert auth_uri(c, "/term-console/ttyUSB0/ws") == 403


def test_nhieu_arg_khong_lach_khoa_ke_ca_che_do_ghi_nhan(app, gia, dong_ho, monkeypatch):
    a, c = dn(app, "anh.a"), dn(app, "anh.c", serial=False)
    assert auth_uri(a, "/term-phien/ws?arg=serial-ttyUSB0") == 200
    monkeypatch.setenv("CONSOLE_RBAC_GHI_NHAN", "1")
    for q in ("arg=serial-ttyUSB0&arg=x", "arg=x&arg=serial-ttyUSB0", "arg=serial-ttyUSB0&arg=serial-ttyUSB1"):
        assert auth_uri(c, "/term-phien/ws?" + q) == 403, q


def test_arg_ma_hoa_la_khong_lach_khoa(app, gia, dong_ho, monkeypatch):
    a, c = dn(app, "anh.a"), dn(app, "anh.c", serial=False)
    assert auth_uri(a, "/term-phien/ws?arg=serial-ttyUSB0") == 200
    monkeypatch.setenv("CONSOLE_RBAC_GHI_NHAN", "1")
    for q in ("arg=x%26arg%3Dserial-ttyUSB0", "arg=serial-ttyUSB0%26arg%3Dx", "arg=%73erial-ttyUSB0%26x"):
        assert auth_uri(c, "/term-phien/ws?" + q) == 403, q


# ------------------------------------------------------------------------------------------ 3 loi NV8 tim ra
def test_ve_phien_rieng_khong_mo_duoc_cong_serial(monkeypatch, capsys):
    """Ban ghi SSH da mo ve roi bi sua sang serial: phien-chay (chay theo ve, --chu) khong duoc goi microcom."""
    g = runpy.run_path(os.path.join(os.path.dirname(__file__), "..", "src", "scripts", "phien-chay.py"))
    goi = []
    monkeypatch.setattr(subprocess, "call", lambda a, *k, **kw: goi.append(a) or 0)
    p = {"loai": "serial", "cong": DEV, "baud": 9600}
    g["mot_lan"](p, chu="uid-b")
    assert not goi
    g["mot_lan"](p)                                        # duong hop le serial-<cong>: van mo
    assert goi and goi[0][-1] == DEV


def test_ban_giao_xoa_bo_dem_dan(gia, dong_ho):
    assert KS.chiem(DEV, "uid-a", "An")[0]
    gia.mo_phien()
    subprocess.run(["tmux", "new-session", "-d", "-s", "giu-may-chu", "sleep", "60"], check=True)   # may chu tmux con song sau khi giet phien cong
    subprocess.run(["tmux", "set-buffer", "mat-khau-cua-an"], check=True)
    assert KS.nha(DEV, "uid-a")[0]
    assert subprocess.run(["tmux", "list-buffers"], capture_output=True, text=True).stdout == ""


def test_nha_va_thu_hoi_o_trang_console_khong_tai_lai_trang():
    """Tai lai /console/<cong> se nhung lai terminal -> nguoi vua bam giu cong lai ngay."""
    s = open(os.path.join(os.path.dirname(__file__), "..", "src", "consolesystem", "web", "home.py"), encoding="utf-8").read()
    assert "return;}location.assign('/');" in s
