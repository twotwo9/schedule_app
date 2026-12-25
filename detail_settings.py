# -*- coding: utf-8 -*-
"""설정 > 화면 설정 > 상세 현황 글꼴 아래의 '상세 현황 표 설정' (컬럼명, 가로 간격, 컬럼별 정렬).
글꼴 크기/굵기/색은 바로 위의 '상세 현황 글꼴' 항목에서 설정한다.
변경 즉시 상세 현황에 적용되고 설정 파일(settings.json)에 저장된다."""
import tkinter as tk
from tkinter import ttk

from settings_io import save_settings

COLS = (("no", "연번"), ("time", "시간"), ("title", "제목"), ("reason", "사유"), ("memo", "메모"))
ALIGN_KO = {"left": "왼쪽", "center": "가운데", "right": "오른쪽", "lcenter": "좌중간"}
KO_ALIGN = {v: k for k, v in ALIGN_KO.items()}


def build_detail_table_settings(app, parent):
    """parent(화면 설정 탭)에 '상세 현황 표 설정' 영역을 만든다"""
    st = app.settings
    box = ttk.LabelFrame(parent, text="상세 현황 표 설정 (변경 즉시 적용·저장)", padding=10)
    box.pack(fill="x", pady=(14, 0))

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

    # --- 컬럼별 정렬 (컬럼명 / 기록 따로) ---
    ttk.Label(box, text="컬럼별 정렬").pack(anchor="w", pady=(8, 0))
    ttk.Label(box, text="좌중간: 첫 줄은 가운데, 둘째 줄부터는 첫 줄의 첫 글자 위치에 맞춰 왼쪽 정렬",
              foreground="gray", wraplength=360, justify="left").pack(anchor="w")
    align_vars = {}
    for kind, label, prefix in (("head", "컬럼명", "detail_halign_"), ("body", "기록", "detail_align_")):
        ttk.Label(box, text=label).pack(anchor="w", pady=(4, 0))
        al = ttk.Frame(box)
        al.pack(fill="x", pady=(0, 2))
        for i, (key, default) in enumerate(COLS):
            ttk.Label(al, text=default, width=7, anchor="center").grid(row=0, column=i, padx=2)
            v = tk.StringVar(value=ALIGN_KO.get(st.get(prefix + key, "center"), "가운데"))
            align_vars[(prefix, key)] = v
            c = ttk.Combobox(al, textvariable=v, values=list(ALIGN_KO.values()), width=7, state="readonly")
            c.grid(row=1, column=i, padx=2)
            c.bind("<<ComboboxSelected>>",
                   lambda _e, pk=prefix + key, vv=v: put(pk, KO_ALIGN.get(vv.get(), "center")))

    def reset_all():
        for key, _d in COLS:
            st.pop(f"detail_name_{key}", None)
            st.pop(f"detail_align_{key}", None)
            st.pop(f"detail_halign_{key}", None)
            name_vars[key].set("")
            align_vars[("detail_align_", key)].set("가운데")
            align_vars[("detail_halign_", key)].set("가운데")
        for p in ("head", "body"):
            st.pop(f"detail_{p}_family", None)
        st.pop("detail_pad_x", None)
        pad.set("6")
        save_settings(st)
        refresh()
    ttk.Button(box, text="컬럼명·간격·정렬 기본값으로", command=reset_all).pack(anchor="w", pady=(4, 0))
