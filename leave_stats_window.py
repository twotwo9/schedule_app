# -*- coding: utf-8 -*-
"""휴가(근무)통계 창: [휴가] 탭(재적 인원 x 휴가 항목 일수/건수), [시간외 근무] 탭(근무 항목 건수/시간),
[조퇴 정산] 탭(조퇴 시간+반가 누적, 8시간마다 휴가 1일 차감).

- 앱에서: 금일 근무자 현황의 [휴가(근무)통계] 버튼 (patch_leave_stats_button.py 적용 후)
- 단독 실행: python leave_stats_window.py
필요 파일: 같은 폴더의 leave_stats.py, leave_days.py, import_quota.py, xlsx_writer.py (집계 규칙은 leave_stats.py 설명 참고)
"""
import datetime as dt
import json
import os
import re
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

import leave_stats as LS


try:
    import win_titlebar            # 제목 표시줄 색을 메인 화면과 맞춤 (없으면 건너뜀)
except ImportError:
    win_titlebar = None

from table_design import DESIGN, build_table_tab

_GEO = re.compile(r"^(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$")


def _safe_geometry(win, geo):
    """저장된 창 크기/위치. 화면 밖으로 나가 있으면 위치는 버리고 크기만 쓴다"""
    m = _GEO.match(str(geo or ""))
    if not m:
        return None
    w, h, x, y = (int(v) for v in m.groups())
    if w < 600 or h < 300:
        return None
    try:
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    except tk.TclError:
        return f"{w}x{h}"
    if -w + 100 < x < sw - 100 and -10 <= y < sh - 100:
        return f"{w}x{h}+{x}+{y}"
    return f"{w}x{h}"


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
    tree = ttk.Treeview(box, columns=cols, show="headings", selectmode="browse", style="Stats.Treeview")
    for c in cols:
        tree.heading(c, text=c)
        tree.column(c, width=first_w if c == cols[0] else col_w, minwidth=50, anchor="center", stretch=False)
    vsb = ttk.Scrollbar(box, orient="vertical", command=tree.yview)
    hsb = ttk.Scrollbar(box, orient="horizontal", command=tree.xview)
    vlines, hlines, pending = [], [], [False]

    def place_lines(pool, positions, make_kw):
        for i, fr in enumerate(pool):
            if i < len(positions):
                fr.configure(bg=make_kw["color"])
                fr.place(**make_kw["fn"](positions[i]))
            else:
                fr.place_forget()

    def update_lines(*_):
        pending[0] = False
        try:
            o = DESIGN.o
            xs, ys = [], []
            if o["v_show"]:
                widths = [int(tree.column(c, "width")) for c in cols]
                xs = _line_xs(widths, tree.xview()[0], tree.winfo_width())
            if o["h_show"]:
                for iid in tree.get_children(""):
                    bb = tree.bbox(iid)
                    if bb:
                        ys.append(bb[1] + bb[3] - int(o["h_width"]))
            while len(vlines) < len(xs):
                vlines.append(tk.Frame(tree, bd=0, highlightthickness=0))
            while len(hlines) < len(ys):
                hlines.append(tk.Frame(tree, bd=0, highlightthickness=0))
            vw, hw = int(o["v_width"]), int(o["h_width"])
            place_lines(vlines, xs, {"color": DESIGN.line_color(tree, "v"),
                                     "fn": lambda x: dict(x=x - vw, y=0, width=vw, relheight=1)})
            place_lines(hlines, ys, {"color": DESIGN.line_color(tree, "h"),
                                     "fn": lambda y: dict(x=0, y=y, relwidth=1, height=hw)})
        except tk.TclError:
            pass

    def schedule():
        if not pending[0]:
            pending[0] = True
            tree.after_idle(update_lines)

    def on_xscroll(first, last):
        hsb.set(first, last)
        schedule()

    def on_yscroll(first, last):
        vsb.set(first, last)
        schedule()

    orig_insert, orig_delete = tree.insert, tree.delete

    def insert(parent, index, **kw):
        if DESIGN.o["stripe"] and len(tree.get_children(parent)) % 2 == 1:
            tags = kw.get("tags") or ()
            kw["tags"] = ((tags,) if isinstance(tags, str) else tuple(tags)) + ("stripe",)
        iid = orig_insert(parent, index, **kw)
        schedule()
        return iid

    def delete(*items):
        orig_delete(*items)
        schedule()
    tree.insert, tree.delete = insert, delete
    tree._update_lines = update_lines

    tree.configure(yscrollcommand=on_yscroll, xscrollcommand=on_xscroll)
    tree.bind("<Configure>", lambda e: schedule())
    tree.bind("<ButtonRelease-1>", lambda e: schedule(), add="+")
    tree.grid(row=0, column=0, sticky="nsew")
    vsb.grid(row=0, column=1, sticky="ns")
    hsb.grid(row=1, column=0, sticky="ew")
    box.rowconfigure(0, weight=1)
    box.columnconfigure(0, weight=1)
    DESIGN.register(tree, cols)
    schedule()
    return tree


def _build(win, holiday_fn, db_path):
    sdir = os.path.dirname(os.path.abspath(db_path))

    def tb(window):
        try:                                   # 창 가장자리가 기본 흰색으로 비치지 않게 현재 테마 배경으로
            bgc = ttk.Style(window).lookup("TFrame", "background")
            if bgc:
                window.configure(bg=bgc)
        except tk.TclError:
            pass
        if win_titlebar is not None:
            win_titlebar.apply_soon(window, sdir, border=True)
    tb(win)

    state = {"days": None, "cnt": None, "label": "", "w_cnt": None, "w_min": None,
             "w_detail": [], "w_missing": 0, "early": {}, "early_items": {}, "e_sum": None, "year": dt.date.today().year,
             "ydays": None}
    year_var = tk.StringVar(value=str(dt.date.today().year))
    month_var = tk.StringVar(value="전체")
    mode_var = tk.StringVar(value="일수")
    wmode_var = tk.StringVar(value="함께")
    qmode_var = tk.StringVar(value="사용/잔여")
    sheetdata = {}

    def record(tr, key, cols):
        """표에 넣는 값을 엑셀 저장용으로 기록해 둔다"""
        sheetdata[key] = (list(cols), [])
        orig_insert, orig_delete = tr.insert, tr.delete

        def ins(parent, index, **kw):
            if "values" in kw:
                sheetdata[key][1].append([str(v) for v in kw["values"]])
            return orig_insert(parent, index, **kw)

        def dele(*a):
            sheetdata[key][1].clear()
            return orig_delete(*a)
        tr.insert, tr.delete = ins, dele
    status = tk.StringVar(value="")
    bold = tkfont.nametofont("TkDefaultFont").copy()
    bold.configure(weight="bold")
    win._bold_font = bold

    def leave_table():
        return state["days"] if mode_var.get() == "일수" else state["cnt"]

    def leave_override():
        """일수 보기에서는 조퇴를 일수 대신 시간(H)으로 표시"""
        if mode_var.get() != "일수":
            return {}
        ov, tot = {}, {}
        for (n, item), m in state["early_items"].items():
            if m:
                ov[(n, item)] = LS.fmt_hours(m)
                tot[item] = tot.get(item, 0) + m
        for item, m in tot.items():
            ov[("합계", item)] = LS.fmt_hours(m)
        return ov

    def show_leave():
        table = leave_table()
        if table is None:
            return
        ov = leave_override()
        tree.delete(*tree.get_children())
        cell = lambda v: "" if not v else LS._fmt(v)
        for n in LS.ROSTER:
            row = table[n]
            tree.insert("", "end", values=[n] + [ov.get((n, r), cell(row[r])) for r in LS.REASONS]
                        + [cell(sum(row.values()))])
        tot = [sum(table[n][r] for n in LS.ROSTER) for r in LS.REASONS]
        tree.insert("", "end", tags=("total",), values=["합계"]
                    + [ov.get(("합계", r), cell(v)) for r, v in zip(LS.REASONS, tot)] + [cell(sum(tot))])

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
        wnote.set("건수 · 시간(시:분).  점심시간(12~13시)은 " + ", ".join(LS.NO_LUNCH_DEDUCT)
                  + " 외 항목에서 제외.  행을 더블클릭하면 근무 내역이 열립니다."
                  + (f"  (시작/종료 시간이 없는 {miss}건은 시간 0으로 계산)" if miss else ""))

    def show_early():
        sm = state["e_sum"]
        if sm is None:
            return
        etree.delete(*etree.get_children())
        adj = [a for a in LS.load_adjust(db_path) if a.get("year") == state["year"]]
        for n in LS.ROSTER:
            s = sm[n]
            hist = ", ".join(f"{a['item']} {a['days']:g}일({a['date'][5:].replace('-', '/')})"
                             for a in adj if a.get("name") == n)
            etree.insert("", "end", tags=("ready",) if s["can"] >= 1 else (), values=[
                n, LS.fmt_hours(s["early"]) if s["early"] else "", LS.fmt_hours(s["half"]) if s["half"] else "",
                LS.fmt_hours(s["total"]) if s["total"] else "", f"{s['done']:g}일" if s["done"] else "",
                f"{s['can']:g}일" if s["can"] else "", LS.fmt_hours(s["rest"]) if s["rest"] > 0 else "", hist])

    q_items = LS.quota_items(LS.load_quota(db_path))

    def show_quota():
        if state["ydays"] is None:
            return
        quota, adj, staff = LS.load_quota(db_path), LS.load_adjust(db_path), LS.load_staff(db_path)
        year, mode = state["year"], qmode_var.get()
        qtree.delete(*qtree.get_children())
        cell = lambda v: "" if v is None else LS._fmt(v)
        for n in LS.ROSTER:
            hire, kids, mon = staff.get(n, ("", "", ""))
            vals = []
            neg = False
            for it in q_items:
                q = quota.get((n, it))
                used = state["ydays"].get(n, {}).get(it, 0) + sum(
                    a.get("days", 0) for a in adj
                    if a.get("name") == n and a.get("item") == it and a.get("year") == year)
                rest = None if q is None else q - used
                neg = neg or (rest is not None and rest < 0)
                if mode == "부여":
                    vals.append(cell(q))
                elif mode == "사용":
                    vals.append(cell(used) if used else "")
                elif mode == "잔여":
                    vals.append(cell(rest))
                elif mode == "사용/부여":                # 예: 2/3 (3일 중 2일 사용)
                    vals.append("" if q is None and not used else f"{cell(used) or 0}/{cell(q) or '-'}")
                else:                                   # 사용/잔여를 한 칸에 (예: 3/2)
                    vals.append("" if q is None and not used else f"{cell(used) or 0}/{cell(rest) or '-'}")
            qtree.insert("", "end", tags=("neg",) if neg else (),
                         values=[n, hire, kids, f"{mon}월" if mon else ""] + vals)
        try:
            qnote.set(f"{year}년 기준. 부여 = 휴가총괄 시트의 총일수(leave_quota.txt), 사용 = 달력에 기록된 일수 + 조퇴 차감, "
                      f"잔여 = 부여 - 사용(부여 일수가 없으면 빈칸). '사용/잔여'는 한 칸에 사용/잔여 순서로 표시(예: 3/2). 칸을 더블클릭하면 사용 내역이 열립니다. 입사일·자녀수·생일월은 staff_info.txt. "
                      f"최종 불러오기: {dt.datetime.fromtimestamp(os.path.getmtime(os.path.join(os.path.dirname(os.path.abspath(db_path)), 'leave_quota.txt'))):%Y-%m-%d %H:%M}")
        except OSError:
            qnote.set(f"{year}년 기준. leave_quota.txt가 없습니다. [휴가총괄 불러오기]로 먼저 불러오세요.")

    def open_quota_detail(e):
        """칸을 더블클릭하면 그 사람/항목의 사용 일수 근거(어떤 일정이 몇 일로 계산됐는지)를 보여 준다"""
        iid, col = qtree.identify_row(e.y), qtree.identify_column(e.x)
        if not iid or not col:
            return
        idx = int(col.lstrip("#")) - 1
        if idx < 4 or idx >= len(qcols):
            return
        name, item, year = qtree.item(iid, "values")[0], qcols[idx], state["year"]
        try:
            rows = LS.leave_detail(name, item, year, holiday_fn, db_path)
        except Exception as ex:
            messagebox.showerror("사용 내역", f"내역을 읽지 못했습니다.\n{ex}", parent=win)
            return
        total = sum(r[1] for r in rows)
        quota = LS.load_quota(db_path).get((name, item))
        dlg = tk.Toplevel(win)
        tb(dlg)
        dlg.title(f"{name} · {item} 사용 내역 ({year})")
        dlg.geometry("760x340")
        dlg.transient(win)
        t = _make_tree(dlg, ("일자", "센 일수", "제외된 날(휴일)", "제목"), 170, 110)
        t.column("제외된 날(휴일)", width=230, anchor="w")
        t.column("제목", width=200, anchor="w")
        for r_ in rows:
            t.insert("", "end", values=(r_[0], LS._fmt(r_[1]), r_[2], r_[3]))
        q_txt = "미기록" if quota is None else LS._fmt(quota)
        ttk.Label(dlg, padding=6, text=f"사용 합계 {LS._fmt(total)}일  ·  부여 {q_txt}일"
                  + ("" if quota is None else f"  ·  잔여 {LS._fmt(quota - total)}일")).pack(anchor="w")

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
            early, edet = LS.compute_early(ps, pe, db_path)
            e_sum = LS.early_summary(y, db_path)
            ydays = days if month_var.get() == "전체" else LS.compute(
                dt.date(y, 1, 1), dt.date(y, 12, 31), holiday_fn, db_path)[0]
        except Exception as e:
            messagebox.showerror("휴가(근무)통계", f"집계 중 오류가 발생했습니다.\n{e}", parent=win)
            return
        state.update(days=days, cnt=cnt, label=label, w_cnt=wc, w_min=wm, w_missing=miss, w_detail=det,
                     early=early, early_items=LS.early_by_item(edet), e_sum=e_sum, year=y, ydays=ydays)
        status.set(f"{ps} ~ {pe} 집계")
        show_leave()
        show_work()
        show_early()
        show_quota()
        remember()

    def save_excel():
        """4개 탭의 표를 한 엑셀 파일(탭마다 시트)로 저장. 지금 보고 있는 탭이 열린 상태로 저장됨"""
        if state["days"] is None:
            return
        import xlsx_writer
        path = filedialog.asksaveasfilename(
            parent=win, defaultextension=".xlsx", filetypes=[("엑셀 파일", "*.xlsx")],
            initialfile=f"휴가(근무)통계_{state['label']}.xlsx")
        if not path:
            return
        order = ("시간외 근무", "휴가", "조퇴 정산", "휴가총괄")
        sheets = [(k, sheetdata[k][0], sheetdata[k][1]) for k in order if k in sheetdata]
        try:
            xlsx_writer.save_xlsx(path, sheets, active=nb.index(nb.select()))
        except OSError as e:
            messagebox.showerror("엑셀 저장", f"저장하지 못했습니다.\n(엑셀에서 같은 파일이 열려 있으면 닫고 다시 시도하세요)\n{e}", parent=win)
            return
        status.set(f"엑셀로 저장했습니다: {path}")

    def open_detail(_e=None):
        sel = wtree.selection()
        if not sel:
            return
        name = wtree.item(sel[0], "values")[0]
        if name == "합계":
            return
        rows = [d for d in state["w_detail"] if d[0] == name]
        dw = tk.Toplevel(win)
        tb(dw)
        dw.title(f"{name} 근무 내역 ({state['label']})")
        dw.geometry("720x360")
        cols = ("항목", "일자", "시간", "근무 시간", "제목")
        t = _make_tree(dw, cols, 90, 110)
        t.column("제목", width=240, anchor="w")
        for d in rows:
            t.insert("", "end", values=d[1:])
        ttk.Label(dw, text=f"총 {len(rows)}건", padding=6).pack(anchor="w")

    def selected_name():
        sel = etree.selection()
        if not sel:
            messagebox.showinfo("조퇴 정산", "표에서 인원을 먼저 선택하세요.", parent=win)
            return None
        return etree.item(sel[0], "values")[0]

    def open_deduct():
        name = selected_name()
        if not name:
            return
        s = state["e_sum"][name]
        year = state["year"]
        if s["can"] < 1:
            messagebox.showinfo(
                "조퇴 정산", f"{name}: 조퇴·반가 누적 {LS.fmt_hours(s['total'])}, 차감 완료 {s['done']:g}일.\n"
                f"아직 차감할 수 있는 8시간이 쌓이지 않았습니다.", parent=win)
            return
        try:
            used = LS.compute(dt.date(year, 1, 1), dt.date(year, 12, 31), holiday_fn, db_path)[0]
        except Exception as e:
            messagebox.showerror("조퇴 정산", f"휴가 사용 일수를 읽지 못했습니다.\n{e}", parent=win)
            return
        quota, adj = LS.load_quota(db_path), LS.load_adjust(db_path)
        items = LS.DEDUCT_ORDER + [LS.LAST_ITEM]
        rem = {it: LS.remaining_days(name, it, year, used, quota, adj) for it in items}
        dlg = tk.Toplevel(win)
        tb(dlg)
        dlg.title(f"조퇴 차감 - {name}")
        dlg.transient(win)
        body = ttk.Frame(dlg, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"{name}  조퇴 {LS.fmt_hours(s['early'])} + 반가 {LS.fmt_hours(s['half'])} = 누적 {LS.fmt_hours(s['total'])}  ·  차감 가능 {s['can']:g}일").pack(anchor="w")
        ttk.Label(body, text=f"{LS.HOURS_PER_DAY}시간(1일)을 차감할 휴가를 선택하세요.",
                  foreground="gray").pack(anchor="w", pady=(2, 8))
        choice = tk.StringVar(value="")
        first = None
        for it in items:
            r_ = rem[it]
            ok = r_ is None or r_ > 0
            note = "부여 일수 미기록" if r_ is None else f"잔여 {r_:g}일"
            ttk.Radiobutton(body, text=f"{it}  -  {note}", value=it, variable=choice,
                            state="normal" if ok else "disabled").pack(anchor="w", pady=1)
            if ok and first is None and it != LS.LAST_ITEM:
                first = it
        if first is None and (rem[LS.LAST_ITEM] is None or rem[LS.LAST_ITEM] > 0):
            first = LS.LAST_ITEM          # 다른 휴가가 모두 선택 불가일 때만 기본 선택
        if first:
            choice.set(first)

        def do():
            it = choice.get()
            if not it:
                messagebox.showwarning("조퇴 정산", "차감할 휴가를 선택하세요.", parent=dlg)
                return
            LS.add_adjust(db_path, name, year, it, 1.0)
            dlg.destroy()
            refresh()
            status.set(f"{name}: {it} 1일 차감 기록 완료")

        bar2 = ttk.Frame(body)
        bar2.pack(fill="x", pady=(10, 0))
        ttk.Button(bar2, text="1일 차감", command=do).pack(side="right")
        ttk.Button(bar2, text="닫기", command=dlg.destroy).pack(side="right", padx=(0, 6))

    def open_history():
        name = selected_name()
        if not name:
            return
        year = state["year"]
        dlg = tk.Toplevel(win)
        tb(dlg)
        dlg.title(f"차감 내역 - {name} ({year})")
        dlg.geometry("460x320")
        dlg.transient(win)
        t = _make_tree(dlg, ("기록일", "항목", "차감 일수"), 110, 120)
        ids = {}

        def fill():
            t.delete(*t.get_children())
            ids.clear()
            for a in LS.load_adjust(db_path):
                if a.get("name") == name and a.get("year") == year:
                    iid = t.insert("", "end", values=(a["date"], a["item"], f"{a['days']:g}일"))
                    ids[iid] = a["id"]

        def cancel():
            sel = t.selection()
            if not sel:
                return
            if messagebox.askyesno("차감 취소", "선택한 차감 기록을 취소할까요?\n(해당 휴가가 다시 복구됩니다)", parent=dlg):
                LS.remove_adjust(db_path, ids[sel[0]])
                fill()
                refresh()

        fill()
        ttk.Button(dlg, text="선택 기록 취소", command=cancel).pack(anchor="e", padx=8, pady=8)

    def import_sheet(owner=None):
        owner = owner or win
        """휴가현황 엑셀(또는 CSV)을 선택해 '휴가총괄' 시트의 총일수/입사일 등을 불러온다"""
        path = filedialog.askopenfilename(
            parent=owner, title="휴가현황 엑셀 파일 선택 ('휴가총괄' 시트를 읽습니다)",
            filetypes=[("엑셀/CSV", "*.xls *.xlsx *.xlsm *.csv"), ("모든 파일", "*.*")])
        if not path:
            return
        try:
            import import_quota as IQ
            rows = IQ.read_rows(path)
        except ImportError:
            messagebox.showerror(
                "휴가총괄 불러오기", "엑셀을 읽는 모듈(.xls: xlrd, .xlsx: openpyxl)이 없습니다.\n"
                "엑셀에서 '휴가총괄' 시트를 CSV로 저장한 뒤 그 파일을 선택하세요.", parent=owner)
            return
        except Exception as e:
            messagebox.showerror("휴가총괄 불러오기", f"파일을 읽지 못했습니다.\n{e}", parent=owner)
            return
        if not rows:
            messagebox.showwarning("휴가총괄 불러오기", "'휴가총괄' 시트를 찾지 못했습니다.", parent=owner)
            return
        try:
            data = IQ.parse_any(rows)
        except Exception as e:
            messagebox.showerror("휴가총괄 불러오기", f"시트 형식을 읽지 못했습니다.\n{e}", parent=owner)
            return
        n_items = sum(len(x[4]) for x in data)
        folder = os.path.dirname(os.path.abspath(db_path))
        if not messagebox.askyesno(
                "휴가총괄 불러오기",
                f"{os.path.basename(path)}\n{len(data)}명, 총일수 {n_items}건을 읽었습니다.\n\n"
                "leave_quota.txt(부여 일수)와 staff_info.txt(입사일·자녀수·생일월)를 이 내용으로 바꿉니다.\n"
                "기존 파일은 .bak 으로 백업됩니다. 계속할까요?", parent=owner):
            return
        try:
            lines = IQ.write_outputs(data, folder)
        except OSError as e:
            messagebox.showerror("휴가총괄 불러오기", f"저장하지 못했습니다.\n{e}", parent=owner)
            return
        messagebox.showinfo("휴가총괄 불러오기", "\n".join(lines[:12]), parent=owner)
        status.set("휴가총괄에서 부여 일수를 불러왔습니다.")
        refresh()

    cfg_path = os.path.join(os.path.dirname(os.path.abspath(db_path)), "leave_stats_settings.json")
    try:
        with open(cfg_path, encoding="utf-8") as f:
            cfg = json.load(f)
        if not isinstance(cfg, dict):
            cfg = {}
    except (OSError, ValueError):
        cfg = {}
    ready_font = tkfont.nametofont("TkDefaultFont").copy()
    win._ready_font = ready_font

    def save_cfg():
        try:
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    DESIGN.load(cfg.get("table"), cfg.get("table_preset"))

    def save_design():
        cfg["table"] = dict(DESIGN.o)
        cfg["table_preset"] = DESIGN.preset
        save_cfg()
    DESIGN.save = save_design

    def apply_ready_style():
        """조퇴 정산 탭에서 차감 가능한 줄의 색상/굵기/크기 적용 + 표 디자인(행 높이 등) 다시 적용"""
        ready_font.configure(size=cfg.get("ready_size") or DESIGN.body_size(),
                             weight="bold" if cfg.get("ready_bold", True) else "normal")
        bold.configure(size=DESIGN.body_size())
        etree.tag_configure("ready", font=ready_font, foreground=cfg.get("ready_color") or "")
        try:
            DESIGN.ready_lh = ready_font.metrics("linespace")
            DESIGN.apply(win)
        except tk.TclError:
            pass
    DESIGN.on_change = apply_ready_style

    def open_settings():
        old = getattr(win, "_stats_cfg_win", None)
        try:
            if old is not None and old.winfo_exists():
                old.lift()
                return
        except tk.TclError:
            pass
        dlg = tk.Toplevel(win)
        tb(dlg)
        win._stats_cfg_win = dlg
        dlg.title("설정")
        dlg.transient(win)
        try:
            dlg.geometry(f"600x{min(720, win.winfo_screenheight() - 120)}")
        except tk.TclError:
            pass
        tabs = ttk.Notebook(dlg)
        tabs.pack(fill="both", expand=True, padx=8, pady=(8, 0))
        body = ttk.Frame(tabs, padding=12)
        tabs.add(body, text="기본")
        tab_table = ttk.Frame(tabs)
        tabs.add(tab_table, text="표 설정")
        build_table_tab(tab_table, dlg, DESIGN, _make_tree, bold)
        box1 = ttk.LabelFrame(body, text="휴가총괄", padding=8)
        box1.pack(fill="x")
        ttk.Label(box1, foreground="gray", wraplength=360, justify="left",
                  text="휴가현황 엑셀의 '휴가총괄' 시트에서 부여 일수, 입사일, 자녀수, 생일월을 불러옵니다."
                  ).pack(anchor="w")
        ttk.Button(box1, text="휴가총괄 불러오기", command=lambda: import_sheet(dlg)).pack(anchor="w", pady=(6, 0))

        box2 = ttk.LabelFrame(body, text="조퇴 정산 - 차감 가능한 줄 표시", padding=8)
        box2.pack(fill="x", pady=(10, 0))
        base_size = abs(int(tkfont.nametofont("TkDefaultFont").cget("size")))
        row = ttk.Frame(box2)
        row.pack(fill="x")
        size_var = tk.StringVar(value=str(cfg.get("ready_size") or base_size))
        bold_var = tk.BooleanVar(value=bool(cfg.get("ready_bold", True)))
        preview = tk.Label(box2, text="이름  차감 가능 1일  (미리보기)", anchor="w")

        def refresh_preview():
            preview.configure(font=ready_font, fg=cfg.get("ready_color") or "black")

        def changed():
            apply_ready_style()
            refresh_preview()
            save_cfg()

        def on_size(*_):
            try:
                n = max(7, min(24, int(size_var.get())))
            except ValueError:
                return
            cfg["ready_size"] = None if n == base_size else n
            changed()

        def on_bold():
            cfg["ready_bold"] = bold_var.get()
            changed()

        def pick_color():
            from tkinter import colorchooser
            res = colorchooser.askcolor(color=cfg.get("ready_color") or None, parent=dlg, title="색상 선택")
            if res and res[1]:
                cfg["ready_color"] = res[1]
                changed()

        def reset():
            cfg.pop("ready_color", None)
            cfg.pop("ready_size", None)
            cfg["ready_bold"] = True
            size_var.set(str(base_size))
            bold_var.set(True)
            changed()

        ttk.Label(row, text="크기").pack(side="left")
        sp = ttk.Spinbox(row, from_=7, to=24, width=4, textvariable=size_var, command=on_size)
        sp.pack(side="left", padx=(4, 10))
        sp.bind("<Return>", on_size)
        sp.bind("<FocusOut>", on_size)
        try:
            cbold = ttk.Checkbutton(row, text="굵게", variable=bold_var, command=on_bold, style="V.TCheckbutton")
        except tk.TclError:
            cbold = ttk.Checkbutton(row, text="굵게", variable=bold_var, command=on_bold)
        cbold.pack(side="left", padx=(0, 10))
        ttk.Button(row, text="색상", command=pick_color).pack(side="left")
        ttk.Button(row, text="기본", command=reset).pack(side="left", padx=(4, 0))
        preview.pack(fill="x", pady=(8, 0))
        refresh_preview()
        ttk.Button(dlg, text="닫기", command=dlg.destroy).pack(anchor="e", padx=12, pady=8)

    geo = _safe_geometry(win, cfg.get("geometry"))
    if geo:
        win.geometry(geo)
    geo_job = {"id": None}

    def remember(*_):
        """현재 설정 상태(연도/월, 각 탭 보기, 마지막 탭, 창 크기/위치)를 저장"""
        cfg.update(year=year_var.get(), month=month_var.get(), mode_leave=mode_var.get(),
                   mode_work=wmode_var.get(), mode_quota=qmode_var.get())
        try:
            cfg["tab"] = nb.index(nb.select())
            cfg["geometry"] = win.geometry()
        except tk.TclError:
            pass
        save_cfg()

    def on_configure(e):
        if e.widget is not win:
            return
        if geo_job["id"]:
            try:
                win.after_cancel(geo_job["id"])
            except tk.TclError:
                pass
        geo_job["id"] = win.after(700, remember)

    def on_close():
        remember()
        win.destroy()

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
    ttk.Button(top, text="엑셀 저장", command=save_excel).pack(side="right")
    ttk.Button(top, text="설정", command=open_settings).pack(side="right", padx=(0, 6))
    ttk.Button(top, text="새로고침", command=refresh).pack(side="right", padx=(0, 6))

    nb = ttk.Notebook(win)
    nb.pack(fill="both", expand=True, padx=8)
    tab1 = ttk.Frame(nb, padding=(0, 6, 0, 0))
    tab2 = ttk.Frame(nb, padding=(0, 6, 0, 0))
    tab3 = ttk.Frame(nb, padding=(0, 6, 0, 0))
    nb.add(tab2, text="시간외 근무")
    nb.add(tab1, text="휴가")
    nb.add(tab3, text="조퇴 정산")
    tab4 = ttk.Frame(nb, padding=(0, 6, 0, 0))
    nb.add(tab4, text="휴가총괄")

    bar = ttk.Frame(tab1)
    bar.pack(fill="x")
    for text in ("일수", "건수"):
        ttk.Radiobutton(bar, text=text, value=text, variable=mode_var,
                        command=lambda: (show_leave(), remember())).pack(side="left", padx=(0, 6))
    ttk.Label(tab1, foreground="gray", wraplength=1100, justify="left",
              text=f"토·일·명절·국경일은 제외, 같은 날 중복은 1회, 하루 = 1일. 조퇴(남은 시간, 점심 제외)와 "
                   f"반가(1회 {LS.HALF_DAY_HOURS}시간)는 일수 대신 H로 표시하며 '조퇴 정산' 탭에서 {LS.HOURS_PER_DAY}시간마다 1일로 차감합니다."
              ).pack(anchor="w", pady=(2, 4))
    tree = _make_tree(tab1, ["이름"] + LS.REASONS + ["합계"], 80, 66)
    record(tree, "휴가", ["이름"] + LS.REASONS + ["합계"])
    tree.tag_configure("total", font=bold)

    wbar = ttk.Frame(tab2)
    wbar.pack(fill="x")
    for text in ("함께", "건수", "시간"):
        ttk.Radiobutton(wbar, text=text, value=text, variable=wmode_var,
                        command=lambda: (show_work(), remember())).pack(side="left", padx=(0, 6))
    wnote = tk.StringVar(value="")
    ttk.Label(tab2, textvariable=wnote, foreground="gray", wraplength=1100,
              justify="left").pack(anchor="w", pady=(2, 4))
    wtree = _make_tree(tab2, ["이름"] + LS.WORK_ITEMS + ["합계"], 80, 120)
    record(wtree, "시간외 근무", ["이름"] + LS.WORK_ITEMS + ["합계"])
    wtree.tag_configure("total", font=bold)
    wtree.bind("<Double-1>", open_detail)

    ebar = ttk.Frame(tab3)
    ebar.pack(fill="x")
    ttk.Button(ebar, text="선택 인원 차감", command=open_deduct).pack(side="left")
    ttk.Button(ebar, text="차감 내역 / 취소", command=open_history).pack(side="left", padx=(6, 0))
    ttk.Label(tab3, foreground="gray", wraplength=1100, justify="left",
              text=f"조회 연도 기준. 조퇴 시간 = 조퇴 시각 ~ {LS.WORK_END}(점심 12~13시 제외), 반가는 1회 {LS.HALF_DAY_HOURS}시간으로 함께 누적합니다. "
                   f"{LS.HOURS_PER_DAY}시간이 쌓이면 1일 차감 가능(굵게 표시). 월 선택과는 무관합니다. "
                   f"차감할 휴가는 {LS.LAST_ITEM}를 포함해 잔여가 있는 항목 중에서 자유롭게 선택할 수 있습니다. "
                   f"차감 가능한 줄의 색상·굵기·크기는 [설정]에서 바꿉니다."
              ).pack(anchor="w", pady=(4, 4))
    ecols = ["이름", "조퇴", "반가", "누적 합계", "차감 완료", "차감 가능", "남은 시간", "차감 내역"]
    etree = _make_tree(tab3, ecols, 80, 90)
    record(etree, "조퇴 정산", ecols)
    etree.column("차감 내역", width=480, anchor="w")
    apply_ready_style()

    qbar = ttk.Frame(tab4)
    qbar.pack(fill="x")
    for text in ("사용/잔여", "사용/부여", "부여", "사용", "잔여"):
        ttk.Radiobutton(qbar, text=text, value=text, variable=qmode_var,
                        command=lambda: (show_quota(), remember())).pack(side="left", padx=(0, 6))
    qnote = tk.StringVar(value="")
    ttk.Label(tab4, textvariable=qnote, foreground="gray", wraplength=1100,
              justify="left").pack(anchor="w", pady=(2, 4))
    qcols = ["이름", "입사일", "자녀수", "생일월"] + q_items
    qtree = _make_tree(tab4, qcols, 80, 80)
    record(qtree, "휴가총괄", qcols)
    qtree.column("입사일", width=96)
    qtree.column("자녀수", width=60)
    qtree.column("생일월", width=60)
    qtree.tag_configure("neg", foreground="#c00000")
    qtree.bind("<Double-1>", lambda e: open_quota_detail(e))

    ttk.Label(win, textvariable=status, padding=(8, 4, 8, 8)).pack(anchor="w")

    # 저장된 설정 복원 (연도/월, 각 탭의 보기, 마지막 탭)
    try:
        if 2000 <= int(cfg.get("year", 0)) <= 2100:
            year_var.set(str(int(cfg["year"])))
    except (TypeError, ValueError):
        pass
    if cfg.get("month") in ["전체"] + [f"{m}월" for m in range(1, 13)]:
        month_var.set(cfg["month"])
    if cfg.get("mode_leave") in ("일수", "건수"):
        mode_var.set(cfg["mode_leave"])
    if cfg.get("mode_work") in ("함께", "건수", "시간"):
        wmode_var.set(cfg["mode_work"])
    if cfg.get("mode_quota") in ("사용/잔여", "사용/부여", "부여", "사용", "잔여"):
        qmode_var.set(cfg["mode_quota"])
    try:
        tabs = nb.tabs()
        if isinstance(cfg.get("tab"), int) and 0 <= cfg["tab"] < len(tabs):
            nb.select(tabs[cfg["tab"]])
    except (tk.TclError, TypeError):
        pass
    nb.bind("<<NotebookTabChanged>>", remember)
    win.bind("<Configure>", on_configure, add="+")
    win.protocol("WM_DELETE_WINDOW", on_close)
    win.bind("<FocusIn>", lambda e: DESIGN.refresh_if_needed(win) if e.widget is win else None, add="+")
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
