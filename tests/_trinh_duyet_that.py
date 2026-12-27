"""Chay trang HTML trong Chromium headless THAT (chrome-headless-shell cua Playwright, khong can module playwright): tra ve DOM sau khi JS chay.
Dung cho test XSS: dat tai trong trang khong duoc tao the / thuoc tinh moi. Dat TMPDIR ngan (vd /tmp/t) de Chromium khong loi duong dan."""
import glob
import os
import subprocess
import tempfile

import pytest


def _tim():
    for mau in ("~/.cache/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell", "/usr/bin/chromium"):
        r = sorted(glob.glob(os.path.expanduser(mau)))
        if r:
            return r[-1]
    return None


CHROME = _tim()
can_chrome = pytest.mark.skipif(not CHROME, reason="khong co chromium headless")


def chay(html, query=""):
    with tempfile.TemporaryDirectory(prefix="cs-br-") as d:
        f = os.path.join(d, "t.html")
        open(f, "w", encoding="utf-8").write(html)
        r = subprocess.run([CHROME, "--no-sandbox", "--disable-gpu", "--user-data-dir=" + os.path.join(d, "u"), "--virtual-time-budget=4000", "--dump-dom", "file://" + f + query],
                           capture_output=True, text=True, timeout=90)
        assert r.returncode == 0, r.stderr[-400:]
        return r.stdout


# onerror/onload cua tai trong dat co tren <html>: co mat trong DOM nghia la script cua ke tan cong da chay
TAI = "<img src=x onerror=\"document.documentElement.setAttribute('data-pwn','1')\">"


def pwn(dom):
    """True neu script cua tai trong DA chay (dau nam o thuoc tinh the <html>, khong phai trong chu cua trang)."""
    import re
    return bool(re.search(r"<html[^>]*data-pwn", dom))
