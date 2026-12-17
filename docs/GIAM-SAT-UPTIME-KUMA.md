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

## Sao lưu
Sao lưu/khôi phục của Console gồm `data/uptime-kuma` (DB chụp bằng sqlite backup). **Gói chứa khóa/token gửi cảnh báo của Kuma — giữ như bí mật.**

## Chưa làm (chặng 2, 3)
Tên phụ `giamsat.<miền>`, chuyển phiên đăng nhập, đóng vào ISO/gói cập nhật (gói nodejs).
