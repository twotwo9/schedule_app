# -*- coding: utf-8 -*-
"""금일 근무자 현황 패널과 인원별 상태 설정 창"""
import datetime as dt
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, colorchooser

import duty
from db import events_covering
from settings_io import (
    DEFAULT_STATUS,
    STATUS_PATH,
    load_list as _load_list,
    load_reason_rules,
    load_roster,
    save_settings)
from timeutil import normalize_time
from ui_theme import T
from ui_widgets import base_size


class DutyMixin:
    """금일 근무자 현황 패널과 인원별 상태 설정 창"""

    @staticmethod
    def duty_status_list():
        items = _load_list(
            STATUS_PATH, DEFAULT_STATUS,
            "# 인원별 상태 목록 - 한 줄에 하나씩 입력 ('출근'은 일정과 관계없이 근무자 처리, "
            "'오전'이 들어간 항목은 오후 출근, '오후'가 들어간 항목은 오후 조퇴로 계산)")
        return ["(자동)"] + items

    def duty_overrides(self):
        """오늘 날짜의 인원별 수동 상태 {이름: 상태} (지난 날짜 기록은 정리)"""
        today = dt.date.today().strftime("%Y-%m-%d")
        data = self.settings.get("duty_overrides", {})
        if not isinstance(data, dict):
            data = {}
        if set(data) - {today}:
            data = {today: data.get(today, {})}
            self.settings["duty_overrides"] = data
            save_settings(self.settings)
        return today, dict(data.get(today, {}))

    def duty_state(self):
        """(오늘, 재적 명단, 근무자, 휴가자 {이름: 상태}) - 계산은 duty.py"""
        roster = load_roster()
        today, ov = self.duty_overrides()
        st = duty.compute_duty_state(today, roster, ov, events_covering(today),
                                     dict(load_reason_rules()))
        self._pm = (st.pm_in, st.pm_out, st.pm_work)
        self._pm_man = st.pm_man
        self._multi = st.multi
        self._pm_t = st.pm_t
        self._pm_in_t = st.pm_in_t
        self._ev = (st.ev_in, st.ev_out)
        return today, roster, st.work, st.leave, st.other

    @staticmethod
    def day_part(r):
        return duty.day_part(r)

    def duty_switch_time(self):
        try:
            return normalize_time(self.settings.get("duty_switch", "12:00")) or "12:00"
        except ValueError:
            return "12:00"

    def update_duty(self):
        """변경 시간 전: 오전 근무자 / 이후: 오후 근무자 명단 표시"""
        try:
            today, roster, work, leave, other = self.duty_state()
            st = duty.DutyState(
                today=today, roster=roster, work=work, leave=leave, other=other,
                pm_in=self._pm[0], pm_out=self._pm[1], pm_work=self._pm[2],
                pm_man=self._pm_man, pm_t=self._pm_t, multi=getattr(self, "_multi", {}),
                pm_in_t=getattr(self, "_pm_in_t", {}),
                ev_in=self._ev[0], ev_out=self._ev[1])
            _, ov = self.duty_overrides()
            v = duty.build_view(st, ov, dt.datetime.now().strftime("%H:%M"),
                                self.duty_switch_time())
            self.duty_box.configure(
                text=(f"금일 근무자 현황 ({today})  재적 {len(roster)}명"
                      f" · 휴가 {v.n_leave}명 · 기타 {v.n_other}명"))
            self._set_wrapped(self.lbl_work, f"{v.cur} 근무 {v.n_work}명:", v.names)
            self._set_wrapped(self.lbl_pm_in, f"오전 부재 {len(v.pm_in_items)}명:", v.pm_in_items)
            self._set_wrapped(self.lbl_pm_out, f"오후 부재 {len(v.pm_out_items)}명:",
                              v.pm_out_items)
            self._set_wrapped(self.lbl_manual, "기타 인원:", v.manual_items)
        except (tk.TclError, AttributeError):
            pass

    DUTY_FONT_ITEMS = (("work", "근무 N명 (오전/오후 근무)"), ("pin", "오전 부재"),
                       ("pout", "오후 부재"), ("man", "기타 인원"))

    DUTY_PARTS = (("head", "머릿말"), ("body", "이름"))

    def _make_duty_text(self, parent):
        """머릿말과 이름의 글꼴을 따로 지정하기 위한 읽기 전용 Text (직접 줄바꿈 계산)"""
        t = tk.Text(parent, width=1, height=1, wrap="none", bd=0, highlightthickness=0,
                    padx=0, pady=0, cursor="arrow", takefocus=0, state="disabled")
        t.bind("<Configure>", self._on_duty_resize)
        return t

    def _on_duty_resize(self, e):
        last = getattr(self, "_duty_last_w", {})
        if last.get(e.widget) != e.width:
            last[e.widget] = e.width
            self._duty_last_w = last
            self._render_wrapped(e.widget)

    def apply_duty_fonts(self):
        """근무자 현황 4개 항목의 머릿말/이름 글꼴 크기·굵기·색상 적용"""
        try:
            base = tkfont.nametofont("TkDefaultFont")
            try:
                bg = ttk.Style(self).lookup("TLabelframe", "background") or T["bg"]
            except tk.TclError:
                bg = T["bg"]
            self._duty_fonts = getattr(self, "_duty_fonts", {})
            for key, _ in self.DUTY_FONT_ITEMS:
                w = self.duty_labels[key]
                w.configure(bg=bg, fg=T["fg"])
                for part, _n in self.DUTY_PARTS:
                    kp = f"{key}_{part}"
                    size = int(self.settings.get(f"duty_{kp}_size")
                               or self.settings.get(f"duty_{key}_size")
                               or abs(int(base.cget("size"))))
                    bold = bool(self.settings.get(f"duty_{kp}_bold",
                                                  self.settings.get(f"duty_{key}_bold", False)))
                    f = tkfont.Font(family=base.cget("family"), size=size,
                                    weight="bold" if bold else "normal")
                    self._duty_fonts[(key, part)] = f
                    color = (self.settings.get(f"duty_{kp}_color")
                             or self.settings.get(f"duty_{key}_color") or T["fg"])
                    w.tag_configure(part, font=f, foreground=color)
                if key == "man":        # 기간 휴가자(예: 홍길동(연차휴가)) 전용 글꼴
                    bsz = int(self.settings.get("duty_man_body_size") or base_size(base))
                    sz = int(self.settings.get("duty_man_multi_size") or bsz)
                    bd = bool(self.settings.get("duty_man_multi_bold",
                                                self.settings.get("duty_man_body_bold", False)))
                    fm = tkfont.Font(family=base.cget("family"), size=sz,
                                     weight="bold" if bd else "normal")
                    self._duty_fonts[("man", "multi")] = fm
                    cm = (self.settings.get("duty_man_multi_color")
                          or self.settings.get("duty_man_body_color") or T["fg"])
                    w.tag_configure("multi", font=fm, foreground=cm)
                big = max((f for (k, _p), f in self._duty_fonts.items() if k == key),
                          key=lambda f: f.metrics("linespace"))
                w.configure(font=big, spacing1=1, spacing3=2)
                self._render_wrapped(w)
        except (tk.TclError, ValueError, AttributeError):
            pass

    def set_duty_font(self, kp, field, value):
        self.settings[f"duty_{kp}_{field}"] = value
        save_settings(self.settings)
        self.apply_duty_fonts()
        self.refresh_duty_swatches()

    def refresh_duty_swatches(self):
        try:
            self.duty_multi_sw.configure(
                bg=self.settings.get("duty_man_multi_color")
                or self.settings.get("duty_man_body_color") or T["fg"])
        except (tk.TclError, AttributeError):
            pass
        for kp, sw in getattr(self, "duty_swatches", {}).items():
            try:
                sw.configure(bg=self.settings.get(f"duty_{kp}_color")
                             or self.settings.get(f"duty_{kp.rsplit('_', 1)[0]}_color") or T["fg"])
            except tk.TclError:
                pass

    def pick_duty_color(self, kp):
        cur = (self.settings.get(f"duty_{kp}_color")
               or (self.settings.get("duty_man_body_color") if kp == "man_multi" else None)
               or T["fg"])
        par = self.duty_win if kp == "man_multi" else self.settings_win
        _, hex_value = colorchooser.askcolor(initialcolor=cur, parent=par, title="색상 선택")
        if hex_value:
            self.set_duty_font(kp, "color", hex_value)

    def _set_wrapped(self, widget, prefix, items):
        """머릿말(head)과 이름(body)을 한 줄로 이어 쓰되, 항목 단위로만 줄바꿈"""
        self._wrap_specs[widget] = (prefix, items)
        self._render_wrapped(widget)

    def _render_wrapped(self, widget):
        spec = self._wrap_specs.get(widget)
        if not spec:
            return
        key = next((k for k, v in self.duty_labels.items() if v is widget), None)
        fonts = getattr(self, "_duty_fonts", {})
        hf, bf = fonts.get((key, "head")), fonts.get((key, "body"))
        if hf is None or bf is None:
            return
        prefix, items = spec
        ww = widget.winfo_width()
        width = ww - 8 if ww > 40 else 300
        lines = [[(prefix + " ", "head")]]
        cur = hf.measure(prefix + " ")
        if not items:
            lines[0].append(("없음", "body"))
        sp = bf.measure(" ")
        for i, it in enumerate(items):
            it, tg = it if isinstance(it, tuple) else (it, "body")
            fnt = fonts.get((key, tg)) or bf
            piece = it + ("," if i < len(items) - 1 else "")
            pw = fnt.measure(piece)
            if cur > 0 and cur + pw > width and len(lines[-1]) > 1:
                lines.append([])
                cur = 0
            lines[-1].append((piece + " ", tg))
            cur += pw + fnt.measure(" ")
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        for n, segs in enumerate(lines):
            if n:
                widget.insert("end", "\n")
            for m, (text, tag) in enumerate(segs):
                widget.insert("end", text.rstrip() if m == len(segs) - 1 else text, tag)
        widget.configure(state="disabled", height=len(lines))

    def open_duty_settings(self):
        """인원별 오늘 상태 설정(병가, 장례, 결혼, 육아휴가 등 범례에 없는 상황)"""
        old = getattr(self, "duty_win", None)
        if old is not None and old.winfo_exists():
            old.lift()
            return
        today, roster, work, leave, other = self.duty_state()
        _, ov = self.duty_overrides()
        win = self.duty_win = tk.Toplevel(self)
        win.withdraw()
        win.title(f"인원별 상태 설정 ({today})")
        win.configure(bg=T["bg"])
        win.transient(self)
        ttk.Label(win, text="일정에 사유가 있으면 자동으로 휴가 처리됩니다. 그 밖의 상황은 "
                            "직접 고르거나 입력하세요.\n'출근'을 고르면 일정과 관계없이 근무자로 처리합니다. "
                            "(오늘 하루만 적용)\n상태 목록 파일: " + f"{STATUS_PATH} (항목 {len(self.duty_status_list()) - 1}개)", justify="left").grid(
            row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(10, 6))
        vars_ = {}
        half = (len(roster) + 1) // 2
        for i, name in enumerate(roster):
            col, row = divmod(i, half)
            f = ttk.Frame(win)
            f.grid(row=row + 1, column=col, sticky="w", padx=10, pady=2)
            ttk.Label(f, text=name, width=7).pack(side="left")
            v = tk.StringVar(value=ov.get(name, "(자동)"))
            vars_[name] = v
            cbx = ttk.Combobox(f, textvariable=v, values=self.duty_status_list(), width=14,
                           height=20)
            cbx.configure(postcommand=lambda c=cbx: c.configure(values=self.duty_status_list()))
            cbx.pack(side="left")
            if name in leave and ov.get(name, "(자동)") == "(자동)":
                ttk.Label(f, text=f"일정: {leave[name]}").pack(side="left", padx=6)

        def save():
            res = {}
            for n, v in vars_.items():
                st = v.get().strip()
                if st and st != "(자동)":
                    res[n] = st
            self.settings["duty_overrides"] = {today: res}
            save_settings(self.settings)
            self.update_duty()
            win.destroy()

        fm = ttk.LabelFrame(win, text="기간 휴가자 표시 글꼴 (기타 인원 줄의 예: 홍길동(12/22~12/24))")
        fm.grid(row=half + 2, column=0, columnspan=2, sticky="ew", padx=10, pady=(10, 0))
        ttk.Label(fm, text="크기").pack(side="left", padx=(8, 0), pady=6)
        base_sz = abs(int(tkfont.nametofont("TkDefaultFont").cget("size")))
        v_sz = tk.StringVar(value=str(self.settings.get("duty_man_multi_size")
                                      or self.settings.get("duty_man_body_size") or base_sz))

        def on_msize(v=v_sz):
            try:
                n = max(7, min(24, int(v.get())))
            except ValueError:
                return
            self.set_duty_font("man_multi", "size", n)
        sp = ttk.Spinbox(fm, from_=7, to=24, width=4, textvariable=v_sz, command=on_msize)
        sp.pack(side="left", padx=(4, 10))
        sp.bind("<Return>", lambda e: on_msize())
        sp.bind("<FocusOut>", lambda e: on_msize())
        v_b = tk.BooleanVar(value=bool(self.settings.get(
            "duty_man_multi_bold", self.settings.get("duty_man_body_bold", False))))
        ttk.Checkbutton(fm, text="굵게", style="V.TCheckbutton", variable=v_b,
                        command=lambda: self.set_duty_font("man_multi", "bold", v_b.get())
                        ).pack(side="left", padx=(0, 10))
        self.duty_multi_sw = tk.Label(fm, width=4, relief="solid", bd=1)
        self.duty_multi_sw.pack(side="left", padx=4)
        ttk.Button(fm, text="색상", width=5,
                   command=lambda: self.pick_duty_color("man_multi")).pack(side="left")
        ttk.Button(fm, text="기본", width=5,
                   command=lambda: self.set_duty_font("man_multi", "color", "")).pack(
            side="left", padx=(4, 8))
        self.refresh_duty_swatches()
        bar = ttk.Frame(win)
        bar.grid(row=half + 3, column=0, columnspan=2, pady=10)
        ttk.Button(bar, text="저장", command=save).pack(side="left", padx=4)
        ttk.Button(bar, text="닫기", command=win.destroy).pack(side="left", padx=4)
        win.update_idletasks()
        self.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        x = self.winfo_x() + (self.winfo_width() - w) // 2
        y = self.winfo_y() + (self.winfo_height() - h) // 2
        x = max(0, min(x, self.winfo_screenwidth() - w))
        y = max(0, min(y, self.winfo_screenheight() - h))
        win.geometry(f"{w}x{h}+{x}+{y}")
        win.update_idletasks()
        self.apply_titlebar()       # 화면에 보이기 전에 제목 표시줄 색 적용
        win.deiconify()
        win.after(30, self.apply_titlebar)

    def _duty_loop(self):
        self.update_duty()
        self.after(60000, self._duty_loop)
