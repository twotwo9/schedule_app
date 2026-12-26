# -*- coding: utf-8 -*-
"""설정 창과 엑셀 내보내기 버튼"""
import os
import subprocess
import datetime as dt
import tkinter as tk
from detail_settings import build_detail_table_settings
import tkinter.font as tkfont
from tkinter import ttk, messagebox, filedialog

import report
from db import DB_PATH, db, set_leave_type
from holidays_kr import holiday_name
from settings_io import (
    BASE_DIR,
    HOLIDAYS_EXTRA_PATH,
    REASONS_PATH,
    ROSTER_PATH,
    SETTINGS_PATH,
    STATUS_PATH,
    TITLES_PATH,
    load_reason_rules,
    load_roster,
    save_settings)
from timeutil import TIME_VALUES, normalize_time
from ui_theme import ALIGN_KO, COLOR_ITEMS, T, THEMES, TITLE_GAP, VALIGN_KO
from ui_widgets import ScrollFrame, setup_time_combo
from winapi import set_titlebar_color


def _win_titlebar(win):
    # 제목 표시줄 색을 메인 화면과 같게 (win_titlebar.py가 없으면 건너뜀)
    try:
        import win_titlebar
        win_titlebar.apply_soon(win)
    except ImportError:
        pass


class SettingsMixin:
    """설정 창과 엑셀 내보내기 버튼"""

    # ----- 설정 창 -----
    def open_settings(self):
        if self.settings_win is not None and self.settings_win.winfo_exists():
            self.settings_win.lift()
            return
        win = tk.Toplevel(self)
        _win_titlebar(win)
        win.withdraw()
        win.attributes("-alpha", 0.0)
        win.title("설정")
        self.update_idletasks()
        w, h = 460, 600
        x = self.winfo_rootx() + (self.winfo_width() - w) // 2
        y = self.winfo_rooty() + (self.winfo_height() - h) // 2
        x = max(0, min(x, self.winfo_screenwidth() - w))
        y = max(0, min(y, self.winfo_screenheight() - h))
        win.geometry(f"{w}x{h}+{x}+{y}")
        win.configure(bg=T["bg"])
        win.transient(self)
        self.settings_win = win

        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=8, pady=8)

        sf_view = ScrollFrame(nb)
        nb.add(sf_view, text="화면 설정")
        tab_view = sf_view.inner
        ttk.Label(tab_view, text="화면 테마 (선택 즉시 적용·저장)").pack(anchor="w", pady=(0, 8))
        self.var_theme = tk.StringVar(value=self.theme_name)
        for name, th in THEMES.items():
            row = ttk.Frame(tab_view)
            row.pack(fill="x", pady=2)
            ttk.Radiobutton(row, text=name, value=name, variable=self.var_theme,
                            command=lambda: self.apply_theme(self.var_theme.get())
                            ).pack(side="left")
            for key in ("bg", "panel", "accent", "sun", "sat"):
                tk.Label(row, bg=th[key], width=2, relief="solid", bd=1).pack(
                    side="right", padx=1)

        box_fix = ttk.LabelFrame(tab_view, text="메인 화면 고정", padding=8)
        box_fix.pack(fill="x", pady=(14, 0))
        ttk.Checkbutton(box_fix, text="창 크기 고정 (마우스로 크기 조절 금지)",
                        style="V.TCheckbutton", variable=self.var_lock_size,
                        command=self.on_toggle_fix).pack(anchor="w", pady=2)

        box_tb = ttk.LabelFrame(tab_view, text="창 제목 표시줄 색상 (Windows 11 이상)",
                                padding=8)
        box_tb.pack(fill="x", pady=(14, 0))
        self.tb_swatches = {}
        for key, label, dflt in (("titlebar_fg", "제목 표시줄 글자색", "#000000"),
                                 ("titlebar_bg", "제목 표시줄 배경색", "#ffffff")):
            row = ttk.Frame(box_tb)
            row.pack(fill="x", pady=3)
            ttk.Label(row, text=label, width=20).pack(side="left")
            sw = tk.Label(row, width=6, relief="solid", bd=1)
            sw.pack(side="left", padx=6)
            self.tb_swatches[key] = (sw, dflt)
            ttk.Button(row, text="변경",
                       command=lambda k=key: self.pick_titlebar(k)).pack(side="left")
            ttk.Button(row, text="기본", width=5,
                       command=lambda k=key: self.clear_titlebar(k)).pack(
                side="left", padx=(4, 0))
        self.refresh_titlebar_swatches()

        box_etc = ttk.LabelFrame(tab_view, text="기타", padding=8)
        box_etc.pack(fill="x", pady=(14, 0))
        ttk.Checkbutton(box_etc, text="월 이동 (이전/다음 달 날짜 클릭 시 해당 월로 이동)",
                        style="V.TCheckbutton", variable=self.var_month_move,
                        command=self.on_toggle_month_move).pack(anchor="w", pady=2)

        box_det = ttk.LabelFrame(tab_view, text="상세 현황 글꼴 (변경 즉시 적용·저장)", padding=8)
        box_det.pack(fill="x", pady=(14, 0))
        self.detail_swatches = {}
        for key, label in self.DETAIL_ITEMS:
            ttk.Label(box_det, text=label).pack(anchor="w", pady=(4, 0))
            row = ttk.Frame(box_det)
            row.pack(fill="x", pady=(2, 4))
            ttk.Label(row, text="크기").pack(side="left")
            base_sz = abs(int(tkfont.nametofont("TkDefaultFont").cget("size")))
            v_sz = tk.StringVar(value=str(self.settings.get(f"detail_{key}_size") or base_sz))

            def on_size(k=key, v=v_sz):
                try:
                    n = max(7, min(24, int(v.get())))
                except ValueError:
                    return
                self.set_detail(k, "size", n)
            sp = ttk.Spinbox(row, from_=7, to=24, width=4, textvariable=v_sz, command=on_size)
            sp.pack(side="left", padx=(4, 10))
            sp.bind("<Return>", lambda e, f=on_size: f())
            sp.bind("<FocusOut>", lambda e, f=on_size: f())
            v_b = tk.BooleanVar(value=bool(self.settings.get(f"detail_{key}_bold", False)))
            ttk.Checkbutton(row, text="굵게", style="V.TCheckbutton", variable=v_b,
                            command=lambda k=key, v=v_b: self.set_detail(k, "bold", v.get())
                            ).pack(side="left", padx=(0, 10))
            sw = tk.Label(row, width=4, relief="solid", bd=1)
            sw.pack(side="left", padx=4)
            self.detail_swatches[key] = sw
            ttk.Button(row, text="색상", width=5,
                       command=lambda k=key: self.pick_detail_color(k)).pack(side="left")
            ttk.Button(row, text="기본", width=5,
                       command=lambda k=key: self.set_detail(k, "color", "")).pack(
                side="left", padx=(4, 0))
        self.refresh_detail_swatches()

        build_detail_table_settings(self, tab_view)     # 상세 현황 표 설정

        box_bt = ttk.LabelFrame(tab_view, text="박스 제목 글꼴 (변경 즉시 적용·저장)", padding=8)
        box_bt.pack(fill="x", pady=(14, 0))
        self.box_swatches = {}
        for key, label, _attr in self.BOX_ITEMS:
            ttk.Label(box_bt, text=label).pack(anchor="w", pady=(4, 0))
            row = ttk.Frame(box_bt)
            row.pack(fill="x", pady=(2, 4))
            ttk.Label(row, text="크기").pack(side="left")
            base_sz = abs(int(tkfont.nametofont("TkDefaultFont").cget("size")))
            v_sz = tk.StringVar(value=str(self.settings.get(f"box_{key}_size") or base_sz))

            def on_size(k=key, v=v_sz):
                try:
                    n = max(7, min(24, int(v.get())))
                except ValueError:
                    return
                self.set_box(k, "size", n)
            sp = ttk.Spinbox(row, from_=7, to=24, width=4, textvariable=v_sz, command=on_size)
            sp.pack(side="left", padx=(4, 10))
            sp.bind("<Return>", lambda e, f=on_size: f())
            sp.bind("<FocusOut>", lambda e, f=on_size: f())
            v_b = tk.BooleanVar(value=bool(self.settings.get(f"box_{key}_bold", False)))
            ttk.Checkbutton(row, text="굵게", style="V.TCheckbutton", variable=v_b,
                            command=lambda k=key, v=v_b: self.set_box(k, "bold", v.get())
                            ).pack(side="left", padx=(0, 10))
            sw = tk.Label(row, width=4, relief="solid", bd=1)
            sw.pack(side="left", padx=4)
            self.box_swatches[key] = sw
            ttk.Button(row, text="색상", width=5,
                       command=lambda k=key: self.pick_box_color(k)).pack(side="left")
            ttk.Button(row, text="기본", width=5,
                       command=lambda k=key: self.set_box(k, "color", "")).pack(
                side="left", padx=(4, 0))
        self.refresh_box_swatches()

        sf_cal = ScrollFrame(nb)
        nb.add(sf_cal, text="달력 설정")
        tab_cal = sf_cal.inner

        box_color = ttk.LabelFrame(tab_cal, text="색상 (변경 즉시 적용·저장)", padding=8)
        box_color.pack(fill="x")
        self.swatches = {}
        for key, label in COLOR_ITEMS:
            if key == "title":
                continue
            row = ttk.Frame(box_color)
            row.pack(fill="x", pady=3)
            ttk.Label(row, text=label, width=24).pack(side="left")
            sw = tk.Label(row, width=6, relief="solid", bd=1)
            sw.pack(side="left", padx=6)
            self.swatches[key] = sw
            ttk.Button(row, text="변경",
                       command=lambda k=key: self.pick_color(k)).pack(side="left")

        box_title = ttk.LabelFrame(tab_cal, text="제목 표시", padding=8)
        box_title.pack(fill="x", pady=(10, 0))
        trow = ttk.Frame(box_title)
        trow.pack(fill="x", pady=3)
        ttk.Label(trow, text="달력 칸 제목 글자색", width=24).pack(side="left")
        tsw = tk.Label(trow, width=6, relief="solid", bd=1)
        tsw.pack(side="left", padx=6)
        self.swatches["title"] = tsw
        ttk.Button(trow, text="변경",
                   command=lambda: self.pick_color("title")).pack(side="left")
        ttk.Button(trow, text="기본", width=5,
                   command=self.clear_title_color).pack(side="left", padx=(4, 0))
        size_row = ttk.Frame(box_title)
        size_row.pack(fill="x", pady=3)
        ttk.Label(size_row, text="달력 칸 제목 글자 크기", width=24).pack(side="left")
        self.var_title_size = tk.StringVar(
            value=str(self.settings.get("title_size") or "기본"))
        size_cb = ttk.Combobox(size_row, textvariable=self.var_title_size, width=8,
                               state="readonly",
                               values=["기본"] + [str(v) for v in range(7, 15)])
        size_cb.pack(side="left", padx=6)
        size_cb.bind("<<ComboboxSelected>>", lambda e: self.on_title_size())
        gap_row = ttk.Frame(box_title)
        gap_row.pack(fill="x", pady=3)
        ttk.Label(gap_row, text="날짜와 제목 사이 간격(px)", width=24).pack(side="left")
        self.var_title_gap = tk.StringVar(
            value=str(self.settings.get("title_gap", TITLE_GAP)))
        gap_cb = ttk.Combobox(gap_row, textvariable=self.var_title_gap, width=8,
                              state="readonly",
                              values=["0", "2", "4", "6", "8", "10", "12", "16", "20", "24"])
        gap_cb.pack(side="left", padx=6)
        gap_cb.bind("<<ComboboxSelected>>", lambda e: self.on_title_gap())

        nums = [str(v) for v in range(0, 21)]
        pad_row = ttk.Frame(box_title)
        pad_row.pack(fill="x", pady=3)
        ttk.Label(pad_row, text="제목 좌우 여백(px)", width=24).pack(side="left")
        self.var_title_pad = tk.StringVar(
            value=str(self.settings["title_pad"]) if self.settings.get("title_pad") is not None
            else "자동")
        pad_cb = ttk.Combobox(pad_row, textvariable=self.var_title_pad, width=8,
                              state="readonly", values=["자동"] + nums)
        pad_cb.pack(side="left", padx=6)
        pad_cb.bind("<<ComboboxSelected>>", lambda e: self.on_title_layout())
        bot_row = ttk.Frame(box_title)
        bot_row.pack(fill="x", pady=3)
        ttk.Label(bot_row, text="제목 아래쪽 여백(px)", width=24).pack(side="left")
        self.var_title_bottom = tk.StringVar(
            value=str(self.settings.get("title_pad_bottom", 0)))
        bot_cb = ttk.Combobox(bot_row, textvariable=self.var_title_bottom, width=8,
                              state="readonly", values=nums)
        bot_cb.pack(side="left", padx=6)
        bot_cb.bind("<<ComboboxSelected>>", lambda e: self.on_title_layout())
        va_row = ttk.Frame(box_title)
        va_row.pack(fill="x", pady=3)
        ttk.Label(va_row, text="제목 세로 위치", width=24).pack(side="left")
        self.var_title_valign = tk.StringVar(
            value=VALIGN_KO.get(self.settings.get("title_valign", "top"), "위"))
        va_cb = ttk.Combobox(va_row, textvariable=self.var_title_valign, width=8,
                             state="readonly", values=list(VALIGN_KO.values()))
        va_cb.pack(side="left", padx=6)
        va_cb.bind("<<ComboboxSelected>>", lambda e: self.on_title_layout())

        box_align = ttk.LabelFrame(tab_cal, text="글자 정렬", padding=8)
        box_align.pack(fill="x", pady=(10, 0))
        self.var_align = {}
        for key, label in (("num_align", "날짜 숫자 정렬"), ("title_align", "제목 정렬")):
            row = ttk.Frame(box_align)
            row.pack(fill="x", pady=3)
            ttk.Label(row, text=label, width=24).pack(side="left")
            var = tk.StringVar(value=ALIGN_KO.get(self.settings.get(key, "center"), "가운데"))
            self.var_align[key] = var
            cb = ttk.Combobox(row, textvariable=var, width=8, state="readonly",
                              values=list(ALIGN_KO.values()))
            cb.pack(side="left", padx=6)
            cb.bind("<<ComboboxSelected>>",
                    lambda e, k=key, v=var: self.on_align(k, v))

        box_hol = ttk.LabelFrame(tab_cal, text="국경일 표시", padding=10)
        box_hol.pack(fill="x", pady=(12, 0))
        self.var_holidays = tk.BooleanVar(value=self.cal.show_holidays)
        ttk.Checkbutton(box_hol, text="달력에 국경일·공휴일 표시 (날짜 빨간색, 이름은 상세 현황 제목에)",
                        style="V.TCheckbutton", variable=self.var_holidays,
                        command=self.on_toggle_holidays).pack(anchor="w")

        box_rows = ttk.LabelFrame(tab_cal, text="상세 현황 창 크기", padding=10)
        box_rows.pack(fill="x", pady=(12, 0))
        rrow = ttk.Frame(box_rows)
        rrow.pack(fill="x", pady=3)
        ttk.Label(rrow, text="표시 칸 수(줄)", width=24).pack(side="left")
        self.var_detail_rows = tk.StringVar(value=str(self.settings.get("detail_rows", 10)))
        rows_cb = ttk.Combobox(rrow, textvariable=self.var_detail_rows, width=8,
                               state="readonly", values=[str(v) for v in range(3, 31)])
        rows_cb.pack(side="left", padx=6)
        rows_cb.bind("<<ComboboxSelected>>", lambda e: self.on_detail_rows())
        ttk.Label(rrow, text="(기본 10칸)").pack(side="left")

        for _b in (box_rows, box_align, box_hol):      # 상단 순서: 창 크기, 글자 정렬, 국경일
            _b.pack_configure(before=box_color, pady=(0, 10))

        ttk.Button(tab_cal, text="기본값으로 되돌리기",
                   command=self.reset_colors).pack(anchor="w", pady=(12, 0))
        self.refresh_swatches()

        tab_duty = ttk.Frame(nb, padding=12)
        nb.add(tab_duty, text="근무자 설정")
        box_sw = ttk.LabelFrame(tab_duty, text="근무자 명단 변경 시간", padding=10)
        box_sw.pack(fill="x")
        ttk.Label(box_sw, justify="left", wraplength=340,
                  text="이 시간 전에는 오전 근무자, 이 시간부터는 오후 근무자 명단이 "
                       "표시됩니다. (기본 12:00)").pack(anchor="w", pady=(0, 8))
        row_sw = ttk.Frame(box_sw)
        row_sw.pack(anchor="w")
        v_sw = tk.StringVar(value=self.duty_switch_time())
        cb_sw = ttk.Combobox(row_sw, textvariable=v_sw, values=TIME_VALUES, width=9, height=12)
        cb_sw.pack(side="left")
        setup_time_combo(cb_sw, v_sw)

        def apply_switch(val=None):
            try:
                t = normalize_time(v_sw.get if val is None else val)
            except ValueError:
                t = ""
            if not t:
                return messagebox.showwarning("입력 오류", "시간을 00:00~23:59 형식으로 입력하세요.",
                                              parent=self.settings_win)
            v_sw.set(t)
            self.settings["duty_switch"] = t
            save_settings(self.settings)
            self.update_duty()

        ttk.Button(row_sw, text="적용", command=lambda: apply_switch(v_sw.get())).pack(
            side="left", padx=(8, 4))
        ttk.Button(row_sw, text="기본(12:00)", command=lambda: apply_switch("12:00")).pack(
            side="left")
        cb_sw.bind("<Return>", lambda e: apply_switch(v_sw.get()))

        box_df = ttk.LabelFrame(tab_duty, text="근무자 현황 글꼴 (변경 즉시 적용·저장)", padding=10)
        box_df.pack(fill="x", pady=(14, 0))
        self.duty_swatches = {}
        base_sz = abs(int(tkfont.nametofont("TkDefaultFont").cget("size")))
        for key, label in self.DUTY_FONT_ITEMS:
            ttk.Label(box_df, text=label).pack(anchor="w", pady=(6, 0))
            for part, pname in self.DUTY_PARTS:
                kp = f"{key}_{part}"
                row = ttk.Frame(box_df)
                row.pack(fill="x", pady=(1, 1))
                ttk.Label(row, text=pname, width=6).pack(side="left", padx=(12, 0))
                v_sz = tk.StringVar(value=str(
                    self.settings.get(f"duty_{kp}_size")
                    or self.settings.get(f"duty_{key}_size") or base_sz))

                def on_size(k=kp, v=v_sz):
                    try:
                        n = max(7, min(24, int(v.get())))
                    except ValueError:
                        return
                    self.set_duty_font(k, "size", n)
                sp = ttk.Spinbox(row, from_=7, to=24, width=4, textvariable=v_sz,
                                 command=on_size)
                sp.pack(side="left", padx=(4, 8))
                sp.bind("<Return>", lambda e, f=on_size: f())
                sp.bind("<FocusOut>", lambda e, f=on_size: f())
                v_b = tk.BooleanVar(value=bool(self.settings.get(
                    f"duty_{kp}_bold", self.settings.get(f"duty_{key}_bold", False))))
                ttk.Checkbutton(row, text="굵게", style="V.TCheckbutton", variable=v_b,
                                command=lambda k=kp, v=v_b: self.set_duty_font(k, "bold", v.get())
                                ).pack(side="left", padx=(0, 8))
                sw = tk.Label(row, width=4, relief="solid", bd=1)
                sw.pack(side="left", padx=4)
                self.duty_swatches[kp] = sw
                ttk.Button(row, text="색상", width=5,
                           command=lambda k=kp: self.pick_duty_color(k)).pack(side="left")
                ttk.Button(row, text="기본", width=5,
                           command=lambda k=kp: self.set_duty_font(k, "color", "")).pack(
                    side="left", padx=(4, 0))
        self.refresh_duty_swatches()

        box_rep = ttk.LabelFrame(tab_duty, text="휴가 통계 엑셀 저장", padding=10)
        box_rep.pack(fill="x", pady=(14, 0), after=box_sw)
        row_rep = ttk.Frame(box_rep)
        row_rep.pack(fill="x")
        ttk.Label(row_rep, text="연도").pack(side="left")
        self.var_report_year = tk.StringVar(value=str(dt.date.today().year))
        ttk.Spinbox(row_rep, from_=2000, to=2100, width=6,
                    textvariable=self.var_report_year).pack(side="left", padx=6)
        ttk.Button(row_rep, text="엑셀로 저장",
                   command=lambda: self.export_leave_report(win)).pack(side="left", padx=6)
        ttk.Label(box_rep, justify="left", wraplength=340,
                  text="연차·특별휴가 등 8개 항목 사용일수를 사람별·월별·날짜별로 저장합니다. "
                       "반가·조퇴는 저장할 때 차감할 휴가를 고르는 창이 뜹니다. "
                       "부여 일수는 leave_quota.txt, 반가·조퇴 설정은 leave_categories.txt "
                       "(프로그램 폴더)에서 고칩니다.").pack(anchor="w", pady=(6, 0))

        tab_info = ttk.Frame(nb, padding=12)
        nb.add(tab_info, text="정보")
        ttk.Label(tab_info, text=f"DB 파일:\n{DB_PATH}", wraplength=320, justify="left").pack(
            anchor="w", pady=6)
        ttk.Label(tab_info, text=f"설정 파일:\n{SETTINGS_PATH}", wraplength=320,
                  justify="left").pack(anchor="w", pady=6)
        for title, path in (("사유 목록 파일", REASONS_PATH),
                            ("제목 목록 파일", TITLES_PATH), ("재적 명단 파일", ROSTER_PATH),
                            ("근무자 상태 목록 파일", STATUS_PATH),
                            ("추가 공휴일 파일", HOLIDAYS_EXTRA_PATH)):
            row = ttk.Frame(tab_info)
            row.pack(fill="x", pady=6)
            ttk.Label(row, text=f"{title}:\n{path}", wraplength=270, justify="left").pack(
                side="left", fill="x", expand=True)
            ttk.Button(row, text="파일 열기", width=10,
                       command=lambda p=path: self.open_in_notepad(p)).pack(
                side="right", padx=(6, 0))

        ttk.Button(win, text="닫기", command=win.destroy).pack(pady=(0, 8))

        win.update_idletasks()
        need = max(sf_view.inner.winfo_reqheight(), sf_cal.inner.winfo_reqheight()) + 120
        w = 480
        h = max(600, min(need, self.winfo_screenheight() - 120))
        x = self.winfo_rootx() + (self.winfo_width() - w) // 2
        y = self.winfo_rooty() + (self.winfo_height() - h) // 2
        x = max(0, min(x, self.winfo_screenwidth() - w))
        y = max(0, min(y, self.winfo_screenheight() - h - 60))
        win.geometry(f"{w}x{h}+{x}+{y}")
        win.minsize(380, 320)
        win.update_idletasks()
        win.attributes("-topmost", bool(self.settings.get("main_topmost", False)))
        win.deiconify()
        win.lift()
        set_titlebar_color(win, self.settings.get("titlebar_bg"),
                           self.settings.get("titlebar_fg"))
        win.update()
        win.attributes("-alpha", 1.0)

    def on_detail_rows(self):
        try:
            self.settings["detail_rows"] = int(self.var_detail_rows.get())
        except ValueError:
            return
        save_settings(self.settings)
        self.apply_detail_rows()

    def open_in_notepad(self, path):
        if path == HOLIDAYS_EXTRA_PATH and not os.path.exists(path):
            try:
                with open(path, "w", encoding="utf-8-sig") as f:
                    f.write("# 추가 공휴일 - 한 줄에 하나씩 '날짜, 이름' 형식으로 입력 (예: 2026-06-03, 지방선거일)\n"
                            "# 임시공휴일·선거일처럼 프로그램이 미리 알 수 없는 날을 추가합니다.\n"
                            "# 저장 후 달력의 달을 다시 넘기면 반영됩니다.\n")
            except OSError as e:
                return messagebox.showerror("파일 만들기 실패", str(e))
        if not os.path.exists(path):
            return messagebox.showinfo("파일 없음", f"아직 만들어지지 않은 파일입니다.\n{path}")
        try:
            subprocess.Popen(["notepad.exe", path])
        except OSError:
            try:
                os.startfile(path)
            except Exception as e:
                messagebox.showerror("열기 실패", str(e))

    def _ask_leave_types(self, parent, items):
        """차감 휴가가 정해지지 않은 반가·조퇴 일정에 대해 항목을 고르는 창. 계속하면 True"""
        win = tk.Toplevel(parent)
        _win_titlebar(win)
        win.title("차감 휴가 지정")
        win.configure(bg=T["bg"])
        win.transient(parent)
        win.geometry("540x420")
        ttk.Label(win, justify="left", wraplength=500,
                  text=f"차감 휴가가 정해지지 않은 반가·조퇴 {len(items)}건입니다. 차감할 휴가를 "
                       "고르세요. 고르지 않으면 '미분류'로 집계됩니다.").pack(
            anchor="w", padx=12, pady=(10, 4))
        sf = ScrollFrame(win, padding=6)
        sf.pack(fill="both", expand=True, padx=8)
        choices = {}
        for eid, d, title, reason in items:
            row = ttk.Frame(sf.inner)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=f"{d[5:].replace('-', '/')}  {title} ({reason})",
                      width=34).pack(side="left")
            v = tk.StringVar()
            ttk.Combobox(row, textvariable=v, values=[""] + report.ITEMS, state="readonly",
                         width=10, height=10).pack(side="left", padx=6)
            choices[eid] = v
        result = {"go": False}

        def apply_and_go():
            for eid, v in choices.items():
                if v.get():
                    set_leave_type(eid, v.get())
            result["go"] = True
            win.destroy()

        def skip():
            result["go"] = True
            win.destroy()

        bt = ttk.Frame(win)
        bt.pack(pady=8)
        ttk.Button(bt, text="적용 후 저장", command=apply_and_go).pack(side="left", padx=4)
        ttk.Button(bt, text="건너뛰고 저장", command=skip).pack(side="left", padx=4)
        ttk.Button(bt, text="취소", command=win.destroy).pack(side="left", padx=4)
        win.grab_set()
        parent.wait_window(win)
        return result["go"]

    def export_leave_report(self, parent):
        """휴가 통계를 엑셀 파일로 저장 (집계는 report.py)"""
        try:
            year = int(self.var_report_year.get())
        except ValueError:
            return messagebox.showwarning("입력 오류", "연도를 숫자로 입력하세요.", parent=parent)
        try:
            with db() as c:
                events = c.execute("SELECT * FROM events ORDER BY event_dt, id").fetchall()
            items = report.list_needing_type(
                year, events, load_roster(), dict(load_reason_rules()), holiday_name, BASE_DIR)
        except Exception as e:
            return messagebox.showerror("저장 실패", str(e), parent=parent)
        if items and not self._ask_leave_types(parent, items):
            return
        path = filedialog.asksaveasfilename(
            parent=parent, title="휴가 통계 저장", initialdir=BASE_DIR,
            initialfile=f"leave_stats_{year}.xlsx", defaultextension=".xlsx",
            filetypes=[("Excel 파일", "*.xlsx")])
        if not path:
            return
        try:
            with db() as c:
                events = c.execute("SELECT * FROM events ORDER BY event_dt, id").fetchall()
            _, info = report.export_leave_report(
                path, year, events, load_roster(), dict(load_reason_rules()), holiday_name,
                BASE_DIR)
        except PermissionError:
            return messagebox.showerror(
                "저장 실패", "파일이 엑셀에서 열려 있습니다. 닫은 뒤 다시 저장하세요.", parent=parent)
        except Exception as e:
            return messagebox.showerror("저장 실패", str(e), parent=parent)
        note = ""
        if info["unclassified"] or info["dup"] or info["noname"]:
            note = (f"\n\n점검 시트 확인: 미분류 {info['unclassified']}건, 중복 제외 {info['dup']}건, "
                    f"이름 없음 {info['noname']}건")
        messagebox.showinfo("저장 완료", f"저장했습니다.\n{path}{note}", parent=parent)
