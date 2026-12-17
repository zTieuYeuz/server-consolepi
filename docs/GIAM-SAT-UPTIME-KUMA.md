# Giám sát (Uptime Kuma gốc) — chặng 1

Chạy kèm Uptime Kuma 2.5.13 nguyên bản, mặc định TẮT. Chỉ Super Admin bật/tắt ở `/settings/giam-sat`.

## Cài
- `sudo tools/cai-uptime-kuma.sh` → `/opt/uptime-kuma` (kiểm SHA256 đã ghim, cần Node >= 20.4). Mã Kuma không nằm trong repo.
- Dịch vụ `console-system-kuma` (tài khoản `console-kuma`, nghe 127.0.0.1:3001, dữ liệu `data/uptime-kuma`).

## Luồng
trình duyệt → nginx `:8444` (HTTPS, chứng chỉ của web_tls) → `auth_request` → Console `/_auth-giamsat` → Kuma.
- Cổng 8444 (không phải 8443: 8443 là cổng mTLS của agent Windows).
- Chỉ ngoại lệ không cần đăng nhập: `/api/push/<token>`.
- Quyền: Super Admin luôn vào; người khác cần quyền "Giám sát" (không có trong mẫu nhóm mặc định). Có MFA bắt buộc và hết hạn 8 giờ như cổng terminal.
- Thu quyền/khóa/xóa người dùng → khởi động lại Kuma để cắt kết nối đang mở.
- Bảng nft `console_kuma`: chỉ root và nginx gọi được 127.0.0.1:3001; tài khoản Kuma không gọi được cổng nội bộ Console. Không nạp được luật thì Kuma không chạy.

## Sửa sau soát bảo mật (kuma-2)
- **Origin (C1)**: nginx của Console (cổng 80, 443, 8880, tên miền; cả cổng agent 8443) trả 403 nếu request có `Origin` mà `host[:cổng]` khác `Host` (không so http/https; `Origin: null` cũng chặn). Ngoại lệ DUY NHẤT: `/healthz` (kiosk `file://` gọi, chỉ trả `{"ok":true}`). Hệ quả: một trang ở cổng khác cùng máy (vd Kuma `:8444`) không dùng được phiên Console để gọi terminal/POST. Nếu đặt proxy phía trước và proxy đổi `Host` (vd Cloudflare Tunnel đặt `httpHostHeader`), trình duyệt sẽ bị 403: giữ nguyên Host.
- **2 lớp (M2)**: người không phải Super Admin muốn vào Giám sát phải đã bật xác thực hai lớp (`/tai-khoan/cai-mfa`), kể cả khi tài khoản đó đang tắt "bắt buộc 2 lớp"; thiếu thì 403 kèm hướng dẫn.
- **Tường lửa**: tài khoản Kuma không gọi được cổng loopback 80, 443, 4822 (guacd), 5000, 8001-8012, 8444, 8880, 8895, 9222 (kiosk) — chỉ TCP. Hệ quả: monitor HTTP của Kuma trỏ vào Console/nginx qua `127.0.0.1` sẽ lỗi; giám sát Console bằng địa chỉ LAN của máy. Cổng loopback khác (dịch vụ cài thêm) cần rà tay bằng `ss -ltn`.
- **Dịch vụ**: Kuma không thấy `cloudflared` (đường hầm có sẵn trong Kuma bị vô hiệu) và không chạy được tệp nằm ở nơi nó ghi được (dữ liệu, `/tmp`). Cookie `Set-Cookie` của Kuma bị nginx bỏ.
- **Chưa xử lý, chấp nhận (L5, L6)**: `npm ci` chạy script cài đặt bằng root lúc đóng gói và tệp nhị phân tải thêm không nằm trong SHA đã ghim — chỉ cài từ nguồn tin cậy, kiểm lại khi đổi phiên bản; cổng 8444 và `/api/push` chưa giới hạn tần suất và chưa chặn nguồn công cộng — không mở 8444 ra Internet.

## Sao lưu
Sao lưu/khôi phục của Console gồm `data/uptime-kuma` (DB chụp bằng sqlite backup). **Gói chứa khóa/token gửi cảnh báo của Kuma — giữ như bí mật.**

## Chưa làm (chặng 2, 3)
Tên phụ `giamsat.<miền>`, chuyển phiên đăng nhập, đóng vào ISO/gói cập nhật (gói nodejs).
