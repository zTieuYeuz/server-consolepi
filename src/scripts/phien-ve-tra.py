#!/usr/bin/env python3
# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""Cho scripts/phien-mo.sh (2.0.10 GD6): phien-ve-tra.py <ve> -> in "<rw|ro> <ten_tmux> <chu> <ma>" (exit 1 neu ve khong co / het han / phien da dong).
Ve la chuoi ngau nhien 'v<16 hex>' do dashboard cap cho CHU phien (core/phien_co_chu.py); cong nginx /_auth da doi chieu ve voi nguoi dang vao. Tien trinh doc lap, chi dung thu vien chuan."""
import json
import os
import re
import sys
import time

ve = sys.argv[1] if len(sys.argv) > 1 else ""
if not re.fullmatch(r"v[0-9a-f]{16}", ve):
    sys.exit(1)


def _du_lieu():
    """Cung quy tac voi ui/duongdan.py, phien-chay.py (tien trinh doc lap)."""
    goc = os.environ.get("CONSOLE_PI_DATA")
    if not goc:
        moi = "/var/lib/console-system"
        goc = moi if os.path.exists(os.path.join(moi, ".bo-cuc-moi")) else "/var/lib/console-pi"
    return os.path.join(goc, "data") if os.path.exists(os.path.join(goc, ".bo-cuc-moi")) else goc


try:
    p = json.load(open(os.path.join(_du_lieu(), "phien-dang-mo.json"), encoding="utf-8"))["ve"][ve]
except (OSError, ValueError, KeyError):
    sys.exit(1)
if p.get("che") == "ro" and p.get("het", 0) < time.time():
    sys.exit(1)
if not (re.fullmatch(r"p-[a-z0-9-]{1,8}-[a-z0-9][a-zA-Z0-9-]{0,47}", p.get("tmux", "")) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", p.get("chu", ""))
        and re.fullmatch(r"[a-z0-9][a-zA-Z0-9-]{0,47}", p.get("ma", ""))):
    sys.exit(1)
print(("ro" if p.get("che") == "ro" else "rw"), p["tmux"], p["chu"], p["ma"])
