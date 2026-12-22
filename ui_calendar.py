# -*- coding: utf-8 -*-
"""달력 위젯(일요일 시작, 일/토 색상, 일정 제목 표시)"""
import tkinter as tk
import tkinter.font as tkfont

from tkcalendar import Calendar

from holidays_kr import holiday_name
from ui_theme import (
    ANCHOR_MID,
    ANCHOR_TOP,
    ANCHOR_V,
    CELL_WIDTH,
    FIXED_LINES,
    MONTH_LABEL_WIDTH_EN,
    MONTH_LABEL_WIDTH_KO,
    T,
    TITLE_CHARS,
    TITLE_GAP)


class _FakeEvent:
    def __init__(self, widget):
        self.widget = widget


class WeekendCalendar(Calendar):
    allow_month_move = True
    show_titles = True
    show_time = True
    fixed_height = False
    sel_hidden = False
    suspend_resize = False
    titles = {}
    title_size = None
    num_align = "center"
    title_align = "center"
    title_gap = TITLE_GAP
    title_pad = None          # 좌우 여백(px), None이면 자동
    title_pad_bottom = 0      # 아래쪽 여백(px)
    title_valign = "top"      # top / middle / bottom
    _label_day = {}
    _badges = {}
    _titled = set()
    _tf = None
    _tf_size = None
    _last_w = 0
    _last_h = 0
    _resize_job = None
    _w0 = None
    _a0 = None
    _p0 = None
    _f0 = None
    marks = {}
    _other_label = None
    _other_saved = ("", "")

    def _display_selection(self):
        if self.sel_hidden:
            return
        super()._display_selection()

    def clear_selection(self):
        """달력의 선택 표시만 지움 (등록 대상 날짜는 내부적으로 유지)"""
        self._remove_selection()
        self.sel_hidden = True

    def _day_of(self, label):
        if label in self._titled:
            return self._label_day[label]
        first = str(label.cget("text")).split("\n")[0].strip()
        if first.isdigit():
            return int(first)
        day = self._label_day.get(label)
        if day is None:
            raise ValueError("no day")
        return day

    def _get_badge(self, label):
        badge = self._badges.get(label)
        if badge is None:
            badge = tk.Label(label, bd=0, padx=0, pady=0, highlightthickness=0)
            badge.bind("<Button-1>", lambda e, lab=label: self._on_click(_FakeEvent(lab)))
            self._badges[label] = badge
        return badge

    def _title_font_obj(self):
        size = self.title_size
        if not size:
            return None
        if self._tf is None or self._tf_size != size:
            base = tkfont.nametofont("TkDefaultFont")
            self._tf = tkfont.Font(self, family=base.actual("family"), size=size)
            self._tf_size = size
        return self._tf

    def _fixed_lines(self, badge_h, tl_h):
        """세로 크기 유지 모드: 현재 칸 높이에 들어갈 수 있는 제목 줄 수 계산"""
        try:
            first = self._calendar[0][0]
            master = first.master
            area = master.winfo_height() - first.winfo_y()
            if area < 60:
                return FIXED_LINES
            cell_h = area / len(self._calendar)
            n = int((cell_h - badge_h - self.title_gap - self.title_pad_bottom - 4) // tl_h)
            return max(2, min(12, n))
        except Exception:
            return FIXED_LINES

    def _paint_titles(self):
        """제목이 있는 날: 숫자는 맨 위 띠(별도 배경색), 제목은 간격을 두고 그 아래에 표시"""
        first = self._calendar[0][0]
        if self._w0 is None:
            self._w0 = first.cget("width")
            self._a0 = first.cget("anchor")
            self._p0 = first.cget("padding")
            self._f0 = first.cget("font")
        self._titled.clear()
        badge_h = tkfont.nametofont("TkDefaultFont").metrics("linespace")
        tfont = self._title_font_obj()
        max_chars = self._title_chars()
        self._cell_px = self._cell_width_px()
        self._fit_font = tfont or tkfont.nametofont("TkDefaultFont")
        fixed = self.fixed_height and self.show_titles
        tl_h = (tfont or tkfont.nametofont("TkDefaultFont")).metrics("linespace")
        nlines = self._fixed_lines(badge_h, tl_h) if fixed else FIXED_LINES
        fixed_total = badge_h + self.title_gap + self.title_pad_bottom + nlines * tl_h
        for week in self._calendar:
            for col, label in enumerate(week):
                try:
                    day = self._day_of(label)
                except (ValueError, tk.TclError):
                    continue
                self._label_day[label] = day
                badge = self._badges.get(label)
                if not self.show_titles:
                    px = 0 if self.num_align == "center" else 4
                    label.configure(
                        text=str(day), width=self._w0, justify=self.num_align,
                        anchor=(self._a0 if self.num_align == "center"
                                else ANCHOR_MID[self.num_align]),
                        padding=((px, 0, px, 0) if px else self._p0), font=self._f0)
                    if badge is not None:
                        badge.place_forget()
                    continue
                off = self._month_offset(label, day)
                year, month = self._date.year, self._date.month + off
                if month == 0:
                    year, month = year - 1, 12
                elif month == 13:
                    year, month = year + 1, 1
                names = []
                try:
                    names = self.titles.get(self.date(year, month, day), [])
                except ValueError:
                    pass
                if names:
                    pxa = self._fit_px_args(self._title_pad())
                    lines = []
                    for t, rs, tm in names:
                        if rs and tm:       # 사유+시간 (시간 표시 체크로 제어)
                            if not self.show_time:
                                lines.append(self._fit_line(t, rs, max_chars, pxa))
                            elif getattr(self, "panel_open", True):
                                lines.append(self._fit_line(t, rs, max_chars, pxa))
                                lines.append(self._fit_line(f"({tm})", "", max_chars, pxa))
                            else:           # 슬라이드 창이 닫히면 한 줄: 제목 사유 (시간)
                                lines.append(self._fit_line(t, f"{rs} ({tm})", max_chars, pxa))
                        else:               # 사유만, 시간만(제목 뒤), 또는 제목만
                            lines.append(self._fit_line(t, rs or tm, max_chars, pxa))
                    if fixed:
                        if len(lines) > nlines:
                            extra = len(lines) - (nlines - 1)
                            lines = lines[:nlines - 1] + [f"… 외 {extra}건"]
                        lines += [" "] * (nlines - len(lines))
                    shown = "\n".join(lines)
                    self._titled.add(label)
                    tx = self._title_pad()
                    label.configure(text=shown, width=CELL_WIDTH,
                                    justify=self.title_align,
                                    anchor=ANCHOR_V[self.title_valign][self.title_align],
                                    font=tfont or self._f0,
                                    padding=(tx, badge_h + self.title_gap, tx, self.title_pad_bottom))
                    badge = self._get_badge(label)
                    num_fg = (T["sun"] if col == 0 else T["sat"] if col == 6
                              else (T.get("weekday_fg") or T.get("num_fg", "#000000")))
                    badge.configure(text=str(day), bg=T.get("num_bg", "#bbdefb"),
                                    fg=num_fg,
                                    anchor=ANCHOR_MID[self.num_align],
                                    padx=0 if self.num_align == "center" else 4)
                    badge.place(x=0, y=0, relwidth=1)
                    badge.lift()
                else:
                    nx = 0 if self.num_align == "center" else 4
                    if fixed:
                        label.configure(text=str(day), width=CELL_WIDTH,
                                        justify=self.num_align,
                                        anchor=ANCHOR_TOP[self.num_align],
                                        padding=(nx, 0, nx, max(0, fixed_total - badge_h)),
                                        font=self._f0)
                    else:
                        label.configure(text=f"{day}\n ", width=CELL_WIDTH,
                                        justify=self.num_align,
                                        anchor=ANCHOR_TOP[self.num_align],
                                        padding=((nx, 0, nx, 0) if nx else self._p0),
                                        font=self._f0)
                    if badge is not None:
                        badge.place_forget()

    def _paint_day_colors(self):
        """이번 달 날짜 숫자 색: 일=빨강, 토=초록, 평일=설정색(없으면 기본 글자색).
        오늘 날짜도 같은 규칙을 따라 숫자 색이 바뀌지 않음"""
        weekday = T.get("weekday_fg")
        for week in self._calendar:
            for col, label in enumerate(week):
                try:
                    if str(label.cget("style")).startswith("sel"):
                        continue
                    day = self._day_of(label)
                    if self._month_offset(label, day) != 0:
                        continue
                    d = self.date(self._date.year, self._date.month, day)
                except (ValueError, tk.TclError):
                    continue
                if getattr(self, "show_holidays", True) and holiday_name(d):
                    label.configure(foreground=T["sun"])      # 공휴일은 일요일과 같은 색
                    continue
                if col == 0:
                    fg = T["sun"]
                elif col == 6:
                    fg = T["sat"]
                elif weekday:
                    fg = weekday
                elif self.marks.get(d) == "today":
                    fg = T["fg"]
                else:
                    continue
                label.configure(foreground=fg)

    def _apply_title_color(self):
        fg = T.get("title_fg")
        if not fg:
            return
        for label in self._titled:
            try:
                if str(label.cget("style")).startswith("sel"):
                    continue
                label.configure(foreground=fg)
            except tk.TclError:
                pass

    def _unbind_hover(self):
        for week in self._calendar:
            for label in week:
                for ev in ("<Enter>", "<Leave>", "<Motion>"):
                    try:
                        label.unbind(ev)
                    except tk.TclError:
                        pass

    def _month_offset(self, label, day):
        """다른 달 칸이면 이전(-1)/다음(+1), 현재 달이면 0 (이벤트 태그와 무관한 위치 기준)"""
        if label in self._calendar[0] and day > 7:
            return -1
        if any(label in week for week in self._calendar[4:]) and day < 15:
            return 1
        return 0

    def _in_view(self, d):
        return (d.year, d.month) == (self._date.year, self._date.month)

    @staticmethod
    def _mark_colors(tag):
        if tag == "today":
            return T["today"], T["today_fg"]
        if tag == "has":
            fg = T["mark_fg"]
        else:
            fg = T["sun"] if tag == "has_sun" else T["sat"]
        return T["mark_bg"], fg

    def _paint_other_marks(self):
        """이전/다음 달 칸(흐린 날짜)에도 일정·오늘 색을 직접 칠함"""
        for week in self._calendar:
            for label in week:
                try:
                    day = self._day_of(label)
                except (ValueError, tk.TclError):
                    continue
                off = self._month_offset(label, day)
                if off == 0:
                    continue
                year, month = self._date.year, self._date.month + off
                if month == 0:
                    year, month = year - 1, 12
                elif month == 13:
                    year, month = year + 1, 1
                try:
                    d_other = self.date(year, month, day)
                    tag = self.marks.get(d_other)
                except ValueError:
                    continue
                if (not tag and getattr(self, "show_holidays", True)
                        and holiday_name(d_other)):
                    label.configure(foreground=T["sun_l"])
                    continue
                if tag == "today":
                    label.configure(background=T["today"])   # 숫자 색은 바꾸지 않음
                elif tag:
                    bg, fg = self._mark_colors(tag)
                    label.configure(background=bg, foreground=fg)

    def _unhighlight_other(self):
        if self._other_label is not None:
            try:
                self._other_label.configure(foreground=self._other_saved[0],
                                            background=self._other_saved[1])
            except Exception:
                pass
            self._other_label = None

    def _highlight_other_selection(self):
        self._unhighlight_other()
        sd = self._sel_date
        if sd is None or self._in_view(sd) or "sel_bg" not in T:
            return
        before = (sd.year, sd.month) < (self._date.year, self._date.month)
        rows = self._calendar[:1] if before else self._calendar[4:]
        for week in rows:
            for label in week:
                try:
                    if self._day_of(label) == sd.day and \
                            self._month_offset(label, sd.day) == (-1 if before else 1):
                        self._other_label = label
                        self._other_saved = (str(label.cget("foreground")),
                                             str(label.cget("background")))
                        label.configure(foreground=T["sel_fg"], background=T["sel_bg"])
                        return
                except (ValueError, tk.TclError):
                    continue

    def _remove_selection(self):
        sd = self._sel_date
        if sd is not None and not self._in_view(sd):
            self._unhighlight_other()
            return
        super()._remove_selection()

    def _display_selection(self):
        sd = self._sel_date
        if sd is not None and not self._in_view(sd):
            self._highlight_other_selection()
            return
        super()._display_selection()

    def _on_click(self, event):
        """월 이동 켜짐: 다른 달 날짜 클릭 시 그 달로 이동 / 꺼짐: 달은 그대로, 날짜만 선택"""
        label = event.widget
        self.sel_hidden = False
        try:
            if "disabled" in label.state():
                return
            day = self._day_of(label)
        except (ValueError, tk.TclError):
            return
        off = self._month_offset(label, day)
        if off == 0:
            if not self.show_titles:
                return super()._on_click(event)
            self._remove_selection()
            self._sel_date = self.date(self._date.year, self._date.month, day)
            self._display_selection()
            self.event_generate("<<CalendarSelected>>")
            return
        if self.allow_month_move:
            (self._prev_month if off < 0 else self._next_month)()
            year, month = self._date.year, self._date.month
        else:
            year, month = self._date.year, self._date.month + off
            if month == 0:
                year, month = year - 1, 12
            elif month == 13:
                year, month = year + 1, 1
        self._remove_selection()
        self._sel_date = self.date(year, month, day)
        self._display_selection()
        self.event_generate("<<CalendarSelected>>")

    def stretch_cells(self):
        """날짜 칸이 달력 크기에 맞춰 같이 늘어나고 줄어들도록 설정"""
        try:
            labels = [lab for week in self._calendar for lab in week]
            master = labels[0].master
            for c in {int(lab.grid_info()["column"]) for lab in labels}:
                master.columnconfigure(c, weight=1, uniform="days")
            for r in {int(lab.grid_info()["row"]) for lab in labels}:
                master.rowconfigure(r, weight=1)
            for lab in labels:
                lab.grid_configure(sticky="nsew")
        except Exception:
            pass
        self.bind("<Configure>", self._on_resize, add="+")

    def _on_resize(self, event):
        if event.widget is not self or self.suspend_resize:
            return
        dw = abs(event.width - self._last_w) >= 8
        dh = self.fixed_height and abs(event.height - self._last_h) >= 8
        if not (dw or dh):
            return
        self._last_w = event.width
        self._last_h = event.height
        if self._resize_job is not None:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(60, self._redraw_after_resize)

    def _redraw_after_resize(self):
        self._resize_job = None
        try:
            self._display_calendar()
        except Exception:
            pass

    def _title_pad(self):
        if self.title_pad is not None:
            return self.title_pad
        return 0 if self.title_align == "center" else 4

    def _cell_width_px(self):
        """달력 날짜 칸의 실제 가로 폭(px). 아직 배치 전이면 0"""
        try:
            self.update_idletasks()
            w = max(l.winfo_width() for l in self._calendar[0])
            return w if w > 30 else 0
        except Exception:
            return 0

    def _fit_px_args(self, pad):
        if not getattr(self, "_cell_px", 0):
            return None
        return (self._fit_font, self._cell_px - 2 * pad - 4)

    @staticmethod
    def _fit_line(title, suffix, max_chars, px=None):
        """제목 + 한 칸 띄우고 (사유, 없으면 시작~끝 시간). 길면 제목만 줄이고 뒷부분은 유지.
        px=(폰트, 사용 가능 폭)이면 실제 글자 폭으로 계산해 칸을 최대한 채움"""
        if px:
            font, avail = px
            full = f"{title} {suffix}" if suffix else title
            if font.measure(full) <= avail:
                return full
            tail = f" {suffix}" if suffix else ""
            for n in range(len(title) - 1, 0, -1):
                cand = title[:n] + "…" + tail
                if font.measure(cand) <= avail:
                    return cand
            return title[:1] + "…" + tail
        if not suffix:
            return title if len(title) <= max_chars else title[:max_chars] + "…"
        if len(title) + 1 + len(suffix) <= max_chars:
            return f"{title} {suffix}"
        keep = max(1, max_chars - len(suffix) - 1)
        t = title if len(title) <= keep else title[:keep] + "…"
        return f"{t} {suffix}"

    def _title_chars(self):
        width = self.winfo_width()
        if width < 50:
            return TITLE_CHARS
        font = self._title_font_obj() or tkfont.nametofont("TkDefaultFont")
        px = font.measure("가") or 12
        return max(3, min(16, int((width / 7 - 10) // px)))

    def swap_header(self):
        """연도(◀ 2026 ▶)는 왼쪽, 월(◀ 12월 ▶)은 오른쪽 끝으로 배치"""
        try:
            f_month = self._l_month.master
            f_year = self._l_year.master
            f_month.pack_forget()
            f_year.pack_forget()
            f_year.pack(side="left")
            f_month.pack(side="right")
            self._fit_month_width()
            self._unbind_hover()
        except Exception:
            pass

    def _fit_month_width(self):
        text = str(self._header_month.cget("text"))
        width = MONTH_LABEL_WIDTH_KO if text.endswith("월") else MONTH_LABEL_WIDTH_EN
        self._header_month.configure(width=width)

    def _display_calendar(self):
        super()._display_calendar()
        self._other_label = None
        try:
            self._fit_month_width()
        except Exception:
            pass
        try:
            for week in self._calendar:
                for col, label in enumerate(week):
                    label.configure(foreground="", background="")
                    if col not in (0, 6):
                        continue
                    style = str(label.cget("style"))
                    if style.startswith("we_om") or style.startswith("normal_om"):
                        fg = T["sun_l"] if col == 0 else T["sat_l"]
                    elif style.startswith("we") or style.startswith("normal"):
                        fg = T["sun"] if col == 0 else T["sat"]
                    else:
                        continue
                    label.configure(foreground=fg)
        except Exception:
            pass
        try:
            self._paint_day_colors()
        except Exception:
            pass
        try:
            self._paint_titles()
        except Exception:
            pass
        try:
            self._paint_other_marks()
        except Exception:
            pass
        try:
            self._apply_title_color()
        except Exception:
            pass
        try:
            self._highlight_other_selection()
        except Exception:
            pass

    def color_headers(self):
        try:
            self._week_days[0].configure(foreground=T["sun"])
            self._week_days[6].configure(foreground=T["sat"])
        except Exception:
            pass


def make_calendar(parent):
    kwargs = dict(selectmode="day", date_pattern="yyyy-mm-dd",
                  firstweekday="sunday", showweeknumbers=False)
    try:
        cal = WeekendCalendar(parent, locale="ko_KR", **kwargs)
    except Exception:
        cal = WeekendCalendar(parent, **kwargs)
    cal.swap_header()
    cal.stretch_cells()
    return cal
