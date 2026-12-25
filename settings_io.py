# -*- coding: utf-8 -*-
"""경로, settings.json, 목록 텍스트 파일(사유·제목·재적 명단·상태) 처리 (로직 전용, tkinter 미사용)."""
import json
import os
import re
import sys

BASE_DIR = (os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
            else os.path.dirname(os.path.abspath(__file__)))
SETTINGS_PATH = os.path.join(BASE_DIR, "settings.json")
REASONS_PATH = os.path.join(BASE_DIR, "absence_reasons.txt")
DEFAULT_REASONS = ["특별휴가", "수방휴가", "제설휴가", "연차휴가",
                   "생일휴가", "돌봄휴가", "건강검진", "경조사"]


def _decode_lines(raw):
    """바이트를 줄 목록으로 변환. UTF-16(메모장 '유니코드'), UTF-8, cp949가 섞여 있어도 읽는다"""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16").splitlines()
    try:
        return raw.decode("utf-8-sig").splitlines()
    except UnicodeDecodeError:
        out = []
        for ln in raw.splitlines():       # 줄마다 UTF-8을 먼저, 안 되면 cp949
            try:
                out.append(ln.decode("utf-8"))
            except UnicodeDecodeError:
                out.append(ln.decode("cp949", errors="replace"))
        return out


def load_list(path, defaults, header):
    """한 줄에 하나씩 적은 목록 파일 읽기(#은 주석). 없으면 기본값으로 생성"""
    if not os.path.exists(path):
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(header + "\n" + "\n".join(defaults) + "\n")
        except OSError:
            return list(defaults)
    try:
        with open(path, "rb") as f:
            raw = f.read()
        items = [ln.strip().lstrip("\ufeff") for ln in _decode_lines(raw)]
        items = [ln for ln in items if ln and not ln.startswith("#")]
        return items or list(defaults)
    except (OSError, UnicodeError):
        return list(defaults)


_TIME_RANGE = re.compile(r"(\d{1,2})\s*:\s*(\d{2})\s*[~\-]\s*(\d{1,2})\s*:\s*(\d{2})")


def load_reason_rules():
    """absence_reasons.txt 한 줄: '사유' 또는 '사유, 9:00 ~ 18:00' 또는 '사유, x'
    반환: [(사유, 규칙)] / 규칙 = ('x')=휴가 아님, (시작, 종료)=부재 시간, None=등록한 일정 시간 사용"""
    out = []
    for line in load_list(REASONS_PATH, DEFAULT_REASONS,
                           "# 부재중 사유 목록 - 한 줄에 하나씩 입력 (저장 후 풀다운을 다시 열면 반영)\n"
                           "# 형식: 사유, 9:00 ~ 18:00  (부재 시간) / 사유, x  (휴가 아님) / 사유  (등록한 시간 사용)"):
        name, _, rest = line.partition(",")
        name, rest = name.strip(), rest.strip()
        if not name:
            continue
        if rest.lower() == "x":
            rule = "x"
        else:
            m = _TIME_RANGE.search(rest)
            rule = (f"{int(m[1]):02d}:{m[2]}", f"{int(m[3]):02d}:{m[4]}") if m else None
        out.append((name, rule))
    return out


def load_reasons():
    return [""] + [n for n, _ in load_reason_rules()]


_load_list = load_list      # 이전 이름 호환


STATUS_PATH = os.path.join(BASE_DIR, "duty_statuses.txt")
HOLIDAYS_EXTRA_PATH = os.path.join(BASE_DIR, "holidays_extra.txt")
DEFAULT_STATUS = ["병가", "장례", "결혼", "육아휴가", "출장", "교육", "휴가", "출근"]
ROSTER_PATH = os.path.join(BASE_DIR, "staff_roster.txt")
DEFAULT_ROSTER = ["이여행", "고윤철", "박동열", "박행철", "손창오", "윤건호", "신기영",
                  "박주형", "전준혁", "조영호", "민정환", "이승훈", "이우건", "장현수",
                  "김승표", "김진규", "이경진", "신재아"]


def load_roster():
    from roster_groups import load_roster_names     # 이름, 구분, 시간 형식 지원
    return load_roster_names(ROSTER_PATH, DEFAULT_ROSTER)


TITLES_PATH = os.path.join(BASE_DIR, "title_presets.txt")
DEFAULT_TITLES = ["조합총회", "지회총회"]


def load_titles():
    from group_pick import title_names      # '제목, 근무' 형식 지원
    return [""] + title_names(_load_list(
        TITLES_PATH, DEFAULT_TITLES,
        "# 제목 풀다운 목록 - 한 줄에 하나씩 입력 ('제목, 근무'로 적으면 선택 시 인원 선택창이 열림)"))


def load_settings():
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_settings(data):
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except OSError:
        pass
