"""Khung migration (A2): thu tren thu muc du lieu gia, khong dung du lieu that."""
import hashlib
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from consolesystem.core import dichuyen as M  # noqa: E402


def bam(root):
    """{duong tuong doi: sha1} cua PHAN NHO (bo qua thu muc nang, backups, nhat ky, khoa, schema)."""
    ra = {}
    for d, ds, fs in os.walk(root):
        rel = os.path.relpath(d, root)
        ds[:] = [x for x in ds if not (rel == "." and x in M.THU_MUC_NANG)]
        for f in fs:
            if f in (".migrate.lock", M.TEN_NHAT_KY, M.TEN_FILE_PHIEN_BAN):
                continue
            p = os.path.join(d, f)
            ra[os.path.relpath(p, root)] = hashlib.sha1(open(p, "rb").read()).hexdigest()
    return ra


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "du-lieu"
    (r / "data").mkdir(parents=True)
    (r / "data" / "may.json").write_text(json.dumps({"ds": [1, 2, 3]}, ensure_ascii=False, indent=2, sort_keys=True))
    (r / "secrets").mkdir()
    (r / "secrets" / "khoa").write_text("bi-mat")
    (r / "deploy").mkdir()
    (r / "deploy" / "anh.wim").write_text("NANG" * 10)
    return str(r)


def them_cot(ngu):
    d = ngu.doc_json("data", "may.json")
    d["cot"] = "moi"
    ngu.ghi_json("data", "may.json", data=d)


def bo_cot(ngu):
    d = ngu.doc_json("data", "may.json")
    d.pop("cot", None)
    ngu.ghi_json("data", "may.json", data=d)


def doi_ten(ngu):
    os.rename(ngu.duong("secrets", "khoa"), ngu.duong("secrets", "khoa.moi"))


def hoan_doi_ten(ngu):
    os.rename(ngu.duong("secrets", "khoa.moi"), ngu.duong("secrets", "khoa"))


def hong(ngu):
    raise RuntimeError("hong gia")


DS = [(1, "them-cot", them_cot, bo_cot), (2, "doi-ten", doi_ten, hoan_doi_ten)]


def test_chay_den_moi_nhat_va_ghi_phien_ban(root):
    assert M.chay(root, DS) == 2
    assert M.doc_phien_ban(root) == 2
    assert json.load(open(os.path.join(root, "data", "may.json")))["cot"] == "moi"
    assert os.path.exists(os.path.join(root, "secrets", "khoa.moi"))
    assert os.listdir(os.path.join(root, "backups"))           # co ban sao luu truoc khi chay
    assert open(os.path.join(root, "deploy", "anh.wim")).read() == "NANG" * 10


def test_chay_lai_khong_lam_gi(root):
    M.chay(root, DS)
    truoc = bam(root)
    n_bak = len(os.listdir(os.path.join(root, "backups")))
    assert M.chay(root, DS) == 2
    assert bam(root) == truoc and len(os.listdir(os.path.join(root, "backups"))) == n_bak


def test_loi_giua_chung_tra_du_lieu_ve_nhu_cu(root, monkeypatch):
    # buoc 1 thanh cong, buoc 2 hong CHI KHI chay that (chay thu tren ban sao cho qua) -> phai khoi phuc ca buoc 1
    that = []

    def hong_khi_that(ngu):
        if ngu.root == root:
            that.append(1)
            raise RuntimeError("mat dien gia")
        doi_ten(ngu)

    truoc = bam(root)
    with pytest.raises(M.LoiDichuyen):
        M.chay(root, [DS[0], (2, "hong-that", hong_khi_that, None)])
    assert that and bam(root) == truoc
    assert M.doc_phien_ban(root) == 0


def test_chay_thu_loi_thi_du_lieu_that_chua_dung_toi(root):
    truoc = bam(root)
    with pytest.raises(M.LoiDichuyen, match="chay thu"):
        M.chay(root, [DS[0], (2, "hong", hong, None)])
    assert bam(root) == truoc and M.doc_phien_ban(root) == 0


def test_hoan_tac_lui_mot_buoc_va_ve_0(root):
    truoc = bam(root)
    M.chay(root, DS)
    assert M.hoan_tac(root, DS) == 1
    assert os.path.exists(os.path.join(root, "secrets", "khoa"))
    assert M.hoan_tac(root, DS, ve=0) == 0
    assert bam(root) == truoc


def test_hoan_tac_tu_choi_neu_khong_co_down(root):
    M.chay(root, [(1, "mot-chieu", them_cot, None)])
    truoc = bam(root)
    with pytest.raises(M.LoiDichuyen):
        M.hoan_tac(root, [(1, "mot-chieu", them_cot, None)])
    assert bam(root) == truoc and M.doc_phien_ban(root) == 1


def test_khong_tu_ha_cap_khi_du_lieu_moi_hon_ma(root):
    M.chay(root, DS)
    with pytest.raises(M.LoiDichuyen, match="moi hon"):
        M.chay(root, DS[:1])


def test_phien_ban_phai_lien_tuc(root):
    with pytest.raises(M.LoiDichuyen):
        M.chay(root, [(1, "a", them_cot, None), (3, "c", them_cot, None)])


def test_schema_version_hong_thi_tu_choi(root):
    open(os.path.join(root, M.TEN_FILE_PHIEN_BAN), "w").write("{hong")
    with pytest.raises(M.LoiDichuyen, match="hong"):
        M.chay(root, DS)


def test_khoa_chay_dong_thoi(root):
    import fcntl
    fd = os.open(os.path.join(root, ".migrate.lock"), os.O_RDWR | os.O_CREAT)
    fcntl.flock(fd, fcntl.LOCK_EX)
    try:
        with pytest.raises(M.LoiDichuyen, match="khac chay"):
            M.chay(root, DS)
    finally:
        os.close(fd)


def test_nhat_ky_ghi_tung_dong_json(root):
    M.chay(root, DS)
    dong = [json.loads(x) for x in open(os.path.join(root, M.TEN_NHAT_KY))]
    assert dong[-1]["ket_qua"] == "xong" and dong[-1]["phien_ban"] == 2


def test_danh_sach_that_cua_san_pham_hop_le(root):
    assert M.chay(root, M.MIGRATIONS) == len(M.MIGRATIONS)


def test_khung_migrate_bo_qua_wazuh_kuma_va_giu_nguyen_khi_khoi_phuc(root):
    """QA 20/12: nen+chep ca data/wazuh (hang tram MB) moi lan migrate lam buoc chuyen du lieu treo ~15 phut. Wazuh/Kuma khong thuoc migration: khong sao luu, khong chep thu, khoi phuc khong xoa."""
    import tarfile
    for rel, nd in (("data/wazuh/volumes/etc/ossec.conf", "WZ"), ("data/uptime-kuma/kuma.db", "KUMA"), ("data/nho.json", "v1")):
        p = os.path.join(str(root), rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").write(nd)
    tgz = M.sao_luu(str(root))
    with tarfile.open(tgz) as t:
        ten = t.getnames()
    assert any(n.endswith("data/nho.json") for n in ten)
    assert not any("wazuh" in n or "uptime-kuma" in n for n in ten)
    tam = M._ban_sao_thu(str(root))
    try:
        assert os.path.exists(os.path.join(tam, "data", "nho.json"))
        assert not os.path.exists(os.path.join(tam, "data", "wazuh")) and not os.path.exists(os.path.join(tam, "data", "uptime-kuma"))
    finally:
        import shutil
        shutil.rmtree(tam, ignore_errors=True)
    open(os.path.join(str(root), "data", "nho.json"), "w").write("v2-hong")
    open(os.path.join(str(root), "data", "wazuh", "volumes", "etc", "ossec.conf"), "w").write("WZ-moi-hon")   # dich vu dang chay ghi tiep trong luc migrate
    M.khoi_phuc(str(root), tgz)
    assert open(os.path.join(str(root), "data", "nho.json")).read() == "v1"                                   # du lieu migration ve dung ban cu
    assert open(os.path.join(str(root), "data", "wazuh", "volumes", "etc", "ossec.conf")).read() == "WZ-moi-hon"    # Wazuh nguyen ven tai cho
    assert open(os.path.join(str(root), "data", "uptime-kuma", "kuma.db")).read() == "KUMA"
    assert not [x for x in os.listdir(str(root)) if x.startswith(".khoiphuc-")]


def test_khung_migrate_khong_dung_toi_wazuh_du_lieu_cap_1(root):
    """QA 20/12 (doc /proc/<pid>/fd): wazuh-du-lieu (12 GB, ngoai data/) bi nen+chep moi lan migrate. Thu muc cap 1 nay phai ngoai sao luu/chep thu va khoi phuc khong xoa."""
    import shutil
    import tarfile
    p = os.path.join(str(root), "wazuh-du-lieu", "indexer", "to.sst")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write("LON")
    tgz = M.sao_luu(str(root))
    with tarfile.open(tgz) as t:
        assert not [n for n in t.getnames() if "wazuh-du-lieu" in n]
    tam = M._ban_sao_thu(str(root))
    try:
        assert not os.path.exists(os.path.join(tam, "wazuh-du-lieu"))
    finally:
        shutil.rmtree(tam, ignore_errors=True)
    M.khoi_phuc(str(root), tgz)
    assert open(p).read() == "LON"


def test_khoi_phuc_bi_giet_giua_chung_thi_lan_sau_nhat_lai_wazuh(root):
    """Wazuh nam lai trong .khoiphuc-giu-* thi lan migrate sau dua ve cho cu, va khong nen no vao sao luu."""
    r = str(root)
    giu = os.path.join(r, ".khoiphuc-giu-xyz", "data", "wazuh")
    os.makedirs(giu)
    open(os.path.join(giu, "ossec.conf"), "w").write("CAUHINH")
    os.makedirs(os.path.join(r, "data"), exist_ok=True)
    import tarfile
    assert not [n for n in tarfile.open(M.sao_luu(r)).getnames() if ".khoiphuc-" in n]
    M.nhat_lai_giu(r)
    assert open(os.path.join(r, "data", "wazuh", "ossec.conf")).read() == "CAUHINH"
    assert not os.path.exists(os.path.join(r, ".khoiphuc-giu-xyz"))
