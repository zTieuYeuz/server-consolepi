#!/usr/bin/env bash
# Console System - (c) 2026 zTieuYeuz. All rights reserved.
# Console Pi Toolkit - Go cai dat
#   sudo /opt/console-pi/uninstall.sh            (giu lai cau hinh)
#   sudo /opt/console-pi/uninstall.sh --purge    (xoa sach ca cau hinh)
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Can quyen root"; exit 1; }

PURGE="no"
[[ "${1:-}" == "--purge" ]] && PURGE="yes"

# LOI THAT DA TIM RA (ra soat lai code, khong phai da gap that): danh sach
# nay truoc day THIEU console-system-tftp, console-system-tunnel, console-system-selftest,
# dnsmasq-direct. Neu nguoi dung tung bat TFTP hoac Truy cap tu xa (Cloudflare
# Tunnel) qua giao dien web roi sau do go cai dat, cac dich vu do se BI BO
# LAI CHAY NGAM tren may - rieng console-system-tunnel la nghiem trong nhat vi no
# tiep tuc PHOI PI RA INTERNET du nguoi dung tuong da go sach roi.
SERVICES=( console-system-dashboard console-system-kiosk console-system-kiosk-helper
           console-system-term-local
           console-system-term-ssh console-system-selftest console-system-tftp
           console-system-tunnel console-system-kuma bt-pan0 bt-agent bt-nap dnsmasq-bt
           dnsmasq-direct wifi-fallback.timer wifi-fallback )

# V3-3 (2.0.8): tai khoan Samba chi-doc do PXE tao (deploy_os/apps_ro.py)
if id cs-apps-ro >/dev/null 2>&1; then
    smbpasswd -x cs-apps-ro >/dev/null 2>&1 || true
    userdel cs-apps-ro 2>/dev/null || true
fi

echo "==> Dung va go cac dich vu"
for s in "${SERVICES[@]}"; do
    systemctl disable --now "$s" 2>/dev/null || true
    rm -f "/etc/systemd/system/$s.service" "/etc/systemd/system/$s.timer"
done

# Nginx: chi go RIENG site config cua Console Pi (khong tat han nginx - co
# the may co dung cho viec khac). Khong lam viec nay thi nginx van chay va
# proxy toi mot backend Flask GIO DA BI XOA, hien loi 502 kho hieu thay vi
# don gian la khong con Console Pi nua.
# Camera (2.1.3): dung container, go nginx + luat tuong lua (KHONG xoa du lieu)
command -v docker >/dev/null 2>&1 && docker rm -f console-frigate-frigate-1 >/dev/null 2>&1 || true
rm -f /var/lib/console-system/data/frigate.bat /var/lib/console-system/data/frigate.san-sang /etc/nginx/console-pi-wazuh/frigate-nguon.http
if [[ -n "$(docker ps -q --filter 'name=^console-frigate-frigate-1$' 2>/dev/null)" ]]; then echo "    CANH BAO: container Camera con chay -> GIU luat tuong lua console_frigate"
else nft delete table inet console_frigate 2>/dev/null || true; systemctl stop csfrigate.slice 2>/dev/null || true; rm -f /etc/systemd/system/csfrigate.slice; fi
if [[ -f /etc/nginx/sites-enabled/console-pi.conf || -f /etc/nginx/sites-available/console-pi.conf ]]; then
    rm -f /etc/nginx/sites-enabled/console-pi.conf /etc/nginx/sites-available/console-pi.conf
    rm -f /etc/nginx/conf.d/console-pi-giamsat.conf /etc/nginx/console-pi-giamsat/giamsat.conf; rmdir /etc/nginx/console-pi-giamsat 2>/dev/null || true   # Giam sat (2.0.16)
    rm -f /etc/nginx/console-pi-wazuh/wazuh.conf; rmdir /etc/nginx/console-pi-wazuh 2>/dev/null || true   # Wazuh (2.1.0)
    rm -f /etc/nginx/console-pi-web-tls/https.conf /etc/nginx/console-pi-web-tls/https.conf.hong; rmdir /etc/nginx/console-pi-web-tls 2>/dev/null || true   # HTTPS 443 (2.0.15)
    systemctl reload nginx 2>/dev/null || true
    echo "    Da go site nginx cua Console Pi (nginx van chay, khong con site nao duoc bat)"
fi
for u in /etc/systemd/system/console-system-ttyd@*.service \
         /etc/systemd/system/multi-user.target.wants/console-system-ttyd@* \
         /etc/systemd/system/dev-ttyUSB*.device.wants/console-system-ttyd@*; do
    [[ -e "$u" ]] && rm -f "$u"
done
rm -f /etc/systemd/system/console-system-ttyd@.service
nft delete table inet console_kuma 2>/dev/null || true; rm -rf /opt/uptime-kuma   # Giam sat: luat tuong lua + ma Kuma da cai (du lieu o /var/lib/console-system giu nguyen)
# Wazuh (2.1.0): dung container (KHONG xoa du lieu: /var/lib/console-system/data/wazuh + wazuh-du-lieu giu nguyen), go luat tuong lua + slice. Docker va ảnh de lai.
if command -v docker >/dev/null 2>&1 && [[ -f /var/lib/console-system/data/wazuh/docker-compose.yml ]]; then
    docker compose -p console-wazuh -f /var/lib/console-system/data/wazuh/docker-compose.yml --env-file /var/lib/console-system/data/wazuh/.env down 2>/dev/null || true
fi
if command -v docker >/dev/null 2>&1 && [[ -n "$(docker ps -q --filter label=com.docker.compose.project=console-wazuh 2>/dev/null)" ]]; then
    docker ps -q --filter label=com.docker.compose.project=console-wazuh | xargs -r docker stop >/dev/null 2>&1 || true
fi
if command -v docker >/dev/null 2>&1 && { ! docker info >/dev/null 2>&1 || [[ -n "$(docker ps -q --filter label=com.docker.compose.project=console-wazuh 2>/dev/null)" ]]; }; then
    echo "    CANH BAO: container Wazuh con chay -> GIU luat tuong lua console_wazuh (dung container: docker ps; roi: nft delete table inet console_wazuh)"
else
    nft delete table inet console_wazuh 2>/dev/null || true
fi
if ! nft list table inet console_wazuh >/dev/null 2>&1 || ! command -v docker >/dev/null 2>&1; then systemctl stop cswazuh.slice 2>/dev/null || true; fi   # con luat/container thi giu slice
rm -f /etc/systemd/system/nginx.service.d/cs-wazuh-oom.conf /etc/systemd/system/console-system-dashboard.service.d/cs-wazuh-oom.conf; rm -f /etc/sysctl.d/99-console-wazuh.conf; { nft list table inet console_wazuh >/dev/null 2>&1 || rm -f /etc/systemd/system/cswazuh.slice; }
systemctl daemon-reload
systemctl start getty@tty1 2>/dev/null || true

if [[ -L /opt/console-pi ]]; then
    # Bo cuc 2.0: /opt/console-pi chi la lien ket toi /opt/console-system/current (ma nam trong releases/, KHONG chua du lieu)
    echo "==> Go ban phat hanh /opt/console-system (du lieu o /var/lib/console-system KHONG bi dong toi)"
    rm -f /opt/console-pi
    rm -rf /opt/console-system
fi

if [[ "$PURGE" == "yes" ]]; then
    echo "==> Xoa sach /opt/console-pi (ca cau hinh)"
    rm -rf /opt/console-pi
    rm -f /etc/dnsmasq-bt.conf /etc/dnsmasq-direct.conf

    # DU LIEU NGUOI DUNG (/var/lib/console-pi): phan mem tai len, anh
    # Windows vai GB, kich ban, thu vien lenh, kho file.
    #
    # TUYET DOI KHONG xoa cung voi ma nguon. Truoc day toan bo thu nay nam
    # trong /opt/console-pi nen dong `rm -rf` o tren XOA SACH luon - mat bo
    # cai Office 3.6GB va moi kich ban da dung nhieu cong suc tao ra, khong
    # co canh bao nao. Day la thu KHONG TAI TAO LAI DUOC tu GitHub.
    #
    # Chi nhac cho nguoi dung biet no nam o dau de tu quyet dinh.
    for d in /var/lib/console-system /var/lib/console-pi; do
        [[ -d "$d" ]] || continue
        echo
        echo "  LUU Y: du lieu cua ban KHONG bi xoa, van nam o:"
        echo "     $d   ($(du -sh "$d" 2>/dev/null | cut -f1))"
        echo "  Muon xoa han thi tu chay:  sudo rm -rf $d"
        echo
    done

    # Token Cloudflare Tunnel: PHAI xoa khi purge - de lai la de lo mot token
    # con hieu luc co the dung lai duong ham cu tu xa, du dich vu da tat.
    rm -rf /etc/cloudflared

    # Cau hinh SSH client cho thiet bi mang cu (v0.4.8) - chi anh huong lenh
    # ssh tren chinh may nay, an toan de xoa khi purge.
    rm -f /etc/ssh/ssh_config.d/consolepi-legacy-devices.conf

    # Cau hinh xoay vong nhat ky + cac file nhat ky do Console Pi tao ra
    rm -f /etc/logrotate.d/console-pi
    rm -f /var/log/console-pi-*.log /var/log/console-pi-*.log.*

    # Cau hinh giu nhat ky journal 60 ngay - xoa de tra ve mac dinh cua he
    # thong (khong con Console Pi de dung nua thi khong can ep gioi han rieng)
    rm -f /etc/systemd/journald.conf.d/60-console-pi.conf
    systemctl restart systemd-journald 2>/dev/null || true

    # udev rules rieng cua Console Pi (dat ten cong serial, xoay man hinh
    # cham, doi ten WiFi). Chi xoa khi purge - ban cai lai thong thuong
    # (khong purge) van can giu de "cai lai nhieu lan khong mat gi".
    rm -f /etc/udev/rules.d/99-consolepi-*.rules
    udevadm control --reload-rules 2>/dev/null || true

    echo "    Giu lai: /etc/hostapd/hostapd.conf, WiFi da luu, cau hinh mang"
    echo "    (wlan0/dnsmasq/wpa_supplicant) - xoa tay neu muon ve trang thai goc"
else
    echo "==> Xoa ma nguon, GIU LAI cau hinh"
    [[ -L /opt/console-pi ]] || rm -rf /opt/console-pi/{ui,nettools,scripts,app.py,VERSION}
    echo "    Con lai: toan bo cau hinh va du lieu (/var/lib/console-system hoac /var/lib/console-pi; ban cu: config.json, command-library.json, port-names.json)"
fi
systemctl unmask wpa_supplicant 2>/dev/null || true
echo "==> Xong. Cac goi apt van giu nguyen (go tay neu can)."
