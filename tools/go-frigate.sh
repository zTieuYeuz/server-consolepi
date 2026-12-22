#!/bin/bash
# Console System - GO Camera (Frigate) khoi may (dung khi LUI ve ban Console cu khong biet Camera, hoac muon dung han). KHONG xoa du lieu.
# Chay bang root: sudo /opt/console-pi/tools/go-frigate.sh
set -u
GOC="${CONSOLE_PI_DATA:-/var/lib/console-system}"
C=console-frigate-frigate-1
[ "$(id -u)" -eq 0 ] || { echo "Can chay bang root (sudo)."; exit 1; }
rm -f "$GOC/data/frigate.bat" "$GOC/data/frigate.san-sang" /etc/nginx/console-pi-wazuh/frigate-nguon.http
nginx -t 2>/dev/null && systemctl reload nginx 2>/dev/null || echo "CANH BAO: nginx -t loi hoac khong nap lai duoc, kiem tra tay."
if command -v docker >/dev/null 2>&1; then
    docker rm -f "$C" >/dev/null 2>&1 || true
    if ! docker info >/dev/null 2>&1 || [ -n "$(docker ps -q --filter "name=^$C\$" 2>/dev/null)" ]; then
        echo "LOI: container Camera CHUA chac da dung (xem: docker ps). GIU luat tuong lua console_frigate. Dung container roi chay lai tep nay."
        exit 1
    fi
fi
nft delete table inet console_frigate 2>/dev/null || true
systemctl stop csfrigate.slice 2>/dev/null || true
rm -f /etc/systemd/system/csfrigate.slice; systemctl daemon-reload 2>/dev/null || true
echo "Da go Camera (cau hinh giu o $GOC/data/frigate, du lieu o $GOC/frigate-du-lieu, ma bi mat o $GOC/secrets/frigate)."
