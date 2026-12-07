# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Ky tu ngoai BMP (emoji) trong khung Guacamole: thu vien trinh duyet dem do dai theo UTF-16, guacd dem theo ky tu.
Cau noi phai doi do dai o CA HAI chieu, neu khong ten file do may remote dat chen duoc lenh gia vao trinh duyet."""
import json
import os
import shutil
import subprocess
import sys
import threading

import pytest

GOC = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_v2011_rdp_tep import ARGS, ENV, RDP, RT, _ma  # noqa: E402,F401

THU_VIEN = os.path.join(GOC, "src", "consolesystem", "assets", "vendor", "guacamole-common-1.5.0.min.js")
# ten co y: phan sau emoji bi trinh duyet doc thanh lenh moi neu do dai tinh sai
DOC = ";10.disconnect;3.nop"
TEN_CHEN = "\U0001F600" * len(DOC) + DOC
TEN = "anh\U0001F600.jpg"


def _thu_vien_doc(chuoi):
    """Dua chuoi vao dung bo phan tich cua thu vien trinh duyet; tra danh sach [opcode, tham so]."""
    js = """
const fs = require('fs');
let ws;
global.window = global;
global.WebSocket = function () { ws = this; this.send = () => {}; this.close = () => {}; };
global.WebSocket.OPEN = 1;
eval(fs.readFileSync(process.argv[1], 'utf8') + ';global.Guacamole = Guacamole;');
const t = new Guacamole.WebSocketTunnel('ws://x/');
const ra = [];
t.oninstruction = (op, a) => ra.push([op].concat(a));
t.connect('');
ws.onopen && ws.onopen({});
ws.onmessage({data: JSON.parse(fs.readFileSync(0, 'utf8'))});
process.stdout.write(JSON.stringify(ra));
process.exit(0);
"""
    r = subprocess.run(["node", "--max-old-space-size=200", "-e", js, THU_VIEN], input=json.dumps(chuoi), capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout)


def _chay_cau_noi(monkeypatch, tu_guacd, tu_web):
    """Chay cau noi that voi guacd gia; tra (chuoi cau noi gui cho trinh duyet, chuoi gui cho guacd sau bat tay)."""
    p = RT.tao_thu_muc("u1")
    da_gui_web = threading.Event()
    het = threading.Event()

    class G:
        def __init__(self):
            self.tra = [_ma(*ARGS).encode(), _ma("ready", "$id").encode()] + [x.encode() for x in tu_guacd]
            self.gui = []

        def settimeout(self, t):
            pass

        def sendall(self, b):
            self.gui.append(b.decode())

        def recv(self, n):
            if self.tra:
                return self.tra.pop(0)
            da_gui_web.set()
            het.wait(3)
            return b""

        def close(self):
            pass
    g = G()
    monkeypatch.setattr(RDP.socket, "create_connection", lambda *a, **k: g)
    ra = []

    class CS:
        def settimeout(self, t):
            pass

        def sendall(self, b):
            ra.append(b)

        def shutdown(self, how):
            pass

        def close(self):
            pass
    hang = [x.encode() for x in tu_web]

    def doc_khung(cs):
        da_gui_web.wait(5)
        if hang:
            return 1, 1, hang.pop(0)
        return 1, 8, b""
    ts = {"host": "h", "port": 3389, "user": "u", "mk": "", "domain": "", "security": "any", "w": 800, "h": 600, "dpi": 96, "drive": p,
          "theo_doi": RT.TheoDoi(nguoi="a", may="m", ghi=lambda **k: None)}
    t = threading.Thread(target=RDP._xu_ly_ws(ts), args=(CS(), {}, "k", doc_khung, lambda op, b: b), daemon=True)
    t.start()
    t.join(8)
    het.set()
    return b"".join(x for x in ra if not x.startswith(b"HTTP/")).decode(), "".join(g.gui[2:])


def _ma16(*phan):
    """Nhu thu vien trinh duyet ma hoa: do dai theo UTF-16."""
    return ",".join("%d.%s" % (len(p.encode("utf-16-le")) // 2, p) for p in phan) + ";"


@pytest.mark.skipif(not shutil.which("node"), reason="khong co node")
@pytest.mark.parametrize("ten", [TEN, TEN_CHEN])
def test_ten_emoji_tu_may_remote_toi_trinh_duyet_nguyen_ven(monkeypatch, ten):
    web, _ = _chay_cau_noi(monkeypatch, [_ma("file", "5", "text/plain", ten), _ma("sync", "7")], [])
    lenh = _thu_vien_doc(web)
    assert ["file", "5", "text/plain", ten] in lenh
    assert ["sync", "7"] in lenh                     # lenh dung sau khong bi nuot
    assert not any(x[0] == "disconnect" for x in lenh)


def test_ten_emoji_tu_trinh_duyet_toi_guacd_khong_dut_phien(monkeypatch):
    _, guacd = _chay_cau_noi(monkeypatch, [], [_ma16("get", "0", "\\Download\\" + TEN), _ma16("sync", "9")])
    assert _ma("get", "0", "\\Download\\" + TEN) in guacd
    assert _ma("sync", "9") in guacd


def test_khung_khong_co_emoji_giu_nguyen():
    s = _ma("blob", "1", "QUJD") + _ma("name", "Tiếng Việt")
    assert RDP._sang_web(s) is s
