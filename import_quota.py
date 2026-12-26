# -*- coding: utf-8 -*-
"""엑셀 자료를 읽어 leave_quota.txt (이름, 항목, 연간 부여 일수)와 staff_info.txt (이름, 입사일, 자녀수, 생일월)를 만든다.

사용:  python import_quota.py                   (폴더의 엑셀/CSV 중 '부여일수' 또는 '휴가총괄' 시트가 있는 첫 파일)
       python import_quota.py leave_master.xlsx  (파일 지정)
       python import_quota.py 부여일수.csv        (시트를 CSV로 저장한 파일)

지원하는 두 가지 형식
1) 관리용 파일 leave_master.xlsx 의 '부여일수' 시트 (권장):
   이름 | 입사일 | 자녀수 | 생일월 | 연차휴가 | 특별휴가 | ... 한 사람이 한 줄.
   -> leave_quota.txt 와 staff_info.txt 를 모두 만든다. 빈칸 = 부여 일수 미기록, 0 = 0일.
2) 기존 '휴가총괄' 시트: 항목 이름 아래의 '총일수' 열과 입사일/자녀수/해당월(생일월)을 읽는다 ('년차휴가'는 '연차휴가'로).
   -> leave_quota.txt 와 staff_info.txt 를 만든다.
기존 파일은 .bak 으로 백업한다. .xls는 xlrd, .xlsx는 openpyxl 이 필요하다 (없으면 CSV로 저장해서 사용).
"""
import csv
import datetime as dt
import glob
import os
import re
import shutil
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
SHEETS = ("부여일수", "휴가총괄")
ALIAS = {"년차휴가": "연차휴가", "연차": "연차휴가", "년차": "연차휴가"}
META = ("입사일", "자녀수", "생일월")
QUOTA_HEADER = ("# 이름, 항목, 연간 부여 일수  (한 줄에 하나, 예: 홍길동, 연차휴가, 15)\n"
                "# 엑셀(import_quota.py)에서 가져옴. 이 파일을 직접 고치기보다 엑셀을 고치고 다시 가져오세요. "
                "목록에 없는 사람/항목은 부여 일수가 빈칸으로 표시됩니다.\n")
STAFF_HEADER = ("# 이름, 입사일(YYYY-MM-DD), 자녀수, 생일월  (한 줄에 한 명, 모르는 칸은 비워 두세요)\n"
                "# 예: 홍길동, 2018-01-02, 2, 5   → 휴가총괄 시트의 입사일·자녀수·생일휴가 해당월에 쓰입니다.\n")


def norm(v):
    return str(v).replace(" ", "").replace("\u3000", "").strip() if v is not None else ""


def _xls_cell(wb, sh, r, c):
    import xlrd
    cell = sh.cell(r, c)
    if cell.ctype == xlrd.XL_CELL_DATE:
        try:
            return xlrd.xldate_as_datetime(cell.value, wb.datemode)
        except (ValueError, OverflowError):
            pass
    return cell.value


def read_rows(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xls":
        import xlrd
        wb = xlrd.open_workbook(path)
        for s in SHEETS:
            if s in wb.sheet_names():
                sh = wb.sheet_by_name(s)
                return [[_xls_cell(wb, sh, r, c) for c in range(sh.ncols)] for r in range(sh.nrows)]
    elif ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True)
        for s in SHEETS:
            if s in wb.sheetnames:
                return [list(r) for r in wb[s].iter_rows(values_only=True)]
    elif ext == ".csv":
        for enc in ("utf-8-sig", "cp949"):
            try:
                with open(path, newline="", encoding=enc) as f:
                    return [r for r in csv.reader(f)]
            except UnicodeDecodeError:
                continue
    return None


def _num(v):
    try:
        x = float(str(v).strip())
    except ValueError:
        return None
    return x if x == x else None


def _int_text(v):
    x = _num(v)
    return "" if x is None else str(int(x))


def _date_text(v):
    if isinstance(v, (dt.datetime, dt.date)):
        return v.strftime("%Y-%m-%d")
    s = str(v).strip().replace("/", "-").replace(".", "-")
    return s[:10] if s[:4].isdigit() else ""


def is_master(rows):
    return any(norm(r[0]) == "이름" for r in rows if r)


def parse_master(rows):
    """-> [(이름, 입사일, 자녀수, 생일월, [(항목, 일수)])]"""
    hdr = next(i for i, r in enumerate(rows) if r and norm(r[0]) == "이름")
    heads = [norm(c) for c in rows[hdr]]
    items = [(c, ALIAS.get(h, h)) for c, h in enumerate(heads) if h and h != "이름" and h not in META]
    pos = {m: heads.index(m) for m in META if m in heads}
    out = []
    for r in rows[hdr + 1:]:
        name = str(r[0]).strip() if r and r[0] is not None else ""
        if not name:
            continue
        get = lambda m: r[pos[m]] if m in pos and pos[m] < len(r) else ""
        its = [(it, _num(r[c])) for c, it in items if c < len(r) and _num(r[c]) is not None]
        out.append((name, _date_text(get("입사일")), _int_text(get("자녀수")), _int_text(get("생일월")), its))
    return out


CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫"


def _month_text(v):
    s = str(v).strip()
    if s and s[0] in CIRCLED:
        return str(CIRCLED.index(s[0]) + 1)
    m = re.search(r"\d+", s)
    return str(int(m.group())) if m else ""


def parse_total_sheet(rows):
    """기존 '휴가총괄' 시트 -> [(이름, 입사일, 자녀수, 생일월, [(항목, 총일수)])]"""
    hdr = next((i for i, r in enumerate(rows) if any(norm(c) == "성명" for c in r)), None)
    if hdr is None or hdr == 0:
        raise ValueError("'성명' 머리글 줄을 찾지 못했습니다.")
    heads, groups = rows[hdr], rows[hdr - 1]
    hn = [norm(h) for h in heads]
    name_col = hn.index("성명")
    group, cur = [], ""
    for c in range(len(heads)):
        g = norm(groups[c]) if c < len(groups) else ""
        if g:
            cur = ALIAS.get(g, g)
        group.append(cur)
    cols = [(c, group[c]) for c in range(len(heads)) if hn[c] == "총일수" and group[c]]
    col_of = lambda name: hn.index(name) if name in hn else None
    c_hire, c_kid, c_mon = col_of("입사일"), col_of("자녀수"), col_of("해당월")
    out = []
    for r in rows[hdr + 1:]:
        name = str(r[name_col]).strip() if name_col < len(r) else ""
        if not name:
            break
        at = lambda c: r[c] if c is not None and c < len(r) else ""
        kids = re.search(r"\d+", str(at(c_kid)))
        out.append((name, _date_text(at(c_hire)), kids.group() if kids else "", _month_text(at(c_mon)) if at(c_mon) != "" else "",
                    [(item, _num(r[c])) for c, item in cols if c < len(r) and _num(r[c]) is not None]))
    return out


def parse_any(rows):
    """'부여일수'(관리용) 또는 '휴가총괄' 시트 -> [(이름, 입사일, 자녀수, 생일월, [(항목, 일수)])]"""
    return parse_master(rows) if is_master(rows) else parse_total_sheet(rows)


def fmt(v):
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


def load_old_quota(path):
    old = {}
    try:
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                p = [x.strip() for x in line.strip().split(",")]
                if line.strip() and not line.startswith("#") and len(p) >= 3:
                    old[(p[0], p[1])] = float(p[2])
    except (OSError, ValueError):
        pass
    return old


def _backup_write(path, text):
    if os.path.exists(path):
        shutil.copy(path, path + ".bak")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def write_outputs(data, base):
    """leave_quota.txt, staff_info.txt 저장. 반환: 화면에 보여 줄 요약 줄 목록"""
    quota_path = os.path.join(base, "leave_quota.txt")
    old = load_old_quota(quota_path)
    lines = []
    if any(d for _n, d, _k, _m, _i in data):
        _backup_write(os.path.join(base, "staff_info.txt"), STAFF_HEADER + "".join(
            f"{n}, {d}, {k}, {m}\n" for n, d, k, m, _ in data))
        lines.append(f"staff_info.txt 저장 ({len(data)}명: 입사일/자녀수/생일월)")
    new = {(n, it): v for n, _d, _k, _m, its in data for it, v in its}
    _backup_write(quota_path, QUOTA_HEADER + "".join(
        f"{n}, {it}, {fmt(v)}\n" for n, _d, _k, _m, its in data for it, v in its))
    lines.append(f"leave_quota.txt 저장 ({len(data)}명, {len(new)}건)")
    for k in sorted(new):
        if k in old and old[k] != new[k]:
            lines.append(f"변경: {k[0]} {k[1]}  {fmt(old[k])} -> {fmt(new[k])}")
    added = [k for k in new if k not in old]
    lines.append(f"새로 추가된 항목: {len(added)}건" + (f" (예: {added[0][0]} {added[0][1]})" if added else ""))
    gone = [k for k in old if k not in new]
    if gone:
        lines.append(f"엑셀에 없어 빠진 기존 항목: {len(gone)}건 (.bak 백업에 남아 있음)")
    return lines


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else None
    rows = None
    if path:
        rows = read_rows(path)
    else:
        for fn in sorted(glob.glob(os.path.join(BASE, "*.xls*")) + glob.glob(os.path.join(BASE, "*.csv"))):
            try:
                rows = read_rows(fn)
            except ImportError:
                continue
            if rows:
                path = fn
                break
    if not rows:
        print("'부여일수' 또는 '휴가총괄' 시트를 읽지 못했습니다. 파일 경로를 지정하거나, 시트를 CSV로 저장해서 지정하세요.")
        return
    print(f"읽은 파일: {os.path.basename(path)}")
    for line in write_outputs(parse_any(rows), BASE):
        print(" ", line)


if __name__ == "__main__":
    main()
