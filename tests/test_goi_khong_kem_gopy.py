"""Goi cap nhat KHONG duoc kem cau hinh Gop y / token. Chay that tools/phat-hanh-2.0.sh, thay buoc ky bang ban gia."""
import os
import shutil
import subprocess

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAM = ("gopy-dich.json", "cf-access.json")


def test_goi_khong_kem_cau_hinh_gop_y(tmp_path):
    repo = tmp_path / "repo"
    for m in ("src", "tools", "systemd", "config"):
        shutil.copytree(os.path.join(GOC, m), repo / m, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(os.path.join(GOC, "VERSION"), repo)
    for f in CAM:                                   # tep gia nam san trong cay nguon cung khong duoc vao goi
        (repo / f).write_text("{}")
    ds = tmp_path / "ten-tep.txt"
    (repo / "tools" / "phat-hanh-ky.py").write_text(   # khong ky gi: chi ghi ten tep cua cay se dong goi roi dung
        "import os, sys\n"
        "goc = sys.argv[sys.argv.index('--ban') + 1]\n"
        "open(%r, 'w').write('\\n'.join(f for _, _, fs in os.walk(goc) for f in fs))\n"
        "sys.exit(3)\n" % str(ds))
    khoa = tmp_path / "khoa-gia"
    khoa.mkdir()
    (khoa / "phat-hanh.khoa-rieng.json").write_text("{}")
    r = subprocess.run(["bash", str(repo / "tools" / "phat-hanh-2.0.sh"), "--phien-ban", "9.9.9", "--so-phat-hanh", "99",
                        "--khoa", str(khoa), "--ra", str(tmp_path / "ra")],
                       env=dict(os.environ, CS_KHOA_MAT_KHAU_PHAT_HANH="gia"), capture_output=True, text=True, timeout=120)
    assert r.returncode == 3, r.stdout + r.stderr
    ten = ds.read_text().split("\n")
    assert "VERSION" in ten and not [f for f in ten if f in CAM]
