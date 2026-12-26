# -*- coding: utf-8 -*-
"""제목 풀다운에서 '근무' 항목을 고르면 재적 명단에서 인원을 한 번에 선택하는 기능.

title_presets.txt 형식:   조합총회
                         휴일근무, 근무      <- 뒤에 '근무'를 붙이면 선택할 때 인원 선택창이 열림
선택하면 제목이 '휴일근무(이여행, 고윤철, 박동열)' 한 건으로 저장되어, 상세 현황에도 한 칸에 묶여 보인다."""
import re
import tkinter as tk
from tkinter import messagebox, ttk
import tkinter.font as tkfont

GROUP_WORD = "근무"
PER_LINE = 3            # 상세 현황에서 한 줄에 보여 줄 인원 수
COLS = 4                # 인원 선택창의 열 수
_GROUPS = set()
_REASON_GROUPS = set()   # '제목, 근무, 사유' : 선택한 항목이 제목이 아니라 사유로 들어가는 근무
_PAT = re.compile(r"^(.*?)\((.+)\)$", re.S)


# ---------- 제목 목록 ----------
def _win_titlebar(win):
    # 제목 표시줄 색을 메인 화면과 같게 (win_titlebar.py가 없으면 건너뜀)
    try:
        import win_titlebar
        win_titlebar.apply_soon(win)
    except ImportError:
        pass


def title_names(lines):
    """_load_list()가 읽은 줄 -> 풀다운에 보일 제목 목록 ('제목, 근무'는 '제목'만). 근무 제목은 따로 기억
    '제목, 근무, 사유' 로 적으면 선택한 인원은 제목에, 항목 이름은 사유 칸에 들어간다"""
    names = []
    groups, rgroups = set(), set()
    for ln in lines:
        parts = [p.strip() for p in ln.split(",")]
        name = parts[0]
        if not name:
            continue
        if len(parts) > 1 and parts[1] == GROUP_WORD:
            groups.add(name)
            if len(parts) > 2 and parts[2] == "사유":
                rgroups.add(name)
        if name not in names:
            names.append(name)
    _GROUPS.clear()
    _GROUPS.update(groups)
    _REASON_GROUPS.clear()
    _REASON_GROUPS.update(rgroups)
    return names


def is_work_reason(reason):
    """'제목, 근무, 사유' 항목(예: 야간근무)이 사유로 들어간 일정인지 - 휴가/부재가 아니라 근무로 취급"""
    return (reason or "").strip() in _REASON_GROUPS


def format_title(name, members):
    return f"{name}({', '.join(members)})" if members else name


def split_title(title):
    """'휴일근무(이여행, 고윤철)' -> ('휴일근무', ['이여행', '고윤철']) / 해당 없으면 (title, None)"""
    m = _PAT.match(title or "")
    if m and m.group(1) in _GROUPS:
        return m.group(1), [n.strip() for n in m.group(2).split(",") if n.strip()]
    return title, None


def cal_title(title):
    """달력 칸에는 인원 없이 제목만 보인다"""
    return split_title(title)[0]


def detail_title(title, reason="", per_line=PER_LINE):
    """상세 현황 제목 칸: 인원을 줄바꿈해서 한 칸에 모두 표시"""
    if reason in _REASON_GROUPS and "," in (title or ""):       # 사유로 들어간 근무: 제목 = 인원 목록
        who = [n.strip() for n in title.split(",") if n.strip()]
        return "\n".join(", ".join(who[i:i + per_line]) for i in range(0, len(who), per_line))
    base, names = split_title(title)
    if not names:
        return title
    lines = [base] + [", ".join(names[i:i + per_line]) for i in range(0, len(names), per_line)]
    return "\n".join(lines)


TITLE_SAMPLE = "가나다, 가나다, 가나다"      # 제목 칸 가로 크기: 3명이 한 줄에 들어갈 폭


def set_table_widths(app):
    """연번/시간/사유는 기록 중 가장 긴 것, 제목은 3명 폭으로 가로 크기를 고정"""
    try:
        times, reasons = ["12/29~12/31"], []
        for items in getattr(app.cal, "titles", {}).values():
            for it in items:
                if len(it) > 2 and it[2]:
                    times.append(str(it[2]))
                if len(it) > 1 and it[1]:
                    reasons.append(str(it[1]))
        t = app.tree
        t.set_samples("no", ["00"])
        t.set_samples("time", times)
        t.set_samples("reason", reasons or [""])
        t.set_samples("title", [TITLE_SAMPLE], fixed=True)
    except Exception:
        pass


def fit_detail_rows(app):
    """상세 현황 목록의 줄 높이를 가장 줄이 많은 항목에 맞춘다 (모두 한 줄이면 원래 높이)"""
    if getattr(app.tree, "is_detail_table", False):      # 새 상세 현황 표는 행마다 높이가 자동으로 정해짐
        set_table_widths(app)
        return
    try:
        lines = 1
        for it in app.tree.get_children():
            vals = app.tree.item(it, "values")
            lines = max(lines, str(vals[2]).count("\n") + 1)
        f = getattr(app, "_detail_fonts", {}).get("body") or tkfont.nametofont("TkDefaultFont")
        ttk.Style(app).configure("Treeview", rowheight=f.metrics("linespace") * lines + 6)
    except Exception:
        pass


# ---------- 인원 선택창 ----------
def ask_members(parent, title, names, preselected=()):
    """재적 명단 체크 목록. 확인하면 명단 순서대로 선택한 이름 리스트, 취소하면 None"""
    top = tk.Toplevel(parent)
    _win_titlebar(top)
    top.title(f"{title} - 인원 선택")
    top.transient(parent)
    top.resizable(False, False)
    try:
        if parent.winfo_toplevel().attributes("-topmost"):
            top.attributes("-topmost", True)
    except tk.TclError:
        pass
    res = {"v": None}
    vs = []
    box = ttk.Frame(top, padding=10)
    box.pack(fill="both", expand=True)
    ttk.Label(box, text=f"'{title}'에 포함할 인원을 선택하세요.").grid(
        row=0, column=0, columnspan=COLS, sticky="w", pady=(0, 6))
    for i, n in enumerate(names):
        v = tk.BooleanVar(value=n in preselected)
        ttk.Checkbutton(box, text=n, variable=v).grid(
            row=1 + i // COLS, column=i % COLS, sticky="w", padx=8, pady=2)
        vs.append(v)

    def set_all(val):
        for v in vs:
            v.set(val)

    def ok(_e=None):
        chosen = [n for n, v in zip(names, vs) if v.get()]
        if not chosen:
            messagebox.showwarning("인원 선택", "한 명 이상 선택하세요.", parent=top)
            return
        res["v"] = chosen
        top.destroy()

    bt = ttk.Frame(top, padding=(10, 0, 10, 10))
    bt.pack(fill="x")
    ttk.Button(bt, text="전체 선택", command=lambda: set_all(True)).pack(side="left")
    ttk.Button(bt, text="전체 해제", command=lambda: set_all(False)).pack(side="left", padx=4)
    ttk.Button(bt, text="취소", command=top.destroy).pack(side="right")
    ttk.Button(bt, text="확인", command=ok).pack(side="right", padx=4)
    top.bind("<Return>", ok)
    top.bind("<Escape>", lambda e: top.destroy())
    top.update_idletasks()
    x = parent.winfo_rootx() + max(0, (parent.winfo_width() - top.winfo_reqwidth()) // 2)
    y = parent.winfo_rooty() + max(0, (parent.winfo_height() - top.winfo_reqheight()) // 2)
    top.geometry(f"+{x}+{y}")
    top.grab_set()
    parent.wait_window(top)
    return res["v"]


def bind_title_picker(combo, var, parent, get_roster, reason_var=None):
    """제목 콤보박스에서 '근무' 항목을 고르면 인원 선택창을 연다 (사유 지정 항목은 사유 칸에 이름을 넣는다)"""
    st = {"prev": "", "cur": var.get()}

    def on_write(*_a):
        st["prev"], st["cur"] = st["cur"], var.get()

    var.trace_add("write", on_write)

    def on_select(_e=None):
        sel = var.get()
        if sel not in _GROUPS:
            return
        prev = st["prev"]
        if sel in _REASON_GROUPS and reason_var is not None:
            pre = [n.strip() for n in prev.split(",") if n.strip()]
            res = ask_members(parent, sel, list(get_roster()), pre)
            if res is None:
                var.set(prev)
            else:
                var.set(", ".join(res))
                reason_var.set(sel)
            return
        base, old = split_title(prev)
        pre = old if base == sel and old else ()
        res = ask_members(parent, sel, list(get_roster()), pre)
        var.set(prev if res is None else format_title(sel, res))
        try:
            combo.icursor("end")
        except tk.TclError:
            pass

    combo.bind("<<ComboboxSelected>>", on_select, add="+")
