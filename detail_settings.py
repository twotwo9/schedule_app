# -*- coding: utf-8 -*-
"""설정 > 근무자 설정 > '상세 현황 표 설정' (컬럼명, 글꼴, 크기, 굵기, 색, 가로 간격, 열별 정렬).
변경 즉시 상세 현황에 적용되고 설정 파일(settings.json)에 저장된다."""
import tkinter as tk
import tkinter.font as tkfont
from tkinter import colorchooser, ttk

from settings_io import save_settings

COLS = (("no", "연번"), ("time", "시간"), ("title", "제목"), ("reason", "사유"), ("memo", "메모"))
ALIGN_KO = {"left": "왼쪽", "center": "가운데", "right": "오른쪽"}
KO_ALIGN = {v: k for k, v in ALIGN_KO.items()}
DEFAULT_FAMILY = "(기본)"


def build_detail_table_settings(app, parent):
    """parent(근무자 설정 탭)에 '상세 현황 표 설정' 영역을 만든다"""
    st = app.settings
    box = ttk.LabelFrame(parent, text="상세 현황 표 설정 (변경 즉시 적용·저장)", padding=10)
    box.pack(fill="x", pady=(14, 0))
    try:
        base_size = abs(int(tkfont.nametofont("TkDefaultFont").cget("size")))
        families = [DEFAULT_FAMILY] + sorted({f for f in tkfont.families(app) if not f.startswith("@")})
    except tk.TclError:
        base_size, families = 9, [DEFAULT_FAMILY]
    win = getattr(app, "settings_win", None) or app

    def refresh():
        try:
            app.tree.apply_options()
            app.refresh_list()
        except Exception:
            pass

    def put(key, val):
        if val in ("", None):
            st.pop(key, None)
        else:
            st[key] = val
        save_settings(st)
        refresh()

    def put_detail(part, field, val):
        """기존 '화면 설정'의 상세 현황 글꼴 항목과 같은 키를 쓰므로 가능하면 기존 함수로 저장"""
        fn = getattr(app, "set_detail", None)
        if fn:
            try:
                fn(part, field, val)
                refresh()
                return
            except Exception:
                pass
        put(f"detail_{part}_{field}", val)

    # --- 컬럼명 ---
    ttk.Label(box, text="컬럼명 (비우면 기본 이름)").pack(anchor="w")
    names = ttk.Frame(box)
    names.pack(fill="x", pady=(2, 6))
    name_vars = {}
    for i, (key, default) in enumerate(COLS):
        ttk.Label(names, text=default, width=5).grid(row=0, column=i, padx=2)
        v = tk.StringVar(value=st.get(f"detail_name_{key}", ""))
        name_vars[key] = v
        e = ttk.Entry(names, textvariable=v, width=7, justify="center")
        e.grid(row=1, column=i, padx=2)
        for ev in ("<Return>", "<FocusOut>"):
            e.bind(ev, lambda _e, k=key, vv=v: put(f"detail_name_{k}", vv.get().strip()))

    # --- 글꼴: 머리글 / 기록 ---
    swatches = {}
    for part, label in (("head", "컬럼명 글꼴"), ("body", "기록 글꼴")):
        ttk.Label(box, text=label).pack(anchor="w", pady=(6, 0))
        r1 = ttk.Frame(box)
        r1.pack(fill="x", pady=1)
        fam = tk.StringVar(value=st.get(f"detail_{part}_family") or DEFAULT_FAMILY)
        cb = ttk.Combobox(r1, textvariable=fam, values=families, width=22, state="readonly")
        cb.pack(side="left", padx=(12, 6))
        cb.bind("<<ComboboxSelected>>",
                lambda _e, p=part, v=fam: put(f"detail_{p}_family", "" if v.get() == DEFAULT_FAMILY else v.get()))
        ttk.Label(r1, text="크기").pack(side="left")
        sz = tk.StringVar(value=str(st.get(f"detail_{part}_size") or base_size))

        def on_size(p=part, v=sz):
            try:
                put_detail(p, "size", max(7, min(30, int(v.get()))))
            except ValueError:
                pass
        sp = ttk.Spinbox(r1, from_=7, to=30, width=4, textvariable=sz, command=on_size)
        sp.pack(side="left", padx=4)
        sp.bind("<Return>", lambda _e, f=on_size: f())
        sp.bind("<FocusOut>", lambda _e, f=on_size: f())
        bold = tk.BooleanVar(value=bool(st.get(f"detail_{part}_bold", False)))
        ttk.Checkbutton(r1, text="굵게", variable=bold,
                        command=lambda p=part, v=bold: put_detail(p, "bold", bool(v.get()))).pack(side="left", padx=6)
        r2 = ttk.Frame(box)
        r2.pack(fill="x", pady=1)
        ttk.Label(r2, text="색상").pack(side="left", padx=(12, 6))
        sw = tk.Label(r2, width=3, relief="solid", bd=1)
        sw.pack(side="left")
        swatches[part] = sw

        def paint(p=part):
            cur = st.get(f"detail_{p}_color") or ttk.Style().lookup("Treeview", "foreground") or "black"
            try:
                swatches[p].configure(bg=cur)
            except tk.TclError:
                pass

        def pick(p=part):
            cur = st.get(f"detail_{p}_color") or ttk.Style().lookup("Treeview", "foreground") or "#000000"
            _, hexv = colorchooser.askcolor(initialcolor=cur, parent=win, title="색상 선택")
            if hexv:
                put_detail(p, "color", hexv)
                paint(p)

        def reset(p=part):
            put_detail(p, "color", "")
            paint(p)
        ttk.Button(r2, text="변경", width=6, command=pick).pack(side="left", padx=4)
        ttk.Button(r2, text="기본", width=6, command=reset).pack(side="left")
        paint()

    # --- 가로 간격 ---
    r = ttk.Frame(box)
    r.pack(fill="x", pady=(8, 2))
    ttk.Label(r, text="가로 간격(칸 안쪽 좌우 여백, px)").pack(side="left")
    pad = tk.StringVar(value=str(st.get("detail_pad_x", 6)))

    def on_pad():
        try:
            put("detail_pad_x", max(0, min(30, int(pad.get()))))
        except ValueError:
            pass
    ps = ttk.Spinbox(r, from_=0, to=30, width=4, textvariable=pad, command=on_pad)
    ps.pack(side="left", padx=6)
    ps.bind("<Return>", lambda _e: on_pad())
    ps.bind("<FocusOut>", lambda _e: on_pad())

    # --- 열별 정렬 ---
    ttk.Label(box, text="열별 정렬 (컬럼명과 기록에 함께 적용)").pack(anchor="w", pady=(8, 0))
    al = ttk.Frame(box)
    al.pack(fill="x", pady=(2, 4))
    align_vars = {}
    for i, (key, default) in enumerate(COLS):
        ttk.Label(al, text=default, width=7, anchor="center").grid(row=0, column=i, padx=2)
        v = tk.StringVar(value=ALIGN_KO.get(st.get(f"detail_align_{key}", "center"), "가운데"))
        align_vars[key] = v
        c = ttk.Combobox(al, textvariable=v, values=list(ALIGN_KO.values()), width=6, state="readonly")
        c.grid(row=1, column=i, padx=2)
        c.bind("<<ComboboxSelected>>",
               lambda _e, k=key, vv=v: put(f"detail_align_{k}", KO_ALIGN.get(vv.get(), "center")))

    def reset_all():
        for key, _d in COLS:
            st.pop(f"detail_name_{key}", None)
            st.pop(f"detail_align_{key}", None)
            name_vars[key].set("")
            align_vars[key].set("가운데")
        for p in ("head", "body"):
            st.pop(f"detail_{p}_family", None)
        st.pop("detail_pad_x", None)
        pad.set("6")
        save_settings(st)
        refresh()
    ttk.Button(box, text="컬럼명·간격·정렬 기본값으로", command=reset_all).pack(anchor="w", pady=(4, 0))
    ttk.Label(box, text="(글꼴 종류를 '(기본)'으로 바꾸려면 위 목록에서 '(기본)'을 고르세요)",
              foreground="gray").pack(anchor="w", pady=(2, 0))
