# -*- coding: utf-8 -*-
"""재적 명단(staff_roster.txt)의 구분(지회총회/조합총회)과 시간 처리.

파일 형식 (한 줄에 한 명):
    이름
    이름, 구분
    이름, 구분, 시작~종료        예) 이여행, 조합총회, 12:00~18:00
'일정 추가'의 제목에 구분 이름(예: 지회총회)이 들어 있으면, 그 구분의 모든 인원이
해당 날짜의 정해진 시간 동안 부재로 처리되어 근무자에서 제외된다."""
import os
import re

HEADER = ("# 재적 인원 명단 - 한 줄에 한 명: 이름, 구분(지회총회/조합총회), 부재 시간(예: 12:00~18:00)\n"
          "# 구분과 시간은 생략할 수 있음 (메모장으로 수정)")
DEFAULT_ROWS = [
    ("이여행", "조합총회"), ("고윤철", "조합총회"), ("박동열", "지회총회"), ("박행철", "조합총회"),
    ("손창오", "지회총회"), ("윤건호", "지회총회"), ("신기영", "지회총회"), ("박주형", "지회총회"),
    ("전준혁", "지회총회"), ("조영호", "지회총회"), ("민정환", "지회총회"), ("이승훈", "조합총회"),
    ("이우건", "조합총회"), ("장현수", "조합총회"), ("김승표", "지회총회"), ("김진규", "지회총회"),
    ("이경진", "조합총회"), ("신재아", "지회총회")]
WORK_START, WORK_END = "09:00", "18:00"
_PATH = None


def _read_lines(path):
    for enc in ("utf-8-sig", "cp949"):
        try:
            with open(path, encoding=enc) as f:
                return f.read().splitlines()
        except UnicodeDecodeError:
            continue
    return []


def parse_time(text):
    """'1800', '18:00', '9', '930' -> 'HH:MM' (잘못되면 None)"""
    t = (text or "").strip()
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", t) or re.fullmatch(r"(\d{1,2})(\d{2})", t)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
    elif re.fullmatch(r"\d{1,2}", t):
        hh, mm = int(t), 0
    else:
        return None
    return f"{hh:02d}:{mm:02d}" if hh <= 24 and mm <= 59 else None


def parse_range(text):
    """'12:00~1800' -> ('12:00', '18:00') (잘못되면 None)"""
    parts = re.split(r"\s*[~\-–]\s*", (text or "").strip())
    if len(parts) != 2:
        return None
    s, e = parse_time(parts[0]), parse_time(parts[1])
    return (s, e) if s and e and s < e else None


def load_roster_rows(path=None):
    """[{'name','group','start','end'}] - 시간이 없거나 잘못되면 종일(09:00~18:00)"""
    path = path or _PATH
    rows = []
    if not path or not os.path.exists(path):
        return rows
    for line in _read_lines(path):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in re.split(r"[,，\t]", line, maxsplit=2)]
        name = parts[0]
        if not name:
            continue
        group = parts[1] if len(parts) > 1 else ""
        rng = parse_range(parts[2]) if len(parts) > 2 else None
        s, e = rng if rng else (WORK_START, WORK_END)
        rows.append({"name": name, "group": group, "start": s, "end": e})
    return rows


def load_roster_names(path, default_names):
    """기존 load_roster()와 같은 결과(이름 목록)를 돌려준다. 파일이 없으면 기본 명단으로 새로 만든다"""
    global _PATH
    _PATH = path
    if not os.path.exists(path):
        try:
            with open(path, "w", encoding="utf-8") as f:
                lines = [HEADER]
                known = dict(DEFAULT_ROWS)
                for n in default_names:
                    g = known.get(n, "")
                    lines.append(f"{n}, {g}, 12:00~18:00" if g else n)
                f.write("\n".join(lines) + "\n")
        except OSError:
            return list(default_names)
    names = []
    for r in load_roster_rows(path):
        if r["name"] not in names:
            names.append(r["name"])
    return names or list(default_names)


def _classify(reason, s_t, e_t):
    if s_t <= WORK_START and e_t >= WORK_END:
        return "full", reason
    if s_t <= WORK_START:
        return "am", f"{reason} ~{e_t}"
    if e_t >= WORK_END:
        return "pm", f"{s_t} {reason}"
    if e_t <= "13:00":
        return "am", f"{reason} ~{e_t}"
    return "pm", f"{s_t}~{e_t} {reason}"


def apply_group_absence(events, leave, pm_in, pm_out, pm_t):
    """오늘 일정 제목에 구분 이름이 있으면 그 구분 인원 전체를 부재 처리한다 (duty_state에서 호출)"""
    rows = [r for r in load_roster_rows() if r["group"]]
    for ev in events:
        title = ev["title"] or ""
        for r in rows:
            if r["group"] not in title:
                continue
            name = r["name"]
            kind, label = _classify(r["group"], r["start"], r["end"])
            if kind == "pm":
                if name not in leave:
                    pm_out[name] = label
                    pm_t[name] = r["start"]
            else:
                lst = leave.setdefault(name, [])
                if r["group"] not in lst:
                    lst.append(r["group"])
                if kind == "am":
                    pm_in[name] = label
