# -*- coding: utf-8 -*-
"""휴가(근무)통계 창: [휴가] 탭(재적 인원 x 휴가 항목 일수/건수)과 [시간외 근무] 탭(근무 항목 건수/시간).

- 앱에서: 금일 근무자 현황의 [휴가(근무)통계] 버튼 (patch_leave_stats_button.py 적용 후)
- 단독 실행: python leave_stats_window.py
필요 파일: 같은 폴더의 leave_stats.py, leave_days.py (집계 규칙은 leave_stats.py 설명 참고)
"""
import datetime as dt
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

import leave_stats as LS


def _period(year, month_text):
    if month_text == "전체":
        return dt.date(year, 1, 1), dt.date(year, 12, 31), str(year)
    m = int(month_text.replace("월", ""))
    end = dt.date(year + (m == 12), m % 12 + 1, 1) - dt.timedelta(1)
    return dt.date(year, m, 1), end, f"{year}-{m:02d}"


def _line_xs(widths, first_frac, view_w):
    """각 열의 오른쪽 경계 x 좌표 (가로 스크롤 반영, 보이는 범위 안의 것만)"""
    off = first_frac * sum(widths)
    xs, acc = [], 0
    for w in widths:
        acc += w
        x = acc - off
        if 0 < x < view_w:
            xs.append(int(x))
    return xs


def _faint_color(tree):
    """표 배경과 글자색을 섞어 흐릿한 경계선 색을 만든다 (밝은/어두운 테마 모두 대응)"""
    try:
        st = ttk.Style(tree)
        bg = st.lookup("Treeview", "fieldbackground") or st.lookup("Treeview", "background") or "white"
        fg = st.lookup("Treeview", "foreground") or "black"
        c1 = [v // 256 for v in tree.winfo_rgb(bg)]
        c2 = [v // 256 for v in tree.winfo_rgb(fg)]
        return "#%02x%02x%02x" % tuple(int(a * 0.84 + b * 0.16) for a, b in zip(c1, c2))
    except tk.TclError:
        return "#d9d9d9"


def _make_tree(parent, cols, first_w, col_w):
    box = ttk.Frame(parent)
    box.pack(fill="both", expand=True)
    tree = ttk.Treeview(box, columns=cols, show="headings", selectmode="browse")
    for c in cols:
        tree.heading(c, text=c)
        tree.column(c, width=first_w if c == cols[0] else col_w, minwidth=50, anchor="center", stretch=False)
    vsb = ttk.Scrollbar(box, orient="vertical", command=tree.yview)
    hsb = ttk.Scrollbar(box, orient="horizontal", command=tree.xview)
    lines = []

    def update_lines(*_):
        try:
            widths = [int(tree.column(c, "width")) for c in cols]
            xs = _line_xs(widths, tree.xview()[0], tree.winfo_width())
            color = _faint_color(tree)
            while len(lines) < len(xs):
                lines.append(tk.Frame(tree, width=1, bd=0, highlightthickness=0))
            for i, fr in enumerate(lines):
                if i < len(xs):
                    fr.configure(bg=color)
                    fr.place(x=xs[i] - 1, y=0, width=1, relheight=1)
                else:
                    fr.place_forget()
        except tk.TclError:
            pass

    def on_xscroll(first, last):
        hsb.set(first, last)
        update_lines()

    tree.configure(yscrollcommand=vsb.set, xscrollcommand=on_xscroll)
    tree.bind("<Configure>", lambda e: tree.after_idle(update_lines))
    tree.grid(row=0, column=0, sticky="nsew")
    vsb.grid(row=0, column=1, sticky="ns")
    hsb.grid(row=1, column=0, sticky="ew")
    box.rowconfigure(0, weight=1)
    box.columnconfigure(0, weight=1)
    tree.after_idle(update_lines)
    return tree


def _build(win, holiday_fn, db_path):
    state = {"days": None, "cnt": None, "label": "", "w_cnt": None, "w_min": None,
             "w_detail": [], "w_missing": 0}
    year_var = tk.StringVar(value=str(dt.date.today().year))
    month_var = tk.StringVar(value="전체")
    mode_var = tk.StringVar(value="일수")
    wmode_var = tk.StringVar(value="함께")
    status = tk.StringVar(value="")
    bold = tkfont.nametofont("TkDefaultFont").copy()
    bold.configure(weight="bold")
    win._bold_font = bold

    def leave_table():
        return state["days"] if mode_var.get() == "일수" else state["cnt"]

    def show_leave():
        table = leave_table()
        if table is None:
            return
        tree.delete(*tree.get_children())
        cell = lambda v: "" if not v else LS._fmt(v)
        for n in LS.ROSTER:
            row = table[n]
            tree.insert("", "end", values=[n] + [cell(row[r]) for r in LS.REASONS]
                        + [cell(sum(row.values()))])
        tot = [sum(table[n][r] for n in LS.ROSTER) for r in LS.REASONS]
        tree.insert("", "end", tags=("total",), values=["합계"] + [cell(v) for v in tot] + [cell(sum(tot))])

    def work_cell(c, m):
        mode = wmode_var.get()
        if not c and not m:
            return ""
        if mode == "건수":
            return f"{c}건" if c else ""
        if mode == "시간":
            return LS.fmt_minutes(m) if m else ""
        return f"{c}건 · {LS.fmt_minutes(m)}"

    def show_work():
        cnt, mins = state["w_cnt"], state["w_min"]
        if cnt is None:
            return
        wtree.delete(*wtree.get_children())
        for n in LS.ROSTER:
            wtree.insert("", "end", values=[n] + [work_cell(cnt[n][w], mins[n][w]) for w in LS.WORK_ITEMS]
                         + [work_cell(sum(cnt[n].values()), sum(mins[n].values()))])
        tc = [sum(cnt[n][w] for n in LS.ROSTER) for w in LS.WORK_ITEMS]
        tm = [sum(mins[n][w] for n in LS.ROSTER) for w in LS.WORK_ITEMS]
        wtree.insert("", "end", tags=("total",), values=["합계"] + [work_cell(c, m) for c, m in zip(tc, tm)]
                     + [work_cell(sum(tc), sum(tm))])
        miss = state["w_missing"]
        wnote.set("건수 · 시간(시:분).  점심시간(12~13시)은 " + ", ".join(LS.NO_LUNCH_DEDUCT) + " 외 항목에서 제외.  행을 더블클릭하면 근무 내역이 열립니다."
                  + (f"  (시작/종료 시간이 없는 {miss}건은 시간 0으로 계산)" if miss else ""))

    def refresh(*_):
        try:
            y = int(year_var.get())
            ps, pe, label = _period(y, month_var.get())
        except ValueError:
            status.set("연도를 숫자로 입력하세요.")
            return
        try:
            days, cnt = LS.compute(ps, pe, holiday_fn, db_path)
            wc, wm, miss, det = LS.compute_work(ps, pe, db_path)
        except Exception as e:
            messagebox.showerror("휴가(근무)통계", f"집계 중 오류가 발생했습니다.\n{e}", parent=win)
            return
        state.update(days=days, cnt=cnt, label=label, w_cnt=wc, w_min=wm, w_missing=miss, w_detail=det)
        status.set(f"{ps} ~ {pe} 집계")
        show_leave()
        show_work()

    def save_csv():
        if state["days"] is None:
            return
        work = nb.index(nb.select()) == 1
        name = f"leave_stats_{state['label']}_" + ("시간외근무" if work else mode_var.get()) + ".csv"
        path = filedialog.asksaveasfilename(parent=win, defaultextension=".csv", initialfile=name,
                                            filetypes=[("CSV 파일", "*.csv")])
        if not path:
            return
        if work:
            LS.write_work_csv(path, state["w_cnt"], state["w_min"])
        else:
            LS.write_csv(path, leave_table())
        status.set(f"저장했습니다: {path}")

    def open_detail(_e=None):
        sel = wtree.selection()
        if not sel:
            return
        name = wtree.item(sel[0], "values")[0]
        if name == "합계":
            return
        rows = [d for d in state["w_detail"] if d[0] == name]
        dw = tk.Toplevel(win)
        dw.title(f"{name} 근무 내역 ({state['label']})")
        dw.geometry("720x360")
        cols = ("항목", "일자", "시간", "근무 시간", "제목")
        t = _make_tree(dw, cols, 90, 110)
        t.column("제목", width=240, anchor="w")
        for d in rows:
            t.insert("", "end", values=d[1:])
        ttk.Label(dw, text=f"총 {len(rows)}건", padding=6).pack(anchor="w")

    top = ttk.Frame(win, padding=(8, 8, 8, 4))
    top.pack(fill="x")
    ttk.Label(top, text="연도").pack(side="left")
    ttk.Spinbox(top, from_=2000, to=2100, width=6, textvariable=year_var,
                command=refresh).pack(side="left", padx=(4, 10))
    ttk.Label(top, text="월").pack(side="left")
    cb = ttk.Combobox(top, textvariable=month_var, width=6, state="readonly",
                      values=["전체"] + [f"{m}월" for m in range(1, 13)])
    cb.pack(side="left", padx=(4, 12))
    cb.bind("<<ComboboxSelected>>", refresh)
    ttk.Button(top, text="CSV 저장", command=save_csv).pack(side="right")
    ttk.Button(top, text="새로고침", command=refresh).pack(side="right", padx=(0, 6))

    nb = ttk.Notebook(win)
    nb.pack(fill="both", expand=True, padx=8)
    tab1 = ttk.Frame(nb, padding=(0, 6, 0, 0))
    tab2 = ttk.Frame(nb, padding=(0, 6, 0, 0))
    nb.add(tab1, text="휴가")
    nb.add(tab2, text="시간외 근무")

    bar = ttk.Frame(tab1)
    bar.pack(fill="x")
    for text in ("일수", "건수"):
        ttk.Radiobutton(bar, text=text, value=text, variable=mode_var,
                        command=show_leave).pack(side="left", padx=(0, 6))
    wt = ", ".join(f"{k} {v:g}일" for k, v in LS.WEIGHT.items())
    ttk.Label(tab1, foreground="gray", wraplength=1100, justify="left",
              text=f"토·일·명절·국경일은 제외, 같은 날 중복은 1회, 일수 가중치: {wt}, 그 외 하루 = 1일"
              ).pack(anchor="w", pady=(2, 4))
    tree = _make_tree(tab1, ["이름"] + LS.REASONS + ["합계"], 80, 66)
    tree.tag_configure("total", font=bold)

    wbar = ttk.Frame(tab2)
    wbar.pack(fill="x")
    for text in ("함께", "건수", "시간"):
        ttk.Radiobutton(wbar, text=text, value=text, variable=wmode_var,
                        command=show_work).pack(side="left", padx=(0, 6))
    wnote = tk.StringVar(value="")
    ttk.Label(tab2, textvariable=wnote, foreground="gray", wraplength=1100,
              justify="left").pack(anchor="w", pady=(2, 4))
    wtree = _make_tree(tab2, ["이름"] + LS.WORK_ITEMS + ["합계"], 80, 120)
    wtree.tag_configure("total", font=bold)
    wtree.bind("<Double-1>", open_detail)

    ttk.Label(win, textvariable=status, padding=(8, 4, 8, 8)).pack(anchor="w")
    refresh()


def open_leave_stats(parent, holiday_fn=None, db_path=None):
    old = getattr(parent, "_leave_stats_win", None)
    try:
        if old is not None and old.winfo_exists():
            old.lift()
            old.focus_force()
            return old
    except tk.TclError:
        pass
    if holiday_fn is None:
        holiday_fn, _ = LS._load_holiday_func()
    win = tk.Toplevel(parent)
    parent._leave_stats_win = win
    win.title("휴가(근무)통계")
    win.geometry("1240x600")
    _build(win, holiday_fn, db_path or LS.DB_PATH)
    return win


if __name__ == "__main__":
    root = tk.Tk()
    root.title("휴가(근무)통계")
    root.geometry("1240x600")
    fn, _src = LS._load_holiday_func()
    _build(root, fn, LS.DB_PATH)
    root.mainloop()
