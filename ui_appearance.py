# -*- coding: utf-8 -*-
"""테마·색상·제목 표시줄·상세 현황 글꼴 설정"""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, colorchooser

from settings_io import save_settings
from ui_theme import (
    ALIGN_KEY,
    ALIGN_KO,
    ARROW_H,
    ARROW_W,
    CHK_SIZE,
    NUM_DEFAULT,
    T,
    THEMES,
    TITLE_GAP,
    TODAY_DEFAULT,
    VALIGN_KEY,
    contrast)
from winapi import set_titlebar_color


class AppearanceMixin:
    """테마·색상·제목 표시줄·상세 현황 글꼴 설정"""

    # ----- 테마 -----
    def apply_theme(self, name, save=True):
        T.clear()
        T.update(THEMES[name])
        self.theme_name = name
        self._apply_custom_colors(name)

        st = ttk.Style(self)
        self.draw_checks()
        self.draw_arrows()
        self.configure(bg=T["bg"])
        st.configure(".", background=T["bg"], foreground=T["fg"],
                     fieldbackground=T["field"], bordercolor=T["border"],
                     lightcolor=T["bg"], darkcolor=T["bg"])
        st.configure("TFrame", background=T["bg"])
        st.configure("TLabel", background=T["bg"], foreground=T["fg"])
        st.configure("TLabelframe", background=T["bg"], bordercolor=T["border"])
        st.configure("TLabelframe.Label", background=T["bg"], foreground=T["fg"])
        st.configure("TButton", background=T["header"], foreground=T["fg"],
                     bordercolor=T["border"], padding=4)
        st.map("TButton", background=[("active", T["accent"])],
               foreground=[("active", T["accent_fg"])])
        st.configure("Compact.TButton", padding=(3, 1))   # 작은 버튼 여백
        st.configure("Slim.TButton", background=T["header"], foreground=T["fg"],
                     bordercolor=T["border"], padding=(2, 0), width=0)
        st.map("Slim.TButton", background=[("active", T["accent"])],
               foreground=[("active", T["accent_fg"])])
        st.configure("TEntry", fieldbackground=T["field"], foreground=T["fg"],
                     insertcolor=T["fg"])
        st.map("TEntry", fieldbackground=[("disabled", T["header"])],
               foreground=[("disabled", T["other"])])
        st.configure("TCombobox", fieldbackground=T["field"], background=T["header"],
                     foreground=T["fg"], arrowcolor=T["fg"], bordercolor=T["border"],
                     insertcolor=self.caret_color(),
                     selectbackground=T["field"], selectforeground=T["fg"])
        st.map("TCombobox",
               fieldbackground=[("readonly", T["field"]), ("disabled", T["header"])],
               foreground=[("disabled", T["other"])],
               selectbackground=[("readonly", T["field"])],
               selectforeground=[("readonly", T["fg"])])
        self.option_add("*TCombobox*Listbox.background", T["panel"])
        self.option_add("*TCombobox*Listbox.foreground", T["fg"])
        self.option_add("*TCombobox*Listbox.selectBackground", T["accent"])
        self.option_add("*TCombobox*Listbox.selectForeground", T["accent_fg"])
        for cb in getattr(self, "entries", [])[2:]:
            try:
                pop = self.tk.eval(f"ttk::combobox::PopdownWindow {cb}")
                self.tk.call(f"{pop}.f.l", "configure", "-background", T["panel"],
                             "-foreground", T["fg"], "-selectbackground", T["accent"],
                             "-selectforeground", T["accent_fg"])
            except tk.TclError:
                pass
        st.configure("TCheckbutton", background=T["bg"], foreground=T["fg"])
        st.map("TCheckbutton", background=[("active", T["bg"])])
        st.configure("V.TCheckbutton", background=T["bg"], foreground=T["fg"])
        st.map("V.TCheckbutton", background=[("active", T["bg"])])
        st.configure("TRadiobutton", background=T["bg"], foreground=T["fg"])
        st.map("TRadiobutton", background=[("active", T["bg"])])
        st.configure("Treeview", background=T["panel"], fieldbackground=T["panel"],
                     foreground=T["fg"], bordercolor=T["border"])
        st.map("Treeview", background=[("selected", T["accent"])],
               foreground=[("selected", T["accent_fg"])])
        st.configure("Treeview.Heading", background=T["header"], foreground=T["fg"])
        st.map("Treeview.Heading",
               background=[("active", T["header"]), ("pressed", T["header"])],
               foreground=[("active", T["fg"]), ("pressed", T["fg"])],
               relief=[("active", "flat"), ("pressed", "flat")])
        if hasattr(self, "tree_lines"):
            self.update_tree_lines()
        self.after_idle(self.apply_titlebar)
        st.configure("TNotebook", background=T["bg"], bordercolor=T["border"])
        st.configure("TNotebook.Tab", background=T["header"], foreground=T["fg"],
                     padding=(10, 4))
        st.map("TNotebook.Tab", background=[("selected", T["accent"])],
               foreground=[("selected", T["accent_fg"])])

        try:
            self.cal.configure(
                background=T["header"], foreground=T["fg"],
                headersbackground=T["header"], headersforeground=T["fg"],
                normalbackground=T["panel"], normalforeground=T["fg"],
                weekendbackground=T["panel"], weekendforeground=T["fg"],
                othermonthbackground=T["bg"], othermonthforeground=T["other"],
                othermonthwebackground=T["bg"], othermonthweforeground=T["other"],
                selectbackground=T["sel_bg"], selectforeground=T["sel_fg"],
                bordercolor=T["border"])
        except Exception:
            pass
        self.cal.title_size = self.settings.get("title_size")
        self.cal.title_gap = self.settings.get("title_gap", TITLE_GAP)
        self.cal.title_pad = self.settings.get("title_pad")
        self.cal.title_pad_bottom = self.settings.get("title_pad_bottom", 0)
        self.cal.title_valign = self.settings.get("title_valign", "top")
        self.cal.num_align = self.settings.get("num_align", "center")
        self.cal.title_align = self.settings.get("title_align", "center")
        self.cal.color_headers()
        sun_fg = T["sun"]
        sat_fg = T["sat"]
        self.cal.tag_config("has", background=T["mark_bg"], foreground=T["mark_fg"])
        self.cal.tag_config("has_sun", background=T["mark_bg"], foreground=sun_fg)
        self.cal.tag_config("has_sat", background=T["mark_bg"], foreground=sat_fg)
        self.cal.tag_config("today", background=T["today"], foreground=T["today_fg"])
        self.refresh_marks()
        try:
            self.cal._display_calendar()
        except Exception:
            pass

        self.apply_detail_style()
        self.apply_box_titles()
        self.apply_duty_fonts()
        self.after_idle(self._update_ed_hint)
        if self.settings_win is not None and self.settings_win.winfo_exists():
            self.settings_win.configure(bg=T["bg"])
            self.refresh_swatches()
        if save:
            self.settings["theme"] = name
            save_settings(self.settings)

    def setup_check_style(self):
        """체크박스 표시를 X 대신 V 체크 이미지로 교체"""
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        self.chk_off = tk.PhotoImage(master=self, width=CHK_SIZE, height=CHK_SIZE)
        self.chk_on = tk.PhotoImage(master=self, width=CHK_SIZE, height=CHK_SIZE)
        try:
            st.element_create("V.indicator", "image", str(self.chk_off),
                              ("selected", str(self.chk_on)), sticky="w")
            st.layout("V.TCheckbutton", [
                ("Checkbutton.padding", {"sticky": "nswe", "children": [
                    ("V.indicator", {"side": "left", "sticky": ""}),
                    ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
                        ("Checkbutton.label", {"sticky": "nswe"})]})]})])
        except tk.TclError:
            pass

    def draw_arrows(self):
        """접기/펴기 화살표를 같은 크기의 삼각형 이미지로 그림"""
        w, h = ARROW_W, ARROW_H
        c = (h - 1) / 2
        for img, right in ((self.arrow_r, True), (self.arrow_l, False)):
            img.blank()
            for y in range(h):
                span = max(1, round(w * (1 - abs(y - c) / (c + 0.5))))
                box = (0, y, span, y + 1) if right else (w - span, y, w, y + 1)
                img.put(T["fg"], to=box)

    def draw_checks(self):
        n = CHK_SIZE
        for img, checked in ((self.chk_off, False), (self.chk_on, True)):
            img.put(T["field"], to=(0, 0, n, n))
            for box in ((0, 0, n, 1), (0, n - 1, n, n), (0, 0, 1, n), (n - 1, 0, n, n)):
                img.put(T["border"], to=box)
            if checked:
                pts = [(4, 8), (5, 9), (6, 10), (7, 11),
                       (8, 10), (9, 9), (10, 8), (11, 7), (12, 6), (13, 5)]
                for x, y in pts:
                    img.put(T["fg"], to=(x, y, x + 1, y + 2))

    def _apply_custom_colors(self, name):
        c = self.settings.get("colors", {})
        T["today"] = c.get("today") or TODAY_DEFAULT.get(name, "#ffd180")
        T["today_fg"] = contrast(T["today"])
        T["sel_bg"] = c.get("selected") or T["accent"]
        T["sel_fg"] = contrast(T["sel_bg"]) if c.get("selected") else T["accent_fg"]
        T["num_bg"] = c.get("daynum") or NUM_DEFAULT.get(name, "#bbdefb")
        T["num_fg"] = contrast(T["num_bg"])
        T["title_fg"] = c.get("title") or ""
        T["weekday_fg"] = c.get("weekday") or ""
        T["event_custom"] = bool(c.get("event"))
        if c.get("event"):
            T["mark_bg"] = c["event"]
            T["mark_fg"] = contrast(c["event"])

    def current_color(self, key):
        return {"event": T["mark_bg"], "today": T["today"],
                "selected": T["sel_bg"], "daynum": T["num_bg"],
                "title": T["title_fg"] or T["fg"],
                "weekday": T["weekday_fg"] or T["fg"]}[key]

    def refresh_swatches(self):
        for key, sw in self.swatches.items():
            try:
                sw.configure(bg=self.current_color(key))
            except tk.TclError:
                pass

    def pick_color(self, key):
        _, hex_value = colorchooser.askcolor(
            initialcolor=self.current_color(key), parent=self.settings_win,
            title="색상 선택")
        if not hex_value:
            return
        self.settings.setdefault("colors", {})[key] = hex_value
        save_settings(self.settings)
        self.apply_theme(self.theme_name, save=False)

    def caret_color(self):
        """입력칸 커서 색: 어두운 입력칸이면 약간 어두운 흰색, 밝은 입력칸이면 글자색"""
        try:
            r, g, b = self.winfo_rgb(T["field"])
            lum = (0.299 * r + 0.587 * g + 0.114 * b) / 65535
        except tk.TclError:
            return T["fg"]
        return "#d9d9d9" if lum < 0.5 else T["fg"]

    def apply_titlebar(self):
        bg = self.settings.get("titlebar_bg")
        fg = self.settings.get("titlebar_fg")
        for w in (self, self.settings_win, getattr(self, "quick_win", None),
                  getattr(self, "duty_win", None)):
            try:
                if w is not None and w.winfo_exists():
                    set_titlebar_color(w, bg, fg)
            except tk.TclError:
                pass

    def refresh_titlebar_swatches(self):
        for key, (sw, dflt) in getattr(self, "tb_swatches", {}).items():
            try:
                sw.configure(bg=self.settings.get(key) or dflt)
            except tk.TclError:
                pass

    def pick_titlebar(self, key):
        cur = self.settings.get(key) or self.tb_swatches[key][1]
        _, hex_value = colorchooser.askcolor(
            initialcolor=cur, parent=self.settings_win, title="색상 선택")
        if not hex_value:
            return
        self.settings[key] = hex_value
        save_settings(self.settings)
        self.refresh_titlebar_swatches()
        self.apply_titlebar()

    def clear_titlebar(self, key):
        self.settings.pop(key, None)
        save_settings(self.settings)
        self.refresh_titlebar_swatches()
        self.apply_titlebar()

    def clear_title_color(self):
        self.settings.get("colors", {}).pop("title", None)
        save_settings(self.settings)
        self.apply_theme(self.theme_name, save=False)

    def on_align(self, key, var):
        self.settings[key] = ALIGN_KEY.get(var.get(), "center")
        save_settings(self.settings)
        self.apply_theme(self.theme_name, save=False)

    def on_title_size(self):
        v = self.var_title_size.get()
        self.settings["title_size"] = int(v) if v.isdigit() else None
        save_settings(self.settings)
        self.apply_theme(self.theme_name, save=False)

    def on_title_gap(self):
        self.settings["title_gap"] = int(self.var_title_gap.get())
        save_settings(self.settings)
        self.apply_theme(self.theme_name, save=False)

    def on_title_layout(self):
        pad = self.var_title_pad.get()
        if pad.isdigit():
            self.settings["title_pad"] = int(pad)
        else:
            self.settings.pop("title_pad", None)
        self.settings["title_pad_bottom"] = int(self.var_title_bottom.get())
        self.settings["title_valign"] = VALIGN_KEY.get(self.var_title_valign.get(), "top")
        save_settings(self.settings)
        self.apply_theme(self.theme_name, save=False)

    def reset_colors(self):
        for k in ("title_pad", "title_pad_bottom", "title_valign"):
            self.settings.pop(k, None)
        self.var_title_pad.set("자동")
        self.var_title_bottom.set("0")
        self.var_title_valign.set("위")
        self.settings.pop("colors", None)
        self.settings.pop("title_gap", None)
        self.var_title_gap.set(str(TITLE_GAP))
        for key, var in self.var_align.items():
            self.settings.pop(key, None)
            var.set(ALIGN_KO["center"])
        self.settings.pop("title_size", None)
        self.var_title_size.set("기본")
        save_settings(self.settings)
        self.apply_theme(self.theme_name, save=False)

    DETAIL_ITEMS = (("head", "머리글 (연번·시간·제목·사유·메모)"), ("body", "목록 내용"))

    def apply_detail_style(self):
        """상세 현황 목록의 머리글/내용 글꼴 크기·굵기·색상 적용"""
        try:
            st = ttk.Style(self)
            base = tkfont.nametofont("TkDefaultFont")
            self._detail_fonts = getattr(self, "_detail_fonts", {})
            for key, style in (("head", "Treeview.Heading"), ("body", "Treeview")):
                size = int(self.settings.get(f"detail_{key}_size") or abs(int(base.cget("size"))))
                bold = bool(self.settings.get(f"detail_{key}_bold", False))
                f = tkfont.Font(family=base.cget("family"), size=size,
                                weight="bold" if bold else "normal")
                self._detail_fonts[key] = f
                st.configure(style, font=f)
                color = self.settings.get(f"detail_{key}_color")
                if color:
                    st.configure(style, foreground=color)
            st.configure("Treeview",
                         rowheight=self._detail_fonts["body"].metrics("linespace") + 6)
            self.after_idle(self.update_tree_lines)
        except (tk.TclError, ValueError, AttributeError):
            pass

    BOX_ITEMS = (("detail", "상세 현황", "detail_box"), ("form", "일정 추가", "form"),
                 ("duty", "금일 근무자 현황", "duty_box"))

    def apply_box_titles(self):
        """상세 현황 / 일정 추가 / 금일 근무 현황 박스 제목의 글꼴 크기·굵기·색상 적용"""
        try:
            st = ttk.Style(self)
            base = tkfont.nametofont("TkDefaultFont")
            self._box_fonts = getattr(self, "_box_fonts", {})
            for key, _, attr in self.BOX_ITEMS:
                size = int(self.settings.get(f"box_{key}_size") or abs(int(base.cget("size"))))
                bold = bool(self.settings.get(f"box_{key}_bold", False))
                f = tkfont.Font(family=base.cget("family"), size=size,
                                weight="bold" if bold else "normal")
                self._box_fonts[key] = f
                sty = f"{key.capitalize()}Box.TLabelframe"
                st.configure(sty + ".Label", font=f)
                color = self.settings.get(f"box_{key}_color")
                if color:
                    st.configure(sty + ".Label", foreground=color)
                getattr(self, attr).configure(style=sty)
        except (tk.TclError, ValueError, AttributeError):
            pass

    def set_box(self, key, field, value):
        self.settings[f"box_{key}_{field}"] = value
        save_settings(self.settings)
        if field == "color" and not value:
            self.apply_theme(self.theme_name, save=False)
        else:
            self.apply_box_titles()
        self.refresh_box_swatches()

    def refresh_box_swatches(self):
        for key, sw in getattr(self, "box_swatches", {}).items():
            try:
                sw.configure(bg=self.settings.get(f"box_{key}_color") or T["fg"])
            except tk.TclError:
                pass

    def pick_box_color(self, key):
        cur = self.settings.get(f"box_{key}_color") or T["fg"]
        _, hex_value = colorchooser.askcolor(initialcolor=cur, parent=self.settings_win,
                                             title="색상 선택")
        if hex_value:
            self.set_box(key, "color", hex_value)

    def set_detail(self, key, field, value):
        self.settings[f"detail_{key}_{field}"] = value
        save_settings(self.settings)
        if field == "color" and not value:
            self.apply_theme(self.theme_name, save=False)
        else:
            self.apply_detail_style()
        self.refresh_detail_swatches()

    def refresh_detail_swatches(self):
        for key, sw in getattr(self, "detail_swatches", {}).items():
            try:
                sw.configure(bg=self.settings.get(f"detail_{key}_color") or T["fg"])
            except tk.TclError:
                pass

    def pick_detail_color(self, key):
        cur = self.settings.get(f"detail_{key}_color") or T["fg"]
        _, hex_value = colorchooser.askcolor(initialcolor=cur, parent=self.settings_win,
                                             title="색상 선택")
        if hex_value:
            self.set_detail(key, "color", hex_value)
