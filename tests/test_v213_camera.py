"""2.1.3 Camera (Frigate): moi nguoi chi thay camera duoc tick. Frigate gia o day CU XU NHU BAN GOC: vai la -> vai mac dinh, vai trong -> tu choi. Dung Flask that + kho nguoi dung that."""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(GOC, "src"))
sys.path.insert(0, os.path.dirname(__file__))

from consolesystem.core import frigate as F  # noqa: E402
from consolesystem.core import nguoidung as ND  # noqa: E402
from test_v2011_rdp_phien import ENV, app, kho  # noqa: E402,F401
from test_v2100_wazuh_chuyen_phien import ENV_S, _dn, _dn_mfa  # noqa: E402

HOST = "192.168.1.5"


class FrigateGia:
    """cong: live.streams dat ten luong KHAC ten camera (thuat si them camera cua Frigate lam vay)."""

    def __init__(self):
        self.cam = {"cong": {"cong_phu"}, "kho": {"kho"}, "sep": {"sep"}}
        self.vai = {F.VAI_KHONG: ["khong-co-camera"]}
        self.mac_dinh = F.VAI_KHONG
        self.dat = []
        self.chet = self.lo_vai = False

    def goi(self, duong, vai="admin", method="GET", du_lieu=None, han=5):
        if self.chet:
            raise OSError("chet")
        if duong == "/api/config":
            return {"cameras": {k: {"friendly_name": "Camera " + k, "live": {"streams": {x: x for x in v}}, "ffmpeg": {"inputs": [{"path": "rtsp://10.0.0.9/" + k}]}, "ffmpeg_cmds": ["x"], "onvif": {"host": "10.0.0.7", "user": "onvif-u", "password": "onvif-p", "port": 80}} for k, v in self.cam.items()},
                    "go2rtc": {"streams": {x: ["rtsp://10.0.0.9/" + x] for v in self.cam.values() for x in v}}, "auth": {"roles": self.vai}, "proxy": {"auth_secret": "bi-mat"},
                    "camera_groups": {"chung": {"cameras": ["cong", "sep"]}, "rieng": {"cameras": ["sep"]}}, "mqtt": {"host": "10.0.0.8"}, "ui": {"x": 1}}
        if duong == "/api/config/set":
            moi = du_lieu["config_data"]["auth"]["roles"]
            assert method == "PUT" and all(moi.values())          # vai RONG: Frigate that tu choi ca tep cau hinh
            self.dat.append(moi)
            self.vai.update(moi)
            return {"success": True}
        assert duong == "/api/profile"
        r = vai if vai in self.vai or vai == "admin" else self.mac_dinh
        ds = list(self.cam) if r in ("admin", "viewer") or self.lo_vai else [c for c in self.vai[r] if c in self.cam]
        return {"role": r, "allowed_cameras": ds}


@pytest.fixture
def fg(tmp_path, monkeypatch):
    g = FrigateGia()
    monkeypatch.setattr(F.DD, "THU_MUC_DU_LIEU", str(tmp_path / "fg"))
    monkeypatch.setattr(F, "dang_bat", lambda: True)
    monkeypatch.setattr(F, "san_sang", lambda: True)
    monkeypatch.setattr(F, "_goi", g.goi)
    g.cat = []
    monkeypatch.setattr(F, "thu_quyen", lambda: g.cat.append(1))
    os.makedirs(tmp_path / "fg")
    F._DA_XAC_NHAN.clear()
    F._CAU_HINH.update(moc=None, luc=0.0, cam=None)
    yield g
    F._DA_XAC_NHAN.clear()
    F._CAU_HINH.update(moc=None, luc=0.0, cam=None)


_STT = iter(range(10**6))


def _nhom(cams, muc="toan"):
    return ND.tao_nhom_vai_tro("Cam %d" % next(_STT), quyen={"camera": muc}, camera=cams)


def _hoi(c, uri="/", method="GET"):
    r = c.get("/_auth-frigate", headers={"Host": HOST, "X-CS-Uri": uri, "X-CS-Method": method}, environ_overrides=ENV)
    return r.status_code, r.headers.get("X-CS-Fg-Role", "")


# ------------------------------------------------------------------------------------------------- ai duoc vao
def test_chua_dang_nhap_chua_2_lop_khong_quyen_chua_tick(app, kho, fg):
    assert _hoi(app.test_client()) == (401, "")
    c, _ = _dn(app, "nv.a", [_nhom(["cong"])], HOST)
    assert _hoi(c) == (403, "")                                             # chua bat 2 lop
    c, _ = _dn_mfa(app, "nv.b", [ND.tao_nhom_vai_tro("Khac", quyen={"wazuh": "xem"})], HOST)
    assert _hoi(c) == (403, "")
    c, _ = _dn_mfa(app, "nv.c", [_nhom([])], HOST)
    assert _hoi(c) == (403, "") and not fg.dat                              # khong bao gio day vai rong sang Frigate
    c, _ = _dn_mfa(app, "nv.d", [_nhom(["da-xoa"])], HOST)
    assert _hoi(c) == (403, "")                                             # chi tick camera da bi xoa


def test_nguoi_xem_dung_vai_rieng_super_admin_dung_admin(app, kho, fg):
    c, _ = _dn_mfa(app, "nv.a", [_nhom(["cong", "da-xoa"])], HOST)
    ma, vai = _hoi(c)
    assert ma == 200 and vai == F.ten_vai({"cong"}) and fg.vai[vai] == ["cong"]
    s, _ = _dn(app, "sep.a", [], HOST, super_admin=True)
    assert _hoi(s, "/api/config/set", "PUT") == (200, "admin")
    for u in ("/api/config/save", "/api/config/save?save_option=restart", "//api/config/save", "/api//config/save", "/api/config/%73ave"):
        assert _hoi(s, u, "POST") == (403, ""), u


def test_hop_nhieu_nhom_va_khong_tinh_nhom_da_tat_chuc_nang(app, kho, fg):
    c, uid = _dn_mfa(app, "nv.a", [_nhom(["cong"]), _nhom(["kho"]), _nhom(["sep"], "khong")], HOST)
    assert ND.camera_hieu_luc(uid) == {"cong", "kho"}
    assert _hoi(c)[1] == F.ten_vai({"cong", "kho"}) and _hoi(c, "/api/sep/latest.webp")[0] == 403


# ------------------------------------------------------------------------------------------------- Frigate khong nhu mong doi -> dong
def test_vai_bi_xoa_trong_frigate_thi_dat_lai_con_frigate_khong_nghe_thi_503(app, kho, fg, monkeypatch):
    c, _ = _dn_mfa(app, "nv.a", [_nhom(["cong"])], HOST)
    vai = _hoi(c)[1]
    moc = [1]
    monkeypatch.setattr(F, "_moc", lambda: moc[0])
    assert _hoi(c)[0] == 200
    del fg.vai[vai]
    moc[0] = 2                                                              # Super Admin sua vai trong giao dien Frigate -> tep cau hinh doi
    assert _hoi(c) == (200, vai) and fg.vai[vai] == ["cong"]
    fg.lo_vai = True                                                        # Frigate tra NHIEU camera hon tap duoc cap
    moc[0] = 3
    assert _hoi(c) == (503, "")
    fg.lo_vai, fg.chet, moc[0] = False, True, 4
    assert _hoi(c) == (503, "")


def test_mac_dinh_phai_la_vai_khong_co_camera(fg):
    assert F._an_toan()
    fg.vai["viewer"] = []
    fg.mac_dinh = "viewer"
    assert not F._an_toan()
    d = F.khoa_cau_hinh()["dat"]
    assert d["proxy"]["default_role"] == F.VAI_KHONG and d["auth"]["roles"][F.VAI_KHONG]
    assert "5000" not in str(d) and d["networking"]["listen"]["internal"] == "127.0.0.1:5070"


# ------------------------------------------------------------------------------------------------- duong duoc phep
@pytest.mark.parametrize("uri", ["/", "/?group=x", "/ws", "/assets/index-ab.js", "/locales/vi/common.json", "/api/config", "/api/profile", "/api/stats", "/api/cong/latest.webp?h=1",
                                 "/live/jsmpeg/cong", "/live/mse/api/ws?src=cong_phu", "/live/mse/api/ws?src=cong", "/api/go2rtc/streams/cong_phu"])
def test_duong_mo_cho_nguoi_xem(fg, uri):
    assert F.duong_duoc_phep(uri, "GET", {"cong"})


@pytest.mark.parametrize("uri", ["/api/kho/latest.webp", "/live/jsmpeg/kho", "/live/mse/api/ws?src=kho", "/api/go2rtc/streams/kho", "/live/mse/api/ws?src=cong&src=kho", "/live/mse/api/ws?src=kho&x=cong",
                                 "/live/webrtc/api/ws?src=cong", "/live/mse/api/ws", "/api/go2rtc/streams", "/api/metrics", "/api/events", "/api/review", "/api/logs/frigate", "/api/config/raw", "/api/config/raw_paths",
                                 "/api/config/set", "/api/restart", "/api/cong/recordings", "/vod/cong/x", "/clips/kho.jpg", "/exports/a.mp4", "/recordings/", "/api/users", "/api/ffprobe?paths=x", "/login",
                                 "/api/%6bho/latest.webp", "/api/cong/../kho/latest.webp", "/assets/../api/events", "//api/events", "/assets//x", "/api/cong/latest.webp/../../events", "/assets/..\\x", "/api/cong\n/latest.webp", "%", ""])
def test_duong_chan_voi_nguoi_xem(fg, uri):
    assert not F.duong_duoc_phep(uri, "GET", {"cong"})


def test_nguoi_xem_chi_get(fg):
    for m in ("POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS", ""):
        assert not F.duong_duoc_phep("/api/config", m, {"cong"})


# ------------------------------------------------------------------------------------------------- cau hinh da loc
def test_cau_hinh_khong_lo_camera_khac(app, kho, fg):
    assert app.test_client().get("/_frigate-cau-hinh", environ_overrides=ENV).status_code == 401
    c, _ = _dn_mfa(app, "nv.a", [_nhom(["cong"])], HOST)
    r = c.get("/_frigate-cau-hinh", headers={"Host": HOST}, environ_overrides=ENV)
    t = r.get_data(as_text=True)
    assert r.status_code == 200 and list(r.json["cameras"]) == ["cong"] and list(r.json["go2rtc"]["streams"]) == ["cong_phu"] and r.json["camera_groups"] == {"chung": {"cameras": ["cong"]}}
    assert "sep" not in t and "kho" not in t and "10.0.0." not in t and "bi-mat" not in t and "onvif-" not in t and r.json["ui"] == {"x": 1}


# ------------------------------------------------------------------------------------------------- thu quyen
def test_chi_cat_khi_co_nguoi_mat_camera(app, kho, fg):
    rid = _nhom(["cong", "kho"])
    _, uid = _dn(app, "nv.a", [rid], HOST)
    fg.cat.clear()
    ND.sua_nhom_vai_tro(rid, camera=["cong", "kho", "sep"])
    ND.sua_nhom_vai_tro(rid, mo_ta="doi mo ta")
    assert not fg.cat and ND.doc()["nhom_vai_tro"][rid]["camera"] == ["cong", "kho", "sep"]          # them camera / khong gui camera: khong ai bi gian doan, khong mat tick
    ND.sua_nhom_vai_tro(rid, camera=["cong"])
    assert len(fg.cat) == 1
    ND.sua_nhom_vai_tro(rid, quyen={"camera": "khong"})
    assert len(fg.cat) == 2


def test_header_sai_ten_thi_khong_bao_san_sang(fg, monkeypatch):
    monkeypatch.setattr(F, "_goi", lambda d, vai="admin", **k: fg.goi(d, "x"))          # Frigate khong nhan duoc vai nao (loi that da gap: ten header khong nam trong danh sach Frigate chuyen)
    assert not F._an_toan()
    t = F.nginx_conf(["ssl_certificate a;"], "ab" * 32)
    m = F.khoa_cau_hinh()["dat"]["proxy"]["header_map"]
    assert m == {"user": "remote-user", "role": "remote-groups"} and "proxy_set_header Remote-User $cs_fg_user;" in t and "proxy_set_header Remote-Groups $cs_fg_vai;" in t


def test_thu_quyen_cat_ket_noi_khong_duoc_thi_khoi_dong_lai(monkeypatch):
    lenh, song, chet = [], ["0 0 192.168.1.5:8447 192.168.1.9:5001"], [True]

    def ss(a, **k):
        lenh.append(a)
        if "-K" in a and chet[0]:
            song[:] = ["0 0 192.168.1.5:8447 192.168.1.9:6002"]          # trinh duyet noi lai ngay bang cong khac
        return subprocess.CompletedProcess(a, 0, "\n".join(song), "")
    monkeypatch.setattr(F, "dang_bat", lambda: True)
    monkeypatch.setattr(F.subprocess, "run", ss)
    monkeypatch.setattr(F.subprocess, "Popen", lambda a, **k: lenh.append(a))
    F.thu_quyen()
    assert ["ss", "-K", "-Htn", "sport = :8447"] in lenh and lenh[-1][0] == "ss"
    lenh.clear()
    F.khi_dang_xuat("x; rm")                                                # dia chi la: bo qua, khong chay lenh
    assert not lenh
    F.khi_dang_xuat("192.168.1.9")
    assert all(x[-1] == "sport = :8447 and dst 192.168.1.9" for x in lenh)
    chet[0] = False                                                         # ss -K im lang khong dong duoc gi (ma 0): phai khoi dong lai Frigate
    F.thu_quyen()
    assert lenh[-1][:2] == ["docker", "restart"]


def test_tai_anh_truoc_khi_dung_ban_dang_chay(fg, monkeypatch):
    viec = []
    kq = [(False, "mat mang")]
    monkeypatch.setattr(F.shutil, "which", lambda x: "/usr/bin/" + x)
    monkeypatch.setattr(F, "_dang_chay", lambda: True)
    monkeypatch.setattr(F, "_keo_anh", lambda: viec.append("keo") or kq[0])
    monkeypatch.setattr(F, "ep_cau_hinh", lambda: viec.append("ep") or (True, ""))
    monkeypatch.setattr(F, "_cho_an_toan", lambda: viec.append("cho") or (True, ""))
    monkeypatch.setattr(F.W, "_chay", lambda a, **k: viec.append(a[1]) or subprocess.CompletedProcess(a, 0, "", ""))
    os.makedirs(F.dir_du_lieu())
    assert F._compose_doi() and not F._len()[0] and viec == ["keo"]                    # khong tai duoc: ban dang chay khong bi dung, van con "doi" de lan sau thu lai
    viec.clear()
    kq[0] = (True, "")
    assert F._compose_doi() and F._len()[0] and viec[:3] == ["keo", "rm", "ep"] and viec[-1] == "cho" and not F._compose_doi()
    viec.clear()
    assert F._len()[0] and viec == ["cho"]


def test_khoi_phuc_dung_vong_canh_roi_bat_lai(fg, tmp_path, monkeypatch):
    viec = []
    monkeypatch.setattr(F, "FILE_TAM_DUNG", str(tmp_path / "td"))
    monkeypatch.setattr(F.os, "geteuid", lambda: 0)
    monkeypatch.setattr(F.shutil, "which", lambda x: "/usr/bin/" + x)
    monkeypatch.setattr(F.W, "_chay", lambda a, **k: viec.append(a[:3]) or subprocess.CompletedProcess(a, 0, "", ""))
    monkeypatch.setattr(F, "khoi_dong", lambda: viec.append("khoi_dong"))
    F.truoc_khoi_phuc()
    assert F._tam_dung() and viec == [["docker", "rm", "-f"]] and "Đang có việc khác" in (monkeypatch.setattr(F, "dieu_kien", lambda: []) or F.bat()[1])
    F.sau_khoi_phuc()
    assert not F._tam_dung() and viec[1:] == [["docker", "rm", "-f"], "khoi_dong"]


def test_dang_xuat_cat_hinh_cua_may_do(app, kho, fg, monkeypatch):
    ip = []
    monkeypatch.setattr(F, "khi_dang_xuat", ip.append)
    c, _ = _dn_mfa(app, "nv.a", [_nhom(["cong"])], HOST)
    c.get("/logout", headers={"Host": HOST}, environ_overrides=ENV)
    c.get("/logout", headers={"Host": HOST}, environ_overrides=ENV)          # da dang xuat: khong cat nua
    assert ip == [ENV["REMOTE_ADDR"]]


def test_ma_camera_khong_hop_le(kho, fg):
    for x in (["a b"], ["../x"], [1], "cong", ["x" * 65], ["a"] * 201):
        with pytest.raises(ND.LoiNguoiDung):
            _nhom(x)


# ------------------------------------------------------------------------------------------------- trang, menu
def test_trang_camera(app, kho, fg, monkeypatch):
    c, _ = _dn_mfa(app, "nv.a", [_nhom(["cong"])], HOST, https=True)
    r = c.get("/camera", headers={"Host": HOST}, environ_overrides=ENV_S)
    t = r.get_data(as_text=True)
    assert 'src="https://192.168.1.5:8447/"' in t and r.headers["Content-Security-Policy"].startswith("frame-src https://192.168.1.5:8447;")
    assert "iframe" not in c.get("/camera", headers={"Host": HOST, "Cf-Ray": "1"}, environ_overrides=ENV_S).get_data(as_text=True)
    assert c.post("/he-thong-dich-vu/camera/tat", headers={"Host": HOST}, environ_overrides=ENV_S).status_code in (302, 400, 403)
    ch, _ = _dn_mfa(app, "nv.h", [_nhom(["cong"])], HOST)          # vao bang http: chuyen sang https cung host (khung https tu trang http la khac site, cookie khong toi)
    r = ch.get("/camera", headers={"Host": HOST + ":80"}, environ_overrides=ENV)
    assert r.status_code == 302 and r.headers["Location"] == "https://192.168.1.5/camera"
    c2, _ = _dn_mfa(app, "nv.b", [_nhom([])], HOST, https=True)
    assert "Chưa được cấp camera nào" in c2.get("/camera", headers={"Host": HOST}, environ_overrides=ENV_S).get_data(as_text=True)


# ------------------------------------------------------------------------------------------------- nginx, nft, compose
def test_nginx_conf_nap_duoc_va_khoa_header(tmp_path):
    ssl = ["ssl_certificate %s/c.pem;" % tmp_path, "ssl_certificate_key %s/k.pem;" % tmp_path]
    t = F.nginx_conf(ssl, "ab" * 32)
    for x in ('proxy_set_header Cookie "";', 'proxy_set_header Authorization "";', "proxy_set_header Remote-Groups $cs_fg_vai;", "auth_request /_cs_fg_auth;"):
        assert t.count(x) == (3 if "auth_request" in x else 2), x
    with pytest.raises(ValueError):
        F.nginx_conf(["ssl_x a; } server {"], "ab" * 32)
    if not shutil.which("nginx"):
        pytest.skip("khong co nginx")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(tmp_path / "k.pem"), "-out", str(tmp_path / "c.pem"), "-days", "1", "-subj", "/CN=x"], check=True, capture_output=True)
    (tmp_path / "n.conf").write_text("pid %s/p; error_log %s/e;\nevents {}\nhttp {\nmap $http_upgrade $connection_upgrade { default upgrade; '' close; }\nmap $http_origin $cs_origin_host { default ''; }\n%s\n}" % (tmp_path, tmp_path, t))
    r = subprocess.run(["nginx", "-t", "-c", str(tmp_path / "n.conf")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_nft_va_compose():
    t = F.nft_luat(33, resolvers=["127.0.0.53"])
    assert 'iifname != "lo"' in t and "tcp dport 8447 accept" in t and "5070" in t and "skuid != { 0, 33 }" in t
    with pytest.raises(ValueError):
        F.nft_luat("x")
    c = F.compose()
    assert "docker.sock" not in c and "privileged: true" not in c and 'restart: "no"' in c and "cap_drop: [ALL]" in c and "@sha256:" in F.ANH
    assert re.search(r"5070/api/version", c)


def test_ban_phat_hanh_mang_theo_script_go(tmp_path):
    """2.1.0-2.1.2: go-wazuh.sh khong bao gio toi may vi phathanh chi chep cai-*.sh."""
    from consolesystem.core import phathanh as PH
    PH.dung_cay(GOC, str(tmp_path / "r"))
    assert {"go-wazuh.sh", "go-frigate.sh", "cai-winrm.sh"} <= set(os.listdir(tmp_path / "r" / "tools"))


@pytest.mark.parametrize("cu", [None, {}, {"cameras": {}}, {"cameras": None}, {"cameras": {"cong": {"enabled": True}}}])
def test_cau_hinh_luon_co_muc_cameras(tmp_path, monkeypatch, cu):
    """Frigate bat buoc co muc 'cameras' (rong cung duoc); thieu thi vao che do an toan va giao dien khoa lai."""
    import io
    import sys
    import types

    class YAML:          # thay ruamel.yaml (chi co trong anh Frigate); JSON du de kiem noi dung
        load = staticmethod(json.load)
        dump = staticmethod(json.dump)
    ry = types.ModuleType("ruamel.yaml")
    ry.YAML = YAML
    monkeypatch.setitem(sys.modules, "ruamel", types.ModuleType("ruamel"))
    monkeypatch.setitem(sys.modules, "ruamel.yaml", ry)
    p = tmp_path / "config.yml"
    if cu is not None:
        p.write_text(json.dumps(cu))
    monkeypatch.setattr(F, "bi_mat", lambda: "a" * 64)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(F.khoa_cau_hinh())))
    exec(F._SCRIPT_CAU_HINH.replace('"/config/config.yml"', repr(str(p))), {})
    assert json.loads(p.read_text())["cameras"] == ((cu or {}).get("cameras") or {})
