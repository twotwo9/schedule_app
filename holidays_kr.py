# -*- coding: utf-8 -*-
"""공휴일 계산 (인터넷 없이 계산, tkinter 미사용)"""
import os
import datetime as dt

from settings_io import HOLIDAYS_EXTRA_PATH


try:
    from korean_lunar_calendar import KoreanLunarCalendar
    _LUNAR = KoreanLunarCalendar()
except ImportError:
    _LUNAR = None


def lunar_text(date_str):
    """'YYYY-MM-DD'(양력) -> '음력 YYYY-MM-DD' (윤달은 '윤' 표시)"""
    if _LUNAR is None:
        return "음력 (korean_lunar_calendar 미설치)"
    try:
        y, m, d = (int(v) for v in date_str.split("-"))
        if not _LUNAR.setSolarDate(y, m, d):
            return "음력 (지원 범위 밖)"
        leap = "윤" if _LUNAR.isIntercalation else ""
        return (f"음력 {_LUNAR.lunarYear}-{leap}"
                f"{_LUNAR.lunarMonth:02d}-{_LUNAR.lunarDay:02d}")
    except Exception:
        return "음력 (변환 실패)"


# ---------- 공휴일 (인터넷 없이 계산) ----------
_LUNAR_TABLE = {   # 양력 날짜: 설날 / 부처님오신날 / 추석 (음력 변환 모듈이 없을 때의 대비용)
    2024: ((2, 10), (5, 15), (9, 17)), 2025: ((1, 29), (5, 5), (10, 6)),
    2026: ((2, 17), (5, 24), (9, 25)), 2027: ((2, 7), (5, 13), (9, 15)),
    2028: ((1, 26), (5, 2), (10, 3)), 2029: ((2, 13), (5, 20), (9, 22)),
    2030: ((2, 3), (5, 9), (9, 12))}


_BUILTIN_EXTRA = {dt.date(2026, 6, 3): "지방선거일", dt.date(2028, 4, 12): "국회의원선거일"}


_HOL_CACHE = {}


def _lunar_to_solar(year, month, day):
    if _LUNAR is not None:
        try:
            if _LUNAR.setLunarDate(year, month, day, False):
                y, m, d = (int(v) for v in _LUNAR.SolarIsoFormat().split("-"))
                return dt.date(y, m, d)
        except Exception:
            pass
    return None


def _extra_holidays():
    """holidays_extra.txt: '2026-06-03, 지방선거일' 형식으로 임시공휴일·선거일 등을 추가"""
    out = {}
    try:
        with open(HOLIDAYS_EXTRA_PATH, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                d, _, name = line.partition(",")
                try:
                    out[dt.datetime.strptime(d.strip(), "%Y-%m-%d").date()] = name.strip() or "공휴일"
                except ValueError:
                    pass
    except OSError:
        pass
    return out


def korean_holidays(year):
    """{날짜: 이름} 해당 연도의 법정 공휴일(대체공휴일 포함)"""
    try:
        stamp = os.path.getmtime(HOLIDAYS_EXTRA_PATH)
    except OSError:
        stamp = 0
    if _HOL_CACHE.get("stamp") != stamp:       # 추가 공휴일 파일이 바뀌면 다시 계산
        _HOL_CACHE.clear()
        _HOL_CACHE["stamp"] = stamp
    if year in _HOL_CACHE:
        return _HOL_CACHE[year]
    D = dt.date
    one = dt.timedelta(days=1)
    hol, blocks = {}, []            # blocks: 설날·추석처럼 연휴 묶음(일요일/타 공휴일 겹침 시 대체)
    fixed = {(1, 1): "신정", (3, 1): "삼일절", (5, 5): "어린이날", (6, 6): "현충일",
             (8, 15): "광복절", (10, 3): "개천절", (10, 9): "한글날", (12, 25): "성탄절"}
    if year >= 2026:
        fixed[(5, 1)] = "노동절"
        fixed[(7, 17)] = "제헌절"
    for (m, d), n in fixed.items():
        hol[D(year, m, d)] = n
    fixed_set = set(hol)
    tab = _LUNAR_TABLE.get(year)
    seol = _lunar_to_solar(year, 1, 1) or (D(year, *tab[0][:2]) if tab else None)
    buddha = _lunar_to_solar(year, 4, 8) or (D(year, *tab[1]) if tab else None)
    chu = _lunar_to_solar(year, 8, 15) or (D(year, *tab[2]) if tab else None)
    if buddha:
        hol[buddha] = "부처님오신날"
    for base, name in ((seol, "설날"), (chu, "추석")):
        if base:
            days = [base - one, base, base + one]
            for i, x in enumerate(days):
                hol[x] = name if i == 1 else name + " 연휴"
            blocks.append(days)
    extra = dict(_BUILTIN_EXTRA)
    extra.update(_extra_holidays())
    hol.update({k: v for k, v in extra.items() if k.year == year})
    base_set = set(hol)
    subs = {}

    def free(x):
        return x.weekday() < 5 and x not in base_set and x not in subs

    def add_sub(last, name):
        x = last + one
        while not free(x):
            x += one
        subs[x] = "대체공휴일(" + name + ")"

    weekend_rule = {"삼일절", "광복절", "개천절", "한글날", "성탄절", "부처님오신날",
                    "어린이날", "노동절", "제헌절"}
    for x in sorted(k for k, v in hol.items() if v in weekend_rule):
        if x.weekday() >= 5:
            add_sub(x, hol[x])
    if buddha and buddha in fixed_set and buddha.weekday() < 5:     # 부처님오신날=어린이날 등 겹침
        add_sub(buddha, "부처님오신날")
    for days in blocks:                 # 설날·추석: 일요일 또는 다른 공휴일과 겹치면 대체
        if any(x.weekday() == 6 or x in fixed_set for x in days):
            add_sub(days[-1], hol[days[1]])
    hol.update(subs)
    _HOL_CACHE[year] = hol
    return hol


def holiday_name(d):
    return korean_holidays(d.year).get(d)
