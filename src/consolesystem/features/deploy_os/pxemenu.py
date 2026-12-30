# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""
Console Pi - MENU PXE: may khach boot qua mang thay menu de TU CHON kich ban.

VI SAO (quản trị viên 24/09/2026, "Buoc A"): truoc day PXE chi phuc vu DUNG 1
kich ban - kich ban vua bam "Dung" tren web. Muon cai may khac bang kich
ban khac thi phai quay lai web bam "Dung" kich ban do (dung lai anh dia
~1 phut). Kieu MDT thi nguoc lai: ky thuat vien dung TAI MAY chon.

MENU 2 TANG (quản trị viên 24/09/2026: "neu nhu la kich ban de lua chon thi co
1 cai a lua chon lam gi" - ban dau phai tick tung kich ban vao menu, tick
1 cai thi menu chi co 1 muc, vo nghia):
  Menu chinh:  1. Install Windows  >  TAT CA kich ban Windows dang co
               2. Boot WinPE       >  WinPE tu them (ui/winperieng.py)
               Khoi dong o cung / Khoi dong lai

CACH LAM (tu 1.5.0 - wimboot, xem unattend: FILE NHUNG QUA WIMBOOT):
  - Moi kich ban Windows (du thong tin) co 1 thu muc BOOT_DIR/_pxe/<ten>/
    chua cac file nho (winpeshl.ini, autounattend.xml, deploy.cmd,
    diskpart*.txt, unattend.xml, *.ps1) sinh bang CHINH cau hinh cua kich ban
    (deployos.cauhinh_tu_kichban). Vai chuc KB, ghi lai MOI lan bat PXE /
    luu kich ban - duoi 1 giay, khong can "dau van tay" nhu thoi anh dia.
  - Muc menu = `kernel wimboot` + `initrd` tung file + boot.wim GOC cua he
    dieu hanh. Chay tren BIOS, UEFI, UEFI + Secure Boot.
  - Truoc 1.5.0: moi kich ban 1 anh dia GPT+FAT32 ~500 MB (dung ~1 phut) +
    `sanboot` - chi chay UEFI tat Secure Boot (BIOS dung im o "Booting from
    SAN device 0x80", loi that quản trị viên 25/09/2026). Anh cu tu xoa.

CHI CON MENU (quản trị viên 25/09/2026: "co menu va khi nao client chon kich
ban thi moi bat dau boot, con phan 'dung' kia thi thoi"): bo nut "Dung"
va anh dia chung windows-autounattend.img. Bat PXE = LUON la menu; che do
mang (truc tiep / khong DHCP / co DHCP) chon 1 lan khi bat PXE, luu o
menu-pxe.json - khong con phu thuoc kich ban nao.

GIOI HAN THAT:
  - Menu chu (iPXE chay TRUOC Windows, chi co man hinh chu, khong co dau
    tieng Viet, chon bang phim mui ten + Enter).
  - Moi muc dung CHE DO MANG da chon khi bat PXE (dnsmasq chi chay 1 che
    do mot luc) - dia chi Pi ghi trong deploy.cmd la dia chi cua che do do.
  - Chi kich ban Windows (Linux van dung duong cu, chua co menu).
"""
import sys as _sys
_sys.modules["ui.pxemenu"] = _sys.modules[__name__]   # B2: ten cu tro toi chinh module nay ngay tu dau (vong import)
import json
import os
import re
import unicodedata

from ui import deployos as _d
from consolesystem.core import duongdan as _DD

FILE_CAUHINH = os.path.join(_d.DEPLOY_DIR, "menu-pxe.json")
TIEN_TO_ANH = "_menu-"      # anh dia GPT cu (< 1.5.0) - chi con de don rac
THU_MUC_PXE = "_pxe"        # BOOT_DIR/_pxe/<kich ban>/ = file wimboot chen vao
TEN_CS_MAY = "cs-may.cmd"   # ma lich su + goi driver theo model (ui/lichsu.py)
TIEN_TO_EX = "_ex-"         # BOOT_DIR/_pxe/_ex-<os>/bootmgfw.efi = bootmgr ky "Windows UEFI CA 2023"
CHO_TOI_DA = 300          # giay
KIEU_HOP_LE = [k for k, _t, _m in _d.KIEU_BOOT]
# Mac dinh "mang co DHCP" (proxyDHCP): khong bao gio tranh cap IP voi router
# cua khach - kieu an toan nhat khi cam vao mang co san (loi that 25/09:
# "mang khong DHCP" tren mang cong ty -> may khach nghe nham router).
MAC_DINH = {"kieu_boot": "mang_co_dhcp", "cho_giay": 30}


# ---------------------------------------------------------------- cau hinh
def doc_cauhinh():
    c = dict(MAC_DINH)
    try:
        with open(FILE_CAUHINH, encoding="utf-8") as f:
            c.update({k: v for k, v in json.load(f).items() if k in MAC_DINH})
    except (OSError, ValueError):
        pass
    try:
        c["cho_giay"] = max(0, min(CHO_TOI_DA, int(c["cho_giay"])))
    except (TypeError, ValueError):
        c["cho_giay"] = MAC_DINH["cho_giay"]
    if c["kieu_boot"] not in KIEU_HOP_LE:
        c["kieu_boot"] = MAC_DINH["kieu_boot"]
    return c


def luu_cauhinh(kieu_boot=None, cho_giay=None):
    """Luu che do mang va/hoac so giay cho (None = giu nguyen gia tri cu)."""
    c = doc_cauhinh()
    if kieu_boot is not None:
        if kieu_boot not in KIEU_HOP_LE:
            return False, "Chế độ mạng không hợp lệ."
        c["kieu_boot"] = kieu_boot
    if cho_giay is not None:
        try:
            c["cho_giay"] = max(0, min(CHO_TOI_DA, int(cho_giay)))
        except (TypeError, ValueError):
            return False, "Số giây chờ không hợp lệ."
    try:
        from consolesystem.core.store import ghi_json
        ghi_json(FILE_CAUHINH, c, ensure_ascii=False, indent=1)
    except OSError as e:
        return False, f"Không lưu được: {e}"
    return True, "Đã lưu cài đặt menu PXE."


def kichban_windows():
    """TAT CA kich ban Windows (khong can tick nua), theo thu tu ten."""
    return [k for k in _d.danh_sach_kichban() if k.get("os_ho") == "windows"]


def thieu_cua(kb, kieu_boot=None):
    """Nhung gi kich ban con thieu de vao duoc menu (rong = du)."""
    d = _d.cauhinh_tu_kichban(kb)
    if kieu_boot:
        d["kieu_boot"] = kieu_boot
    return _d.thieu_gi(d)


# ------------------------------------------------- file nhung rieng (wimboot)
def ten_thu_muc(ten_file_kichban):
    """Thu muc file nhung cua 1 kich ban: BOOT_DIR/_pxe/<ten nay>/.
    Nam trong URL cua lenh initrd - chi giu ky tu an toan cho URL."""
    goc = ten_file_kichban[:-5] if ten_file_kichban.endswith(".json") else ten_file_kichban
    return re.sub(r"[^A-Za-z0-9._-]", "_", goc)[:120].lstrip(".") or "_"


def _duong_pxe(*phan):
    return os.path.join(_DD.BOOT_DIR, THU_MUC_PXE, *phan)


def _don_anh_cu():
    """Anh dia GPT cua ban < 1.5.0 (moi cai ~500 MB) - khong con dung nua."""
    from ui import unattend as _u
    try:
        for n in os.listdir(_DD.BOOT_DIR):
            if ((n.startswith(TIEN_TO_ANH) and (n.endswith(".img") or n.endswith(".img.json")))
                    or n in (_u.TEN_DIA_GPT_TU_DONG, _u.TEN_DIA_GPT_TU_DONG + ".json")):
                try:
                    os.remove(os.path.join(_DD.BOOT_DIR, n))
                except OSError:
                    pass
    except OSError:
        pass


def chuan_bi_menu(dia_chi_pi, kieu_boot):
    """
    Ghi bo file nhung cho MOI kich ban Windows du thong tin (vai chuc KB moi
    kich ban, duoi 1 giay - khong con dung anh dia 500 MB/1 phut nhu truoc
    1.5.0) + dong goi driver cho anh boot. Xoa thu muc cua kich ban da xoa va
    anh dia GPT cu. Tra ve danh sach dong ket qua de hien cho nguoi dung.
    """
    import shutil
    from ui import unattend as _u
    ket_qua = []
    can_giu = set()
    os.makedirs(_duong_pxe(), exist_ok=True)
    for kb in kichban_windows():
        ten = kb.get("ten_kichban", kb["_file"])
        d = _d.cauhinh_tu_kichban(kb)
        d["kieu_boot"] = kieu_boot
        thieu = _d.thieu_gi(d)
        if not thieu and not os.path.isfile(_d.duong_boot_wim(kb.get("os_id", ""))):
            thieu = ["boot.wim của hệ điều hành"]
        if thieu:
            ket_qua.append(f'"{ten}": bỏ qua - ' + ", ".join(thieu) + ".")
            continue
        thu_muc = ten_thu_muc(kb["_file"])
        ok, loi = _u.ghi_file_nhung(d, dia_chi_pi, _duong_pxe(thu_muc))
        if ok:
            can_giu.add(thu_muc)
        else:
            ket_qua.append(f'"{ten}": LỖI - {loi}')
    # Bootmgr ky chung chi 2023 cho "che do may moi" (xem _trich_bootmgr_ex)
    for o in {kb.get("os_id", "") for kb in kichban_windows()} | {os_cho_do_o_dia()}:
        if o and os.path.isfile(_d.duong_boot_wim(o)) and _trich_bootmgr_ex(o):
            can_giu.add(TIEN_TO_EX + ten_thu_muc(o))
    ok, loi = _u.dung_wim_driver(_duong_pxe(_u.TEN_WIM_DRIVER))
    if not ok:
        ket_qua.append(loi)
    # Muc "Do o dia" (ui/doodia.py): chi can 1 boot.wim bat ky + file nhung rieng
    from ui import doodia as _od
    if os_cho_do_o_dia():
        try:
            _od.bao_dam_thu_muc()
            d_od = _duong_pxe(_od.THU_MUC_NHUNG_PXE)
            tam = d_od + ".moi"
            shutil.rmtree(tam, ignore_errors=True)
            os.makedirs(tam)
            os.chmod(tam, 0o700)      # co mat khau Samba: khong phat qua TFTP
            for ten, nd in _od.sinh_file_nhung(dia_chi_pi).items():
                with open(os.path.join(tam, ten), "w", encoding="utf-8", newline="") as f:
                    f.write(nd)
            shutil.rmtree(d_od, ignore_errors=True)
            os.replace(tam, d_od)
            can_giu.add(_od.THU_MUC_NHUNG_PXE)
        except OSError as e:
            ket_qua.append(f"Muc Do o dia: LOI - {e}")
    try:
        for n in os.listdir(_duong_pxe()):
            p = _duong_pxe(n)
            if os.path.isdir(p) and n not in can_giu:
                shutil.rmtree(p, ignore_errors=True)
    except OSError:
        pass
    _don_anh_cu()
    return ket_qua


def _trich_bootmgr_ex(os_id):
    r"""
    Trich \Windows\Boot\EFI_EX\bootmgfw_EX.efi tu boot.wim -> _pxe/_ex-<os>/bootmgfw.efi.

    VI SAO (14/10/2026, muc 2 "chung chi Secure Boot 2026"): chung chi Microsoft 2011 het han
    6/2026. May DOI MOI co the chi tin chung chi 2023 -> bootmgfw.efi thuong cua boot.wim
    (ky "Windows Production PCA 2011") bi firmware chan, bao Secure Boot Violation. Bo cai
    Windows 11 tu 24H2 co san ban bootmgr ky "Windows UEFI CA 2023" o thu muc EFI_EX (kiem
    that tren ISO 26300: bootmgfw_EX.efi ky 2023; winload.efi van ky 2011 nhung firmware chi
    kiem file DAU TIEN no nap - winload do bootmgr tu kiem; Make2023BootableMedia cua
    Microsoft cung chi thay bootmgr). wimboot nhan bootmgfw.efi dua qua initrd thay cho ban
    trong boot.wim. KHONG dung mac dinh: may cu CHUA cap nhat chung chi 2023 se chan nguoc lai
    ban nay -> chi dung khi bat "che do may moi" trong menu. Tra ve True neu co file.
    """
    import subprocess
    boot = _d.duong_boot_wim(os_id)
    thu_muc = _duong_pxe(TIEN_TO_EX + ten_thu_muc(os_id))
    dich = os.path.join(thu_muc, "bootmgfw.efi")
    dau = os.path.join(thu_muc, ".nguon")
    try:
        st = os.stat(boot)
    except OSError:
        return False
    khoa = f"{st.st_size}:{int(st.st_mtime)}"
    try:
        with open(dau) as f:
            if f.read() == khoa:
                return os.path.isfile(dich)
    except OSError:
        pass
    import shutil
    shutil.rmtree(thu_muc, ignore_errors=True)
    try:
        os.makedirs(thu_muc)
        for chi_so in ("2", "1"):
            r = subprocess.run(["wimlib-imagex", "extract", boot, chi_so,
                                "/Windows/Boot/EFI_EX/bootmgfw_EX.efi",
                                f"--dest-dir={thu_muc}", "--no-acls"],
                               capture_output=True, timeout=180)
            nguon = os.path.join(thu_muc, "bootmgfw_EX.efi")
            if r.returncode == 0 and os.path.isfile(nguon):
                os.replace(nguon, dich)
                break
        with open(dau, "w") as f:
            f.write(khoa)          # ghi ca khi KHONG co (bo cai cu) - khoi trich lai moi lan
    except (OSError, subprocess.SubprocessError):
        return False
    return os.path.isfile(dich)


def co_bootmgr_ex(os_id):
    return os.path.isfile(_duong_pxe(TIEN_TO_EX + ten_thu_muc(os_id), "bootmgfw.efi"))


def _dong_bootmgr_ex(goc, os_id, nhan):
    """Cac dong iPXE: che do may moi dang bat + may UEFI -> dua bootmgr ky 2023 cho wimboot."""
    if not co_bootmgr_ex(os_id):
        return ["iseq ${cs_sb23} 1 && echo CANH BAO: bo cai nay khong co trinh khoi dong ky 2023 - "
                "dung ban thuong ||"]
    return [f"iseq ${{cs_sb23}} 1 || goto {nhan}",
            f"iseq ${{platform}} efi || goto {nhan}",
            "echo Che do may moi: trinh khoi dong ky chung chi Microsoft 2023",
            f"initrd {goc}/{THU_MUC_PXE}/{TIEN_TO_EX}{ten_thu_muc(os_id)}/bootmgfw.efi bootmgfw.efi || goto loi",
            f":{nhan}"]


# ---------------------------------------------------------------- menu iPXE
def _chu_ipxe(s, dai=60):
    """
    Chu cho menu iPXE: iPXE chi ve duoc ASCII -> bo dau tieng Viet; bo ky
    tu dac biet cua iPXE ($ { } ...) de ten kich ban khong the chen lenh.
    """
    s = (s or "").replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^A-Za-z0-9 .,_()+:/-]", " ", s)
    s = re.sub(r" +", " ", s).strip()
    return s[:dai] or "(khong ten)"


def os_cho_do_o_dia():
    """os_id co boot.wim dau tien (theo ten) - muc "Do o dia" chi can 1 WinPE bat ky de chay
    diskpart. Khong co he dieu hanh nao -> khong hien muc nay."""
    try:
        for o in sorted(os.listdir(_DD.OS_DIR)):
            if os.path.isfile(_d.duong_boot_wim(o)):
                return o
    except OSError:
        pass
    return ""


def co_do_o_dia():
    from ui import doodia as _od
    return bool(os_cho_do_o_dia()) and os.path.isfile(
        _duong_pxe(_od.THU_MUC_NHUNG_PXE, "do-o-dia.cmd"))


def chep_msi_rustdesk(thu_muc):
    """deploy.cmd cu lay goi theo ten tren share, ke ca khi goi da bi thay."""
    from consolesystem.integrations.rustdesk_may_chu import TEN_MSI
    mau = ('\\apps\\' + TEN_MSI + '"').lower().encode("ascii")
    try:
        with open(_duong_pxe(thu_muc, "deploy.cmd"), "rb") as f:
            return any(mau in line.lower() for line in f)
    except (FileNotFoundError, NotADirectoryError):  # _pxe cung chua tep nhu drivers.wim
        return False


def muc_menu():
    """
    Danh sach (nhan, thu muc file nhung, os_id) theo DUNG thu tu hien trong
    menu - dung cho ca script iPXE lan phan xem truoc tren web. Chi kich ban
    DA CO file nhung va boot.wim cua he dieu hanh.
    """
    muc = []
    for kb in kichban_windows():
        thu_muc = ten_thu_muc(kb["_file"])
        os_id = kb.get("os_id", "")
        if (os.path.isfile(_duong_pxe(thu_muc, "deploy.cmd"))
                and not chep_msi_rustdesk(thu_muc)
                and os.path.isfile(_d.duong_boot_wim(os_id))):
            muc.append((kb.get("ten_kichban", kb["_file"]), thu_muc, os_id))
    return muc


def sinh_script(goc):
    """
    Script iPXE menu 2 tang. goc = http://<dia chi Pi>/deployos/pxeboot

    Menu chinh -> "Install Windows" -> menu con liet ke kich ban. Menu
    chinh het gio -> khoi dong o cung (may lo boot qua mang KHONG bao gio
    tu cai); menu con cho nguoi bam, KHONG tu chon. Esc o menu con = quay
    lai menu chinh, o menu chinh = o cung.
    """
    c = doc_cauhinh()
    muc = muc_menu()
    from ui import winperieng as _wr
    rieng = _wr.danh_sach()
    # --timeout tinh bang mili giay; 0 giay = cho mai den khi co nguoi bam.
    cho = f"--timeout {c['cho_giay'] * 1000} " if c["cho_giay"] > 0 else ""
    co_ex = any(co_bootmgr_ex(o) for _n, _t, o in muc) or (
        co_do_o_dia() and co_bootmgr_ex(os_cho_do_o_dia()))
    dong = ["#!ipxe",
            # Che do may moi (Secure Boot chi tin chung chi 2023) - xem _trich_bootmgr_ex.
            # Giu qua cac lan quay lai menu trong cung 1 lan boot; mac dinh TAT.
            "isset ${cs_sb23} || set cs_sb23 0",
            ":menu",
            "iseq ${cs_sb23} 1 && set cs_sb23_chu DANG-BAT || set cs_sb23_chu tat",
            "menu Console System - Cai dat qua mang",
            "item --gap -- Chon bang phim mui ten + Enter:",
            "item --gap -- ",
            f"item win 1. Install Windows > ({len(muc)} kich ban)",
            # 02/10/2026 quản trị viên: "chi can 1 dong WinPE" - bo muc WinPE cuu ho (boot.wim
            # cua bo cai), chi con WinPE anh tu them (tab WinPE / kho), ten "Boot WinPE".
            (f"item rieng 2. Boot WinPE > ({len(rieng)})" if rieng else
             "item --gap -- 2. Boot WinPE (chua co WinPE nao)"),
            ("item doodia 3. Do o dia (xem o dia + phan vung, KHONG xoa gi)" if co_do_o_dia() else
             "item --gap -- 3. Do o dia (can 1 he dieu hanh co boot.wim)"),
            ] + ([
            "item sb23 4. May moi bao Secure Boot Violation: dung chung chi 2023 [${cs_sb23_chu}]"]
            if co_ex else []) + [
            "item --gap -- ",
            "item odia Khoi dong o cung (KHONG cai gi)",
            "item lai Khoi dong lai may",
            f"choose {cho}--default odia chon || goto odia",
            "goto ${chon}", "",
            ":sb23",
            "iseq ${cs_sb23} 1 && set cs_sb23 0 || set cs_sb23 1",
            "goto menu", "",
            ":win",
            "menu Install Windows - chon kich ban cai dat"]
    if not muc:
        dong.append("item --gap -- (Chua co kich ban Windows nao dung duoc)")
    for i, (nhan, *_r) in enumerate(muc):
        dong.append(f"item kb{i} {_chu_ipxe(nhan)}")
    dong += ["item --gap -- ",
             "item menu < Quay lai menu chinh"]
    # Menu con: KHONG dem nguoc - chi cai khi co nguoi chon.
    dong += [f"choose --default {'kb0' if muc else 'menu'} chon || goto menu",
             "goto ${chon}", ""]
    from ui import unattend as _u
    co_driver = os.path.isfile(_duong_pxe(_u.TEN_WIM_DRIVER))
    # ---- WinPE RIENG (Strelec, Hiren's, ban ADK...): boot NGUYEN BAN - chi
    # wimboot + file .wim, KHONG chen winpeshl/startnet/driver (xem ui/winperieng.py).
    if rieng:
        from urllib.parse import quote
        dong += [":rieng", "menu Boot WinPE - boot nguyen ban"]
        for i, m in enumerate(rieng):
            dong.append(f"item wr{i} {_chu_ipxe(m['ten'])}")
        dong += ["item --gap -- ", "item menu < Quay lai menu chinh",
                 "choose --default wr0 chon || goto menu", "goto ${chon}", ""]
        for i, m in enumerate(rieng):
            # URL PHAI ket thuc bang "/boot.wim" (UEFI dat ten file theo cuoi URL, bootmgr
            # tim boot.wim) - xem pxe.deployos_pxeboot_winpe_rieng
            dong += [f":wr{i}", f"echo Dang nap WinPE: {_chu_ipxe(m['ten'])}",
                     f"kernel {goc}/wimboot || goto loi"]
            if m["muon_bootmgr"]:
                # WinPE rut gon kieu WDS: dua kem bootmgr ky Microsoft (wimboot tu chon
                # bootmgr.exe cho BIOS, bootmgfw.efi cho UEFI) - xem winperieng._bao_dam_bootmgr
                # BCD + boot.sdi: UEFI va BIOS khac BCD -> re nhanh theo ${platform}.
                # URL ket thuc dung ten file (UEFI dat ten theo cuoi URL).
                b = f"{goc}/winpe-bootmgr"
                dong += [f"initrd {b}/bootmgr.exe bootmgr.exe || goto loi",
                         f"initrd {b}/bootmgfw.efi bootmgfw.efi || goto loi",
                         f"iseq ${{platform}} efi && goto wr{i}efi ||",
                         f"initrd {b}/PCAT/BCD BCD || goto loi",
                         f"initrd {b}/PCAT/boot.sdi boot.sdi || goto loi",
                         f"goto wr{i}wim",
                         f":wr{i}efi",
                         f"initrd {b}/EFI/BCD BCD || goto loi",
                         f"initrd {b}/EFI/boot.sdi boot.sdi || goto loi",
                         f":wr{i}wim"]
            if m.get("apps_mang"):
                # Bo cuu ho kieu USB: lenh gan thu muc Apps tren Console System (Y:) truoc
                # khi shell cua WinPE quet tim cong cu - xem winperieng._xu_ly_apps
                dong.append(f"initrd {goc}/winpe-apps/{quote(m['file'])}/cs-apps.cmd cs-apps.cmd || goto loi")
            dong += [f"initrd {goc}/winpe/{quote(m['file'])}/boot.wim boot.wim || goto loi",
                     "boot || goto loi", ""]
    for i, (nhan, thu_muc, os_id) in enumerate(muc):
        # wimboot (Microsoft ky) nap boot.wim GOC + file nhung - chay tren
        # BIOS, UEFI va UEFI + Secure Boot (xem unattend: FILE NHUNG QUA
        # WIMBOOT). Ten thu 2 cua initrd = ten file hien trong X:\System32.
        dong += [f":kb{i}", f"echo Dang nap: {_chu_ipxe(nhan)}",
                 f"kernel {goc}/wimboot || goto loi",
                 # Lich su + driver theo dong may (ui/lichsu.py, 14/10/2026): iPXE doc
                 # SMBIOS (hang/model/dong may/serial) gui ve Pi trong DUONG DAN (hexraw -
                 # chi [0-9a-f], khong vo URL; "x" de phan rong van co 1 ky tu). Pi tra
                 # cs-may.cmd (ma lich su + goi driver hop model). Loi thi BO QUA (`||`
                 # rong) - khong bao gio chan viec cai chi vi thieu lich su.
                 f"initrd {goc}/_ls/{thu_muc}/x${{mac:hexraw}}/x${{manufacturer:hexraw}}/"
                 f"x${{product:hexraw}}/x${{smbios/1.6.0:hexraw}}/x${{serial:hexraw}}/"
                 f"${{platform}}/{TEN_CS_MAY} {TEN_CS_MAY} ||"]
        dong += _dong_bootmgr_ex(goc, os_id, f"kb{i}tiep")
        try:
            cac_file = sorted(os.listdir(_duong_pxe(thu_muc)))
        except OSError:
            cac_file = []
        for f in cac_file:
            dong.append(f"initrd {goc}/{THU_MUC_PXE}/{thu_muc}/{f} {f} || goto loi")
        if co_driver:
            # URL PHAI ket thuc bang dung ten file: iPXE UEFI dua file cho
            # wimboot theo TEN CUOI URL (doi so thu 2 cua initrd chi la
            # cmdline, ban BIOS moi dung lam ten). URL ".../drivers.wim" ->
            # wimboot UEFI bo qua (duoi .wim) - lab Secure Boot 26/09/2026.
            dong.append(f"initrd {goc}/{THU_MUC_PXE}/{_u.TEN_NHUNG_DRIVER} "
                        f"{_u.TEN_NHUNG_DRIVER} || goto loi")
        dong += [f"initrd {goc}/os/{os_id}/boot.wim boot.wim || goto loi",
                 "boot || goto loi", ""]
    if co_do_o_dia():
        from ui import doodia as _od
        dong += [":doodia", "echo Dang nap WinPE de do o dia (chi doc, khong xoa gi)...",
                 f"kernel {goc}/wimboot || goto loi"]
        dong += _dong_bootmgr_ex(goc, os_cho_do_o_dia(), "doodiatiep")
        for f in sorted(os.listdir(_duong_pxe(_od.THU_MUC_NHUNG_PXE))):
            dong.append(f"initrd {goc}/{THU_MUC_PXE}/{_od.THU_MUC_NHUNG_PXE}/{f} {f} || goto loi")
        if co_driver:
            dong.append(f"initrd {goc}/{THU_MUC_PXE}/{_u.TEN_NHUNG_DRIVER} "
                        f"{_u.TEN_NHUNG_DRIVER} || goto loi")
        dong += [f"initrd {goc}/os/{os_cho_do_o_dia()}/boot.wim boot.wim || goto loi",
                 "boot || goto loi", ""]
    dong += [":odia",
             "echo Khoi dong tu o cung...",
             # UEFI: `exit` (ma 0) = firmware coi muc boot mang "chay xong" va
             # nhieu firmware (OVMF, kiem chung that 25/09/2026 bang may ao cai
             # tu Pi) DUNG o man hinh Setup thay vi sang o cung. `exit 1` = bao
             # "boot mang khong thanh" -> firmware thu muc boot KE TIEP (o cung).
             # BIOS: quay ve ROM PXE -> BIOS tu sang thiet bi ke tiep (da chay).
             "iseq ${platform} efi && echo (May UEFI: dong Could not boot image ngay sau day la BINH THUONG - firmware se tu sang o cung)",
             "iseq ${platform} efi && exit 1 || exit", "",
             ":lai",
             "reboot", "",
             ":loi",
             "echo LOI: khong nap duoc file cai dat tu Console System.",
             "prompt Bam phim bat ky de quay lai menu...",
             "goto win", ""]
    return "\n".join(dong)


# ------------------------------------------------------------------- web
def _xem_truoc(c, muc):
    """Ve lai 2 man hinh menu may khach se thay (cung chu voi sinh_script)."""
    # iPXE gop nhieu dau cach thanh 1 -> xem truoc cung khong can can cot.
    chinh = ["  Console System - Cai dat qua mang", "",
             "    Chon bang phim mui ten + Enter:", "",
             f"    1. Install Windows > ({len(muc)} kich ban)"]
    from ui import winperieng as _wr
    n_pe = len(_wr.danh_sach())
    chinh.append(f"    2. Boot WinPE > ({n_pe})" if n_pe else "    2. Boot WinPE (chua co WinPE nao)")
    chinh.append("    3. Do o dia (xem o dia + phan vung, KHONG xoa gi)" if co_do_o_dia() else
                 "    3. Do o dia (can 1 he dieu hanh co boot.wim)")
    if any(co_bootmgr_ex(o) for _n, _t, o in muc):
        chinh.append("    4. May moi bao Secure Boot Violation: dung chung chi 2023 [tat]")
    chinh += ["",
             "  > Khoi dong o cung (KHONG cai gi)",
             "    Khoi dong lai may"]
    con = ["  Install Windows - chon kich ban cai dat", ""]
    if not muc:
        con.append("    (Chua co kich ban Windows nao dung duoc)")
    for i, (nhan, *_r) in enumerate(muc):
        con.append(("  > " if i == 0 else "    ") + _chu_ipxe(nhan))
    con += ["", ("  > " if not muc else "    ") + "< Quay lai menu chinh"]
    if c["cho_giay"]:
        chinh += ["", f"  (khong ai bam: tu khoi dong o cung sau {c['cho_giay']} giay)"]
    con += ["", "  (cho den khi co nguoi chon - khong tu cai)"]
    return "\n".join(chinh), "\n".join(con)


def trang_thai_html(k, esc):
    """Cot "Menu PXE" cua bang kich ban: kich ban nay co hien trong menu khong."""
    if k.get("os_ho") != "windows":
        return '<small style="color:#8b93a1;">chỉ Windows</small>'
    from consolesystem.features.deploy_os.dos_phanmem import loi_msi_rustdesk
    loi = loi_msi_rustdesk(_d.cauhinh_tu_kichban(k).get("apps"))
    if loi:
        return f'<small style="color:#f59e0b;">{esc(loi)}</small>'
    thieu = thieu_cua(k)
    if thieu:
        return (f'<small style="color:#f59e0b;">thiếu: '
                f'{esc(", ".join(thieu))}</small>')
    return '<small style="color:#4CAF50;">&#10003; Có trong menu</small>'
