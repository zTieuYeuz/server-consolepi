"""Quote chuoi cho PowerShell (dung chung cho moi noi sinh lenh PS)."""
import re


def ps_chuoi(x):
    # PowerShell coi U+2018..U+201B cung la dau nhay don: nhan doi het, neu khong ten file/font chen duoc lenh
    return "'" + re.sub("['‘’‚‛]", lambda m: m.group() * 2, str(x)) + "'"
