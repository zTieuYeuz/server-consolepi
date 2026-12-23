"""2.1.4 Zabbix GD1: loi (dieu kien bat, compose, nft, nginx), co so qua API, tai khoan tung nguoi, quyen theo nhom may, cong fail-closed.
Zabbix gia o day (ZabbixGia) cu xu nhu API that o cac phuong thuc Console dung; Docker that: xem BAO-CAO (khong chay duoc trong test)."""
import base64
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

from consolesystem.core import nguoidung as ND  # noqa: E402
from consolesystem.core import zabbix as Z  # noqa: E402
from consolesystem.core import zabbix_quyen as ZQ  # noqa: E402
from test_v2011_rdp_phien import ENV, app, kho  # noqa: E402,F401
from test_v2100_wazuh_chuyen_phien import ENV_S, _dn, _dn_mfa  # noqa: E402

HOST = "192.168.1.5"
MEM_DU = "MemTotal: 8000000 kB\nMemAvailable: 3000000 kB\n"


class LoiGia(Exception):
    pass


class ZabbixGia:
    """Chi cac phuong thuc Console dung. Luu trang thai de test nhin duoc 'Zabbix that' dang co gi."""

    def __init__(self):
        self.admin_pw = "zabbix"
        self.nhom = {"11": "Nhom-A", "12": "Nhom-B", "13": "Nhom-C"}
        self.users = {}
        self.ugs = {}
        self.roles = {}
        self.hosts = {}          # ten ky thuat -> host (co hostid, name, tls_*, status, groups, templates)
        self.items = {}          # hostid -> [lastclock]
        self.autoreg = {"tls_accept": "1"}
        self.hk = {"hk_history_mode": "1", "hk_history_global": "0", "hk_history": "31d", "hk_trends_mode": "1", "hk_trends_global": "0", "hk_trends": "365d"}
        self.auth = {}
        self.phien = {}          # sessionid -> username
        self.chet = False
        self.goi = []
        self._id = 100

    def nid(self):
        self._id += 1
        return str(self._id)

    def __call__(self, body, token=None, han=15):
        if self.chet:
            raise OSError("chet")
        m, p = body["method"], body["params"]
        self.goi.append(m)
        if m in ("apiinfo.version", "user.checkAuthentication"):
            pass
        elif m == "user.login":
            ok = p["username"] == "Admin" and p["password"] == self.admin_pw
            return {"result": "tok-%s" % self.admin_pw} if ok else {"error": {"message": "Incorrect user name or password", "data": ""}}
        elif token != "tok-%s" % self.admin_pw:
            return {"error": {"message": "Session terminated, re-login, please.", "data": ""}}
        try:
            return {"result": getattr(self, "m_" + m.replace(".", "_"))(p)}
        except LoiGia as e:
            return {"error": {"message": str(e), "data": ""}}
        except KeyError as e:
            return {"error": {"message": "Session terminated, re-login, please.", "data": str(e)}}

    def m_apiinfo_version(self, p):
        return "8.0.0"

    def m_user_checkAuthentication(self, p):
        if p["sessionid"] not in self.phien:
            raise KeyError(p["sessionid"])          # Zabbix that: loi 'Session terminated'
        return {"username": self.phien[p["sessionid"]]}

    def m_user_update(self, p):
        if p.get("userid") == "1":
            assert p["current_passwd"] == self.admin_pw
            self.admin_pw = p["passwd"]
            return {"userids": ["1"]}
        u = next(x for x in self.users.values() if x["userid"] == p["userid"])
        u["roleid"] = p["roleid"]
        u["usrgrps"] = p["usrgrps"]
        return {"userids": [p["userid"]]}

    def m_authentication_update(self, p):
        self.auth.update(p)
        return True

    def m_housekeeping_get(self, p):
        return dict(self.hk)

    def m_housekeeping_update(self, p):
        self.hk.update(p)
        return ["x"]

    def m_role_get(self, p):
        if "type" in p.get("filter", {}):
            return [{"roleid": "3"}]
        return [dict(r, roleid=i) for i, r in self.roles.items() if r["name"] in p["filter"]["name"]]

    def m_role_create(self, p):
        i = self.nid()
        p["rules"]["ui"] = p["rules"]["ui"] + [{"name": "apm.traces", "status": "1"}, {"name": "services.services", "status": "1"}]          # nhu 8.0.0 that: muc khong duoc nhac ten van mo
        self.roles[i] = p
        return {"roleids": [i]}

    def m_role_update(self, p):
        self.roles[p["roleid"]]["rules"] = p["rules"]
        return {"roleids": [p["roleid"]]}

    def m_hostgroup_get(self, p):
        f = p.get("filter", {}).get("name")
        return [{"groupid": i, "name": n} for i, n in self.nhom.items() if f is None or n in f]

    def m_hostgroup_create(self, p):
        i = self.nid()
        self.nhom[i] = p["name"]
        return {"groupids": [i]}

    def m_host_get(self, p):
        k = "host" if "host" in p["filter"] else "name"
        return [dict(h) for h in self.hosts.values() if h[k] == p["filter"][k][0]]

    def m_template_get(self, p):
        return [{"templateid": "9"}] if p["filter"]["host"][0] != "Mau-Khong-Co" else []

    def m_host_create(self, p):
        if any(h["name"] == p.get("name", p["host"]) for h in self.hosts.values()):
            raise LoiGia("Host with the same name \"%s\" already exists." % p.get("name"))
        i = self.nid()
        self.hosts[p["host"]] = dict(p, hostid=i, name=p.get("name", p["host"]), status=p.get("status", "0"))
        return {"hostids": [i]}

    def m_host_update(self, p):
        h = next(x for x in self.hosts.values() if x["hostid"] == p["hostid"])
        h.update({k: v for k, v in p.items() if k != "templates_clear"})
        return {"hostids": [p["hostid"]]}

    def m_item_get(self, p):
        return [{"lastclock": str(x)} for i in p["hostids"] for x in self.items.get(i, [])]

    def m_autoregistration_get(self, p):
        return {"tls_accept": self.autoreg["tls_accept"]}

    def m_autoregistration_update(self, p):
        self.autoreg.update(p)
        return True

    def m_usergroup_get(self, p):
        n = p["filter"]["name"][0]
        return [dict(g, usrgrpid=i) for i, g in self.ugs.items() if g["name"] == n]

    def m_usergroup_create(self, p):
        i = self.nid()
        self.ugs[i] = {"name": p["name"], "hostgroup_rights": [dict(x, id=x["id"]) for x in p["hostgroup_rights"]]}
        return {"usrgrpids": [i]}

    def m_usergroup_update(self, p):
        self.ugs[p["usrgrpid"]]["hostgroup_rights"] = p["hostgroup_rights"]
        return {}

    def m_usergroup_delete(self, p):
        for i in p:
            self.ugs.pop(i, None)
        return {}

    def m_user_get(self, p):
        ten = p["filter"]["username"][0]
        return [u for u in self.users.values() if u["username"] == ten]

    def m_user_create(self, p):
        i = self.nid()
        assert p["passwd"] and p["username"].startswith("cs-")
        self.users[i] = {"userid": i, "username": p["username"], "roleid": p["roleid"], "usrgrps": p["usrgrps"], "passwd_len": len(p["passwd"])}
        return {"userids": [i]}

    def m_user_delete(self, p):
        for k in [k for k, u in self.users.items() if u["userid"] in p]:
            del self.users[k]
        return {}


@pytest.fixture
def zb(tmp_path, monkeypatch):
    z = ZabbixGia()
    monkeypatch.setattr(Z.DD, "THU_MUC_DU_LIEU", str(tmp_path / "zb"))
    monkeypatch.setattr(Z.DD, "GOC", str(tmp_path / "goc"))
    monkeypatch.setattr(Z.DD, "BO_CUC_MOI", True)
    os.makedirs(tmp_path / "zb")
    monkeypatch.setattr(ZQ, "_post", z)
    monkeypatch.setattr(Z, "dang_bat", lambda: True)
    monkeypatch.setattr(Z, "san_sang", lambda: True)
    monkeypatch.setattr(ZQ, "dang_bat", lambda: True)
    monkeypatch.setattr(Z, "_ten_may", lambda: "may-console")
    monkeypatch.setattr(ZQ, "cat_ket_noi", lambda ip=None: z.goi.append("cat"))
    monkeypatch.setattr(ZQ, "_chay_nen", lambda f, *a: f(*a))
    ZQ.xoa_nho()
    ZQ.bao_dam_co_so()
    yield z
    ZQ.xoa_nho()


_STT = iter(range(10**6))


def _nhom(ids, muc="toan"):
    return ND.tao_nhom_vai_tro("Zb %d" % next(_STT), quyen={"zabbix": muc}, zabbix=ids)


def _hoi(c, cookie=None):
    """Hoi cong nhu nginx: cookie zbx_session (neu co) di kem trong X-CS-Zb-Cookie (nginx tu trich, khong chuyen Cookie goc)."""
    h = {"Host": HOST}
    if cookie:
        h["X-CS-Zb-Cookie"] = "zbx_session=" + cookie
    r = c.get("/_auth-zabbix", headers=h, environ_overrides=ENV)
    return r.status_code, r.headers.get("X-CS-Zb-User", ""), r.headers.get("X-CS-Zb-Khop", "")


def _cookie(sid):
    return base64.b64encode(json.dumps({"sessionid": sid, "sign": "x"}).encode()).decode()


# ------------------------------------------------------------------------------------------------- 3. dieu kien bat (chan o may chu)
def test_pi_arm64_khong_bat_duoc_va_may_chu_chan(monkeypatch):
    for may in ("aarch64", "armv7l", "arm64"):
        assert "Raspberry Pi" in Z.dieu_kien(may=may)[0]
    monkeypatch.setattr(Z, "dieu_kien", lambda *a, **k: ["Zabbix không cài được trên Raspberry Pi"])
    monkeypatch.setattr(Z.os, "geteuid", lambda: 0)
    ok, tb = Z.bat()
    assert not ok and "Raspberry" in tb          # bat() tu chan, khong dua vao viec an nut


def test_thieu_ram_trong_thieu_o_cong_ban_deu_chan(monkeypatch):
    monkeypatch.setattr(Z.W, "ssl_cua_console", lambda: ["ssl_certificate a;"])
    monkeypatch.setattr(Z, "dang_bat", lambda: False)
    ok = dict(may="x86_64", meminfo=MEM_DU, o_trong=50 * 1024 ** 3, cong_ban=lambda c: False)
    with open("/dev/null"):
        pass
    monkeypatch.setattr(Z.W, "FILE_NGINX_CHINH", __file__)
    nhieu = lambda **k: [x for x in Z.dieu_kien(**dict(ok, **k)) if "nginx" not in x]          # noqa: E731 - bo qua kiem tep nginx cua may chay test
    assert nhieu() == []
    assert any("RAM còn trống" in x for x in nhieu(meminfo="MemTotal: 8000000 kB\nMemAvailable: 400000 kB\n"))
    assert any("4 GB RAM" in x for x in nhieu(meminfo="MemTotal: 2000000 kB\nMemAvailable: 1900000 kB\n"))
    assert any("Ổ đĩa" in x for x in nhieu(o_trong=3 * 1024 ** 3))
    assert any("8448" in x for x in nhieu(cong_ban=lambda c: c == 8448))


def test_canh_bao_som_khi_o_sap_day():
    assert Z.canh_bao_o(free=100 * 1024 ** 3) is None
    assert "còn 5.0 GB" in Z.canh_bao_o(free=5 * 1024 ** 3).replace("chỉ ", "")


# ------------------------------------------------------------------------------------------------- 2. docker: ghim, quyen toi thieu, bi mat
def test_compose_ghim_digest_cat_quyen_gioi_han_ram_khong_mo_cong_khong_bi_mat(tmp_path, monkeypatch):
    monkeypatch.setattr(Z.DD, "GOC", str(tmp_path))
    c = Z.compose()
    assert len(re.findall(r"@sha256:[0-9a-f]{64}", c)) == 4
    assert c.count("cap_drop: [ALL]") == 4 and c.count("no-new-privileges:true") == 4
    assert c.count("mem_limit:") == 4 and c.count("memswap_limit:") == 4
    assert "ports:" not in c and c.count("network_mode: host") == 4 and "privileged" not in c
    assert "ZBX_ENABLEGLOBALSCRIPTS: \"0\"" in c                         # tat chay lenh o cau hinh server (lop 2)
    assert "PASSWORD" not in c.replace("env_file", "") and "zabbix.env" in c
    for mau in ("sha256:e7642ac3", "sha256:27a82a0d", "sha256:ed54de93", "sha256:e345c79a"):
        assert mau in c                                                  # dung digest da chay o lan thu
    assert "cap_add: [CHOWN, SETUID, SETGID, FOWNER, DAC_OVERRIDE]" in c      # chi PostgreSQL them quyen
    assert c.count("cap_add") == 1


def test_bi_mat_ngau_nhien_0600_va_khong_o_dong_lenh(tmp_path, monkeypatch):
    monkeypatch.setattr(Z.DD, "GOC", str(tmp_path))
    monkeypatch.setattr(Z.DD, "BO_CUC_MOI", True)
    monkeypatch.setattr(Z.DD, "THU_MUC_DU_LIEU", str(tmp_path / "data"))
    os.makedirs(tmp_path / "data")
    a, b, c = Z.bi_mat_cong(), Z.mat_khau_pg(), Z.mat_khau_admin()
    assert len({a, b, c}) == 3 and Z.bi_mat_cong() == a
    for t in ("cong", "pg", "admin"):
        assert oct(os.stat(tmp_path / "secrets" / ("zabbix-" + t)).st_mode & 0o777) == "0o600"
    monkeypatch.setattr(Z.os, "chown", lambda *a: None)
    Z._ghi_tep_web()
    assert oct(os.stat(tmp_path / "data" / "zabbix" / "zabbix.env").st_mode & 0o777) == "0o600"
    assert oct(os.stat(tmp_path / "data" / "zabbix" / "web" / "gate-secret.conf").st_mode & 0o777) == "0o600"
    assert b not in Z.compose() and a not in Z.compose()
    assert a in Z.nginx_conf(["ssl_certificate x;"]) and Z.nginx_conf(["ssl_certificate x;"]) is not None


# ------------------------------------------------------------------------------------------------- 7. tuong lua
def test_nft_bang_rieng_chi_mang_noi_bo_va_cu_phap_dung():
    nft = Z.nft_luat("33", resolvers=["127.0.0.53"])
    assert nft.startswith("add table inet console_zabbix\ndelete table inet console_zabbix\n")
    assert "8448, 10051" in nft and "192.168.0.0/16" in nft and "fc00::/7" in nft and "priority -150" in nft
    assert re.findall(r"table inet (\w+)", nft) == ["console_zabbix"] * 3          # khong bang nao khac
    assert "console_wazuh" not in nft and "console_frigate" not in nft and "flush ruleset" not in nft
    with pytest.raises(ValueError):
        Z.nft_luat("khong-phai-so")
    if shutil.which("nft"):
        r = subprocess.run(["nft", "-c", "-f", "-"], input=nft.replace(Z.SLICE, "system.slice"), capture_output=True, text=True)          # slice cua Zabbix chi co khi da bat
        if "Operation not permitted" not in r.stderr:
            assert r.returncode == 0, r.stderr


# ------------------------------------------------------------------------------------------------- 4. nginx cong
def test_nginx_chan_dang_nhap_mat_khau_api_va_xoa_header_gia():
    c = Z.nginx_conf(["ssl_certificate /x.pem;", "ssl_certificate_key /x.key;"], "a" * 64)
    assert "listen 8448 ssl" in c and "auth_request /_cs_zb_auth" in c
    assert 'proxy_set_header X-Remote-User $cs_zb_user' in c and "X-Gate-Secret " + "a" * 64 in c
    assert 'proxy_set_header Authorization ""' in c and "proxy_set_header Cookie $cs_zb_cookie" in c
    assert "(?!GET:|HEAD:)" in c and "api_jsonrpc" in c and "if ($cs_zb_chan) { return 403; }" in c
    # mau chan khop dung cac duong dang nhap
    for chuoi, chan in (("POST:/index.php:", True), ("GET:/index.php:name=a&password=b&enter=Sign+in", True), ("GET:/index.php:enter=Sign+in", True), ("POST:/api_jsonrpc.php:", True),
                        ("GET:/index.php:", False), ("GET:/zabbix.php:action=dashboard.view", False), ("GET:/index.php:request=zabbix.php%3Faction%3Dx", False),
                        ("GET:/index.php:%6eame=a&%70assword=b&%65nter=1", True), ("GET:/index.php:NAME=a&Password=b&ENTER=1", True), ("PUT:/index.php:", True), ("GET:/index.php:a=1&Ent%65r=1", True), ("GET:/index.php:na+me=a", True), ("GET:/index.php:a%2Bb=1", True),
                        ("GET:/index.php:request=x&enter=1", True), ("GET:/index.php:request=x;enter=1", True), ("GET:/index.php:reconnect=1", False), ("GET:/index.php:foo=1", True), ("GET:/index.php/x.php:enter=1", True), ("GET:/index.php%2fx.php:", True),
                        ("GET:/index.php:request=a%26enter%3D1", False)):
        # nginx map: dung o luat KHOP DAU TIEN; 0 = cho qua, 1 = chan
        luat = re.findall(r'"~(\*?)(\^[^"]+)" ([01]);', c)
        kq = next((v == "1" for i, m, v in luat if re.search(m.replace("\\\\", "\\"), chuoi, re.I if i else 0)), False)
        assert kq == chan, chuoi
    with pytest.raises(ValueError):
        Z.nginx_conf(["ssl_certificate x; return 200;"], "a" * 64)
    with pytest.raises(ValueError):
        Z.nginx_conf(["ssl_certificate x;"], "ma-sai")


def test_web_goc_chi_nghe_loopback_va_doi_bi_mat():
    w = Z.web_nginx_goc()
    assert "listen 127.0.0.1:18080;" in w and "return 403" in w and "gate-secret.conf" in w
    assert "REMOTE_USER        $http_x_remote_user" in Z._FASTCGI and "HTTPS              on" in Z._FASTCGI


# ------------------------------------------------------------------------------------------------- 5/8. co so qua API
def test_dua_co_so_ve_dung_doi_mat_khau_admin_giu_so_lieu_vai_tro_xem(zb):
    assert zb.admin_pw != "zabbix" and zb.admin_pw == Z.mat_khau_admin()          # tai khoan Admin mac dinh khong con dung duoc
    assert zb.auth["http_auth_enabled"] == "1" and zb.auth["http_case_sensitive"] == "1"
    assert zb.hk["hk_history_global"] == "1" and zb.hk["hk_history"] == "90d" and zb.hk["hk_trends_global"] == "1"          # ep o muc toan cuc
    vai = next(r for r in zb.roles.values() if r["name"] == ZQ.VAI_XEM)
    r = vai["rules"]
    assert vai["type"] == 1 and r["api.access"] == "0" and r["ui.default_access"] == "0" and r["actions.default_access"] == "0"
    tat = {a["name"] for a in r["actions"] if a["status"] == "0"}
    assert {"execute_scripts", "acknowledge_problems", "edit_dashboards", "manage_api_tokens"} <= tat
    assert {x["name"] for x in r["ui"] if x["status"] == "1"} == set(ZQ.DAY_DU_UI) and r["services.read.mode"] == "0"          # APM, Services phai bi tat ro rang
    assert "may-console" in zb.hosts and any(n == ZQ.NHOM_CONSOLE for n in zb.nhom.values())


def test_co_so_chay_lai_khong_nhan_doi_va_keo_lai_vai_bi_sua(zb):
    n = len(zb.roles)
    ZQ.bao_bao = None
    ZQ.bao_dam_co_so()
    assert len(zb.roles) == n and len(zb.hosts) == 1
    zb.roles[ZQ._NHO["vai_xem"]]["rules"]["api.access"] = "1"          # ai do bat API cho vai chi xem trong Zabbix
    zb.hk.update(hk_history="7d")
    ZQ.bao_dam_co_so()
    assert zb.roles[ZQ._NHO["vai_xem"]]["rules"]["api.access"] == "0" and zb.hk["hk_history"] == "90d"
    zb.hk.update(hk_history="180d")
    ZQ.ep_luu_so_lieu()
    assert zb.hk["hk_history"] == "180d"                             # chi nang len, khong ha cua quan tri


def test_mat_khau_admin_mac_dinh_da_doi_nen_dang_nhap_zabbix_lai_khong_duoc(zb):
    assert ZQ._dang_nhap("zabbix") is None and ZQ._dang_nhap(Z.mat_khau_admin())
    zb.admin_pw = "ai-do-da-doi"
    ZQ.xoa_nho()
    with pytest.raises(ZQ.LoiZabbix):
        ZQ._token()


# ------------------------------------------------------------------------------------------------- 5. moi nguoi mot tai khoan
def test_tai_khoan_theo_nguoi_quyen_theo_ma_nhom_mat_khau_khong_luu(zb):
    ZQ.dong_bo_nguoi("nv.a", {"11", "99"})          # 99 = nhom da xoa: bo
    u = next(x for x in zb.users.values() if x["username"] == "cs-nv.a")
    assert u["roleid"] == ZQ._NHO["vai_xem"] and u["passwd_len"] >= 30
    ug = next(g for g in zb.ugs.values() if g["name"] == "cs-ug-nv.a")
    assert [(x["id"], x["permission"]) for x in ug["hostgroup_rights"]] == [("11", "2")]          # chi doc
    ZQ.dong_bo_nguoi("nv.a", {"11", "12"})
    assert sorted(x["id"] for x in next(g for g in zb.ugs.values() if g["name"] == "cs-ug-nv.a")["hostgroup_rights"]) == ["11", "12"]
    assert len([u for u in zb.users.values() if u["username"] == "cs-nv.a"]) == 1
    ZQ.dong_bo_nguoi("sep", None)
    assert next(x for x in zb.users.values() if x["username"] == "cs-sep")["roleid"] == "3"          # Super Admin = vai tro Super admin cua Zabbix
    assert not any(u["username"] in ("Admin", "admin", "Guest") for u in zb.users.values())          # tien to cs-: khong bao gio trung tai khoan co san
    with pytest.raises(ZQ.LoiZabbix):
        ZQ.dong_bo_nguoi("ten sai/../", {"11"})


def test_nhom_xoa_roi_tao_lai_cung_ten_quyen_khong_tu_quay_ve(zb):
    ZQ.dong_bo_nguoi("nv.a", {"11"})
    del zb.nhom["11"]
    zb.nhom["14"] = "Nhom-A"                                           # tao lai cung ten, ma moi
    ZQ.nhom_may(moi=True)
    ZQ.dong_bo_nguoi("nv.a", {"11"})
    assert next(g for g in zb.ugs.values() if g["name"] == "cs-ug-nv.a")["hostgroup_rights"] == []


# ------------------------------------------------------------------------------------------------- 6. Role Management
def test_nhom_tao_san_khong_tu_co_zabbix_va_tick_nhom_giong_camera(kho):
    kho_ = ND.khoi_tao_mac_dinh()
    d = ND.doc()
    for rid in kho_.values():
        assert "zabbix" not in {k for k, v in d["nhom_vai_tro"][rid]["quyen"].items() if v != "khong"}
    assert ND.CHUC_NANG["zabbix"] == 2 and "zabbix" in ND.KHONG_MAC_DINH
    rid = _nhom(["12", "11", "11"])
    assert ND.doc()["nhom_vai_tro"][rid]["zabbix"] == ["11", "12"]
    for xau in (["a"], ["1;2"], "11", [11], ["1"] * 1000, ["-1"]):
        with pytest.raises(ND.LoiNguoiDung):
            ND.sua_nhom_vai_tro(rid, zabbix=xau)


def test_hop_nhieu_vai_tro_cong_gop_va_chi_tinh_nhom_bat_chuc_nang(app, kho, zb):
    c, uid = _dn_mfa(app, "nv.a", [_nhom(["11"]), _nhom(["12"]), _nhom(["13"], "khong")], HOST)
    assert ND.zabbix_hieu_luc(uid) == {"11", "12"}
    assert _hoi(c)[:2] == (200, "cs-nv.a")
    ug = next(g for g in zb.ugs.values() if g["name"] == "cs-ug-nv.a")
    assert sorted(x["id"] for x in ug["hostgroup_rights"]) == ["11", "12"]


# ------------------------------------------------------------------------------------------------- 4. cong: ai duoc vao, fail-closed
def test_chua_dang_nhap_chua_2_lop_khong_quyen_chua_tick_deu_khong_vao(app, kho, zb):
    assert _hoi(app.test_client())[0] == 401
    c, _ = _dn(app, "nv.a", [_nhom(["11"])], HOST)
    assert _hoi(c)[0] == 403                                            # chua bat 2 lop
    c, _ = _dn_mfa(app, "nv.b", [ND.tao_nhom_vai_tro("Khac", quyen={"wazuh": "xem"})], HOST)
    assert _hoi(c)[0] == 403
    c, _ = _dn_mfa(app, "nv.c", [_nhom([])], HOST)
    assert _hoi(c)[0] == 403 and not [u for u in zb.users.values() if u["username"] == "cs-nv.c"]          # chua tick: khong tao gi
    c, _ = _dn_mfa(app, "nv.d", [_nhom(["99"])], HOST)
    assert _hoi(c)[0] == 403                                            # chi tick nhom da xoa


def test_super_admin_vao_va_zabbix_chet_hoac_khong_dong_bo_duoc_thi_chan(app, kho, zb):
    s, _ = _dn(app, "sep.a", [], HOST, super_admin=True)
    assert _hoi(s)[:2] == (200, "cs-sep.a")
    c, _ = _dn_mfa(app, "nv.a", [_nhom(["11"])], HOST)
    assert _hoi(c)[0] == 200
    zb.chet = True
    ZQ.xoa_dong_bo()
    ZQ.xoa_nho()
    assert _hoi(c)[0] == 503 and _hoi(s)[0] == 503                       # khong cho vao bang quyen cu
    zb.chet = False
    assert _hoi(c)[0] == 200


def test_zabbix_tu_choi_dong_bo_quyen_thi_503_khong_vao_bang_quyen_cu(app, kho, zb, monkeypatch):
    c, _ = _dn_mfa(app, "nv.a", [_nhom(["11"])], HOST)
    assert _hoi(c)[0] == 200
    monkeypatch.setattr(ZQ, "TTL_DONG_BO", 0)
    ND.sua_nhom_vai_tro(next(iter(ND.doc()["nhom_vai_tro"])), zabbix=None)

    def hong(*a, **k):
        raise ZQ.LoiZabbix("usergroup.update: loi")
    monkeypatch.setattr(ZQ, "dong_bo_nguoi", hong)
    assert _hoi(c)[0] == 503


def test_cookie_cua_nguoi_truoc_bi_nhan_ra_va_xoa(app, kho, zb):
    c, _ = _dn_mfa(app, "nv.a", [_nhom(["11"])], HOST)
    s1, s2, s3 = "a" * 32, "b" * 32, "c" * 32
    zb.phien[s1], zb.phien[s2] = "cs-nv.a", "cs-nv.khac"
    assert _hoi(c, _cookie(s1)) == (200, "cs-nv.a", "1")                 # cookie dung nguoi: giu
    assert _hoi(c, _cookie(s2)) == (200, "cs-nv.a", "0")                 # cookie nguoi truoc: nginx bo, Zabbix dang nhap lai dung nguoi
    assert _hoi(c, _cookie(s3)) == (200, "cs-nv.a", "0")                 # cookie khong ai nhan ra
    assert _hoi(c, "khong-phai-base64!!")[2] == "0" and _hoi(c)[2] == "1"          # rac: bo; khong co cookie: khong co gi de bo


# ------------------------------------------------------------------------------------------------- 6. doi quyen: mat ngay
def test_doi_tick_doi_vai_tro_khoa_xoa_deu_mat_quyen_ngay_ca_trang_dang_mo(app, kho, zb):
    rid = _nhom(["11", "12"])
    c, uid = _dn_mfa(app, "nv.a", [rid], HOST)
    assert _hoi(c)[0] == 200
    zb.goi.clear()
    ND.sua_nhom_vai_tro(rid, zabbix=["11"])                              # bo tick nhom 12
    assert "cat" in zb.goi                                              # cat ket noi dang mo
    assert sorted(x["id"] for x in next(g for g in zb.ugs.values() if g["name"] == "cs-ug-nv.a")["hostgroup_rights"]) == ["11"]
    assert _hoi(c)[0] == 200                                            # nhom 11 con
    ND.sua_nhom_vai_tro(rid, zabbix=[])                                  # bo het
    assert _hoi(c)[0] == 403
    ND.sua_nhom_vai_tro(rid, zabbix=["12"])
    assert _hoi(c)[0] == 200
    ND.sua_nhom_vai_tro(rid, quyen={"zabbix": "khong"})                  # rut quyen chuc nang
    assert _hoi(c)[0] == 403
    ND.sua_nhom_vai_tro(rid, quyen={"zabbix": "toan"})
    assert _hoi(c)[0] == 200
    ND.xoa_nguoi(uid) if hasattr(ND, "xoa_nguoi") else None
    if hasattr(ND, "xoa_nguoi"):
        assert not any(u["username"] == "cs-nv.a" for u in zb.users.values())
        assert not any(g["name"] == "cs-ug-nv.a" for g in zb.ugs.values())
        assert _hoi(c)[0] in (401, 403)


def test_dang_xuat_cat_ket_noi_cua_may_do(app, kho, zb, monkeypatch):
    c, _ = _dn_mfa(app, "nv.a", [_nhom(["11"])], HOST)
    got = []
    monkeypatch.setattr(ZQ, "cat_ket_noi", lambda ip=None: got.append(ip))
    c.get("/logout", headers={"Host": HOST}, environ_overrides=ENV)
    assert got and got[0]


# ------------------------------------------------------------------------------------------------- 9. sao luu / khoi phuc / nang cap (Docker gia: ghi lai thu tu lenh)
@pytest.fixture
def dk(tmp_path, monkeypatch):
    """Docker gia. 'pg' = thu muc du lieu PostgreSQL that tren dia (co tep danh dau de biet du lieu nao con)."""
    class D:
        lenh = []
        dump_ok = True
        nap_ok = True
        len_ok = [True, True, True, True]          # ket qua cho_va_dong_bo lan 1, 2...
        dang_chay = True
    d = D()
    d.lenh = []
    monkeypatch.setattr(Z.DD, "THU_MUC_DU_LIEU", str(tmp_path / "data"))
    monkeypatch.setattr(Z.DD, "GOC", str(tmp_path))
    monkeypatch.setattr(Z.DD, "BO_CUC_MOI", True)
    os.makedirs(tmp_path / "data" / "zabbix" / "web")
    pg = tmp_path / "zabbix-du-lieu" / "pg"
    os.makedirs(pg)
    (pg / "DU-LIEU").write_text("hien-tai")
    monkeypatch.setattr(Z.os, "chown", lambda *a: None)
    monkeypatch.setattr(Z.shutil, "which", lambda x: "/usr/bin/" + x)
    monkeypatch.setattr(Z, "_keo_anh", lambda: (True, ""))
    monkeypatch.setattr(Z, "_dat_san_sang", lambda c: None)
    monkeypatch.setattr(Z, "_cho_db", lambda han=120: True)
    monkeypatch.setattr(Z, "_dung_container", lambda: d.lenh.append("DUNG"))
    monkeypatch.setattr(Z, "_dang_chay", lambda k="web": d.dang_chay)

    def dump(ra):
        d.lenh.append("DUMP")
        if d.dump_ok:
            open(ra, "w").write("dump-cu")
        return d.dump_ok, "" if d.dump_ok else "pg_dump loi"
    monkeypatch.setattr(Z, "_dump", dump)

    def nap(tep):
        d.lenh.append("NAP " + open(tep).read())
        (pg / "DU-LIEU").write_text("tu-dump")
        return d.nap_ok, "" if d.nap_ok else "pg_restore loi"
    monkeypatch.setattr(Z, "_nap_dump", nap)

    class R:
        returncode, stdout, stderr = 0, "", ""
    monkeypatch.setattr(Z, "_compose_chay", lambda *a, han=1800: d.lenh.append(" ".join(a)) or R)

    def dongbo(han):
        d.lenh.append("DONGBO")
        ok = d.len_ok.pop(0)
        return ok, "" if ok else "Zabbix khong len"
    monkeypatch.setattr(ZQ, "cho_va_dong_bo", dongbo)
    ghi = Z.ghi_nguyen_tu
    d.compose_cu = "compose-ban-cu\n"
    ghi(str(tmp_path / "data" / "zabbix" / "docker-compose.yml"), d.compose_cu.encode(), 0o600)
    d.pg = pg
    d.tmp = tmp_path
    return d


def test_nang_cap_thanh_cong_sao_luu_truoc_may_chu_truoc_agent_sau(dk):
    ok, tb = Z._len()
    assert ok, tb
    l = dk.lenh
    assert l[0] == "DUMP" and l.index("up -d db server web") < l.index("up -d agent")          # sao luu truoc; may chu/web truoc, agent sau
    assert l.index("DONGBO") < l.index("up -d agent")
    assert open(Z._tep_compose()).read() == Z.compose()
    assert not os.path.exists(os.path.join(Z.dir_du_lieu_lon(), "truoc-nang-cap.dump")) and (dk.pg / "DU-LIEU").read_text() == "hien-tai"


def test_nang_cap_loi_thi_tra_ban_cu_va_du_lieu_cu(dk):
    dk.len_ok = [False, True]          # ban moi khong len; ban cu len lai duoc
    ok, tb = Z._len()
    assert not ok and "trả lại bản cũ" in tb
    assert open(Z._tep_compose()).read() == dk.compose_cu                          # cau hinh (anh) cu duoc tra
    assert any(x.startswith("NAP dump-cu") for x in dk.lenh)                        # du lieu = dump lay TRUOC khi nang cap
    assert (dk.pg / "DU-LIEU").read_text() == "tu-dump" and not (dk.tmp / "zabbix-du-lieu" / "pg.cu").exists()
    assert "up -d agent" not in dk.lenh[:dk.lenh.index("NAP dump-cu")]


def test_khong_sao_luu_duoc_thi_khong_dong_vao_ban_dang_chay(dk):
    dk.dump_ok = False
    ok, tb = Z._len()
    assert not ok and "Không nâng cấp" in tb
    assert dk.lenh == ["DUMP"] and open(Z._tep_compose()).read() == dk.compose_cu and (dk.pg / "DU-LIEU").read_text() == "hien-tai"


def test_nang_cap_va_lui_ban_deu_loi_thi_giu_du_lieu_cu_con_nguyen(dk):
    dk.len_ok = [False]
    dk.nap_ok = False
    ok, tb = Z._len()
    assert not ok and "lùi bản cũng lỗi" in tb and (dk.pg / "DU-LIEU").read_text() == "hien-tai"          # thu muc cu duoc tra lai


def test_khoi_phuc_nap_dump_xoa_dump_va_co_loi_thi_giu_du_lieu_cu(dk, monkeypatch):
    dump = os.path.join(Z.dir_du_lieu(), Z.TEN_DUMP)
    open(dump, "w").write("dump-sao-luu")
    monkeypatch.setattr(Z, "FILE_KHOI_PHUC", str(dk.tmp / "khoi-phuc"))
    open(Z.FILE_KHOI_PHUC, "w").write("1")
    ok, tb = Z._len()
    assert ok and "NAP dump-sao-luu" in dk.lenh and not os.path.exists(dump) and not os.path.exists(Z.FILE_KHOI_PHUC)          # dump xoa: khong the nap de len du lieu song
    # loi: giu du lieu cu
    (dk.pg / "DU-LIEU").write_text("song")
    open(dump, "w").write("dump-hong")
    open(Z.FILE_KHOI_PHUC, "w").write("1")
    dk.nap_ok = False
    dk.dang_chay = False
    ok, tb = Z._len()
    assert not ok and "giữ dữ liệu cũ" in tb and (dk.pg / "DU-LIEU").read_text() == "song" and not os.path.exists(Z.FILE_KHOI_PHUC)


def test_goi_khong_co_dump_thi_khong_xoa_du_lieu_dang_co(dk, monkeypatch):
    monkeypatch.setattr(Z, "FILE_KHOI_PHUC", str(dk.tmp / "khoi-phuc"))
    open(Z.FILE_KHOI_PHUC, "w").write("1")
    ok, tb = Z._len()
    assert ok and not any(x.startswith("NAP") for x in dk.lenh) and (dk.pg / "DU-LIEU").read_text() == "hien-tai"


def test_sao_luu_console_gom_dump_khi_dang_chay_khong_khi_tat(tmp_path, monkeypatch):
    from consolesystem.features.backup import saoluu as SL
    monkeypatch.setattr(SL.DD, "GOC", str(tmp_path))
    for p in ("data/zabbix/web", "secrets"):
        os.makedirs(tmp_path / p)
    (tmp_path / "data/zabbix/zabbix.env").write_text("x")
    (tmp_path / "secrets/zabbix-pg").write_text("x")
    monkeypatch.setattr(SL.ZB, "chup_cho_sao_luu", lambda ra: open(ra, "w").write("dump") and True)
    monkeypatch.setattr(SL.ZB, "san_sang", lambda: True)
    import io
    import tarfile
    ten = []
    for bat in (True, False):
        monkeypatch.setattr(SL.ZB, "dang_bat", lambda b=bat: b)
        f = io.BytesIO()
        SL._ghi_tar(str(tmp_path), "cauhinh", f)
        f.seek(0)
        ten.append(tarfile.open(fileobj=f).getnames())
    assert "data/zabbix/zabbix.dump" in ten[0] and "secrets/zabbix-pg" in ten[0] and "data/zabbix/zabbix.env" in ten[0]
    assert "data/zabbix/zabbix.dump" not in ten[1]


# ------------------------------------------------------------------------------------------------- 1. bat/tat/go + 10. canh
def test_bat_loi_giua_chung_don_sach_va_bat_lai_duoc(dk, monkeypatch):
    don = []
    monkeypatch.setattr(Z, "_buoc_bat", lambda: [("buoc 1", lambda: (True, "")), ("buoc 2", lambda: (False, "hong giua chung"))])
    monkeypatch.setattr(Z, "_don", lambda: don.append(1) or (True, ""))
    monkeypatch.setattr(Z, "_canh", lambda: None)
    assert Z.bat_nen() is False
    td = Z.doc_tien_do()
    assert don and td["xong"] and not td["ok"] and "hong giua chung" in td["tb"] and td["buoc"] == "buoc 2"
    assert not os.path.exists(Z._f("zabbix.bat"))
    monkeypatch.setattr(Z, "_buoc_bat", lambda: [("buoc 1", lambda: (True, ""))])
    assert Z.bat_nen() is True and os.path.exists(Z._f("zabbix.bat"))                    # bat lai duoc, khong ket


def test_tat_giu_du_lieu_go_han_chi_xoa_dung_phan_zabbix(dk, monkeypatch):
    monkeypatch.setattr(Z.os, "geteuid", lambda: 0)
    monkeypatch.setattr(Z, "_don", lambda: (True, ""))
    monkeypatch.setattr(Z.W, "_chay", lambda *a, **k: type("R", (), {"returncode": 0, "stdout": "", "stderr": ""}))
    khac = [dk.tmp / "wazuh-du-lieu" / "x", dk.tmp / "frigate-du-lieu" / "x", dk.tmp / "data" / "wazuh" / "x", dk.tmp / "data" / "uptime-kuma" / "x", dk.tmp / "secrets" / "wazuh"]
    for k in khac:
        os.makedirs(k.parent, exist_ok=True)
        k.write_text("giu")
    (dk.tmp / "secrets").mkdir(exist_ok=True)
    (dk.tmp / "secrets" / "zabbix-pg").write_text("x")
    (dk.tmp / "secrets" / "zabbix-agent-psk").write_text("x")          # PSK agent Console: go han phai xoa
    ok, _ = Z.tat()
    assert ok and (dk.pg / "DU-LIEU").exists()                                           # tat: du lieu con
    ok, tb = Z.go_han()
    assert ok and not (dk.tmp / "zabbix-du-lieu").exists() and not (dk.tmp / "data" / "zabbix").exists() and not (dk.tmp / "secrets" / "zabbix-pg").exists()
    assert not (dk.tmp / "secrets" / "zabbix-agent-psk").exists()
    assert all(k.read_text() == "giu" for k in khac)                                     # khong dung toi dich vu khac


def test_canh_tu_dung_lai_co_gioi_han_so_lan(dk, monkeypatch):
    goi = []
    monkeypatch.setattr(Z, "dang_bat", lambda: True)
    monkeypatch.setattr(Z, "_tam_dung", lambda: False)
    monkeypatch.setattr(Z, "_tat_ca_chay", lambda: False)
    monkeypatch.setattr(Z, "san_sang", lambda: False)
    monkeypatch.setattr(Z, "_len", lambda: goi.append(1) or (False, "hong"))
    monkeypatch.setattr(Z.time, "sleep", lambda s: None)
    Z._CANH.set()
    Z._vong_canh()
    assert len(goi) == Z.LAN_TOI_DA and not Z.doc_tien_do()["ok"]                        # dung sau gioi han, nguoi dung thay thong bao


# ------------------------------------------------------------------------------------------------- nginx that + trang
def test_nginx_that_nap_duoc_cau_hinh_cong_zabbix(tmp_path):
    if not shutil.which("nginx"):
        pytest.skip("khong co nginx")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(tmp_path / "k.pem"), "-out", str(tmp_path / "c.pem"), "-days", "1", "-subj", "/CN=x"], check=True, capture_output=True)
    t = Z.nginx_conf(["ssl_certificate %s/c.pem;" % tmp_path, "ssl_certificate_key %s/k.pem;" % tmp_path], "ab" * 32)
    (tmp_path / "n.conf").write_text("pid %s/p; error_log %s/e;\nevents {}\nhttp {\naccess_log off;\nmap $http_upgrade $connection_upgrade { default upgrade; '' close; }\nmap $http_origin $cs_origin_host { default ''; }\n%s\n}"
                                     % (tmp_path, tmp_path, t))
    r = subprocess.run(["nginx", "-t", "-c", str(tmp_path / "n.conf")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_ban_phat_hanh_mang_theo_script_go_zabbix(tmp_path):
    from consolesystem.core import phathanh as PH
    PH.dung_cay(GOC, str(tmp_path / "r"))
    assert "go-zabbix.sh" in set(os.listdir(tmp_path / "r" / "tools"))


def _trang(c, duong="/he-thong-dich-vu?tab=zabbix"):
    return c.get(duong, headers={"Host": HOST}, environ_overrides=ENV).get_data(as_text=True)


def test_the_zabbix_pi_an_nut_bat_may_du_hien_nut_dang_bat_hien_dung_luong(app, kho, monkeypatch):
    from consolesystem.features.settings import zabbix_trang as ZT
    s, _ = _dn(app, "sep.a", [], HOST, super_admin=True)
    td = {"buoc": "", "pct": 0, "xong": True, "ok": True, "tb": ""}
    co = dict(bat=False, san_sang=False, nginx_ok=False, dieu_kien=[], tien_do=td, phien_ban="8.0.0", pi=False, canh_bao_o=None, db_byte=None)
    for k, v in (("trang_thai", lambda: dict(co, pi=True, dieu_kien=["Zabbix không cài được trên Raspberry Pi (máy arm64): chỉ chạy trên máy x86-64."])),):
        monkeypatch.setattr(ZT.ZB, k, v)
    t = _trang(s)
    assert "Zabbix không chạy trên Raspberry Pi" in t and "/he-thong-dich-vu/zabbix/bat" not in t
    monkeypatch.setattr(ZT.ZB, "trang_thai", lambda: dict(co, dieu_kien=["RAM còn trống chỉ 400 MB, cần ít nhất 1464 MB"]))
    t = _trang(s)
    assert "RAM còn trống chỉ 400 MB" in t and "/he-thong-dich-vu/zabbix/bat" not in t          # thieu RAM: khong co nut Bat
    monkeypatch.setattr(ZT.ZB, "trang_thai", lambda: dict(co))
    assert "/he-thong-dich-vu/zabbix/bat" in _trang(s)
    monkeypatch.setattr(ZT.ZB, "trang_thai", lambda: dict(co, bat=True, san_sang=True, nginx_ok=True, db_byte=3 * 1024 ** 3, canh_bao_o="Ổ đĩa chứa dữ liệu Zabbix chỉ còn 5.0 GB"))
    t = _trang(s)
    assert "3.0 GB" in t and "chỉ còn 5.0 GB" in t and "/he-thong-dich-vu/zabbix/tat" in t and "/he-thong-dich-vu/zabbix/go" in t and "data-hoi=" in t          # go han hoi xac nhan
    monkeypatch.setattr(ZT.ZB, "trang_thai", lambda: dict(co, bat=True, tien_do=dict(td, xong=False, buoc="Tải ảnh", pct=40)))
    assert "<progress" in _trang(s) and "Tải ảnh" in _trang(s)                                   # thanh tien do


def test_chi_super_admin_bat_tat_go(app, kho, zb):
    c, _ = _dn_mfa(app, "nv.a", [_nhom(["11"])], HOST)
    for h in ("bat", "tat", "go"):
        assert c.post("/he-thong-dich-vu/zabbix/" + h, headers={"Host": HOST}, environ_overrides=ENV).status_code in (302, 403)
    assert not os.path.exists(Z._f("zabbix.bat"))


def test_trang_zabbix_theo_nguoi(app, kho, zb, monkeypatch):
    from consolesystem.features.settings import zabbix_trang as ZT
    monkeypatch.setattr(ZT.ZB, "dang_bat", lambda: True)
    c, _ = _dn_mfa(app, "nv.a", [_nhom(["11"])], HOST, https=True)
    r = c.get("/zabbix", headers={"Host": HOST}, environ_overrides=ENV_S)
    t = r.get_data(as_text=True)
    assert 'src="https://192.168.1.5:8448/"' in t and r.headers["Content-Security-Policy"].startswith("frame-src https://192.168.1.5:8448;")
    assert "iframe" not in c.get("/zabbix", headers={"Host": HOST, "Cf-Ray": "1"}, environ_overrides=ENV_S).get_data(as_text=True)
    ch, _ = _dn_mfa(app, "nv.h", [_nhom(["11"])], HOST)          # vao bang http: chuyen sang https cung host
    r = ch.get("/zabbix", headers={"Host": HOST}, environ_overrides=ENV)
    assert r.status_code == 302 and r.headers["Location"] == "https://192.168.1.5/zabbix"
    c2, _ = _dn_mfa(app, "nv.b", [_nhom([])], HOST, https=True)
    assert "Chưa được cấp nhóm máy nào" in c2.get("/zabbix", headers={"Host": HOST}, environ_overrides=ENV_S).get_data(as_text=True)
    zb.chet = True
    ZQ.xoa_nho()
    assert "không cho vào" in c.get("/zabbix", headers={"Host": HOST}, environ_overrides=ENV_S).get_data(as_text=True)          # Zabbix hong: bao ro, khong mo


def test_dump_loi_thi_goi_sao_luu_loi_khong_im_lang(tmp_path, monkeypatch):
    from consolesystem.features.backup import saoluu as SL
    monkeypatch.setattr(SL.DD, "GOC", str(tmp_path))
    os.makedirs(tmp_path / "data")
    monkeypatch.setattr(SL.ZB, "dang_bat", lambda: True)
    monkeypatch.setattr(SL.ZB, "san_sang", lambda: True)
    monkeypatch.setattr(SL.ZB, "_dump", lambda ra: (False, "pg_dump loi"))
    import io
    with pytest.raises(SL.LoiSaoLuu, match="pg_dump loi"):
        SL._ghi_tar(str(tmp_path), "cauhinh", io.BytesIO())
    monkeypatch.setattr(SL.ZB, "san_sang", lambda: False)
    with pytest.raises(SL.LoiSaoLuu, match="khởi động"):
        SL._ghi_tar(str(tmp_path), "cauhinh", io.BytesIO())


def test_tep_tien_do_hong_khong_bao_xong_tot(tmp_path, monkeypatch):
    monkeypatch.setattr(Z.DD, "THU_MUC_DU_LIEU", str(tmp_path))
    assert Z.doc_tien_do()["ok"]
    (tmp_path / "zabbix-tien-do.json").write_text("{hong")
    assert not Z.doc_tien_do()["ok"]


def test_khoi_dong_lai_giua_luc_dang_bat_thi_don_va_cho_bat_lai(dk, monkeypatch):
    monkeypatch.setattr(Z.os, "geteuid", lambda: 0)
    monkeypatch.delenv("CONSOLE_PI_DATA", raising=False)
    monkeypatch.setattr(Z, "dang_bat", lambda: False)
    monkeypatch.setattr(Z, "_go_nginx", lambda: True)
    don = []
    monkeypatch.setattr(Z, "_don", lambda *a, **k: don.append(1))
    Z._ghi_tien_do("Khởi động", 80, False, False, "")
    Z.khoi_dong()
    td = Z.doc_tien_do()
    assert don == [1] and td["xong"] and not td["ok"] and "gián đoạn" in td["tb"]
    Z.khoi_dong()
    assert don == [1]                    # da ket thuc thi khong don lai


def test_dang_tat_ma_co_ban_moi_thi_dung_csdl_ban_cu_truoc_khi_sao_luu(dk):
    dk.dang_chay = False
    ok, _ = Z._len()
    assert ok and dk.lenh.index("up -d db") < dk.lenh.index("DUMP")


def test_khoi_phuc_khi_zabbix_dang_chay_luu_truoc_roi_moi_dung_va_hong_thi_bat_lai(tmp_path, monkeypatch):
    """Thu that: tung dung Zabbix truoc khi chup goi 'truoc khoi phuc' => moi lan khoi phuc deu loi."""
    from consolesystem.features.backup import saoluu as SL
    goc = str(tmp_path / "g")
    monkeypatch.setattr(SL.DD, "GOC", goc)
    os.makedirs(goc + "/data/zabbix")
    os.makedirs(goc + "/secrets")
    os.makedirs(os.path.dirname(os.path.join(goc, SL.DM.DAU_BO_CUC_MOI)), exist_ok=True)
    open(os.path.join(goc, SL.DM.DAU_BO_CUC_MOI), "w").write("1")
    open(goc + "/data/x.json", "w").write("{}")
    chay, goi = [True], []
    for m in (SL.GS, SL.WZ, SL.FG):
        monkeypatch.setattr(m, "truoc_khoi_phuc", lambda *a: False)
        monkeypatch.setattr(m, "sau_khoi_phuc", lambda *a: [])
    monkeypatch.setattr(SL.ZB, "dang_bat", lambda: True)
    monkeypatch.setattr(SL.ZB, "san_sang", lambda: chay[0])
    monkeypatch.setattr(SL.ZB, "_dump", lambda ra: (open(ra, "w").write("dump") > 0, ""))
    monkeypatch.setattr(SL.ZB, "truoc_khoi_phuc", lambda: chay.__setitem__(0, False))
    monkeypatch.setattr(SL.ZB, "sau_khoi_phuc", lambda nap=True: goi.append(nap) or [])
    tep = str(tmp_path / "goi.tar.gz")
    SL.tao_goi(goc, "cauhinh", tep)
    assert os.path.isfile(SL.khoi_phuc(tep, goc)["goi_truoc"]) and chay == [False] and goi == []
    chay[0] = True
    monkeypatch.setattr(SL, "_giai_ra", lambda *a: (_ for _ in ()).throw(OSError("dia day")))
    with pytest.raises(OSError, match="dia day"):
        SL.khoi_phuc(tep, goc)
    assert goi == [False]          # hong giua chung: Zabbix duoc bat lai voi du lieu cu, khong nam im


def test_web_tra_loi_nhung_may_chu_chet_thi_khong_coi_la_len(zb, monkeypatch):
    """Thu that: zabbix_server thoat ngay ma API van tra loi => tung bao nang cap thanh cong va xoa ban sao luu."""
    mo = []
    monkeypatch.setattr(Z, "_dat_san_sang", mo.append)
    monkeypatch.setattr(ZQ.time, "sleep", lambda s: None)
    monkeypatch.setattr(Z, "may_chu_nghe", lambda: False)
    ok, tb = ZQ.cho_va_dong_bo(0.3)
    assert not ok and "10051" in tb and mo == []
    monkeypatch.setattr(Z, "may_chu_nghe", lambda: True)
    monkeypatch.setattr(Z, "phan_tich_db", lambda: zb.goi.append("ANALYZE"))
    zb.hosts.clear()
    zb.goi.clear()
    assert ZQ.cho_va_dong_bo(5)[0] and mo == [True]
    assert zb.goi.count("ANALYZE") == 1 and zb.goi.index("ANALYZE") < zb.goi.index("host.create")          # chua co thong ke thi tao may mat vai phut va tu khoa nhau


def test_csdl_moi_thi_bo_tick_nhom_may_cu_con_du_lieu_thi_giu(dk, monkeypatch):
    """Ma nhom may danh so lai khi cai lai Zabbix: tick cu ma con thi nguoi cu tu thay nhom moi khong lien quan."""
    d = {"nhom_vai_tro": {"r": {"zabbix": ["23"]}}}
    monkeypatch.setattr(ND, "doc", lambda: d)
    monkeypatch.setattr(ND, "_sua", lambda f: f(d))
    assert Z._quen_tick_neu_moi()[0] and d["nhom_vai_tro"]["r"]["zabbix"] == ["23"]          # con du lieu: giu
    shutil.rmtree(dk.pg)
    os.remove(Z._tep_compose())
    dk.dang_chay = False
    assert Z._len()[0] and d["nhom_vai_tro"]["r"]["zabbix"] == []
    d["nhom_vai_tro"]["r"]["zabbix"] = ["23"]

    def hong(f):
        raise ND.LoiNguoiDung("kho hong")
    monkeypatch.setattr(ND, "_sua", hong)
    assert not Z._quen_tick_neu_moi()[0]


def test_mat_dien_giua_luc_lui_ban_thi_tu_tra_ban_goc(dk):
    """pg.cu con sot = ban goc, pg = ban do. Khong bat nguoi dung vao xoa tay, khong len tren ban do."""
    cu = dk.pg.parent / "pg.cu"
    shutil.copytree(dk.pg, cu)
    (cu / "DU-LIEU").write_text("ban-goc")
    (dk.pg / "DU-LIEU").write_text("nap-do")
    dk.dang_chay = False
    assert Z._len()[0] and (dk.pg / "DU-LIEU").read_text() == "ban-goc" and not cu.exists()
    c = Z.compose()
    assert not Z.FILE_KHOI_PHUC.startswith("/run/") and "ZBX_LISTENIP" not in c          # dau khoi phuc song qua mat dien; GD2: 10051 mo ra LAN, nen agent Console phai co PSK
    assert "ZBX_TLSCONNECT: psk" in c and "ZBX_TLSACCEPT: psk" in c and "psk.key:/var/lib/zabbix/enc/psk.key:ro" in c and "ZBX_TLSPSKFILE: psk.key" in c


# ------------------------------------------------------------------------------------------------- GD2: 10051 ra LAN, PSK tung may
def test_agent_console_co_psk_rieng_0600_va_khong_nam_trong_compose(tmp_path, monkeypatch):
    monkeypatch.setattr(Z.DD, "GOC", str(tmp_path))
    monkeypatch.setattr(Z.DD, "BO_CUC_MOI", True)
    monkeypatch.setattr(Z.DD, "THU_MUC_DU_LIEU", str(tmp_path / "data"))
    os.makedirs(tmp_path / "data")
    monkeypatch.setattr(Z.os, "chown", lambda *a: None)
    k = Z.khoa_agent_console()
    assert re.fullmatch(r"[0-9a-f]{64}", k) and Z.khoa_agent_console() == k and k not in (Z.bi_mat_cong(), Z.mat_khau_pg())
    Z._ghi_tep_web()
    f = tmp_path / "data" / "zabbix" / "agent" / "psk.key"
    assert oct(os.stat(f).st_mode & 0o777) == "0o600" and f.read_text().strip() == k
    assert k not in Z.compose()


def test_may_console_dung_psk_va_dua_ve_dung_khi_du_lieu_cu_chua_co(zb):
    h = zb.hosts["may-console"]
    assert (h["tls_connect"], h["tls_accept"], h["tls_psk_identity"], h["tls_psk"]) == ("2", "2", Z.DINH_DANH_PSK_CONSOLE, Z.khoa_agent_console())
    h.update(tls_connect="1", tls_accept="1", tls_psk="", tls_psk_identity="")          # du lieu cu / khoi phuc ban sao luu cu: chua co PSK
    ZQ.bao_dam_may_console()
    assert (h["tls_accept"], h["tls_psk"], h["tls_psk_identity"]) == ("2", Z.khoa_agent_console(), Z.DINH_DANH_PSK_CONSOLE) and len(zb.hosts) == 1


def test_cong_10051_may_mau_va_tu_dang_ky_chi_nhan_psk(zb):
    zb.hosts["Zabbix server"] = {"host": "Zabbix server", "name": "Zabbix server", "hostid": "10084", "tls_connect": "1", "tls_accept": "1", "status": "0"}
    ZQ.bao_dam_may_console()
    m = zb.hosts["Zabbix server"]
    assert m["tls_accept"] == "2" and m["tls_connect"] == "1" and len(m["tls_psk"]) == 64 and zb.autoreg["tls_accept"] == "2" and len(zb.autoreg["tls_psk"]) == 64
    zb.goi.clear()
    ZQ.bao_dam_may_console()
    assert zb.goi.count("autoregistration.update") == 0 and zb.hosts["Zabbix server"]["tls_psk"] == m["tls_psk"]          # lan sau khong xoay lai


def test_xoay_khoa_may_moi_nhom_may_tram_mau_windows_psk_rieng(zb):
    k = ZQ.xoay_khoa_may("ab12cd34ef", "May Ke Toan")
    h = zb.hosts["cs-ab12cd34ef"]
    assert re.fullmatch(r"[0-9a-f]{64}", k) and h["tls_psk"] == k and h["tls_psk_identity"] == "cs-ab12cd34ef" and (h["tls_connect"], h["tls_accept"], h["status"]) == ("2", "2", "0")
    assert h["name"] == "May Ke Toan" and zb.nhom[h["groups"][0]["groupid"]] == ZQ.NHOM_MAY_TRAM and h["templates"] == [{"templateid": "9"}]
    assert ZQ.xoay_khoa_may("zz99", "May Ke Toan") != k and zb.hosts["cs-zz99"]["name"] == "May Ke Toan (zz99)"          # trung ten hien thi
    with pytest.raises(ZQ.LoiZabbix):
        ZQ.xoay_khoa_may("a;b", "x")          # ma may sai dinh dang: khong goi Zabbix


def test_xoay_khoa_may_da_co_giu_nhom_ten_va_bat_lai(zb):
    k1 = ZQ.xoay_khoa_may("m1", "May Mot")
    h = zb.hosts["cs-m1"]
    h["groups"] = [{"groupid": "13"}]          # nguoi quan tri da chuyen sang nhom khach hang
    ZQ.thu_khoa_may("m1")
    assert h["status"] == "1"
    k2 = ZQ.xoay_khoa_may("m1", "Ten Moi Khong Duoc Doi")
    assert k2 != k1 and h["tls_psk"] == k2 and h["status"] == "0" and h["groups"] == [{"groupid": "13"}] and h["name"] == "May Mot" and len(zb.hosts) == 2


def test_hai_may_trung_ten_cai_song_song_khong_dam_nhau(zb):
    import threading
    kq = {}
    ts = [threading.Thread(target=lambda i=i: kq.__setitem__(i, ZQ.xoay_khoa_may("m%d" % i, "May Chung"))) for i in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    ten = [h["name"] for k, h in zb.hosts.items() if k.startswith("cs-m")]
    assert len(kq) == 6 and len(set(ten)) == 6 and len(set(kq.values())) == 6 and list(zb.nhom.values()).count(ZQ.NHOM_MAY_TRAM) == 1


def test_thu_khoa_tat_host_doi_khoa_giu_lich_su_va_khong_loi_khi_khong_thay(zb):
    k = ZQ.xoay_khoa_may("m1", "May Mot")
    zb.items[zb.hosts["cs-m1"]["hostid"]] = [1000, 1500]
    assert ZQ.thu_khoa_may("m1") is True
    h = zb.hosts["cs-m1"]
    assert h["status"] == "1" and h["tls_psk"] != k and len(h["tls_psk"]) == 64 and zb.items[h["hostid"]] == [1000, 1500]
    del zb.hosts["cs-m1"]          # Zabbix da go han / khoi phuc ban cu
    assert ZQ.thu_khoa_may("m1") is False


def test_moc_so_lieu_la_lastclock_lon_nhat_va_0_khi_chua_co(zb):
    assert ZQ.moc_so_lieu("m1") == 0          # chua co host
    ZQ.xoay_khoa_may("m1", "May Mot")
    assert ZQ.moc_so_lieu("m1") == 0
    zb.items[zb.hosts["cs-m1"]["hostid"]] = [0, 1700000100, 1700000050]
    assert ZQ.moc_so_lieu("m1") == 1700000100


def test_thieu_mau_windows_bao_loi_ro(zb, monkeypatch):
    monkeypatch.setattr(ZQ, "MAU_WINDOWS", "Mau-Khong-Co")
    with pytest.raises(ZQ.LoiZabbix, match="chưa có mẫu"):
        ZQ.xoay_khoa_may("m9", "May")
