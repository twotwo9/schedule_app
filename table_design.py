# -*- coding: utf-8 -*-
"""휴가(근무)통계 창의 표 디자인 (줄 굵기/색, 줄무늬, 행 높이, 글꼴, 머리글, 정렬) + 설정창의 '표 설정' 탭.

- 기본값(DEFAULT_PRESET '기본 (현재)') = 지금까지의 표 모양 그대로.
- 값은 leave_stats_settings.json 의 "table" / "table_preset" 에 저장된다.
- 색 값: ""(자동: 테마에 맞춤) / "@strong"(진하게, 자동) / "#rrggbb"(직접 지정)
"""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

STYLE = "Stats.Treeview"
CUSTOM = "사용자 지정"
DEFAULT_PRESET = "기본 (현재)"
TABLE_DEFAULT = {
    "v_show": True, "v_width": 1, "v_color": "",
    "h_show": False, "h_width": 1, "h_color": "",
    "stripe": False, "stripe_color": "",
    "row_h": 0, "font_size": 0, "font_bold": False, "text_color": "", "cell_bg": "",
    "sel_bg": "", "sel_fg": "",
    "head_bg": "", "head_fg": "", "head_size": 0, "head_bold": False,
    "align_first": "auto", "align_rest": "auto",
}
PRESETS = {
    DEFAULT_PRESET: {},
    "격자": {"h_show": True, "v_color": "@strong", "h_color": "@strong"},
    "가로줄만": {"v_show": False, "h_show": True},
    "줄무늬": {"v_show": False, "stripe": True},
    "굵은 격자": {"h_show": True, "v_width": 2, "h_width": 2, "v_color": "@strong", "h_color": "@strong"},
    "파랑 머리글": {"h_show": True, "stripe": True, "head_bg": "#1f4e79", "head_fg": "#ffffff", "head_bold": True},
    "넓은 행": {"v_show": False, "h_show": True, "row_h": 32},
    "촘촘하게": {"row_h": 20, "font_size": 9, "h_show": True},
    "줄 없음": {"v_show": False, "h_show": False, "stripe": True},
}
ALIGN_KO = {"auto": "자동", "left": "왼쪽", "center": "가운데", "right": "오른쪽"}
KO_ALIGN = {v: k for k, v in ALIGN_KO.items()}
_ANCHOR = {"left": "w", "center": "center", "right": "e"}
_INT_KEYS = {"v_width": (1, 6), "h_width": (1, 6), "row_h": (0, 80), "font_size": (0, 28), "head_size": (0, 28)}


def _mix(w, c1, c2, t):
    """c1 쪽에서 c2 쪽으로 t(0~1)만큼 섞은 색"""
    try:
        a = [v // 256 for v in w.winfo_rgb(c1)]
        b = [v // 256 for v in w.winfo_rgb(c2)]
        return "#%02x%02x%02x" % tuple(int(x * (1 - t) + y * t) for x, y in zip(a, b))
    except tk.TclError:
        return "#d9d9d9"


def _map_default(st, opt, fallback):
    try:
        for item in st.map("Treeview", query_opt=opt):
            if "selected" in item[:-1]:
                return item[-1]
    except tk.TclError:
        pass
    return fallback


class TableDesign:
    def __init__(self):
        self.o = dict(TABLE_DEFAULT)
        self.preset = DEFAULT_PRESET
        self.trees = []
        self.ready_lh = 0           # 조퇴 정산의 '차감 가능' 줄 글꼴 높이 (행 높이 자동 계산용)
        self.save = lambda: None    # 값이 바뀌면 저장
        self.on_change = lambda: None
        self.font = None
        self.head_font = None
        self._sig = None

    # ---------- 값 ----------
    def load(self, data, preset=None):   # preset 이름은 참고용: 실제 값과 맞는 프리셋을 다시 찾는다
        self.o = dict(TABLE_DEFAULT)
        if isinstance(data, dict):
            for k, default in TABLE_DEFAULT.items():
                v = data.get(k)
                if isinstance(default, bool):
                    if isinstance(v, bool):
                        self.o[k] = v
                elif isinstance(default, int):
                    if isinstance(v, int) and not isinstance(v, bool):
                        lo, hi = _INT_KEYS[k]
                        self.o[k] = max(lo, min(hi, v))
                elif k.startswith("align_"):
                    if v in ALIGN_KO:
                        self.o[k] = v
                elif isinstance(v, str) and (v == "" or v == "@strong" or (len(v) == 7 and v.startswith("#"))):
                    self.o[k] = v
        self.preset = self._match_preset()
        self.trees = []
        self._sig = None

    def update(self, **kw):
        self.o.update(kw)
        self.preset = self._match_preset()
        self._changed()

    def set_preset(self, name):
        if name in PRESETS:
            self.o = {**TABLE_DEFAULT, **PRESETS[name]}
            self.preset = name
            self._changed()

    def reset(self):
        self.set_preset(DEFAULT_PRESET)

    def _match_preset(self):
        for name, over in PRESETS.items():
            if self.o == {**TABLE_DEFAULT, **over}:
                return name
        return CUSTOM

    def _changed(self):
        self.apply()
        try:
            self.on_change()
        finally:
            self.save()

    def body_size(self):
        return self.o["font_size"] or tkfont.nametofont("TkDefaultFont").cget("size")

    # ---------- 색 ----------
    def _base(self, w):
        st = ttk.Style(w)
        bg = st.lookup("Treeview", "fieldbackground") or st.lookup("Treeview", "background") or "white"
        fg = st.lookup("Treeview", "foreground") or "black"
        return {"bg": bg, "fg": fg,
                "headbg": st.lookup("Treeview.Heading", "background") or bg,
                "headfg": st.lookup("Treeview.Heading", "foreground") or fg,
                "selbg": _map_default(st, "background", "#3b82f6"),
                "selfg": _map_default(st, "foreground", "#ffffff")}

    def line_color(self, w, which):
        v = self.o[which + "_color"]
        b = self._base(w)
        cell = self.o["cell_bg"] or b["bg"]
        text = self.o["text_color"] or b["fg"]
        if v.startswith("#"):
            return v
        return _mix(w, cell, text, 0.55 if v == "@strong" else 0.16)

    def stripe_color(self, w):
        v = self.o["stripe_color"]
        if v.startswith("#"):
            return v
        b = self._base(w)
        return _mix(w, self.o["cell_bg"] or b["bg"], self.o["text_color"] or b["fg"], 0.07)

    def resolve(self, w, key):
        """설정창의 색 견본에 보여 줄 실제 색"""
        v = self.o.get(key, "")
        if isinstance(v, str) and v.startswith("#"):
            return v
        if key in ("v_color", "h_color"):
            return self.line_color(w, key[0])
        if key == "stripe_color":
            return self.stripe_color(w)
        b = self._base(w)
        return {"text_color": b["fg"], "cell_bg": b["bg"], "sel_bg": b["selbg"], "sel_fg": b["selfg"],
                "head_bg": b["headbg"], "head_fg": b["headfg"]}[key]

    # ---------- 적용 ----------
    def apply_style(self, w):
        """Stats.Treeview 스타일(글꼴/색/행 높이/머리글/선택색) 적용. 바뀐 게 없으면 False"""
        o = self.o
        st = ttk.Style(w)
        b = self._base(w)
        base = tkfont.nametofont("TkDefaultFont")
        size = o["font_size"] or base.cget("size")
        if o["font_size"] or o["font_bold"]:
            if self.font is None:
                self.font = tkfont.Font(family=base.cget("family"), size=size)
            self.font.configure(family=base.cget("family"), size=size,
                                weight="bold" if o["font_bold"] else "normal")
            fname, lf = str(self.font), self.font.metrics("linespace")
        else:
            fname, lf = "TkDefaultFont", base.metrics("linespace")
        try:
            hbase = tkfont.nametofont("TkHeadingFont")
        except tk.TclError:
            hbase = base
        if o["head_size"] or o["head_bold"]:
            if self.head_font is None:
                self.head_font = tkfont.Font(family=hbase.cget("family"), size=hbase.cget("size"))
            self.head_font.configure(family=hbase.cget("family"), size=o["head_size"] or hbase.cget("size"),
                                     weight="bold" if o["head_bold"] else hbase.cget("weight"))
            hname = str(self.head_font)
        else:
            hname = "TkHeadingFont" if hbase is not base else "TkDefaultFont"
        auto = max(base.metrics("linespace"), lf, self.ready_lh) + 6
        rh = max(o["row_h"], lf + 2) if o["row_h"] else auto
        vals = {"bg": o["cell_bg"] or b["bg"], "fg": o["text_color"] or b["fg"], "font": fname, "rh": rh,
                "hbg": o["head_bg"] or b["headbg"], "hfg": o["head_fg"] or b["headfg"], "hfont": hname,
                "sbg": o["sel_bg"] or b["selbg"], "sfg": o["sel_fg"] or b["selfg"]}
        sig = tuple(sorted(vals.items()))
        if sig == self._sig:
            return False
        self._sig = sig
        st.configure(STYLE, background=vals["bg"], fieldbackground=vals["bg"], foreground=vals["fg"],
                     font=vals["font"], rowheight=vals["rh"])
        st.configure(STYLE + ".Heading", background=vals["hbg"], foreground=vals["hfg"], font=vals["hfont"])
        st.map(STYLE, background=[("selected", vals["sbg"])], foreground=[("selected", vals["sfg"])])
        st.map(STYLE + ".Heading", background=[("active", vals["hbg"]), ("pressed", vals["hbg"])],
               foreground=[("active", vals["hfg"]), ("pressed", vals["hfg"])])
        return True

    @staticmethod
    def _tags(tree, iid):
        t = tree.item(iid, "tags")
        if isinstance(t, str):
            t = tree.tk.splitlist(t) if t else ()
        return list(t)

    def apply_tree(self, tree):
        o = self.o
        cols = getattr(tree, "_cols", ())
        if o["align_first"] != "auto" or o["align_rest"] != "auto" or hasattr(tree, "_anchor0"):
            if not hasattr(tree, "_anchor0"):
                tree._anchor0 = {c: tree.column(c, "anchor") for c in cols}
            for i, c in enumerate(cols):
                sel = o["align_first" if i == 0 else "align_rest"]
                tree.column(c, anchor=_ANCHOR.get(sel, tree._anchor0[c]))
        tree.tag_configure("stripe", background=self.stripe_color(tree) if o["stripe"] else "")
        for i, iid in enumerate(tree.get_children("")):
            tags = [t for t in self._tags(tree, iid) if t != "stripe"]
            if o["stripe"] and i % 2 == 1:
                tags.append("stripe")
            tree.item(iid, tags=tuple(tags))
        upd = getattr(tree, "_update_lines", None)
        if upd:
            upd()

    def apply(self, widget=None):
        self.trees = [t for t in self.trees if _alive(t)]
        w = widget or (self.trees[0] if self.trees else None)
        if w is None:
            return
        self.apply_style(w)
        for t in self.trees:
            self.apply_tree(t)

    def refresh_if_needed(self, widget):
        """창이 선택될 때: 메인 테마가 바뀌어 기본 색이 달라졌으면 다시 적용"""
        if self.apply_style(widget):
            for t in [t for t in self.trees if _alive(t)]:
                self.apply_tree(t)

    def register(self, tree, cols):
        tree._cols = tuple(cols)
        self.trees.append(tree)
        tree.bind("<Destroy>", lambda e, t=tree: self._drop(t) if e.widget is t else None, add="+")
        self.apply_style(tree)
        self.apply_tree(tree)

    def _drop(self, tree):
        if tree in self.trees:
            self.trees.remove(tree)


def _alive(w):
    try:
        return bool(w.winfo_exists())
    except tk.TclError:
        return False


DESIGN = TableDesign()


class ScrollBox(ttk.Frame):
    """세로 스크롤이 되는 영역 (.inner 안에 위젯을 넣는다)"""

    def __init__(self, parent):
        super().__init__(parent)
        bg = ttk.Style(self).lookup("TFrame", "background") or None
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, **({"bg": bg} if bg else {}))
        vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas, padding=(10, 4, 10, 10))
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.winfo_toplevel().bind("<MouseWheel>", self._wheel, add="+")

    def _wheel(self, e):
        try:
            if not self.winfo_exists():
                return
            w = self.winfo_containing(e.x_root, e.y_root)
            while w is not None and w is not self:
                w = w.master
            if w is self:
                self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")
        except (tk.TclError, KeyError):
            pass


def _check(parent, text, var, cmd):
    try:
        return ttk.Checkbutton(parent, text=text, variable=var, command=cmd, style="V.TCheckbutton")
    except tk.TclError:
        return ttk.Checkbutton(parent, text=text, variable=var, command=cmd)


def build_table_tab(tab, dlg, design, make_tree, bold_font):
    """설정창의 '표 설정' 탭: 프리셋 + 미리보기 + 상세 설정"""
    from tkinter import colorchooser
    syncs = []

    top = ttk.Frame(tab, padding=(10, 10, 10, 2))
    top.pack(fill="x")
    prow = ttk.Frame(top)
    prow.pack(fill="x")
    ttk.Label(prow, text="디자인 프리셋").pack(side="left")
    preset_var = tk.StringVar(value=design.preset)
    cb = ttk.Combobox(prow, textvariable=preset_var, values=list(PRESETS) + [CUSTOM], width=14, state="readonly")
    cb.pack(side="left", padx=6)

    def sync_all():
        preset_var.set(design.preset)
        for f in syncs:
            f()

    def on_preset(_e=None):
        name = preset_var.get()
        if name in PRESETS:
            design.set_preset(name)
            sync_all()

    def on_reset():
        design.reset()
        sync_all()
    cb.bind("<<ComboboxSelected>>", on_preset)
    ttk.Button(prow, text="기본값으로", command=on_reset).pack(side="left")
    ttk.Label(top, foreground="gray", wraplength=520, justify="left",
              text="바꾸는 즉시 모든 표에 적용되고 저장됩니다. 기본 (현재) = 지금까지의 표 모양입니다."
              ).pack(anchor="w", pady=(4, 6))
    prev = make_tree(top, ("이름", "특별", "병가", "연차", "합계"), 80, 70)
    prev.configure(height=5)
    prev.tag_configure("total", font=bold_font)
    for r in (("홍길동", "2", "", "3", "5"), ("김철수", "", "1", "2", "3"),
              ("이영희", "1", "", "", "1"), ("박민수", "", "", "4", "4")):
        prev.insert("", "end", values=r)
    prev.insert("", "end", tags=("total",), values=("합계", "3", "1", "9", "13"))

    sb = ScrollBox(tab)
    sb.pack(fill="both", expand=True)
    inner = sb.inner

    def put(**kw):
        design.update(**kw)
        preset_var.set(design.preset)

    def box(title):
        f = ttk.LabelFrame(inner, text=title, padding=8)
        f.pack(fill="x", pady=(0, 8))
        return f

    def check(parent, text, key, row, col=0, span=2):
        v = tk.BooleanVar(value=design.o[key])
        _check(parent, text, v, lambda: put(**{key: v.get()})).grid(
            row=row, column=col, columnspan=span, sticky="w", pady=2)
        syncs.append(lambda: v.set(design.o[key]))

    def spin(parent, text, key, row, col=0):
        lo, hi = _INT_KEYS[key]
        ttk.Label(parent, text=text).grid(row=row, column=col, sticky="w", pady=2)
        v = tk.StringVar(value=str(design.o[key]))

        def cmd(*_):
            try:
                n = max(lo, min(hi, int(v.get())))
            except ValueError:
                return
            put(**{key: n})
        sp = ttk.Spinbox(parent, from_=lo, to=hi, width=5, textvariable=v, command=cmd)
        sp.grid(row=row, column=col + 1, sticky="w", padx=6, pady=2)
        sp.bind("<Return>", cmd)
        sp.bind("<FocusOut>", cmd)
        syncs.append(lambda: v.set(str(design.o[key])))

    def color(parent, text, key, row):
        ttk.Label(parent, text=text).grid(row=row, column=0, sticky="w", pady=2)
        sw = tk.Label(parent, width=8, relief="solid", bd=1)
        sw.grid(row=row, column=1, sticky="w", padx=6, pady=2)
        note = ttk.Label(parent, foreground="gray", width=5)
        note.grid(row=row, column=4, sticky="w")

        def refresh():
            try:
                sw.configure(bg=design.resolve(sw, key))
            except tk.TclError:
                pass
            v = design.o[key]
            note.configure(text="지정" if v.startswith("#") else ("진하게" if v == "@strong" else "자동"))

        def pick():
            res = colorchooser.askcolor(color=design.resolve(sw, key), parent=dlg, title="색상 선택")
            if res and res[1]:
                put(**{key: res[1]})
                refresh()

        def auto():
            put(**{key: ""})
            refresh()
        ttk.Button(parent, text="색상", width=6, command=pick).grid(row=row, column=2, padx=(0, 4))
        ttk.Button(parent, text="자동", width=6, command=auto).grid(row=row, column=3)
        syncs.append(refresh)
        refresh()

    bv = box("세로줄")
    check(bv, "표시", "v_show", 0)
    spin(bv, "굵기(px)", "v_width", 1)
    color(bv, "색상", "v_color", 2)
    bh = box("가로줄")
    check(bh, "표시", "h_show", 0)
    spin(bh, "굵기(px)", "h_width", 1)
    color(bh, "색상", "h_color", 2)
    bs = box("줄무늬")
    check(bs, "한 줄씩 건너 배경색 넣기", "stripe", 0)
    color(bs, "줄무늬 색", "stripe_color", 1)
    bc = box("칸(본문)")
    spin(bc, "행 높이 (0=자동)", "row_h", 0)
    spin(bc, "글자 크기 (0=기본)", "font_size", 1)
    check(bc, "글자 굵게", "font_bold", 2)
    color(bc, "글자색", "text_color", 3)
    color(bc, "칸 배경색", "cell_bg", 4)
    color(bc, "선택 줄 배경", "sel_bg", 5)
    color(bc, "선택 줄 글자", "sel_fg", 6)
    bhd = box("머리글")
    color(bhd, "배경색", "head_bg", 0)
    color(bhd, "글자색", "head_fg", 1)
    spin(bhd, "글자 크기 (0=기본)", "head_size", 2)
    check(bhd, "글자 굵게", "head_bold", 3)
    ba = box("글자 정렬")
    for r, (text, key) in enumerate((("첫 번째 열", "align_first"), ("나머지 열", "align_rest"))):
        ttk.Label(ba, text=text).grid(row=r, column=0, sticky="w", pady=2)
        v = tk.StringVar(value=ALIGN_KO[design.o[key]])
        c = ttk.Combobox(ba, textvariable=v, values=list(KO_ALIGN), width=8, state="readonly")
        c.grid(row=r, column=1, sticky="w", padx=6, pady=2)
        c.bind("<<ComboboxSelected>>", lambda e, k=key, vv=v: put(**{k: KO_ALIGN[vv.get()]}))
        syncs.append(lambda k=key, vv=v: vv.set(ALIGN_KO[design.o[k]]))
