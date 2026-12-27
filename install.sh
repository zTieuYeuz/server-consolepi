#!/usr/bin/env bash
# Console System - (c) 2026 zTieuYeuz. All rights reserved.
#
# Console Pi Toolkit - Bo cai dat mot lenh
#
#   curl -fsSL https://raw.githubusercontent.com/USER/consolepi-toolkit/main/install.sh | sudo bash
#
# Tuy chon:
#   --no-screen    Khong cai giao dien kiosk (thiet bi khong gan man hinh)
#   --with-screen  Ep cai kiosk du khong phat hien duoc man hinh
#   --branch NAME  Cai tu nhanh khac (mac dinh: main)
#   --local DIR    Cai tu thu muc co san thay vi tai ve
#
# Chay lai duoc nhieu lan (idempotent). Cac file cau hinh cua ban KHONG bi ghi de.
#
set -euo pipefail

REPO_USER="${CONSOLEPI_REPO_USER:-USER}"
REPO_NAME="consolepi-toolkit"
BRANCH="main"
INSTALL_DIR="/opt/console-pi"
WANT_SCREEN="auto"
LOCAL_SRC=""

# ---------------------------------------------------------------- mau sac
R='\033[0;31m'; G='\033[0;32m'; Y='\033[1;33m'; B='\033[0;34m'; N='\033[0m'
say()  { echo -e "${B}==>${N} $*"; }
ok()   { echo -e "  ${G}✔${N} $*"; }
warn() { echo -e "  ${Y}!${N} $*"; }
die()  { echo -e "${R}✘ $*${N}" >&2; exit 1; }

# ------------------------------------------------------------ tham so
while [[ $# -gt 0 ]]; do
    case "$1" in
        --no-screen)   WANT_SCREEN="no"; shift ;;
        --with-screen) WANT_SCREEN="yes"; shift ;;
        --branch)      BRANCH="$2"; shift 2 ;;
        --local)       LOCAL_SRC="$2"; shift 2 ;;
        -h|--help)     sed -n '2,20p' "$0"; exit 0 ;;
        *)             die "Tham so khong hieu: $1" ;;
    esac
done

[[ $EUID -eq 0 ]] || die "Can chay bang quyen root:  sudo bash install.sh"

echo
echo "╔══════════════════════════════════════════════╗"
echo "║   CONSOLE PI TOOLKIT - CAI DAT               ║"
echo "╚══════════════════════════════════════════════╝"
echo

# ------------------------------------------------- 1. Kiem tra he thong
say "Kiem tra he thong"

MODEL="$(tr -d '\0' < /proc/device-tree/model 2>/dev/null || echo 'khong ro')"
ok "Thiet bi: $MODEL"

if ! command -v apt-get >/dev/null; then
    die "Script nay chi chay tren Debian/Raspberry Pi OS (khong tim thay apt-get)."
fi
. /etc/os-release 2>/dev/null || true
ok "He dieu hanh: ${PRETTY_NAME:-khong ro}"

# Tai khoan se so huu file (thuong la user dau tien, uid 1000)
MAIN_USER="$(getent passwd 1000 | cut -d: -f1 || true)"
[[ -n "$MAIN_USER" ]] || MAIN_USER="root"
ok "Tai khoan chinh: $MAIN_USER"

# Phat hien man hinh HDMI
SCREEN_FOUND="no"
for s in /sys/class/drm/card*-HDMI*/status; do
    [[ -f "$s" ]] && [[ "$(cat "$s" 2>/dev/null)" == "connected" ]] && SCREEN_FOUND="yes"
done
if [[ "$WANT_SCREEN" == "auto" ]]; then
    WANT_SCREEN="$SCREEN_FOUND"
    ok "Man hinh HDMI: $([[ $SCREEN_FOUND == yes ]] && echo 'co - se cai giao dien kiosk' || echo 'khong co - bo qua kiosk')"
else
    ok "Man hinh: ep thanh '$WANT_SCREEN' theo tham so"
fi

# ------------------------------------------------- 2. Cai goi phu thuoc
say "Cai cac goi phu thuoc"

PKGS_CORE=(
    python3 python3-flask python3-pam python3-scapy python3-netmiko
    python3-cryptography python3-venv
    tmux git curl nginx
    hostapd dnsmasq wpasupplicant iw wireless-tools
    bluez avahi-daemon
    lldpd arp-scan tcpdump tshark traceroute nmap eapoltest
    ethtool usbutils lsof
    tftpd-hpa
    samba
    grc
)
# fonts-noto-color-emoji: KHONG the thieu. Pi OS Lite khong co font emoji,
# thieu no thi moi icon tren giao dien hien thanh o vuong rong.
#
# pipewire/pipewire-pulse/wireplumber: KHONG the thieu neu muon nghe duoc
# am thanh (vd tab YouTube). LOI THAT DA GAP: Pi OS Lite khong co server am
# thanh nao ca (chi co thu vien libpulse0) - Chromium phat video "cham" ma
# khong ra tieng, khong bao loi gi. Cac goi nay tu bat unit trong
# default.target/sockets.target cua rieng nguoi dung kiosk khi cai xong,
# khong can cau hinh gi them (xem scripts/kiosk-start.sh).
# python3-websocket: dung boi scripts/kiosk-helper.py - tiem nut noi "Ve
# Dashboard" vao moi trang qua giao thuc DevTools cua Chromium, de co duong
# quay ve chac chan sau su co tung gap (bam link trong YouTube bi dua sang
# website khac va ket cung, xem docstring cua script do).
PKGS_SCREEN=( cage chromium wlr-randr fonts-noto-color-emoji
              pipewire pipewire-audio pipewire-pulse wireplumber
              python3-websocket )
# Cong cu dong lenh cho tinh nang Deployment OS (cai Windows qua mang).
# LOI THAT: Pi dang chay tot chi vi cac goi nay da cai tay / co san trong
# Raspberry Pi OS ban day du - Pi cai moi tu ban Lite se thieu, bam "Dung"
# kich ban hoac nap ISO la bao "No such file or directory: 'parted'"...
#   wimtools   : wimlib-imagex, wiminfo - rut/va boot.wim (ui/pxe.py,
#                ui/unattend.py, ui/isotach.py)
#   7zip       : 7z - doc va tach file tu ISO Windows (ui/isotach.py)
#   parted     : tao bang phan vung GPT cho anh dia boot mang
#   dosfstools : mkfs.vfat - format FAT32 anh dia do (unattend.py:
#                dung_dia_gpt_tu_dong)
#   mtools     : mformat, mcopy - tao dia mem ao chua autounattend.xml
#   python3-hivex : sua registry offline cua WinPE (ui/winperieng.py - Apps qua mang)
#   msitools   : msibuild - che mat khau trong nhat ky cai goi MSI RustDesk (thieu thi khong tao duoc goi)
# Giong danh sach goi cua ban ISO x86 (iso/danh-sach-goi.txt).
PKGS_DEPLOY=( wimtools 7zip parted dosfstools mtools python3-hivex msitools )

export DEBIAN_FRONTEND=noninteractive

MISSING=()
for p in "${PKGS_CORE[@]}"; do
    dpkg -s "$p" >/dev/null 2>&1 || MISSING+=("$p")
done
for p in "${PKGS_DEPLOY[@]}"; do
    # Pi OS cu (bullseye) chi co p7zip-full cung cap lenh 7z - da co lenh
    # 7z thi coi nhu du, khong ep cai them goi 7zip.
    # Debian 12 bookworm: goi 7zip CHI co lenh 7zz (khong co 7z) - ui/isotach.py
    # dung duoc ca hai (LOI THAT 26/09/2026 tren ISO 32-bit), nen co 7zz cung du.
    [[ "$p" == "7zip" ]] && { command -v 7z || command -v 7zz; } >/dev/null && continue
    dpkg -s "$p" >/dev/null 2>&1 || MISSING+=("$p")
done
if [[ "$WANT_SCREEN" == "yes" ]]; then
    for p in "${PKGS_SCREEN[@]}"; do
        dpkg -s "$p" >/dev/null 2>&1 || MISSING+=("$p")
    done
fi

if [[ ${#MISSING[@]} -gt 0 ]]; then
    ok "Can cai ${#MISSING[@]} goi: ${MISSING[*]}"
    apt-get update -qq
    # Goi "7zip" chi co tu bookworm tro len; ban cu hon dung p7zip-full.
    # Khong doi thi apt-get bao "Unable to locate package" va dung ca buoc.
    if [[ " ${MISSING[*]} " == *" 7zip "* ]] && ! apt-cache show 7zip >/dev/null 2>&1; then
        MISSING=("${MISSING[@]/#7zip/p7zip-full}")
    fi
    apt-get install -y -qq "${MISSING[@]}" || die "Cai goi that bai"
    ok "Da cai xong"
else
    ok "Tat ca goi da co san"
fi

# Goi tftpd-hpa TU BAT SAN dich vu cua no ngay khi cai (postinst script) -
# di nguoc nguyen tac "khong tu bat dich vu mang khong xac thuc luc boot"
# cua du an nay. Console Pi dung unit rieng (console-system-tftp.service, bat/
# tat qua tab May chu TFTP), nen phai tat han dich vu mac dinh cua goi o day.
if systemctl is-enabled --quiet tftpd-hpa 2>/dev/null || systemctl is-active --quiet tftpd-hpa 2>/dev/null; then
    systemctl disable --now tftpd-hpa 2>/dev/null || true
    ok "Da tat dich vu tftpd-hpa mac dinh (Console Pi tu quan ly rieng, mac dinh TAT)"
fi

# ttyd khong co trong repo Debian -> tai ban binary
if ! command -v ttyd >/dev/null 2>&1; then
    say "Cai ttyd (khong co trong repo Debian)"
    ARCH="$(uname -m)"
    case "$ARCH" in
        aarch64) TTYD_ARCH="aarch64" ;;
        armv7l)  TTYD_ARCH="armhf" ;;
        x86_64)  TTYD_ARCH="x86_64" ;;
        # May x86 32-bit (laptop cu) - ban ISO i386 chay tren chinh nhom may
        # nay, thieu dong duoi thi chay install.sh tren do se "die" ngay.
        i686|i586|i386) TTYD_ARCH="i686" ;;
        *)       die "Khong ho tro kien truc $ARCH cho ttyd" ;;
    esac
    TTYD_URL="https://github.com/tsl0922/ttyd/releases/latest/download/ttyd.${TTYD_ARCH}"
    curl -fsSL "$TTYD_URL" -o /usr/local/bin/ttyd || die "Tai ttyd that bai"
    chmod 755 /usr/local/bin/ttyd
    ok "Da cai ttyd: $(/usr/local/bin/ttyd --version 2>&1 | head -1)"
else
    ok "ttyd da co: $(command -v ttyd)"
fi

# microcom de noi vao cong serial
if ! command -v microcom >/dev/null 2>&1; then
    apt-get install -y -qq microcom 2>/dev/null || warn "Khong cai duoc microcom (console serial se khong chay)"
fi

# wixl: dong goi file MSI cai agent (Quan ly may tram, Agent) - khong co thi chi mat tinh nang tao MSI, script van tao duoc
if ! command -v wixl >/dev/null 2>&1; then
    apt-get install -y -qq wixl 2>/dev/null || warn "Khong cai duoc wixl (khong tao duoc file MSI cai agent; script PowerShell van dung duoc)"
fi
# certbot: chung chi Let's Encrypt khi dung ten mien rieng (Cai dat, Truy cap tu ben ngoai; chi Super Admin bat) - khong co thi chi mat tinh nang do, trang se bao
if ! command -v certbot >/dev/null 2>&1; then
    apt-get install -y -qq certbot 2>/dev/null || warn "Khong cai duoc certbot (khong lay duoc chung chi Let's Encrypt cho ten mien; cai sau: sudo apt install certbot)"
fi

# ------------------------------------------------- 3. Lay ma nguon
say "Chuan bi ma nguon"

if [[ -n "$LOCAL_SRC" ]]; then
    SRC_DIR="$LOCAL_SRC"
    ok "Dung thu muc co san: $SRC_DIR"
else
    SRC_DIR="$(mktemp -d)"
    trap 'rm -rf "$SRC_DIR"' EXIT
    TARBALL="https://github.com/${REPO_USER}/${REPO_NAME}/archive/refs/heads/${BRANCH}.tar.gz"
    ok "Tai tu: $TARBALL"
    curl -fsSL "$TARBALL" | tar xz -C "$SRC_DIR" --strip-components=1 \
        || die "Tai ma nguon that bai. Kiem tra REPO_USER/BRANCH hoac dung --local"
fi

[[ -d "$SRC_DIR/src" ]] || die "Thu muc ma nguon khong hop le (thieu src/)"

# ------------------------------------------------- 4. Trien khai file
say "Trien khai vao $INSTALL_DIR"

# (thu muc ma /opt/console-pi chi duoc tao o nhanh bo cuc cu ben duoi; bo cuc moi dung releases/ + lien ket)

# --- Tach DU LIEU ra khoi MA NGUON (xem src/consolesystem/core/duongdan.py) ---
#
# LY DO THAT: truoc day du lieu nguoi dung (phan mem tai len, anh Windows
# vai GB, kich ban, thu vien lenh, kho file) nam TRON trong /opt/console-pi
# - tuc la chung cho voi ma nguon. `uninstall.sh` co dong
# `rm -rf /opt/console-pi` nen go cai dat 1 lan la mat sach (bo cai Office
# 3.6GB, toan bo kich ban...). Nay du lieu chuyen han sang
# /var/lib/console-pi - ban cai dat khong bao gio dung toi nua.
#
# Doan duoi tu di chuyen du lieu cu sang cho moi, chay lai bao nhieu lan
# cung khong sao (chi lam khi con thu muc cu). Dung `mv` chu khong `cp`:
# hai cho nam cung phan vung nen di chuyen la TUC THI, khong ton them
# dung luong the nho - rat quan trong voi anh Windows vai GB.
# 2.0: bo cuc moi /var/lib/console-system {config,secrets,pki,data,deploy,storage} - xem src/scripts/chon-bo-cuc.sh.
# Tinh luc nay ($CS_*): bo cuc cu -> buoc quet ben duoi chuyen vao /var/lib/console-pi nhu truoc, roi chon_bo_cuc chep
# sang bo cuc moi (loi thi giu bo cuc cu). May moi hoan toan -> tao thang bo cuc moi.
. "$SRC_DIR/src/scripts/duong-dan.sh"
DATA_DIR="$CS_DATA"        # KHONG tao san o day: may moi hoan toan phai di thang vao bo cuc moi (chon_bo_cuc)

for muc in deploy storage tham-so-cai-dat.json command-library.json \
           samba-deploy.key; do
    cu="$INSTALL_DIR/$muc"
    moi="$DATA_DIR/$muc"
    [[ -e "$cu" ]] || continue
    if [[ -e "$moi" ]]; then
        # Cho moi DA co du lieu -> khong ghi de. Doi ten cho cu de lai de
        # nguoi dung tu doi chieu roi xoa, tuyet doi khong tu xoa ho.
        mv "$cu" "$cu.cu-$(date +%Y%m%d-%H%M%S)"
        warn "Da co $moi - giu ban cu lai de doi chieu: $cu.cu-*"
    else
        mkdir -p "$DATA_DIR"
        mv "$cu" "$moi"
        ok "Da chuyen du lieu '$muc' sang $DATA_DIR (khong con bi ban cai dat dung toi)"
    fi
done

# Nap bo cuc (mot lan, SAU buoc quet o tren). Bo cuc moi: cau hinh/khoa/chung chi KHONG con nam trong /opt.
. "$SRC_DIR/src/scripts/chon-bo-cuc.sh"
chon_bo_cuc "$SRC_DIR"
DATA_DIR="$CS_DATA"
mkdir -p "$DATA_DIR"
chmod 755 "$DATA_DIR"

# Cac file cau hinh cua NGUOI DUNG - khong bao gio ghi de
PRESERVE=( config.json command-library.json port-names.json
           flask-secret.key force-ap.flag nettools/ifthen-rules.json )

if [[ "$CS_BO_CUC" == moi ]]; then
    # 2.0 (A6): ma nam trong /opt/console-system/releases/<ban> (chi doc), current -> ban dang dung, /opt/console-pi -> current.
    # Tu xu ly ca may moi lan may dang co /opt/console-pi la thu muc that (dung dich vu, doi thanh lien ket, giu thu muc cu .cu-*).
    python3 "$SRC_DIR/src/scripts/console-system-release.py" cai --nguon "$SRC_DIR" --khong-khoi-dong-lai \
        || die "Khong dung duoc ban phat hanh (xem thong bao tren)"
    ok "Da dung ban phat hanh $(cat "$INSTALL_DIR/VERSION") (chi doc) va chuyen current"
else
    mkdir -p "$INSTALL_DIR"/{scripts,captures}
copy_tree() {   # copy_tree <nguon> <dich>
        local src="$1" dst="$2"
        rm -rf "$dst"
        cp -r "$src" "$dst"
    }
    
    copy_tree "$SRC_DIR/src/ui"       "$INSTALL_DIR/ui"
    copy_tree "$SRC_DIR/src/consolesystem" "$INSTALL_DIR/consolesystem"
    copy_tree "$SRC_DIR/src/nettools" "$INSTALL_DIR/nettools.new"
    # File boot PXE ban ky kem san (iPXE + shim + wimboot) - xem src/pxe-boot/README.md
    copy_tree "$SRC_DIR/src/pxe-boot" "$INSTALL_DIR/pxe-boot"
    
    # Giu lai rule IF/THEN cu neu co
    if [[ -f "$INSTALL_DIR/nettools/ifthen-rules.json" ]]; then
        cp "$INSTALL_DIR/nettools/ifthen-rules.json" "$INSTALL_DIR/nettools.new/" 2>/dev/null || true
    fi
    rm -rf "$INSTALL_DIR/nettools"
    mv "$INSTALL_DIR/nettools.new" "$INSTALL_DIR/nettools"
    
    install -m 644 "$SRC_DIR/src/app.py" "$INSTALL_DIR/app.py"
    install -m 644 "$SRC_DIR/VERSION"    "$INSTALL_DIR/VERSION"
    # Chi chep FILE. Neu gap thu muc (vd __pycache__ do Python sinh ra khi
    # chay thu script), `install` bao loi va `set -e` lam dung ca ban cai -
    # da tung xay ra that.
    for f in "$SRC_DIR"/src/scripts/*; do
        [[ -f "$f" ]] || continue
        install -m 755 "$f" "$INSTALL_DIR/scripts/$(basename "$f")"
    done
    [[ -f "$SRC_DIR/uninstall.sh" ]] && install -m 755 "$SRC_DIR/uninstall.sh" "$INSTALL_DIR/uninstall.sh"
    # Cong cu cai them (cai-winrm.sh, cai-vnc.sh) - giao dien Quan ly may tram nhac duong dan /opt/console-pi/tools/
    mkdir -p "$INSTALL_DIR/tools"
    for f in "$SRC_DIR"/tools/cai-*.sh "$SRC_DIR"/tools/go-*.sh; do
        [[ -f "$f" ]] && install -m 755 "$f" "$INSTALL_DIR/tools/$(basename "$f")"
    done
    # Ban va Uptime Kuma (Giam sat): cai-uptime-kuma.sh doc tu tools/kuma-ban-va/ canh no
    if [[ -d "$SRC_DIR/tools/kuma-ban-va" ]]; then
        rm -rf "$INSTALL_DIR/tools/kuma-ban-va"; cp -r "$SRC_DIR/tools/kuma-ban-va" "$INSTALL_DIR/tools/kuma-ban-va"
    fi
    
    find "$INSTALL_DIR" -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
    
    # Khong de file nao trong /opt/console-pi cho phep nguoi khac ghi - ai co
    # shell tren may deu sua duoc noi dung dashboard hien ra.
    find "$INSTALL_DIR" -perm -o+w -not -type l -exec chmod o-w {} + 2>/dev/null || true
    chown -R "$MAIN_USER:$MAIN_USER" "$INSTALL_DIR/nettools" "$INSTALL_DIR/ui" "$INSTALL_DIR/captures" 2>/dev/null || true
    ok "Da chep ma nguon"
fi

# ------------------------------------------------- 5. File cau hinh he thong
say "Cau hinh he thong"

# --- systemd-networkd: giu IP tinh cua AP khong bi xoa ---
mkdir -p /etc/systemd/network
if [[ ! -f /etc/systemd/network/12-wlan0.network ]] || \
   ! grep -q "KeepConfiguration=static" /etc/systemd/network/12-wlan0.network 2>/dev/null || \
   ! grep -q "^DNS=" /etc/systemd/network/12-wlan0.network 2>/dev/null; then
    cat > /etc/systemd/network/12-wlan0.network <<'EOF'
[Match]
Name=wlan0

[Network]
DHCP=ipv4
# DNS DU PHONG - LOI THAT DA GAP (fail o cong ty):
# May chu DNS do DHCP cap chi ton tai TRONG MANG DO. Khi mang mang Pi sang
# noi khac (vd hotspot 4G/5G tu dien thoai o cong ty), DNS cu khong con lien
# lac duoc nua -> khong phan giai duoc ten mien nao -> cloudflared khong tim
# duoc "region1.v2.argotunnel.com" -> DUONG HAM TU XA CHET. Log that:
# 'Failed to refresh DNS local resolver error="lookup
#  region1.v2.argotunnel.com: i/o timeout"'.
#
# Hai dong duoi day la DU PHONG, dung SAU DNS cua DHCP (khong thay the):
# mang nao co DNS rieng hoat dong thi van uu tien dung DNS do (de phan giai
# duoc ten may noi bo), chet moi rot sang DNS cong cong.
DNS=1.1.1.1
DNS=8.8.8.8
# KHONG xoa IP "la" (vd 192.168.50.1 cua AP do script tu gan) khi reconfigure.
# Thieu dong nay: bat AP xong bi systemd-networkd am tham xoa mat IP.
#
# Phai la 'static', KHONG duoc dung 'yes':
#   yes -> networkd coi lease DHCP la "critical". Sau khi IP wlan0 bi xoa
#          (nut Ngat WiFi, hoac wifi-fallback chuyen che do), networkd tu choi
#          xin lai IP: "DHCPv4 connection considered critical, ignoring request
#          to reconfigure it". WiFi ket noi duoc nhung KHONG BAO GIO co IP,
#          phai restart systemd-networkd moi song. Da gap that.
#   static -> van giu IP tinh cua AP, nhung lease DHCP thi khong bi khoa.
KeepConfiguration=static
EOF
    ok "Da tao 12-wlan0.network (KeepConfiguration=static)"
else
    ok "12-wlan0.network da dung"
fi

# --- hostapd (AP ConsolePi) ---
if [[ ! -f /etc/hostapd/hostapd.conf ]]; then
    mkdir -p /etc/hostapd
    AP_PASS="$(head -c 9 /dev/urandom | base64 | tr -d '/+=' | head -c 12)"
    cat > /etc/hostapd/hostapd.conf <<EOF
interface=wlan0
ssid=ConsolePi
hw_mode=g
channel=7
wpa=2
wpa_passphrase=${AP_PASS}
wpa_key_mgmt=WPA-PSK
wpa_pairwise=CCMP
EOF
    chmod 600 /etc/hostapd/hostapd.conf
    ok "Da tao hostapd.conf - SSID: ConsolePi, mat khau: ${AP_PASS}"
    echo -e "  ${Y}>>> GHI LAI MAT KHAU AP NAY: ${AP_PASS}${N}"
else
    # Ban cu dung TKIP -> macOS/iOS bao "Weak Security", sua sang CCMP
    if grep -q "^wpa_pairwise=TKIP" /etc/hostapd/hostapd.conf; then
        sed -i 's/^wpa_pairwise=TKIP/wpa_pairwise=CCMP/' /etc/hostapd/hostapd.conf
        ok "Da doi hostapd tu TKIP sang CCMP (tuong thich macOS/iOS)"
    fi
    ok "Giu nguyen hostapd.conf hien co"
fi
systemctl unmask hostapd 2>/dev/null || true
systemctl disable hostapd 2>/dev/null || true   # script wifi-fallback tu bat khi can

# --- dnsmasq cho AP ---
if ! grep -q "192.168.50" /etc/dnsmasq.conf 2>/dev/null; then
    cat > /etc/dnsmasq.conf <<'EOF'
interface=wlan0
dhcp-range=192.168.50.10,192.168.50.50,255.255.255.0,24h
bind-interfaces
EOF
    ok "Da tao dnsmasq.conf cho AP"
else
    grep -q "^bind-interfaces" /etc/dnsmasq.conf || echo "bind-interfaces" >> /etc/dnsmasq.conf
    ok "Giu nguyen dnsmasq.conf"
fi
systemctl disable dnsmasq 2>/dev/null || true

# --- dnsmasq rieng cho Bluetooth PAN ---
cat > /etc/dnsmasq-bt.conf <<'EOF'
interface=pan0
bind-interfaces
except-interface=lo
dhcp-range=192.168.60.10,192.168.60.50,255.255.255.0,24h
dhcp-option=3,192.168.60.1
dhcp-option=6,192.168.60.1
pid-file=/run/dnsmasq-bt.pid
EOF
ok "Da cau hinh dnsmasq cho Bluetooth PAN"

# --- wpa_supplicant: file WiFi da luu ---
mkdir -p /etc/wpa_supplicant
if [[ ! -f /etc/wpa_supplicant/wpa_supplicant-wlan0.conf ]]; then
    cat > /etc/wpa_supplicant/wpa_supplicant-wlan0.conf <<'EOF'
ctrl_interface=/var/run/wpa_supplicant
update_config=1
country=VN
EOF
    ok "Da tao file WiFi rong"
else
    ok "GIU NGUYEN danh sach WiFi da luu"
fi

# Sua quyen o MOI lan cai, khong chi luc tao moi. Cac file nay chua mat khau
# WiFi va mat khau AP dang chu thuong; mac dinh cua he thong la 644 = bat ky
# tai khoan nao tren may cung doc duoc. Da gap tren chinh may nay.
chmod 600 /etc/wpa_supplicant/wpa_supplicant-wlan0.conf 2>/dev/null || true
chmod 600 /etc/hostapd/hostapd.conf 2>/dev/null || true
# Service wpa_supplicant he thong tranh quyen dieu khien wlan0 -> phai chan
# Mask ban wpa_supplicant "toan cuc" (dung chung cho moi interface, do
# NetworkManager dieu khien) de no khong tranh card WiFi voi hostapd.
systemctl mask wpa_supplicant 2>/dev/null || true

# ...nhung PHAI bat ban theo-interface thay the, neu khong sau khi reboot
# KHONG CO GI khoi dong wpa_supplicant va WiFi khong bao gio len.
# Truoc day may van chay duoc chi vi tien trinh tu lan boot cu con song;
# reboot mot phat la mat WiFi. Da kiem chung.
systemctl unmask wpa_supplicant@wlan0 2>/dev/null || true

# --- Bluetooth: ten thiet bi + tu bat ---
mkdir -p /etc/bluetooth
# Kiem tra TAT CA khoa can co, khong chi AutoEnable. Neu chi kiem tra 1 khoa
# thi ban nang cap them khoa moi se bi bo qua im lang (da gap voi ReconnectUUIDs).
if ! grep -q "^ReconnectUUIDs" /etc/bluetooth/main.conf 2>/dev/null \
   || ! grep -q "^AutoEnable" /etc/bluetooth/main.conf 2>/dev/null \
   || ! grep -q "^Class" /etc/bluetooth/main.conf 2>/dev/null; then
    python3 - <<'PY'
import re
p = "/etc/bluetooth/main.conf"
try:
    s = open(p).read()
except FileNotFoundError:
    s = "[General]\n\n[Policy]\n"
def setkv(sec, key, val, s):
    m = re.search(rf"(\[{sec}\]\n)", s)
    if not m:
        return s + f"\n[{sec}]\n{key} = {val}\n"
    i = m.end()
    end = s.find("\n[", i)
    end = len(s) if end == -1 else end
    blk = s[i:end]
    kp = re.compile(rf"^{key}\s*=.*$", re.M)
    blk = kp.sub(f"{key} = {val}", blk) if kp.search(blk) else f"{key} = {val}\n" + blk
    return s[:i] + blk + s[end:]
for sec, k, v in [("General","DiscoverableTimeout","0"),
                  ("General","PairableTimeout","0"),
                  # Khai bao Pi la MAY TINH (major class 0x01).
                  # LOI THAT DA GAP: khong dat khoa nay thi BlueZ tu sinh
                  # class 0x420000 - major class = 0x00 (khong ro loai). Nhieu
                  # ban phim Bluetooth chi chiu ghep voi host tu khai la may
                  # tinh, thay "khong ro loai" la bo qua. Da do tren may that:
                  # dat xong class thanh 0x420100 (major = Computer) ma VAN
                  # giu nguyen bit Networking nen Bluetooth PAN khong he anh
                  # huong (pan0 van giu 192.168.60.1).
                  ("General","Class","0x000100"),
                  ("Policy","AutoEnable","true"),
                  # Kich ban 3: thiet bi DA ghep cap bat len la noi lai ngay,
                  # khong phai vao dashboard bam nut. BlueZ chi tu noi lai khi
                  # duoc liet ke o day: HID (ban phim/chuot) va PAN (mang).
                  ("Policy","ReconnectUUIDs",
                   "00001124-0000-1000-8000-00805f9b34fb,"
                   "00001116-0000-1000-8000-00805f9b34fb,"
                   "00001115-0000-1000-8000-00805f9b34fb"),
                  ("Policy","ReconnectAttempts","7"),
                  ("Policy","ReconnectIntervals","1,2,4,8,16,32,64")]:
    s = setkv(sec, k, v, s)
open(p, "w").write(s)
PY
    ok "Da cau hinh Bluetooth (luon ghep cap duoc)"
fi
grep -q "PRETTY_HOSTNAME=ConsolePi" /etc/machine-info 2>/dev/null || \
    echo "PRETTY_HOSTNAME=ConsolePi" > /etc/machine-info

# --- Tu nhan moi loai cap console + tat tiet kiem dien WiFi ---
for r in 99-consolepi-serial.rules 99-consolepi-wifi.rules; do
    if [[ -f "$SRC_DIR/config/$r" ]]; then
        install -m 644 "$SRC_DIR/config/$r" "/etc/udev/rules.d/$r"
    fi
done
udevadm control --reload-rules 2>/dev/null || true
ok "Da cai quy tac tu nhan cap console va tat tiet kiem dien WiFi"

# Tat tiet kiem dien ngay (khong doi cam lai card)
for w in /sys/class/net/wlan*; do
    [[ -e "$w" ]] && iw dev "$(basename "$w")" set power_save off 2>/dev/null || true
done

# --- Cam ung khi man hinh xoay ---
# cage/wlroots KHONG tu xoay toa do cam ung theo huong man hinh, nen phai
# hieu chinh o tang libinput cho khop. Neu lech: cham khong trung nut,
# vuot nguoc chieu.
#
# QUAN TRONG: chi ghi de file ma tran khi THAT SU biet huong man hinh.
# Ban truoc cua script nay doc config.json, thay trong thi mac dinh "normal"
# roi ghi de mat ma tran dang dung dung -> lam hong cam ung. Gio uu tien doc
# huong THUC TE tu man hinh dang chay, chi dung config lam phuong an du phong.
if [[ "$WANT_SCREEN" == "yes" ]]; then
    LIVE_ROT=""
    if command -v wlr-randr >/dev/null 2>&1; then
        LIVE_ROT="$(sudo -n -u "$MAIN_USER" env WAYLAND_DISPLAY=wayland-0 \
            XDG_RUNTIME_DIR="/run/user/$(id -u "$MAIN_USER")" wlr-randr 2>/dev/null \
            | awk '/[Tt]ransform:/ {print $2; exit}' || true)"
    fi
    CFG_ROT="$(python3 -c "
import json
import sys
try: print(json.load(open(sys.argv[1])).get('screen_rotation',''))
except Exception: print('')
" "$CS_FILE_CONFIG" 2>/dev/null || echo '')"

    ROT="${LIVE_ROT:-$CFG_ROT}"

    if [[ -n "$ROT" ]]; then
        case "$ROT" in
            90)  MTX="0 -1 1 1 0 0" ;;
            180) MTX="-1 0 1 0 -1 1" ;;
            270) MTX="0 1 0 -1 0 1" ;;
            *)   MTX="1 0 0 0 1 0" ;;
        esac
        cat > /etc/udev/rules.d/99-consolepi-touch.rules <<EOF
# Console Pi - hieu chinh toa do cam ung cho huong man hinh: $ROT
# cage/wlroots khong tu xoay toa do cam ung nen phai chinh o day.
ENV{ID_INPUT_TOUCHSCREEN}=="1", ENV{LIBINPUT_CALIBRATION_MATRIX}="$MTX"
EOF
        udevadm control --reload-rules 2>/dev/null || true
        udevadm trigger --subsystem-match=input --action=change 2>/dev/null || true
        ok "Cam ung hieu chinh cho huong man hinh: $ROT"

        # File rieng cho kiosk-start.sh (chay quyen user, khong doc duoc
        # config.json vi file do chmod 600 thuoc root)
        mkdir -p "$(dirname "$CS_FILE_XOAY")"
        echo "$ROT" > "$CS_FILE_XOAY"
        chmod 644 "$CS_FILE_XOAY"

        # Ghi them vao config de giao dien Cai dat hien dung trang thai
        python3 - "$ROT" "$CS_FILE_CONFIG" <<'PY' 2>/dev/null || true
import json, os, sys
p = sys.argv[2]
try: cfg = json.load(open(p))
except Exception: cfg = {}
cfg["screen_rotation"] = sys.argv[1]
old = os.umask(0o077)
try: json.dump(cfg, open(p, "w"), indent=2)
finally: os.umask(old)
PY
    else
        ok "Chua ro huong man hinh - khong dung toi ma tran cam ung dang co"
    fi
fi

# --- nginx: cong trung gian cho tat ca ---
# Truoc day terminal chay o cong rieng va tu bao ve bang mat khau HTTP co ban,
# nhung trinh duyet CAM iframe khac origin hien hop thoai nhap mat khau nen
# khung terminal luon loi. Gio moi thu qua nginx cong 80: cung origin, va
# terminal dung luon phien dang nhap cua dashboard.
if [[ -f "$SRC_DIR/config/nginx-console-pi.conf" ]]; then
    install -m 644 "$SRC_DIR/config/nginx-console-pi.conf" \
            /etc/nginx/sites-available/console-pi.conf
    # Mau cau hinh viet theo bo cuc MOI; bo cuc cu thi doi ve duong dan thuc te
    sed -i "s#/var/lib/console-system/deploy#$CS_DEPLOY#g" /etc/nginx/sites-available/console-pi.conf
    ln -sf /etc/nginx/sites-available/console-pi.conf \
           /etc/nginx/sites-enabled/console-pi.conf
    rm -f /etc/nginx/sites-enabled/default
    # 2.0.16 Giam sat (Uptime Kuma) nam trong Console duoi /giam-sat/app/: don conf cong rieng cua ban thu chang 1 (neu con) truoc khi thu nginx; conf moi do Console tu ghi khi admin bat
    rm -f /etc/nginx/conf.d/console-pi-giamsat.conf
    if nginx -t >/dev/null 2>&1; then
        ok "Cau hinh nginx hop le"
    else
        warn "Cau hinh nginx co loi - chay 'sudo nginx -t' de xem"
    fi
    # Thu vien WinRM (pypsrp) cho Trien khai phan mem / Quan ly may tram - venv rieng, can Internet; loi thi bo qua
    if [[ -x "$INSTALL_DIR/tools/cai-winrm.sh" && ! -x /opt/console-pi-venv/winrm/bin/python3 ]]; then
        bash "$INSTALL_DIR/tools/cai-winrm.sh" >/dev/null 2>&1 \
            && ok "Thu vien WinRM san sang" || warn "Chua cai duoc thu vien WinRM (can Internet) - chay: sudo bash $INSTALL_DIR/tools/cai-winrm.sh"
    fi
    # Cong mTLS 8443 cho agent Quan ly may tram: tao CA rieng + chung chi may chu, them /etc/nginx/conf.d/console-pi-agent-tls.conf (loi thi bo qua, khong chan cai dat)
    if [[ -x "$INSTALL_DIR/tools/cai-agent-tls.sh" ]]; then
        CONSOLE_PI_DIR="$INSTALL_DIR" bash "$INSTALL_DIR/tools/cai-agent-tls.sh" >/dev/null 2>&1 \
            && ok "Cong mTLS 8443 cho agent san sang" || warn "Chua bat duoc cong mTLS cho agent - bat sau o Quan ly may tram, Quan tri, Agent"
    fi
    # HTTPS cong 443 cho giao dien web (CA web rieng, xem core/web_tls.py). Loi thi bo qua: nginx van chay cong 80.
    if [[ -x "$INSTALL_DIR/tools/cai-web-tls.sh" ]]; then
        CONSOLE_PI_DIR="$INSTALL_DIR" bash "$INSTALL_DIR/tools/cai-web-tls.sh" >/dev/null 2>&1 \
            && ok "HTTPS cong 443 san sang (tai CA o trang /cai-ca)" || warn "Chua bat duoc HTTPS cong 443 - cong 80 van chay; thu lai: sudo bash $INSTALL_DIR/tools/cai-web-tls.sh"
    fi
fi

# --- ssh client: cho phep ket noi toi thiet bi mang cu ---
# OpenSSH ban moi bo mac dinh KEX/host-key/cipher dua tren SHA-1 - hau het
# switch/router doi cu (chinh la thu Console Pi dung de chan doan) chi ho
# tro dung nhung thuat toan cu do. Khong co file nay thi SSH toi thiet bi
# cu bao thang "no matching key exchange method found", khong ket noi duoc
# gi ca - da gap that tren chinh thiet bi cua nguoi dung.
if [[ -f "$SRC_DIR/config/ssh_config-legacy-devices.conf" ]]; then
    install -m 644 "$SRC_DIR/config/ssh_config-legacy-devices.conf" \
            /etc/ssh/ssh_config.d/consolepi-legacy-devices.conf
    ok "Da cho phep SSH client ket noi thiet bi mang cu (KEX/cipher SHA-1)"
fi

# --- NetworkManager: DNS du phong luon co, bat ke giao dien nao dang chay ---
# LOI THAT DA GAP: rut day mang (eth0), chi con WiFi (wlan0, do systemd-
# networkd quan ly rieng) thi /etc/resolv.conf BI XOA TRANG - NetworkManager
# chi biet DNS cua eth0, khong biet gi ve wlan0. Khong phan giai duoc ten
# mien nao ca -> Cloudflare Tunnel chet ("Temporary failure in name
# resolution"). Xem chi tiet trong chinh file cau hinh duoc cai o day.
if [[ -f "$SRC_DIR/config/NetworkManager-dns-fallback.conf" ]]; then
    mkdir -p /etc/NetworkManager/conf.d
    install -m 644 "$SRC_DIR/config/NetworkManager-dns-fallback.conf" \
            /etc/NetworkManager/conf.d/99-consolepi-dns-fallback.conf
    ok "Da them DNS du phong (1.1.1.1, 8.8.8.8) - luon phan giai duoc ten mien du mat DNS noi bo"
fi

# --- logrotate: khong de nhat ky lam day the nho ---
# Pi dung ngoai hien truong nhieu thang lien, cac file nhat ky tu ghi them
# mai. Da do that: console-pi-fallback.log ghi 1 dong moi 2 phut, sau vai
# thang co the len hang tram MB. Day the la mot trong nhung nguyen nhan
# hong Pi pho bien nhat va rat kho chan doan khi dang o hien truong.
if [[ -f "$SRC_DIR/config/logrotate-console-pi" ]]; then
    install -m 644 "$SRC_DIR/config/logrotate-console-pi" \
            /etc/logrotate.d/console-pi
    ok "Da bat xoay vong nhat ky (giu 7 ngay, khong lo day the nho)"
fi

# --- journald: nhat ky he thong chi giu 7 ngay ---
# Mac dinh systemd-journald khong dam bao thoi gian giu lai (chi gioi han
# theo dung luong). Can ep ro MaxRetentionSec de cac su co xay ra ngoai
# hien truong (khong SSH vao duoc luc do) van con xem lai duoc khi ve nha.
if [[ -f "$SRC_DIR/config/journald-console-pi.conf" ]]; then
    mkdir -p /etc/systemd/journald.conf.d
    install -m 644 "$SRC_DIR/config/journald-console-pi.conf" \
            /etc/systemd/journald.conf.d/60-console-pi.conf
    systemctl restart systemd-journald
    # LOI THAT DA GAP: Raspberry Pi OS co san 1 drop-in rieng
    # (40-rpi-volatile-storage.conf) ep Storage=volatile (journal chi nam
    # trong RAM o /run, MAT SACH khi tat may) - de tiet kiem the SD. File
    # 60-console-pi.conf o tren DA ghi de dung Storage=persistent (60 sau
    # 40 nen thang), nhung journald KHONG tu chuyen journal dang co tu
    # /run sang /var/log/journal chi bang restart - phai goi flush ro rang,
    # neu khong phai doi den lan reboot ke tiep moi that su ghi vao dia.
    journalctl --flush 2>/dev/null || true
    ok "Nhat ky he thong (journal) giu 7 ngay, ghi xuong dia ngay"
fi

# --- nginx: nhat ky truy cap/loi cung chi giu 7 ngay (dong bo voi moi
# nhat ky khac cua Console System). Chap ca so cu 14 (mac dinh Debian) lan
# 60 (ban Console Pi cu) de may nang cap cung ve 7.
if [[ -f /etc/logrotate.d/nginx ]]; then
    sed -i -E 's/^([[:space:]]*)rotate [0-9]+/\1rotate 7/' /etc/logrotate.d/nginx
    ok "Nhat ky nginx giu 7 ngay"
fi


# --- lldpd: bat tuong thich CDP (switch Cisco) ---
if [[ -f /etc/default/lldpd ]] && ! grep -q '^DAEMON_ARGS=".*-c' /etc/default/lldpd; then
    sed -i 's/^#*DAEMON_ARGS=.*/DAEMON_ARGS="-c"/' /etc/default/lldpd
    ok "Da bat CDP cho lldpd"
fi

# --- Samba: kho trien khai Windows qua PXE (tinh nang Deployment OS) ---
#
# Chi 1 tai khoan he thong RIENG "consolepi-deploy" (nologin, khong dang
# nhap SSH/local duoc) dung de Windows Setup tu xac thuc khi tu no mo
# phien SMB doc file - xem chi tiet ly do trong config/smb.conf va
# ui/unattend.py.
#
# MAT KHAU: KHONG BAO GIO viet cung trong code/file cau hinh (repo nay la
# PUBLIC tren GitHub) - tu sinh ngau nhien 1 lan duy nhat, luu vao
# $CS_KHOA_SAMBA (bo cuc moi: secrets/samba-deploy.key; cu: /var/lib/console-pi/samba-deploy.key; quyen 600, chi root doc duoc), giu
# nguyen qua cac lan chay lai install.sh sau nay (khong sinh lai neu da
# co). ui/unattend.py doc dung file nay luc sinh unattend.xml.
if [[ -f "$SRC_DIR/config/smb.conf" ]]; then
    # Bao cao "Do o dia" (share [cs-o-dia] ghi boi consolepi-deploy - xem config/smb.conf)
    mkdir -p "$DATA_DIR/o-dia"       # chown sau khi tao user consolepi-deploy (ben duoi)
    # Ket qua WinPE cho trang "Lich su cai dat" (share [cs-lich-su])
    mkdir -p "$DATA_DIR/lich-su-bao"
    install -m 644 "$SRC_DIR/config/smb.conf" /etc/samba/smb.conf
    # Duong dan cac share theo bo cuc dang dung (mau viet theo bo cuc moi)
    sed -i -e "s#/var/lib/console-system/deploy#$CS_DEPLOY#g" \
           -e "s#/var/lib/console-system/data/o-dia#$DATA_DIR/o-dia#g" \
           -e "s#/var/lib/console-system/data/lich-su-bao#$DATA_DIR/lich-su-bao#g" \
           -e "s#/var/lib/console-system/secrets/samba-deploy.key#$CS_KHOA_SAMBA#g" /etc/samba/smb.conf
    if testparm -s >/dev/null 2>&1; then
        ok "Cau hinh Samba hop le"
    else
        warn "Cau hinh Samba co loi - chay 'sudo testparm' de xem"
    fi

    id consolepi-deploy >/dev/null 2>&1 || \
        useradd --system --no-create-home --shell /usr/sbin/nologin consolepi-deploy
    # Thu muc nhan bao cao tu WinPE (share ghi duoc [cs-o-dia], [cs-lich-su]) thuoc consolepi-deploy
    chown consolepi-deploy:consolepi-deploy "$DATA_DIR/o-dia" "$DATA_DIR/lich-su-bao"
    KHOA_SAMBA="$CS_KHOA_SAMBA"
    if [[ ! -s "$KHOA_SAMBA" ]]; then
        MAT_KHAU_MOI=$(tr -dc 'A-Za-z0-9' </dev/urandom 2>/dev/null | head -c 24 || true)
        [[ ${#MAT_KHAU_MOI} -eq 24 ]] || die "Khong sinh duoc mat khau Samba"
        old_umask=$(umask); umask 077
        printf '%s' "$MAT_KHAU_MOI" > "$KHOA_SAMBA"
        umask "$old_umask"
        printf '%s\n%s\n' "$MAT_KHAU_MOI" "$MAT_KHAU_MOI" | smbpasswd -s -a consolepi-deploy >/dev/null
        smbpasswd -e consolepi-deploy >/dev/null
        ok "Da tao tai khoan Samba rieng cho PXE deploy (mat khau tu sinh, luu tai $KHOA_SAMBA)"
    else
        # File khoa da co tu truoc (vd cai lai install.sh tren Pi cu) -
        # dam bao dong bo lai voi CSDL Samba, phong truong hop CSDL bi
        # xoa/hong nhung file khoa van con.
        printf '%s\n%s\n' "$(cat "$KHOA_SAMBA")" "$(cat "$KHOA_SAMBA")" | \
            smbpasswd -s -a consolepi-deploy >/dev/null 2>&1 || true
        smbpasswd -e consolepi-deploy >/dev/null 2>&1 || true
        ok "Tai khoan Samba PXE deploy da co san, giu nguyen mat khau cu"
    fi
fi

# ------------------------------------------------- 6. Dich vu systemd
say "Cai dat dich vu"

# 2.0: dich vu doi ten console-pi-* -> console-system-* (ten cu van dung duoc nho Alias=). May dang chay ban cu:
# dung + go dich vu ten cu (file that) truoc, de unit ten moi (cung Alias ten cu) cai duoc va khong tranh cong.
for u in dashboard kiosk-helper kiosk selftest term-local term-phien term-ssh tftp tunnel ttyd@; do
    old="/etc/systemd/system/console-pi-$u.service"
    [[ "$u" == ttyd@ ]] && old="/etc/systemd/system/console-pi-ttyd@.service"
    if [[ -f "$old" && ! -L "$old" ]]; then
        if [[ "$u" == ttyd@ ]]; then
            for t in /dev/ttyUSB* /dev/ttyACM*; do [[ -e "$t" ]] && systemctl disable --now "console-pi-ttyd@$(basename "$t")" >/dev/null 2>&1 || true; done
        else
            systemctl disable --now "console-pi-$u" >/dev/null 2>&1 || true
        fi
        [[ -d "${old%.service}.service.d" && ! -e "/etc/systemd/system/console-system-$u.service.d" ]] && \
            mv "${old%.service}.service.d" "/etc/systemd/system/console-system-$u.service.d"
        rm -f "$old"
        ok "Da chuyen ten dich vu console-pi-$u -> console-system-$u"
    fi
done
systemctl daemon-reload

for f in "$SRC_DIR"/systemd/*.service "$SRC_DIR"/systemd/*.timer; do
    [[ -e "$f" ]] || continue
    base="$(basename "$f")"
    # Kiosk va nut noi Ve Dashboard cua no chi cai khi co man hinh
    if [[ ( "$base" == "console-system-kiosk.service" || "$base" == "console-system-kiosk-helper.service" ) \
          && "$WANT_SCREEN" != "yes" ]]; then
        continue
    fi
    install -m 644 "$f" "/etc/systemd/system/$base"
    # Mau don vi viet theo bo cuc MOI; bo cuc cu thi doi ve duong dan thuc te
    sed -i "s#/var/lib/console-system/data/#$CS_DATA/#g" "/etc/systemd/system/$base"
done

# Service kiosk (va nut noi Ve Dashboard chay cung tai khoan) chay duoi tai
# khoan chinh, khong hardcode "administrator"
if [[ "$WANT_SCREEN" == "yes" && -f /etc/systemd/system/console-system-kiosk.service ]]; then
    UID_MAIN="$(id -u "$MAIN_USER")"
    sed -i "s/^User=.*/User=$MAIN_USER/; s/^Group=.*/Group=$MAIN_USER/; \
            s|XDG_RUNTIME_DIR=/run/user/[0-9]*|XDG_RUNTIME_DIR=/run/user/$UID_MAIN|" \
        /etc/systemd/system/console-system-kiosk.service
    [[ -f /etc/systemd/system/console-system-kiosk-helper.service ]] && \
        sed -i "s/^User=.*/User=$MAIN_USER/; s/^Group=.*/Group=$MAIN_USER/" \
            /etc/systemd/system/console-system-kiosk-helper.service
fi

systemctl daemon-reload

# Thu tu quan trong: dashboard phai khoi dong lai TRUOC nginx.
# Ban cu cua dashboard lang nghe 0.0.0.0:80, ban moi chuyen sang
# 127.0.0.1:5000 - neu bat nginx truoc thi cong 80 con bi giu, nginx chet.
# 2.0.8 (V1-1): danh sach don vi bat/go lay tu MANIFEST config/hethong.json (cung nguon voi OTA/console-system-apply). Danh sach cung duoi day la DU PHONG
# neu khong doc duoc manifest (tests/test_v208_hethong.py bat buoc hai ben y het nhau).
ENABLE_LIST=( console-system-dashboard console-system-term-local console-system-term-phien
              bt-pan0 dnsmasq-bt bt-agent bt-nap
              wifi-fallback.timer lldpd bluetooth avahi-daemon nginx
              wpa_supplicant@wlan0 console-system-selftest console-system-nang-cap-phuc-hoi )
KIOSK_LIST=( console-system-kiosk console-system-kiosk-helper )
GO_LIST=( console-system-term-ssh )     # du phong: R2 (2.0.8) go terminal SSH kieu cu (shell root dung chung)
HETHONG_JSON="$SRC_DIR/config/hethong.json"
_hdoc() { python3 "$SRC_DIR/src/scripts/hethong-doc.py" "$HETHONG_JSON" "$1" 2>/dev/null; }
if _hl_out="$(_hdoc bat)" && _hk_out="$(_hdoc bat-man-hinh)" && _hg_out="$(_hdoc go)" && [[ -n "$_hl_out" ]]; then
    mapfile -t ENABLE_LIST <<< "$_hl_out"
    mapfile -t KIOSK_LIST <<< "$_hk_out"
    GO_LIST=(); [[ -n "$_hg_out" ]] && mapfile -t GO_LIST <<< "$_hg_out"
    [[ -n "$_hk_out" ]] || KIOSK_LIST=()
else
    warn "Khong doc duoc manifest he thong (hoac co ten khong hop le), dung danh sach du phong trong install.sh"
fi
[[ "$WANT_SCREEN" == "yes" ]] && ENABLE_LIST+=( "${KIOSK_LIST[@]}" )
for u in "${GO_LIST[@]}"; do
    [[ "$u" =~ ^[A-Za-z0-9@][A-Za-z0-9@._-]*$ && "$u" != *..* ]] || { warn "Bo qua ten don vi khong hop le trong manifest: $u"; continue; }
    systemctl disable --now "$u" >/dev/null 2>&1 || true
    case "$u" in *.service|*.timer) rm -f "/etc/systemd/system/$u" ;; *) rm -f "/etc/systemd/system/$u.service" ;; esac
done

for s in "${ENABLE_LIST[@]}"; do
    systemctl enable "$s" >/dev/null 2>&1 || warn "Khong bat duoc $s"
done

# ttyd cho tung cong serial dang cam (template unit, tu bam theo udev)
# Ca hai ho thiet bi: ttyUSB (FTDI/Prolific/CH340) va ttyACM (cap Cisco USB
# console, cac thiet bi CDC-ACM). Chi quet ttyUSB* la bo sot dung cai cap
# micro-USB cua Cisco.
for dev in /dev/ttyUSB* /dev/ttyACM*; do
    [[ -e "$dev" ]] || continue
    systemctl enable "console-system-ttyd@$(basename "$dev")" >/dev/null 2>&1 || true
done

ok "Da bat ${#ENABLE_LIST[@]} dich vu"

# ------------------------------------------------- 7. Khoi dong
say "Khoi dong dich vu"
for s in "${ENABLE_LIST[@]}"; do
    systemctl restart "$s" >/dev/null 2>&1 || warn "Khong khoi dong duoc $s"
done
for dev in /dev/ttyUSB*; do
    [[ -e "$dev" ]] || continue
    systemctl restart "console-system-ttyd@$(basename "$dev")" >/dev/null 2>&1 || true
done
sleep 3

# ------------------------------------------------- 8. Kiem tra
# Cai dat co khoi dong lai wpa_supplicant@wlan0. Sau khi restart, card
# associate lai nhung systemd-networkd KHONG tu xin DHCP - phai goi
# `networkctl reconfigure` sau khi associate xong. Thieu buoc nay thi cai xong
# WiFi mat IP toi 2 phut (den luot wifi-fallback ke tiep) - rat de tuong la
# ban cai lam hong mang.
if ip link show wlan0 >/dev/null 2>&1 && ! systemctl is-active --quiet hostapd; then
    for _ in $(seq 1 20); do
        sleep 1
        wpa_cli -i wlan0 status 2>/dev/null | grep -q "wpa_state=COMPLETED" && break
    done
    networkctl reconfigure wlan0 2>/dev/null || true
    for _ in $(seq 1 10); do
        sleep 1
        WIP=$(ip -4 -o addr show wlan0 2>/dev/null | awk '{print $4}' | head -1)
        [[ -n "$WIP" ]] && break
    done
    [[ -n "${WIP:-}" ]] && ok "WiFi da co IP tro lai: $WIP" \
                        || warn "WiFi chua co IP - wifi-fallback se xu ly trong 2 phut"
fi

say "Kiem tra sau cai dat"
FAIL=0
# Trong chroot (dung anh the nho Pi) dich vu khong chay that -> bo qua kiem tra
if systemd-detect-virt --chroot -q 2>/dev/null; then
    ok "Dang trong chroot - bo qua kiem tra dich vu (se chay o lan khoi dong dau)"
else
for s in nginx console-system-dashboard console-system-term-local console-system-term-phien; do
    if systemctl is-active --quiet "$s"; then
        ok "$s: dang chay"
    else
        warn "$s: CHUA CHAY - xem 'journalctl -u $s -n 30'"
        FAIL=$((FAIL+1))
    fi
done

if curl -fsS --max-time 5 -o /dev/null http://127.0.0.1/healthz 2>/dev/null; then
    ok "Dashboard phan hoi tot"
else
    warn "Dashboard chua phan hoi - xem 'journalctl -u console-system-dashboard -n 30'"
    FAIL=$((FAIL+1))
fi
fi  # het nhanh khong-chroot

# ------------------------------------------------- Ket thuc
IP_ETH="$(ip -4 -o addr show eth0 2>/dev/null | awk '{print $4}' | cut -d/ -f1 | head -1 || true)"
IP_WLAN="$(ip -4 -o addr show wlan0 2>/dev/null | awk '{print $4}' | cut -d/ -f1 | head -1 || true)"
HOSTN="$(hostname)"

echo
echo "╔══════════════════════════════════════════════╗"
if [[ $FAIL -eq 0 ]]; then
    echo -e "║   ${G}CAI DAT HOAN TAT${N}                           ║"
else
    echo -e "║   ${Y}CAI DAT XONG - CO $FAIL CANH BAO${N}              ║"
fi
echo "╚══════════════════════════════════════════════╝"
echo
echo "  Truy cap dashboard:"
[[ -n "$IP_ETH"  ]] && echo "    http://$IP_ETH        (day LAN)"
[[ -n "$IP_WLAN" ]] && echo "    http://$IP_WLAN        (WiFi)"
echo "    http://${HOSTN}.local"
[[ "$WANT_SCREEN" == "yes" ]] && echo "    Hoac xem truc tiep tren man hinh gan tren thiet bi"
echo
echo "  Dang nhap bang TAI KHOAN LINUX cua may nay (vi du: $MAIN_USER)"
echo
echo "  Tai lieu huong dan: mo dashboard -> tab 'Tai lieu'"
echo
