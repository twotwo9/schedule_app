# -*- coding: utf-8 -*-
"""근무자 현황 계산 (로직 전용). tkinter/schedule_app을 import하지 않는다.
일정·명단·사유 규칙·수동 상태는 모두 인자로 받고, 결과는 반환값으로 돌려준다."""
from dataclasses import dataclass, field

WORK_START, WORK_END = "09:00", "18:00"   # 근무 시간 (부재 시간 판정 기준)

# 인원별 상태 중 기준 시각이 따로 있는 항목 (이름에 '오전'이 있으면 그 시각부터 근무,
# '오후'가 있으면 그 시각까지 근무). 괄호·공백 모양은 달라도 같은 항목으로 본다.
STATUS_TIMES = {"반전임(오전)": "14:00", "반전임(오후)": "14:00"}


def _status_key(text):
    return (text or "").replace("（", "(").replace("）", ")").replace(" ", "")


def status_time(status, status_times=None):
    """수동 상태의 기준 시각('HH:MM') 또는 None"""
    table = STATUS_TIMES if status_times is None else status_times
    for k, v in table.items():
        if _status_key(k) == _status_key(status):
            return v
    return None


@dataclass
class DutyState:
    today: str
    roster: list
    work: list                                  # 오전 근무자
    leave: dict                                 # {이름: '사유/사유'}
    other: dict                                 # {이름: 수동 상태}
    pm_in: dict = field(default_factory=dict)   # 오전 부재, 오후 출근 {이름: 표시}
    pm_out: dict = field(default_factory=dict)  # 오전 근무, 오후 부재 {이름: 표시}
    pm_work: list = field(default_factory=list)  # 오후 근무자
    pm_man: set = field(default_factory=set)    # 수동으로 지정한 오후 부재
    pm_t: dict = field(default_factory=dict)    # {이름: 오후 부재 시작 시각}
    multi: dict = field(default_factory=dict)   # {이름: '12/22~12/24'} 기간 휴가자
    pm_in_t: dict = field(default_factory=dict)  # {이름: 근무 시작 시각} 오전 부재자가 출근하는 시각
    ev_in: dict = field(default_factory=dict)   # 일정(사유)에서 나온 오전 부재 {이름: 표시} - 부재 줄에 표시
    ev_out: dict = field(default_factory=dict)  # 일정(사유)에서 나온 오후 부재 {이름: 표시} - 부재 줄에 표시


@dataclass
class DutyView:
    cur: str                # '오전' / '오후'
    names: list             # 근무자 표시 문자열 (시간이 붙은 인원은 맨 뒤, 시간순)
    n_work: int
    n_leave: int
    n_other: int
    pm_in_items: list
    pm_out_items: list
    manual_items: list      # 문자열 또는 (문자열, 'multi')


def day_part(r):
    """시간이 있는 사유 일정의 구분: 'am'(낮 12시 전 시작·13시 이전 종료), 'pm'(12시 이후 시작), 그 외 종일"""
    start = r["event_dt"][11:16]
    if not r["alert"] and start == "00:00":
        return None
    end = r["end_time"] or ""
    if start >= "12:00":
        return "pm"
    if end and end <= "13:00":
        return "am"
    return None


def compute_duty_state(today, roster, overrides, events, rules, status_times=None):
    """today: 'YYYY-MM-DD', roster: 재적 명단, overrides: {이름: 수동 상태},
    events: 오늘을 포함하는 일정들(events_covering 결과), rules: {사유: 'x' | (시작, 종료) | None}"""
    ov = overrides
    leave = {}
    pm_in, pm_out, pm_man = {}, {}, set()
    pm_t = {}
    multi = {}
    pm_in_t = {}
    for r in events:
        reason = (r["reason"] or "").strip()
        if not reason:
            continue
        rule = rules.get(reason)
        if rule == "x":                 # 휴가 아님(휴일근무, 야간근무 등)
            continue
        if rule is None:                # 시간 미지정(조퇴 등): 등록한 일정의 시간 사용
            has_t = r["alert"] or r["event_dt"][11:16] != "00:00"
            if has_t:
                rule = (r["event_dt"][11:16], r["end_time"] or WORK_END)
            else:
                rule = (WORK_START, WORK_END) if reason != "조퇴" else ("12:00", WORK_END)
        s_t, e_t = rule
        if e_t <= s_t:
            e_t = "24:00"      # 야간 종료(다음날 종료)는 당일 끝까지로 계산
        if s_t <= WORK_START and e_t >= WORK_END:
            kind, label = "full", reason
        elif s_t <= WORK_START:
            kind, label = "am", f"{reason} ~{e_t}"
        elif e_t >= WORK_END:
            kind, label = "pm", f"{s_t} {reason}"
        elif e_t <= "13:00":
            kind, label = "am", f"{reason} ~{e_t}"
        else:
            kind, label = "pm", f"{s_t}~{e_t} {reason}"
        for name in roster:
            if name in (r["title"] or ""):
                if r["end_date"]:       # 여러 날 휴가: 설정 인원 줄에 표시
                    per = (r["event_dt"][5:10] + "~" + r["end_date"][5:10]).replace("-", "/")
                    multi.setdefault(name, [])
                    if per not in multi[name]:
                        multi[name].append(per)
                if kind == "pm":        # 오전 근무, 오후 부재/조퇴
                    pm_out[name] = label
                    pm_t[name] = s_t
                else:
                    leave.setdefault(name, []).append(reason)
                    if kind == "am":    # 오전 부재, 오후 출근
                        pm_in[name] = label
    leave = {n: "/".join(v) for n, v in leave.items()}
    ev_in, ev_out = dict(pm_in), dict(pm_out)   # 인원별 수동 상태를 적용하기 전(일정 기준)
    other = {}
    for name, st in ov.items():
        if name not in roster:
            continue
        if st == "출근":
            leave.pop(name, None)
            pm_in.pop(name, None)
            pm_out.pop(name, None)
            ev_in.pop(name, None)
            ev_out.pop(name, None)
        elif st and st != "(자동)":
            t_st = status_time(st, status_times)
            if t_st and "오후" in st:   # 예: 반전임(오후) - t_st까지 근무, 이후 부재
                pm_out[name] = f"{t_st} {st}"
                pm_t[name] = t_st
                continue
            if t_st and "오전" in st:   # 예: 반전임(오전) - t_st 전까지 부재, 이후 근무
                leave.pop(name, None)
                other[name] = st
                pm_in[name] = st
                pm_in_t[name] = t_st
                continue
            if "오후" in st:            # 오후반차 등: 오전 근무, 오후 조퇴
                pm_out[name] = st
                pm_man.add(name)
                continue
            leave.pop(name, None)
            other[name] = st
            if "오전" in st:            # 오전반차 등: 오후 출근
                pm_in[name] = st
    work = [n for n in roster if n not in leave and n not in other]
    pm_work = [n for n in roster if n in pm_in or (
        n not in leave and n not in other and n not in pm_out)]
    return DutyState(
        today=today, roster=roster, work=work, leave=leave, other=other,
        pm_in=pm_in, pm_out=pm_out, pm_work=pm_work, pm_man=pm_man,
        pm_t={n: t for n, t in pm_t.items() if n in pm_out and n not in leave},
        multi={n: "/".join(v) for n, v in multi.items()}, pm_in_t=pm_in_t,
        ev_in=ev_in, ev_out=ev_out)


def build_view(state, overrides, now_hm, switch_hm):
    """화면에 표시할 4개 줄의 내용. now_hm/switch_hm은 'HH:MM'"""
    roster, leave, other = state.roster, state.leave, state.other
    pm_in, pm_out, pm_man, pm_t = state.pm_in, state.pm_out, state.pm_man, state.pm_t
    # 오후 부재(조퇴) 예정자 중 아직 퇴근 시간 전인 사람은 근무자로 포함하고 시간 표시
    extra = {n for n, t in pm_t.items()
             if n not in pm_man and n not in other and now_hm < t}
    # 출근 시각이 따로 있는 오전 부재자(예: 반전임(오전))는 그 시각 전까지 부재로 본다
    late = {n for n, t in state.pm_in_t.items() if now_hm < t}
    aft = [n for n in roster if (n in state.pm_work and n not in late) or n in extra]
    # 변경 시간 전에 퇴근하는 사람(조퇴 시각 < 변경 시간)은 '오전 부재' 줄에 표시
    ev_in, ev_out = state.ev_in, state.ev_out
    am_t = {n: t for n, t in pm_t.items()
            if n in pm_out and n not in pm_man and n not in other and t < switch_hm}
    am_rows = {n for n in am_t if n in ev_out and pm_out[n] == ev_out[n]}   # 일정에서 나온 조퇴만
    gone = {n for n, t in am_t.items() if now_hm >= t}

    def tag(n):
        return f"{n}({pm_out[n]})" if n in extra else n

    def order(lst):         # 시간이 달린 인원(조퇴 등)은 맨 뒤, 시간 순
        plain = [n for n in lst if n not in extra]
        timed = sorted((n for n in lst if n in extra), key=lambda n: pm_t[n])
        return plain + timed

    if now_hm >= switch_hm:
        cur, names = "오후", aft
        absent = [n for n in roster if n not in aft]
        n_leave = len([n for n in absent if n in leave or (n in pm_out and n not in pm_man)])
        n_other = len([n for n in absent if n in other or n in pm_man])
    else:
        # 조퇴 시각이 변경 시간 전인 사람(예: 10:00 조퇴)은 그 시각이 지나면 오전 근무자에서 뺀다
        names = [n for n in state.work if n not in gone]
        cur = "오전"
        n_leave = len(leave) + len([n for n in state.work if n in gone])
        n_other = len(other)
    manual = [f"{n}({overrides[n]})" for n in roster
              if overrides.get(n) and overrides[n] != "(자동)"]
    manual += [(f"{n}({state.multi[n]})", "multi") for n in roster if n in state.multi
               and not (overrides.get(n) and overrides[n] != "(자동)")]   # 여러 날 휴가자는 항상 맨 뒤
    return DutyView(
        cur=cur, names=[tag(n) for n in order(names)], n_work=len(names),
        n_leave=n_leave, n_other=n_other,
        # 오전/오후 부재 줄은 일정(사유)만 반영하고, 인원별 수동 상태는 반영하지 않는다
        pm_in_items=[f"{n}({ev_in[n] if n in ev_in else ev_out[n]})"
                     for n in roster if n in ev_in or n in am_rows],
        pm_out_items=[f"{n}({ev_out[n]})" for n in sorted(
            (x for x in roster if x in ev_out and x not in am_rows),
            key=lambda x: pm_t.get(x, "99:99"))],
        manual_items=manual)
