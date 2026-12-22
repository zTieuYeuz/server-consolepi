# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""
Khung MIGRATION co so phien ban cho thu muc du lieu (2.0, buoc A2).

Chi dung thu vien chuan, KHONG import flask/ui -> chay duoc khi dich vu web chua len (dung luc nang cap).

Quy trinh cho MOI lan chay (run/undo):
  1. khoa chay (flock) - khong chay hai lan cung luc
  2. sao luu phan "nho" cua thu muc du lieu (bo qua deploy/, storage/, backups/, updates/ - nang, khong sua) -> backups/
  3. CHAY THU tren mot ban sao tam; loi la dung ngay, du lieu that chua bi dung toi
  4. chay that, TUNG buoc mot; sau moi buoc thanh cong ghi schema_version.json (ghi nguyen tu + fsync)
  5. loi giua chung -> tra du lieu ve dung nhu truoc khi chay (tu ban sao luu o buoc 2), phien ban khong doi
  6. moi viec ghi vao migrate.log (JSON moi dong)

Moi migration: (so_phien_ban, ten, up(ctx), down(ctx)); down co the la None (khong hoan tac duoc -> undo tu choi).
ctx.root = thu muc du lieu dang thao tac (ban sao khi chay thu); hay dung ctx.duong(...), ctx.doc_json/ghi_json.
"""
import sys as _sys
_sys.modules["ui.dichuyen"] = _sys.modules[__name__]   # B2: ten cu tro toi chinh module nay ngay tu dau (vong import)
import contextlib
import fcntl
import json
import os
import shutil
import tarfile
import tempfile
import time

TEN_FILE_PHIEN_BAN = "schema_version.json"
TEN_NHAT_KY = "migrate.log"
THU_MUC_NANG = ("deploy", "storage", "backups", "updates", "wazuh-du-lieu", "frigate-du-lieu", "zabbix-du-lieu")      # khong sao luu/khong chep thu
# Trang thai cua Wazuh/Uptime Kuma (hang tram MB, co socket song) khong thuoc migration: sao luu/chep thu/khoi phuc cua khung migrate BO QUA, giu nguyen tai cho
# (QA 20/12: nen+chep ca data/wazuh moi lan migrate lam buoc chuyen du lieu keo ~15 phut roi het gio).
BO_QUA_MIGRATE = ("data/wazuh", "data/uptime-kuma", "data/frigate", "data/zabbix")


def _bi_bo_qua(arc):
    arc = arc.strip("/")
    return any(arc == t or arc.startswith(t + "/") for t in BO_QUA_MIGRATE)
THU_MUC_SAO_LUU = "backups"


class LoiDichuyen(Exception):
    pass


class Ngu:
    """Ngu canh dua cho up()/down()."""

    def __init__(self, root):
        self.root = root

    def duong(self, *phan):
        return os.path.join(self.root, *phan)

    def doc_json(self, *phan, mac_dinh=None):
        try:
            with open(self.duong(*phan), encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return mac_dinh

    def ghi_json(self, *phan, data):
        ghi_nguyen_tu(self.duong(*phan), json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8"))


def ghi_nguyen_tu(duong, data, mode=0o600):
    """Ghi vao file tam, fsync, doi ten (mat dien giua chung khong de lai file nua voi)."""
    os.makedirs(os.path.dirname(duong) or ".", exist_ok=True)
    tam = duong + ".tmp"
    fd = os.open(tam, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tam, duong)
    with contextlib.suppress(OSError):
        dfd = os.open(os.path.dirname(duong) or ".", os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)


def doc_phien_ban(root):
    try:
        with open(os.path.join(root, TEN_FILE_PHIEN_BAN), encoding="utf-8") as f:
            return int(json.load(f).get("version", 0))
    except FileNotFoundError:
        return 0
    except (ValueError, OSError, AttributeError) as e:
        raise LoiDichuyen("schema_version.json hong, tu choi chay de khong lam hong them: %s" % e)


def _ghi_phien_ban(root, v):
    ghi_nguyen_tu(os.path.join(root, TEN_FILE_PHIEN_BAN),
                  json.dumps({"version": v, "cap_nhat": time.strftime("%Y-%m-%d %H:%M:%S")}).encode("utf-8"))


def _nhat_ky(root, **kv):
    kv["gio"] = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(os.path.join(root, TEN_NHAT_KY), "a", encoding="utf-8") as f:
            f.write(json.dumps(kv, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
    except OSError:
        pass


@contextlib.contextmanager
def _khoa(root):
    os.makedirs(root, exist_ok=True)
    fd = os.open(os.path.join(root, ".migrate.lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise LoiDichuyen("dang co mot lan migrate khac chay")
        yield
    finally:
        os.close(fd)


def _muc_nho(root):
    """Cac muc cap 1 cua thu muc du lieu se sao luu/khoi phuc (bo qua thu muc nang + khoa + file tam)."""
    for ten in sorted(os.listdir(root)):
        if ten in THU_MUC_NANG or ten == ".migrate.lock" or ten.endswith(".tmp") or ten.startswith(".khoiphuc-"):
            continue
        yield ten


def nhat_lai_giu(root):
    """Khoi phuc bi giet giua chung (het gio, mat dien) de Wazuh/Kuma nam lai trong .khoiphuc-giu-*: dua ve cho cu (chi khi cho cu dang trong), roi don."""
    for ten in os.listdir(root):
        if not ten.startswith(".khoiphuc-giu-"):
            continue
        for rel in BO_QUA_MIGRATE:
            g, dich = os.path.join(root, ten, rel), os.path.join(root, rel)
            if os.path.lexists(g) and not os.path.lexists(dich):
                os.makedirs(os.path.dirname(dich), exist_ok=True)
                os.replace(g, dich)
        shutil.rmtree(os.path.join(root, ten), ignore_errors=True)


def sao_luu(root):
    os.makedirs(os.path.join(root, THU_MUC_SAO_LUU), exist_ok=True)
    duong = os.path.join(root, THU_MUC_SAO_LUU, "truoc-migrate-%s-%d.tgz" % (time.strftime("%Y%m%d-%H%M%S"), os.getpid()))
    with tarfile.open(duong, "w:gz") as t:
        for ten in _muc_nho(root):
            t.add(os.path.join(root, ten), arcname=ten, filter=lambda ti: None if _bi_bo_qua(ti.name) else ti)
    return duong


def loc_giu_quyen(member, path):
    """Bo loc "tar" cua Python xoa quyen GHI cua nhom (0770 -> 0750): thu muc cau hinh Wazuh can bit nay, thieu thi manager tu chan khoi dong ('UNSAFE ... missing 0020'). Giu quyen goc, chi bo setuid/setgid/sticky va quyen ghi cua 'nguoi khac'; chan duong dan/lien ket nguy hiem van do bo loc "tar" lam."""
    m = tarfile.tar_filter(member, path)
    if m is None:
        return None
    return m.replace(mode=member.mode & 0o775, deep=False)


def khoi_phuc(root, tgz):
    """Dua phan nho cua thu muc du lieu ve DUNG nhu trong ban sao luu (xoa file moi sinh them)."""
    with tempfile.TemporaryDirectory(dir=root, prefix=".khoiphuc-") as tam:
        with tarfile.open(tgz) as t:
            if hasattr(tarfile, "data_filter"):
                t.extractall(tam, filter=loc_giu_quyen)  # nosec B202 - bo loc "tar" cua Python + giu quyen ghi nhom
            else:                                     # Python < 3.11.4 (Debian 12 goc): tu loc - chi file/thu muc, ten nam trong `tam`
                for m in t.getmembers():
                    if not (m.isfile() or m.isdir()) or m.name.startswith(("/", "..")) or ".." in m.name.split("/"):
                        raise ValueError("ban sao luu migrate chua muc khong an toan: %r" % m.name)
                t.extractall(tam)  # nosec B202 - da loc tung muc o tren
        giu = tempfile.mkdtemp(dir=root, prefix=".khoiphuc-giu-")           # cung o dia: doi ten tuc thi, khong chep
        try:
            for rel in BO_QUA_MIGRATE:                                         # Wazuh/Kuma dang chay: dung xoa roi thay bang ban cu
                p = os.path.join(root, rel)
                if os.path.lexists(p):
                    os.makedirs(os.path.dirname(os.path.join(giu, rel)), exist_ok=True)
                    os.replace(p, os.path.join(giu, rel))
            for ten in list(_muc_nho(root)):
                if ten.startswith(".khoiphuc-"):
                    continue
                p = os.path.join(root, ten)
                shutil.rmtree(p) if os.path.isdir(p) and not os.path.islink(p) else os.remove(p)
            for ten in os.listdir(tam):
                os.replace(os.path.join(tam, ten), os.path.join(root, ten))
        finally:
            for rel in BO_QUA_MIGRATE:
                g = os.path.join(giu, rel)
                if os.path.lexists(g):
                    dich = os.path.join(root, rel)
                    os.makedirs(os.path.dirname(dich), exist_ok=True)
                    if os.path.lexists(dich):                                  # ban sao luu cu (truoc dinh dang nay) co chep: uu tien ban dang chay
                        shutil.rmtree(dich) if os.path.isdir(dich) and not os.path.islink(dich) else os.remove(dich)
                    os.replace(g, dich)
            shutil.rmtree(giu, ignore_errors=True)


def _ban_sao_thu(root):
    tam = tempfile.mkdtemp(prefix="migrate-thu-")
    for ten in _muc_nho(root):
        nguon, dich = os.path.join(root, ten), os.path.join(tam, ten)
        if os.path.isdir(nguon):
            shutil.copytree(nguon, dich, symlinks=True,
                            ignore=lambda d, names: [n for n in names if _bi_bo_qua(os.path.relpath(os.path.join(d, n), root))])
        else:
            shutil.copy2(nguon, dich)
    return tam


def _ds_hop_le(migrations):
    ds = sorted(migrations, key=lambda m: m[0])
    so = [m[0] for m in ds]
    if so != list(range(1, len(ds) + 1)):
        raise LoiDichuyen("so phien ban phai lien tuc 1..N, dang co: %s" % so)
    return ds


def _chay_chuoi(root, buoc, huong):
    """buoc: list (v, ten, ham). Chay lan luot; tra ve phien ban cuoi (huong 'len' = v, 'xuong' = v-1)."""
    ngu = Ngu(root)
    ket = None
    for v, ten, ham in buoc:
        if ham is None:
            raise LoiDichuyen("migration %d (%s) khong hoan tac duoc" % (v, ten))
        ham(ngu)
        ket = v if huong == "len" else v - 1
        _ghi_phien_ban(root, ket)
    return ket


def _thuc_hien(root, buoc, huong):
    with _khoa(root):
        nhat_lai_giu(root)
        tgz = sao_luu(root)
        _nhat_ky(root, viec=huong, buoc=[b[0] for b in buoc], sao_luu=tgz)
        tam = _ban_sao_thu(root)
        try:
            try:
                _chay_chuoi(tam, buoc, huong)
            except Exception as e:
                _nhat_ky(root, viec=huong, ket_qua="chay thu loi, du lieu that chua bi dung toi", loi=repr(e))
                raise LoiDichuyen("chay thu tren ban sao bi loi (du lieu that nguyen ven): %r" % (e,))
        finally:
            shutil.rmtree(tam, ignore_errors=True)
        try:
            ket = _chay_chuoi(root, buoc, huong)
        except Exception as e:
            khoi_phuc(root, tgz)
            _nhat_ky(root, viec=huong, ket_qua="loi giua chung, da khoi phuc", loi=repr(e))
            raise LoiDichuyen("loi giua chung, da tra du lieu ve nhu cu: %r" % (e,))
        _nhat_ky(root, viec=huong, ket_qua="xong", phien_ban=ket)
        return ket


def chay(root, migrations, den=None):
    """Len phien ban `den` (mac dinh: moi nhat). Khong con gi de lam -> tra phien ban hien tai, khong sao luu."""
    ds = _ds_hop_le(migrations)
    hien = doc_phien_ban(root) if os.path.isdir(root) else 0
    cuoi = den if den is not None else len(ds)
    if cuoi > len(ds) or cuoi < 0:
        raise LoiDichuyen("khong co phien ban %s" % cuoi)
    if hien > len(ds):
        raise LoiDichuyen("du lieu o phien ban %d moi hon ma (%d) - khong tu ha cap" % (hien, len(ds)))
    buoc = [(v, ten, up) for v, ten, up, _down in ds if hien < v <= cuoi]
    if not buoc:
        return hien
    return _thuc_hien(root, buoc, "len")


def hoan_tac(root, migrations, ve=None):
    """Lui ve phien ban `ve` (mac dinh: lui 1 buoc)."""
    ds = _ds_hop_le(migrations)
    hien = doc_phien_ban(root)
    dich = ve if ve is not None else max(hien - 1, 0)
    if dich >= hien:
        return hien
    buoc = [(v, ten, down) for v, ten, _up, down in reversed(ds) if dich < v <= hien]
    return _thuc_hien(root, buoc, "xuong")


# ------------------------------------------------------------- danh sach migration that cua san pham
def _m1_up(ngu):
    """Phien ban 1 = moc xuat phat (bo cuc du lieu cua 1.9.5). Khong doi gi, chi dong dau schema_version."""


def _m2_up(ngu):
    """2.0.10: rbac.json -> kho nguoi dung moi; phien.json: bo mat khau, sao chep danh sach thiet bi cho tung user (core/chuyen_nguoidung.py). Khong sua rbac.json."""
    from consolesystem.core import chuyen_nguoidung
    chuyen_nguoidung.chuyen(ngu.root)


def _m2_down(ngu):
    from consolesystem.core import chuyen_nguoidung
    chuyen_nguoidung.huy_chuyen(ngu.root)


MIGRATIONS = [
    (1, "moc-xuat-phat-1.9.5", _m1_up, lambda ngu: None),
    (2, "rbac-sang-nguoi-dung-2.0.10", _m2_up, _m2_down),
]


# ============================================================ A3: chuyen sang bo cuc /var/lib/console-system
# Bo cuc moi:  config/ secrets/ pki/ data/ deploy/ storage/ backups/ updates/   (+ .bo-cuc-moi la dau "da chuyen")
# Bo cuc cu:   /var/lib/console-pi (du lieu, lan ca trienkhai/pki, kho-trungtam.json...) + vai file canh ma o /opt/console-pi
# Nguyen tac: SAO CHEP -> kiem ma bam TUNG file -> doi ten nguyen tu -> chuong trinh doi sang cho moi.
# Ban CU khong bi sua/xoa (hoan tac = doi ten thu muc moi di cho khac). deploy/ va storage/ (nang, nhieu GB) KHONG chep:
# o bo cuc moi chung la lien ket toi thu muc cu (chuyen han o buoc sau, khi da chay on dinh).
DAU_BO_CUC_MOI = ".bo-cuc-moi"
THU_MUC_LIEN_KET = ("deploy", "storage")

# (nguon, duong tuong doi) -> duong dich trong thu muc moi. nguon: "opt" = /opt/console-pi, "dl" = thu muc du lieu cu.
ANH_XA = {
    ("opt", "config.json"): "config/config.json",
    ("opt", "port-names.json"): "config/port-names.json",
    ("opt", "screen-rotation"): "config/screen-rotation",
    ("opt", "force-ap.flag"): "config/force-ap.flag",
    ("opt", "wifi-mac-spoof.flag"): "config/wifi-mac-spoof.flag",
    ("opt", "flask-secret.key"): "secrets/flask-secret.key",
    ("opt", "nettools/ifthen-rules.json"): "config/ifthen-rules.json",
    ("opt", "captures"): "data/captures",
    ("opt", "backups"): "data/thiet-bi-backups",
    ("opt", "tftp"): "data/tftp",
    ("dl", "command-library.json"): "config/command-library.json",
    ("dl", "samba-deploy.key"): "secrets/samba-deploy.key",
    ("dl", "kho-trungtam.json"): "secrets/kho-trungtam.json",
    ("dl", "cf-access.json"): "secrets/cf-access.json",
    ("dl", "trienkhai/.khoa"): "secrets/trienkhai.khoa",
    ("dl", "trienkhai/pki"): "pki",
}


def _bam_file(duong):
    import hashlib
    h = hashlib.sha256()
    with open(duong, "rb") as f:
        for kh in iter(lambda: f.read(1 << 20), b""):
            h.update(kh)
    return h.hexdigest()


def _chep_va_kiem(nguon, dich, lan=3):
    """Chep 1 file giu quyen/chu so huu/gio; bam nguon truoc & sau khi chep phai bang bam dich (nguon doi giua chung -> chep lai)."""
    os.makedirs(os.path.dirname(dich), exist_ok=True)
    for _ in range(lan):
        b1 = _bam_file(nguon)
        shutil.copy2(nguon, dich)
        st = os.stat(nguon)
        with contextlib.suppress(OSError):
            os.chown(dich, st.st_uid, st.st_gid)
        if b1 == _bam_file(dich) == _bam_file(nguon):
            return b1
    raise LoiDichuyen("file doi lien tuc khi chep (dung dich vu roi chay lai): %s" % nguon)


def _ds_nguon(cu, opt):
    """Liet ke (nguon_tuyet_doi, dich_tuong_doi) cho moi file can chep."""
    xong_dl = {}
    ra = []
    for (loai, rel), dich in ANH_XA.items():
        goc = opt if loai == "opt" else cu
        p = os.path.join(goc, rel)
        if os.path.isdir(p):
            for d, _ds, fs in os.walk(p):
                for f in sorted(fs):
                    fp = os.path.join(d, f)
                    ra.append((fp, os.path.join(dich, os.path.relpath(fp, p))))
        elif os.path.isfile(p):
            ra.append((p, dich))
        if loai == "dl":
            xong_dl[rel] = True
    daco = {rel for (loai, rel) in ANH_XA if loai == "dl"}
    if os.path.isdir(cu):
        for d, ds, fs in os.walk(cu):
            rd = os.path.relpath(d, cu)
            ds[:] = sorted(x for x in ds if not (rd == "." and x in THU_MUC_LIEN_KET))
            for x in ds:          # thu muc rong cung giu (ma dung makedirs, nhung giu cho giong het)
                rx = os.path.normpath(os.path.join(rd, x))
                if not any(rx == m or rx.startswith(m + os.sep) for m in daco):
                    ra.append((None, os.path.join("data", rx)))
            for f in sorted(fs):
                if f.endswith(("-wal", "-shm")) and f.startswith("console.db"):
                    continue
                rel = os.path.normpath(os.path.join(rd, f))
                if any(rel == m or rel.startswith(m + os.sep) for m in daco):
                    continue           # da co trong anh xa
                ra.append((os.path.join(d, f), os.path.join("data", rel)))
    return ra


def dua_ve_bo_cuc_moi(cu, opt, moi):
    """Chep du lieu bo cuc cu sang bo cuc moi. Tra ve so file da chep. Loi -> don dep ban dang chep, KHONG dong toi ban cu."""
    if os.path.exists(os.path.join(moi, DAU_BO_CUC_MOI)):
        raise LoiDichuyen("%s da la bo cuc moi" % moi)
    if os.path.exists(moi) and os.listdir(moi):
        raise LoiDichuyen("%s da co noi dung, khong ghi de" % moi)
    for wal in (os.path.join(cu, "console.db-wal"), os.path.join(cu, "data", "console.db-wal")):
        if os.path.exists(wal) and os.path.getsize(wal) > 0:
            raise LoiDichuyen("co so du lieu dang mo (WAL chua gop) - dung dich vu truoc khi chuyen: %s" % wal)
    tam = moi + ".dang-chuyen"
    shutil.rmtree(tam, ignore_errors=True)
    os.makedirs(tam, mode=0o755)
    try:
        bang = {}
        for nguon, dich in _ds_nguon(cu, opt):
            if nguon is None:
                os.makedirs(os.path.join(tam, dich), exist_ok=True)
                continue
            bang[dich] = _chep_va_kiem(nguon, os.path.join(tam, dich))
        for ten in ("config", "secrets", "pki", "data", "backups", "updates"):
            os.makedirs(os.path.join(tam, ten), exist_ok=True)
        os.chmod(os.path.join(tam, "secrets"), 0o700)
        os.chmod(os.path.join(tam, "pki"), 0o700)
        for ten in THU_MUC_LIEN_KET:
            goc = os.path.join(cu, ten)
            if os.path.isdir(goc):
                os.symlink(goc, os.path.join(tam, ten))          # nang: de nguyen o cho cu, bo cuc moi tro toi
            else:
                os.makedirs(os.path.join(tam, ten), exist_ok=True)      # khong dong vao ban cu
        ghi_nguyen_tu(os.path.join(tam, "da-chep.json"),
                      json.dumps({"tu": cu, "opt": opt, "gio": time.strftime("%Y-%m-%d %H:%M:%S"), "sha256": bang},
                                 indent=1, sort_keys=True).encode("utf-8"), 0o600)
        _ghi_phien_ban(tam, 1)
        ghi_nguyen_tu(os.path.join(tam, DAU_BO_CUC_MOI), b"2\n", 0o644)       # ghi CUOI: co dau nay moi coi la da chuyen
        if os.path.isdir(moi):
            os.rmdir(moi)
        os.rename(tam, moi)
    except BaseException:
        shutil.rmtree(tam, ignore_errors=True)
        raise
    return len(bang)


def kiem_bo_cuc_moi(moi):
    """Bam lai tung file trong thu muc moi so voi da-chep.json. Tra ve danh sach file sai (rong = tot)."""
    with open(os.path.join(moi, "da-chep.json"), encoding="utf-8") as f:
        bang = json.load(f)["sha256"]
    sai = []
    for dich, b in bang.items():
        p = os.path.join(moi, dich)
        if not os.path.isfile(p) or _bam_file(p) != b:
            sai.append(dich)
    return sai


def hoan_tac_bo_cuc(moi):
    """Chuyen thu muc moi di cho khac (KHONG xoa) -> chuong trinh tu quay ve bo cuc cu. Tra ve ten moi."""
    if not os.path.exists(os.path.join(moi, DAU_BO_CUC_MOI)):
        raise LoiDichuyen("%s khong phai bo cuc moi" % moi)
    dich = "%s.da-hoan-tac-%s" % (moi, time.strftime("%Y%m%d-%H%M%S"))
    os.rename(moi, dich)
    return dich


def tao_bo_cuc_moi(moi):
    """May CAI MOI HOAN TOAN (khong co du lieu cu): tao san bo cuc moi, dau ghi cuoi cung."""
    if os.path.exists(os.path.join(moi, DAU_BO_CUC_MOI)):
        return False
    for ten in ("config", "secrets", "pki", "data", "deploy", "storage", "backups", "updates"):
        os.makedirs(os.path.join(moi, ten), exist_ok=True)
    os.chmod(moi, 0o755)
    os.chmod(os.path.join(moi, "secrets"), 0o700)
    os.chmod(os.path.join(moi, "pki"), 0o700)
    _ghi_phien_ban(moi, 1)
    ghi_nguyen_tu(os.path.join(moi, DAU_BO_CUC_MOI), b"2\n", 0o644)
    return True
