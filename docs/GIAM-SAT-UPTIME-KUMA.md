# Uptime Kuma — nằm TRONG Console

Uptime Kuma 2.5.13 chạy kèm, mặc định TẮT. Chỉ Super Admin bật/tắt ở trang **Hệ thống dịch vụ → Tổng quan dịch vụ** (`/he-thong-dich-vu`; đường cũ `/settings/giam-sat` tự chuyển sang đây). Tab **Uptime Kuma** (`/giam-sat`) nằm trong nhóm Hệ thống dịch vụ, chỉ hiện khi Uptime Kuma đang bật. Chỉ có MỘT trang web công khai (cổng 80/443 của Console): bấm "Uptime Kuma" trong menu thì Kuma hiện trong khung ngay bên trong Console, dưới `/giam-sat/app/`. Không có cổng, tên miền hay thẻ riêng.

## Cài
- `sudo tools/cai-uptime-kuma.sh` → `/opt/uptime-kuma`. Tải mã nguồn Kuma 2.5.13, kiểm SHA256 đã ghim, áp bản vá `tools/kuma-ban-va/duong-dan-con.patch` (đường dẫn con `/giam-sat/app/`), `npm ci` + `npm run build` giao diện. Bản vá không áp được hoặc SHA sai → script DỪNG, không cài nửa vời (mã thoát 3/4/5). Mã Kuma không nằm trong repo; chỉ có tệp vá.
- Đóng ISO ngoại tuyến: đặt `KUMA_SRC_TGZ=<tệp mã nguồn 2.5.13>` và `KUMA_NPM_CACHE=<thư mục cache npm nạp sẵn>` — không cần mạng, mã nguồn vẫn bị kiểm SHA256. Cần Node >= 20.4, npm, patch.
- Dịch vụ `console-system-kuma` (tài khoản `console-kuma`, nghe 127.0.0.1:3001, dữ liệu `data/uptime-kuma`). Unit chỉ chạy khi có `scripts/kuma-dich-vu.py` và bản Kuma đã vá (`server/cs-base.js`): lùi Console về 2.0.13 thì dịch vụ tự bỏ qua, `nginx -t` không hỏng vì đoạn cấu hình nằm ở thư mục riêng `/etc/nginx/console-pi-giamsat/` mà tệp chính cũ không include (xóa tệp này khi lùi: `rm -f /etc/nginx/console-pi-giamsat/giamsat.conf`).
- Máy từng bật bản chặng 1 (cổng riêng): `install.sh`, `uninstall.sh` và lúc Console khởi động đều xóa conf cũ `conf.d/console-pi-giamsat.conf`.

## Luồng
trình duyệt → nginx (cùng khối với Console) `/giam-sat/app/` → `auth_request` (fail-closed) → Console `/_auth-giamsat` → Kuma. nginx cắt tiền tố; Kuma đã vá để tự sinh URL có tiền tố (router, socket.io, tài nguyên, manifest, service worker, ảnh tải lên, status page, huy hiệu, RSS, URL push hiển thị, liên kết trong thông báo — Primary Base URL luôn được thêm `/giam-sat/app`).
- Ngoại lệ không cần đăng nhập duy nhất: `/giam-sat/app/api/push/<token>` (chỉ GET/POST).
- Quyền: Super Admin luôn vào; người khác cần quyền "Uptime Kuma" (không có trong mẫu nhóm mặc định) VÀ đã bật xác thực hai lớp (M2). Hết hạn sau 8 giờ không hoạt động như cổng terminal: trang Kuma đang mở vẫn chạy cho tới khi tải lại; tải lại/ mở mới thì bị đưa về đăng nhập (khung tự chuyển cả trang về `/login`).
- Thu quyền/khóa/xóa người dùng → khởi động lại Kuma để cắt kết nối đang mở.
- Tắt Uptime Kuma hoặc Kuma chưa sẵn sàng/chết: trang `/giam-sat` hiện thông báo, không tải lặp; phần khác của Console không ảnh hưởng.

## Bảo mật (Kuma CÙNG NGUỒN với Console)
- CSP do nginx đặt cho mọi phản hồi của Kuma (bỏ CSP/X-Frame-Options/CORS/Set-Cookie của Kuma): `script-src 'self'` (không inline, không eval), `object-src 'none'`, `base-uri 'self'`, `form-action 'none'`, `frame-ancestors 'self'`, `connect-src 'self'`. Bản vá bỏ chèn analytics và script nội tuyến của status page. Tệp tải lên (`/upload/`) kèm `sandbox`, `nosniff`, `Content-Disposition: attachment`.
- nginx bỏ header `Cookie`/`Authorization` gửi sang Kuma. Hệ quả: khóa API và `/metrics` không dùng được; Kuma chạy chế độ không đăng nhập riêng (đừng bấm "Enable Auth" trong Kuma: sẽ tự khóa tới khi khởi động lại dịch vụ).
- Hệ quả của CSP: ô "lấy chat ID" của Telegram/Bale/360messenger (gọi thẳng từ trình duyệt) và logo từ URL ngoài không dùng được.
- **Origin (C1)**: nginx của Console trả 403 nếu `Origin` có `host[:cổng]` khác `Host` (không so http/https; `Origin: null` cũng chặn). Ngoại lệ: `/healthz`. Proxy phía trước phải giữ nguyên Host.
- **Tường lửa**: tài khoản Kuma không gọi được cổng loopback 80, 443, 4822, 5000, 8001-8012, 8880, 8895, 9222 (TCP). Monitor HTTP trỏ vào Console qua `127.0.0.1` sẽ lỗi; dùng địa chỉ LAN. Kuma không thấy `cloudflared`, không chạy được tệp ở nơi nó ghi được.
- **Chấp nhận (L5, L6)**: `npm ci` chạy script cài đặt bằng root lúc đóng gói và tệp nhị phân tải thêm không nằm trong SHA đã ghim — chỉ cài từ nguồn tin cậy; `/api/push` chưa giới hạn tần suất.

## Sao lưu
Sao lưu/khôi phục của Console gồm `data/uptime-kuma` (DB chụp bằng sqlite backup). **Gói chứa khóa/token gửi cảnh báo của Kuma — giữ như bí mật.**
