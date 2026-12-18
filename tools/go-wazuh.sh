#!/bin/bash
# Console System - GO Wazuh khoi may (dung khi LUI ve ban Console cu khong biet Wazuh, hoac muon dung han). KHONG xoa du lieu.
# Chay bang root: sudo tools/go-wazuh.sh   (chay duoc tu ban Console moi; ban cu khong co tep nay)
set -u
GOC="${CONSOLE_PI_DATA:-/var/lib/console-system}"
[ "$(id -u)" -eq 0 ] || { echo "Can chay bang root (sudo)."; exit 1; }
F="$GOC/data/wazuh/docker-compose.yml"
if command -v docker >/dev/null 2>&1 && [ -f "$F" ]; then
    docker compose -p console-wazuh -f "$F" --env-file "$GOC/data/wazuh/.env" down || echo "CANH BAO: khong dung duoc container (xem: docker ps)."
fi
rm -f "$GOC/data/wazuh.bat" "$GOC/data/wazuh.san-sang" /etc/nginx/console-pi-wazuh/wazuh.conf
nginx -t 2>/dev/null && systemctl reload nginx 2>/dev/null || echo "CANH BAO: nginx -t loi hoac khong nap lai duoc, kiem tra tay."
nft delete table inet console_wazuh 2>/dev/null || true
echo "Da go Wazuh (du lieu giu o $GOC/data/wazuh va $GOC/wazuh-du-lieu; bi mat o $GOC/secrets/wazuh)."
