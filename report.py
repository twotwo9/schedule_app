# -*- coding: utf-8 -*-
"""휴가 통계 집계와 엑셀 출력. tkinter/schedule_app을 import하지 않는다(로직 모듈).
필요한 값(이벤트, 재적 명단, 사유 규칙, 공휴일 함수)은 인자로 받는다."""
import os
import datetime as dt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

ITEMS = ["연차휴가", "특별휴가", "돌봄휴가", "수방휴가", "제설휴가", "생일휴가", "병가", "건강검진"]
UNCLASSIFIED = "미분류"
WORK_START, WORK_END = "09:00", "18:00"
LUNCH_START, LUNCH_END = "12:00", "13:00"
HOURS_PER_DAY = 8.0
HALF_DAY = 0.5
WEEKDAY_KO = "월화수목금토일"

CATEGORIES_NAME = "leave_categories.txt"
QUOTA_NAME = "leave_quota.txt"
DEFAULT_CATEGORIES = ["오전반가, , 0.5", "오후반가, , 0.5", "조퇴, , 시간"]
CATEGORIES_HEADER = (
    "# 사유, 기본 차감 항목, 일수  (한 줄에 하나)\n"
    "# 일수: 0.5 = 반가(반일 고정), 시간 = 시작~종료 시각을 8시간=1일로 환산(점심 12:00~13:00 제외)\n"
    "# 기본 차감 항목을 비워 두면 일정 입력 때 '차감 휴가'를 직접 선택해야 합니다.")
QUOTA_HEADER = (
    "# 이름, 항목, 연간 부여 일수  (한 줄에 하나, 예: 홍길동, 연차휴가, 15)\n"
    "# 목록에 없는 사람/항목은 부여 일수가 빈칸으로 표시됩니다.")


from settings_io import load_list as _read_lines      # 목록 파일 읽기(없으면 기본값으로 생성)


def load_categories(base_dir):
    """{사유: (기본항목 or '', 일수 float | 'hours')}"""
    out = {}
    for line in _read_lines(os.path.join(base_dir, CATEGORIES_NAME),
                            DEFAULT_CATEGORIES, CATEGORIES_HEADER):
        p = [x.strip() for x in line.split(",")]
        if len(p) < 3 or not p[0]:
            continue
        cat = p[1] if p[1] in ITEMS else ""
        if p[2] in ("시간", "hours", "h"):
            mode = "hours"
        else:
            try:
                mode = float(p[2])
            except ValueError:
                mode = HALF_DAY
        out[p[0]] = (cat, mode)
    return out


def load_quota(base_dir):
    """{(이름, 항목): 일수}"""
    out = {}
    for line in _read_lines(os.path.join(base_dir, QUOTA_NAME), [], QUOTA_HEADER):
        p = [x.strip() for x in line.split(",")]
        if len(p) < 3 or p[1] not in ITEMS:
            continue
        try:
            out[(p[0], p[1])] = float(p[2])
        except ValueError:
            continue
    return out


def list_needing_type(year, events, roster, reason_rules, holiday_fn, base_dir):
    """차감 휴가가 지정되지 않은 반가·조퇴 일정 [(id, 날짜, 제목, 사유)] (일정당 한 건)"""
    _, issues = compute_usage(year, events, roster, reason_rules, load_categories(base_dir),
                              holiday_fn)
    seen, out = set(), []
    for eid, d, title, reason in issues["unclassified"]:
        if eid not in seen:
            seen.add(eid)
            out.append((eid, d, title, reason))
    return sorted(out, key=lambda x: (x[1], x[0]))


def needs_leave_type(base_dir, reason):
    """반가·조퇴처럼 차감 항목을 사람이 골라야 하는 사유인가 (기본 항목이 비어 있을 때)"""
    ent = load_categories(base_dir).get((reason or "").strip())
    return bool(ent) and not ent[0]


def uses_leave_type(base_dir, reason):
    return (reason or "").strip() in load_categories(base_dir)


# ---------- 시간 계산 ----------
def _min(hm):
    h, m = hm.split(":")
    return int(h) * 60 + int(m)


def _overlap(a1, a2, b1, b2):
    return max(0, min(a2, b2) - max(a1, b1))


def work_hours(start_hm, end_hm):
    """근무시간(09~18) 안에서 점심(12~13)을 뺀 시간(시간 단위)"""
    s, e = _min(start_hm), _min(end_hm)
    ws, we = _min(WORK_START), _min(WORK_END)
    ls, le = _min(LUNCH_START), _min(LUNCH_END)
    total = _overlap(s, e, ws, we) - _overlap(s, e, ls, le)
    return max(0, total) / 60.0


def hours_slots(start_hm, end_hm):
    s, e = _min(start_hm), _min(end_hm)
    slots = set()
    if _overlap(s, e, _min(WORK_START), _min(LUNCH_START)) > 0:
        slots.add("AM")
    if _overlap(s, e, _min(LUNCH_END), _min(WORK_END)) > 0:
        slots.add("PM")
    return slots


def _find_names(title, roster):
    """긴 이름부터 찾고, 찾은 부분은 지워서 다른 이름의 일부로 중복 매칭되지 않게 한다"""
    rest, found = title or "", []
    for name in sorted(roster, key=len, reverse=True):
        if name and name in rest:
            found.append(name)
            rest = rest.replace(name, " ")
    return [n for n in roster if n in found]


def _memo_tag(memo):
    m = (memo or "").strip()
    if m.startswith("#"):
        tag = m[1:].split()[0] if m[1:].split() else ""
        return tag if tag in ITEMS else ""
    return ""


def _rget(r, key, default=""):
    try:
        v = r[key]
    except (KeyError, IndexError):
        return default
    return default if v is None else v


def _portion(ev, reason, rule, mode, multi):
    """한 날짜에서의 (일수, 슬롯집합, 구간표시). 일수는 하루 기준 비율."""
    start = _rget(ev, "event_dt")[11:16]
    has_t = bool(_rget(ev, "alert", 0)) or start != "00:00"
    end_t = _rget(ev, "end_time")
    if mode == "hours":
        s_t = start if (has_t and not multi) else (rule[0] if isinstance(rule, tuple) else "12:00")
        e_t = (end_t if (has_t and not multi and end_t) else
               (rule[1] if isinstance(rule, tuple) else WORK_END))
        hrs = work_hours(s_t, e_t)
        return round(min(1.0, hrs / HOURS_PER_DAY), 4), hours_slots(s_t, e_t), f"{s_t}~{e_t}"
    if isinstance(mode, float):
        if "오전" in reason:
            part = "AM"
        elif "오후" in reason:
            part = "PM"
        else:
            part = "AM" if (has_t and start < "12:00") or not has_t else "PM"
        return mode, {part}, "오전" if part == "AM" else "오후"
    if multi:
        return 1.0, {"AM", "PM"}, "종일"
    if isinstance(rule, tuple):
        s_t, e_t = rule
        if e_t <= s_t:
            e_t = "24:00"      # 야간 종료(다음날 종료)는 당일 끝까지로 계산
    elif has_t:
        s_t, e_t = start, end_t or WORK_END
    else:
        return 1.0, {"AM", "PM"}, "종일"
    if s_t <= WORK_START and e_t >= WORK_END:
        return 1.0, {"AM", "PM"}, "종일"
    if s_t < "12:00" and e_t <= "13:00":
        return HALF_DAY, {"AM"}, "오전"
    if s_t >= "12:00":
        return HALF_DAY, {"PM"}, "오후"
    return 1.0, {"AM", "PM"}, "종일"


def compute_usage(year, events, roster, reason_rules, categories, holiday_fn):
    """반환: (details, issues). details: 날짜별 상세 dict 목록(중복 제거 후)
    issues: {'dup': [...], 'noname': [...], 'excluded': {사유: 건수}, 'unclassified': [...],
             'skipped_days': int, 'warnings': [...]}"""
    issues = {"dup": [], "noname": [], "excluded": {}, "unclassified": [],
              "skipped_days": 0, "warnings": []}
    y0, y1 = dt.date(year, 1, 1), dt.date(year, 12, 31)
    cand = []
    for ev in events:
        reason = (_rget(ev, "reason")).strip()
        if not reason:
            continue
        s_d = dt.datetime.strptime(_rget(ev, "event_dt")[:10], "%Y-%m-%d").date()
        e_s = _rget(ev, "end_date")
        e_d = dt.datetime.strptime(e_s, "%Y-%m-%d").date() if e_s else s_d
        if e_d < y0 or s_d > y1:
            continue
        rule = reason_rules.get(reason)
        ent = categories.get(reason)
        if rule == "x" or (reason not in ITEMS and ent is None):
            issues["excluded"][reason] = issues["excluded"].get(reason, 0) + 1
            continue
        names = _find_names(_rget(ev, "title"), roster)
        if not names:
            issues["noname"].append((_rget(ev, "id"), _rget(ev, "event_dt")[:10],
                                     _rget(ev, "title"), reason))
            continue
        if reason in ITEMS:
            cat, mode = reason, None
        else:
            sel = _rget(ev, "leave_type").strip() or _memo_tag(_rget(ev, "memo"))
            cat = sel if sel in ITEMS else (ent[0] or UNCLASSIFIED)
            mode = ent[1]
            if cat == UNCLASSIFIED:
                issues["unclassified"].append((_rget(ev, "id"), _rget(ev, "event_dt")[:10],
                                               _rget(ev, "title"), reason))
        multi = bool(e_s) and e_d > s_d
        d = max(s_d, y0)
        while d <= min(e_d, y1):
            if d.weekday() >= 5 or holiday_fn(d):
                issues["skipped_days"] += 1
            else:
                days, slots, part = _portion(ev, reason, rule, mode, multi)
                if days > 0 and slots:
                    for n in names:
                        cand.append((-days, _rget(ev, "id", 0), d, n, cat, days, slots, part, ev, reason))
            d += dt.timedelta(days=1)
    cand.sort(key=lambda c: (c[0], c[1]))
    used, details = {}, []
    for pri, eid, d, n, cat, days, slots, part, ev, reason in cand:
        u = used.setdefault((n, d), set())
        if u & slots:
            issues["dup"].append((d, n, cat, days, eid, _rget(ev, "title"), reason))
            continue
        u |= slots
        details.append({"date": d, "name": n, "cat": cat, "days": days, "part": part,
                        "id": eid, "title": _rget(ev, "title"), "reason": reason,
                        "memo": _rget(ev, "memo")})
    details.sort(key=lambda r: (r["date"], roster.index(r["name"]) if r["name"] in roster else 999,
                                r["id"]))
    if year > 2030:
        issues["warnings"].append("2030년을 넘는 연도입니다. 음력 변환 모듈이 없으면 설·추석·부처님오신날이 "
                                  "맞지 않을 수 있으니 holidays_extra.txt를 확인하세요.")
    return details, issues


# ---------- 엑셀 ----------
_HDR_FILL = PatternFill("solid", fgColor="DCE6F1")
_SUB_FILL = PatternFill("solid", fgColor="F2F2F2")
_THIN = Side(style="thin", color="BBBBBB")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _style_range(ws, r1, r2, c1, c2, header_rows=0):
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            cell = ws.cell(r, c)
            cell.border = _BORDER
            if r - r1 < header_rows:
                cell.fill = _HDR_FILL
                cell.font = Font(bold=True)
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif c > c1:
                cell.alignment = Alignment(horizontal="center")


def export_leave_report(path, year, events, roster, reason_rules, holiday_fn, base_dir):
    """휴가 통계 엑셀 저장. 저장한 파일 경로와 점검 요약을 반환"""
    categories = load_categories(base_dir)
    quota = load_quota(base_dir)
    details, issues = compute_usage(year, events, roster, reason_rules, categories, holiday_fn)
    names = list(roster)
    cats = ITEMS + [UNCLASSIFIED]
    wb = Workbook()

    # 상세
    wd = wb.active
    wd.title = "날짜별 상세"
    head = ["날짜", "요일", "이름", "항목", "일수", "구간", "월", "일정ID", "제목", "사유", "메모"]
    wd.append(head)
    for r in details:
        wd.append([r["date"], WEEKDAY_KO[r["date"].weekday()], r["name"], r["cat"], r["days"],
                   r["part"], r["date"].month, r["id"], r["title"], r["reason"], r["memo"]])
    for row in wd.iter_rows(min_row=2, max_col=1):
        row[0].number_format = "yyyy-mm-dd"
    _style_range(wd, 1, max(1, len(details) + 1), 1, len(head), header_rows=1)
    wd.freeze_panes = "A2"
    wd.auto_filter.ref = f"A1:{get_column_letter(len(head))}{max(1, len(details) + 1)}"
    for i, w in enumerate([12, 6, 10, 10, 7, 10, 5, 8, 24, 12, 24], 1):
        wd.column_dimensions[get_column_letter(i)].width = w
    DET = "'날짜별 상세'"

    # 요약: 사용(8+미분류+합계) / 부여(8+합계) / 잔여(8+합계)
    ws = wb.create_sheet("요약", 0)
    ws.cell(1, 1, f"{year}년 휴가 사용 현황")
    ws.cell(1, 1).font = Font(bold=True, size=13)
    r0 = 3
    ws.cell(r0, 1, "이름")
    ws.merge_cells(start_row=r0, start_column=1, end_row=r0 + 1, end_column=1)
    nu, nq = len(cats), len(ITEMS)
    u_c1 = 2
    u_sum = u_c1 + nu
    q_c1 = u_sum + 1
    q_sum = q_c1 + nq
    b_c1 = q_sum + 1
    b_sum = b_c1 + nq
    for c1, c2, label in ((u_c1, u_sum, "사용 일수"), (q_c1, q_sum, "부여 일수"),
                          (b_c1, b_sum, "잔여 일수")):
        ws.cell(r0, c1, label)
        ws.merge_cells(start_row=r0, start_column=c1, end_row=r0, end_column=c2)
    for i, c in enumerate(cats):
        ws.cell(r0 + 1, u_c1 + i, c)
    for i, c in enumerate(ITEMS):
        ws.cell(r0 + 1, q_c1 + i, c)
        ws.cell(r0 + 1, b_c1 + i, c)
    for col in (u_sum, q_sum, b_sum):
        ws.cell(r0 + 1, col, "합계")
    first = r0 + 2
    last = first + len(names) - 1
    for k, n in enumerate(names):
        r = first + k
        ws.cell(r, 1, n)
        for i in range(nu):
            col = get_column_letter(u_c1 + i)
            ws.cell(r, u_c1 + i, f"=SUMIFS({DET}!$E:$E,{DET}!$C:$C,$A{r},{DET}!$D:$D,{col}${r0 + 1})")
        ws.cell(r, u_sum, f"=SUM({get_column_letter(u_c1)}{r}:{get_column_letter(u_sum - 1)}{r})")
        for i, c in enumerate(ITEMS):
            q = quota.get((n, c))
            ws.cell(r, q_c1 + i, q if q is not None else None)
            qa = f"{get_column_letter(q_c1 + i)}{r}"
            ua = f"{get_column_letter(u_c1 + i)}{r}"
            ws.cell(r, b_c1 + i, f'=IF({qa}="","",{qa}-{ua})')
        ws.cell(r, q_sum, f"=SUM({get_column_letter(q_c1)}{r}:{get_column_letter(q_sum - 1)}{r})")
        ws.cell(r, b_sum, f"=SUM({get_column_letter(b_c1)}{r}:{get_column_letter(b_sum - 1)}{r})")
    tr = last + 1
    ws.cell(tr, 1, "합계")
    for col in list(range(u_c1, u_sum + 1)) + list(range(q_c1, q_sum + 1)) + list(range(b_c1, b_sum + 1)):
        L = get_column_letter(col)
        ws.cell(tr, col, f"=SUM({L}{first}:{L}{last})")
        ws.cell(tr, col).font = Font(bold=True)
    ws.cell(tr, 1).font = Font(bold=True)
    _style_range(ws, r0, tr, 1, b_sum, header_rows=2)
    for col in range(2, b_sum + 1):
        ws.column_dimensions[get_column_letter(col)].width = 8.5
    ws.column_dimensions["A"].width = 10
    ws.freeze_panes = ws.cell(first, 2)
    for col in range(2, b_sum + 1):
        for r in range(first, tr + 1):
            ws.cell(r, col).number_format = "0.###"

    # 월별(사람 x 월)
    wm = wb.create_sheet("월별")
    wm.append(["이름"] + [f"{m}월" for m in range(1, 13)] + ["합계"])
    for k, n in enumerate(names):
        r = k + 2
        row = [n] + [f"=SUMIFS({DET}!$E:$E,{DET}!$C:$C,$A{r},{DET}!$G:$G,{m})" for m in range(1, 13)]
        row.append(f"=SUM(B{r}:M{r})")
        wm.append(row)
    wm.append(["합계"] + [f"=SUM({get_column_letter(c)}2:{get_column_letter(c)}{len(names) + 1})"
                         for c in range(2, 15)])
    _style_range(wm, 1, len(names) + 2, 1, 14, header_rows=1)
    for r in range(2, len(names) + 3):
        for c in range(2, 15):
            wm.cell(r, c).number_format = "0.###"
    wm.freeze_panes = "B2"
    wm.column_dimensions["A"].width = 10

    # 항목 x 월
    wi = wb.create_sheet("항목×월")
    wi.append(["항목"] + [f"{m}월" for m in range(1, 13)] + ["합계"])
    for k, c in enumerate(cats):
        r = k + 2
        row = [c] + [f"=SUMIFS({DET}!$E:$E,{DET}!$D:$D,$A{r},{DET}!$G:$G,{m})" for m in range(1, 13)]
        row.append(f"=SUM(B{r}:M{r})")
        wi.append(row)
    wi.append(["합계"] + [f"=SUM({get_column_letter(c)}2:{get_column_letter(c)}{len(cats) + 1})"
                         for c in range(2, 15)])
    _style_range(wi, 1, len(cats) + 2, 1, 14, header_rows=1)
    for r in range(2, len(cats) + 3):
        for c in range(2, 15):
            wi.cell(r, c).number_format = "0.###"
    wi.column_dimensions["A"].width = 10

    # 점검
    wc = wb.create_sheet("점검")
    row = 1

    def put(vals, bold=False):
        nonlocal row
        for i, v in enumerate(vals, 1):
            c = wc.cell(row, i, v)
            if bold:
                c.font = Font(bold=True)
        row += 1

    put([f"점검 사항 ({year}년)"], True)
    put(["주말·공휴일이라 제외한 날짜 수", issues["skipped_days"]])
    for w in issues["warnings"]:
        put(["경고", w])
    row += 1
    put([f"미분류 일정 {len(issues['unclassified'])}건 (차감 휴가가 선택되지 않음)"], True)
    put(["일정ID", "날짜", "제목", "사유"], True)
    for v in issues["unclassified"]:
        put(list(v))
    row += 1
    put([f"같은 날 같은 사람 중복으로 제외한 기록 {len(issues['dup'])}건"], True)
    put(["날짜", "이름", "항목", "일수", "일정ID", "제목", "사유"], True)
    for v in issues["dup"]:
        put(list(v))
        wc.cell(row - 1, 1).number_format = "yyyy-mm-dd"
    row += 1
    put([f"재적 명단과 일치하는 이름이 없어 제외한 일정 {len(issues['noname'])}건"], True)
    put(["일정ID", "날짜", "제목", "사유"], True)
    for v in issues["noname"]:
        put(list(v))
    row += 1
    put(["통계 대상이 아닌 사유(제외)"], True)
    put(["사유", "건수"], True)
    for k, v in sorted(issues["excluded"].items()):
        put([k, v])
    for i, w in enumerate([22, 14, 24, 14, 10, 24, 14], 1):
        wc.column_dimensions[get_column_letter(i)].width = w

    wb.save(path)
    return path, {k: (len(v) if isinstance(v, list) else v) for k, v in issues.items()
                  if k != "excluded"}
