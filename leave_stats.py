# -*- coding: utf-8 -*-
"""재적 인원 x 휴가 항목별 휴가 통계 (달력 DB의 일정 기록을 집계)

실행:  python leave_stats.py            -> 올해 전체
       python leave_stats.py 2026       -> 2026년 전체
       python leave_stats.py 2026 12    -> 2026년 12월만
결과:  화면 요약 + leave_stats_<기간>_일수.csv, leave_stats_<기간>_건수.csv (엑셀에서 열림)

집계 규칙
- 일정 제목에 재적 인원 이름이 들어 있고, 일정의 '사유'가 휴가 항목과 같으면 그 사람의 해당 항목으로 센다.
  (제목에 여러 명이 있으면 각자 센다)
- 일수: 여러 날 휴가는 기간 중 토/일/명절/국경일/대체공휴일을 뺀 평일만 센다 (leave_days.py).
  같은 사람·같은 항목·같은 날짜가 중복 등록돼도 한 번만 센다.
- 건수: 센 날이 하루라도 있는 일정의 개수.
- 일수 가중치(WEIGHT): 반가는 0.5일, 조퇴는 일수 0(건수로만 집계). 필요하면 아래 숫자를 고치세요.
필요 파일: 같은 폴더의 leave_days.py, schedule.db, 그리고 holiday_name() 이 들어 있는 앱 파일.

시간외 근무(compute_work): 일정의 사유가 WORK_ITEMS 항목이고 제목에 재적 인원 이름이 있으면 센다.
- 건수: 일정 개수(여러 날 일정은 1건). 시간: (종료 시각 - 시작 시각) x 조회 기간에 포함된 날 수. 종료가 시작보다 이르면 다음 날로 본다(야간).
- 근무는 휴일에도 하는 것이므로 토/일/공휴일을 빼지 않는다.
- 점심시간(12:00~13:00)과 겹치는 시간은 근무시간에서 뺀다. 단 수방근무/제설근무(NO_LUNCH_DEDUCT)는 점심시간도 근무로 계산한다.
  예) 09:00~18:00 -> 휴일근무 등 8시간, 수방근무/제설근무 9시간.
- 시작/종료 시간이 없는 일정은 건수에는 넣고 시간은 0으로 두며 '시간 미입력'으로 따로 알려 준다.
- 사유가 비어 있고 제목에 근무 항목 이름이 들어 있으면 그 항목으로 본다(MATCH_TITLE_TOO).
"""
import csv
import datetime as dt
import glob
import json
import importlib
import os
import re
import sqlite3
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
DB_PATH = os.path.join(BASE, "schedule.db")

ROSTER = ["이여행", "고윤철", "박동열", "박행철", "손창오", "윤건호", "신기영", "박주형", "전준혁",
          "조영호", "민정환", "이승훈", "이우건", "장현수", "김승표", "김진규", "이경진", "신재아"]
REASONS = ["특별휴가", "수방휴가", "제설휴가", "조퇴", "오전반가", "오후반가", "대체휴무", "연차휴가",
           "생일휴가", "돌봄휴가", "포상휴가", "헌혈휴가", "건강검진", "경조사", "병가"]
WORK_ITEMS = ["휴일근무", "야간근무", "수방근무", "제설근무", "대체근무", "시간외근무"]
MATCH_TITLE_TOO = True
LUNCH = (12 * 60, 13 * 60)                       # 점심시간 12:00~13:00
NO_LUNCH_DEDUCT = ("수방근무", "제설근무")          # 이 항목은 점심시간도 근무시간으로 계산, 그 외 항목은 점심시간 제외

# ---- 조퇴 시간 누적 -> 휴가 차감 ----
WORK_END = "18:00"                  # 퇴근 시각 (조퇴 시간 = 조퇴 시각 ~ 퇴근 시각, 점심시간 제외)
DEFAULT_EARLY_START = "12:00"       # 조퇴 일정에 시간이 없을 때 앱이 쓰는 기본 조퇴 시각
HOURS_PER_DAY = 8                   # 하루 = 8시간 (반가 = 4시간)
EARLY_ITEM = "조퇴"
HALF_ITEMS = ("오전반가", "오후반가")   # 반가 1회 = HALF_DAY_HOURS 시간
HALF_DAY_HOURS = 4
EARLY_ITEMS = (EARLY_ITEM,) + HALF_ITEMS  # 시간으로 누적해서 8시간마다 휴가 1일 차감
DEDUCT_ORDER = ["수방휴가", "제설휴가", "특별휴가", "생일휴가", "돌봄휴가", "포상휴가", "헌혈휴가"]
LAST_ITEM = "연차휴가"              # 위 항목에 잔여가 없을 때만 차감
WEIGHT = {"오전반가": 0.0, "오후반가": 0.0, "조퇴": 0.0}   # 조퇴/반가는 일수가 아니라 시간으로 모아 정산(아래 EARLY_ITEMS). 그 외 항목은 하루 = 1일


def _load_holiday_func():
    """폴더의 .py 중 holiday_name() 이 정의된 파일을 찾아 불러온다"""
    me = os.path.basename(__file__)
    for fn in sorted(glob.glob(os.path.join(BASE, "*.py"))):
        name = os.path.basename(fn)
        if name in (me, "leave_days.py") or name.startswith("patch_"):
            continue
        with open(fn, encoding="utf-8", errors="replace") as f:
            if not re.search(r"^def holiday_name\(", f.read(), re.M):
                continue
        mod = importlib.import_module(name[:-3])
        return mod.holiday_name, name
    raise RuntimeError("holiday_name() 이 들어 있는 앱 파일을 찾지 못했습니다. 앱 폴더에서 실행하세요.")


def compute(period_start, period_end, holiday_fn, db_path=DB_PATH):
    """-> (일수 {이름: {항목: 일수}}, 건수 {이름: {항목: 건수}})"""
    import leave_days as ld
    days = {n: {r: 0.0 for r in REASONS} for n in ROSTER}
    cnt = {n: {r: 0 for r in REASONS} for n in ROSTER}
    seen = set()
    ps, pe = period_start.isoformat(), period_end.isoformat()
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT title, event_dt, reason, end_date FROM events "
        "WHERE substr(event_dt,1,10) <= ? AND "
        "(CASE WHEN end_date <> '' THEN end_date ELSE substr(event_dt,1,10) END) >= ? "
        "ORDER BY event_dt", (pe, ps)).fetchall()
    conn.close()
    for r in rows:
        reason = (r["reason"] or "").strip()
        if reason not in REASONS:
            continue
        counted = [d for d in ld.leave_day_list(r["event_dt"][:10], r["end_date"] or "", holiday_fn)
                   if period_start <= d <= period_end]
        if not counted:
            continue
        for name in ROSTER:
            if name not in (r["title"] or ""):
                continue
            cnt[name][reason] += 1
            for d in counted:
                key = (name, reason, d)
                if key not in seen:
                    seen.add(key)
                    days[name][reason] += WEIGHT.get(reason, 1.0)
    return days, cnt


def _fmt(v):
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


def write_csv(path, table, override=None):
    """override: {(이름 또는 '합계', 항목): 표시 문자열} - 조퇴를 H로 표시할 때 사용"""
    ov = override or {}
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["이름"] + REASONS + ["합계"])
        for n in ROSTER:
            w.writerow([n] + [ov.get((n, r), _fmt(table[n][r])) for r in REASONS] + [_fmt(sum(table[n].values()))])
        w.writerow(["합계"] + [ov.get(("합계", r), _fmt(sum(table[n][r] for n in ROSTER))) for r in REASONS]
                   + [_fmt(sum(sum(table[n].values()) for n in ROSTER))])


def fmt_minutes(m):
    return f"{int(m) // 60}:{int(m) % 60:02d}"


def _span_minutes(start_hm, end_hm, deduct_lunch=True):
    sh, sm = (int(x) for x in start_hm.split(":"))
    eh, em = (int(x) for x in end_hm.split(":"))
    s, e = sh * 60 + sm, eh * 60 + em
    if e <= s:
        e += 24 * 60                                  # 종료가 더 이르면 다음 날 (야간)
    total = e - s
    if deduct_lunch:                                  # 12:00~13:00 (다음 날 낮 포함)과 겹친 시간 제외
        for off in (0, 24 * 60):
            total -= max(0, min(e, LUNCH[1] + off) - max(s, LUNCH[0] + off))
    return total


def compute_work(period_start, period_end, db_path=DB_PATH):
    """-> (건수 {이름:{항목:n}}, 분 {이름:{항목:분}}, 시간 미입력 건수, 상세 [(이름,항목,날짜,시간,근무시간,제목)])"""
    cnt = {n: {w: 0 for w in WORK_ITEMS} for n in ROSTER}
    mins = {n: {w: 0 for w in WORK_ITEMS} for n in ROSTER}
    detail, missing = [], 0
    ps, pe = period_start.isoformat(), period_end.isoformat()
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT title, event_dt, reason, end_time, end_date, alert FROM events "
        "WHERE substr(event_dt,1,10) <= ? AND "
        "(CASE WHEN end_date <> '' THEN end_date ELSE substr(event_dt,1,10) END) >= ? "
        "ORDER BY event_dt", (pe, ps)).fetchall()
    conn.close()
    for r in rows:
        title = r["title"] or ""
        reason = (r["reason"] or "").strip()
        item = reason if reason in WORK_ITEMS else None
        if item is None and not reason and MATCH_TITLE_TOO:
            item = next((w for w in WORK_ITEMS if w in title), None)
        if item is None:
            continue
        s = r["event_dt"][:10]
        e = r["end_date"] or s
        a, b = max(s, ps), min(e, pe)
        ndays = (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days + 1
        if ndays <= 0:
            continue
        start = r["event_dt"][11:16]
        has_start = bool(r["alert"]) or start != "00:00"
        end = (r["end_time"] or "").strip()
        per = (_span_minutes(start, end, item not in NO_LUNCH_DEDUCT)
               if has_start and end else None)
        date_text = s if e == s else f"{s} ~ {e}"
        time_text = f"{start}~{end}" if per is not None else "시간 미입력"
        names = [n for n in ROSTER if n in title]
        for n in names:
            cnt[n][item] += 1
            if per is None:
                missing += 1
            else:
                mins[n][item] += per * ndays
            detail.append((n, item, date_text, time_text,
                           fmt_minutes(per * ndays) if per is not None else "-", title))
    return cnt, mins, missing, detail


def write_work_csv(path, cnt, mins):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        head = ["이름"]
        for it in WORK_ITEMS:
            head += [f"{it} 건수", f"{it} 시간"]
        w.writerow(head + ["합계 건수", "합계 시간"])
        for n in ROSTER:
            row = [n]
            for it in WORK_ITEMS:
                row += [cnt[n][it], fmt_minutes(mins[n][it])]
            w.writerow(row + [sum(cnt[n].values()), fmt_minutes(sum(mins[n].values()))])
        row = ["합계"]
        for it in WORK_ITEMS:
            row += [sum(cnt[n][it] for n in ROSTER), fmt_minutes(sum(mins[n][it] for n in ROSTER))]
        w.writerow(row + [sum(sum(cnt[n].values()) for n in ROSTER),
                          fmt_minutes(sum(sum(mins[n].values()) for n in ROSTER))])


# ================= 조퇴 시간 누적 / 차감 =================
def fmt_hours(m):
    h = f"{m / 60:.2f}".rstrip("0").rstrip(".")
    return f"{h}H"


def _early_minutes(start_hm, end_hm):
    sh, sm = (int(x) for x in start_hm.split(":"))
    eh, em = (int(x) for x in end_hm.split(":"))
    s, e = sh * 60 + sm, eh * 60 + em
    if e <= s:
        return 0
    return max(0, (e - s) - max(0, min(e, LUNCH[1]) - max(s, LUNCH[0])))


def compute_early(period_start, period_end, db_path=DB_PATH):
    """조퇴 시간 + 반가(1회 4시간): -> ({이름: 총 분}, 상세 [(이름, 날짜, 항목, 시간, 분)])"""
    mins = {n: 0 for n in ROSTER}
    detail = []
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    marks = ",".join("?" * len(EARLY_ITEMS))
    rows = conn.execute(
        "SELECT title, event_dt, end_time, alert, TRIM(reason) AS reason FROM events "
        f"WHERE substr(event_dt,1,10) BETWEEN ? AND ? AND TRIM(reason) IN ({marks}) ORDER BY event_dt",
        (period_start.isoformat(), period_end.isoformat(), *EARLY_ITEMS)).fetchall()
    conn.close()
    for r in rows:
        if r["reason"] in HALF_ITEMS:
            m, text = HALF_DAY_HOURS * 60, f"{HALF_DAY_HOURS}시간"
        else:
            start = r["event_dt"][11:16]
            if not (bool(r["alert"]) or start != "00:00"):
                start = DEFAULT_EARLY_START
            end = (r["end_time"] or "").strip() or WORK_END
            m, text = _early_minutes(start, end), f"{start}~{end}"
        for n in ROSTER:
            if n in (r["title"] or ""):
                mins[n] += m
                detail.append((n, r["event_dt"][:10], r["reason"], text, m))
    return mins, detail


def early_by_item(detail):
    """상세 -> {(이름, 항목): 분}"""
    out = {}
    for n, _d, item, _t, m in detail:
        out[(n, item)] = out.get((n, item), 0) + m
    return out


def _data_dir(db_path):
    return os.path.dirname(os.path.abspath(db_path))


def load_quota(db_path=DB_PATH):
    """leave_quota.txt (이름, 항목, 연간 부여 일수) -> {(이름, 항목): 일수}"""
    out = {}
    try:
        with open(os.path.join(_data_dir(db_path), "leave_quota.txt"), encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                p = [x.strip() for x in line.split(",")]
                if len(p) >= 3:
                    try:
                        out[(p[0], p[1])] = float(p[2])
                    except ValueError:
                        pass
    except OSError:
        pass
    return out


def load_staff(db_path=DB_PATH):
    """staff_info.txt (이름, 입사일, 자녀수, 생일월) -> {이름: (입사일, 자녀수, 생일월)}"""
    out = {}
    try:
        with open(os.path.join(_data_dir(db_path), "staff_info.txt"), encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                p = [x.strip() for x in line.split(",")] + ["", "", "", ""]
                out[p[0]] = (p[1], p[2], p[3])
    except OSError:
        pass
    return out


def quota_items(quota):
    """표에 보여 줄 휴가 항목: 기본 항목 + 부여 일수 파일에 있는 그 밖의 항목"""
    base = [LAST_ITEM, "특별휴가", "병가", "돌봄휴가", "수방휴가", "제설휴가", "생일휴가", "포상휴가", "헌혈휴가"]
    return base + sorted({it for (_n, it) in quota} - set(base))


def leave_detail(name, item, year, holiday_fn, db_path=DB_PATH):
    """사용 일수의 근거: [(일자, 센 일수, 제외된 날, 제목)] + 조퇴 차감 기록"""
    import leave_days as ld
    ps, pe = dt.date(year, 1, 1), dt.date(year, 12, 31)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT title, event_dt, end_date FROM events WHERE TRIM(reason) = ? AND substr(event_dt,1,10) <= ? AND "
        "(CASE WHEN end_date <> '' THEN end_date ELSE substr(event_dt,1,10) END) >= ? ORDER BY event_dt",
        (item, pe.isoformat(), ps.isoformat())).fetchall()
    conn.close()
    out = []
    for r in rows:
        if name not in (r["title"] or ""):
            continue
        s, e = r["event_dt"][:10], r["end_date"] or ""
        counted = [d for d in ld.leave_day_list(s, e, holiday_fn) if ps <= d <= pe]
        skipped = [f"{d:%m/%d}({why})" for d, why in ld.excluded_days(s, e, holiday_fn) if ps <= d <= pe]
        out.append((s if not e else f"{s} ~ {e}", len(counted) * WEIGHT.get(item, 1.0),
                    ", ".join(skipped), r["title"]))
    for a in load_adjust(db_path):
        if a.get("name") == name and a.get("item") == item and a.get("year") == year:
            out.append((a["date"], a.get("days", 0), "", "조퇴·반가 8시간 차감 기록"))
    return out


def _adjust_path(db_path):
    return os.path.join(_data_dir(db_path), "leave_adjust.json")


def load_adjust(db_path=DB_PATH):
    try:
        with open(_adjust_path(db_path), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save_adjust(db_path, data):
    with open(_adjust_path(db_path), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def add_adjust(db_path, name, year, item, days=1.0, note="조퇴·반가 8시간"):
    data = load_adjust(db_path)
    nid = max([a.get("id", 0) for a in data] + [0]) + 1
    data.append({"id": nid, "name": name, "year": year, "item": item, "days": days,
                 "date": dt.date.today().isoformat(), "note": note})
    _save_adjust(db_path, data)
    return nid


def remove_adjust(db_path, adj_id):
    _save_adjust(db_path, [a for a in load_adjust(db_path) if a.get("id") != adj_id])


def early_summary(year, db_path=DB_PATH):
    """조회 연도 기준 조퇴+반가 누적/차감 현황:
    {이름: {total, early, half, done, can, rest}} (total, early, half, rest는 분 / done, can은 일)"""
    mins, detail = compute_early(dt.date(year, 1, 1), dt.date(year, 12, 31), db_path)
    by = early_by_item(detail)
    adj = [a for a in load_adjust(db_path) if a.get("year") == year]
    day_min = HOURS_PER_DAY * 60
    out = {}
    for n in ROSTER:
        done = sum(a.get("days", 0) for a in adj if a.get("name") == n)
        total = mins[n]
        out[n] = {"total": total, "early": by.get((n, EARLY_ITEM), 0),
                  "half": sum(by.get((n, h), 0) for h in HALF_ITEMS), "done": done,
                  "can": max(0, int(total // day_min) - done), "rest": total - done * day_min}
    return out


def remaining_days(name, item, year, days_used, quota, adjusts):
    """항목의 남은 일수. 부여 일수가 기록되지 않았으면 None.
    남은 일수 = 부여 - 달력 사용(days_used[name][item]) - 조퇴 차감 기록"""
    q = quota.get((name, item))
    if q is None:
        return None
    ded = sum(a.get("days", 0) for a in adjusts
              if a.get("name") == name and a.get("item") == item and a.get("year") == year)
    return q - days_used.get(name, {}).get(item, 0) - ded


def write_early_csv(path, summary, adjusts, year):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["이름", "조퇴(H)", "반가(H)", "누적 합계(H)", "차감 완료(일)", "차감 가능(일)", "남은 시간(H)", "차감 내역"])
        for n in ROSTER:
            s = summary[n]
            hist = ", ".join(f"{a['item']} {a['days']:g}일({a['date']})" for a in adjusts
                             if a.get("name") == n and a.get("year") == year)
            w.writerow([n, f"{s['early'] / 60:g}", f"{s['half'] / 60:g}", f"{s['total'] / 60:g}",
                        f"{s['done']:g}", f"{s['can']:g}", f"{s['rest'] / 60:g}", hist])


def main():
    args = [a for a in sys.argv[1:] if a.isdigit()]
    year = int(args[0]) if args else dt.date.today().year
    if len(args) > 1:
        month = int(args[1])
        ps = dt.date(year, month, 1)
        pe = (dt.date(year + (month == 12), month % 12 + 1, 1)) - dt.timedelta(1)
        label = f"{year}-{month:02d}"
    else:
        ps, pe, label = dt.date(year, 1, 1), dt.date(year, 12, 31), str(year)
    holiday_fn, src = _load_holiday_func()
    import leave_days as ld
    ld.set_holiday_func(holiday_fn)
    days, cnt = compute(ps, pe, holiday_fn)
    print(f"[{label}] 휴가 통계 (휴일 정보: {src})")
    for n in ROSTER:
        parts = [f"{r} {_fmt(days[n][r])}일({cnt[n][r]}건)" for r in REASONS if cnt[n][r]]
        print(f"{n}: " + (", ".join(parts) if parts else "-"))
    p1 = os.path.join(BASE, f"leave_stats_{label}_일수.csv")
    p2 = os.path.join(BASE, f"leave_stats_{label}_건수.csv")
    write_csv(p1, days)
    write_csv(p2, cnt)
    print("저장:", os.path.basename(p1), ",", os.path.basename(p2))


if __name__ == "__main__":
    main()
