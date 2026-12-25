# -*- coding: utf-8 -*-
"""상세 현황 표 (ttk.Treeview 대신 사용하는 대체 위젯)

- 시간/제목/사유 칸은 내용이 가려지지 않도록 글자 길이에 맞게 가로 크기가 자동으로 정해진다.
- 마지막 칸(메모)은 남는 가로 공간을 모두 쓰고, 공간이 좁으면 줄바꿈해서 보여 준다.
- 각 행의 세로 크기는 그 행에서 가장 긴 칸에 맞춰 행마다 따로 정해진다 (다른 행에 영향을 주지 않음).
Treeview와 같은 함수 이름(insert, delete, selection ...)을 제공하므로 기존 코드를 거의 그대로 쓴다."""
import os
import sys
import traceback
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

PAD_X, PAD_Y = 6, 3
# 좌중간: 첫 줄은 가운데, 둘째 줄부터는 첫 줄의 첫 글자 위치에 맞춰 왼쪽 정렬 (공백으로 위치를 맞춤)
ALIGN = {"left": ("w", "left"), "center": ("center", "center"), "right": ("e", "right"),
         "lcenter": ("w", "left")}


def _log_error():
    try:
        base = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
        with open(os.path.join(base, "detail_table_error.log"), "a", encoding="utf-8") as f:
            f.write(traceback.format_exc() + "\n")
    except OSError:
        pass


def _flat(items):
    out = []
    for it in items:
        if isinstance(it, (list, tuple)):
            out.extend(_flat(it))
        elif it not in (None, ""):
            out.append(str(it))
    return out


class DetailTable(tk.Frame):
    is_detail_table = True

    def __init__(self, parent, columns, height=10, selectmode="extended", **kw):
        super().__init__(parent, bd=0, highlightthickness=0, takefocus=True)
        self.columns = tuple(columns)
        self._height = int(height)
        self._text = {c: c for c in self.columns}
        self._minw = {c: 40 for c in self.columns}
        self._rows = []
        self._by_id = {}
        self._sel = []
        self._anchor = None
        self._focus = ""
        self._pressed = ""
        self._sig = None
        self._job = None
        self._rows_dirty = True
        self._head_labels = []
        self._opt_fn = None         # 설정(글꼴, 색, 간격, 정렬, 열 이름)을 돌려주는 함수
        self._act_cache = {}
        self._samples = {}          # 칸별 가로 크기 기준 글자 {열: (글자, ...)}
        self._fixed = set()         # 기준 글자로만 가로 크기를 정하는 열 (내용이 길면 줄바꿈)
        self._slots = []            # 재사용하는 줄(칸 묶음). 기록 줄과 빈 줄이 같은 칸을 번갈아 쓴다 (깜박임 방지)
        self._slot_iid = []
        self._row_min = {}
        self._busy = False
        self._again = False
        self._colors = {}
        self.head = tk.Frame(self, bd=0)
        self.head.pack(fill="x")
        self.mid = tk.Frame(self, bd=0)
        self.mid.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(self.mid, highlightthickness=0, bd=0, height=60)
        self.vsb = ttk.Scrollbar(self.mid, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.canvas.pack(side="left", fill="both", expand=True)
        # 스크롤바가 없을 때도 같은 폭의 빈 칸을 두어, 표의 전체 폭이 달라져 달력이 움직이는 일을 막는다
        self._sbspace = tk.Frame(self.mid, bd=0, width=max(12, self.vsb.winfo_reqwidth()), height=1)
        self._sbspace.pack(side="right", fill="y")
        self.body = tk.Frame(self.canvas, bd=0)
        self._win = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self._fit_canvas())
        self.canvas.bind("<Configure>", lambda e: self._schedule())
        for w in (self.canvas, self.body, self.head):
            w.bindtags((str(w), str(self)) + w.bindtags()[1:])
            w.bind("<MouseWheel>", self._on_wheel, add="+")
        for w in (self.canvas, self.body):
            w.bind("<Button-1>", self._blank_click, add="+")
        self.bind("<Up>", lambda e: self._move(-1))
        self.bind("<Down>", lambda e: self._move(1))

    # ----- Treeview 호환 함수 -----
    def heading(self, col, text=None, **kw):
        if text is not None:
            self._text[col] = text
            self._rows_dirty = True
            self._schedule()

    def set_options_provider(self, fn):
        """설정 딕셔너리를 돌려주는 함수 등록 (detail_* 설정 키를 읽어 표에 적용)"""
        self._opt_fn = fn
        self._rows_dirty = True
        self._schedule()

    def apply_options(self):
        self._rows_dirty = True
        self._schedule()

    def _get_opts(self):
        try:
            o = self._opt_fn() if self._opt_fn else {}
        except Exception:
            o = {}
        return o if isinstance(o, dict) else {}

    def _custom_font(self, o, prefix, base):
        fam = o.get(f"detail_{prefix}_family") or ""
        size = o.get(f"detail_{prefix}_size")
        bold = o.get(f"detail_{prefix}_bold")
        if not fam and not size and bold is None:
            return base
        try:
            act = self._act_cache.get(base)
            if act is None:
                act = self._act_cache[base] = tkfont.Font(root=self, font=base).actual()
            f = fam or act["family"]
            s = int(size) if size else abs(int(act["size"]))
            b = bool(bold) if bold is not None else act["weight"] == "bold"
            return (f, s, "bold" if b else "normal")
        except Exception:
            return base

    def set_samples(self, col, samples, fixed=False):
        """열의 가로 크기를 정하는 기준 글자들. fixed=True면 그 글자 폭으로 고정(긴 내용은 줄바꿈),
        fixed=False면 기준 글자와 지금 보이는 기록 중 가장 긴 것에 맞춤"""
        key = tuple(sorted({str(s) for s in samples}))
        if self._samples.get(col) == key and (col in self._fixed) == bool(fixed):
            return
        self._samples[col] = key
        if fixed:
            self._fixed.add(col)
        else:
            self._fixed.discard(col)
        self._schedule()

    def column(self, col, option=None, width=None, anchor=None, **kw):
        if option == "width":
            return self._minw[col]
        if width is not None:
            self._minw[col] = int(width)
            self._schedule()

    def configure(self, cnf=None, **kw):
        if "height" in kw:
            self._height = int(kw.pop("height"))
            self._schedule()
        if cnf or kw:
            return super().configure(cnf, **kw) if cnf else super().configure(**kw)

    config = configure

    def insert(self, parent, index, iid=None, values=(), **kw):
        iid = str(iid if iid is not None else len(self._rows))
        row = {"iid": iid, "values": tuple("" if v is None else str(v) for v in values), "labels": []}
        self._rows.append(row)
        self._by_id[iid] = row
        self._rows_dirty = True
        self._schedule()
        return iid

    def delete(self, *items):
        for iid in _flat(items):
            row = self._by_id.pop(iid, None)
            if row:
                self._rows.remove(row)
                if iid in self._sel:
                    self._sel.remove(iid)
        self._rows_dirty = True
        self.canvas.yview_moveto(0)
        self._schedule()

    def get_children(self, item=""):
        return tuple(r["iid"] for r in self._rows)

    def item(self, iid, option=None, **kw):
        row = self._by_id.get(str(iid))
        vals = row["values"] if row else ()
        if option == "values":
            return vals
        return {"values": vals}

    def selection(self):
        return tuple(self._sel)

    def selection_set(self, *items):
        self._sel = [i for i in _flat(items) if i in self._by_id]
        if self._sel:
            self._anchor = self._focus = self._sel[-1]
        self._paint()
        self.event_generate("<<TreeviewSelect>>")

    def selection_add(self, *items):
        for i in _flat(items):
            if i in self._by_id and i not in self._sel:
                self._sel.append(i)
        self._paint()

    def selection_remove(self, *items):
        rm = set(_flat(items))
        if rm & set(self._sel):
            self._sel = [i for i in self._sel if i not in rm]
            self._paint()
            self.event_generate("<<TreeviewSelect>>")

    def focus(self, item=None):
        if item is None:
            return self._focus
        self._focus = str(item)

    def bbox(self, item, column=None):
        return ""

    def identify_region(self, x, y):
        return "cell" if self._pressed else "nothing"

    def identify_row(self, y):
        return self._pressed

    # ----- 선택/입력 -----
    def _on_slot_click(self, k, e):
        iid = self._slot_iid[k] if k < len(self._slot_iid) else None
        if iid and iid in self._by_id:
            self._on_click(iid, e)
        else:
            self._blank_click(e)

    def _on_click(self, iid, e):
        self._pressed = iid
        self.focus_set()
        ids = [r["iid"] for r in self._rows]
        if e.state & 0x1 and self._anchor in ids:           # Shift: 범위 선택
            a, b = sorted((ids.index(self._anchor), ids.index(iid)))
            self._sel = ids[a:b + 1]
        elif e.state & 0x4:                                 # Ctrl: 하나씩 추가/해제
            if iid in self._sel:
                self._sel.remove(iid)
            else:
                self._sel.append(iid)
            self._anchor = iid
        else:
            self._sel = [iid]
            self._anchor = iid
        self._focus = iid
        self._paint()
        self.event_generate("<<TreeviewSelect>>")

    def _blank_click(self, e):
        """표의 빈 곳을 누르면 선택 해제"""
        self._pressed = ""
        if self._sel:
            self._sel = []
            self._paint()
            self.event_generate("<<TreeviewSelect>>")

    def _move(self, d):
        ids = [r["iid"] for r in self._rows]
        if not ids:
            return "break"
        cur = ids.index(self._focus) if self._focus in ids else (-1 if d > 0 else len(ids))
        nxt = ids[max(0, min(len(ids) - 1, cur + d))]
        self._pressed = nxt
        self.selection_set(nxt)
        self.see(nxt)
        return "break"

    def see(self, iid):
        try:
            row = self._by_id[iid]
            lbl = row["labels"][0]
            y0, h = lbl.winfo_y(), lbl.winfo_height()
            total = max(1, self.body.winfo_height())
            top, bot = self.canvas.yview()
            if y0 < top * total:
                self.canvas.yview_moveto(y0 / total)
            elif y0 + h > bot * total:
                self.canvas.yview_moveto((y0 + h) / total - (bot - top))
        except (KeyError, IndexError, tk.TclError):
            pass

    def _scrollable(self):
        return self.vsb.winfo_ismapped()

    def _on_wheel(self, e):
        if self._scrollable():
            self.canvas.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units")

    def _on_scroll(self, a, b):
        self.vsb.set(a, b)

    # ----- 스타일 -----
    def _read_style(self):
        st = ttk.Style(self)

        def sel(style, opt):
            try:
                for t in st.map(style, opt) or []:
                    states = [str(s) for s in t[:-1]]
                    if "selected" in states:
                        return str(t[-1])
            except tk.TclError:
                pass
            return ""

        bg = st.lookup("Treeview", "fieldbackground") or st.lookup("Treeview", "background") or "white"
        fg = st.lookup("Treeview", "foreground") or "black"
        font = st.lookup("Treeview", "font") or "TkDefaultFont"
        hfont = st.lookup("Treeview.Heading", "font") or font
        c = dict(bg=bg, fg=fg, selbg=sel("Treeview", "background") or "#3399ff",
                 selfg=sel("Treeview", "foreground") or "white",
                 hbg=st.lookup("Treeview.Heading", "background") or bg,
                 hfg=st.lookup("Treeview.Heading", "foreground") or fg,
                 font=str(font), hfont=str(hfont))
        try:
            r1, g1, b1 = self.winfo_rgb(bg)
            r2, g2, b2 = self.winfo_rgb(fg)
            k = 0.18
            c["line"] = "#%02x%02x%02x" % tuple(int((a + (b - a) * k) / 257) for a, b in ((r1, r2), (g1, g2), (b1, b2)))
        except tk.TclError:
            c["line"] = "#cccccc"
        o = self._get_opts()
        c["font"] = self._custom_font(o, "body", c["font"])
        c["hfont"] = self._custom_font(o, "head", c["hfont"])
        if o.get("detail_body_color"):
            c["fg"] = str(o["detail_body_color"])
        if o.get("detail_head_color"):
            c["hfg"] = str(o["detail_head_color"])
        try:
            c["padx"] = max(0, min(30, int(o.get("detail_pad_x", PAD_X))))
        except (TypeError, ValueError):
            c["padx"] = PAD_X
        c["align"] = tuple(o.get(f"detail_align_{k}") or "center" for k in self.columns)
        c["halign"] = tuple(o.get(f"detail_halign_{k}") or "center" for k in self.columns)
        c["names"] = tuple(str(o.get(f"detail_name_{k}") or "") for k in self.columns)
        return c

    def restyle(self):
        """테마/글꼴이 바뀌었을 때만 다시 그린다 (update_tree_lines에서 호출)"""
        sig = tuple(sorted(self._read_style().items()))
        if sig != self._sig:
            self._sig = sig
            self._rows_dirty = True
            self._schedule()

    # ----- 그리기 -----
    def _schedule(self):
        if self._job is None:
            self._job = self.after_idle(self._flush)

    def _flush(self):
        self._job = None
        if self._busy:
            self._again = True
            return
        self._busy = True
        try:
            self._colors = self._read_style()
            self._sig = tuple(sorted(self._colors.items()))
            if self._rows_dirty:
                self._rebuild()
                self._rows_dirty = False
            self._layout()
            self._paint()
        except Exception:
            _log_error()
        finally:
            self._busy = False
            if self._again:
                self._again = False
                self._schedule()

    def _measure(self, font, text):
        return int(self.tk.call("font", "measure", font, text))

    def _linespace(self, font):
        return int(self.tk.call("font", "metrics", font, "-linespace"))

    @staticmethod
    def _set(lb, **opts):
        """바뀐 항목만 설정 (같은 값이면 다시 그리지 않아 깜박이지 않음)"""
        last = lb._last
        ch = {k: v for k, v in opts.items() if last.get(k) != v}
        if ch:
            lb.configure(**ch)
            last.update(ch)

    def _mk_label(self, parent, row, col):
        lb = tk.Label(parent, bd=0, padx=PAD_X, pady=PAD_Y, anchor="center", justify="center")
        lb._last = {}
        lb.grid(row=row, column=col, sticky="nsew", padx=(0, 1), pady=(0, 1))
        return lb

    def _slot(self, r):
        while len(self._slots) <= r:
            k = len(self._slots)
            lbs = [self._mk_label(self.body, k, i) for i in range(len(self.columns))]
            for lb in lbs:
                lb.bindtags((str(lb), str(self)) + lb.bindtags()[1:])
                lb.bind("<Button-1>", lambda e, k=k: self._on_slot_click(k, e))
                lb.bind("<MouseWheel>", self._on_wheel, add="+")
            self._slots.append(lbs)
            self._slot_iid.append(None)
        return self._slots[r]

    def _rebuild(self):
        c = self._colors
        n = len(self.columns)
        if not self._head_labels:
            self._head_labels = [self._mk_label(self.head, 0, i) for i in range(n)]
        for i, col in enumerate(self.columns):
            anc, jus = ALIGN.get(c["halign"][i], ALIGN["center"])
            self._set(self._head_labels[i], text=c["names"][i] or self._text[col], font=c["hfont"],
                      bg=c["hbg"], fg=c["hfg"], anchor=anc, justify=jus, padx=c["padx"])
        for r, row in enumerate(self._rows):
            lbs = self._slot(r)
            row["labels"] = lbs
            self._slot_iid[r] = row["iid"]
            for i, lb in enumerate(lbs):
                anc, jus = ALIGN.get(c["align"][i], ALIGN["center"])
                self._set(lb, text=row["values"][i] if i < len(row["values"]) else "",
                          font=c["font"], bg=c["bg"], fg=c["fg"], anchor=anc, justify=jus, padx=c["padx"])
                if not lb.winfo_manager():
                    lb.grid()
        self.head.configure(bg=c["line"])
        self._sbspace.configure(bg=c["bg"], width=max(12, self.vsb.winfo_reqwidth()))
        self.body.configure(bg=c["line"])
        self.canvas.configure(bg=c["line"])

    def _layout(self):
        c = self._colors
        cols = self.columns
        last = len(cols) - 1
        nat = []
        for i, col in enumerate(cols[:-1]):
            w = self._measure(c["hfont"], c["names"][i] or self._text[col])
            for s in self._samples.get(col, ()):
                for line in s.split("\n"):
                    w = max(w, self._measure(c["font"], line))
            if col not in self._fixed:
                for row in self._rows:
                    for line in (row["values"][i] if i < len(row["values"]) else "").split("\n"):
                        w = max(w, self._measure(c["font"], line))
            floor = 0 if col in self._samples else self._minw[col]
            nat.append(max(floor, w + 2 * c["padx"] + 2))
        others = sum(nat)
        memo_min = self._minw[cols[last]]
        self.canvas.configure(width=others + memo_min)
        avail = self.canvas.winfo_width()
        if avail <= 1:
            avail = others + memo_min
        memo_w = max(memo_min, avail - others)
        widths = nat + [memo_w]
        for i, w in enumerate(widths):
            self.body.grid_columnconfigure(i, minsize=w, weight=1 if i == last else 0)
            self.head.grid_columnconfigure(i, minsize=memo_min if i == last else w,
                                           weight=1 if i == last else 0)
        wls = []
        for i in range(len(cols)):
            if i == last:
                wls.append(max(20, memo_w - 2 * c["padx"] - 2))
            elif cols[i] in self._fixed:            # 가로가 고정된 열은 넘치는 내용을 줄바꿈
                wls.append(max(20, nat[i] - 2 * c["padx"] - 2))
            else:
                wls.append(0)
        for row in self._rows:
            for i, lb in enumerate(row["labels"]):
                self._set(lb, wraplength=wls[i])
        self._apply_lcenter(c, widths, wls)
        ls = self._linespace(c["font"])
        self.canvas.configure(height=self._height * (ls + 2 * PAD_Y + 1), yscrollincrement=ls + 2 * PAD_Y + 1)
        self.canvas.itemconfigure(self._win, width=max(avail, others + memo_min))
        self._fill_blank(ls)
        self._fit_canvas()

    def _spaced(self, raw, font, space, avail, pad, wl):
        """좌중간: 첫 줄은 가운데에 두고, 모든 줄을 첫 줄의 첫 글자 위치에서 시작하도록 앞에 공백을 넣는다.
        (칸 밖으로 나가지 않도록 위치를 제한)"""
        lines = raw.split("\n")
        ms = [self._measure(font, ln) for ln in lines]
        if wl:
            ms = [min(m, wl) for m in ms]
        off = max(pad, min((avail - ms[0]) // 2, avail - max(ms) - pad))
        k = max(0, (off - pad) // space)
        return "\n".join(" " * k + ln for ln in lines)

    def _apply_lcenter(self, c, widths, wls):
        pad = c["padx"]
        space = max(1, self._measure(c["font"], " "))
        hspace = max(1, self._measure(c["hfont"], " "))
        sbw = max(12, self.vsb.winfo_reqwidth())
        for i, col in enumerate(self.columns):
            if c["align"][i] == "lcenter":
                for row in self._rows:
                    if i < len(row["labels"]):
                        raw = row["values"][i] if i < len(row["values"]) else ""
                        self._set(row["labels"][i], text=self._spaced(raw, c["font"], space, widths[i] - 1, pad, wls[i]))
            if c["halign"][i] == "lcenter" and self._head_labels:
                w = widths[i] + (sbw if i == len(self.columns) - 1 else 0) - 1
                raw = c["names"][i] or self._text[col]
                self._set(self._head_labels[i], text=self._spaced(raw, c["hfont"], hspace, w, pad, 0))

    def _fill_blank(self, ls):
        """기록이 적어도 설정한 표시 줄 수만큼 칸이 보이도록 빈 줄을 채운다 (칸을 새로 만들지 않고 재사용)"""
        c = self._colors
        unit = ls + 2 * PAD_Y + 1
        vis = self._height * unit
        used = sum(max(lb.winfo_reqheight() for lb in row["labels"]) + 1 for row in self._rows if row["labels"])
        n = max(0, (vis - used) // unit)
        rem = max(0, vis - used - n * unit) if n else 0
        base = len(self._rows)
        mins = {}
        for k in range(base, base + n):
            lbs = self._slot(k)
            self._slot_iid[k] = None
            for lb in lbs:
                self._set(lb, text="", font=c["font"], bg=c["bg"], fg=c["fg"], wraplength=0)
                if not lb.winfo_manager():
                    lb.grid()
        if n and rem:
            mins[base + n - 1] = unit + rem
        for k in range(base + n, len(self._slots)):
            self._slot_iid[k] = None
            for lb in self._slots[k]:
                if lb.winfo_manager():
                    lb.grid_remove()
        for k in range(len(self._slots)):
            m = mins.get(k, 0)
            if self._row_min.get(k, 0) != m:
                self.body.grid_rowconfigure(k, minsize=m)
                self._row_min[k] = m

    def _fit_canvas(self):
        try:
            h = self.body.winfo_reqheight()
            w = max(self.canvas.winfo_width(), self.body.winfo_reqwidth())
            self.canvas.configure(scrollregion=(0, 0, w, h))
            need = h > int(float(self.canvas.cget("height")))
            if need and not self.vsb.winfo_ismapped():
                self._sbspace.pack_forget()
                self.vsb.pack(side="right", fill="y")
                self._schedule()
            elif not need and self.vsb.winfo_ismapped():
                self.vsb.pack_forget()
                self._sbspace.pack(side="right", fill="y")
                self.canvas.yview_moveto(0)
                self._schedule()
        except tk.TclError:
            pass

    def _paint(self):
        c = self._colors
        if not c:
            return
        for row in self._rows:
            on = row["iid"] in self._sel
            for lb in row["labels"]:
                try:
                    self._set(lb, bg=c["selbg"] if on else c["bg"], fg=c["selfg"] if on else c["fg"])
                except tk.TclError:
                    pass
