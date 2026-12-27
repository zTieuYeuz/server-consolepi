"""Exercise public validation and regeneration with a synthetic local package."""
import hashlib
import sys
from pathlib import Path

import pytest
from werkzeug.datastructures import MultiDict

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from consolesystem.features.deploy_os import dos_kichban, dosui_kichban, un_nhung
from consolesystem.features.uem import uem_buoc as agent
from consolesystem.integrations import rustdesk_may_chu as rd


@pytest.fixture
def package(tmp_path, monkeypatch):
    monkeypatch.setattr(rd._DD, "APPS_DIR", str(tmp_path))
    monkeypatch.setattr(rd, "mk_chung", lambda: pytest.fail("unexpected password lookup"))
    msi = tmp_path / rd.TEN_MSI
    msi.write_bytes(b"synthetic")
    (tmp_path / (msi.name + rd.DAU_MSI)).write_text(hashlib.sha256(msi.read_bytes()).hexdigest())
    return msi


def params(name):
    return dict(duong_dan=name, product_id="{00000000-0000-0000-0000-000000000001}")


def test_windows(package):
    form = MultiDict([("app", "other.msi"), ("app", package.name)])
    assert dosui_kichban._nhan_du_lieu_buoc({}, 5, form) == rd.LOI_MSI_RDMK
    saved = {"apps": [{"ten": package.name}]}
    assert (5, rd.LOI_MSI_RDMK) in dos_kichban.loi_bat_buoc(saved)
    with pytest.raises(ValueError, match="Triển khai phần mềm"):
        un_nhung.sinh_file_nhung(saved, "192.0.2.1")


def test_agent(package):
    data = params(package.name)
    assert agent.kiem_tra("msi_cai", data) == (None, rd.LOI_MSI_RDMK)
    result = agent.tao_kich_ban("msi_cai", data)
    assert "ST=LOI" in result and rd.LOI_MSI_RDMK in result and "msiexec" not in result
    assert not agent.kiem_tra("msi_go", data)[1]


def test_other_and_old(package):
    for name in ["other.msi", "https://example.org/" + package.name, "C:\\temp\\" + package.name]:
        assert not agent.kiem_tra("msi_cai", params(name))[1]
    assert not dosui_kichban._nhan_du_lieu_buoc({}, 5, MultiDict({"app": "other.msi"}))
    package.write_bytes(b"old")
    assert not agent.kiem_tra("msi_cai", params(package.name))[1]
    assert dosui_kichban._nhan_du_lieu_buoc({}, 5, MultiDict({"app": package.name})) == rd.LOI_MSI_RDMK


def test_software_deployment(package, monkeypatch):
    from consolesystem.integrations import tk_dongco as dc
    from ui import deployos, uem_agent_goi
    from secrets import token_hex

    dummy = token_hex(12)
    monkeypatch.setattr(rd, "mk_chung", lambda: dummy)
    monkeypatch.setattr(deployos, "doc_thongtin_app", lambda: {package.name: "/qn"})
    monkeypatch.setattr(uem_agent_goi, "tim_theo_file", lambda _: None)
    monkeypatch.setattr(dc, "_tai_ve_may", lambda *_: None)
    monkeypatch.setattr(dc, "_chay_ps", lambda *_: ("", ""))
    checked = []

    def run(_, exe, args, cwd):
        checked.append(exe == "msiexec.exe" and args.count(f'RDMK="{dummy}"') == 1)
        return 0, ""

    monkeypatch.setattr(dc, "_chay_tien_trinh", run)
    ok, message = dc._b_phanmem(object(), "192.0.2.1", {"ref": package.name}, {})
    assert ok and checked == [True] and dummy not in message


def test_upgrade_pxe(package, tmp_path, monkeypatch):
    from flask import Flask
    from consolesystem.features.deploy_os import pxe, pxemenu as menu

    monkeypatch.setattr(menu._DD, "BOOT_DIR", str(tmp_path))
    monkeypatch.setattr(pxe, "dang_bat", lambda: True)
    monkeypatch.setattr(pxe, "kieu_dang_bat", lambda: "mang_co_dhcp")
    monkeypatch.setattr(pxe, "_dia_chi_pi_that", lambda *_: "192.0.2.1")
    scripts = [{"_file": name + ".json", "ten_kichban": name, "os_id": "win"}
               for name in ("legacy", "other")]
    monkeypatch.setattr(menu, "kichban_windows", lambda: scripts)
    monkeypatch.setattr(menu._d, "duong_boot_wim", lambda *_: str(tmp_path / "boot.wim"))
    (tmp_path / "boot.wim").touch()
    cmds = {}
    for name, file in (("legacy", package.name), ("other", "other.msi")):
        folder = tmp_path / "_pxe" / name
        folder.mkdir(parents=True)
        cmds[name] = folder / "deploy.cmd"
        cmds[name].write_text(f'copy /y "Z:\\apps\\{file}" W:\\ConsolePi\\apps\\')
    saved = cmds["other"].read_bytes()
    boot = tmp_path / "menu.ipxe"
    boot.write_text("legacy other")
    import ui
    # Use the actual startup sequence, isolating unrelated services.
    for name in vars(ui):
        if name.startswith("register_") and name not in {"register_all", "register_rustdesk", "register_pxe"}:
            monkeypatch.setattr(ui, name, lambda app: None)
    monkeypatch.setattr(rd._DD, "GOC", str(tmp_path))
    package.write_bytes(b"legacy")
    refresh = pxe.lam_moi_msi_rustdesk
    calls = []

    def after_quarantine():
        assert not package.exists()
        assert list((tmp_path / "cach-ly" / "rustdesk-msi-cu").glob("*.msi.*"))
        calls.append(True)
        refresh()

    monkeypatch.setattr(pxe, "lam_moi_msi_rustdesk", after_quarantine)
    app = Flask(__name__)
    ui.register_all(app)
    assert calls == [True]
    assert "legacy" not in boot.read_text() and "other" in boot.read_text()
    with pytest.raises(ValueError, match="Triển khai phần mềm"):
        un_nhung.sinh_file_nhung({"apps": [package.name.lower()]}, "192.0.2.1")
    package.write_bytes(b"synthetic")
    (tmp_path / (package.name + rd.DAU_MSI)).write_text(hashlib.sha256(package.read_bytes()).hexdigest())
    assert [row[0] for row in menu.muc_menu()] == ["other"]
    assert cmds["other"].read_bytes() == saved
    client = app.test_client()
    for name, status in (("legacy", 404), ("other", 200)):
        assert client.get(f"/deployos/pxeboot/_pxe/{name}/deploy.cmd").status_code == status
    (tmp_path / "_pxe" / "drivers.wim").write_bytes(b"driver")
    root = "/deployos/pxeboot/_pxe"
    assert client.get(f"{root}/drivers.wim/deploy.cmd").status_code == 404
    assert client.get(f"{root}/drivers.wim").status_code == 200
    monkeypatch.setattr(pxe, "dang_bat", lambda: False)
    for path in ("other/deploy.cmd", "drivers.wim", "drivers.wim/deploy.cmd"):
        assert client.get(f"{root}/{path}").status_code == 404
