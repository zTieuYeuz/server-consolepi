#!/bin/bash
# Console System - (c) 2026 zTieuYeuz. All rights reserved.
# Console Pi - Khoi dong 1 terminal web (ttyd gan vao phien tmux)
#
# BAO MAT: chi lang nghe tren 127.0.0.1, KHONG mo ra mang. Nguoi dung vao
# qua nginx o cong 80, va nginx da kiem tra phien dang nhap dashboard truoc
# (auth_request). Vi vay o day khong can mat khau rieng nua.
#
# Dung tmux vi 2 ly do:
#   1. Phien khong mat khi dong trinh duyet giua chung
#   2. Ban phim ao tren man hinh cam ung go duoc vao day qua `tmux send-keys`
#
# Tham so: local [--unix]   (2.0.8: terminal "ssh" kieu cu da go; SSH dung term-phien rieng tung nguoi)
#   --unix (2.2.2, don vi moi): nghe UNIX socket /run/console-system-term/local.sock, KHONG con cong TCP (xem ttyd-unix.sh).
#   Khong co --unix: kieu 2.2.1 (127.0.0.1:8010) - chi con dung khi don vi cu duoc tra lai cung nginx cu (nang cap that bai/ha cap); nginx va don vi PHAI cung kieu.
set -e

KIND="${1:-local}"
case "$KIND" in
    local) PORT=8010; SESSION=consolepi-local; BASE=/term-local ;;
    *)     echo "Dung: $0 [local]"; exit 1 ;;
esac

# Bang mau: tuong phan cao, phan biet ro trang thai khi doc output thiet bi mang
THEME='{"background":"#0f1114","foreground":"#d5dae2","cursor":"#4CAF50","selectionBackground":"#2f4a5f","black":"#22262b","red":"#ff6b6b","green":"#7ddc7d","yellow":"#ffd166","blue":"#6cb6ff","magenta":"#d99bff","cyan":"#68d5d5","white":"#c8cdd4","brightBlack":"#5a6472","brightRed":"#ff8f8f","brightGreen":"#a2f0a2","brightYellow":"#ffe08a","brightBlue":"#9ccdff","brightMagenta":"#e6bcff","brightCyan":"#93e6e6","brightWhite":"#f0f3f7"}'

# Tao san phien roi BAT CHUOT cho tmux truoc khi ttyd gan vao.
#
# LOI THAT DA GAP: lan con lan chuot len de xem lai man hinh thi terminal
# lai chay cac lenh cu. Ly do: tmux chua bat chuot nen banh xe chuot bi dich
# thanh phim Mui ten len/xuong -> trung voi phim goi lai lich su lenh. Bat
# "mouse on" thi banh xe cuon dung lich su MAN HINH cua tmux nhu mong doi.
# Dat -g (toan cuc) de moi phien tao sau nay cung duoc, khong phai nho lam lai.
tmux new-session -A -d -s "$SESSION" \
    bash --rcfile /opt/console-pi/scripts/console-bashrc 2>/dev/null || true
tmux set-option -g mouse on 2>/dev/null || true
# Mo cung phien tren 2 man hinh khac kich thuoc (man cam ung + laptop): mac
# dinh tmux thu theo man NHO NHAT -> thanh trang thai nam giua khung, phan
# duoi lap du lieu cu (loi that 27/09/2026). "latest" = theo man vua go phim.
tmux set-option -g window-size latest 2>/dev/null || true
# Tat thanh trang thai cua tmux: nguoi dung khong can "[console-t0:microcom*]",
# va khi 2 man hinh khac co xem cung phien no nam lo lung giua khung.
tmux set-option -g status off 2>/dev/null || true

# Shell co mau san (dau nhac, ls, grep, va cac lenh mang qua grc).
# Dung --rcfile de KHONG dung vao .bashrc cua he thong.
#
# disableLeaveAlert=true: bo hop thoai "Leave site?" cua ttyd moi khi roi
# trang. Truoc day bam nut gi tren trang SSH cung bi hoi, rat vuong.
if [ "${2:-}" = "--unix" ]; then
    NGHE=(/opt/console-pi/scripts/ttyd-unix.sh local)
else
    NGHE=(/usr/local/bin/ttyd -p "$PORT" -i 127.0.0.1)
fi
exec "${NGHE[@]}" \
    -b "$BASE" \
    -W \
    -t titleFixed="Console Pi - $KIND" \
    -t fontSize=15 \
    -t fontFamily="ui-monospace, Menlo, Consolas, monospace" \
    -t disableLeaveAlert=true \
    -t disableResizeOverlay=true \
    -t "theme=$THEME" \
    tmux new-session -A -s "$SESSION" \
        bash --rcfile /opt/console-pi/scripts/console-bashrc
