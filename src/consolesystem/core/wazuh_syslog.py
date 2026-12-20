"""Syslog tu switch -> Wazuh 5.0. Manager 5.0 KHONG nhan syslog truc tiep (khong con <connection>syslog</connection>), nen:
  rsyslog (anh chinh thuc cua du an rsyslog, container rieng) nhan UDP/TCP 514 va ghi TEP theo ngay;
  wazuh-agent 5.0 cuc bo (container, host network, cung slice bi chan loopback) doc tep do (localfile) va gui ve manager.
Khong dung rsyslog/journald cua may Console. Hai container nam trong compose chinh (profile "syslog"), chi chay khi bam "Bat syslog"."""
import contextlib
import os
import re
import shutil
import stat
import subprocess
import threading
import time

from consolesystem.core import wazuh as W
from consolesystem.core.nhatky import bo_qua as _bo_qua
from consolesystem.core.store import ghi_nguyen_tu

CONTAINER_RX = "console-wazuh-syslog.rsyslog-1"
CONTAINER_AGENT = "console-wazuh-syslog.agent-1"
TEP_THEO_NGAY = "switch-%Y-%m-%d.log"             # logcollector cua Wazuh tu doi %Y-%m-%d; rsyslog ghi dung ten nay
NGAY_GIU = 14                                     # xoa tep cu hon 14 ngay (rsyslog khong tu xoay vong)
GIOI_HAN_BYTE = 2 * 1024 ** 3                     # V2-2: tong tep syslog toi da (va khong qua 20% o): don tep cu nhat truoc
TRONG_TOI_THIEU = 0.10                            # o con trong < 10% -> Console TU TAT bo nhan va bao tren trang
NHIP_KIEM = 30                                    # giay giua 2 lan kiem dung luong (rsyslog ghi toi da BURST dong/giay: 30 giay van chua du lam day o)
BURST = 1000                                      # dong/giay moi cua nhan UDP va TCP (~20 switch binh thuong chi vai chuc dong/giay)
_DON = {"chay": False}


def dir_cau_hinh():
    return os.path.join(W.dir_du_lieu(), "syslog")


def dir_nhat_ky():
    return os.path.join(W.dir_du_lieu_lon(), "syslog")


def tep_token():
    return os.path.join(W.dir_bi_mat(), "syslog-agent.env")


def rsyslog_conf():
    """Dong ghi ra: <PRI> gio-nhan IP-NGUON-THAT tag+noi-dung. IP nguon o vi tri hostname: dung dang ma bo giai ma Cisco IOS cua Wazuh 5.0 nhan (hostname co the la IP);
    switch Cisco thuong khong gui hostname nen khong co IP nguon thi khong biet may nao. Khong phan giai DNS; ky tu dieu khien bi thoat (khong ghi de dong gia)."""
    return '''# Console System: bo nhan syslog switch. Tao tu dong boi core/wazuh_syslog.py - KHONG sua tay.
global(workDirectory="/var/spool/rsyslog" maxMessageSize="8k" net.enableDNS="off" parser.escapeControlCharactersOnReceive="on" compatibility.defaults.secure="strict")
module(load="imudp")
module(load="imtcp" maxSessions="100")
template(name="cs_dong" type="string" string="<%PRI%>%timegenerated:::date-rfc3164% %fromhost-ip% %$.cs_tag%%msg:::sp-if-no-1st-sp%%msg%\\n")
template(name="cs_tep" type="string" string="/var/syslog-in/switch-%$year%-%$month%-%$day%.log")
ruleset(name="cs_nhan") {
  # RFC5424 (logger moi, vai thiet bi) cho app-name khong co ':' va noi dung khong bat dau bang dau cach -> 'sshdFailed...': Wazuh khong nhan ra chuong trinh nen khong khop decoder
  if ($syslogtag != "" and not ($syslogtag endswith ":") and not ($syslogtag endswith "]")) then { set $.cs_tag = $syslogtag & ":"; } else { set $.cs_tag = $syslogtag; }
  action(type="omfile" dynaFile="cs_tep" template="cs_dong" dirCreateMode="0750" fileCreateMode="0640" flushOnTXEnd="on")
}
input(type="imudp" port="514" ruleset="cs_nhan" ratelimit.interval="1" ratelimit.burst="BURST")
input(type="imtcp" port="514" ruleset="cs_nhan" ratelimit.interval="1" ratelimit.burst="BURST")
'''.replace("BURST", str(BURST))


def ossec_conf():
    """Agent chi lam MOT viec: doc tep syslog. Giu 2 cho dat (CHANGE_*) de entrypoint cua anh dien dia chi manager tu token + ten agent."""
    return f'''<ossec_config>
  <agent>
    <enrollment>
      <enabled>yes</enabled>
      <agent_name>CHANGE_AGENT_NAME</agent_name>
      <groups>{W.NHOM_AGENT_SYSLOG}</groups>
    </enrollment>
    <manager>
      <endpoint>CHANGE_MANAGER_ENDPOINT</endpoint>
    </manager>
  </agent>
  <logging>
    <log_format>plain</log_format>
  </logging>
  <active-response>
    <disabled>yes</disabled>
  </active-response>
  <localfile>
    <log_format>syslog</log_format>
    <location>/var/syslog-in/{TEP_THEO_NGAY}</location>
  </localfile>
</ossec_config>
'''


def chuan_bi_tep():
    os.makedirs(dir_cau_hinh(), mode=0o755, exist_ok=True)
    os.makedirs(dir_nhat_ky(), mode=0o750, exist_ok=True)
    os.chmod(dir_nhat_ky(), 0o750)          # V2-3: log switch (ten nguoi dung, cau hinh, IP) khong cho tai khoan cuc bo khac doc
    for ten in ("syslog-agent-etc", "syslog-agent-queue"):
        os.makedirs(os.path.join(W.dir_du_lieu(), "volumes", ten), exist_ok=True)
    giu_tep_ngay()
    ghi_nguyen_tu(os.path.join(dir_cau_hinh(), "rsyslog.conf"), rsyslog_conf().encode(), 0o644)
    ghi_nguyen_tu(os.path.join(dir_cau_hinh(), "ossec.conf"), ossec_conf().encode(), 0o644)
    ghi_nguyen_tu(os.path.join(W.dir_du_lieu(), ".env"), W.env_compose().encode(), 0o644)
    W.ghi_compose(W.ban_dang_chay() or W.PHIEN_BAN)          # compose cu (truoc 'syslog') chua co 2 dich vu nay


def giu_tep_ngay(goc=None):
    """Tao san tep rong cua hom nay va ngay mai (gio UTC, nhu trong container). Logcollector chi thu mo tep ngay moi vai lan roi bo: co san thi doc duoc ngay khi rsyslog ghi dong dau."""
    goc = goc or dir_nhat_ky()
    for d in (0, 1):
        ten = time.strftime("switch-%Y-%m-%d.log", time.gmtime(time.time() + d * 86400))
        with contextlib.suppress(OSError):
            fd = os.open(os.path.join(goc, ten), os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK, 0o640)      # khong theo lien ket
            try:
                if stat.S_ISREG(os.fstat(fd).st_mode):
                    os.fchmod(fd, 0o640)                       # khong phu thuoc umask cua tien trinh
            finally:
                os.close(fd)


def don_cu(ngay=NGAY_GIU, goc=None):
    """Xoa tep switch-*.log cu hon `ngay` ngay. Tra so tep da xoa."""
    goc = goc or dir_nhat_ky()
    gioi_han = time.time() - ngay * 86400
    n = 0
    try:
        for ten in os.listdir(goc):
            p = os.path.join(goc, ten)
            if re.fullmatch(r"switch-\d{4}-\d{2}-\d{2}\.log", ten) and os.path.isfile(p) and os.path.getmtime(p) < gioi_han:
                os.remove(p)
                n += 1
    except OSError as e:
        _bo_qua(e, "wazuh.syslog.don_cu")
    return n


def don_theo_dung_luong(goc=None, tran=None, hom_nay=None):
    """V2-2: xoa tep CU NHAT theo ten (ngay) cho toi khi tong <= tran. KHONG bao gio xoa tep cua hom nay (UTC, dang ghi) va ngay mai (tao san): theo TEN, khong theo gio sua
    (tep ngay mai tao san co gio sua moi hon tep dang ghi). Tra tong con lai (byte)."""
    goc = goc or dir_nhat_ky()
    if tran is None:
        tran = min(GIOI_HAN_BYTE, int(shutil.disk_usage(goc).total * 0.2))
    gioi = "switch-" + (hom_nay or time.strftime("%Y-%m-%d", time.gmtime()))
    ds = sorted((n, os.path.getsize(os.path.join(goc, n))) for n in os.listdir(goc)
                if re.fullmatch(r"switch-\d{4}-\d{2}-\d{2}\.log", n) and os.path.isfile(os.path.join(goc, n)))
    tong = sum(kt for _, kt in ds)
    for n, kt in ds:
        if tong <= tran or n >= gioi + ".log":
            break
        os.remove(os.path.join(goc, n))
        tong -= kt
    return tong


def dung_luong_loi(goc=None):
    """V2-2: '' neu on; nguoc lai ly do phai TAT bo nhan (o con trong < 10% hoac tep ngay hom nay tu no vuot gioi han). Don theo dung luong truoc roi moi do."""
    goc = goc or dir_nhat_ky()
    try:
        tong = don_theo_dung_luong(goc)
        u = shutil.disk_usage(goc)
    except OSError as e:
        _bo_qua(e, "wazuh.syslog.dung_luong")
        return ""
    if u.free < TRONG_TOI_THIEU * u.total:
        return "Ổ đĩa chứa nhật ký syslog chỉ còn %d%% trống (dưới %d%%)." % (100 * u.free // u.total, int(TRONG_TOI_THIEU * 100))
    if tong > min(GIOI_HAN_BYTE, int(u.total * 0.2)):
        return "Tệp syslog trong ngày vượt giới hạn dung lượng (%d MB)." % (min(GIOI_HAN_BYTE, int(u.total * 0.2)) >> 20)
    return ""


def _vong_don_cu():
    if _DON["chay"]:
        return
    _DON["chay"] = True

    def vong():
        sau = 0
        while W.doc_syslog()[0]:
            if time.time() >= sau:
                giu_tep_ngay()
                don_cu()
                sau = time.time() + 6 * 3600
            ly = dung_luong_loi()
            if ly and W.dat_syslog(False)[0]:          # tat (dong 514 + dung bo nhan); that bai (dang ban) -> thu lai nhip sau
                W.ghi_tu_tat(ly)
            time.sleep(NHIP_KIEM)
        _DON["chay"] = False
    threading.Thread(target=vong, daemon=True).start()


def dang_chay():
    """(rsyslog chay, agent chay) theo docker ps."""
    r = W._chay(["docker", "ps", "--format", "{{.Names}}"], timeout=30)
    ds = (r.stdout or "").split() if r.returncode == 0 else []
    return CONTAINER_RX in ds, CONTAINER_AGENT in ds


def _tai_anh():
    r = W._chay(W._lenh_compose(["pull", "--policy", "missing", "syslog.rsyslog", "syslog.agent"], syslog=True), timeout=1800)
    if r.returncode != 0:
        return False, "không tải được ảnh syslog: " + (r.stderr or r.stdout)[-200:]
    W.ghi_compose(W.ban_dang_chay() or W.PHIEN_BAN, digest=W.ghim_digest(W.ban_dang_chay() or W.PHIEN_BAN) or None)
    return True, ""


def _token():
    bm = W.bao_dam_bi_mat()
    ok, loi = W.tao_nhom_agent(W.NHOM_AGENT_SYSLOG, bm["WAZUH_MANAGER_API_PASSWORD"])
    if not ok:
        return False, loi
    tok, loi = W.tao_token_agent("127.0.0.1", bm["WAZUH_MANAGER_API_PASSWORD"], han="1h")
    if not tok:
        return False, loi
    ghi_nguyen_tu(tep_token(), ("WAZUH_ENROLLMENT_TOKEN=%s\n" % tok).encode(), 0o600)
    return True, ""


def _len(dich_vu):
    return W._chay(W._lenh_compose(["up", "-d"] + list(dich_vu), syslog=True), timeout=600)


def khoi_dong_bo_nhan():
    """Chay lai (khong tao token moi, khong tai anh): luc Console khoi dong, sau cap nhat/khoi phuc. Chi khi syslog dang BAT va tep cau hinh da co. Tra (ok, loi)."""
    if not W.doc_syslog()[0] or not os.path.exists(os.path.join(dir_cau_hinh(), "rsyslog.conf")):
        return True, ""
    r = _len(["syslog.rsyslog", "syslog.agent"])
    return r.returncode == 0, (r.stderr or r.stdout)[-200:]


def cho_agent_ket_noi(han=180):
    """Doi manager bao agent 'console-syslog' la 'active' (hoi API). Tra True/False."""
    ket = time.time() + han
    pw = W.bao_dam_bi_mat()["WAZUH_MANAGER_API_PASSWORD"]
    while time.time() < ket:
        if W.trang_thai_agent(W.TEN_AGENT_SYSLOG, pw) == "active":
            return True
        time.sleep(5)
    return False


def _chay_len():
    r = _len(["syslog.rsyslog", "syslog.agent"])
    return r.returncode == 0, (r.stderr or r.stdout)[-250:]


def tep_log_loi():
    return os.path.join(W.dir_du_lieu_lon(), "syslog-agent-loi.log")


def _luu_log_loi():
    """Giu log agent truoc khi that bai -> container bi go (khong thi het dau vet). Che token ghi danh; chi root doc."""
    r = W._chay(["docker", "logs", "--tail", "300", CONTAINER_AGENT], timeout=30)
    with open(tep_token(), encoding="utf-8") as f:
        tok = f.read().strip().partition("=")[2]
    log = r.stdout + r.stderr
    ghi_nguyen_tu(tep_log_loi(), (log.replace(tok, "***") if tok else log).encode(), 0o600)


def _cho():
    if cho_agent_ket_noi():
        return True, ""
    try:
        _luu_log_loi()
        o = " (nhật ký: %s)" % tep_log_loi()
    except (OSError, subprocess.SubprocessError) as e:
        o = " (không lưu được nhật ký: %s)" % type(e).__name__
    return False, "Agent cục bộ chưa kết nối được manager sau 3 phút" + o


def bat_bo_nhan():
    """Chuan bi + tai anh + token + chay + cho ket noi. Tra (ok, tb). Goi trong luong nen (giu _KHOA_JOB)."""
    steps = (("Ghi cấu hình bộ nhận syslog", lambda: (chuan_bi_tep(), (True, ""))[1]), ("Tải ảnh rsyslog và agent", _tai_anh),
             ("Xin token ghi danh cho agent cục bộ", _token), ("Khởi động rsyslog và agent", _chay_len), ("Chờ agent kết nối manager", _cho))
    for i, (nhan, f) in enumerate(steps):
        W._ghi_tien_do("Syslog: " + nhan, int(100 * i / len(steps)))
        try:
            ok, tb = f()
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as e:
            ok, tb = False, "%s: %s" % (type(e).__name__, e)
        if not ok:
            return False, "%s: %s" % (nhan, tb)
    don_cu()
    _vong_don_cu()
    return True, ""


def tat_bo_nhan():
    """Dung va go 2 container syslog (tep nhat ky + khoa agent giu). Tra (ok, loi)."""
    r = W._chay(W._lenh_compose(["rm", "-sf", "syslog.rsyslog", "syslog.agent"], syslog=True), timeout=180)
    if r.returncode == 0:
        return True, ""
    ids = W._chay(["docker", "ps", "-aq", "--filter", "name=" + CONTAINER_RX, "--filter", "name=" + CONTAINER_AGENT], timeout=30).stdout.split()
    r2 = W._chay(["docker", "rm", "-f"] + ids, timeout=120) if ids else r
    return r2.returncode == 0, (r2.stderr or r2.stdout)[-200:]


def trang_thai():
    bat, dai = W.doc_syslog()
    rx, ag = dang_chay() if bat else (False, False)
    return {"bat": bat, "dai": dai, "rsyslog": rx, "agent": ag, "tu_tat": W.doc_tu_tat()}
