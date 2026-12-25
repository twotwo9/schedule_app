# -*- coding: utf-8 -*-
"""시간·날짜 입력 해석 (tkinter 미사용)"""
import re
import datetime as dt


TIME_VALUES = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]  # 24시간, 30분 단위


def normalize_time(text):
    """시간 입력 보정: 1430 → 14:30, 930 → 09:30, 9 → 09:00, 14:30 → 14:30. 잘못되면 ValueError"""
    t = (text or "").strip()
    if not t:
        return ""
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", t)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
    elif re.fullmatch(r"\d{3,4}", t):
        hh, mm = int(t[:-2]), int(t[-2:])
    elif re.fullmatch(r"\d{1,2}", t):
        hh, mm = int(t), 0
    else:
        raise ValueError
    if hh > 23 or mm > 59:
        raise ValueError
    return f"{hh:02d}:{mm:02d}"


def check_end(event_dt, end, has_time):
    """종료 시간 검증(시작 시간 이후). 비어 있으면 빈 문자열, 정상이면 HH:MM"""
    end = normalize_time(end)
    if not end:
        return ""
    if not has_time:
        raise ValueError
    t_end = dt.datetime.strptime(end, "%H:%M").time()
    if t_end < event_dt.time() and not (event_dt.hour >= 12 and t_end.hour < 12):
        raise ValueError        # 오후 시작 ~ 오전 종료(야간근무)만 다음날 종료로 허용
    return end


def time_text(event_dt_str, alert, end_time):
    """'09:00~11:00' 형태의 시간 문자열 (시간 없으면 빈 문자열)"""
    t = event_dt_str[11:]
    if not alert and t == "00:00":
        return ""
    return f"{t}~{end_time}" if end_time else t


def parse_end_date(start_date, text):
    """종료일 입력(2026-12-29 / 12-29 / 12/29 / 1229) → 'YYYY-MM-DD'. 비어 있거나 시작일과 같으면 ''"""
    text = (text or "").strip()
    if not text:
        return ""
    start = dt.datetime.strptime(start_date, "%Y-%m-%d").date()
    t = text.replace("/", "-").replace(".", "-")
    if t.isdigit() and len(t) == 4:
        t = f"{t[:2]}-{t[2:]}"
    if t.isdigit() and len(t) == 8:
        t = f"{t[:4]}-{t[4:6]}-{t[6:]}"
    if t.count("-") == 1:
        t = f"{start.year}-{t}"
    end = dt.datetime.strptime(t, "%Y-%m-%d").date()
    if end < start:
        raise ValueError
    return "" if end == start else end.strftime("%Y-%m-%d")
