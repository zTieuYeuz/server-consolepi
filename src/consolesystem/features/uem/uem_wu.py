# Console System - (c) 2026 zTieuYeuz. All rights reserved.
"""CAP NHAT WINDOWS NGAY - phia Console: kho dot rieng + giao thuc voi agent.

Agent tu tri (giu lenh, tu hoi nguoi dung, tu cai, bao ket qua bu). Console chi:
  * gui `wu_lenh` / `wu_huy` / `wu_khoi_phuc` khi agent bao dang giu dot khac (khoa `wu` trong nhip; agent cu khong co khoa nay thi khong gui);
  * nhan `kq_wu`, tra `ack_wu`;
  * giu tu cap nhat khi agent bao `dang_cai` (co tran).
Lenh chi gom so va ma dot: quyen "Cap nhat Windows" KHONG phai quyen chay lenh. `kq_wu` la du lieu khong tin.
"""
import os
import secrets
import sys as _sys
import time

from ui import tk_dulieu as DL
from ui.tk_dulieu import KhoLon

_sys.modules["ui.uem_wu"] = _sys.modules[__name__]

DOT = KhoLon("uem_wu_dot", {})   # {dot_id: {loai: cai|khoi_phuc, bat_dau, hen, het_han, gio_nhac, boi, may: {may_id: {ten, tt, tb, kb, hoan, luc}}}}
CAI = KhoLon("uem_wu_cai", {})   # {may_id: gio dau tien thay dang_cai} - ghi dia de khoi dong lai Console khong dat lai tran

# Gia tri da duyet: trang tao dot khong cho sua (chi gio nhac)
DEM_GIAY, HOAN_PHUT, HOAN_TOI_DA, HAN_NGAY = 600, 240, 2, 14
GIO_NHAC_MAC = 16 * 60 + 30
TRAN_DANG_CAI = 6 * 3600
GIU_DOT = 100

TRANG_THAI = {
    "cho": "Chờ máy bật", "da_hen": "Đã hẹn", "dang_hoi": "Đang hỏi người dùng", "hoan": "Người dùng hoãn", "dang_cai": "Đang cài",
    "cho_khoi_dong": "Chờ khởi động lại", "xong": "Hoàn tất", "khong_co_ban": "Không có bản mới", "loi": "Lỗi", "het_han": "Hết hạn",
    "da_huy": "Đã hủy", "da_tra": "Đã trả Windows Update về như cũ", "bo_qua": "Bỏ qua",
}
CUOI = frozenset(("xong", "khong_co_ban", "loi", "het_han", "da_huy", "da_tra", "bo_qua"))
TU_AGENT = frozenset(TRANG_THAI) - {"cho"}
CHUA_HO_TRO = "Agent trên máy chưa hỗ trợ (cần bản mới)."
_CHUA_LAM = ("cho", "da_hen", "dang_hoi", "hoan")   # trang thai "chua cai gi": sau khi da huy thi khong de len


def ly_do_bo_qua(m):
    """'' neu may nhan duoc lenh; nguoc lai ly do (hien cho quan tri)."""
    if not ((m.get("agent") or {}).get("serie")):
        return "Máy chưa cài agent."
    hdh = ((m.get("bao_cao") or {}).get("operatingsystem") or {})
    ed, ten = str(hdh.get("edition") or ""), str(hdh.get("description") or "")
    if ed.startswith("Server") or "Server" in ten:
        return "Windows Server: bản này chưa hỗ trợ."
    if ed.startswith("Core") or ten.rstrip().endswith("Home"):
        return "Windows Home: không đặt được chính sách giữ máy không tự khởi động."
    return ""


def _so(v, thap, cao, mac):
    return min(cao, max(thap, v)) if isinstance(v, int) and not isinstance(v, bool) else mac


def _them(loai, may_ids, boi, **them):
    now = time.time()
    dot_id = secrets.token_hex(8)
    theo_id = {m["id"]: m for m in DL.MAY.doc()}
    may = {}
    for mid in dict.fromkeys(may_ids):
        m = theo_id.get(mid)
        if m is None:
            continue
        ly = ly_do_bo_qua(m)
        if loai == "khoi_phuc" and ((m.get("agent") or {}).get("serie")):
            ly = ""                      # tra chinh sach ve thi may nao co agent cung lam duoc
        may[mid] = {"ten": str(m.get("ten") or (m.get("bao_cao") or {}).get("hostname") or mid)[:80],
                    "tt": "bo_qua" if ly else "cho", "tb": ly, "kb": [], "hoan": 0, "luc": now}
    if not may:
        raise ValueError("Chưa chọn máy nào.")
    d = dict(loai=loai, bat_dau=now, boi=str(boi)[:80], may=may, **them)

    def f(ds):
        for cu in ds.values():          # dot moi thay dot cu tren cung may
            for mid, x in cu["may"].items():
                if mid in may and may[mid]["tt"] == "cho" and x["tt"] not in CUOI:
                    x.update(tt="da_huy", tb="Thay bằng đợt mới hơn.", luc=now)
        ds[dot_id] = d
        for k in sorted(ds, key=lambda k: ds[k]["bat_dau"])[:-GIU_DOT]:
            del ds[k]
    DOT.sua(f)
    return dot_id


def tao(may_ids, gio_nhac=GIO_NHAC_MAC, hen=0, nguoi=""):
    now = time.time()
    hen = _so(hen, 0, int(now) + 30 * 86400, 0)
    return _them("cai", may_ids, nguoi, hen=hen, gio_nhac=_so(gio_nhac, 0, 1439, GIO_NHAC_MAC), het_han=int(max(now, hen) + HAN_NGAY * 86400))


def khoi_phuc(may_ids, nguoi=""):
    return _them("khoi_phuc", may_ids, nguoi, hen=0, gio_nhac=GIO_NHAC_MAC, het_han=int(time.time() + 30 * 86400))


def huy(dot_id, may_id=None):
    def f(ds):
        for mid, x in (ds.get(dot_id) or {}).get("may", {}).items():
            if x["tt"] not in CUOI and may_id in (None, mid):
                x.update(tt="da_huy", tb="", luc=time.time())
    DOT.sua(f)


def _thoi_gian():
    """(giay dem nguoc, phut moi lan hoan). CS_WU_THU="giay,phut" chi de thu tren may ao; khong co tren giao dien."""
    try:
        dem, hoan = (int(x) for x in os.environ.get("CS_WU_THU", "").split(","))
    except ValueError:
        return DEM_GIAY, HOAN_PHUT
    return _so(dem, 60, 3600, DEM_GIAY), _so(hoan, 1, HOAN_PHUT, HOAN_PHUT)


def viec_cho(may_id, wu):
    """Viec gui cho agent o nhip nay (None = khong co). `wu` = khoa agent gui: {"dot": ma dot dang giu}."""
    ds = DOT.doc()
    moi_nhat = max(((k, d) for k, d in ds.items() if may_id in d["may"] and d["may"][may_id]["tt"] != "bo_qua"), key=lambda x: x[1]["bat_dau"], default=None)
    if moi_nhat is None:
        return None
    dot_id, d = moi_nhat
    tt = d["may"][may_id]["tt"]
    if not isinstance(wu, dict):               # may dang noi nhung agent chua biet giao thuc: ghi ro mot lan, dung de "Cho may bat" mai
        if tt == "cho" and d["may"][may_id]["tb"] != CHUA_HO_TRO:
            DOT.sua(lambda ds: ds[dot_id]["may"][may_id].update(tb=CHUA_HO_TRO) if dot_id in ds else None)
        return None
    giu = str(wu.get("dot") or "")
    if tt == "da_huy":
        return {"id": secrets.token_hex(8), "kieu": "wu_huy", "dot": dot_id} if giu == dot_id else None
    if tt in CUOI or giu == dot_id or d["het_han"] < time.time():
        return None
    if d["loai"] == "khoi_phuc":
        return {"id": secrets.token_hex(8), "kieu": "wu_khoi_phuc", "dot": dot_id}
    dem, hoan = _thoi_gian()
    return {"id": secrets.token_hex(8), "kieu": "wu_lenh", "dot": dot_id, "hen": d["hen"], "dem": dem, "hoan_phut": hoan,
            "hoan_toi_da": HOAN_TOI_DA, "het_han": d["het_han"], "gio_nhac": d["gio_nhac"]}


def nhan_ket_qua(m, ds_kq):
    """Ghi ket qua cua may `m` (xac dinh bang chung chi, khong tin truong trong than). Tra danh sach ack "dot|luc"."""
    if not isinstance(ds_kq, list):
        return []
    mid, ack, ghi = m["id"], [], []
    for k in ds_kq[:50]:
        if not isinstance(k, dict):
            continue
        dot_id, luc = str(k.get("dot") or "")[:32], _so(k.get("luc"), 0, 2 ** 40, 0)
        ack.append("%s|%d" % (dot_id, luc))          # ack ca muc sai de agent bo, khong gui mai
        if isinstance(k.get("tt"), str) and k["tt"] in TU_AGENT:
            ghi.append((dot_id, k))
    if ghi:
        def f(ds):
            for dot_id, k in ghi:
                x = ((ds.get(dot_id) or {}).get("may") or {}).get(mid)
                if x is None or (x["tt"] == "da_huy" and k["tt"] in _CHUA_LAM):
                    continue
                kb = k.get("kb") if isinstance(k.get("kb"), list) else []
                x.update(tt=k["tt"], tb=str(k.get("loi") or "")[:200], kb=[s[:40] for s in kb if isinstance(s, str)][:30],
                         hoan=_so(k.get("hoan"), 0, HOAN_TOI_DA, 0), luc=time.time())
        DOT.sua(f)
    return ack


def giu_cap_nhat(may_id, dang_cai):
    """True: dung gui `capnhat` luc nay (agent dang cai ban va). Qua TRAN_DANG_CAI ke tu lan dau thi thoi giu."""
    dau = CAI.doc().get(may_id)
    if not dang_cai:
        if dau is not None:
            CAI.sua(lambda d: d.pop(may_id, None))
        return False
    if dau is None:
        dau = time.time()
        CAI.sua(lambda d: d.__setitem__(may_id, dau))
    return time.time() - dau < TRAN_DANG_CAI


def _han(d):
    """May qua han hien 'het_han' (chi tren ban vua doc, kho giu nguyen)."""
    if d and d["het_han"] < time.time():
        for x in d["may"].values():
            if x["tt"] not in CUOI and x["tt"] != "cho_khoi_dong":     # ban va da cai: han lenh khong con y nghia
                x["tt"] = "het_han"
    return d


def chi_tiet(dot_id):
    return _han(DOT.doc().get(dot_id))


def danh_sach():
    return sorted(((k, _han(d)) for k, d in DOT.doc().items()), key=lambda x: -x[1]["bat_dau"])
