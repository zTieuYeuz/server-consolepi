"""netmiko_tool khong noi toi loopback/dia chi cua chinh may/device_type la/port sai; host LAN van toi ConnectHandler dung tham so."""
import os
import socket
import sys
import types

import pytest

sys.path.insert(0, os.path.join(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")), "src"))


@pytest.fixture
def mk(monkeypatch, tmp_path):
    from nettools import netmiko_tool as N
    monkeypatch.setattr(N, "AUDIT_LOG", str(tmp_path / "audit.log"))
    goi = []

    class Conn:
        def send_command(self, c):
            return "ok"

        def send_config_set(self, c):
            return "ok"

        def save_config(self):
            return ""

        def disconnect(self):
            pass

    def CH(**kw):
        goi.append(kw)
        return Conn()
    fake = types.ModuleType("netmiko")
    fake.ConnectHandler = CH
    exc = types.ModuleType("netmiko.exceptions")
    exc.NetmikoTimeoutException = type("T", (Exception,), {})
    exc.NetmikoAuthenticationException = type("A", (Exception,), {})
    monkeypatch.setitem(sys.modules, "netmiko", fake)
    monkeypatch.setitem(sys.modules, "netmiko.exceptions", exc)
    return N, goi


def _chay(N, host, dt="cisco_ios_telnet", port=8880):
    return [N.test_connection(host, dt, "u", "p", "show version", port),
            N.run_config(host, dt, "u", "p", ["x"], port=port)]


def _ip_may():
    # dia chi that cua may (khong phai loopback) neu co
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return None


@pytest.mark.parametrize("host", ["127.0.0.1", "127.1", "2130706433", "0x7f.1", "localhost", "0.0.0.0", "::1", "::",
                                  "::ffff:127.0.0.1", "169.254.1.1", "fe80::1", "224.0.0.1", "ff02::1", "[::1]x", ""])
def test_tu_choi_dich_noi_bo(mk, host):
    N, goi = mk
    for r in _chay(N, host, "cisco_ios", 22):
        assert r["ok"] is False and r["error"]
    assert goi == []
    assert "REJECTED" in open(N.AUDIT_LOG).read()


def test_tu_choi_ip_cua_may(mk):
    N, goi = mk
    ip = _ip_may()
    if not ip:
        pytest.skip("may khong co dia chi mang ngoai loopback")
    for r in _chay(N, ip, "cisco_ios", 22):
        assert r["ok"] is False
    assert goi == []


def test_dns_nhieu_dia_chi_mot_cai_la_loopback(mk, monkeypatch):
    N, goi = mk
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.1.1.1", 0)), (2, 1, 6, "", ("127.0.0.1", 0))])
    for r in _chay(N, "doc.hai.mat", "cisco_ios", 22):
        assert r["ok"] is False
    assert goi == []


@pytest.mark.parametrize("dt", ["cisco_ios_telnet", "terminal_server", "", "../x", None])
def test_device_type_la(mk, dt):
    N, goi = mk
    for r in _chay(N, "10.1.1.1", dt, 22):
        assert r["ok"] is False
    assert goi == []


@pytest.mark.parametrize("port", [0, 65536, -1, "abc", "", None, "22; x", "1e3"])
def test_port_sai(mk, port):
    N, goi = mk
    for r in _chay(N, "10.1.1.1", "cisco_ios", port):
        assert r["ok"] is False and "Cổng" in r["error"]
    assert goi == []


@pytest.mark.parametrize("host", ["10.1.2.3", "172.16.0.9", "192.168.1.1"])
def test_lan_van_noi_duoc(mk, host):
    N, goi = mk
    r1, r2 = _chay(N, host, "cisco_ios", "2222")
    assert r1["ok"] and r2["ok"]
    assert len(goi) == 2
    for kw in goi:
        assert kw == {"device_type": "cisco_ios", "host": host, "username": "u", "password": "p", "port": 2222, "timeout": 10}


def test_noi_dung_dia_chi_da_kiem(mk, monkeypatch):
    N, goi = mk
    n = []

    def gai(*a, **k):
        n.append(1)
        return [(2, 1, 6, "", ("10.9.9.9", 0))]
    monkeypatch.setattr(socket, "getaddrinfo", gai)
    N.test_connection("sw.lab", "cisco_ios", "u", "p", "show version", 22)
    assert goi[0]["host"] == "10.9.9.9" and n == [1]
