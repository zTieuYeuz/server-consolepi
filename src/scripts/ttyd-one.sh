#!/bin/bash
# Console System - (c) 2026 zTieuYeuz. All rights reserved.
# Console Pi - Chay 1 ttyd cho 1 cong serial
#
# Port = 8001 + so thu tu cua ttyUSB (ttyUSB0 -> 8001, ttyUSB1 -> 8002)
# Chi lang nghe 127.0.0.1 - nguoi dung vao qua nginx cong 80 (da kiem tra
# dang nhap), khong the vao thang tu mang.
#
# Chay microcom BEN TRONG tmux vi:
#   1. Phien console khong mat khi dong trinh duyet
#   2. Ban phim ao go duoc vao console qua `tmux send-keys` (xterm.js khong
#      phai o nhap lieu nen khong go thang vao duoc)
DEV="$1"
[ -z "$DEV" ] && { echo "Dung: $0 ttyUSB0"; exit 1; }

# Hai ho thiet bi dung dai cong rieng de khong dam nhau:
#   ttyUSB0..3 -> 8001..8004  (cap FTDI / Prolific / CH340)
#   ttyACM0..3 -> 8005..8008  (cap Cisco USB Console va thiet bi CDC-ACM khac)
# Cong thuc PHAI khop voi console_port_for() trong ui/home.py va bang map
# trong config/nginx-console-pi.conf.
case "$DEV" in
    ttyACM*) BASE=8005; IDX="${DEV#ttyACM}" ;;
    ttyUSB*) BASE=8001; IDX="${DEV#ttyUSB}" ;;
    *)       echo "Khong ho tro thiet bi: $DEV"; exit 1 ;;
esac
case "$IDX" in ''|*[!0-9]*) IDX=0 ;; esac
PORT=$((BASE + IDX))
SESSION="console-$DEV"
BAUD="${CONSOLE_BAUD:-9600}"

# Thiet bi phai ton tai (co the vua bi rut ra)
[ -e "/dev/$DEV" ] || { echo "Khong thay /dev/$DEV"; exit 1; }

# Cung bang mau voi cac terminal khac. Thiet bi Cisco thuong khong tu gui
# ma mau, nhung nhung thiet bi co gui (NX-OS, IOS-XE, thiet bi nen Linux)
# se hien dung mau va de doc.
THEME='{"background":"#0f1114","foreground":"#d5dae2","cursor":"#4CAF50","selectionBackground":"#2f4a5f","black":"#22262b","red":"#ff6b6b","green":"#7ddc7d","yellow":"#ffd166","blue":"#6cb6ff","magenta":"#d99bff","cyan":"#68d5d5","white":"#c8cdd4","brightBlack":"#5a6472","brightRed":"#ff8f8f","brightGreen":"#a2f0a2","brightYellow":"#ffe08a","brightBlue":"#9ccdff","brightMagenta":"#e6bcff","brightCyan":"#93e6e6","brightWhite":"#f0f3f7"}'

# Khoa cong (core/khoa_serial.py): hook ghi moc luc nguoi cuoi cung ngat ket noi vao @roi_luc (het 10 phut thi nguoi khac duoc lay cong).
# PHAI giong khoa_serial.HOOK (test canh gac).
HOOK="run-shell \"tmux set-option -q -t '=#{session_name}:' @roi_luc \$(date +%s)\""

# Bat chuot cho tmux (giong term-launch.sh): khong bat thi banh xe chuot bi
# dich thanh phim Mui ten -> lan chuot de xem lai man hinh lai hoa ra goi lai
# cac lenh cu. Bat roi thi banh xe cuon dung lich su man hinh.
tmux new-session -A -d -s "$SESSION" \
    /opt/console-pi/scripts/microcom-khoa.py "$BAUD" "$DEV" 2>/dev/null || true
tmux set-hook -t "=$SESSION:" client-detached "$HOOK" 2>/dev/null || true
tmux set-option -g mouse on 2>/dev/null || true
# Mo cung phien tren 2 man hinh khac kich thuoc (man cam ung + laptop): mac
# dinh tmux thu theo man NHO NHAT -> thanh trang thai nam giua khung, phan
# duoi lap du lieu cu (loi that 27/09/2026). "latest" = theo man vua go phim.
tmux set-option -g window-size latest 2>/dev/null || true
# Tat thanh trang thai cua tmux: nguoi dung khong can "[console-t0:microcom*]",
# va khi 2 man hinh khac co xem cung phien no nam lo lung giua khung.
tmux set-option -g status off 2>/dev/null || true

# Moi ket noi ttyd chay doan nay (root): tao phien neu microcom da thoat roi KHOA tmux (tat phim tien to Ctrl+B ... `:` = shell root,
# shell mac dinh cua cua so moi = /bin/false, giong khoa_tmux o phien-mo.sh; khong tat chuot: banh xe cuon lich su van dung duoc), roi moi attach.
MO_PHIEN='tmux new-session -d -s "$1" /opt/console-pi/scripts/microcom-khoa.py "$2" "$3" 2>/dev/null
tmux set-option -t "=$1:" prefix None; tmux set-option -t "=$1:" prefix2 None; tmux set-option -t "=$1:" default-command /bin/false
tmux set-hook -t "=$1:" client-detached "$4" 2>/dev/null
exec tmux attach-session -t "=$1:"'

# disableLeaveAlert=true: bo hop thoai "Leave site?" moi khi roi trang.
exec /usr/local/bin/ttyd \
    -p "$PORT" \
    -i 127.0.0.1 \
    -b "/term-console/$DEV" \
    -W \
    -t titleFixed="$DEV" \
    -t fontSize=15 \
    -t fontFamily="ui-monospace, Menlo, Consolas, monospace" \
    -t disableLeaveAlert=true \
    -t disableResizeOverlay=true \
    -t "theme=$THEME" \
    /bin/bash -c "$MO_PHIEN" _ "$SESSION" "$BAUD" "$DEV" "$HOOK"
