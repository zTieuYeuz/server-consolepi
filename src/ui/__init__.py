# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Console Pi - cac tab giao dien moi (bo cuc thanh trai + noi dung phai)."""
from .layout import render_page, get_status_chips, register_giaodien  # noqa: F401
from .auth import register_auth                            # noqa: F401
from .home import register_home                            # noqa: F401
from .terminal import register_terminal                    # noqa: F401
from .ssh import register_ssh                              # noqa: F401
from .commands import register_commands                    # noqa: F401
from .settings import register_settings                    # noqa: F401
from .docs import register_docs                            # noqa: F401
from .network import register_network                      # noqa: F401
from .storage import register_storage                      # noqa: F401
from .direct import register_direct                        # noqa: F401
from .remote import register_remote                        # noqa: F401
from consolesystem.features.network.rdp import register_rdp  # noqa: F401,E402
from .logs import register_logs                            # noqa: F401
from .power import register_power                          # noqa: F401
from .entertainment import register_entertainment           # noqa: F401
from .deployos import register_deployos                    # noqa: F401
from .pxe import register_pxe                              # noqa: F401
from .tiendo import register_tiendo                        # noqa: F401
from .lichsu import register_lichsu                        # noqa: F401
from .wol import register_wol                              # noqa: F401
from .tk_trang import register_trienkhai                   # noqa: F401
from .uem_trang_b import register_uem                      # noqa: F401
from .gopy import register_gopy                            # noqa: F401
from .phien import register_phien                          # noqa: F401
from .gioithieu import register_gioithieu                  # noqa: F401
from .tenmay import register_tenmay                        # noqa: F401
from consolesystem.features.rustdesk.rustdesk import register_rustdesk   # noqa: F401,E402
from consolesystem.features.updates.capnhat_ui import register_capnhat   # noqa: F401,E402  (Phan C)
from consolesystem.features.rbac.nguoidung import register_rbac   # noqa: F401,E402  (RBAC buoc 1)
from consolesystem.features.rbac.taikhoan import register_taikhoan   # noqa: F401,E402  (2.0.10)
from consolesystem.features.rbac.quanly import register_quanly   # noqa: F401,E402  (2.0.10)
from consolesystem.features.settings.cai_ca import register_cai_ca   # noqa: F401,E402  (2.0.15 HTTPS)
from consolesystem.features.settings.truy_cap_ngoai import register_truy_cap_ngoai   # noqa: F401,E402  (2.0.15)
from consolesystem.features.settings.giam_sat import register_giam_sat   # noqa: F401,E402  (2.0.16)
from consolesystem.features.settings.wazuh_trang import register_wazuh   # noqa: F401,E402  (2.1.0)
from consolesystem.features.settings.camera_trang import register_camera   # noqa: F401,E402  (2.1.3)
from consolesystem.features.settings.zabbix_trang import register_zabbix   # noqa: F401,E402  (2.1.4)
from consolesystem.features.terminal.serial_may_khach import register_serial_may_khach   # noqa: F401,E402  (2.0.15)


def register_all(app):
    """Gan toan bo tab moi vao app Flask (goi tu app.py)."""
    register_auth(app)
    register_giaodien(app)
    register_home(app)
    register_terminal(app)
    register_ssh(app)
    register_commands(app)
    register_settings(app)
    register_docs(app)
    register_network(app)
    register_storage(app)
    register_direct(app)
    register_remote(app)
    register_rdp(app)
    register_logs(app)
    register_power(app)
    register_entertainment(app)
    register_deployos(app)
    register_pxe(app)
    register_tiendo(app)
    register_lichsu(app)
    register_wol(app)
    register_trienkhai(app)
    register_uem(app)
    register_gopy(app)
    register_phien(app)
    register_rbac(app)
    register_taikhoan(app)
    register_quanly(app)
    register_gioithieu(app)
    register_tenmay(app)
    register_rustdesk(app)
    # RustDesk da cach ly goi cu. Lam moi menu truoc khi phuc vu may PXE.
    from . import pxe
    try:
        pxe.lam_moi_msi_rustdesk()
    except OSError:
        print("[PXE] Không ghi được menu mới. Hãy lưu lại cài đặt menu PXE.")
    register_capnhat(app)
    register_cai_ca(app)
    register_truy_cap_ngoai(app)
    register_giam_sat(app)
    register_wazuh(app)
    register_camera(app)
    register_zabbix(app)
    register_serial_may_khach(app)
    return app
