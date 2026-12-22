# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""
Console Pi - Tab rieng: Tắt máy / Khởi động lại

Tach rieng khoi Tong quan theo yeu cau thuc te: may nay thuong duoc gan
vao vo RasPad (SunFounder). Nut "Tắt máy" o day CHI tat duoc he dieu hanh
tren module Raspberry Pi - no khong the va se khong bao gio tat duoc
man hinh/mach nguon rieng cua vo RasPad, vi hai ly do da kiem tra that
tren chinh may nay (khong doan):

  1. I2C dang bi TAT trong /boot/firmware/config.txt (dtparam=i2c_arm=on
     dang bi comment) - khong co /dev/i2c-1 nen du RasPad co chip quan ly
     nguon rieng qua I2C thi phan mem tren Pi cung khong doc/ghi duoc.
  2. Khong tim thay bat ky driver kernel, dtoverlay, hay dich vu he thong
     nao mang ten raspad/sunfounder tren may nay (da grep toan bo
     systemd unit files + dmesg + lsmod).

=> Ket luan trung thuc: KHONG phat hien duoc kenh dieu khien nguon nao
   cua rieng vo RasPad tu phia phan mem. Vo RasPad (it nhat la ban dang
   dung) dieu khien nguon toan bo bang cong tac/nut vat ly rieng, tach
   biet voi he dieu hanh cua Pi. Neu sau nay gan them mach quan ly nguon
   that (vi du bat lai i2c_arm va do thay chip that qua i2cdetect), quay
   lai sua ham nay - KHONG duoc bao "da tat duoc RasPad" khi chua do
   duoc phan cung that.
"""
import sys as _sys
_sys.modules["ui.power"] = _sys.modules[__name__]   # B2: ten cu tro toi chinh module nay ngay tu dau (vong import)
from ui.layout import render_page
from ui import health
from ui.home import power_msg_html, _esc


def register_power(app):

    @app.route("/power")
    def power_page():
        h = health.snapshot()
        power_msg = power_msg_html(h)

        la_pi = h["throttle"] is not None
        if not la_pi:                           # may chu / may ao: chi khoi dong lai, KHONG co nut tat (o xa thi khong bat lai duoc)
            nut_nguon = """
        <h2>Khởi động lại máy chủ</h2>
        <form method="POST" action="/power/reboot" style="margin-top:13px;"
              onsubmit="return confirm('Khởi động lại máy chủ Console System ngay bây giờ?\\n\\nMọi phiên đang mở và mọi dịch vụ trên máy này sẽ gián đoạn vài phút.');">
          <button type="submit" class="gray" data-busy="Đang khởi động lại...">🔄 Khởi động lại</button>
        </form>
        <p style="color:#8b93a1;font-size:13px;margin-top:10px;">
          Các dịch vụ đang bật tự chạy lại sau khi máy lên. Không có nút tắt máy ở đây vì tắt rồi thì không bật lại từ xa được.
        </p>"""
        else:
            nut_nguon = """
        <h2>Tắt máy / Khởi động lại (module Raspberry Pi)</h2>
        <div class="row" style="gap:10px;margin-top:13px;flex-wrap:wrap;">
          <form method="POST" action="/power/reboot"
                onsubmit="return confirm('Khởi động lại Console System ngay bây giờ?\\n\\nMọi phiên console đang mở sẽ bị đóng.');">
            <button type="submit" class="gray" data-busy="Đang khởi động lại...">🔄 Khởi động lại</button>
          </form>
          <form method="POST" action="/power/poweroff"
                onsubmit="return confirm('TẮT HẲN Console System?\\n\\nBật lại phải cắm điện trực tiếp - không bật từ xa được.');">
            <button type="submit" class="red" data-busy="Đang tắt máy...">🛑 Tắt máy</button>
          </form>
        </div>
        <p style="color:#8b93a1;font-size:13px;margin-top:10px;">
          Luôn tắt máy bằng nút này trước khi rút điện, tránh hỏng thẻ nhớ.
          Đợi đến khi đèn xanh (ACT) trên board Pi ngừng nhấp nháy rồi mới rút điện.
        </p>"""

        trang_thai = f"""
        <h2>Trạng thái nguồn</h2>
        <table>
          <tr><td style="width:190px;">Nguồn điện (Pi)</td><td>{power_msg}</td></tr>
        </table>
""" if la_pi else ""
        body = f"""{trang_thai}
        {nut_nguon}"""
        return render_page(body, active="/power", title="Nguồn điện",
                           subtitle="Tắt máy / khởi động lại module Raspberry Pi" if la_pi else "Khởi động lại máy chủ")

    @app.route("/power/<what>", methods=["POST"])
    def power_route(what):
        from ui.errlog import ghi_thao_tac
        ghi_thao_tac("Nguồn điện: " + what, "gửi lệnh")
        ok, msg = health.power_action(what)
        if ok and what == "reboot" and health.snapshot()["throttle"] is None:
            msg = "Đang khởi động lại. Máy chủ thường lên lại sau vài phút."
        color = "ok" if ok else "err"
        # Trang tinh, khong tu chuyen huong: may sap tat/khoi dong lai nen
        # moi request tiep theo se that bai va nguoi dung tuong co loi.
        body = f"""
        <div class="msg {color}" style="font-size:15px;">{_esc(msg)}</div>
        <p style="margin-top:15px;"><a class="btn" href="/power">Về trang Nguồn điện</a></p>"""
        return render_page(body, active="/power", title="Nguồn điện",
                           subtitle="Lệnh đã được gửi tới hệ thống"), (200 if ok else 400)
