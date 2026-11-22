# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Unattend - script bao cao tong ket cuoi + lenh kiem tra card mang/o dia.

(B4: tach nguyen van tu unattend.py; ten ham/hang giu nguyen, nguon van re-export.)"""
from consolesystem.features.deploy_os.un_kiemtra import (_muc_kiem_tra, _ps_chuoi)  # noqa: F401


def sinh_script_bao_cao(d):
    """
    Sinh script PowerShell hien BAO CAO TONG KET cuoi cung.

    Chay LUON LUON o buoc cuoi cua moi lan cai (khong phai tuy chon) -
    xem _khoi_firstlogon(). Nhung thu no doi chieu duoc suy ra tu CHINH
    kich ban dang chay (xem _muc_kiem_tra), nen doc bao cao la biet ngay
    may co dung y muon hay khong, khong phai tu nho minh da chon gi.

    Hien bang cua so do hoa (WinForms) chu khong phai cua so cmd: cua so
    cmd cua FirstLogonCommands TU DONG DONG ngay khi lenh chay xong,
    khong kip doc (quản trị viên da gap dung viec nay). Cua so nay dung yen
    cho toi khi bam Dong.
    """
    muc = _muc_kiem_tra(d)

    dong_muc = []
    for m in muc:
        nhom = _ps_chuoi(m["nhom"])
        nhan = _ps_chuoi(m["nhan"])
        if m["loai"] == "reg":
            dong_muc.append(
                f"  @{{ Nhom={nhom}; Nhan={nhan}; Loai='reg'; "
                f"Duong={_ps_chuoi(m['duong'])}; Ten={_ps_chuoi(m['ten'])}; "
                f"Gt={_ps_chuoi(m['gt'])} }}")
        elif m["loai"] == "khoa":
            dong_muc.append(
                f"  @{{ Nhom={nhom}; Nhan={nhan}; Loai='khoa'; "
                f"Duong={_ps_chuoi(m['duong'])} }}")
        elif m["loai"] == "ps":
            # Doan kiem tra rieng - boc vao scriptblock
            dong_muc.append(
                f"  @{{ Nhom={nhom}; Nhan={nhan}; Loai='ps'; "
                f"Ma={{{m['ma']}}} }}")
        else:
            dong_muc.append(
                f"  @{{ Nhom={nhom}; Nhan={nhan}; Loai='khong_kiem' }}")

    bang = "$MUC = @(\n" + ",\n".join(dong_muc) + "\n)\n"

    # "tu_kichban" co khi bam Dung tu trang kich ban; "ten_kichban" la ten
    # nam trong chinh file kich ban da luu. Lay ca hai de bao cao luon noi
    # duoc no dang doi chieu theo kich ban nao.
    ten_kb = (d.get("tu_kichban") or d.get("ten_kichban")
              or "(chạy trực tiếp, chưa lưu thành kịch bản)")

    # Phan than script la template TINH - khong dung f-string de khoi
    # phai escape hang tram dau { } cua PowerShell.
    than = r"""
# ============================================================
#  Console Pi - BAO CAO TONG KET SAU KHI CAI
#  (sinh tu dong theo dung kich ban da chay - khong sua tay)
# ============================================================
$ErrorActionPreference = 'SilentlyContinue'

$OutDir  = 'C:\ConsolePi'
$OutFile = Join-Path $OutDir 'BAO-CAO-TONG-KET.txt'
if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Path $OutDir -Force | Out-Null }

function Doc-Reg($duong, $ten) {
    try { return (Get-ItemProperty -Path $duong -Name $ten -EA Stop).$ten } catch { return $null }
}

$ketQua = @()
foreach ($m in $MUC) {
    $dat = $null; $ct = ''
    switch ($m.Loai) {
        'reg' {
            $that = Doc-Reg $m.Duong $m.Ten
            if ($null -eq $that) { $dat = $false; $ct = 'khong tim thay gia tri' }
            else { $dat = ("$that" -eq "$($m.Gt)"); $ct = "= $that" + $(if (-not $dat) { " (can $($m.Gt))" } else { '' }) }
        }
        'khoa' {
            $dat = Test-Path $m.Duong
            $ct = $(if ($dat) { 'khoa da duoc tao' } else { 'khong thay khoa' })
        }
        'ps' {
            try { $r = & $m.Ma; $dat = $r.Dat; $ct = [string]$r.ChiTiet }
            catch { $dat = $false; $ct = 'loi khi kiem: ' + $_.Exception.Message }
        }
        default { $dat = $null; $ct = 'muc nay khong tu kiem duoc' }
    }
    $ketQua += [PSCustomObject]@{
        Nhom = $m.Nhom; Nhan = $m.Nhan
        Dat = $dat
        ChiTiet = $ct
        TrangThai = $(if ($dat -eq $true) { 'ĐÃ LÀM' } elseif ($dat -eq $false) { 'chưa được' } else { 'không rõ' })
    }
}

# Cac buoc chay SAU KHI dang nhap (tien-trinh.ps1 ghi lai): script, lenh
# them, cai/go phan mem - bao cao ghi ca nhung viec nay. Tuy chon Windows
# thi da doi chieu registry o tren nen khong lap lai.
$fKq = Join-Path $OutDir 'ket-qua-tien-trinh.json'
if (Test-Path $fKq) {
    try {
        # PHAI gan vao bien truoc: PowerShell 5.1 `ConvertFrom-Json` tra CA
        # MANG thanh 1 doi tuong - boc @(...) quanh ong dan thi foreach chi
        # chay 1 lan voi ca mang (loi that lab 26/09/2026: bao cao Win11 khong
        # hien dong "Sau dang nhap" nao du script da chay).
        $dsBuoc = Get-Content $fKq -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($b in $dsBuoc) {
            if ("$($b.Ten)" -notmatch '^(Chạy script|Lệnh thêm|Cài |Gỡ )') { continue }
            $ok = ($b.TrangThai -eq 'xong')
            $ketQua += [PSCustomObject]@{
                Nhom = 'Sau đăng nhập'; Nhan = "$($b.Ten)"
                Dat = $ok
                ChiTiet = $(if ($ok) { "xong ($($b.Giay)s)" } else { "$($b.TrangThai) $($b.GhiChu)" })
                TrangThai = $(if ($ok) { 'ĐÃ LÀM' } else { 'chưa được' })
            }
        }
    } catch { }
}

$soDat   = @($ketQua | Where-Object { $_.Dat -eq $true }).Count
$soHong  = @($ketQua | Where-Object { $_.Dat -eq $false }).Count
$soKhong = @($ketQua | Where-Object { $_.Dat -eq $null }).Count

# Gia nhap domain THAT BAI khong duoc im lang (video V19: bao cao "Da lam xong 35 viec" ma may van WORKGROUP). Bao cao chi liet ke viec
# da xong, nen RIENG muc nay neu khong dat thi them nhom do "CAN XEM LAI" + ma loi doc tu NetSetup.log (Windows tu thu lai moi ~10 giay).
$canChuY = @()
foreach ($r in @($ketQua | Where-Object { $_.Nhan -eq 'Gia nhập domain' -and $_.Dat -ne $true })) {
    $ma = ''
    try {
        $ln = Select-String -Path 'C:\Windows\debug\NetSetup.log' -Pattern '(NetpDoDomainJoin|NetpJoinDomain|NetpJoinDomainOnDs).*status( of)?:? *0x[0-9a-fA-F]+' -EA Stop | Where-Object { $_.Line -notmatch 'status( of)?:? *0x0+\s*$' } | Select-Object -Last 1
        if ($ln) { $ma = [regex]::Match($ln.Line, '0x[0-9a-fA-F]+\s*$').Value.Trim().ToLower() }
    } catch { }
    $y = ''
    if ($ma -eq '0x52e') { $y = 'sai tài khoản hoặc mật khẩu gia nhập - sửa trong kịch bản' }
    elseif ($ma -eq '0x54b') { $y = 'không tìm thấy domain qua DNS' }
    elseif ($ma -eq '0x6ba') { $y = 'không kết nối được máy chủ domain (RPC)' }
    elseif ($ma -eq '0x5') { $y = 'tài khoản gia nhập không đủ quyền thêm máy' }
    $r.ChiTiet = 'KHÔNG vào được domain (' + $r.ChiTiet + ')' + $(if ($ma) { ', mã lỗi ' + $ma } else { '' }) + $(if ($y) { ': ' + $y } else { '' })
    $canChuY += $r.ChiTiet
}

# ---------- Ghi ra file (luon ghi, du co ai doc popup hay khong) ----------
$txt = New-Object System.Collections.Generic.List[string]
$txt.Add('================================================================')
$txt.Add('   CONSOLE SYSTEM - BÁO CÁO NHỮNG VIỆC ĐÃ LÀM TRÊN MÁY NÀY')
$txt.Add('   Kich ban : ' + $TEN_KICHBAN)
$txt.Add('   May      : ' + $env:COMPUTERNAME + '   |   Nguoi dung: ' + $env:USERNAME)
$txt.Add('   Thoi diem: ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
$txt.Add('================================================================')
$txt.Add('')
$txt.Add("   ĐÃ LÀM XONG: $soDat việc")
foreach ($cc in $canChuY) { $txt.Add('   !!! ' + $cc) }
$txt.Add('')
# File van ban: CHI ghi viec DA LAM XONG, dung y het khoi hien tren cua so.
$cac = @($ketQua | Where-Object { $_.Dat -eq $true })
if ($cac.Count -gt 0) {
    $td = "ĐÃ LÀM XONG ($($cac.Count))"
    $txt.Add('--- ' + $td + ' ' + ('-' * [Math]::Max(0, 50 - $td.Length)))
    foreach ($r in $cac) {
        $txt.Add(('  [{0}] {1,-42} {2}' -f $r.Nhom, $r.Nhan, $r.ChiTiet))
    }
    $txt.Add('')
}
$txt.Add('--- Thong tin them -------------------------------------')
$os = Get-CimInstance Win32_OperatingSystem
$txt.Add('  Windows : ' + $os.Caption + ' (build ' + $os.BuildNumber + ')')
foreach ($c in (Get-NetAdapter -Physical | Where-Object Status -eq 'Up')) {
    $ip = Get-NetIPAddress -InterfaceIndex $c.InterfaceIndex -AddressFamily IPv4 |
          Where-Object { $_.IPAddress -notlike '169.254.*' } | Select-Object -First 1
    $txt.Add('  Mang    : ' + $c.Name + ' - ' + $(if ($ip) { $ip.IPAddress } else { 'chua co IP' }))
}
$thieu = @(Get-CimInstance Win32_PnPEntity | Where-Object { $_.ConfigManagerErrorCode -ne 0 })
$txt.Add('  Thiet bi thieu driver: ' + $thieu.Count)
# Thiet bi chua co driver thuong KHONG co Name (lab 26/09/2026: dong "- "
# trong) -> ghi ma phan cung de biet can tai driver gi.
foreach ($t in $thieu) {
    $ten = if ($t.Name) { $t.Name } else { '(chua co ten)' }
    $txt.Add('      - ' + $ten + '  [' + $t.PNPDeviceID + '] ma loi ' + $t.ConfigManagerErrorCode)
}
$txt -join "`r`n" | Out-File -FilePath $OutFile -Encoding UTF8
# Ban DAY DU (ca muc chua dat) cho ky thuat tra loi - cua so va file .txt chi
# hien viec da xong theo yeu cau quản trị viên, nen muc hong khong duoc mat dau vet.
try { $ketQua | ConvertTo-Json -Depth 3 |
      Out-File -FilePath (Join-Path $OutDir 'bao-cao-day-du.json') -Encoding UTF8 } catch { }

# ---------- Cua so bao cao ----------
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

# Ten bien la $frm chu khong phai $f: cac doan kiem tra rieng o tren co
# dung bien $f (vd Get-WindowsOptionalFeature), de trung ten thi rat kho
# lan ra khi hong.
$frm = New-Object System.Windows.Forms.Form
$frm.Text = 'Console System - Những việc đã làm trên máy này'
$frm.Size = New-Object System.Drawing.Size(940, 720)
$frm.StartPosition = 'CenterScreen'
$frm.BackColor = [System.Drawing.Color]::FromArgb(248, 249, 251)
$frm.TopMost = $true
$frm.MinimumSize = New-Object System.Drawing.Size(700, 480)

# --- Dai mau tren cung: LUON XANH - bao cao gio chi liet ke viec DA LAM,
# khong con danh sach "chua dat" de doi mau canh bao theo nua (xem ly do
# that o cho DoNhom ben duoi).
$mauNen = [System.Drawing.Color]::FromArgb(22, 128, 70)
$head = New-Object System.Windows.Forms.Panel
$head.Dock = 'Top'; $head.Height = 96; $head.BackColor = $mauNen
$frm.Controls.Add($head)

$lblTo = New-Object System.Windows.Forms.Label
$lblTo.Text = "Đã làm xong $soDat việc"
$lblTo.Font = New-Object System.Drawing.Font('Segoe UI', 19, [System.Drawing.FontStyle]::Bold)
$lblTo.ForeColor = [System.Drawing.Color]::White
$lblTo.AutoSize = $true; $lblTo.Location = New-Object System.Drawing.Point(22, 16)
$head.Controls.Add($lblTo)
if ($canChuY.Count -gt 0) {
    $head.BackColor = [System.Drawing.Color]::FromArgb(176, 48, 40)
    $lblTo.Text = "Đã làm xong $soDat việc - CHƯA VÀO DOMAIN"
}

$lblPhu = New-Object System.Windows.Forms.Label
$lblPhu.Text = "May: $env:COMPUTERNAME     Kich ban: $TEN_KICHBAN     " + (Get-Date -Format 'yyyy-MM-dd HH:mm')
$lblPhu.Font = New-Object System.Drawing.Font('Segoe UI', 10)
$lblPhu.ForeColor = [System.Drawing.Color]::FromArgb(232, 240, 236)
$lblPhu.AutoSize = $true; $lblPhu.Location = New-Object System.Drawing.Point(24, 58)
$head.Controls.Add($lblPhu)

# --- Thanh nut duoi cung (phai them TRUOC bang ket qua)
# THU TU THEM QUAN TRONG: WinForms dock theo z-order, control them SAU
# nam duoi cung z-order va duoc dock SAU CUNG. Control Dock='Fill' phai
# la cai them SAU CUNG thi no moi chiem dung phan con lai; them no o
# giua thi hai thanh Top/Bottom se de len no.
$foot = New-Object System.Windows.Forms.Panel
$foot.Dock = 'Bottom'; $foot.Height = 58
$foot.BackColor = [System.Drawing.Color]::FromArgb(238, 240, 244)
$frm.Controls.Add($foot)

$lblFile = New-Object System.Windows.Forms.Label
$lblFile.Text = 'Da luu ban day du vao: ' + $OutFile
$lblFile.Font = New-Object System.Drawing.Font('Segoe UI', 9)
$lblFile.ForeColor = [System.Drawing.Color]::FromArgb(90, 95, 105)
$lblFile.AutoSize = $true; $lblFile.Location = New-Object System.Drawing.Point(18, 20)
$foot.Controls.Add($lblFile)

$btnMo = New-Object System.Windows.Forms.Button
$btnMo.Text = 'Mo file bao cao'; $btnMo.Size = New-Object System.Drawing.Size(140, 34)
$btnMo.Font = New-Object System.Drawing.Font('Segoe UI', 10)
$btnMo.Anchor = 'Top,Right'
$btnMo.Location = New-Object System.Drawing.Point(($foot.Width - 300), 12)
$btnMo.Add_Click({ Start-Process notepad.exe $OutFile })
$foot.Controls.Add($btnMo)

$btnDong = New-Object System.Windows.Forms.Button
$btnDong.Text = 'Dong'; $btnDong.Size = New-Object System.Drawing.Size(130, 34)
$btnDong.Font = New-Object System.Drawing.Font('Segoe UI', 10, [System.Drawing.FontStyle]::Bold)
$btnDong.Anchor = 'Top,Right'
$btnDong.Location = New-Object System.Drawing.Point(($foot.Width - 150), 12)
$btnDong.Add_Click({ $frm.Close() })
$foot.Controls.Add($btnDong)

# --- Bang ket qua (them SAU CUNG vi Dock='Fill')
$lv = New-Object System.Windows.Forms.ListView
$lv.View = 'Details'; $lv.FullRowSelect = $true; $lv.GridLines = $false
$lv.Dock = 'Fill'; $lv.Font = New-Object System.Drawing.Font('Segoe UI', 10)
$lv.BorderStyle = 'None'
# WinForms dock control CUOI danh sach truoc -> Fill them sau cung lai bi dock
# truoc va chiem ca form, dai tren/duoi de len chu. BringToFront dua no len
# dau danh sach = dock SAU CUNG, chi chiem phan con lai (xem duoi).
$lv.Columns.Add('Trang thai', 110) | Out-Null
$lv.Columns.Add('Hang muc', 400) | Out-Null
$lv.Columns.Add('Thuc te tren may', 380) | Out-Null

$xanh = [System.Drawing.Color]::FromArgb(20, 115, 62)
$do   = [System.Drawing.Color]::FromArgb(178, 40, 40)
$xam  = [System.Drawing.Color]::FromArgb(130, 130, 140)

# DO THEO 3 PHAN, PHAN "DA LAM" LEN DAU TIEN.
#
# LY DO THAT (quản trị viên: "anh muon bao cao la nhung gi no DA LAM chu
# khong phai show nhung cai con lai"): truoc day cac muc do theo NHOM
# chuc nang, ma nhom dau tien lai la danh sach app go bo - neu go khong
# duoc thi mo bao cao ra la thay kin mot man hinh chu do "chua dat",
# phai keo mai moi thay nhung viec da lam duoc. Nhin vao tuong ca buoi
# cai hong, trong khi thuc te phan lon deu xong.
function DoNhom($tieuDe, $mau, $cacMuc) {
    if ($cacMuc.Count -eq 0) { return }
    $g = New-Object System.Windows.Forms.ListViewItem('')
    $g.SubItems.Add($tieuDe + "  ($($cacMuc.Count))") | Out-Null
    $g.SubItems.Add('') | Out-Null
    $g.Font = New-Object System.Drawing.Font('Segoe UI', 11, [System.Drawing.FontStyle]::Bold)
    $g.BackColor = $mau
    $lv.Items.Add($g) | Out-Null
    foreach ($r in $cacMuc) {
        $it = New-Object System.Windows.Forms.ListViewItem($r.TrangThai)
        $it.SubItems.Add('     ' + $r.Nhan) | Out-Null
        $it.SubItems.Add($r.ChiTiet) | Out-Null
        if ($r.Dat -eq $true) { $it.ForeColor = $xanh }
        elseif ($r.Dat -eq $false) { $it.ForeColor = $do }
        else { $it.ForeColor = $xam }
        $lv.Items.Add($it) | Out-Null
    }
}

# CHI HIEN VIEC DA LAM XONG.
#
# LY DO THAT (quản trị viên: "anh chi can no xuat ra nhung gi no da lam
# thoi"): ban truoc do van con hien them nhom "CAN XEM LAI" va "KHONG
# TU KIEM DUOC" ben duoi - dai va roi mat, trong khi dieu quản trị viên can
# chi la xac nhan may da lam xong nhung gi. Bo han 2 nhom kia khoi cua
# so va khoi file .txt (van con dem so trong dong tieu de neu co viec
# chua xong, khong giau hoan toan - xem $lblTo.Text ben duoi).
DoNhom 'CẦN XEM LẠI' ([System.Drawing.Color]::FromArgb(248, 214, 210)) `
       @($ketQua | Where-Object { $_.Nhan -eq 'Gia nhập domain' -and $_.Dat -ne $true })
DoNhom 'ĐÃ LÀM XONG' ([System.Drawing.Color]::FromArgb(214, 240, 222)) `
       @($ketQua | Where-Object { $_.Dat -eq $true })
$frm.Controls.Add($lv)
$lv.BringToFront()

$frm.AcceptButton = $btnDong
[void]$frm.ShowDialog()
"""
    return (f"$TEN_KICHBAN = {_ps_chuoi(ten_kb)}\n\n" + bang + than)

def _lenh_kiem_tra_card_mang():
    r"""
    Doan deploy.cmd (nhay toi bang goto kiem_tra_card, quay ve
    sau_kiem_tra_card): liet ke card mang PCI (CompatibleIDs co "PCI\CC_02")
    va card nao KHONG co gia tri Driver = chua nap duoc driver. Chi dung
    reg.exe + find.exe (WinPE KHONG co findstr/powershell - da kiem tra trong
    boot.wim Win10/Win11). Tat ca card deu thieu driver -> bao loi NGAY, neu
    ten card thuong gap (VMware VMXNET3, Intel I225/I226, virtio) kem cach sua.

    Thuc te trong boot.wim Win10/Win11 (kiem 26/09/2026): KHONG co VMXNET3
    (15AD:07B0), Intel I225/I226, virtio; I219-V doi moi thieu. Co: E1000
    (8086:100F), e1000e 82574L, Realtek 8168/8125, Broadcom, Hyper-V.
    """
    return [
        ":kiem_tra_card_cuoi",
        "ipconfig >> %LOG% 2>&1",
        ":kiem_tra_card",
        "echo === kiem tra card mang co driver (lan %CHO%) === >> %LOG%",
        "set NICCO=0",
        "set NICTHIEU=0",
        'for /f "delims=" %%D in (\'reg query HKLM\\SYSTEM\\CurrentControlSet\\Enum\\PCI /s /f "PCI\\CC_02" /d 2^>nul ^| find /i "HKEY_"\') do call :xet_card "%%D"',
        "echo     card mang PCI: %NICCO%, thieu driver: %NICTHIEU% >> %LOG%",
        # Het gio: co card co driver ma khong thong / khong thay card nao ->
        # loi mang (khong quay lai vong cho nua).
        "if %CHO% GEQ 75 if %NICCO%==0 goto loi_mang_khong_thong",
        "if %CHO% GEQ 75 if not %NICCO%==%NICTHIEU% goto loi_mang_khong_thong",
        "if %NICCO%==0 goto sau_kiem_tra_card",
        "if %NICCO%==%NICTHIEU% goto canh_bao_driver",
        "goto sau_kiem_tra_card",
        "",
        ":canh_bao_driver",
        "if %CHO% GEQ 75 goto thieu_driver",
        "echo     (card mang dang nap driver - co may mat 1-2 phut, van dang cho...)",
        "goto sau_kiem_tra_card",
        "",
        ":het_gio_mang",
        # Het gio: kiem lai card mot lan cuoi - thieu driver thi bao ten card,
        # co driver ma van khong thong thi la loi mang/DHCP.
        "goto kiem_tra_card_cuoi",
        "",
        ":xet_card",
        "set /a NICCO+=1",
        'reg query "%~1" /v Driver >nul 2>&1',
        "if not errorlevel 1 goto :eof",
        "set /a NICTHIEU+=1",
        # Trong ngoac kep: ma phan cung co "&" (VEN_..&DEV_..) - khong co ngoac
        # thi cmd cat lenh tai "&" va chay phan con lai nhu 1 lenh.
        # Chi hien len man hinh luc HET GIO (luc giay 30 card nap cham van con
        # thieu - hien ra lam nguoi dung hoang du mot lat sau van chay).
        'if %CHO% GEQ 75 echo     [THIEU DRIVER] "%~1"',
        'echo [THIEU DRIVER] "%~1" >> %LOG%',
        "goto :eof",
        "",
        ":thieu_driver",
        "echo.",
        "echo  LOI: card mang cua may nay CHUA CO DRIVER trong WinPE (dong [THIEU DRIVER] o tren).",
        "echo    VEN_15AD^&DEV_07B0 = VMware VMXNET3: tat may ao, doi Adapter Type sang E1000E,",
        "echo        hoac tai goi vmxnet3 (Microsoft Update Catalog) vao muc Driver cho anh boot.",
        "echo    VEN_8086^&DEV_125x / 15F2 / 15F3 / 3100 = Intel I225/I226 2.5G;",
        "echo    VEN_1AF4 = virtio (may ao KVM/Proxmox) - nap driver vao muc Driver cho anh boot.",
        "goto loi_thieu_driver",
    ]

def _lenh_khong_thay_o(d):
    r"""
    Doan deploy.cmd khi diskpart KHONG thay o dia can cai: liet ke bo dieu
    khien o dia PCI (CompatibleIDs "PCI\CC_01") chua co driver va neu ten
    nhung loai hay gap. Chi dung reg/find (WinPE khong co findstr/powershell).
    """
    so = d.get("o_dia_so", "0")
    return [
        ":khong_thay_o",
        "echo === KHONG THAY O DIA - kiem tra bo dieu khien o === >> %LOG%",
        'for /f "delims=" %%D in (\'reg query HKLM\\SYSTEM\\CurrentControlSet\\Enum\\PCI /s /f "PCI\\CC_01" /d 2^>nul ^| find /i "HKEY_"\') do call :xet_o "%%D"',
        "echo.",
        f"echo  LOI: WinPE KHONG THAY o dia so {so} (xem danh sach 'list disk' trong log).",
        "echo    Thuong do bo dieu khien o dia chua co driver trong WinPE:",
        "echo    VEN_1000^&DEV_0030 = VMware LSI Logic Parallel: sua file .vmx",
        'echo        scsi0.virtualDev = "lsisas1068"  (LSI SAS) hoac dung SATA/NVMe.',
        "echo    VEN_15AD^&DEV_07C0 = VMware PVSCSI (Win10 PE khong co driver).",
        "echo    VEN_8086 RAID/VMD (laptop Intel doi moi): BIOS doi RAID/VMD sang AHCI",
        "echo        hoac nap driver Intel RST vao muc Driver cho anh boot.",
        f"set BUOC=Khong thay o dia so {so} - bo dieu khien o dia chua co driver (xem tren)",
        "goto bao_loi",
        "",
        ":xet_o",
        'reg query "%~1" /v Driver >nul 2>&1',
        "if not errorlevel 1 goto :eof",
        'echo     [O DIA THIEU DRIVER] "%~1"',
        'echo [O DIA THIEU DRIVER] "%~1" >> %LOG%',
        "goto :eof",
    ]
