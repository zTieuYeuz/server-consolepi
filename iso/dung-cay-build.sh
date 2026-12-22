#!/bin/bash
# Console System - (c) 2026 zTieuYeuz. All rights reserved.
# ===================================================================
# Console System - dung lai CAY BUILD (live-build) tu repo
# ===================================================================
# VI SAO CO SCRIPT NAY (25/09/2026): may build cu (192.0.2.19) bi xoa
# mat. Cay /build/console-system* tren do tung duoc dung dan bang tay qua
# hang tram lenh scp - khong co cach nao dung lai ngoai viec do lai nhat ky.
# Tu nay REPO la nguon duy nhat: chay script nay tren may build (Debian 13
# x86_64) la co lai dung 2 cay nhu cu, roi chay dung-iso.sh trong tung cay.
#
#   sudo ./iso/dung-cay-build.sh            # dung ca 2 cay (amd64 + i386)
#   sudo ./iso/dung-cay-build.sh amd64      # chi ban 64-bit
#   sudo ./iso/dung-cay-build.sh i386       # chi ban 32-bit
#
# Chay lai bao nhieu lan cung duoc: moi lan XOA config/ cu va dung lai tu
# repo (giu cache/ de lan build sau khong phai tai lai goi).
set -e
REPO="$(cd "$(dirname "$0")/.." && pwd)"
I="$REPO/iso"
CHON="${1:-ca-hai}"

[ "$(id -u)" = 0 ] || { echo "Can chay bang root/sudo"; exit 1; }
[ -f "$REPO/src/app.py" ] || { echo "Khong thay repo o $REPO"; exit 1; }

dung_cay() {   # $1 = amd64 | i386
    local ARCH="$1" T C
    if [ "$ARCH" = amd64 ]; then T=/build/console-system; else T=/build/console-system-i386; fi
    C="$T/config"
    echo "=== dung $T ==="
    mkdir -p "$T"
    rm -rf "$C"
    mkdir -p "$C"/{hooks/live,package-lists,includes.installer,bootloaders/isolinux,bootloaders/syslinux_common}
    local R="$C/includes.chroot"

    # --- 1. Ma nguon ung dung -> /opt/console-pi (giong install.sh tren Pi)
    # 2.0 (A6): ma nam trong /opt/console-system/releases/<ban> (chi doc) + current + /opt/console-pi -> current (ten cu).
    # COPYRIGHT, .dau-an, driver-san sinh o thu muc tam STAGE roi mang vao ban (ban chi doc sau khi dung xong).
    # (tools/cai-*.sh cung nam trong ban: trang Quan ly may tram va lan khoi dong dau goi toi /opt/console-pi/tools/)
    local STAGE; STAGE="$(mktemp -d)"

    # --- 1b. Ban quyen + DAU AN ban build (27/09/2026, yeu cau cua tac gia).
    # COPYRIGHT hien ro; .dau-an la chu ky HMAC-SHA256 bang KHOA RIENG chi nam
    # tren may build (KHONG vao repo, KHONG vao ISO) - chi tac gia tao/xac minh
    # duoc (tools/kiem-dau-an.py --iso ... --khoa ...). Chua co khoa thi tu sinh
    # 1 lan va nhac sao luu - mat khoa la mat kha nang chung minh ban build cu.
    # (KHONG dat trong /usr/share/doc: hook 0200-thu-gon xoa sach thu muc do)
    printf 'Console System\n(c) 2026 zTieuYeuz. All rights reserved.\nPhat trien boi zTieuYeuz - https://console-docs.home-server.id.vn\n' \
        > "$STAGE/COPYRIGHT"
    local KHOA_DA=/root/.config/zt/dau-an.key
    if [ ! -s "$KHOA_DA" ]; then
        mkdir -p "$(dirname "$KHOA_DA")"; chmod 700 "$(dirname "$KHOA_DA")"
        head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' > "$KHOA_DA"; chmod 600 "$KHOA_DA"
        echo "!!! Da sinh KHOA DAU AN moi: $KHOA_DA - SAO LUU file nay (chung minh ban quyen)"
    fi
    local ND; ND="ConsoleSystem|$(tr -d ' \r\n' < "$REPO/VERSION")|$ARCH|$(date -u +%Y-%m-%dT%H:%MZ)|zTieuYeuz"
    local CK; CK="$(printf '%s' "$ND" | openssl dgst -sha256 -hmac "$(cat "$KHOA_DA")" -r | cut -d' ' -f1)"
    printf '{"noi_dung": "%s", "chu_ky": "%s"}\n' "$ND" "$CK" > "$STAGE/.dau-an"
    # Dia chi + khoa CHI GUI cua tab Gop y: ngoai git, thieu thi van dung ISO (Gop y tat)
    if [ -s /root/gopy-dich.json ]; then install -m 600 /root/gopy-dich.json "$STAGE/gopy-dich.json"; else echo "!!! Khong co /root/gopy-dich.json: Gop y se TAT trong ISO nay"; fi
    # Cloudflare Access Service Token (tuy chon) cho kho trung tam: chi co khi
    # chu kho dat file rieng tren may build - khong bao gio nam trong repo.
    if [ -s /root/.config/zt/cf-access.json ]; then
        # V7-2 (2.0.8): token dich vu KHONG duoc lot vao anh ISO phat hanh (ai co ISO cung lay duoc). Co tep tren may build -> DUNG build,
        # tru khi chu build chu dong cho phep (ISO NOI BO, khong phat hanh) bang CS_CHO_PHEP_NHUNG_TOKEN_CF=1.
        if [ "${CS_CHO_PHEP_NHUNG_TOKEN_CF:-}" != "1" ]; then
            echo "!!! DUNG BUILD: co /root/.config/zt/cf-access.json tren may build, se bi nhung vao ISO." >&2
            echo "!!! Di chuyen tep ra khoi may build, hoac dat CS_CHO_PHEP_NHUNG_TOKEN_CF=1 CHI cho ISO noi bo (khong phat hanh)." >&2
            exit 1
        fi
        echo "!!! CANH BAO: nhung cf-access.json vao ISO NOI BO (CS_CHO_PHEP_NHUNG_TOKEN_CF=1). KHONG phat hanh ISO nay." >&2
        mkdir -p "$R/var/lib/console-system/secrets"      # bo cuc moi 2.0 (hook 0100 khoi tao bo cuc, giu file nay)
        install -m 600 /root/.config/zt/cf-access.json "$R/var/lib/console-system/secrets/cf-access.json"
    fi

    # --- 1c. Driver VirtIO NHUNG SAN (30/09/2026, quản trị viên: "de san driver card mang, o cung").
    # Chi nhung goi giay phep cho phep phan phoi lai (VirtIO cua Red Hat, BSD-3-Clause). Lay tu
    # Microsoft Update Catalog theo url + sha256 trong src/ui/goi-driver.json (KHONG co file
    # nhi phan nao trong repo). Intel / VMware / Realtek khong nhung (giay phep khong cho).
    # Sai sha256 hoac khong tai duoc -> DUNG build, khong am tham ban ISO thieu driver.
    mkdir -p "$STAGE/driver-san" /var/cache/zt-driver-san
    python3 - "$REPO/src/ui/goi-driver.json" "$STAGE/driver-san" <<'PYEOF'
import hashlib, json, os, shutil, sys, urllib.request
ds, dich = sys.argv[1], sys.argv[2]
cache = "/var/cache/zt-driver-san"
for g in json.load(open(ds)):
    if not g["ma"].startswith("virtio_"):
        continue
    f = os.path.join(cache, g["ma"] + ".cab")
    def ok(p):
        return os.path.isfile(p) and hashlib.sha256(open(p, "rb").read()).hexdigest() == g["sha256"].lower()
    if not ok(f):
        urllib.request.urlretrieve(g["url"], f + ".tmp")
        os.replace(f + ".tmp", f)
    if not ok(f):
        sys.exit("DUNG BUILD: goi " + g["ma"] + " sai sha256 - khong nhung vao ISO")
    shutil.copy(f, os.path.join(dich, g["ma"] + ".cab"))
    print("driver san:", g["ma"], os.path.getsize(f), "byte, sha256 dung")
open(os.path.join(dich, "README.txt"), "w").write(
    "Driver VirtIO (NetKVM, viostor, vioscsi) cua Red Hat, Inc. - giay phep BSD-3-Clause, "
    "ky boi Microsoft (WHQL). Lay tu Microsoft Update Catalog, kiem sha256 luc build.\n"
    "Console System (c) 2026 zTieuYeuz chi nhung san de dung khi may khong co mang.\n")
PYEOF

    # --- 1d. Dung ban phat hanh (stdlib thuan, nap theo duong dan de khong keo ca goi ui/flask vao may build)
    python3 - "$REPO" "$R/opt/console-system" "$STAGE" <<'PYEOF'
import os, sys
repo, opt, stage = sys.argv[1:4]
sys.path.insert(0, os.path.join(repo, "src"))
from consolesystem.core import phathanh as P      # goi chuan (module chi dung stdlib; khong keo flask)
assert "flask" not in sys.modules, "phathanh khong duoc keo flask vao may build"
ten = P.tao_ban(repo, opt, mang_theo=stage)
P.chuyen_ban(opt, ten)
print("ban phat hanh:", ten)
PYEOF
    ln -sfn console-system/current "$R/opt/console-pi"       # lien ket TUONG DOI (so voi /opt): dung ca trong chroot lan tren may that
    rm -rf "$STAGE"

    # --- 2. Don vi systemd + cau hinh: hook 0100 cai tu day vao he thong
    local S="$R/usr/local/share/console-system"
    mkdir -p "$S/systemd" "$S/config"
    cp "$REPO"/systemd/* "$S/systemd/"
    cp "$REPO"/config/* "$S/config/"

    # --- 3. File rieng cua ban ISO (xem bang trong iso/README.md)
    mkdir -p "$R/etc/update-motd.d" "$R/usr/local/sbin" "$R/etc/systemd/system" \
             "$R/etc/ssh/sshd_config.d" "$R/etc/chromium/policies/managed" \
             "$R/etc/apt/apt.conf.d"
    echo "console-system" > "$R/etc/hostname"
    printf "127.0.0.1\tlocalhost\n127.0.1.1\tconsole-system\n" > "$R/etc/hosts"
    install -m 755 "$I/includes/update-motd.d/10-console-system" "$R/etc/update-motd.d/"
    install -m 755 "$I/includes/console-system-lan-dau"  "$R/usr/local/sbin/"
    install -m 755 "$I/includes/console-system-kiosk-ve" "$R/usr/local/sbin/"
    install -m 644 "$I/includes/console-system-lan-dau.service" "$R/etc/systemd/system/"
    install -m 644 "$I/includes/10-console-system.conf" "$R/etc/ssh/sshd_config.d/"
    # sshd khong chay o che do live (mat khau tai khoan live mac dinh cong khai) - xem noi dung tep
    for u in ssh.service.d ssh.socket.d; do
        install -d "$R/etc/systemd/system/$u"
        install -m 644 "$I/includes/ssh-khong-o-live.conf" "$R/etc/systemd/system/$u/"
    done
    install -m 644 "$I/includes/chromium-policies/console-system.json" "$R/etc/chromium/policies/managed/"
    install -m 644 "$I/includes/apt.conf.d/00-toc-do-build" "$R/etc/apt/apt.conf.d/"

    # --- 4. Bo cai chu (d-i): preseed + script nguon apt vao goc initrd
    install -m 644 "$I/preseed.cfg" "$C/includes.installer/preseed.cfg"
    install -m 755 "$I/includes-installer/console-system-nguon-apt.sh" "$C/includes.installer/"

    # --- 5. Menu boot BIOS (isolinux) - live-build CHEP DE len mac dinh
    install -m 644 "$I/bootloader/isolinux.cfg" "$I/bootloader/splash.svg" "$C/bootloaders/isolinux/"
    install -m 644 "$I/bootloader/menu.cfg" "$I/bootloader/live.cfg.in" \
                   "$I/bootloader/install_text.cfg" "$C/bootloaders/syslinux_common/"

    # --- 6. Hook thu gon (dung chung)
    install -m 755 "$I/hooks/0200-thu-gon.hook.chroot" "$C/hooks/live/"

    if [ "$ARCH" = amd64 ]; then
        install -m 755 "$I/hooks/0100-console-system.hook.chroot" "$C/hooks/live/"
        install -m 755 "$I/hooks/0300-bo-firmware-thua.hook.binary" "$C/hooks/live/"
        install -m 644 "$I/danh-sach-goi.txt" "$C/package-lists/console-pi.list.chroot"
        install -m 755 "$I/dung-iso.sh" "$T/dung-iso.sh"
        # Menu boot UEFI (GRUB). CO Y khong chep splash.svg sang grub-pc:
        # theme do hoa cua GRUB ve o den che menu (xem dung-iso.sh).
        mkdir -p "$C/bootloaders/grub-pc"
        install -m 644 "$I"/bootloader-grub/*.cfg "$C/bootloaders/grub-pc/"
        # Trinh cai do hoa Calamares (chi ban 64-bit)
        mkdir -p "$R/etc/calamares" "$R/usr/share/calamares/lang" \
                 "$R/etc/systemd/system/console-system-kiosk.service.d" \
                 "$R/etc/systemd/system/console-system-kiosk-helper.service.d"
        cp -r "$I/calamares/settings.conf" "$I/calamares/modules" "$I/calamares/branding" "$R/etc/calamares/"
        # Phien ban trinh cai lay tu VERSION (truoc 26/09/2026 viet cung "1.0"
        # trong branding.desc - lech voi ban phat hanh that).
        local PB; PB="$(tr -d ' \r\n' < "$REPO/VERSION")"
        sed -i -e "s/\"Console System [0-9][0-9.]*\"/\"Console System $PB\"/" \
               -e "s/^\( *\(short\)\{0,1\}[vV]ersion: *\)\"[0-9][0-9.]*\"/\1\"$PB\"/" \
            "$R/etc/calamares/branding/consolesystem/branding.desc"
        install -m 644 "$I/calamares/lang/calamares_vi.qm" "$R/usr/share/calamares/lang/"
        install -m 755 "$I/calamares/he-thong/console-system-grub-install" "$R/usr/local/sbin/"
        install -m 644 "$I/calamares/he-thong/console-system-cai.service" "$R/etc/systemd/system/"
        install -m 644 "$I/calamares/he-thong/05-khi-cai-dat.conf" "$R/etc/systemd/system/console-system-kiosk.service.d/"
        install -m 644 "$I/calamares/he-thong/05-khi-cai-dat.conf" "$R/etc/systemd/system/console-system-kiosk-helper.service.d/"
    else
        install -m 755 "$I/i386/hook-console-system.chroot" "$C/hooks/live/0100-console-system.hook.chroot"
        install -m 644 "$I/i386/danh-sach-goi.txt" "$C/package-lists/console-pi.list.chroot"
        install -m 755 "$I/i386/dung-iso.sh" "$T/dung-iso.sh"
        # (26/09/2026) Bo file iso/i386/os-release viet cung "1.0": base-files
        # ghi de no, ten + phien ban that do hook dat tu file VERSION.
    fi

    # Chan som loi da gap: dau phan tram trong danh sach goi (xem dung-iso.sh)
    if grep -q "%" "$C/package-lists/console-pi.list.chroot"; then
        echo "DUNG LAI: dau phan tram trong danh sach goi $ARCH"; exit 1
    fi
    echo "  $(find "$C" -type f | wc -l) file cau hinh, $(find "$R/opt/console-pi/" -name '*.py' | wc -l) file python"
}

case "$CHON" in
    amd64|i386) dung_cay "$CHON" ;;
    ca-hai) dung_cay amd64; dung_cay i386 ;;
    *) echo "dung: $0 [amd64|i386|ca-hai]"; exit 2 ;;
esac
echo "XONG. Build: /build/console-system/dung-iso.sh ; /build/console-system-i386/dung-iso.sh"
