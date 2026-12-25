# -*- coding: utf-8 -*-
"""공용 위젯(스크롤 프레임, 시간 콤보)"""
import tkinter as tk
from tkinter import ttk

from timeutil import TIME_VALUES, normalize_time
from ui_theme import T


def base_size(base):
    return abs(int(base.cget("size")))


def setup_time_combo(cb, var):
    """시간 콤보박스: 목록을 열면 09:00이 맨 위(값이 있으면 그 값), 포커스를 잃으면 1430 → 14:30 보정"""
    def scroll():
        try:
            pd = cb.tk.call("ttk::combobox::PopdownWindow", str(cb))
            cur = var.get().strip()
            idx = TIME_VALUES.index(cur) if cur in TIME_VALUES else TIME_VALUES.index("09:00")
            cb.tk.call(f"{pd}.f.l", "yview", idx)
        except (tk.TclError, ValueError):
            pass

    def fix(_e=None):
        try:
            var.set(normalize_time(var.get()))
        except ValueError:
            pass

    cb.configure(postcommand=lambda: cb.after(30, scroll))
    cb.bind("<FocusOut>", fix, add="+")


def make_time_row(parent, row, v_start, v_end):
    """'시간  [시작] ~ [종료]' 한 줄 (~ 양쪽 간격 동일)"""
    ttk.Label(parent, text="시간").grid(row=row, column=0, sticky="w", padx=4, pady=2)
    fr = ttk.Frame(parent)
    fr.grid(row=row, column=1, columnspan=3, sticky="w", padx=4, pady=2)
    a = ttk.Combobox(fr, textvariable=v_start, values=TIME_VALUES, width=9, height=12)
    a.pack(side="left")
    ttk.Label(fr, text="~").pack(side="left", padx=10)
    b = ttk.Combobox(fr, textvariable=v_end, values=TIME_VALUES, width=9, height=12)
    b.pack(side="left")
    ttk.Button(fr, style="Compact.TButton", text="시간 지우기",
               command=lambda: (v_start.set(""), v_end.set(""))).pack(side="left", padx=(10, 0))
    setup_time_combo(a, v_start)
    setup_time_combo(b, v_end)
    return a, b


class ScrollFrame(ttk.Frame):
    """세로 스크롤이 되는 프레임 (내용이 창보다 클 때만 스크롤바 표시). 내용은 .inner에 배치"""

    def __init__(self, parent, padding=12):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas, padding=padding)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner.bind("<Configure>", self._on_inner)
        self.canvas.bind("<Configure>", self._on_canvas)
        self.bind_all("<MouseWheel>", self._on_wheel, add="+")
        self._sync_bg()

    def _sync_bg(self):
        try:
            self.canvas.configure(bg=ttk.Style().lookup("TFrame", "background") or T["bg"])
        except tk.TclError:
            pass

    def _on_inner(self, _e=None):
        self._sync_bg()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas(self, e):
        self.canvas.itemconfigure(self._win, width=e.width)

    def _on_scroll(self, lo, hi):
        if float(lo) <= 0.0 and float(hi) >= 1.0:
            self.vsb.pack_forget()
        elif not self.vsb.winfo_ismapped():
            self.vsb.pack(side="right", fill="y")
        self.vsb.set(lo, hi)

    def _on_wheel(self, e):
        try:
            if not self.winfo_exists() or not self.vsb.winfo_ismapped():
                return
            w = self.winfo_containing(e.x_root, e.y_root)
            while w is not None and w is not self:
                w = w.master
            if w is self:
                self.canvas.yview_scroll(-int(e.delta / 120) or (-1 if e.delta > 0 else 1),
                                         "units")
        except (tk.TclError, KeyError):
            pass
