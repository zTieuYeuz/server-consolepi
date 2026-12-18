#!/bin/bash
# Console System - (c) 2026 zTieuYeuz. All rights reserved.
# Cap nhat Console Pi dang chay len ban moi nhat trong repo
# Chi thay ui/, nettools/, pxe-boot/, scripts/, VERSION - giong dung buoc copy cua install.sh.
# KHONG dung toi mang, dich vu systemd, cau hinh. Chay: sudo bash ~/cap-nhat-pi.sh
set -e
[ "$(id -u)" = 0 ] || { echo "Can chay bang sudo"; exit 1; }
SRC=/home/administrator/consolepi-toolkit
DST=/opt/console-pi
BK=/home/administrator/console-pi-truoc-moi-$(date +%Y%m%d-%H%M).tgz

. "$SRC/src/scripts/duong-dan.sh"       # CS_BO_CUC: cu | moi
if [ "$CS_BO_CUC" = moi ]; then
    # 2.0 (A6): dung ban phat hanh moi (chi doc) tu cay nguon, doi current, ap dung file he thong (nginx/smb/unit...), khoi dong lai
    python3 "$SRC/src/scripts/console-system-release.py" cai --nguon "$SRC" --khong-khoi-dong-lai || exit 1
    mkdir -p "$CS_DATA/o-dia" "$CS_DATA/lich-su-bao"
    chown consolepi-deploy:consolepi-deploy "$CS_DATA/o-dia" "$CS_DATA/lich-su-bao" 2>/dev/null || true
    [ -f "$DST/tools/cai-vnc.sh" ] && bash "$DST/tools/cai-vnc.sh" || echo "Canh bao: chua bat duoc nginx cho VNC"
    command -v wixl >/dev/null 2>&1 || apt-get install -y -qq wixl >/dev/null 2>&1 || echo "Canh bao: khong cai duoc wixl"
    command -v certbot >/dev/null 2>&1 || apt-get install -y -qq certbot >/dev/null 2>&1 || echo "Canh bao: khong cai duoc certbot (khong lay duoc chung chi Let's Encrypt cho ten mien)"
    [ -f "$DST/tools/cai-agent-tls.sh" ] && bash "$DST/tools/cai-agent-tls.sh" || echo "Canh bao: chua bat duoc cong mTLS 8443 cho agent"
    [ -f "$DST/tools/cai-web-tls.sh" ] && { bash "$DST/tools/cai-web-tls.sh" || echo "Canh bao: chua bat duoc HTTPS cong 443 (cong 80 van chay)"; }
    systemctl daemon-reload
    systemctl restart console-system-dashboard
    sleep 6
    systemctl is-active console-system-dashboard
    for p in / /deployos /deployos/kichban; do
        echo "$p -> $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8880$p)"
    done
    echo "Phien ban: $(cat "$DST/VERSION")  (ban phat hanh: $(python3 "$SRC/src/scripts/console-system-release.py" ds | grep '^\*'))"
    echo "Neu co van de, lui ve ban truoc: sudo python3 $DST/scripts/console-system-release.py lui"
    exit 0
fi
tar czf "$BK" -C /opt console-pi/app.py console-pi/ui console-pi/nettools console-pi/branding console-pi/scripts console-pi/VERSION \
    $(cd /opt && ls -d console-pi/pxe-boot 2>/dev/null)
echo "Da sao luu ban cu: $BK"

# ui + nettools: chep de (khong xoa file rieng cua Pi nhu ifthen-rules.json)
cp -r "$SRC/src/ui/." "$DST/ui/"
mkdir -p "$DST/consolesystem" && cp -r "$SRC/src/consolesystem/." "$DST/consolesystem/"
cp -r "$SRC/src/nettools/." "$DST/nettools/"
# Logo + font Geist cua giao dien moi (18/10/2026)
mkdir -p "$DST/branding" && cp -r "$SRC/src/branding/." "$DST/branding/"
# File boot PXE ban ky kem san (tu 1.5.0)
rm -rf "$DST/pxe-boot" && cp -r "$SRC/src/pxe-boot" "$DST/pxe-boot"
for f in "$SRC"/src/scripts/*; do
    [ -f "$f" ] && install -m 755 "$f" "$DST/scripts/$(basename "$f")"
done
install -m 644 "$SRC/VERSION" "$DST/VERSION"
# app.py (19/10/2026): truoc day KHONG duoc chep nen sua trong app.py (vd bo loc nhat ky truy cap) khong len Pi
install -m 644 "$SRC/src/app.py" "$DST/app.py"
find "$DST" -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true
chown -R administrator:administrator "$DST/ui" "$DST/nettools" "$DST/branding"

# 1.7.7: da go tinh nang "Cho AI / may khac truy cap" (token + /ai + /api). cp -r khong xoa
# file da bi go khoi repo nen don tay: file code, khoa token trong config, nhat ky cu.
rm -f "$DST/ui/api.py"
. "$DST/scripts/duong-dan.sh"       # bo cuc du lieu dang dung (cu/moi)
if [ -f "$CS_FILE_CONFIG" ]; then
    python3 - "$CS_FILE_CONFIG" <<'PYEOF'
import json, os, sys
p = sys.argv[1]
c = json.load(open(p))
da = [k for k in list(c) if k.startswith("api_")]
for k in da:
    c.pop(k)
if da:
    json.dump(c, open(p + ".tmp", "w"), indent=2, ensure_ascii=False)
    os.chmod(p + ".tmp", 0o600)
    os.replace(p + ".tmp", p)
    print("Da xoa khoa token API cu khoi config:", ", ".join(da))
PYEOF
fi
rm -f /var/log/console-pi-api.log

# 1.8.0: share Samba [cs-o-dia] nhan bao cao "Do o dia". Chi cai smb.conf khi KHAC ban dang
# chay, kiem testparm truoc - loi thi tra ban cu (khong de Samba hong). smbd chi chay khi PXE bat.
mkdir -p "$CS_DATA/o-dia" && chown consolepi-deploy:consolepi-deploy "$CS_DATA/o-dia" 2>/dev/null || chown nobody:nogroup "$CS_DATA/o-dia"
# 1.8.7: share [cs-lich-su] - WinPE bao ket qua cho trang Lich su cai dat
mkdir -p "$CS_DATA/lich-su-bao" && chown consolepi-deploy:consolepi-deploy "$CS_DATA/lich-su-bao" 2>/dev/null || chown nobody:nogroup "$CS_DATA/lich-su-bao"
# Mau smb.conf viet theo bo cuc MOI -> doi sang duong dan thuc te truoc khi so sanh/cai
SMB_MOI="$(mktemp)"
sed -e "s#/var/lib/console-system/deploy#$CS_DEPLOY#g" -e "s#/var/lib/console-system/data/o-dia#$CS_DATA/o-dia#g" \
    -e "s#/var/lib/console-system/data/lich-su-bao#$CS_DATA/lich-su-bao#g" \
    -e "s#/var/lib/console-system/secrets/samba-deploy.key#$CS_KHOA_SAMBA#g" "$SRC/config/smb.conf" > "$SMB_MOI"
if [ -f "$SRC/config/smb.conf" ] && ! cmp -s "$SMB_MOI" /etc/samba/smb.conf; then
    cp -a /etc/samba/smb.conf "/etc/samba/smb.conf.truoc-$(date +%Y%m%d-%H%M)"
    install -m 644 "$SMB_MOI" /etc/samba/smb.conf
    if testparm -s >/dev/null 2>&1; then
        echo "Da cap nhat smb.conf"
        systemctl is-active --quiet smbd && smbcontrol smbd reload-config
    else
        echo "LOI smb.conf moi - tra ban cu"
        cp -a "$(ls -t /etc/samba/smb.conf.truoc-* | head -1)" /etc/samba/smb.conf
    fi
fi
rm -f "$SMB_MOI"

# 1.9.5: cong cu .sh cua ui nam o /opt/console-pi/tools (ui nhac "sudo bash /opt/console-pi/tools/cai-winrm.sh")
mkdir -p "$DST/tools"
for f in "$SRC"/tools/cai-*.sh "$SRC"/tools/go-wazuh.sh; do [ -f "$f" ] && install -m 755 "$f" "$DST/tools/$(basename "$f")"; done
# Ban va Uptime Kuma (Giam sat): cai-uptime-kuma.sh doc tu tools/kuma-ban-va/ canh no
[ -d "$SRC/tools/kuma-ban-va" ] && { rm -rf "$DST/tools/kuma-ban-va"; cp -r "$SRC/tools/kuma-ban-va" "$DST/tools/kuma-ban-va"; }
# Dieu khien tu xa (VNC) cua Quan ly may tram can duong /uem-vnc-ws/ trong nginx (tu them neu thieu, loi thi tra ban cu)
[ -f "$DST/tools/cai-vnc.sh" ] && bash "$DST/tools/cai-vnc.sh" || echo "Canh bao: chua bat duoc nginx cho VNC (xem thong bao tren)"
# wixl de tao file MSI cai agent (Quan ly may tram, Agent); thieu mang/goi thi bo qua, script PowerShell van tao duoc
command -v wixl >/dev/null 2>&1 || apt-get install -y -qq wixl >/dev/null 2>&1 || echo "Canh bao: khong cai duoc wixl (khong tao duoc file MSI cai agent)"
command -v certbot >/dev/null 2>&1 || apt-get install -y -qq certbot >/dev/null 2>&1 || echo "Canh bao: khong cai duoc certbot (khong lay duoc chung chi Let's Encrypt cho ten mien)"
# Cong mTLS 8443 cho agent (CA rieng + chung chi may chu + nginx), loi thi tra ban cu
[ -f "$DST/tools/cai-agent-tls.sh" ] && bash "$DST/tools/cai-agent-tls.sh" || echo "Canh bao: chua bat duoc cong mTLS 8443 cho agent (xem thong bao tren)"
[ -f "$DST/tools/cai-web-tls.sh" ] && { bash "$DST/tools/cai-web-tls.sh" || echo "Canh bao: chua bat duoc HTTPS cong 443 (cong 80 van chay)"; }

# Kiem tra cu phap truoc khi khoi dong lai - loi thi tra ban cu, khong de web chet
if ! python3 -m py_compile $(find "$DST/ui" "$DST/consolesystem" "$DST/nettools" -name "*.py") "$DST"/app.py; then
    echo "LOI cu phap - tra lai ban cu"
    tar xzf "$BK" -C /opt
    exit 1
fi
find "$DST" -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true

systemctl restart console-system-dashboard
sleep 6
systemctl is-active console-system-dashboard
for p in / /deployos /deployos/kichban; do
    echo "$p -> $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8880$p)"
done
echo "Phien ban: $(cat $DST/VERSION)"
echo "Neu co van de, tra lai ban cu: sudo tar xzf $BK -C /opt && sudo systemctl restart console-system-dashboard"
