# -*- coding: utf-8 -*-
"""창 위치·크기 고정, 최상단, 전체기능 비활성 처리"""
import tkinter as tk
from tkinter import messagebox

from settings_io import save_settings
from winapi import install_freeze_hook, set_frame_locked


class WindowMixin:
    """창 위치·크기 고정, 최상단, 전체기능 비활성 처리"""

    def apply_window_fix(self, force=True):
        """변경된 항목만 적용 (이미 같은 상태면 건드리지 않아 깜박임 방지)"""
        topmost = bool(self.settings.get("main_topmost", False))
        lock = bool(self.settings.get("main_lock_size", False))
        last = getattr(self, "_fix_state", (None, None))
        try:
            if force or last[0] != topmost:
                if topmost != bool(self.attributes("-topmost")):
                    self.attributes("-topmost", topmost)
            if force or last[1] != lock:
                if lock:
                    self.update_idletasks()
                    set_frame_locked(self, True)
                    self.update_idletasks()
                    w, h = self.winfo_width(), self.winfo_height()
                    if w < 200 or h < 200:
                        self.after(300, lambda: self.apply_window_fix(force=True))
                    else:
                        self.minsize(w, h)
                        self.maxsize(w, h)
                else:
                    set_frame_locked(self, False)
                    self.minsize(1, 1)
                    self.maxsize(self.winfo_screenwidth() * 2, self.winfo_screenheight() * 2)
        except tk.TclError:
            pass
        self._fix_state = (topmost, lock)
        sw = self.settings_win
        try:
            if sw is not None and sw.winfo_exists():
                sw.attributes("-topmost", topmost)
                sw.lift()
        except tk.TclError:
            pass

    def on_toggle_fix(self):
        self.settings["main_topmost"] = self.var_topmost.get()
        self.settings["main_lock_size"] = self.var_lock_size.get()
        save_settings(self.settings)
        self.cal.suspend_resize = True      # 창 속성 변경 중 달력 재그리기 중단
        self.apply_window_fix(force=False)
        self.after(300, self._end_fix_redraw)

    def _end_fix_redraw(self):
        self.cal.suspend_resize = False
        w, h = self.cal.winfo_width(), self.cal.winfo_height()
        if abs(w - self.cal._last_w) >= 8 or abs(h - self.cal._last_h) >= 8:
            self.cal._last_w, self.cal._last_h = w, h
            self.cal._redraw_after_resize()

    def restore_geometry(self):
        """저장된 창 위치/크기로 시작 (화면 밖이면 화면 안으로 보정)"""
        g = self.settings.get("win_geom")
        if not g:
            return
        try:
            w, h = int(g["w"]), int(g["h"])
            x, y = int(g["x"]), int(g["y"])
            x = max(0, min(x, self.winfo_screenwidth() - 100))
            y = max(0, min(y, self.winfo_screenheight() - 100))
            self.geometry(f"{w}x{h}+{x}+{y}")
        except (KeyError, ValueError, TypeError, tk.TclError):
            pass

    def _setup_lockdown(self):
        """전체기능 비활성: 켜져 있는 동안 모든 마우스/키 입력과 창 닫기를 차단"""
        def block(ev):
            return "break" if self.var_pos_lock.get() else None
        for seq in ("<Button>", "<ButtonRelease>", "<Double-Button>", "<Triple-Button>",
                    "<Key>", "<KeyRelease>", "<MouseWheel>", "<B1-Motion>",
                    "<Motion>", "<Enter>", "<Leave>"):
            self.bind_class("Lockdown", seq, block)
        self.protocol("WM_DELETE_WINDOW", self._on_main_close)
        self._lock_tag_loop()

    def _on_main_close(self):
        if self.var_pos_lock.get():
            return
        self.destroy()

    def _tag_lockdown(self, w):
        try:
            if w is not self.chk_lock and w is not self.btn_panel:
                tags = w.bindtags()
                if "Lockdown" not in tags:
                    w.bindtags(("Lockdown",) + tuple(tags))
            for c in w.winfo_children():
                self._tag_lockdown(c)
        except tk.TclError:
            pass

    def _lock_tag_loop(self):
        if self.var_pos_lock.get():
            self._tag_lockdown(self)
        self.after(200, self._lock_tag_loop)

    def on_toggle_pos_lock(self, save=True):
        locked = self.var_pos_lock.get()
        if locked:
            self._tag_lockdown(self)
            try:
                self.focus_set()
            except tk.TclError:
                pass
        self.btn_save_pos.configure(state="disabled" if locked else "normal")
        if save:
            self.settings["pos_btn_lock"] = locked
            save_settings(self.settings)

    def save_window_pos(self):
        self.update_idletasks()
        if self.state() != "normal":
            return messagebox.showinfo("창 위치 저장", "창을 일반 크기로 돌린 뒤 저장하세요.")
        if not messagebox.askyesno("창 위치 저장", "현재 창 위치와 크기를 저장할까요?\n"
                                   "다음 실행부터 이 위치에서 시작합니다.",
                                   parent=self):
            return
        self.settings["win_geom"] = {"x": self.winfo_x(), "y": self.winfo_y(),
                                     "w": self.winfo_width(), "h": self.winfo_height()}
        save_settings(self.settings)
        messagebox.showinfo("창 위치 저장", "저장했습니다.", parent=self)

    def apply_freeze(self):
        """화면 동결: 저장 위치로 이동한 뒤 이동/크기 조절/최대화를 막음"""
        install_freeze_hook(self, lambda: bool(self.settings.get("frozen", False)))
        if not self.settings.get("frozen", False):
            return
        try:
            if self.state() != "normal":
                self.state("normal")
            if not self.settings.get("win_geom"):
                self.update_idletasks()
                self.settings["win_geom"] = {
                    "x": self.winfo_x(), "y": self.winfo_y(),
                    "w": self.winfo_width(), "h": self.winfo_height()}
                save_settings(self.settings)
            self.restore_geometry()
        except tk.TclError:
            pass

    def on_toggle_freeze(self):
        self.settings["frozen"] = self.var_frozen.get()
        save_settings(self.settings)
        self.cal.suspend_resize = True
        self.apply_freeze()
        self.after(300, self._end_fix_redraw)
