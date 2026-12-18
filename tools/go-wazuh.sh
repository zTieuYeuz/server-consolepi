#!/bin/bash
# Console System - GO Wazuh khoi may (dung khi LUI ve ban Console cu khong biet Wazuh, hoac muon dung han). KHONG xoa du lieu.
# Chay bang root: sudo tools/go-wazuh.sh   (chay duoc tu ban Console moi; ban cu khong co tep nay)
set -u
GOC="${CONSOLE_PI_DATA:-/var/lib/console-system}"
[ "$(id -u)" -eq 0 ] || { echo "Can chay bang root (sudo)."; exit 1; }
F="$GOC/data/wazuh/docker-compose.yml"
con_chay() { command -v docker >/dev/null 2>&1 || return 1; docker info >/dev/null 2>&1 || return 0; [ -n "$(docker ps -q --filter label=com.docker.compose.project=console-wazuh 2>/dev/null)" ]; }
if command -v docker >/dev/null 2>&1 && [ -f "$F" ]; then
    docker compose -p console-wazuh -f "$F" --env-file "$GOC/data/wazuh/.env" down || true
fi
if con_chay; then   # container con chay -> GIU luat tuong lua (khong thi 55000/9200 tran ra LAN)
    docker ps -q --filter label=com.docker.compose.project=console-wazuh | xargs -r docker stop >/dev/null 2>&1 || true
fi
if con_chay; then
    echo "LOI: container Wazuh CHUA dung duoc (xem: docker ps). GIU luat tuong lua console_wazuh. Dung container roi chay lai tep nay."
    exit 1
fi
rm -f "$GOC/data/wazuh.bat" "$GOC/data/wazuh.san-sang" /etc/nginx/console-pi-wazuh/wazuh.conf
nginx -t 2>/dev/null && systemctl reload nginx 2>/dev/null || echo "CANH BAO: nginx -t loi hoac khong nap lai duoc, kiem tra tay."
nft delete table inet console_wazuh 2>/dev/null || true
rm -f /etc/systemd/system/nginx.service.d/cs-wazuh-oom.conf /etc/systemd/system/console-system-dashboard.service.d/cs-wazuh-oom.conf; systemctl daemon-reload 2>/dev/null || true   # OOMScoreAdjust do Wazuh dat
echo "Da go Wazuh (du lieu giu o $GOC/data/wazuh va $GOC/wazuh-du-lieu; bi mat o $GOC/secrets/wazuh)."
