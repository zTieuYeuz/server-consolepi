# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Bo dung PowerShell cho Quan ly agent (chay tren may tram qua agent Console, quyen SYSTEM). CHUA chay tren Windows that: moi script duoc ghi ra
~/hop-thu/agent-1/ps1/ de ben dieu phoi chay thu. Giao thuc dau ra: dong cuoi 'KQ|<MA>|<chi tiet>'. Khong script nao chua khoa/token: khoa di bang TEP
(doc roi xoa ngay), khong bat nhat ky MSI chi tiet (/l*v). Gia tri chen vao script chi lay tu danh muc (tin cay) hoac do Console tu sinh (hex)."""
import ipaddress
import re

from consolesystem.features.uem import uem_agent_dm as DM

_RE_DIR = re.compile(r"[0-9a-f]{16}")
_MA_BIET = set(DM.DANH_MUC)
_RE_MA_MAY = re.compile(r"[0-9A-Za-z]{1,16}")
SAO_LUU = "sao-luu\\"
MA_KQ = ("OK", "OK_KHOI_DONG", "OK_MAT_DONG", "CAU_HINH", "DA_CO", "DA_GO", "CO_SAN", "SAI_SHA", "SAI_CHU_KY", "MSI", "DV_HONG", "LOI")


_AN_TOAN = ("function AnToan($p) { if (-not (Test-Path -LiteralPath $p)) { return $false }\n"
            "  $i = Get-Item -LiteralPath $p -Force; if ($i.Attributes -band [IO.FileAttributes]::ReparsePoint) { return $false }\n"
            "  $o = (Get-Acl -LiteralPath $p).GetOwner([System.Security.Principal.SecurityIdentifier]).Value\n"
            "  return ($o -eq 'S-1-5-18' -or $o -eq 'S-1-5-32-544') }\n"
            # Split-Path -LiteralPath mac dinh tra thu muc cha; PowerShell 5.1 KHONG cho kem -Parent (khac nhom tham so -> loi)
            # tep an toan = chinh tep khong phai lien ket + 3 thu muc tren no (thu muc tam, agent-ql, ConsoleSystem) deu do SYSTEM/Administrators, khong lien ket:
            # nguoi dung thuong khong doi ten / thay the duoc thu muc nao giua luc kiem va luc chay
            "function AnToanTep($f) { if (-not (Test-Path -LiteralPath $f)) { return $false }\n"
            "  if ((Get-Item -LiteralPath $f -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { return $false }\n"
            "  $d = Split-Path -LiteralPath $f\n"
            "  for ($i = 0; $i -lt 3; $i++) { if (-not $d -or -not (AnToan $d)) { return $false }; $d = Split-Path -LiteralPath $d }\n"
            "  return $true }\n")


def _q(s):
    return "'" + str(s).replace("'", "''") + "'"


def _dich_vu_nhan(a):
    """Moi ten dich vu cua agent (ke ca ban cu co san) de NHAN RA da cai; dich vu Console khoi dong / cho la a['dich_vu']."""
    return a.get("dich_vu_nhan") or (a["dich_vu"],)


def thu_muc_tam(rid):
    if not _RE_DIR.fullmatch(rid or ""):
        raise ValueError("tên thư mục tạm không hợp lệ")
    return DM.THU_MUC_MAY + "\\" + rid


def ps_tham_do():
    """In 'MAY|<ten may>' va moi agent 'AG|<ma>|<chay|dung|chua>|<phien ban>|<da quan 0/1>' (da quan = co dau Console da cai tren may)."""
    dong = []
    for ma, a in DM.DANH_MUC.items():
        dong.append(f"Doc {_q(ma)} @({','.join(_q(x) for x in _dich_vu_nhan(a))}) {_q(a['tep_ban'])}")
    return ("$ErrorActionPreference = 'SilentlyContinue'\n'MAY|' + $env:COMPUTERNAME\n" + _AN_TOAN +
            "function Doc($id, $dv, $tep) {\n"
            "  $s = $null; foreach ($n in $dv) { $s = Get-Service -Name $n -ErrorAction SilentlyContinue | Select-Object -First 1; if ($s) { break } }\n"
            "  $ban = ''; if (Test-Path -LiteralPath $tep) { $ban = (Get-Item -LiteralPath $tep).VersionInfo.ProductVersion }\n"
            "  $tt = 'chua'; if ($s) { if ($s.Status -eq 'Running') { $tt = 'chay' } else { $tt = 'dung' } } elseif ($ban) { $tt = 'dung' }\n"
            f"  $mk = 0; if ((AnToan (Split-Path -LiteralPath {_q(DM.THU_MUC_MAY)})) -and (AnToan {_q(DM.THU_MUC_MAY)})) {{ $mk = [int](Test-Path -LiteralPath (Join-Path {_q(DM.THU_MUC_MAY)} ($id + '.ok'))) }}\n"
            "  'AG|' + $id + '|' + $tt + '|' + $ban + '|' + $mk\n}\n" + "\n".join(dong))


def doc_tham_do(out):
    """(ten_may, {ma: {'tt','ban','da_quan'}}). Dong la bi bo qua."""
    ten, ag = "", {}
    for d in (out or "").splitlines():
        p = d.strip().split("|")
        if p[0] == "MAY" and len(p) >= 2:
            ten = p[1][:64]
        elif p[0] == "AG" and len(p) >= 5 and p[2] in ("chay", "dung", "chua") and p[1] in _MA_BIET:       # may tram la ke xau: khong nhan ma la / vo han muc
            ag[p[1]] = {"tt": p[2], "ban": p[3].strip().lstrip("vV")[:32], "da_quan": p[4] == "1"}
    return ten, ag


def _khoa_goc():
    """Dam bao thu muc goc cua Console tren may co that, chu so huu SYSTEM/Administrators, khong phai lien ket, quyen chi SYSTEM + Administrators. Sai: throw (dung)."""
    return (f"$g = {_q(DM.THU_MUC_MAY)}\n"
            "if (-not (AnToan (Split-Path -LiteralPath $g))) { throw 'Thư mục dữ liệu của agent Console có chủ sở hữu lạ, là liên kết hoặc chưa có, dừng.' }\n"
            "if (Test-Path -LiteralPath $g) { if (-not (AnToan $g)) { throw 'Thư mục làm việc của Console trên máy có chủ sở hữu lạ hoặc là liên kết, dừng.' } }\n"
            "else { New-Item -ItemType Directory -Path $g | Out-Null }\n"
            "& icacls.exe $g /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null\n"
            "if ($LASTEXITCODE -ne 0) { throw 'Không khóa được quyền thư mục tạm (icacls).' }\n"
            "if (-not (AnToan $g)) { throw 'Thư mục làm việc của Console không an toàn sau khi khóa quyền, dừng.' }\n")


def ps_chuan_bi(rid):
    """Tao thu muc tam rieng tren may, KHOA QUYEN truoc khi chep bo cai vao. Thu muc cha co san ma chu so huu la nguoi khac / la lien ket: DUNG (nguoi dung thuong
    khong the dat chu so huu la SYSTEM). Khong dua vao dau .ok neu thu muc khong an toan."""
    mo_coi = ("Get-ChildItem -LiteralPath $g -Directory -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^[0-9a-f]{16}$' -and $_.LastWriteTime -lt (Get-Date).AddHours(-6) } | "
              "ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }\n")        # thu muc tam bo lai khi may mat lien lac giua chung
    return ("$ErrorActionPreference = 'Stop'\n" + _AN_TOAN + _khoa_goc() + mo_coi + f"$d = {_q(thu_muc_tam(rid))}\nNew-Item -ItemType Directory -Path $d | Out-Null\n'KQ|OK|' + $d")


def _kiem(tep, sha, hang):
    """Doan kiem: SHA-256 roi chu ky Authenticode (Valid + dung hang). Sai: XOA tep, in KQ roi dung (return)."""
    xoa = "Remove-Item -LiteralPath $f -Force -ErrorAction SilentlyContinue"
    return (f"$f = {_q(tep)}\n"
            f"if (-not (AnToanTep $f)) {{ {xoa}; 'KQ|LOI|Thư mục chứa bộ cài không an toàn (chủ lạ hoặc là liên kết), đã xóa tệp và không chạy.'; return }}\n"
            "$h = (Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash.ToLower()\n"
            f"if ($h -ne {_q(sha)}) {{ {xoa}; 'KQ|SAI_SHA|Bộ cài không khớp SHA-256, đã xóa.'; return }}\n"
            "$sg = Get-AuthenticodeSignature -LiteralPath $f\n"
            "$cn = ''; if ($sg.SignerCertificate) { $cn = $sg.SignerCertificate.GetNameInfo('SimpleName', $false) }\n"
            f"if ($sg.Status -ne 'Valid' -or -not $cn.StartsWith({_q(hang)}, [StringComparison]::OrdinalIgnoreCase)) "
            f"{{ {xoa}; 'KQ|SAI_CHU_KY|Chữ ký bộ cài không hợp lệ hoặc không đúng hãng, đã xóa.'; return }}\n")


def ps_kiem_tep(tep, sha, hang):
    return "$ErrorActionPreference = 'Stop'\n" + _AN_TOAN + _kiem(tep, sha, hang) + "'KQ|OK|'"


def _chan_co_san(a, ma, quan, che_do):
    """Kiem lai TREN MAY ngay truoc khi lam: agent co san ma Console chua quan (khong co dau 'da quan' va may chu khong xac nhan) -> tu choi."""
    return (f"$s = Get-Service -Name @({','.join(_q(x) for x in _dich_vu_nhan(a))}) -ErrorAction SilentlyContinue\n"
            f"$co = [bool]($s -or (Test-Path -LiteralPath {_q(a['tep_ban'])}))\n"
            + _AN_TOAN +
            f"$mk = (AnToan (Split-Path -LiteralPath {_q(DM.THU_MUC_MAY)})) -and (AnToan {_q(DM.THU_MUC_MAY)}) -and (Test-Path -LiteralPath (Join-Path {_q(DM.THU_MUC_MAY)} {_q(ma + '.ok')}))\n"
            f"$quan = {'$true' if quan else '$false'}\n"
            "if ($co -and -not $mk -and -not $quan) { 'KQ|CO_SAN|Máy đã có agent không do Console cài; Console không đụng vào.'; return }\n"
            + ("if ($co) { 'KQ|DA_CO|Đã cài sẵn.'; return }\n" if che_do == "cai" else "") +
            ("if (-not $co -and -not $mk) { 'KQ|DA_GO|Máy không có agent này.'; return }\n" if che_do == "go" else "") +
            ("if (-not $co) { 'KQ|LOI|Máy chưa cài agent này, không cập nhật được.'; return }\n" if che_do == "nang" else ""))


def chan_co_san(ma, quan, che_do):
    return _chan_co_san(DM.lay(ma), ma, quan, che_do)


kiem_doan = _kiem


def _dau_ma(ma):
    return f"$dau = Join-Path {_q(DM.THU_MUC_MAY)} {_q(ma + '.ok')}\n"


_CHO_DV = ("$ok = $false\nfor ($i = 0; $i -lt 30 -and -not $ok; $i++) {{ $sv = Get-Service -Name {dv} -ErrorAction SilentlyContinue\n"
           "  if ($sv -and $sv.Status -ne 'Running') {{ Start-Service -Name {dv} -ErrorAction SilentlyContinue }}\n"
           "  $sv = Get-Service -Name {dv} -ErrorAction SilentlyContinue; if ($sv -and $sv.Status -eq 'Running') {{ $ok = $true }} else {{ Start-Sleep 2 }} }}\n")


def tham_so_moi(a, ip, ma_may):
    """Tham so MSI cua lan CAI MOI (agent Zabbix): moi gia tri chen vao lenh phai dung dinh dang truoc, sai thi dung (ValueError)."""
    try:
        ipaddress.IPv4Address(ip)
    except ValueError as e:
        raise ValueError("địa chỉ Console không hợp lệ") from e
    if not _RE_MA_MAY.fullmatch(str(ma_may)):
        raise ValueError("mã máy không hợp lệ")
    return a["tham_so_moi"].format(IP=ip, MA="cs-" + ma_may, KHOA=a["khoa_tep"])


def _khoa_tep_cai(a, tk):
    """Chuyen khoa tu tk.dat vao khoa_tep: thu muc khoa quyen (chi SYSTEM + Administrators) TRUOC khi ghi khoa, roi khoa quyen tep. Loi: throw (finally xoa thu muc khoa)."""
    kt = a["khoa_tep"]
    kd = kt.rsplit("\\", 1)[0]
    return (f"$kd = {_q(kd)}; $kt = {_q(kt)}\n"
            "if (Test-Path -LiteralPath $kd) { if (-not (AnToan $kd)) { throw 'Thư mục khóa Zabbix có chủ sở hữu lạ hoặc là liên kết, dừng.' } } else { New-Item -ItemType Directory -Path $kd | Out-Null }\n"
            "$xoaKhoa = $true\n"
            "& icacls.exe $kd /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null\n"
            "if ($LASTEXITCODE -ne 0) { throw 'Không khóa được quyền thư mục khóa (icacls).' }\n"
            "if (-not (AnToan $kd)) { throw 'Thư mục khóa không an toàn sau khi khóa quyền, dừng.' }\n"
            f"Copy-Item -LiteralPath {_q(tk)} -Destination $kt -Force\nRemove-Item -LiteralPath {_q(tk)} -Force\n"
            "& icacls.exe $kt /inheritance:r /grant:r '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null\n"
            "if ($LASTEXITCODE -ne 0) { throw 'Không khóa được quyền tệp khóa (icacls).' }\n")


_DONG_CH = ("function DongCH($f) { Get-Content -LiteralPath $f -ErrorAction SilentlyContinue | ForEach-Object { $_.Trim() } | Where-Object { $_ -match '^[A-Za-z][A-Za-z0-9_.]*\\s*=' } }\n")


def _nang_truoc(a):
    """Nang cap: sao luu conf TRUOC (ban 7.0 -> 8.0 giu Server/Hostname/TLS nhung lam roi dong nguoi dung tu them: UserParameter, Timeout)."""
    return (_khoa_goc() + f"$cf = {_q(a['tep_cau_hinh'])}\n$sl = Join-Path {_q(DM.THU_MUC_MAY)} 'sao-luu\\zabbix'\n"
            "New-Item -ItemType Directory -Force -Path $sl | Out-Null\n$bk = Join-Path $sl 'zabbix_agent2.conf.truoc-nang'\n"
            "if (Test-Path -LiteralPath $cf) { Copy-Item -LiteralPath $cf -Destination $bk -Force }\n"
            "if (-not (Test-Path -LiteralPath $bk)) { 'KQ|LOI|Không sao lưu được cấu hình agent Zabbix cũ, dừng và không nâng cấp.'; return }\n" + _DONG_CH)


def _kiem_conf(a, nang):
    """Sau cai / nang: conf phai co DUNG MOT dong TLSPSKFile tro ve tep khoa (TLSPSKFILE khong kem TLSPSKVALUE la GIA DINH, chua thu tren Windows that)."""
    tro = (f"$cf = {_q(a['tep_cau_hinh'])}\n$kt = {_q(a['khoa_tep'])}\n" if not nang else f"$kt = {_q(a['khoa_tep'])}\n")
    ban_sl = " Bản sao lưu cấu hình cũ: ' + $bk + '." if nang else ""
    return (tro + "$dong = @(Get-Content -LiteralPath $cf -ErrorAction SilentlyContinue | Where-Object { $_ -match '^\\s*TLSPSKFile\\s*=' })\n"
            "if ($dong.Count -ne 1 -or -not (Test-Path -LiteralPath $kt) -or (($dong[0] -replace '^\\s*TLSPSKFile\\s*=\\s*', '').Trim().Trim('\"') -ne $kt)) "
            f"{{ 'KQ|CAU_HINH|Cấu hình agent Zabbix không có đúng dòng TLSPSKFile trỏ về tệp khóa.{ban_sl}'; return }}\n")


def ps_cai_msi(ma, rid, che_do, quan, them=""):
    """Cai/nang cap agent dang MSI: kiem lai SHA + chu ky, (cai moi) doc khoa MSI tu tep roi XOA tep (hoac, agent co khoa_tep: chuyen tep khoa vao thu muc da khoa quyen),
    msiexec /qn (KHONG /l*v), tu khoi dong dich vu, ghi dau 'da quan'. `them` = tham so MSI chi cua lan cai moi (da kiem dinh dang boi tham_so_moi)."""
    a = DM.lay(ma)
    d = thu_muc_tam(rid)
    tep, tk = d + "\\bo-cai.msi", d + "\\tk.dat"
    khoa = ""
    if che_do == "cai" and a["khoa_msi"]:
        khoa = (f"$t = (Get-Content -LiteralPath {_q(tk)} -Raw).Trim()\nRemove-Item -LiteralPath {_q(tk)} -Force\n"
                f"$arg = $arg + ' {a['khoa_msi']}=\"' + $t + '\"'\n")
    arg = a["tham_so_cai"].replace("{TEP}", tep) + (them if che_do == "cai" else "")
    tep_khoa = bool(a.get("khoa_tep"))
    truoc = (_khoa_tep_cai(a, tk) if che_do == "cai" else _nang_truoc(a)) if tep_khoa else ""
    kiem_cf = _kiem_conf(a, che_do != "cai") if tep_khoa else ""
    if tep_khoa and che_do == "cai":
        ket = "  if (@(3010, 1641) -contains $c) { 'KQ|OK_KHOI_DONG|' + $c } else { 'KQ|OK|' + $c }\n"
    elif tep_khoa:      # nang: dong Khoa=Gia tri co truoc ma khong con sau nang thi bao (khong tu ghep lai)
        ket = ("  $moi = @(DongCH $cf); $mat = @(DongCH $bk | Where-Object { $moi -cnotcontains $_ })\n"
               "  if ($mat.Count -gt 0) { 'KQ|OK_MAT_DONG|' + $mat.Count + '|' + $bk; return }\n"
               "  if (@(3010, 1641) -contains $c) { 'KQ|OK_KHOI_DONG|' + $c } else { 'KQ|OK|' + $c }\n")
    else:
        ket = "  if (@(3010, 1641) -contains $c) { 'KQ|OK_KHOI_DONG|' + $c } else { 'KQ|OK|' + $c }\n"
    xoa_khoa = "if ($xoaKhoa) { Remove-Item -LiteralPath $kd -Recurse -Force -ErrorAction SilentlyContinue }\n" if tep_khoa and che_do == "cai" else ""
    xong_khoa = "  $xoaKhoa = $false\n" if tep_khoa and che_do == "cai" else ""
    return ("$ErrorActionPreference = 'Stop'\n" + _chan_co_san(a, ma, quan, che_do) + ("$xoaKhoa = $false\n" if xoa_khoa else "") +
            f"try {{\n{_kiem(tep, a['sha256'], a['hang_ky'])}" + truoc + f"$arg = {_q(arg)}\n" + khoa +
            "$p = Start-Process -FilePath msiexec.exe -ArgumentList $arg -Wait -PassThru -WindowStyle Hidden\n$t = $null; $arg = $null\n$c = $p.ExitCode\n"
            f"if ({_ps_ok(a)} -contains $c) {{\n" + xong_khoa + _dau_ma(ma) + "  Set-Content -LiteralPath $dau -Value (Get-Date -Format s)\n" + kiem_cf + _CHO_DV.format(dv=_q(a["dich_vu"])) +
            "  if (-not $ok) { 'KQ|DV_HONG|Đã cài nhưng dịch vụ không tự chạy được.'; return }\n" + ket +
            "} else { 'KQ|MSI|' + $c }\n"
            f"}} finally {{ {xoa_khoa}Remove-Item -LiteralPath {_q(d)} -Recurse -Force -ErrorAction SilentlyContinue }}")


def _ps_ok(a):
    return "@(" + ",".join(str(x) for x in a["ma_thoat_ok"]) + ")"


def ps_go(ma, quan):
    """Go agent: tu choi neu la agent co san; sao luu cau hinh; go bang msiexec /x (MSI) hoac lenh go cua hang (exe); don thu muc con sot; xoa dau 'da quan'."""
    a = DM.lay(ma)
    sl = "".join(f"if (Test-Path -LiteralPath {_q(p)}) {{ Copy-Item -LiteralPath {_q(p)} -Destination $sl -Force }}\n" for p in a["sao_luu"])
    if a["loai"] == "msi":
        go = ("$g = $null; foreach ($k in 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall', 'HKLM:\\SOFTWARE\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall') {\n"
              f"  Get-ChildItem $k -ErrorAction SilentlyContinue | ForEach-Object {{ if ((Get-ItemProperty $_.PSPath).DisplayName -like {_q(a['ten_go'])}) {{ $g = $_.PSChildName }} }} }}\n"
              "if (-not $g) { 'KQ|LOI|Không tìm thấy mục gỡ cài đặt của agent.'; return }\n"
              f"$p = Start-Process -FilePath msiexec.exe -ArgumentList ({_q(a['tham_so_go'])}.Replace('{{MA}}', $g)) -Wait -PassThru -WindowStyle Hidden\n$c = $p.ExitCode\n")
    else:
        go = ("$u = $null; foreach ($k in 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall', 'HKLM:\\SOFTWARE\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall') {\n"
              f"  Get-ChildItem $k -ErrorAction SilentlyContinue | ForEach-Object {{ $x = Get-ItemProperty $_.PSPath; if ($x.DisplayName -like {_q(a['ten_go'])}) {{ $u = $x.UninstallString }} }} }}\n"
              f"$exe = {_q(a['tep_ban'])}\nif (-not (Test-Path -LiteralPath $exe)) {{ if ($u) {{ $exe = ($u -replace '\"', '') -replace ' --uninstall.*$', '' }} }}\n"
              f"$p = Start-Process -FilePath $exe -ArgumentList {_q(a['tham_so_go'])} -Wait -PassThru -WindowStyle Hidden\n$c = $p.ExitCode\n"
              # bo go RustDesk 1.5.0 tra ma 1 du da go sach (thu that 22/12/2026): xet ket qua tren may, khong tin ma thoat
              "$con = $true\nfor ($i = 0; $i -lt 20 -and $con; $i++) { Start-Sleep 2\n"
              f"  $con = [bool]((Get-Service -Name {_q(a['dich_vu'])} -ErrorAction SilentlyContinue) -or (Test-Path -LiteralPath {_q(a['tep_ban'])})) }}\n"
              "if ($con) { 'KQ|LOI|Đã chạy lệnh gỡ (mã ' + $c + ') nhưng agent vẫn còn trên máy.'; return }\n$c = 0\n")
    don = "".join(
        f"if (Test-Path -LiteralPath {_q(p)}) {{ if ({'$true' if p == a['don_sau_go'][0] and a['loai'] == 'msi' else '$false'}) {{ if (-not (Get-ChildItem -LiteralPath {_q(p)} -Force -Recurse -File -ErrorAction SilentlyContinue)) {{ Remove-Item -LiteralPath {_q(p)} -Recurse -Force -ErrorAction SilentlyContinue }} }} "
        f"else {{ Remove-Item -LiteralPath {_q(p)} -Recurse -Force -ErrorAction SilentlyContinue }} }}\n" for p in a["don_sau_go"])
    return ("$ErrorActionPreference = 'Stop'\n" + _chan_co_san(a, ma, quan, "go") + _khoa_goc() + _dau_ma(ma) +
            f"$sl = Join-Path {_q(DM.THU_MUC_MAY)} {_q(SAO_LUU + ma)}\nNew-Item -ItemType Directory -Force -Path $sl | Out-Null\n" + sl + "$c = 0\nif ($co) {\n" + go + "}\n" +
            f"if ({_ps_ok(a)} -contains $c -or $c -eq 1605) {{\n" + don + "  Remove-Item -LiteralPath $dau -Force -ErrorAction SilentlyContinue\n"
            "  if (@(3010, 1641) -contains $c) { 'KQ|OK_KHOI_DONG|' + $c } else { 'KQ|OK|' + $c }\n} else { 'KQ|MSI|' + $c }")


def ps_dau_da_quan(ma, rid):
    """Sau khi cai bang script rieng (RustDesk): ghi dau 'da quan' va don thu muc tam."""
    return ("$ErrorActionPreference = 'Stop'\n" + _AN_TOAN + _khoa_goc() + _dau_ma(ma) + "Set-Content -LiteralPath $dau -Value (Get-Date -Format s)\n"
            f"Remove-Item -LiteralPath {_q(thu_muc_tam(rid))} -Recurse -Force -ErrorAction SilentlyContinue\n'KQ|OK|'")


def ps_don_tam(rid):
    d = _q(thu_muc_tam(rid))
    return (f"Remove-Item -LiteralPath {d} -Recurse -Force -ErrorAction SilentlyContinue\n"
            f"if (Test-Path -LiteralPath {d}) {{ 'KQ|LOI|Chưa dọn hết thư mục tạm trên máy.' }} else {{ 'KQ|OK|' }}")


def doc_kq(out, err=""):
    """('MA', chi tiet) tu dong 'KQ|...' cuoi cung. Khong co -> ('LOI', loi dep)."""
    for d in reversed((out or "").splitlines()):
        p = d.strip().split("|", 2)
        if p[0] == "KQ" and len(p) >= 2 and p[1] in MA_KQ:
            return p[1], (p[2] if len(p) > 2 else "")
    return "LOI", (err or out or "Máy không trả kết quả.").strip()[-300:]


# ma loi MSI -> noi dung de hieu (1618 = dang ban: thu lai, khong phai loi that)
MSI_LOI = {
    1603: "Bộ cài báo lỗi nghiêm trọng khi cài (mã 1603). Xem nhật ký Windows Installer trên máy.",
    1618: "Windows đang bận cài phần mềm khác (mã 1618), sẽ thử lại sau.",
    1619: "Máy không mở được tệp bộ cài (mã 1619).",
    1620: "Tệp bộ cài hỏng hoặc không đọc được (mã 1620). Máy không bị ảnh hưởng.",
    1625: "Chính sách của máy chặn việc cài đặt này (mã 1625).",
    1638: "Đã có phiên bản khác của phần mềm này (mã 1638).",
}


def noi_dung_msi(ma, chi_tiet):
    try:
        c = int(str(chi_tiet).split()[0])
    except (ValueError, IndexError):
        return "Bộ cài báo lỗi không rõ."
    return MSI_LOI.get(c, f"Bộ cài báo lỗi (mã {c}).")
