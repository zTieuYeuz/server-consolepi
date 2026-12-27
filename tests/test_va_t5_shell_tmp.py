"""T5 (2.2.2): tep .cmd cua shell tu xa khong ghi vao %TEMP% doan duoc ma vao ProgramData\\ConsoleSystem\\tmp (da khoa), ten ngau nhien."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from consolesystem.features.uem import uem_agent_cs as CS


def test_t5_shell_khong_dung_temp_doan_duoc():
    cs = CS.nguon()
    assert '"cs-shell-" + p.Id' not in cs
    assert 'Path.Combine(Data, "tmp", "cs-shell-" + Guid.NewGuid().ToString("N"))' in cs


def test_t5_don_thu_muc_cs_shell_con_sot_khi_khoi_dong():
    assert 'GetDirectories(Path.Combine(Data, "tmp"), "cs-shell-*")' in CS.nguon()
