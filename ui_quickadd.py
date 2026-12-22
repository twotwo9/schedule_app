# -*- coding: utf-8 -*-
"""패널이 닫힌 상태의 빠른 일정 추가 창"""
import sys
import datetime as dt
import tkinter as tk
from tkinter import ttk, messagebox

import report
from db import FMT, add_event
from settings_io import BASE_DIR, load_reasons, load_titles
from timeutil import check_end, normalize_time, parse_end_date
from ui_widgets import make_time_row
from winapi import set_hangul_mode, set_titlebar_color


class QuickAddMixin:
    """패널이 닫힌 상태의 빠른 일정 추가 창"""

    def open_quick_add(self, anchor=None):
        """입력 패널이 닫힌 상태에서 날짜 더블클릭 시 간단 일정 추가창 표시"""
        old = getattr(self, "quick_win", None)
        if old is not None:
            try:
                old.destroy()
            except tk.TclError:
                pass
        date_str = self.cal.get_date()
        win = self.quick_win = tk.Toplevel(self)
        win.title(f"일정 추가 ({date_str})")
        win.transient(self)
        win.resizable(False, False)
        win.withdraw()
        try:
            if self.attributes("-topmost"):
                win.attributes("-topmost", True)
        except tk.TclError:
            pass
        v_title, v_memo = tk.StringVar(), tk.StringVar()
        v_time, v_end, v_reason = tk.StringVar(), tk.StringVar(), tk.StringVar()
        v_leave = tk.StringVar()
        f = ttk.Frame(win, padding=10)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        ttk.Label(f, text="제목").grid(row=0, column=0, sticky="w", padx=4, pady=2)
        e_title = ttk.Combobox(
            f, textvariable=v_title, values=load_titles(), width=18, height=10,
            postcommand=lambda: e_title.configure(values=load_titles()))
        e_title.grid(row=0, column=1, sticky="ew", padx=4, pady=2)
        ttk.Label(f, text="사유").grid(row=0, column=2, sticky="w", padx=4, pady=2)
        c_reason = ttk.Combobox(
            f, textvariable=v_reason, values=load_reasons(), width=9, height=10,
            postcommand=lambda: c_reason.configure(values=load_reasons()))
        c_reason.grid(row=0, column=3, sticky="ew", padx=4, pady=2)
        ttk.Label(f, text="메모").grid(row=1, column=0, sticky="w", padx=4, pady=2)
        e_memo = ttk.Entry(f, textvariable=v_memo, width=34)
        e_memo.grid(row=1, column=1, columnspan=3, sticky="ew", padx=4, pady=2)
        c_time, c_end = make_time_row(f, 2, v_time, v_end)
        v_enddate = tk.StringVar()
        ttk.Label(f, text="종료일").grid(row=3, column=0, sticky="w", padx=4, pady=2)
        e_enddate = ttk.Entry(f, textvariable=v_enddate, width=10)
        e_enddate.grid(row=3, column=1, sticky="w", padx=4, pady=2)
        ttk.Label(f, text="(비우면 하루 일정, 예: 12/29)").grid(
            row=3, column=2, columnspan=2, sticky="w", padx=4, pady=2)
        ttk.Label(f, text="차감 휴가").grid(row=4, column=0, sticky="w", padx=4, pady=2)
        ttk.Combobox(f, textvariable=v_leave, values=[""] + report.ITEMS, state="readonly",
                     width=10, height=10).grid(row=4, column=1, sticky="w", padx=4, pady=2)
        ttk.Label(f, text="(반가·조퇴일 때 선택)").grid(
            row=4, column=2, columnspan=2, sticky="w", padx=4, pady=2)

        def close(_e=None):
            self.quick_win = None
            win.destroy()

        def submit(_e=None):
            title = v_title.get().strip()
            if not title:
                messagebox.showwarning("입력 오류", "제목을 입력하세요.", parent=win)
                return
            try:
                start = normalize_time(v_time.get())
                v_time.set(start)
            except ValueError:
                start = "?"
            if not start and not v_reason.get().strip():
                messagebox.showwarning("입력 오류", "사유가 없으면 시간을 입력하세요.",
                                       parent=win)
                return
            try:
                end_date = parse_end_date(date_str, v_enddate.get())
            except ValueError:
                messagebox.showwarning(
                    "입력 오류",
                    "종료일은 시작 날짜와 같거나 이후의 날짜로 입력하세요. (예: 12/29)",
                    parent=win)
                return
            if end_date:
                if not v_reason.get().strip():
                    messagebox.showwarning("입력 오류", "여러 날 일정은 사유를 입력하세요.",
                                           parent=win)
                    return
                start = ""
                v_time.set("")
                v_end.set("")
            try:
                event_dt = dt.datetime.strptime(f"{date_str} {start or '00:00'}", FMT)
                end_time = check_end(event_dt, v_end.get(), bool(start))
            except ValueError:
                messagebox.showwarning(
                    "입력 오류",
                    "시간은 HH:MM 형식으로 입력하고, 종료 시간은 시작 시간 이후로 입력하세요.",
                    parent=win)
                return
            q_reason = v_reason.get().strip()
            q_leave = v_leave.get().strip() if report.uses_leave_type(BASE_DIR, q_reason) else ""
            if report.needs_leave_type(BASE_DIR, q_reason) and not q_leave:
                messagebox.showwarning(
                    "입력 오류", f"'{q_reason}'은(는) 차감할 휴가를 '차감 휴가'에서 선택하세요.",
                    parent=win)
                return
            add_event(title, event_dt, v_memo.get().strip(), bool(start),
                      q_reason, end_time, end_date, q_leave)
            close()
            self.refresh_marks()
            self.refresh_list()

        bt = ttk.Frame(f)
        bt.grid(row=5, column=0, columnspan=4, pady=(8, 0))
        ttk.Button(bt, text="등록", command=submit).pack(side="left", padx=3)
        ttk.Button(bt, text="닫기", command=close).pack(side="left", padx=3)
        e_title.bind("<Return>", lambda e: e_memo.focus_set())
        e_memo.bind("<Return>", lambda e: c_time.focus_set())
        c_time.bind("<Return>", lambda e: c_end.focus_set())
        c_end.bind("<Return>", lambda e: e_enddate.focus_set())
        e_enddate.bind("<Return>", submit)
        win.bind("<Escape>", close)
        win.protocol("WM_DELETE_WINDOW", close)
        for e in (e_title, e_memo):
            e.bind("<FocusIn>", lambda ev: win.after(40, lambda: set_hangul_mode(win)), add="+")

        win.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        wl, wt, sw, sh = 0, 0, self.winfo_screenwidth(), self.winfo_screenheight() - 60
        if sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes
                r = wintypes.RECT()
                if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):
                    wl, wt, sw, sh = r.left, r.top, r.right, r.bottom   # 작업 영역(작업표시줄 제외)
            except Exception:
                pass
        h += 50                                  # 제목 표시줄/테두리 여유
        try:
            ax, ay = anchor.winfo_rootx(), anchor.winfo_rooty()
            aw, ah = anchor.winfo_width(), anchor.winfo_height()
            if ax - w - 4 >= 0:                 # 1순위: 날짜 칸 왼쪽
                x, y = ax - w - 4, ay
            elif ax + aw + 4 + w <= sw:         # 2순위: 날짜 칸 오른쪽
                x, y = ax + aw + 4, ay
            else:                               # 좌우 모두 불가: 아래, 안 되면 위
                x = ax + (aw - w) // 2
                if ay + ah + 4 + h <= sh:
                    y = ay + ah + 4
                elif ay - h - 4 >= 0:
                    y = ay - h - 4
                else:
                    y = (sh - h) // 2
        except Exception:
            x = self.winfo_x() + (self.winfo_width() - w) // 2
            y = self.winfo_y() + (self.winfo_height() - h) // 2
        x = max(wl, min(x, sw - w))
        y = max(wt, min(y, sh - h))
        win.geometry(f"+{x}+{y}")
        win.deiconify()
        win.update_idletasks()
        try:                                     # 실제 크기로 한 번 더 보정
            over = win.winfo_rooty() + win.winfo_height() + 8 - sh
            if over > 0:
                win.geometry(f"+{win.winfo_x()}+{max(wt, win.winfo_y() - over)}")
        except tk.TclError:
            pass
        set_titlebar_color(win, self.settings.get("titlebar_bg"),
                           self.settings.get("titlebar_fg"))
        win.lift()
        win.focus_force()
        e_title.focus_set()
