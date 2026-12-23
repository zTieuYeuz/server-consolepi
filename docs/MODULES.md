# Muc luc module (TU DONG SINH - khong sua tay)

Sinh boi `tools/tao-tai-lieu-module.py` tu docstring dau moi file. Kien truc va quy tac: xem `KIEN-TRUC.md`; thuat ngu: `TU-DIEN.md`.

## `consolesystem/core`

| File | Dong | Vai tro |
|---|---:|---|
| `cauhinh.py` | 52 | config.json cua may (mat khau terminal, xoay man hinh, tuy chon...) - quyen 0600, ghi nguyen tu, khong am tham mat khi file hong. |
| `chongdoan.py` | 256 | Chong doan mat khau dang nhap (2.0.8 V2-1): dem that bai theo TEN dang nhap va theo IP, khoa tam co he so tang dan. |
| `chuoi_ps.py` | 7 | Quote chuoi cho PowerShell (dung chung cho moi noi sinh lenh PS). |
| `chuyen_nguoidung.py` | 161 | 2.0.10 GD3: CHUYEN DU LIEU 2.0.9 -> kho nguoi dung moi. Dung chung cho migration so 2 (core/dichuyen.py) va LUOI AN TOAN luc khoi dong (app.py). |
| `dichuyen.py` | 468 | Khung MIGRATION co so phien ban cho thu muc du lieu (2.0, buoc A2). |
| `duongdan.py` | 182 | Console Pi - NOI DUY NHAT khai bao duong dan. |
| `errlog.py` | 189 | Console Pi - Nhat ky loi tap trung |
| `esc.py` | 43 | Thoat ky tu dac biet khi nhung chuoi vao HTML/XML. Truoc day co 12 ban `_esc` rai trong ui/ voi 4 HANH VI KHAC NHAU nhe |
| `frigate.py` | 898 | Camera (Frigate NVR) trong "He thong dich vu": Docker host-network, chi nghe loopback, nguon rieng HTTPS cong 8447 (nginx auth_request toi Console MOI yeu cau). |
| `giamsat.py` | 584 | GIAM SAT (Uptime Kuma 2.5.13 + ban va duong dan con) - NAM TRONG Console, cung nguon, khong cong/ten mien rieng. |
| `gomdulieu.py` | 81 | Gom MOI du lieu cua nguoi dung ve MOT thu muc (/var/lib/console-system) de sao luu chi can chep thu muc do (ke hoach 2.0, phan A). |
| `kho_phien.py` | 73 | KHO PHIEN DA LUU RIENG TUNG USER (data/phien/<chu>.json, 0600; 2.0.10 GD6). Tach ra core (2.0.11) de trang Phien ket noi (SSH/Telnet/Serial) |
| `khoa_serial.py` | 207 | KHOA CONG CONSOLE (serial) cho nguoi dung DAU TIEN lay cong. Khoa theo CONG VAT LY (phien tmux `console-<cong>`), khong theo phien da luu; nguoi giu = tai khoan |
| `lenh.py` | 53 | Chay lenh he thong AN TOAN: luon co timeout, khong bao gio nem ngoai le (tru khi check=True), tra ket qua co cau truc. |
| `magic_packet.py` | 129 | Gui goi tin danh thuc (Wake-on-LAN magic packet) - dich vu dung chung (tach tu wol.py o B3): chuan hoa MAC, liet ke card, gui 3 kieu. |
| `mat_khau_thiet_bi.py` | 34 | Mat khau thiet bi mang LUU RIENG TUNG USER (2.0.10 GD6): ma hoa AES-256-GCM bang khoa secrets/nguoi-dung.key (cung khoa bi mat MFA), AAD = 'chu:ma' -> chep goi  |
| `nguoidung.py` | 856 | KHO NGUOI DUNG 2.0.10 (giai doan 1: nen du lieu, CHUA noi vao dang nhap/cong quyen). |
| `nhatky.py` | 46 | Nhat ky dung chung: ghi ra stderr de systemd/journald gom (`journalctl -u console-system-dashboard`). Dinh dang giu kieu '[ten] noi dung'. |
| `phan_quyen.py` | 288 | BANG QUYEN 2.0.10 (giai doan 2: CHUA noi vao cong): route -> chuc nang -> muc, va MOT ham quyet_dinh duy nhat cho ca Flask (before_request) lan nginx /_auth. |
| `phancung.py` | 319 | Console Pi - Nhan biet phan cung: cong mang nao, may gi, nhiet do o dau. |
| `phathanh.py` | 547 | Ban phat hanh (releases/) + `current` + console-system-apply (2.0, buoc A6). |
| `phien_co_chu.py` | 230 | PHIEN KET NOI CO CHU (2.0.10 GD6). Mot phien dang mo (SSH/Telnet toi thiet bi mang) thuoc ve MOT nguoi dung; ve phien ngau nhien 16 hex gan voi chu. |
| `rbac.py` | 294 | PHAN QUYEN (RBAC) - 2.0.7: registry + bang nguoi dung + vai tro. Buoc 1 = che do GHI NHAN; buoc 2 = CHAN (mac dinh bat; dat bien moi truong |
| `serial_may_khach.py` | 219 | Nhat ky phien "Console may khach" (2.0.15): trinh duyet noi truc tiep voi day console cam vao MAY NGUOI DUNG (Web Serial), Console chi NHAN nhat ky. |
| `sqlite.py` | 103 | Ket noi SQLite dung chung (B1b): MOT file `console.db` cho du lieu LON va TANG DAN (bao cao may, lich su tac vu, trang thai chay...). |
| `store.py` | 183 | Kho du lieu JSON NGUYEN TU va KHONG BAO GIO am tham mat du lieu (B1; xem KE-HOACH-2.0 muc B2b). |
| `store_sqlite.py` | 209 | KhoSqlite: cung giao dien doc()/ghi()/sua() nhu KhoJson nhung luu trong SQLite, CHI GHI PHAN DOI (B1b). |
| `taisan.py` | 12 | Doc TAI NGUYEN van ban (HTML/CSS/JS/PowerShell...) da tach ra khoi ma Python (B6): file nam o `consolesystem/assets/<duong dan>`. |
| `ten_mien.py` | 226 | Ten mien + chung chi Let's Encrypt (2.0.15, public qua modem chi mo 443). Chi Super Admin (route mac dinh-tu-choi, xem core/phan_quyen.py). |
| `tk_dulieu.py` | 232 | Trien khai phan mem - LOP DU LIEU (may, nhom may, tai khoan ma hoa, nhom tai nguyen, lich, kich ban). |
| `tmuxten.py` | 11 | Dich cua lenh tmux khop CHINH XAC ten phien (rà soát bảo mật-11): `-t ssh-admin` mac dinh khop TIEN TO nen nguoi dung 'admin' chua co phien co the gui phim/xem  |
| `token_tai.py` | 28 | Token tai file 1 lan cho may dich (Trien khai phan mem / Quan ly may tram) - tach tu tk_dongco.py o B3 de web.auth khong phai import tk_dongco. Trang thai nam t |
| `totp.py` | 54 | TOTP (RFC 6238, HMAC-SHA1, 6 chu so, 30 giay) bang thu vien chuan (hmac/hashlib), khong them goi. 2.0.10 giai doan 1. |
| `wazuh.py` | 1828 | WAZUH chay ngay tren may Console (Docker, 3 khoi: manager + indexer + dashboard), dua tren wazuh-docker v5.0.0 (single-node). |
| `wazuh_phien.py` | 143 | Wazuh qua ten phu (Cloudflare): cookie Console KHONG sang ten khac nen Console CHUYEN PHIEN mot lan. |
| `wazuh_syslog.py` | 293 | Syslog tu switch -> Wazuh 5.0. Manager 5.0 KHONG nhan syslog truc tiep (khong con <connection>syslog</connection>), nen: |
| `web_tls.py` | 374 | HTTPS cong 443 cho giao dien web (2.0.15). CA RIENG CHO WEB, tach han CA cua agent (uem_pki): nguoi dung cai CA nay vao may ho nen |
| `ws_cau.py` | 57 | [core] Dang ky "phien WebSocket" dung chung cau WebSocket 127.0.0.1:8895 (nginx /uem-vnc-ws/<ma>, da dang nhap moi vao duoc). |
| `zabbix.py` | 1022 | Zabbix (giam sat sau) trong "He thong dich vu": Docker host-network (Console tat iptables cua Docker), cong HTTPS rieng 8448 (nginx auth_request toi Console MOI |
| `zabbix_quyen.py` | 525 | Zabbix: dang nhap mot lan + phan quyen theo NHOM MAY. Console goi API Zabbix (loopback, kem ma bi mat cong) de: |

## `consolesystem/core/capnhat`

| File | Dong | Vai tro |
|---|---:|---|
| `danhmuc.py` | 63 | DANH MUC PHIEN BAN (C1): kho ky danh sach cac ban dang phat hanh cua tung kenh; may khach hoi dinh ky va chi tin danh muc: |
| `goi.py` | 322 | GOI CAP NHAT .cspkg (C1). |
| `khoa.py` | 190 | KHOA KY (C0). Ed25519; khoa RIENG duoc ma hoa bang mat khau (scrypt + AES-256-GCM) khi cat xuong dia; may khach chi giu khoa CONG KHAI. |
| `khoa_lenh.py` | 229 | KHOA / MO KHOA MAY BAN TU DONG (C6). |
| `may.py` | 247 | PHIA MAY KHACH cua he thong cap nhat (C3): cau hinh, hoi kho moi 24 gio, kiem danh muc, nho trang thai, bao "co ban moi" cho chuong. |
| `nangcap.py` | 600 | BO NANG CAP / HA CAP (C4, C5): may trang thai BEN VUNG chay TACH KHOI giao dien (don vi systemd rieng), moi buoc ghi ra dia TRUOC khi lam |
| `nguyenven.py` | 115 | CHONG CHINH SUA (C6): doi chieu TUNG FILE chuong trinh dang chay voi bang bam DA KY cua nha phat hanh. |

## `consolesystem/features/backup`

| File | Dong | Vai tro |
|---|---:|---|
| `saoluu.py` | 500 | Sao luu / Khoi phuc 2.0 (buoc A5) - chi cho BO CUC MOI (/var/lib/console-system, xem duongdan.py/dichuyen.py). |

## `consolesystem/features/deploy_os`

| File | Dong | Vai tro |
|---|---:|---|
| `apps_ro.py` | 129 | Tai khoan Samba CHI DOC cho WinPE-Apps qua mang (2.0.8 V3-3). |
| `datten.py` | 232 | Cach dat TEN MAY khi cai Windows qua mang (Deployment OS) - them 1.9.4. |
| `deployos.py` | 105 | Console Pi - Tab "Deployment OS" (trien khai he dieu hanh qua mang) |
| `doodia.py` | 407 | Console Pi - DO O DIA cua may khach qua PXE (CHI DOC, KHONG xoa gi). |
| `dos_chung.py` | 334 | Deploy OS - tien ich chung: duong dan an toan, liet ke file, luu tai len, ten khong dau. |
| `dos_driver.py` | 254 | Deploy OS - DRIVER: goi driver, chon cho boot, khop model, giai nen. |
| `dos_font.py` | 268 | Deploy OS - kho FONT (bo font): tao/xoa/them font, giai nen zip. |
| `dos_giaodien.py` | 204 | Deploy OS - thanh tab dung chung (tabs_deployos), ngu canh Trien khai, JS tai font, bao cao o dia. |
| `dos_hangso.py` | 108 | Deploy OS - hang so dung chung: duoi file cho phep, danh sach OS, mui gio, ngon ngu, ban phim, ten cac buoc wizard. |
| `dos_kichban.py` | 468 | Deploy OS - KICH BAN (task sequence): luu/doc/xoa, wizard, cau hinh mac dinh, kiem tra san sang, phan vung mac dinh. |
| `dos_os.py` | 142 | Deploy OS - he dieu hanh (anh WIM/ISO/SxS): liet ke, tao, xoa, chi so ban Pro. |
| `dos_phanmem.py` | 281 | Deploy OS - danh muc PHAN MEM (.exe/.msi) va UNG DUNG nhieu file: doc/ghi thong tin, tham so cai im lang, giai nen, xoa. |
| `dos_tomtat.py` | 166 | Deploy OS - tom tat kich ban cho giao dien (ten OS, tom tat day du, o tom tat, mo ta ngan). |
| `dosui_caidat.py` | 288 | Tach tu deployos.py (B4). |
| `dosui_chung.py` | 110 | Tach tu deployos.py (B4). |
| `dosui_console.py` | 521 | Tach tu deployos.py (B4). |
| `dosui_driver.py` | 344 | Tach tu deployos.py (B4). |
| `dosui_font.py` | 166 | Tach tu deployos.py (B4). |
| `dosui_kho.py` | 795 | Tach tu deployos.py (B4). |
| `dosui_kichban.py` | 1556 | Tach tu deployos.py (B4). |
| `dosui_o_dia.py` | 69 | Tach tu deployos.py (B4). |
| `dosui_os.py` | 369 | Tach tu deployos.py (B4). |
| `dosui_tiendo.py` | 54 | Tach tu deployos.py (B4). |
| `dosui_ungdung.py` | 258 | Tach tu deployos.py (B4). |
| `fontinfo.py` | 229 | Console Pi - Doc thong tin font (.ttf / .otf / .ttc / .otc) de quan ly "bo font |
| `goidriver.py` | 310 | Console Pi - GOI DRIVER PHO BIEN cho anh boot (WinPE). |
| `gopy.py` | 407 | Console Pi - tab GOP Y (26/09/2026, quản trị viên: "them 1 tab gop y ben trai, |
| `isotach.py` | 593 | Console Pi - Tu dong tach boot.wim / install.wim tu file ISO Windows. |
| `khotrungtam.py` | 831 | Console Pi - ket noi toi "Kho luu tru trung tam" (kho-console-pi), du an |
| `lichsu.py` | 390 | Console System - LICH SU CAI DAT tung may (bien ban ban giao). |
| `pxe.py` | 1146 | Console Pi - Phat PXE that (giai doan ke tiep cua Deployment OS) |
| `pxemenu.py` | 509 | Console Pi - MENU PXE: may khach boot qua mang thay menu de TU CHON kich ban. |
| `sansang.py` | 359 | Console System - KIEM TRA SAN SANG truoc khi cai qua mang (~5 giay). |
| `tenmay.py` | 52 | Chu "Pi" trong cau chu hien cho nguoi dung. |
| `tiendo.py` | 443 | Console Pi - THEO DOI TIEN TRINH cai dat tren may dich (thoi gian thuc). |
| `un_baocao.py` | 417 | Unattend - script bao cao tong ket cuoi + lenh kiem tra card mang/o dia. |
| `un_chonodia.py` | 335 | Unattend - chon o cai Windows (tu dong/tay), diskpart. |
| `un_deploycmd.py` | 661 | Unattend - deploy.cmd (kieu MDT) va cac lenh WinPE: chep app/script, dat ten, bao lich su. |
| `un_goapp_font.py` | 311 | Unattend - go app rac, cai font/ung dung/script/driver offline, .NET 3.5. |
| `un_hangso.py` | 226 | Unattend - hang so Samba va ham dung chung nho (mat khau kho, driverpaths, credentials). |
| `un_iso.py` | 256 | Unattend - ISO tu dong / dia mem ao chua autounattend. |
| `un_kiemtra.py` | 334 | Unattend - bang kiem tra sau cai (muc kiem, lenh reg, buoc nguoi dung). |
| `un_nhung.py` | 141 | Unattend - bo file nhung vao WinPE (sinh_file_nhung, ghi_file_nhung, wim driver). |
| `un_offline.py` | 324 | Unattend - unattend.xml offline (specialize/firstlogon), ho so mac dinh, tat hoi mang. |
| `un_tientrinh.py` | 470 | Unattend - script PowerShell DIEU PHOI sau dang nhap + cua so tien trinh. |
| `un_tuychon.py` | 429 | Unattend - danh sach TUY CHON Windows (registry/lenh) va domain. |
| `un_xml.py` | 195 | Unattend - autounattend.xml: dia Windows (chia o), sinh_autounattend_xml. |
| `unattend.py` | 227 | Console Pi - Tu dong hoa Windows Setup (autounattend.xml) cho Deployment OS |
| `winperieng.py` | 530 | Console Pi - WINPE RIENG trong menu PXE (Sergei Strelec, Hiren's BootCD PE, ban |
| `wol.py` | 233 | Console System - BAT MAY TU XA (Wake-on-LAN) hang loat. |

## `consolesystem/features/files`

| File | Dong | Vai tro |
|---|---:|---|
| `baotri.py` | 327 | Console Pi - Bao tri: don dung luong va sao luu cau hinh. |
| `storage.py` | 364 | Console Pi - Kho file cai dat (ISO / firmware / image). |

## `consolesystem/features/logs`

| File | Dong | Vai tro |
|---|---:|---|
| `logs.py` | 367 | Console System - Trang "Nhat ky" (yeu cau: "phai co he thong log lai ghi |

## `consolesystem/features/network`

| File | Dong | Vai tro |
|---|---:|---|
| `direct.py` | 350 | Console Pi - Che do cam thang thiet bi (iLO / iDRAC / switch quan ly). |
| `network.py` | 1832 | Console Pi - Quan ly WiFi / AP / Bluetooth |
| `rdp.py` | 596 | Remote Desktop (RDP) ngay trong trinh duyet, qua guacd (Apache Guacamole) chay bang Docker tren chinh may Console System. |
| `rdp_tep.py` | 430 | TRUYEN FILE Remote Desktop qua O DIA AO cua guacd (2.0.11 B5, duyet 30/11). |
| `remote.py` | 614 | Console Pi - Truy cap tu xa qua Cloudflare Tunnel (mac dinh) hoac Tailscale |

## `consolesystem/features/power`

| File | Dong | Vai tro |
|---|---:|---|
| `entertainment.py` | 80 | Console Pi - Tab Giai tri (YouTube, TikTok...) luc ranh giua gio lam viec |
| `power.py` | 94 | Console Pi - Tab rieng: Tắt máy / Khởi động lại |

## `consolesystem/features/rbac`

| File | Dong | Vai tro |
|---|---:|---|
| `khung.py` | 34 | Khung trang cua giao dien Quan ly nguoi dung / Tai khoan (giao diện 2.0.10): nap mau + ql.css/ql.js/qrcode.min.js tu assets/features/rbac, the `<meta name="csrf |
| `nguoidung.py` | 9 | Duong cu /nguoi-dung (2.0.9) chuyen huong sang trang Quan ly nguoi dung moi (2.0.10). Cac route ghi vai tro cu da bo: rbac.json khong con tac dung. |
| `quanly.py` | 340 | QUAN LY NGUOI DUNG 2.0.10 (GD5): trang khung (giao dien giao diện) + API JSON /quan-ly-nguoi-dung/api/* theo 2.0.10/API-QUAN-LY.md. CHI Super Admin (cong quyen  |
| `taikhoan.py` | 166 | Trang TAI KHOAN cua chinh minh (2.0.10 GD4, backend + khung don gian de giao diện thay giao dien): doi mat khau (chi user local), MFA TOTP (cai, xac nhan, doi). |

## `consolesystem/features/rustdesk`

| File | Dong | Vai tro |
|---|---:|---|
| `rustdesk.py` | 314 | Trang RustDesk (giao dien): cai/dieu khien may chu RustDesk tich hop. Logic o consolesystem/integrations/rustdesk_may_chu.py; |

## `consolesystem/features/settings`

| File | Dong | Vai tro |
|---|---:|---|
| `cai_ca.py` | 56 | Trang /cai-ca: tai CA cua web Console (HTTPS cong 443) + huong dan cai ngan. Moi nguoi da dang nhap deu vao duoc (ai cung phai cai CA tren may minh). |
| `camera_trang.py` | 88 | Camera (Frigate) trong "He thong dich vu" (chi Super Admin bat/tat) + muc menu /camera (khung tro nguon rieng cong 8447, theo quyen "camera" va camera duoc tick |
| `giam_sat.py` | 106 | Trang /he-thong-dich-vu "Tong quan dich vu" (chi Super Admin; duong cu /settings/giam-sat chuyen huong): bat/tat Giam sat (Uptime Kuma) + /giam-sat (muc menu):  |
| `settings.py` | 650 | Console Pi - Tab Cai dat (yeu cau so 3: nut xoay man hinh) |
| `truy_cap_ngoai.py` | 83 | Trang /truy-cap-ngoai (2.0.15): huong dan 4 duong vao tu ngoai nha + (Super Admin) ten mien va chung chi Let's Encrypt. Logic: core/ten_mien.py. |
| `wazuh_trang.py` | 226 | Wazuh trong "He thong dich vu" (chi Super Admin bat/tat/cap nhat) + muc menu /wazuh-vao (khung tro NGUON RIENG cua Wazuh, cong 8446 hoac ten phu Cloudflare; the |
| `zabbix_trang.py` | 100 | Zabbix trong "He thong dich vu" (chi Super Admin bat/tat/go) + muc menu /zabbix (khung tro nguon rieng cong 8448, theo quyen "zabbix" va nhom may duoc tick). Lo |

## `consolesystem/features/software_deploy`

| File | Dong | Vai tro |
|---|---:|---|
| `tk_trang.py` | 1115 | Trien khai phan mem - GIAO DIEN. Cac tab: Tai nguyen / Kho trung tam (dung chung voi Deployment OS, chi bo He dieu hanh / |

## `consolesystem/features/terminal`

| File | Dong | Vai tro |
|---|---:|---|
| `commands.py` | 489 | Console Pi - Thu vien lenh (yeu cau so 6) |
| `go_mk.py` | 62 | 2.0.11 (01/12): go mat khau thiet bi vao 1 phien tmux MA KHONG de mat khau trong argv. |
| `phien.py` | 990 | Console System - PHIEN KET NOI kieu MobaXterm (27/09/2026, quản trị viên: "lam lai |
| `serial_may_khach.py` | 217 | Trang "Console may khach" (2.0.15): cam day console vao may CUA NGUOI DUNG, go lenh ngay tren web bang Web Serial (xterm.js). Pi chi nhan nhat ky |
| `soanlenh.py` | 134 | Console Pi - Cac khoi dung chung quanh khung terminal (Terminal / SSH / |
| `ssh.py` | 358 | Console Pi - Tab SSH |
| `ssh_phien.py` | 207 | Terminal SSH NHIEU NGUOI (2.0.7 cum 2): moi nguoi dung mot phien tmux RIENG, moi may dich chi mot nguoi DIEU KHIEN (khoa tu het han), |
| `terminal.py` | 207 | Console Pi - Terminal local (yeu cau so 5) va SSH tuong tac (mot phan yeu cau 7) |

## `consolesystem/features/uem`

| File | Dong | Vai tro |
|---|---:|---|
| `uem_agent.py` | 770 | Quan ly may tram - AGENT v2 cho Windows (mo phong agent cua OpenUEM; khac cach lam: dich vu C# bien dich tai cho + HTTPS mTLS thay cho Go + NATS). |
| `uem_agent_cs.py` | 29 | Ma nguon C# cua AGENT Console System (dich vu Windows). KHONG co file .exe san: ma nay duoc BIEN DICH NGAY TREN MAY WINDOWS luc cai |
| `uem_agent_dm.py` | 98 | DANH MUC agent may tram (Quan ly agent, giai doan 1-2: Wazuh + RustDesk + Zabbix agent 2, Windows). Di kem ma nguon: KHONG co duong sua tren web |
| `uem_agent_goi.py` | 337 | Quan ly may tram - AGENT: tao FILE CAI (MSI hoac script PowerShell) co san dia chi Console System + ma ghi danh. |
| `uem_agent_ps.py` | 284 | Bo dung PowerShell cho Quan ly agent (chay tren may tram qua agent Console, quyen SYSTEM). CHUA chay tren Windows that: moi script duoc ghi ra |
| `uem_agent_ql.py` | 723 | QUAN LY AGENT may tram (giai doan 1: Wazuh + RustDesk tren Windows). Dung lai: kenh viec cua agent Console (uem_agent), dot trien khai |
| `uem_agent_ql_trang.py` | 173 | Trang "Agent" trong Quan ly may tram: bang may x (Console, Wazuh, RustDesk, Zabbix), Cai / Go hang loat, va CAP NHAT 2 BUOC (may thu -> cac may con lai). |
| `uem_agent_trang.py` | 442 | Quan ly may tram - AGENT: cac duong HTTPS (mTLS) cho agent, tab Agent cua may va muc Quan tri, Agent. |
| `uem_baocao.py` | 221 | Quan ly may tram - THU THAP BAO CAO may (tuong duong "agent report" cua OpenUEM, nhung khong can agent). |
| `uem_buoc.py` | 555 | Quan ly may tram - CAC LOAI TAC VU (task) cua Profile, mo phong cac task Windows cua OpenUEM |
| `uem_dieukhien.py` | 247 | Quan ly may tram - DIEU KHIEN TU XA: dong lenh (CMD/PowerShell), Dich vu (Services), Tien trinh (Task Manager). |
| `uem_dulieu.py` | 81 | Quan ly may tram (UEM) - lop du lieu. Mo phong cac chuc nang cua OpenUEM (open-uem, Apache 2.0): kiem ke, bao mat, |
| `uem_ketnoi.py` | 46 | Quan ly may tram - DIEM KET NOI DUY NHAT toi 1 may Windows. Moi noi can chay PowerShell tren may goi ket_noi(m): |
| `uem_kichban.py` | 404 | Cai phan mem qua Agent - KICH BAN (mo phong Software Deployment configuration cua Endpoint Central): |
| `uem_pki.py` | 387 | Quan ly may tram - HA TANG KHOA CONG KHAI (PKI) cho agent, de agent noi chuyen bang mTLS nhu agent cua OpenUEM: |
| `uem_profiles.py` | 389 | Quan ly may tram - PROFILES (mo phong Profiles cua OpenUEM: openuem-console .../profiles.go + tasks.go). |
| `uem_profiles_trang.py` | 173 | Quan ly may tram - trang CAU HINH (PROFILES): danh sach, chi tiet (tab Tac vu / Ap dung cho / Ket qua / Van de), the loai tac vu + mau. |
| `uem_rustdesk.py` | 587 | RustDesk phia quan ly may tram: cai client RustDesk len may qua agent/WinRM va liet ke may/ID/mat khau. Logic may chu: integrations/rustdesk_may_chu.py. |
| `uem_sualoi.py` | 157 | Quan ly may tram - SUA LOI MAY IN va CHIA SE O DIA / THU MUC tu xa qua agent (hoac WinRM). |
| `uem_trang.py` | 763 | Quan ly may tram (UEM) - GIAO DIEN CHINH: khung, Tong quan (Dashboard), Danh sach may, Chi tiet may (cac tab). |
| `uem_trang_b.py` | 1163 | Quan ly may tram (UEM) - GIAO DIEN PHAN 2: Phan mem, Bao mat, Trien khai (WinGet), Profiles, Bao cao, Quan tri, Chua ho tro, |
| `uem_trienkhai.py` | 325 | Quan ly may tram - TRIEN KHAI WinGet hang loat (mo phong menu Deploy cua OpenUEM: DeployInstall / DeployUninstall / |
| `uem_trienkhai_trang.py` | 266 | Quan ly may tram - trang CAI PHAN MEM QUA AGENT: WinGet, cai tu kho, trang thai dot cai, lich su; bo chon may/group dung chung |
| `uem_vnc.py` | 593 | Quan ly may tram - DIEU KHIEN TU XA bang VNC ngay trong trinh duyet (noVNC), mo phong "Remote assistance" cua OpenUEM. |
| `uem_vnc_trang.py` | 126 | Trang "Phan mem remote" > tab Remote VNC: tai bo cai TightVNC (khi can cai tay / offline) va Cai / Kiem tra / Go TightVNC |
| `uem_winget.py` | 139 | Danh muc goi WinGet de TIM PHAN MEM (giong OpenUEM: openuem-console .../software_package.go DownloadWingetDB + UpdateWingetApps): |
| `uem_wu.py` | 190 | CAP NHAT WINDOWS NGAY - phia Console: kho dot rieng + giao thuc voi agent. |
| `uem_wu_trang.py` | 240 | Trang "Cap nhat Windows": ra dot, xem trang thai, huy, chay lai, tra Windows Update ve nhu cu. Moi route nam duoi tien to rieng |

## `consolesystem/features/updates`

| File | Dong | Vai tro |
|---|---:|---|
| `capnhat_ui.py` | 375 | Tab CAP NHAT (C3/C4/C5): trang thai + nut Kiem tra ngay, thong tin ban moi, xac nhan (mien tru + go chu), tien do truc tiep, ha cap, lich su, |
| `thuc_te.py` | 191 | Noi bo nang cap voi HE THONG THAT: kho trung tam, systemd, nginx, sao luu/khoi phuc, kiem suc khoe. Moi ham la mot HOOK cua MoiNangCap |

## `consolesystem/integrations`

| File | Dong | Vai tro |
|---|---:|---|
| `cloudflare.py` | 28 | Cloudflare Tunnel: trang thai (da cai, co token, dang chay) - tach tu remote.py o B3 de layout/web khong phai import tinh nang remote. |
| `kho_capnhat.py` | 109 | Ket noi toi kho trung tam cho viec CAP NHAT (C3/C4): hoi danh muc, tai goi (tai tiep bang Range), lay khoa goi, bao ket qua. |
| `rustdesk_giam_sat.py` | 451 | [integrations] Giam sat ket noi RustDesk: nhan nhip + nhat ky kiem toan cua client RustDesk, ap che do ket noi, luu lich su 90 ngay, quan ly ban ghi hinh. |
| `rustdesk_may_chu.py` | 707 | [integrations] Logic may chu RustDesk (khong giao dien): may chu RustDesk (hbbs = ID/rendezvous, hbbr = relay) chay ngay tren Console System + cai client RustDe |
| `tk_dongco.py` | 1113 | Trien khai phan mem - DONG CO CHAY (WinRM) + BO LAP LICH. |

## `consolesystem/web`

| File | Dong | Vai tro |
|---|---:|---|
| `auth.py` | 957 | Console Pi - Dang nhap bang tai khoan Linux cua chinh may (qua PAM) |
| `chi_xem.py` | 80 | Che do "Chi xem" tren giao dien (2.0.11): nguoi dung chi co muc Chi xem o mot chuc nang 3 muc thi MOI nut/bieu mau/o sua dan toi thao tac ghi trong trang phai M |
| `chon_may.py` | 60 | Khung chon may dung chung: o tim kiem, o "Chon tat ca" (chi tac dong len may dang hien), danh sach cuon. |
| `chon_nhom_pm.py` | 37 | Khoi "Nhom phan mem" dung chung cho cac man hinh chon phan mem de cai (Cai Windows qua mang, Cai phan mem qua Agent): |
| `csrf.py` | 24 | Token CSRF cho trang quan ly nguoi dung / tai khoan (2.0.10). Token ngau nhien gan voi phien Flask; moi POST gui header X-CSRF-Token (hoac truong form `csrf`). |
| `css_tk.py` | 5 | CSS dung chung cua cac trang Trien khai phan mem va Quan ly may tram (tach tu tk_trang.py o B3 de uem khong phai import software_deploy). |
| `docs.py` | 53 | Console System - trang "Tai lieu" tren may. |
| `gioithieu.py` | 118 | Console System - nhan dien thuong hieu zTieuYeuz + phan "Gioi thieu". |
| `header_bao_mat.py` | 73 | Header bao mat chung cho MOI phan hoi (2.0.15), va cookie phien theo giao thuc. |
| `health.py` | 223 | Console Pi - Suc khoe he thong va nut nguon. |
| `home.py` | 824 | Console Pi - Trang Tong quan (yeu cau so 2 va 4) |
| `khung_mk.py` | 34 | Khung nhap MAT KHAU dung chung (2.0.7 cum 3): truoc day moi trang tu viet o nhap mat khau (do rong, nhan, nut hien/an khac nhau; RustDesk chung de |
| `layout.py` | 1242 | Console Pi - Khung giao dien dung chung (thanh dieu huong trai + noi dung phai) |
| `ngonngu.py` | 48 | Ngon ngu giao dien: Tieng Viet (goc) / English. Chon o Cai dat chung, luu cookie `cs-lang` tren trinh duyet (moi nguoi xem |
| `ph_icons.py` | 29 | Icon Phosphor (MIT, https://phosphoricons.com) dang "regular", nhung san de khong can Internet. |
