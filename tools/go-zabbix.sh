#!/bin/bash
# Console System - GO Zabbix khoi may (dung khi LUI ve ban Console cu khong biet Zabbix, hoac muon dung han). KHONG xoa du lieu.
# Chay bang root: sudo /opt/console-pi/tools/go-zabbix.sh
set -u
GOC="${CONSOLE_PI_DATA:-/var/lib/console-system}"
[ "$(id -u)" -eq 0 ] || { echo "Can chay bang root (sudo)."; exit 1; }
rm -f "$GOC/data/zabbix.bat" "$GOC/data/zabbix.san-sang" /etc/nginx/console-pi-wazuh/zabbix-nguon.http
nginx -t 2>/dev/null && systemctl reload nginx 2>/dev/null || echo "CANH BAO: nginx -t loi hoac khong nap lai duoc, kiem tra tay."
if command -v docker >/dev/null 2>&1; then
    for k in db server web agent; do docker rm -f "console-zabbix-$k-1" >/dev/null 2>&1 || true; done
    if ! docker info >/dev/null 2>&1 || [ -n "$(docker ps -q --filter "name=^console-zabbix-" 2>/dev/null)" ]; then
        echo "LOI: container Zabbix CHUA chac da dung (xem: docker ps). GIU luat tuong lua console_zabbix. Dung container roi chay lai tep nay."
        exit 1
    fi
fi
nft delete table inet console_zabbix 2>/dev/null || true
systemctl stop cszabbix.slice 2>/dev/null || true
rm -f /etc/systemd/system/cszabbix.slice; systemctl daemon-reload 2>/dev/null || true
echo "Da go Zabbix (cau hinh giu o $GOC/data/zabbix, du lieu o $GOC/zabbix-du-lieu, bi mat o $GOC/secrets/zabbix-*)."
