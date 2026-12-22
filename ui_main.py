# -*- coding: utf-8 -*-
"""메인 창(App)과 일정 입력·목록 처리"""
import datetime as dt
import tkinter as tk
from tkinter import ttk, messagebox

import report
from db import (
    FMT,
    add_event,
    all_events,
    db,
    delete_event,
    events_covering,
    update_event)
from holidays_kr import holiday_name, lunar_text
from settings_io import BASE_DIR, load_reasons, load_settings, load_titles, save_settings
from timeutil import check_end, normalize_time, parse_end_date, time_text
from ui_appearance import AppearanceMixin
from ui_calendar import make_calendar
from ui_duty import DutyMixin
from ui_quickadd import QuickAddMixin
from ui_settings import SettingsMixin
from ui_theme import ARROW_H, ARROW_W, DEFAULT_THEME, T, THEMES
from ui_widgets import make_time_row
from ui_window import WindowMixin
from winapi import set_hangul_mode


class App(WindowMixin, AppearanceMixin, SettingsMixin, DutyMixin, QuickAddMixin, tk.Tk):
    def __init__(self):
        super().__init__()
        try:
            self.attributes("-alpha", 0.0)       # 구성이 끝날 때까지 투명 (화면이 흐르는 현상 방지)
        except tk.TclError:
            pass
        self.title("< 일정 기록 / 관리 >     ## 동대문구청 치수과 출장소 ##     [2026.12.19개발]      ** Designed by PDY **")
        self.geometry("1000x640")
        self.settings = load_settings()
        self.restore_geometry()
        self.settings_win = None
        self.swatches = {}
        self._marked_day = None
        self.editing_id = None
        self.setup_check_style()
        self.arrow_r = tk.PhotoImage(master=self, width=ARROW_W, height=ARROW_H)
        self.arrow_l = tk.PhotoImage(master=self, width=ARROW_W, height=ARROW_H)

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)

        self.cal = make_calendar(body)
        self.cal.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        self.cal.bind("<<CalendarSelected>>", self.on_cal_selected)

        right = ttk.Frame(body)
        right.pack(side="right", fill="both", padx=8, pady=8)
        self.right_panel = right
        self.panel_visible = self.settings.get("panel_visible", True)
        self.cal.panel_open = self.panel_visible
        self.btn_panel = ttk.Button(body, image=self.arrow_r, style="Slim.TButton",
                                    command=self.toggle_panel)
        self.btn_panel.pack(side="right", fill="y", pady=8)
        self.cal.pack_forget()
        self.cal.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        if not self.panel_visible:
            right.pack_forget()
            self.btn_panel.configure(image=self.arrow_l)

        cols = ("no", "time", "title", "reason", "memo")
        detail = self.detail_box = ttk.LabelFrame(right, text="상세 현황")
        detail.pack(fill="x")
        self.tree = ttk.Treeview(detail, columns=cols, show="headings", height=10,
                                 selectmode="extended")
        for col, text, w in (("no", "연번", 40), ("time", "시간", 95),
                             ("title", "제목", 100), ("reason", "사유", 75),
                             ("memo", "메모", 130)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor="center")
        self.tree.pack(fill="x")
        self.apply_detail_rows()
        self.tree_lines = [tk.Frame(self.tree, width=1, bd=0, highlightthickness=0)
                           for _ in range(len(cols) - 1)]
        self.tree_hlines = []
        self.tree.bind("<Double-1>", self.on_tree_double_click)
        for key in ("<Return>", "<KP_Enter>"):
            self.tree.bind(key, self.on_tree_enter)
        for ev in ("<Configure>", "<B1-Motion>", "<ButtonRelease-1>", "<MouseWheel>",
                   "<KeyRelease>"):
            self.tree.bind(ev, lambda e: self.after_idle(self.update_tree_lines), add="+")
        self.update_tree_lines()
        act = ttk.Frame(detail)
        act.pack(fill="x", pady=4)
        ttk.Button(act, text="선택 수정", command=self.on_edit).pack(
            side="left", expand=True, fill="x", padx=(0, 2))
        ttk.Button(act, text="선택 삭제", command=self.on_delete).pack(
            side="left", expand=True, fill="x", padx=(2, 2))
        ttk.Button(act, text="전체 삭제", command=self.on_delete_all).pack(
            side="left", expand=True, fill="x", padx=(2, 0))

        form = self.form = ttk.LabelFrame(right, text="일정 추가 (선택한 날짜)")
        form.pack(fill="x", pady=8)
        self.var_title = tk.StringVar()
        self.var_time = tk.StringVar()
        self.var_memo = tk.StringVar()
        self.var_end = tk.StringVar()
        self.var_enddate = tk.StringVar()
        self.var_reason = tk.StringVar()
        form.columnconfigure(1, weight=1)
        ttk.Label(form, text="제목").grid(row=0, column=0, sticky="w", padx=4, pady=2)
        e_title = ttk.Combobox(
            form, textvariable=self.var_title, values=load_titles(), width=26, height=10,
            postcommand=lambda: e_title.configure(values=load_titles()))
        e_title.grid(row=0, column=1, padx=4, pady=2, sticky="ew")
        ttk.Label(form, text="사유").grid(row=0, column=2, sticky="w", padx=4, pady=2)
        self.cb_reason = ttk.Combobox(
            form, textvariable=self.var_reason, values=load_reasons(), width=9, height=10,
            postcommand=lambda: self.cb_reason.configure(values=load_reasons()))
        self.cb_reason.grid(row=0, column=3, padx=4, pady=2, sticky="ew")
        ttk.Label(form, text="메모").grid(row=1, column=0, sticky="w", padx=4, pady=2)
        e_memo = ttk.Entry(form, textvariable=self.var_memo, width=30)
        e_memo.grid(row=1, column=1, columnspan=3, padx=4, pady=2, sticky="ew")
        self.ent_time, self.ent_end = make_time_row(form, 2, self.var_time, self.var_end)
        self.entries = [e_title, e_memo, self.ent_time, self.ent_end]
        for ent in (e_title, e_memo):
            ent.bind("<FocusIn>", lambda e: self.after(40, lambda: set_hangul_mode(self)))
        for idx in (0, 1, 2):
            for key in ("<Return>", "<KP_Enter>"):
                self.entries[idx].bind(key, lambda e, i=idx: self.on_field_enter(i))
        fr_t = self.ent_time.master
        ttk.Label(fr_t, text="종료일").pack(side="left", padx=(16, 4))
        self.ent_enddate = ttk.Entry(fr_t, textvariable=self.var_enddate, width=8)
        self.ent_enddate.pack(side="left")
        self.lbl_ed_hint = tk.Label(self.ent_enddate, text="12/29", fg="#a0a0a0", bd=0,
                                    highlightthickness=0, padx=0, pady=0, cursor="xterm",
                                    bg=T.get("field", "white"))
        self.lbl_ed_hint.place(x=4, rely=0.5, anchor="w")
        self.lbl_ed_hint.bind("<Button-1>", lambda e: self.ent_enddate.focus_set())
        self.ent_enddate.bind("<FocusIn>", lambda e: self._update_ed_hint())
        self.ent_enddate.bind("<FocusOut>", lambda e: self._update_ed_hint())
        self.var_enddate.trace_add("write", lambda *a: self._update_ed_hint())
        self.bind_all("<Button-1>", self._release_enddate_focus, add="+")
        self._update_ed_hint()
        self.var_leave = tk.StringVar()
        ttk.Label(form, text="차감 휴가").grid(row=3, column=0, sticky="w", padx=4, pady=2)
        ttk.Combobox(form, textvariable=self.var_leave, values=[""] + report.ITEMS,
                     state="readonly", width=10, height=10).grid(
            row=3, column=1, sticky="w", padx=4, pady=2)
        ttk.Label(form, text="(반가·조퇴일 때 선택)").grid(
            row=3, column=2, columnspan=2, sticky="w", padx=4, pady=2)
        btns = ttk.Frame(form)
        btns.grid(row=4, column=0, columnspan=4, pady=6)
        self.btn_add = ttk.Button(btns, text="등록", command=self.on_add)
        self.btn_add.pack(side="left", padx=2)
        self.btn_cancel = ttk.Button(btns, text="수정 취소", command=self.end_edit)

        self.var_month_move = tk.BooleanVar(
            value=self.settings.get("month_move",
                                    self.settings.get("next_month_move", True)))
        self.cal.allow_month_move = self.var_month_move.get()
        self.var_topmost = tk.BooleanVar(value=self.settings.get("main_topmost", False))
        self.var_lock_size = tk.BooleanVar(value=self.settings.get("main_lock_size", False))

        chk = ttk.Frame(right)
        chk.pack(fill="x")
        self.var_show_titles = tk.BooleanVar(value=self.settings.get("show_titles", True))
        self.cal.show_titles = self.var_show_titles.get()
        self.cal.show_holidays = bool(self.settings.get("show_holidays", True))
        ttk.Checkbutton(chk, text="제목 표시", style="V.TCheckbutton",
                        variable=self.var_show_titles,
                        command=self.on_toggle_titles).grid(
            row=0, column=0, sticky="w", padx=(0, 16), pady=(0, 4))

        self.var_show_time = tk.BooleanVar(value=self.settings.get("show_time", True))
        self.cal.show_time = self.var_show_time.get()
        ttk.Checkbutton(chk, text="시간 표시 (사유+시간)", style="V.TCheckbutton",
                        variable=self.var_show_time,
                        command=self.on_toggle_time).grid(
            row=1, column=0, sticky="w", padx=(0, 16), pady=(0, 4))

        self.var_fixed_h = tk.BooleanVar(value=self.settings.get("fixed_height", False))
        self.cal.fixed_height = self.var_fixed_h.get()
        ttk.Checkbutton(chk, text="날짜 세로 간격 유지", style="V.TCheckbutton",
                        variable=self.var_fixed_h,
                        command=self.on_toggle_fixed_h).grid(
            row=0, column=1, sticky="w", pady=(0, 4))

        ttk.Checkbutton(chk, text="항상 맨 위에 고정", style="V.TCheckbutton",
                        variable=self.var_topmost,
                        command=self.on_toggle_fix).grid(
            row=1, column=1, sticky="w", pady=(0, 4))

        duty = self.duty_box = ttk.LabelFrame(right, text="금일 근무자 현황")
        duty.pack(fill="x", pady=(0, 6), before=chk)
        self._wrap_specs = {}
        self.lbl_work = self._make_duty_text(duty)
        self.lbl_work.pack(anchor="w", padx=6, pady=(4, 2), fill="x")
        self.lbl_pm_in = self._make_duty_text(duty)
        self.lbl_pm_in.pack(anchor="w", padx=6, pady=(14, 2), fill="x")
        self.lbl_pm_out = self._make_duty_text(duty)
        self.lbl_pm_out.pack(anchor="w", padx=6, pady=(0, 4), fill="x")
        foot = ttk.Frame(duty)
        foot.pack(side="bottom", fill="x", padx=6, pady=(10, 3))
        ttk.Button(foot, text="설정", command=self.open_duty_settings).pack(side="right")
        self.lbl_manual = self._make_duty_text(foot)
        self.lbl_manual.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.duty_labels = {"work": self.lbl_work, "pin": self.lbl_pm_in,
                            "pout": self.lbl_pm_out, "man": self.lbl_manual}
        self.apply_duty_fonts()

        self.update_duty()
        self._duty_loop()

        self.var_frozen = tk.BooleanVar(value=self.settings.get("frozen", False))
        frz = ttk.Frame(right)
        frz.pack(side="bottom", fill="x")      # 오른쪽 패널 맨 아래, 왼쪽은 "제목 표시"와 정렬
        ttk.Button(frz, text="⚙ 설정", command=self.open_settings).pack(side="right")
        ttk.Checkbutton(frz, text="화면 동결", style="V.TCheckbutton",
                        variable=self.var_frozen,
                        command=self.on_toggle_freeze).pack(side="left")
        self.btn_save_pos = ttk.Button(frz, text="창 위치 저장", style="Slim.TButton",
                                       command=self.save_window_pos)
        self.btn_save_pos.pack(side="left", padx=8)
        self.var_pos_lock = tk.BooleanVar(value=self.settings.get("pos_btn_lock", False))
        self.chk_lock = ttk.Checkbutton(frz, text="전체기능 비활성", style="V.TCheckbutton",
                                        variable=self.var_pos_lock,
                                        command=self.on_toggle_pos_lock)
        self.chk_lock.pack(side="left")
        self._setup_lockdown()
        self.on_toggle_pos_lock(save=False)

        name = self.settings.get("theme", DEFAULT_THEME)
        self.apply_theme(name if name in THEMES else DEFAULT_THEME, save=False)
        self.refresh_list()
        self.after(1000, self.poll_day_rollover)
        self.bind_all("<Button-1>", self.on_global_click, add="+")
        self.bind_all("<Double-Button-1>", self.on_global_double, add="+")
        self.bind_all("<Button-1>", self.on_day_click, add="+")
        self.apply_window_fix()
        self.after(300, self.apply_freeze)
        self.update_idletasks()
        self.after(450, self._reveal_main)

    def _reveal_main(self):
        try:
            self.update_idletasks()
            self.attributes("-alpha", 1.0)
        except tk.TclError:
            pass

    # ----- 일정 -----
    def refresh_marks(self):
        self.cal.calevent_remove("all")
        today = dt.date.today()
        has_today = False
        marks = {}
        titles = {}
        self.cal.marks = marks
        self.cal.titles = titles
        for r in all_events():
            d = dt.datetime.strptime(r["event_dt"], FMT).date()
            wd = d.weekday()
            if d == today:
                tag = "today"
                has_today = True
            else:
                tag = "has_sat" if wd == 5 else "has_sun" if wd == 6 else "has"
            marks[d] = tag
            titles.setdefault(d, []).append((r["title"], r["reason"] or "", time_text(
                r["event_dt"], r["alert"], r["end_time"])))
            self.cal.calevent_create(d, r["title"], tag)
        marks[today] = "today"
        if not has_today:
            self.cal.calevent_create(today, "오늘", "today")
        self._marked_day = today
        try:
            self.cal._display_calendar()
        except Exception:
            pass

    def refresh_list(self):
        date_str = self.cal.get_date()
        try:
            hol = (holiday_name(dt.datetime.strptime(date_str, "%Y-%m-%d").date())
                   if self.cal.show_holidays else None)
        except (ValueError, AttributeError):
            hol = None
        self.form.configure(
            text=f"일정 추가 (양력 {date_str} / {lunar_text(date_str)})"
                 + (f" · {hol}" if hol else ""))
        self.detail_box.configure(text="상세 현황" + (f" · {hol}" if hol else ""))
        self.tree.delete(*self.tree.get_children())
        for n, r in enumerate(events_covering(self.cal.get_date()), 1):
            self.tree.insert("", "end", iid=str(r["id"]), values=(
                n, self.time_label(r), r["title"], r["reason"] or "", r["memo"] or ""))
        self.after_idle(self.update_tree_lines)
        self.after_idle(self.update_duty)

    @staticmethod
    def time_label(r):
        if r["end_date"]:
            return (r["event_dt"][5:10] + "~" + r["end_date"][5:10]).replace("-", "/")
        return time_text(r["event_dt"], r["alert"], r["end_time"])

    def toggle_panel(self):
        """오른쪽 일정 등록 패널을 접거나 펴면 달력이 함께 넓어지거나 좁아짐"""
        self.panel_visible = not self.panel_visible
        if self.panel_visible:
            self.right_panel.pack(side="right", fill="both", padx=8, pady=8,
                                  before=self.btn_panel)
            self.btn_panel.configure(image=self.arrow_r)
        else:
            self.right_panel.pack_forget()
            self.btn_panel.configure(image=self.arrow_l)
        self.settings["panel_visible"] = self.panel_visible
        save_settings(self.settings)
        self.cal.panel_open = self.panel_visible
        self.after(50, self._redraw_cal)

    def _redraw_cal(self):
        try:
            self.cal._display_calendar()
        except Exception:
            pass

    def on_toggle_titles(self):
        self.cal.show_titles = self.var_show_titles.get()
        self.settings["show_titles"] = self.var_show_titles.get()
        save_settings(self.settings)
        try:
            self.cal._display_calendar()
        except Exception:
            pass

    def on_toggle_time(self):
        self.cal.show_time = self.var_show_time.get()
        self.settings["show_time"] = self.var_show_time.get()
        save_settings(self.settings)
        try:
            self.cal._display_calendar()
        except Exception:
            pass

    def update_tree_lines(self):
        """일정 목록 항목(연번/시간/제목/메모) 사이에 흐릿한 세로 구분선 표시"""
        try:
            r1, g1, b1 = self.winfo_rgb(T["panel"])
            r2, g2, b2 = self.winfo_rgb(T["fg"])
            k = 0.18
            color = "#%02x%02x%02x" % tuple(
                int((a + (b - a) * k) / 257) for a, b in ((r1, r2), (g1, g2), (b1, b2)))
            x = 0
            for ln, col in zip(self.tree_lines, self.tree["columns"][:-1]):
                x += int(self.tree.column(col, "width"))
                ln.configure(bg=color)
                ln.place(x=x - 1, y=0, relheight=1, width=1)
                ln.lift()
            ys = []
            for it in self.tree.get_children():
                bb = self.tree.bbox(it)
                if bb:
                    ys.append(bb[1] + bb[3] - 1)
            while len(self.tree_hlines) < len(ys):
                self.tree_hlines.append(
                    tk.Frame(self.tree, height=1, bd=0, highlightthickness=0))
            for i, ln in enumerate(self.tree_hlines):
                if i < len(ys):
                    ln.configure(bg=color)
                    ln.place(x=0, y=ys[i], relwidth=1, height=1)
                    ln.lift()
                else:
                    ln.place_forget()
        except Exception:
            pass

    def on_toggle_holidays(self):
        self.cal.show_holidays = self.var_holidays.get()
        self.settings["show_holidays"] = self.cal.show_holidays
        save_settings(self.settings)
        try:
            self.cal._display_calendar()
        except Exception:
            pass
        self.refresh_list()

    def apply_detail_rows(self):
        try:
            n = max(3, min(30, int(self.settings.get("detail_rows", 10))))
            self.tree.configure(height=n)
            self.after_idle(self.update_tree_lines)
        except (tk.TclError, ValueError, AttributeError):
            pass

    def on_toggle_fixed_h(self):
        self.cal.fixed_height = self.var_fixed_h.get()
        self.settings["fixed_height"] = self.var_fixed_h.get()
        save_settings(self.settings)
        try:
            self.cal._display_calendar()
        except Exception:
            pass

    def on_toggle_month_move(self):
        self.cal.allow_month_move = self.var_month_move.get()
        self.settings["month_move"] = self.var_month_move.get()
        save_settings(self.settings)

    def _update_ed_hint(self):
        """종료일이 비어 있고 커서가 없을 때만 흐릿한 12/29 안내 표시"""
        try:
            show = not self.var_enddate.get() and self.focus_get() is not self.ent_enddate
            if show:
                self.lbl_ed_hint.configure(bg=T.get("field", "white"))
                self.lbl_ed_hint.place(x=4, rely=0.5, anchor="w")
            else:
                self.lbl_ed_hint.place_forget()
        except (tk.TclError, KeyError):
            pass

    def _release_enddate_focus(self, event):
        """종료일 밖(빈 공간 포함)을 클릭하면 종료일의 커서 해제"""
        try:
            if event.widget in (self.ent_enddate, self.lbl_ed_hint):
                return
            if self.focus_get() is self.ent_enddate:
                self.focus_set()
            self.after_idle(self._update_ed_hint)
        except (tk.TclError, KeyError):
            pass

    def on_add(self):
        title = self.var_title.get().strip()
        if not title:
            return messagebox.showwarning("입력 오류", "제목을 입력하세요.")
        try:
            start = normalize_time(self.var_time.get())
            self.var_time.set(start)
        except ValueError:
            start = "?"
        try:
            base_date = (getattr(self, "editing_start", None)
                         if self.editing_id is not None else None) or self.cal.get_date()
            end_date = parse_end_date(base_date, self.var_enddate.get())
        except ValueError:
            return messagebox.showwarning(
                "입력 오류", "종료일은 시작 날짜와 같거나 이후의 날짜로 입력하세요. (예: 12/29)")
        if end_date:
            if not self.var_reason.get().strip():
                return messagebox.showwarning("입력 오류", "여러 날 일정은 사유를 입력하세요.")
            start = ""
            self.var_time.set("")
            self.var_end.set("")
        has_time = bool(start)
        if not has_time and not self.var_reason.get().strip():
            return messagebox.showwarning("입력 오류", "사유가 없으면 시간을 입력하세요.")
        try:
            event_dt = dt.datetime.strptime(
                f"{base_date} {start or '00:00'}", FMT)
            end_time = check_end(event_dt, self.var_end.get(), has_time)
        except ValueError:
            return messagebox.showwarning(
                "입력 오류",
                "시간은 HH:MM 형식으로 입력하고, 종료 시간은 시작 시간 이후로 입력하세요.")

        memo = self.var_memo.get().strip()
        reason = self.var_reason.get().strip()
        leave_type = (self.var_leave.get().strip()
                      if report.uses_leave_type(BASE_DIR, reason) else "")
        if report.needs_leave_type(BASE_DIR, reason) and not leave_type:
            return messagebox.showwarning(
                "입력 오류", f"'{reason}'은(는) 차감할 휴가를 '차감 휴가'에서 선택하세요.")
        if self.editing_id is not None:
            update_event(self.editing_id, title, event_dt, memo, has_time, reason, end_time,
                         end_date, leave_type)
            self.end_edit()
        else:
            add_event(title, event_dt, memo, has_time, reason, end_time, end_date, leave_type)
        self.var_leave.set("")
        self.var_enddate.set("")
        self.var_title.set("")
        self.var_memo.set("")
        self.var_reason.set("")
        self.refresh_marks()
        self.refresh_list()

    def on_global_click(self, event):
        """프로그램의 빈 공간을 클릭하면 달력 날짜와 일정 목록의 선택을 모두 해제"""
        try:
            w = event.widget
            if w.winfo_toplevel() is not self:
                return
            if w.winfo_class() not in ("Tk", "TFrame", "Frame", "TLabel", "TLabelframe"):
                return
            p = w
            while p is not None:
                if p is self.cal or p is self.tree:
                    return
                p = p.master
        except Exception:
            return
        self.tree.selection_remove(*self.tree.selection())
        self.cal.clear_selection()
        try:
            if self.focus_get() in self.entries:
                self.focus_set()          # 입력칸 커서 제거
        except (KeyError, tk.TclError):
            pass

    def on_day_click(self, event):
        """달력 날짜를 한 번 클릭하면 입력칸 커서 제거 (더블클릭은 제목으로 이동)"""
        try:
            w = event.widget
            if w.winfo_toplevel() is not self:
                return
            for week in self.cal._calendar:
                for lab in week:
                    if w is lab or w.master is lab:
                        if self.focus_get() in self.entries:
                            self.focus_set()
                        return
        except Exception:
            return

    def on_global_double(self, event):
        """달력 날짜를 더블클릭하면 제목 입력칸으로 커서 이동"""
        try:
            w = event.widget
            if w.winfo_toplevel() is not self:
                return
            for week in self.cal._calendar:
                for lab in week:
                    if w is lab or w.master is lab:
                        if self.panel_visible:
                            self.focus_title_end()
                        else:
                            self.open_quick_add(lab)
                        return
        except Exception:
            return

    def on_field_enter(self, idx):
        """엔터: 제목 → 메모 → 시간 → 알림 순으로 이동 (잠긴 칸은 건너뜀)"""
        for nxt in self.entries[idx + 1:]:
            try:
                if str(nxt.cget("state")) == "disabled":
                    break
                nxt.focus_set()
                nxt.selection_clear()
                nxt.icursor("end")
            except tk.TclError:
                pass
            break
        return "break"

    def on_tree_enter(self, event):
        """일정 목록에서 엔터: 선택(또는 커서가 놓인) 일정 수정"""
        if not self.tree.selection():
            cur = self.tree.focus()
            if cur:
                self.tree.selection_set(cur)
        self.on_edit()
        return "break"

    def on_tree_double_click(self, event):
        """일정 행을 더블클릭하면 '선택 일정 수정'과 같이 수정 모드로 전환"""
        if self.tree.identify_region(event.x, event.y) not in ("cell", "tree"):
            return
        row = self.tree.identify_row(event.y)
        if not row:
            return
        self.tree.selection_set(row)
        self.on_edit()
        return "break"

    def on_edit(self):
        sel = self.tree.selection()
        if not sel:
            return messagebox.showinfo("수정", "수정할 일정을 목록에서 선택하세요.")
        if len(sel) > 1:
            return messagebox.showinfo("수정", "수정은 일정을 한 건만 선택했을 때 가능합니다.")
        eid = int(sel[0])
        with db() as c:
            ev = c.execute("SELECT * FROM events WHERE id=?", (eid,)).fetchone()
        if not ev:
            return
        self.editing_id = eid
        self.editing_start = ev["event_dt"][:10]      # 기간 일정은 중간 날짜에서 수정해도 시작일 유지
        self.var_title.set(ev["title"])
        self.var_memo.set(ev["memo"] or "")
        self.var_reason.set(ev["reason"] or "")
        has_time = bool(ev["alert"]) or ev["event_dt"][11:] != "00:00"
        self.var_time.set(ev["event_dt"][11:] if has_time else "")
        self.var_end.set(ev["end_time"] or "")
        self.var_enddate.set((ev["end_date"] or "")[5:].replace("-", "/"))
        self.var_leave.set(ev["leave_type"] or "")
        self.btn_add.configure(text="수정 저장")
        self.btn_cancel.pack(side="left", padx=2)
        self.focus_title_end()

    def focus_title_end(self):
        """제목 입력칸으로 포커스를 옮기고 커서를 글 맨 끝에 둠"""
        def go():
            try:
                ent = self.entries[0]
                ent.focus_set()
                ent.selection_clear()
                ent.icursor("end")
                ent.xview_moveto(1.0)
            except Exception:
                pass
        go()
        self.after_idle(go)

    def on_cal_selected(self, event=None):
        """수정 중 다른 날짜를 선택하면 수정을 취소하고 입력칸을 초기화"""
        if getattr(self, "editing_id", None) is not None:
            self.end_edit()
        self.refresh_list()

    def end_edit(self):
        self.editing_id = None
        self.editing_start = None
        self.var_title.set("")
        self.var_memo.set("")
        self.var_reason.set("")
        self.var_time.set("")
        self.var_end.set("")
        self.var_enddate.set("")
        self.var_leave.set("")
        self.btn_add.configure(text="등록")
        self.btn_cancel.pack_forget()

    def on_delete(self):
        sel = self.tree.selection()
        if not sel:
            return
        ids = [int(i) for i in sel]
        msg = ("선택한 일정을 삭제할까요?" if len(ids) == 1
               else f"선택한 일정 {len(ids)}건을 모두 삭제할까요?")
        if not messagebox.askyesno("삭제", msg):
            return
        for eid in ids:
            delete_event(eid)
            if self.editing_id == eid:
                self.end_edit()
        self.refresh_marks()
        self.refresh_list()

    def on_delete_all(self):
        """상세 현황에 표시된 모든 일정 삭제"""
        ids = [int(i) for i in self.tree.get_children()]
        if not ids:
            return messagebox.showinfo("전체 삭제", "삭제할 일정이 없습니다.")
        msg = (f"{self.cal.get_date()} 상세 현황의 일정 {len(ids)}건을 모두 삭제할까요?\n"
               "(여러 날 일정은 기간 전체가 삭제됩니다.)")
        if not messagebox.askyesno("전체 삭제", msg, icon="warning"):
            return
        for eid in ids:
            delete_event(eid)
        if self.editing_id in ids:
            self.end_edit()
        self.refresh_marks()
        self.refresh_list()

    def poll_day_rollover(self):
        if self._marked_day != dt.date.today():
            self.refresh_marks()
        self.after(1000, self.poll_day_rollover)
