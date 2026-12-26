# -*- coding: utf-8 -*-
"""휴가 일수 계산 (통계용). 달력/상세 현황 표시와는 무관하게 '세는' 용도로만 쓴다.

규칙
- 휴가 기간(시작일~종료일) 중 토요일, 일요일, 명절, 국경일, 대체공휴일(앱의 휴일 정보 holiday_name 기준)은 세지 않는다.
- 종료일이 없는 하루 일정도 같은 규칙을 적용한다 (휴일이면 0일). 1일로 세고 싶으면 count_single_on_holiday=True.
- 반차 등 0.5일 처리는 하지 않는다 (날짜 단위 계산).

사용법
    from leave_days import leave_days, leave_day_list, excluded_days, leave_days_in_period, row_days

    leave_days("2026-12-24", "2026-12-28")            # -> 2  (12/24 목, 12/28 월)
    leave_day_list("2026-12-24", "2026-12-28")        # -> [date(2026,12,24), date(2026,12,28)]
    excluded_days("2026-12-24", "2026-12-28")         # -> [(date(2026,12,25), '성탄절'), (.., '토요일'), (.., '일요일')]
    leave_days_in_period("2026-12-24", "2027-01-05", "2026-12-01", "2026-12-31")   # 월/연 통계용: 기간과 겹치는 부분만
    row_days(row)                                      # DB 행(event_dt, end_date)을 바로 계산

휴일 정보는 앱의 holiday_name(date) 함수를 자동으로 찾아 쓴다. 못 찾으면 오류를 내므로(휴일 누락 방지)
set_holiday_func(함수) 로 직접 지정하거나, 앱에서 holiday_name이 있는 모듈을 먼저 import 하세요.
"""
import datetime as dt
import sys

_WEEKDAY_KO = "월화수목금토일"
_holiday_func = None


def set_holiday_func(fn):
    """fn(date) -> 휴일 이름(str) 또는 None"""
    global _holiday_func
    _holiday_func = fn


def _find_holiday_func():
    if _holiday_func is not None:
        return _holiday_func
    for m in list(sys.modules.values()):
        fn = getattr(m, "holiday_name", None)
        if callable(fn) and getattr(m, "korean_holidays", None):
            return fn
    raise RuntimeError("holiday_name()을 찾지 못했습니다. 앱의 휴일 모듈을 먼저 import 하거나 "
                       "leave_days.set_holiday_func(함수)로 지정하세요.")


def _to_date(v):
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    return dt.date.fromisoformat(str(v).strip()[:10])


def _days(start, end):
    s = _to_date(start)
    e = _to_date(end) if end not in (None, "") else s
    if e < s:
        s, e = e, s
    return [s + dt.timedelta(n) for n in range((e - s).days + 1)]


def day_off_reason(d, holiday_fn=None):
    """휴일이면 이유(예: '토요일', '성탄절'), 아니면 None. 공휴일이 주말과 겹치면 공휴일 이름."""
    fn = holiday_fn or _find_holiday_func()
    name = fn(d)
    if name:
        return name
    if d.weekday() >= 5:
        return _WEEKDAY_KO[d.weekday()] + "요일"
    return None


def leave_day_list(start, end="", holiday_fn=None, count_single_on_holiday=False):
    days = _days(start, end)
    if len(days) == 1 and count_single_on_holiday:
        return days
    return [d for d in days if day_off_reason(d, holiday_fn) is None]


def leave_days(start, end="", holiday_fn=None, count_single_on_holiday=False):
    return len(leave_day_list(start, end, holiday_fn, count_single_on_holiday))


def excluded_days(start, end="", holiday_fn=None):
    out = []
    for d in _days(start, end):
        why = day_off_reason(d, holiday_fn)
        if why:
            out.append((d, why))
    return out


def leave_days_in_period(start, end, period_start, period_end, holiday_fn=None,
                         count_single_on_holiday=False):
    """월/분기/연 통계: 휴가 기간 중 [period_start, period_end]와 겹치는 날 가운데 평일만 센다."""
    ps, pe = _to_date(period_start), _to_date(period_end)
    return len([d for d in leave_day_list(start, end, holiday_fn, count_single_on_holiday)
                if ps <= d <= pe])


def row_days(row, holiday_fn=None, count_single_on_holiday=False):
    """events 테이블 행(event_dt, end_date)의 휴가 일수"""
    return leave_days(row["event_dt"][:10], row["end_date"] or "", holiday_fn, count_single_on_holiday)
