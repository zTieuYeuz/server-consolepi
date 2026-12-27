#!/bin/bash
# Console System - (c) 2026 zTieuYeuz. All rights reserved.
# Chay ttyd (root) nghe tren UNIX SOCKET thay vi cong TCP loopback (C3, 2.2.2): moi tai khoan/dich vu cuc bo (Kuma, www-data khac...) khong con noi thang
# duoc vao shell root. Dung: ttyd-unix.sh <ten> <doi so ttyd khac, khong co -i/-p/-U>; socket = /run/console-system-term/<ten>.sock
#
# AN TOAN: thu muc cha duoc KHOA (root:<nhom nginx> 0750) TRUOC khi ttyd chay, nen khong co luc nao socket nam trong thu muc nguoi khac mo duoc.
# KHONG dung -U cua ttyd: ban phat hanh 1.7.7 nhan -U nhung socket van la root:root 0755 (do that tren may cai tu ISO) -> nginx bi tu choi. Ta tu doi nhom ngay khi socket hien ra
# (van chi nhom nginx + root vao duoc thu muc). Ten socket PHAI ket thuc bang .sock (ttyd chi nhan dang UNIX socket theo duoi nay).
# Socket cu con lai sau khi dich vu chet bi xoa truoc khi chay: khong lam ttyd khong khoi dong lai duoc.
set -eu
TEN="${1:?thieu ten}"; shift
[[ "$TEN" =~ ^[a-z0-9-]+$ ]] || { echo "ten socket khong hop le" >&2; exit 2; }
D="${CS_TERM_DIR:-/run/console-system-term}"          # 3 bien CS_* chi de test; dich vu that dung mac dinh
TTYD="${CS_TTYD:-/usr/local/bin/ttyd}"
CHU="$(id -un)"                                       # dich vu that chay root
# Nhom cua user chay nginx (dong `user` trong nginx.conf; mac dinh Debian www-data; `user a b;` thi b la nhom)
read -r NGU NGN < <(awk '/^[[:space:]]*user[[:space:]]/{gsub(/;.*/,""); print $2, $3; exit}' /etc/nginx/nginx.conf 2>/dev/null || true) || true
NGU="${NGU:-www-data}"
NGN="${CS_TERM_NHOM:-${NGN:-$(id -gn "$NGU")}}"
mkdir -p -m 0700 "$D"
chmod 0700 "$D"; chown "$CHU:$NGN" "$D"; chmod 0750 "$D"      # KHOA thu muc cha truoc khi ttyd chay
S="$D/$TEN.sock"
rm -f "$S"
( for _ in $(seq 1 150); do [ -S "$S" ] && { chgrp "$NGN" "$S"; chmod 0660 "$S"; break; }; sleep 0.1; done ) &
exec "$TTYD" -i "$S" "$@"
