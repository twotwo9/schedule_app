import os
import subprocess
import re
import sys
import json
import sqlite3
import datetime as dt
import tkinter as tk
from detail_settings import build_detail_table_settings
from detail_table import DetailTable
import group_pick
from appicon import apply_icon
import tkinter.font as tkfont
from tkinter import ttk, messagebox, colorchooser

from tkcalendar import Calendar

try:
    from korean_lunar_calendar import KoreanLunarCalendar
    _LUNAR = KoreanLunarCalendar()
except ImportError:
    _LUNAR = None

BASE_DIR = (os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
            else os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "schedule.db")
SETTINGS_PATH = os.path.join(BASE_DIR, "settings.json")
FMT = "%Y-%m-%d %H:%M"
ARROW_W, ARROW_H = 6, 11   # 패널 접기/펴기 화살표 크기(px) - 좌우 동일
ALIGN_KO = {"left": "왼쪽", "center": "가운데", "right": "오른쪽"}
ALIGN_KEY = {v: k for k, v in ALIGN_KO.items()}
ANCHOR_MID = {"left": "w", "center": "center", "right": "e"}
ANCHOR_V = {"top": {"left": "nw", "center": "n", "right": "ne"},
            "middle": {"left": "w", "center": "center", "right": "e"},
            "bottom": {"left": "sw", "center": "s", "right": "se"}}
VALIGN_KO = {"top": "위", "middle": "가운데", "bottom": "아래"}
VALIGN_KEY = {v: k for k, v in VALIGN_KO.items()}
ANCHOR_TOP = {"left": "nw", "center": "n", "right": "ne"}
TITLE_GAP = 8       # 숫자 띠와 제목 사이 기본 간격(px)
TITLE_CHARS = 5     # 달력 칸에 표시할 제목 최대 글자 수
CELL_WIDTH = 4      # 제목 표시 시 날짜 칸 최소 폭 (실제 폭은 창 크기에 맞춰 늘어남)
TIME_VALUES = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]  # 24시간, 30분 단위

# ---------- 테마 ----------
THEMES = {
    "라이트": dict(bg="#f3f4f6", fg="#222222", panel="#ffffff", field="#ffffff",
                 header="#e3e8ef", border="#c9ced6", accent="#1976d2", accent_fg="#ffffff",
                 other="#b0b0b0", sun="#d32f2f", sun_l="#e89a9a",
                 sat="#2e7d32", sat_l="#8fc793", mark_bg="#fff3c4", mark_fg="#333333"),
    "다크": dict(bg="#1e1e1e", fg="#e6e6e6", panel="#2b2b2b", field="#333333",
               header="#3a3a3a", border="#4a4a4a", accent="#3b82f6", accent_fg="#ffffff",
               other="#6b6b6b", sun="#ff6b6b", sun_l="#9c5555",
               sat="#6fd08c", sat_l="#4a7a58", mark_bg="#5a4b1a", mark_fg="#ffe9a0"),
    "블랙": dict(bg="#000000", fg="#dddddd", panel="#0d0d0d", field="#1a1a1a",
               header="#222222", border="#333333", accent="#8ab4f8", accent_fg="#000000",
               other="#555555", sun="#ff7b7b", sun_l="#8f4a4a",
               sat="#7be08f", sat_l="#41694b", mark_bg="#4a3f12", mark_fg="#ffe9a0"),
    "세피아": dict(bg="#efe5cf", fg="#4a3b28", panel="#f8f1e0", field="#fffaf0",
                 header="#e0d2b4", border="#c8b793", accent="#a0662b", accent_fg="#ffffff",
                 other="#b8a98a", sun="#b3261e", sun_l="#d9a09b",
                 sat="#2f6b3a", sat_l="#9bbf9f", mark_bg="#f3dc9c", mark_fg="#4a3b28"),
    "네이비": dict(bg="#101a30", fg="#e3e9f5", panel="#17233f", field="#1f2f52",
                 header="#233559", border="#34487a", accent="#4f8cff", accent_fg="#ffffff",
                 other="#5c6b8f", sun="#ff7b7b", sun_l="#96506a",
                 sat="#6fd9a0", sat_l="#40705a", mark_bg="#4b4a22", mark_fg="#fff2a8"),
    "연녹색": dict(bg="#e6f0e3", fg="#1f3324", panel="#f4faf2", field="#ffffff",
                 header="#cfe2ca", border="#a9c5a2", accent="#3f8f4f", accent_fg="#ffffff",
                 other="#a4b8a0", sun="#c62828", sun_l="#e0a3a3",
                 sat="#1b6e2e", sat_l="#8fbf98", mark_bg="#fdf1b8", mark_fg="#2d3a20"),
}
CHK_SIZE = 18
DEFAULT_THEME = "라이트"
T = dict(THEMES[DEFAULT_THEME])

TODAY_DEFAULT = {"라이트": "#ffd180", "다크": "#9a6700", "블랙": "#9a6700",
                 "세피아": "#e8b66b", "네이비": "#b8860b", "연녹색": "#ffd180"}
NUM_DEFAULT = {"라이트": "#bbdefb", "다크": "#37506b", "블랙": "#2a3f5a",
               "세피아": "#d2b48c", "네이비": "#2f4a7d", "연녹색": "#b7dcb0"}
COLOR_ITEMS = (("event", "일정이 있는 날"),
               ("weekday", "평일 날짜 숫자"),
               ("daynum", "제목 있는 날의 숫자 배경"),
               ("title", "달력 칸 제목 글자색"),
               ("today", "오늘 날짜"),
               ("selected", "선택한 날짜 (등록 위치)"))


REASONS_PATH = os.path.join(BASE_DIR, "absence_reasons.txt")
DEFAULT_REASONS = ["특별휴가", "수방휴가", "제설휴가", "연차휴가",
                   "생일휴가", "돌봄휴가", "건강검진", "경조사"]


def _win_titlebar(win):
    # 제목 표시줄 색을 메인 화면과 같게 (win_titlebar.py가 없으면 건너뜀)
    try:
        import win_titlebar
        win_titlebar.apply_soon(win)
    except ImportError:
        pass


def _load_list(path, defaults, header):
    """한 줄에 하나씩 적은 목록 파일 읽기(#은 주석). 없으면 기본값으로 생성"""
    if not os.path.exists(path):
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(header + "\n" + "\n".join(defaults) + "\n")
        except OSError:
            return list(defaults)
    for enc in ("utf-8-sig", "cp949"):
        try:
            with open(path, encoding=enc) as f:
                items = [ln.strip() for ln in f
                         if ln.strip() and not ln.strip().startswith("#")]
            return items or list(defaults)
        except UnicodeDecodeError:
            continue
        except OSError:
            break
    return list(defaults)


_TIME_RANGE = re.compile(r"(\d{1,2})\s*:\s*(\d{2})\s*[~\-]\s*(\d{1,2})\s*:\s*(\d{2})")


def load_reason_rules():
    """absence_reasons.txt 한 줄: '사유' 또는 '사유, 9:00 ~ 18:00' 또는 '사유, x'
    반환: [(사유, 규칙)] / 규칙 = ('x')=휴가 아님, (시작, 종료)=부재 시간, None=등록한 일정 시간 사용"""
    out = []
    for line in _load_list(REASONS_PATH, DEFAULT_REASONS,
                           "# 부재중 사유 목록 - 한 줄에 하나씩 입력 (저장 후 풀다운을 다시 열면 반영)\n"
                           "# 형식: 사유, 9:00 ~ 18:00  (부재 시간) / 사유, x  (휴가 아님) / 사유  (등록한 시간 사용)"):
        name, _, rest = line.partition(",")
        name, rest = name.strip(), rest.strip()
        if not name:
            continue
        if rest.lower() == "x":
            rule = "x"
        else:
            m = _TIME_RANGE.search(rest)
            rule = (f"{int(m[1]):02d}:{m[2]}", f"{int(m[3]):02d}:{m[4]}") if m else None
        out.append((name, rule))
    return out


def load_reasons():
    return [""] + [n for n, _ in load_reason_rules()]


WORK_START, WORK_END = "09:00", "18:00"   # 근무 시간 (부재 시간 판정 기준)
STATUS_PATH = os.path.join(BASE_DIR, "duty_statuses.txt")
HOLIDAYS_EXTRA_PATH = os.path.join(BASE_DIR, "holidays_extra.txt")
DEFAULT_STATUS = ["병가", "장례", "결혼", "육아휴가", "출장", "교육", "휴가", "출근"]
ROSTER_PATH = os.path.join(BASE_DIR, "staff_roster.txt")
DEFAULT_ROSTER = ["이여행", "고윤철", "박동열", "박행철", "손창오", "윤건호", "신기영",
                  "박주형", "전준혁", "조영호", "민정환", "이승훈", "이우건", "장현수",
                  "김승표", "김진규", "이경진", "신재아"]


def load_roster():
    from roster_groups import load_roster_names     # 이름, 구분, 시간 형식 지원
    return load_roster_names(ROSTER_PATH, DEFAULT_ROSTER)


TITLES_PATH = os.path.join(BASE_DIR, "title_presets.txt")
DEFAULT_TITLES = ["조합총회", "지회총회"]


def load_titles():
    from group_pick import title_names      # '제목, 근무' 형식 지원
    return [""] + title_names(_load_list(
        TITLES_PATH, DEFAULT_TITLES,
        "# 제목 풀다운 목록 - 한 줄에 하나씩 입력 ('제목, 근무'로 적으면 선택 시 인원 선택창이 열림)"))


def normalize_time(text):
    """시간 입력 보정: 1430 → 14:30, 930 → 09:30, 9 → 09:00, 14:30 → 14:30. 잘못되면 ValueError"""
    t = (text or "").strip()
    if not t:
        return ""
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", t)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
    elif re.fullmatch(r"\d{3,4}", t):
        hh, mm = int(t[:-2]), int(t[-2:])
    elif re.fullmatch(r"\d{1,2}", t):
        hh, mm = int(t), 0
    else:
        raise ValueError
    if hh > 23 or mm > 59:
        raise ValueError
    return f"{hh:02d}:{mm:02d}"


def base_size(base):
    return abs(int(base.cget("size")))


def check_end(event_dt, end, has_time):
    """종료 시간 검증(시작 시간 이후). 비어 있으면 빈 문자열, 정상이면 HH:MM"""
    end = normalize_time(end)
    if not end:
        return ""
    if not has_time:
        raise ValueError
    t_end = dt.datetime.strptime(end, "%H:%M").time()
    if t_end < event_dt.time() and not (event_dt.hour >= 12 and t_end.hour < 12):
        raise ValueError        # 오후 시작 ~ 오전 종료(야간근무)만 다음날 종료로 허용
    return end


def setup_time_combo(cb, var):
    """시간 콤보박스: 목록을 열면 09:00이 맨 위(값이 있으면 그 값), 포커스를 잃으면 1430 → 14:30 보정"""
    def scroll():
        try:
            pd = cb.tk.call("ttk::combobox::PopdownWindow", str(cb))
            cur = var.get().strip()
            idx = TIME_VALUES.index(cur) if cur in TIME_VALUES else TIME_VALUES.index("09:00")
            cb.tk.call(f"{pd}.f.l", "yview", idx)
        except (tk.TclError, ValueError):
            pass

    def fix(_e=None):
        try:
            var.set(normalize_time(var.get()))
        except ValueError:
            pass

    cb.configure(postcommand=lambda: cb.after(30, scroll))
    cb.bind("<FocusOut>", fix, add="+")


def time_text(event_dt_str, alert, end_time):
    """'09:00~11:00' 형태의 시간 문자열 (시간 없으면 빈 문자열)"""
    t = event_dt_str[11:]
    if not alert and t == "00:00":
        return ""
    return f"{t}~{end_time}" if end_time else t


def make_time_row(parent, row, v_start, v_end):
    """'시간  [시작] ~ [종료]' 한 줄 (~ 양쪽 간격 동일)"""
    ttk.Label(parent, text="시간").grid(row=row, column=0, sticky="w", padx=4, pady=2)
    fr = ttk.Frame(parent)
    fr.grid(row=row, column=1, columnspan=3, sticky="w", padx=4, pady=2)
    a = ttk.Combobox(fr, textvariable=v_start, values=TIME_VALUES, width=9, height=12)
    a.pack(side="left")
    ttk.Label(fr, text="~").pack(side="left", padx=10)
    b = ttk.Combobox(fr, textvariable=v_end, values=TIME_VALUES, width=9, height=12)
    b.pack(side="left")
    ttk.Button(fr, style="Compact.TButton", text="시간 지우기",
               command=lambda: (v_start.set(""), v_end.set(""))).pack(side="left", padx=(10, 0))
    setup_time_combo(a, v_start)
    setup_time_combo(b, v_end)
    return a, b


class ScrollFrame(ttk.Frame):
    """세로 스크롤이 되는 프레임 (내용이 창보다 클 때만 스크롤바 표시). 내용은 .inner에 배치"""

    def __init__(self, parent, padding=12):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas, padding=padding)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self._on_scroll)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner.bind("<Configure>", self._on_inner)
        self.canvas.bind("<Configure>", self._on_canvas)
        self.bind_all("<MouseWheel>", self._on_wheel, add="+")
        self._sync_bg()

    def _sync_bg(self):
        try:
            self.canvas.configure(bg=ttk.Style().lookup("TFrame", "background") or T["bg"])
        except tk.TclError:
            pass

    def _on_inner(self, _e=None):
        self._sync_bg()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas(self, e):
        self.canvas.itemconfigure(self._win, width=e.width)

    def _on_scroll(self, lo, hi):
        if float(lo) <= 0.0 and float(hi) >= 1.0:
            self.vsb.pack_forget()
        elif not self.vsb.winfo_ismapped():
            self.vsb.pack(side="right", fill="y")
        self.vsb.set(lo, hi)

    def _on_wheel(self, e):
        try:
            if not self.winfo_exists() or not self.vsb.winfo_ismapped():
                return
            w = self.winfo_containing(e.x_root, e.y_root)
            while w is not None and w is not self:
                w = w.master
            if w is self:
                self.canvas.yview_scroll(-int(e.delta / 120) or (-1 if e.delta > 0 else 1),
                                         "units")
        except (tk.TclError, KeyError):
            pass


def set_titlebar_color(win, bg=None, fg=None):
    """창 제목 표시줄 배경/글자색 지정 (Windows 11 빌드 22000 이상, 값이 없으면 시스템 기본)"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        win.update_idletasks()
        user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
        user32.GetParent.argtypes = [wintypes.HWND]
        user32.GetParent.restype = wintypes.HWND
        dwm.DwmSetWindowAttribute.argtypes = [
            wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()

        def colorref(h):
            r, g, b = int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)
            return r | (g << 8) | (b << 16)

        for attr, val in ((35, bg), (36, fg)):  # DWMWA_CAPTION_COLOR, DWMWA_TEXT_COLOR
            c = ctypes.c_uint(colorref(val) if val else 0xFFFFFFFF)
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(c), ctypes.sizeof(c))
    except Exception:
        pass


_WNDPROC_REFS = {}


def install_freeze_hook(win, is_frozen):
    """창 이동/크기 조절/최대화를 막는 윈도우 메시지 훅 (Windows 전용).
    is_frozen()이 True일 때만 동작하며, 닫기·최소화·내부 기능은 그대로 동작"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.GetParent.argtypes = [wintypes.HWND]
        user32.GetParent.restype = wintypes.HWND
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        if hwnd in _WNDPROC_REFS:
            return
        WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                     wintypes.WPARAM, wintypes.LPARAM)
        setl = getattr(user32, "SetWindowLongPtrW", None) or user32.SetWindowLongW
        setl.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        setl.restype = ctypes.c_void_p
        call = user32.CallWindowProcW
        call.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT,
                         wintypes.WPARAM, wintypes.LPARAM]
        call.restype = ctypes.c_ssize_t
        state = {"old": None}

        def proc(h, msg, w, l):
            try:
                if is_frozen():
                    if msg == 0x0112 and (w & 0xFFF0) in (0xF000, 0xF010, 0xF030):
                        return 0            # WM_SYSCOMMAND: SIZE / MOVE / MAXIMIZE
                    if msg == 0x0084:       # WM_NCHITTEST: 크기 조절 테두리 → 일반 테두리
                        r = call(state["old"], h, msg, w, l)
                        return 18 if 10 <= r <= 17 else r
            except Exception:
                pass
            return call(state["old"], h, msg, w, l)

        cb = WNDPROC(proc)
        state["old"] = setl(hwnd, -4, ctypes.cast(cb, ctypes.c_void_p))  # GWLP_WNDPROC
        _WNDPROC_REFS[hwnd] = (cb, state)
    except Exception:
        pass


def set_frame_locked(win, locked):
    """크기 조절 테두리/최대화 버튼 스타일 제거(고정) 또는 복원 (Windows 전용).
    테두리가 없어지므로 가장자리에 크기 조절 화살표 커서가 나타나지 않음"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.GetParent.argtypes = [wintypes.HWND]
        user32.GetParent.restype = wintypes.HWND
        get = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
        setl = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
        get.argtypes = [wintypes.HWND, ctypes.c_int]
        get.restype = ctypes.c_ssize_t
        setl.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        setl.restype = ctypes.c_ssize_t
        user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                        wintypes.UINT]
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        style = get(hwnd, -16)                     # GWL_STYLE
        mask = 0x00040000 | 0x00010000             # WS_THICKFRAME | WS_MAXIMIZEBOX
        style = (style & ~mask) if locked else (style | mask)
        setl(hwnd, -16, style)
        # NOMOVE | NOSIZE | NOZORDER | NOACTIVATE | FRAMECHANGED
        user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0004 | 0x0010 | 0x0020)
    except Exception:
        pass


def set_hangul_mode(root=None):
    """제목/메모 입력칸에 포커스가 오면 한글 모드로 전환하고,
    조합 중인 글자(IME 조합창)의 글꼴을 입력칸 글꼴 크기에 맞춤 (Windows 전용)"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        user32, imm32 = ctypes.windll.user32, ctypes.windll.imm32
        user32.GetForegroundWindow.restype = wintypes.HWND
        imm32.ImmGetContext.argtypes = [wintypes.HWND]
        imm32.ImmGetContext.restype = wintypes.HANDLE
        imm32.ImmReleaseContext.argtypes = [wintypes.HWND, wintypes.HANDLE]
        imm32.ImmSetOpenStatus.argtypes = [wintypes.HANDLE, wintypes.BOOL]
        imm32.ImmGetConversionStatus.argtypes = [
            wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD)]
        imm32.ImmSetConversionStatus.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD]
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return
        himc = imm32.ImmGetContext(hwnd)
        if not himc:
            return
        try:
            imm32.ImmSetOpenStatus(himc, True)
            conv, sent = wintypes.DWORD(), wintypes.DWORD()
            if imm32.ImmGetConversionStatus(himc, ctypes.byref(conv), ctypes.byref(sent)):
                # IME_CMODE_LANGUAGE(0x3) 비트를 지우고 IME_CMODE_NATIVE(0x1) 설정
                imm32.ImmSetConversionStatus(himc, (conv.value & ~0x3) | 0x1, sent.value)
            if root is not None:
                class LOGFONTW(ctypes.Structure):
                    _fields_ = [("lfHeight", ctypes.c_long), ("lfWidth", ctypes.c_long),
                                ("lfEscapement", ctypes.c_long),
                                ("lfOrientation", ctypes.c_long),
                                ("lfWeight", ctypes.c_long), ("lfItalic", ctypes.c_byte),
                                ("lfUnderline", ctypes.c_byte), ("lfStrikeOut", ctypes.c_byte),
                                ("lfCharSet", ctypes.c_byte), ("lfOutPrecision", ctypes.c_byte),
                                ("lfClipPrecision", ctypes.c_byte), ("lfQuality", ctypes.c_byte),
                                ("lfPitchAndFamily", ctypes.c_byte),
                                ("lfFaceName", ctypes.c_wchar * 32)]
                base = tkfont.nametofont("TkTextFont")
                size = base.actual("size")
                height = size if size < 0 else -round(size * root.winfo_fpixels("1i") / 72)
                lf = LOGFONTW()
                lf.lfHeight = height
                lf.lfWeight = 400
                lf.lfCharSet = 1  # DEFAULT_CHARSET
                lf.lfFaceName = base.actual("family")[:31]
                imm32.ImmSetCompositionFontW.argtypes = [
                    wintypes.HANDLE, ctypes.POINTER(LOGFONTW)]
                imm32.ImmSetCompositionFontW(himc, ctypes.byref(lf))
        finally:
            imm32.ImmReleaseContext(hwnd, himc)
    except Exception:
        pass


def lunar_text(date_str):
    """'YYYY-MM-DD'(양력) -> '음력 YYYY-MM-DD' (윤달은 '윤' 표시)"""
    if _LUNAR is None:
        return "음력 (korean_lunar_calendar 미설치)"
    try:
        y, m, d = (int(v) for v in date_str.split("-"))
        if not _LUNAR.setSolarDate(y, m, d):
            return "음력 (지원 범위 밖)"
        leap = "윤" if _LUNAR.isIntercalation else ""
        return (f"음력 {_LUNAR.lunarYear}-{leap}"
                f"{_LUNAR.lunarMonth:02d}-{_LUNAR.lunarDay:02d}")
    except Exception:
        return "음력 (변환 실패)"


# ---------- 공휴일 (인터넷 없이 계산) ----------
_LUNAR_TABLE = {   # 양력 날짜: 설날 / 부처님오신날 / 추석 (음력 변환 모듈이 없을 때의 대비용)
    2024: ((2, 10), (5, 15), (9, 17)), 2025: ((1, 29), (5, 5), (10, 6)),
    2026: ((2, 17), (5, 24), (9, 25)), 2027: ((2, 7), (5, 13), (9, 15)),
    2028: ((1, 26), (5, 2), (10, 3)), 2029: ((2, 13), (5, 20), (9, 22)),
    2030: ((2, 3), (5, 9), (9, 12))}
_BUILTIN_EXTRA = {dt.date(2026, 6, 3): "지방선거일", dt.date(2028, 4, 12): "국회의원선거일"}
_HOL_CACHE = {}


def _lunar_to_solar(year, month, day):
    if _LUNAR is not None:
        try:
            if _LUNAR.setLunarDate(year, month, day, False):
                y, m, d = (int(v) for v in _LUNAR.SolarIsoFormat().split("-"))
                return dt.date(y, m, d)
        except Exception:
            pass
    return None


def _extra_holidays():
    """holidays_extra.txt: '2026-06-03, 지방선거일' 형식으로 임시공휴일·선거일 등을 추가"""
    out = {}
    try:
        with open(HOLIDAYS_EXTRA_PATH, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                d, _, name = line.partition(",")
                try:
                    out[dt.datetime.strptime(d.strip(), "%Y-%m-%d").date()] = name.strip() or "공휴일"
                except ValueError:
                    pass
    except OSError:
        pass
    return out


def korean_holidays(year):
    """{날짜: 이름} 해당 연도의 법정 공휴일(대체공휴일 포함)"""
    try:
        stamp = os.path.getmtime(HOLIDAYS_EXTRA_PATH)
    except OSError:
        stamp = 0
    if _HOL_CACHE.get("stamp") != stamp:       # 추가 공휴일 파일이 바뀌면 다시 계산
        _HOL_CACHE.clear()
        _HOL_CACHE["stamp"] = stamp
    if year in _HOL_CACHE:
        return _HOL_CACHE[year]
    D = dt.date
    one = dt.timedelta(days=1)
    hol, blocks = {}, []            # blocks: 설날·추석처럼 연휴 묶음(일요일/타 공휴일 겹침 시 대체)
    fixed = {(1, 1): "신정", (3, 1): "삼일절", (5, 5): "어린이날", (6, 6): "현충일",
             (8, 15): "광복절", (10, 3): "개천절", (10, 9): "한글날", (12, 25): "성탄절"}
    if year >= 2026:
        fixed[(5, 1)] = "노동절"
        fixed[(7, 17)] = "제헌절"
    for (m, d), n in fixed.items():
        hol[D(year, m, d)] = n
    fixed_set = set(hol)
    tab = _LUNAR_TABLE.get(year)
    seol = _lunar_to_solar(year, 1, 1) or (D(year, *tab[0][:2]) if tab else None)
    buddha = _lunar_to_solar(year, 4, 8) or (D(year, *tab[1]) if tab else None)
    chu = _lunar_to_solar(year, 8, 15) or (D(year, *tab[2]) if tab else None)
    if buddha:
        hol[buddha] = "부처님오신날"
    for base, name in ((seol, "설날"), (chu, "추석")):
        if base:
            days = [base - one, base, base + one]
            for i, x in enumerate(days):
                hol[x] = name if i == 1 else name + " 연휴"
            blocks.append(days)
    extra = dict(_BUILTIN_EXTRA)
    extra.update(_extra_holidays())
    hol.update({k: v for k, v in extra.items() if k.year == year})
    base_set = set(hol)
    subs = {}

    def free(x):
        return x.weekday() < 5 and x not in base_set and x not in subs

    def add_sub(last, name):
        x = last + one
        while not free(x):
            x += one
        subs[x] = "대체공휴일(" + name + ")"

    weekend_rule = {"삼일절", "광복절", "개천절", "한글날", "성탄절", "부처님오신날",
                    "어린이날", "노동절", "제헌절"}
    for x in sorted(k for k, v in hol.items() if v in weekend_rule):
        if x.weekday() >= 5:
            add_sub(x, hol[x])
    if buddha and buddha in fixed_set and buddha.weekday() < 5:     # 부처님오신날=어린이날 등 겹침
        add_sub(buddha, "부처님오신날")
    for days in blocks:                 # 설날·추석: 일요일 또는 다른 공휴일과 겹치면 대체
        if any(x.weekday() == 6 or x in fixed_set for x in days):
            add_sub(days[-1], hol[days[1]])
    hol.update(subs)
    _HOL_CACHE[year] = hol
    return hol


def holiday_name(d):
    return korean_holidays(d.year).get(d)


def contrast(hex_color):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#000000" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#ffffff"


def load_settings():
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_settings(data):
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except OSError:
        pass




# ---------- DB ----------
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as c:
        c.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                event_dt TEXT NOT NULL,
                remind_min INTEGER NOT NULL DEFAULT 10,
                notified INTEGER NOT NULL DEFAULT 0
            )""")
        cols = {r["name"] for r in c.execute("PRAGMA table_info(events)")}
        if "memo" not in cols:
            c.execute("ALTER TABLE events ADD COLUMN memo TEXT DEFAULT ''")
        if "alert" not in cols:
            c.execute("ALTER TABLE events ADD COLUMN alert INTEGER NOT NULL DEFAULT 1")
        if "end_time" not in cols:
            c.execute("ALTER TABLE events ADD COLUMN end_time TEXT DEFAULT ''")
        if "reason" not in cols:
            c.execute("ALTER TABLE events ADD COLUMN reason TEXT DEFAULT ''")
        if "end_date" not in cols:
            c.execute("ALTER TABLE events ADD COLUMN end_date TEXT DEFAULT ''")


def parse_end_date(start_date, text):
    """종료일 입력(2026-12-29 / 12-29 / 12/29 / 1229) → 'YYYY-MM-DD'. 비어 있거나 시작일과 같으면 ''"""
    text = (text or "").strip()
    if not text:
        return ""
    start = dt.datetime.strptime(start_date, "%Y-%m-%d").date()
    t = text.replace("/", "-").replace(".", "-")
    if t.isdigit() and len(t) == 4:
        t = f"{t[:2]}-{t[2:]}"
    if t.isdigit() and len(t) == 8:
        t = f"{t[:4]}-{t[4:6]}-{t[6:]}"
    if t.count("-") == 1:
        t = f"{start.year}-{t}"
    end = dt.datetime.strptime(t, "%Y-%m-%d").date()
    if end < start:
        raise ValueError
    return "" if end == start else end.strftime("%Y-%m-%d")


def add_event(title, event_dt, memo, has_time, reason="", end_time="", end_date=""):
    with db() as c:
        cur = c.execute(
            "INSERT INTO events (title, event_dt, remind_min, memo, alert, reason, end_time, "
            "end_date) VALUES (?,?,0,?,?,?,?,?)",
            (title, event_dt.strftime(FMT), memo, int(has_time), reason, end_time, end_date))
        return cur.lastrowid


def update_event(event_id, title, event_dt, memo, has_time, reason="", end_time="",
                 end_date=""):
    with db() as c:
        c.execute(
            "UPDATE events SET title=?, event_dt=?, memo=?, alert=?, reason=?, "
            "end_time=?, end_date=? WHERE id=?",
            (title, event_dt.strftime(FMT), memo, int(has_time), reason, end_time, end_date,
             event_id))


def delete_event(event_id):
    with db() as c:
        c.execute("DELETE FROM events WHERE id=?", (event_id,))


def events_on(date_str):
    with db() as c:
        return c.execute(
            "SELECT * FROM events WHERE event_dt LIKE ? ORDER BY event_dt",
            (date_str + "%",)).fetchall()


def events_covering(date_str):
    """해당 날짜의 일정 + 그 날짜를 기간(시작일~종료일)에 포함하는 여러 날 일정"""
    with db() as c:
        return c.execute(
            "SELECT * FROM events WHERE substr(event_dt,1,10)=? OR "
            "(end_date<>'' AND substr(event_dt,1,10)<=? AND end_date>=?) ORDER BY event_dt",
            (date_str, date_str, date_str)).fetchall()


def all_events():
    with db() as c:
        return c.execute(
            "SELECT id, title, event_dt, reason, end_time, alert FROM events ORDER BY event_dt, id").fetchall()


# ---------- 달력 (일요일 시작, 일/토 색상) ----------
MONTH_LABEL_WIDTH_KO = 4   # "12월" 표시 폭 (잘리면 5로 늘리세요)
MONTH_LABEL_WIDTH_EN = 9   # "September" 등 영문 월 이름 폭


class _FakeEvent:
    def __init__(self, widget):
        self.widget = widget


FIXED_LINES = 3  # '날짜 세로크기 유지' 사용 시 칸마다 표시하는 제목 줄 수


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


# ---------- GUI ----------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        apply_icon(self)            # schedule.ico를 제목 표시줄/작업 표시줄에 표시
        try:
            self.attributes("-alpha", 0.0)       # 구성이 끝날 때까지 투명 (화면이 흐르는 현상 방지)
        except tk.TclError:
            pass
        self.title("< 일정 기록 / 관리 >     ## 동대문구청 치수과 출장소 ##     [2026.12.19개발]      ** Designed by PDY **")
        self.geometry("1000x640")
        self.settings = load_settings()
        self.restore_geometry()
        self.settings_win = None
        self.swatches = {}
        self._marked_day = None
        self.editing_id = None
        self.setup_check_style()
        self.arrow_r = tk.PhotoImage(master=self, width=ARROW_W, height=ARROW_H)
        self.arrow_l = tk.PhotoImage(master=self, width=ARROW_W, height=ARROW_H)

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)

        self.cal = make_calendar(body)
        self.cal.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        self.cal.bind("<<CalendarSelected>>", self.on_cal_selected)

        right = ttk.Frame(body)
        right.pack(side="right", fill="both", padx=8, pady=8)
        self.right_panel = right
        self.panel_visible = self.settings.get("panel_visible", True)
        self.cal.panel_open = self.panel_visible
        self.btn_panel = ttk.Button(body, image=self.arrow_r, style="Slim.TButton",
                                    command=self.toggle_panel)
        self.btn_panel.pack(side="right", fill="y", pady=8)
        self.cal.pack_forget()
        self.cal.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        if not self.panel_visible:
            right.pack_forget()
            self.btn_panel.configure(image=self.arrow_l)

        cols = ("no", "time", "title", "reason", "memo")
        detail = self.detail_box = ttk.LabelFrame(right, text="상세 현황")
        detail.pack(fill="x")
        self.tree = DetailTable(detail, columns=cols, height=10, selectmode="extended")
        self.tree.set_options_provider(lambda: self.settings)
        for col, text, w in (("no", "연번", 40), ("time", "시간", 95),
                             ("title", "제목", 100), ("reason", "사유", 75),
                             ("memo", "메모", 130)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor="center")
        self.tree.pack(fill="x")
        self.apply_detail_rows()
        self.tree_lines = [tk.Frame(self.tree, width=1, bd=0, highlightthickness=0)
                           for _ in range(len(cols) - 1)]
        self.tree_hlines = []
        self.tree.bind("<Double-1>", self.on_tree_double_click)
        for key in ("<Return>", "<KP_Enter>"):
            self.tree.bind(key, self.on_tree_enter)
        for ev in ("<Configure>", "<B1-Motion>", "<ButtonRelease-1>", "<MouseWheel>",
                   "<KeyRelease>"):
            self.tree.bind(ev, lambda e: self.after_idle(self.update_tree_lines), add="+")
        self.update_tree_lines()
        act = ttk.Frame(detail)
        act.pack(fill="x", pady=4)
        ttk.Button(act, style="Compact.TButton", text="선택 수정", command=self.on_edit).pack(
            side="left", expand=True, fill="x", padx=(0, 2))
        ttk.Button(act, style="Compact.TButton", text="선택 삭제", command=self.on_delete).pack(
            side="left", expand=True, fill="x", padx=(2, 2))
        ttk.Button(act, style="Compact.TButton", text="전체 삭제", command=self.on_delete_all).pack(
            side="left", expand=True, fill="x", padx=(2, 0))

        form = self.form = ttk.LabelFrame(right, text="일정 추가 (선택한 날짜)")
        form.pack(fill="x", pady=8)
        self.var_title = tk.StringVar()
        self.var_time = tk.StringVar()
        self.var_memo = tk.StringVar()
        self.var_end = tk.StringVar()
        self.var_enddate = tk.StringVar()
        self.var_reason = tk.StringVar()
        form.columnconfigure(1, weight=1)
        ttk.Label(form, text="제목").grid(row=0, column=0, sticky="w", padx=4, pady=2)
        e_title = ttk.Combobox(
            form, textvariable=self.var_title, values=load_titles(), width=26, height=10,
            postcommand=lambda: e_title.configure(values=load_titles()))
        e_title.grid(row=0, column=1, padx=4, pady=2, sticky="ew")
        group_pick.bind_title_picker(e_title, self.var_title, self, load_roster, self.var_reason)
        ttk.Label(form, text="사유").grid(row=0, column=2, sticky="w", padx=4, pady=2)
        self.cb_reason = ttk.Combobox(
            form, textvariable=self.var_reason, values=load_reasons(), width=9, height=10,
            postcommand=lambda: self.cb_reason.configure(values=load_reasons()))
        self.cb_reason.grid(row=0, column=3, padx=4, pady=2, sticky="ew")
        ttk.Label(form, text="메모").grid(row=1, column=0, sticky="w", padx=4, pady=2)
        e_memo = ttk.Entry(form, textvariable=self.var_memo, width=30)
        e_memo.grid(row=1, column=1, columnspan=3, padx=4, pady=2, sticky="ew")
        self.ent_time, self.ent_end = make_time_row(form, 2, self.var_time, self.var_end)
        self.entries = [e_title, e_memo, self.ent_time, self.ent_end]
        for ent in (e_title, e_memo):
            ent.bind("<FocusIn>", lambda e: self.after(40, lambda: set_hangul_mode(self)))
        for idx in (0, 1, 2):
            for key in ("<Return>", "<KP_Enter>"):
                self.entries[idx].bind(key, lambda e, i=idx: self.on_field_enter(i))
        fr_t = self.ent_time.master
        ttk.Label(fr_t, text="종료일").pack(side="left", padx=(16, 4))
        self.ent_enddate = ttk.Entry(fr_t, textvariable=self.var_enddate, width=8)
        self.ent_enddate.pack(side="left")
        self.lbl_ed_hint = tk.Label(self.ent_enddate, text="12/29", fg="#a0a0a0", bd=0,
                                    highlightthickness=0, padx=0, pady=0, cursor="xterm",
                                    bg=T.get("field", "white"))
        self.lbl_ed_hint.place(x=4, rely=0.5, anchor="w")
        self.lbl_ed_hint.bind("<Button-1>", lambda e: self.ent_enddate.focus_set())
        self.ent_enddate.bind("<FocusIn>", lambda e: self._update_ed_hint())
        self.ent_enddate.bind("<FocusOut>", lambda e: self._update_ed_hint())
        self.var_enddate.trace_add("write", lambda *a: self._update_ed_hint())
        self.bind_all("<Button-1>", self._release_enddate_focus, add="+")
        self._update_ed_hint()
        btnrow = ttk.Frame(form)
        btnrow.grid(row=3, column=0, columnspan=4, sticky="ew", pady=6)
        btns = ttk.Frame(btnrow)
        btns.pack(side="left", expand=True)      # 등록/수정 취소는 가운데 유지
        ttk.Button(btnrow, style="Compact.TButton", text="휴가(근무)통계", command=self.open_leave_stats).pack(side="right")
        self.btn_add = ttk.Button(btns, style="Compact.TButton", text="등록", command=self.on_add)
        self.btn_add.pack(side="left", padx=2)
        self.btn_cancel = ttk.Button(btns, style="Compact.TButton", text="수정 취소", command=self.end_edit)

        self.var_month_move = tk.BooleanVar(
            value=self.settings.get("month_move",
                                    self.settings.get("next_month_move", True)))
        self.cal.allow_month_move = self.var_month_move.get()
        self.var_topmost = tk.BooleanVar(value=self.settings.get("main_topmost", False))
        self.var_lock_size = tk.BooleanVar(value=self.settings.get("main_lock_size", False))

        chk = ttk.Frame(right)
        chk.pack(fill="x")
        self.var_show_titles = tk.BooleanVar(value=self.settings.get("show_titles", True))
        self.cal.show_titles = self.var_show_titles.get()
        self.cal.show_holidays = bool(self.settings.get("show_holidays", True))
        ttk.Checkbutton(chk, text="제목 표시", style="V.TCheckbutton",
                        variable=self.var_show_titles,
                        command=self.on_toggle_titles).grid(
            row=0, column=0, sticky="w", padx=(0, 16), pady=(0, 4))

        self.var_show_time = tk.BooleanVar(value=self.settings.get("show_time", True))
        self.cal.show_time = self.var_show_time.get()
        ttk.Checkbutton(chk, text="시간 표시 (사유+시간)", style="V.TCheckbutton",
                        variable=self.var_show_time,
                        command=self.on_toggle_time).grid(
            row=1, column=0, sticky="w", padx=(0, 16), pady=(0, 4))

        self.var_fixed_h = tk.BooleanVar(value=self.settings.get("fixed_height", False))
        self.cal.fixed_height = self.var_fixed_h.get()
        ttk.Checkbutton(chk, text="달력 세로 간격 유지", style="V.TCheckbutton",
                        variable=self.var_fixed_h,
                        command=self.on_toggle_fixed_h).grid(
            row=0, column=1, sticky="w", pady=(0, 4))

        ttk.Checkbutton(chk, text="항상 맨 위에 고정", style="V.TCheckbutton",
                        variable=self.var_topmost,
                        command=self.on_toggle_fix).grid(
            row=1, column=1, sticky="w", pady=(0, 4))

        duty = self.duty_box = ttk.LabelFrame(right, text="금일 근무자 현황")
        duty.pack(fill="x", pady=(0, 6), before=chk)
        self._wrap_specs = {}
        self.lbl_work = self._make_duty_text(duty)
        self.lbl_work.pack(anchor="w", padx=6, pady=(4, 2), fill="x")
        self.lbl_pm_in = self._make_duty_text(duty)
        self.lbl_pm_in.pack(anchor="w", padx=6, pady=(14, 2), fill="x")
        self.lbl_pm_out = self._make_duty_text(duty)
        self.lbl_pm_out.pack(anchor="w", padx=6, pady=(0, 4), fill="x")
        foot = ttk.Frame(duty)
        foot.pack(side="bottom", fill="x", padx=6, pady=(10, 3))
        ttk.Button(foot, style="Compact.TButton", text="설정", command=self.open_duty_settings).pack(side="right")
        self.lbl_manual = self._make_duty_text(foot)
        self.lbl_manual.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.duty_labels = {"work": self.lbl_work, "pin": self.lbl_pm_in,
                            "pout": self.lbl_pm_out, "man": self.lbl_manual}
        self.apply_duty_fonts()

        self.update_duty()
        self._duty_loop()

        self.var_frozen = tk.BooleanVar(value=self.settings.get("frozen", False))
        frz = ttk.Frame(right)
        frz.pack(side="bottom", fill="x")      # 오른쪽 패널 맨 아래, 왼쪽은 "제목 표시"와 정렬
        ttk.Button(frz, text="⚙ 설정", command=self.open_settings).pack(side="right")
        ttk.Checkbutton(frz, text="화면 동결", style="V.TCheckbutton",
                        variable=self.var_frozen,
                        command=self.on_toggle_freeze).pack(side="left")
        self.btn_save_pos = ttk.Button(frz, text="창 위치 저장", style="Slim.TButton",
                                       command=self.save_window_pos)
        self.btn_save_pos.pack(side="left", padx=8)
        self.var_pos_lock = tk.BooleanVar(value=self.settings.get("pos_btn_lock", False))
        self.chk_lock = ttk.Checkbutton(frz, text="전체기능 비활성", style="V.TCheckbutton",
                                        variable=self.var_pos_lock,
                                        command=self.on_toggle_pos_lock)
        self.chk_lock.pack(side="left")
        self._setup_lockdown()
        self.on_toggle_pos_lock(save=False)

        name = self.settings.get("theme", DEFAULT_THEME)
        self.apply_theme(name if name in THEMES else DEFAULT_THEME, save=False)
        self.refresh_list()
        self.after(1000, self.poll_day_rollover)
        self.bind_all("<Button-1>", self.on_global_click, add="+")
        self.bind_all("<Double-Button-1>", self.on_global_double, add="+")
        self.bind_all("<Button-1>", self.on_day_click, add="+")
        self.apply_window_fix()
        self.after(300, self.apply_freeze)
        self.update_idletasks()
        self.after(450, self._reveal_main)

    def _reveal_main(self):
        try:
            self.update_idletasks()
            self.attributes("-alpha", 1.0)
        except tk.TclError:
            pass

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

    # ----- 설정 창 -----
    def open_settings(self):
        if self.settings_win is not None and self.settings_win.winfo_exists():
            self.settings_win.lift()
            return
        win = tk.Toplevel(self)
        _win_titlebar(win)
        win.withdraw()
        win.attributes("-alpha", 0.0)
        win.title("설정")
        self.update_idletasks()
        w, h = 460, 600
        x = self.winfo_rootx() + (self.winfo_width() - w) // 2
        y = self.winfo_rooty() + (self.winfo_height() - h) // 2
        x = max(0, min(x, self.winfo_screenwidth() - w))
        y = max(0, min(y, self.winfo_screenheight() - h))
        win.geometry(f"{w}x{h}+{x}+{y}")
        win.configure(bg=T["bg"])
        win.transient(self)
        self.settings_win = win

        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=8, pady=8)

        sf_view = ScrollFrame(nb)
        nb.add(sf_view, text="화면 설정")
        tab_view = sf_view.inner
        ttk.Label(tab_view, text="화면 테마 (선택 즉시 적용·저장)").pack(anchor="w", pady=(0, 8))
        self.var_theme = tk.StringVar(value=self.theme_name)
        for name, th in THEMES.items():
            row = ttk.Frame(tab_view)
            row.pack(fill="x", pady=2)
            ttk.Radiobutton(row, text=name, value=name, variable=self.var_theme,
                            command=lambda: self.apply_theme(self.var_theme.get())
                            ).pack(side="left")
            for key in ("bg", "panel", "accent", "sun", "sat"):
                tk.Label(row, bg=th[key], width=2, relief="solid", bd=1).pack(
                    side="right", padx=1)

        box_fix = ttk.LabelFrame(tab_view, text="메인 화면 고정", padding=8)
        box_fix.pack(fill="x", pady=(14, 0))
        ttk.Checkbutton(box_fix, text="창 크기 고정 (마우스로 크기 조절 금지)",
                        style="V.TCheckbutton", variable=self.var_lock_size,
                        command=self.on_toggle_fix).pack(anchor="w", pady=2)

        box_tb = ttk.LabelFrame(tab_view, text="창 제목 표시줄 색상 (Windows 11 이상)",
                                padding=8)
        box_tb.pack(fill="x", pady=(14, 0))
        self.tb_swatches = {}
        for key, label, dflt in (("titlebar_fg", "제목 표시줄 글자색", "#000000"),
                                 ("titlebar_bg", "제목 표시줄 배경색", "#ffffff")):
            row = ttk.Frame(box_tb)
            row.pack(fill="x", pady=3)
            ttk.Label(row, text=label, width=20).pack(side="left")
            sw = tk.Label(row, width=6, relief="solid", bd=1)
            sw.pack(side="left", padx=6)
            self.tb_swatches[key] = (sw, dflt)
            ttk.Button(row, text="변경",
                       command=lambda k=key: self.pick_titlebar(k)).pack(side="left")
            ttk.Button(row, text="기본", width=5,
                       command=lambda k=key: self.clear_titlebar(k)).pack(
                side="left", padx=(4, 0))
        self.refresh_titlebar_swatches()

        box_etc = ttk.LabelFrame(tab_view, text="기타", padding=8)
        box_etc.pack(fill="x", pady=(14, 0))
        ttk.Checkbutton(box_etc, text="월 이동 (이전/다음 달 날짜 클릭 시 해당 월로 이동)",
                        style="V.TCheckbutton", variable=self.var_month_move,
                        command=self.on_toggle_month_move).pack(anchor="w", pady=2)

        box_det = ttk.LabelFrame(tab_view, text="상세 현황 글꼴 (변경 즉시 적용·저장)", padding=8)
        box_det.pack(fill="x", pady=(14, 0))
        self.detail_swatches = {}
        for key, label in self.DETAIL_ITEMS:
            ttk.Label(box_det, text=label).pack(anchor="w", pady=(4, 0))
            row = ttk.Frame(box_det)
            row.pack(fill="x", pady=(2, 4))
            ttk.Label(row, text="크기").pack(side="left")
            base_sz = abs(int(tkfont.nametofont("TkDefaultFont").cget("size")))
            v_sz = tk.StringVar(value=str(self.settings.get(f"detail_{key}_size") or base_sz))

            def on_size(k=key, v=v_sz):
                try:
                    n = max(7, min(24, int(v.get())))
                except ValueError:
                    return
                self.set_detail(k, "size", n)
            sp = ttk.Spinbox(row, from_=7, to=24, width=4, textvariable=v_sz, command=on_size)
            sp.pack(side="left", padx=(4, 10))
            sp.bind("<Return>", lambda e, f=on_size: f())
            sp.bind("<FocusOut>", lambda e, f=on_size: f())
            v_b = tk.BooleanVar(value=bool(self.settings.get(f"detail_{key}_bold", False)))
            ttk.Checkbutton(row, text="굵게", style="V.TCheckbutton", variable=v_b,
                            command=lambda k=key, v=v_b: self.set_detail(k, "bold", v.get())
                            ).pack(side="left", padx=(0, 10))
            sw = tk.Label(row, width=4, relief="solid", bd=1)
            sw.pack(side="left", padx=4)
            self.detail_swatches[key] = sw
            ttk.Button(row, text="색상", width=5,
                       command=lambda k=key: self.pick_detail_color(k)).pack(side="left")
            ttk.Button(row, text="기본", width=5,
                       command=lambda k=key: self.set_detail(k, "color", "")).pack(
                side="left", padx=(4, 0))
        self.refresh_detail_swatches()

        build_detail_table_settings(self, tab_view)     # 상세 현황 표 설정

        box_bt = ttk.LabelFrame(tab_view, text="박스 제목 글꼴 (변경 즉시 적용·저장)", padding=8)
        box_bt.pack(fill="x", pady=(14, 0))
        self.box_swatches = {}
        for key, label, _attr in self.BOX_ITEMS:
            ttk.Label(box_bt, text=label).pack(anchor="w", pady=(4, 0))
            row = ttk.Frame(box_bt)
            row.pack(fill="x", pady=(2, 4))
            ttk.Label(row, text="크기").pack(side="left")
            base_sz = abs(int(tkfont.nametofont("TkDefaultFont").cget("size")))
            v_sz = tk.StringVar(value=str(self.settings.get(f"box_{key}_size") or base_sz))

            def on_size(k=key, v=v_sz):
                try:
                    n = max(7, min(24, int(v.get())))
                except ValueError:
                    return
                self.set_box(k, "size", n)
            sp = ttk.Spinbox(row, from_=7, to=24, width=4, textvariable=v_sz, command=on_size)
            sp.pack(side="left", padx=(4, 10))
            sp.bind("<Return>", lambda e, f=on_size: f())
            sp.bind("<FocusOut>", lambda e, f=on_size: f())
            v_b = tk.BooleanVar(value=bool(self.settings.get(f"box_{key}_bold", False)))
            ttk.Checkbutton(row, text="굵게", style="V.TCheckbutton", variable=v_b,
                            command=lambda k=key, v=v_b: self.set_box(k, "bold", v.get())
                            ).pack(side="left", padx=(0, 10))
            sw = tk.Label(row, width=4, relief="solid", bd=1)
            sw.pack(side="left", padx=4)
            self.box_swatches[key] = sw
            ttk.Button(row, text="색상", width=5,
                       command=lambda k=key: self.pick_box_color(k)).pack(side="left")
            ttk.Button(row, text="기본", width=5,
                       command=lambda k=key: self.set_box(k, "color", "")).pack(
                side="left", padx=(4, 0))
        self.refresh_box_swatches()

        sf_cal = ScrollFrame(nb)
        nb.add(sf_cal, text="달력 설정")
        tab_cal = sf_cal.inner

        box_color = ttk.LabelFrame(tab_cal, text="색상 (변경 즉시 적용·저장)", padding=8)
        box_color.pack(fill="x")
        self.swatches = {}
        for key, label in COLOR_ITEMS:
            if key == "title":
                continue
            row = ttk.Frame(box_color)
            row.pack(fill="x", pady=3)
            ttk.Label(row, text=label, width=24).pack(side="left")
            sw = tk.Label(row, width=6, relief="solid", bd=1)
            sw.pack(side="left", padx=6)
            self.swatches[key] = sw
            ttk.Button(row, text="변경",
                       command=lambda k=key: self.pick_color(k)).pack(side="left")

        box_title = ttk.LabelFrame(tab_cal, text="제목 표시", padding=8)
        box_title.pack(fill="x", pady=(10, 0))
        trow = ttk.Frame(box_title)
        trow.pack(fill="x", pady=3)
        ttk.Label(trow, text="달력 칸 제목 글자색", width=24).pack(side="left")
        tsw = tk.Label(trow, width=6, relief="solid", bd=1)
        tsw.pack(side="left", padx=6)
        self.swatches["title"] = tsw
        ttk.Button(trow, text="변경",
                   command=lambda: self.pick_color("title")).pack(side="left")
        ttk.Button(trow, text="기본", width=5,
                   command=self.clear_title_color).pack(side="left", padx=(4, 0))
        size_row = ttk.Frame(box_title)
        size_row.pack(fill="x", pady=3)
        ttk.Label(size_row, text="달력 칸 제목 글자 크기", width=24).pack(side="left")
        self.var_title_size = tk.StringVar(
            value=str(self.settings.get("title_size") or "기본"))
        size_cb = ttk.Combobox(size_row, textvariable=self.var_title_size, width=8,
                               state="readonly",
                               values=["기본"] + [str(v) for v in range(7, 15)])
        size_cb.pack(side="left", padx=6)
        size_cb.bind("<<ComboboxSelected>>", lambda e: self.on_title_size())
        gap_row = ttk.Frame(box_title)
        gap_row.pack(fill="x", pady=3)
        ttk.Label(gap_row, text="날짜와 제목 사이 간격(px)", width=24).pack(side="left")
        self.var_title_gap = tk.StringVar(
            value=str(self.settings.get("title_gap", TITLE_GAP)))
        gap_cb = ttk.Combobox(gap_row, textvariable=self.var_title_gap, width=8,
                              state="readonly",
                              values=["0", "2", "4", "6", "8", "10", "12", "16", "20", "24"])
        gap_cb.pack(side="left", padx=6)
        gap_cb.bind("<<ComboboxSelected>>", lambda e: self.on_title_gap())

        nums = [str(v) for v in range(0, 21)]
        pad_row = ttk.Frame(box_title)
        pad_row.pack(fill="x", pady=3)
        ttk.Label(pad_row, text="제목 좌우 여백(px)", width=24).pack(side="left")
        self.var_title_pad = tk.StringVar(
            value=str(self.settings["title_pad"]) if self.settings.get("title_pad") is not None
            else "자동")
        pad_cb = ttk.Combobox(pad_row, textvariable=self.var_title_pad, width=8,
                              state="readonly", values=["자동"] + nums)
        pad_cb.pack(side="left", padx=6)
        pad_cb.bind("<<ComboboxSelected>>", lambda e: self.on_title_layout())
        bot_row = ttk.Frame(box_title)
        bot_row.pack(fill="x", pady=3)
        ttk.Label(bot_row, text="제목 아래쪽 여백(px)", width=24).pack(side="left")
        self.var_title_bottom = tk.StringVar(
            value=str(self.settings.get("title_pad_bottom", 0)))
        bot_cb = ttk.Combobox(bot_row, textvariable=self.var_title_bottom, width=8,
                              state="readonly", values=nums)
        bot_cb.pack(side="left", padx=6)
        bot_cb.bind("<<ComboboxSelected>>", lambda e: self.on_title_layout())
        va_row = ttk.Frame(box_title)
        va_row.pack(fill="x", pady=3)
        ttk.Label(va_row, text="제목 세로 위치", width=24).pack(side="left")
        self.var_title_valign = tk.StringVar(
            value=VALIGN_KO.get(self.settings.get("title_valign", "top"), "위"))
        va_cb = ttk.Combobox(va_row, textvariable=self.var_title_valign, width=8,
                             state="readonly", values=list(VALIGN_KO.values()))
        va_cb.pack(side="left", padx=6)
        va_cb.bind("<<ComboboxSelected>>", lambda e: self.on_title_layout())

        box_align = ttk.LabelFrame(tab_cal, text="글자 정렬", padding=8)
        box_align.pack(fill="x", pady=(10, 0))
        self.var_align = {}
        for key, label in (("num_align", "날짜 숫자 정렬"), ("title_align", "제목 정렬")):
            row = ttk.Frame(box_align)
            row.pack(fill="x", pady=3)
            ttk.Label(row, text=label, width=24).pack(side="left")
            var = tk.StringVar(value=ALIGN_KO.get(self.settings.get(key, "center"), "가운데"))
            self.var_align[key] = var
            cb = ttk.Combobox(row, textvariable=var, width=8, state="readonly",
                              values=list(ALIGN_KO.values()))
            cb.pack(side="left", padx=6)
            cb.bind("<<ComboboxSelected>>",
                    lambda e, k=key, v=var: self.on_align(k, v))

        box_hol = ttk.LabelFrame(tab_cal, text="국경일 표시", padding=10)
        box_hol.pack(fill="x", pady=(12, 0))
        self.var_holidays = tk.BooleanVar(value=self.cal.show_holidays)
        ttk.Checkbutton(box_hol, text="달력에 국경일·공휴일 표시 (날짜 빨간색, 이름은 상세 현황 제목에)",
                        style="V.TCheckbutton", variable=self.var_holidays,
                        command=self.on_toggle_holidays).pack(anchor="w")

        box_rows = ttk.LabelFrame(tab_cal, text="상세 현황 창 크기", padding=10)
        box_rows.pack(fill="x", pady=(12, 0))
        rrow = ttk.Frame(box_rows)
        rrow.pack(fill="x", pady=3)
        ttk.Label(rrow, text="표시 칸 수(줄)", width=24).pack(side="left")
        self.var_detail_rows = tk.StringVar(value=str(self.settings.get("detail_rows", 10)))
        rows_cb = ttk.Combobox(rrow, textvariable=self.var_detail_rows, width=8,
                               state="readonly", values=[str(v) for v in range(3, 31)])
        rows_cb.pack(side="left", padx=6)
        rows_cb.bind("<<ComboboxSelected>>", lambda e: self.on_detail_rows())
        ttk.Label(rrow, text="(기본 10칸)").pack(side="left")

        for _b in (box_rows, box_align, box_hol):      # 상단 순서: 창 크기, 글자 정렬, 국경일
            _b.pack_configure(before=box_color, pady=(0, 10))

        ttk.Button(tab_cal, text="기본값으로 되돌리기",
                   command=self.reset_colors).pack(anchor="w", pady=(12, 0))
        self.refresh_swatches()

        tab_duty = ttk.Frame(nb, padding=12)
        nb.add(tab_duty, text="근무자 설정")
        box_sw = ttk.LabelFrame(tab_duty, text="근무자 명단 변경 시간", padding=10)
        box_sw.pack(fill="x")
        ttk.Label(box_sw, justify="left", wraplength=340,
                  text="이 시간 전에는 오전 근무자, 이 시간부터는 오후 근무자 명단이 "
                       "표시됩니다. (기본 12:00)").pack(anchor="w", pady=(0, 8))
        row_sw = ttk.Frame(box_sw)
        row_sw.pack(anchor="w")
        v_sw = tk.StringVar(value=self.duty_switch_time())
        cb_sw = ttk.Combobox(row_sw, textvariable=v_sw, values=TIME_VALUES, width=9, height=12)
        cb_sw.pack(side="left")
        setup_time_combo(cb_sw, v_sw)

        def apply_switch(val=None):
            try:
                t = normalize_time(v_sw.get if val is None else val)
            except ValueError:
                t = ""
            if not t:
                return messagebox.showwarning("입력 오류", "시간을 00:00~23:59 형식으로 입력하세요.",
                                              parent=self.settings_win)
            v_sw.set(t)
            self.settings["duty_switch"] = t
            save_settings(self.settings)
            self.update_duty()

        ttk.Button(row_sw, text="적용", command=lambda: apply_switch(v_sw.get())).pack(
            side="left", padx=(8, 4))
        ttk.Button(row_sw, text="기본(12:00)", command=lambda: apply_switch("12:00")).pack(
            side="left")
        cb_sw.bind("<Return>", lambda e: apply_switch(v_sw.get()))

        box_df = ttk.LabelFrame(tab_duty, text="근무자 현황 글꼴 (변경 즉시 적용·저장)", padding=10)
        box_df.pack(fill="x", pady=(14, 0))
        self.duty_swatches = {}
        base_sz = abs(int(tkfont.nametofont("TkDefaultFont").cget("size")))
        for key, label in self.DUTY_FONT_ITEMS:
            ttk.Label(box_df, text=label).pack(anchor="w", pady=(6, 0))
            for part, pname in self.DUTY_PARTS:
                kp = f"{key}_{part}"
                row = ttk.Frame(box_df)
                row.pack(fill="x", pady=(1, 1))
                ttk.Label(row, text=pname, width=6).pack(side="left", padx=(12, 0))
                v_sz = tk.StringVar(value=str(
                    self.settings.get(f"duty_{kp}_size")
                    or self.settings.get(f"duty_{key}_size") or base_sz))

                def on_size(k=kp, v=v_sz):
                    try:
                        n = max(7, min(24, int(v.get())))
                    except ValueError:
                        return
                    self.set_duty_font(k, "size", n)
                sp = ttk.Spinbox(row, from_=7, to=24, width=4, textvariable=v_sz,
                                 command=on_size)
                sp.pack(side="left", padx=(4, 8))
                sp.bind("<Return>", lambda e, f=on_size: f())
                sp.bind("<FocusOut>", lambda e, f=on_size: f())
                v_b = tk.BooleanVar(value=bool(self.settings.get(
                    f"duty_{kp}_bold", self.settings.get(f"duty_{key}_bold", False))))
                ttk.Checkbutton(row, text="굵게", style="V.TCheckbutton", variable=v_b,
                                command=lambda k=kp, v=v_b: self.set_duty_font(k, "bold", v.get())
                                ).pack(side="left", padx=(0, 8))
                sw = tk.Label(row, width=4, relief="solid", bd=1)
                sw.pack(side="left", padx=4)
                self.duty_swatches[kp] = sw
                ttk.Button(row, text="색상", width=5,
                           command=lambda k=kp: self.pick_duty_color(k)).pack(side="left")
                ttk.Button(row, text="기본", width=5,
                           command=lambda k=kp: self.set_duty_font(k, "color", "")).pack(
                    side="left", padx=(4, 0))
        self.refresh_duty_swatches()

        tab_info = ttk.Frame(nb, padding=12)
        nb.add(tab_info, text="정보")
        ttk.Label(tab_info, text=f"DB 파일:\n{DB_PATH}", wraplength=320, justify="left").pack(
            anchor="w", pady=6)
        ttk.Label(tab_info, text=f"설정 파일:\n{SETTINGS_PATH}", wraplength=320,
                  justify="left").pack(anchor="w", pady=6)
        for title, path in (("사유 목록 파일", REASONS_PATH),
                            ("제목 목록 파일", TITLES_PATH), ("재적 명단 파일", ROSTER_PATH),
                            ("근무자 상태 목록 파일", STATUS_PATH),
                            ("추가 공휴일 파일", HOLIDAYS_EXTRA_PATH)):
            row = ttk.Frame(tab_info)
            row.pack(fill="x", pady=6)
            ttk.Label(row, text=f"{title}:\n{path}", wraplength=270, justify="left").pack(
                side="left", fill="x", expand=True)
            ttk.Button(row, text="파일 열기", width=10,
                       command=lambda p=path: self.open_in_notepad(p)).pack(
                side="right", padx=(6, 0))

        ttk.Button(win, text="닫기", command=win.destroy).pack(pady=(0, 8))

        win.update_idletasks()
        need = max(sf_view.inner.winfo_reqheight(), sf_cal.inner.winfo_reqheight()) + 120
        w = 480
        h = max(600, min(need, self.winfo_screenheight() - 120))
        x = self.winfo_rootx() + (self.winfo_width() - w) // 2
        y = self.winfo_rooty() + (self.winfo_height() - h) // 2
        x = max(0, min(x, self.winfo_screenwidth() - w))
        y = max(0, min(y, self.winfo_screenheight() - h - 60))
        win.geometry(f"{w}x{h}+{x}+{y}")
        win.minsize(380, 320)
        win.update_idletasks()
        win.attributes("-topmost", bool(self.settings.get("main_topmost", False)))
        win.deiconify()
        win.lift()
        set_titlebar_color(win, self.settings.get("titlebar_bg"),
                           self.settings.get("titlebar_fg"))
        win.update()
        win.attributes("-alpha", 1.0)

    # ----- 일정 -----
    def refresh_marks(self):
        self.cal.calevent_remove("all")
        today = dt.date.today()
        has_today = False
        marks = {}
        titles = {}
        self.cal.marks = marks
        self.cal.titles = titles
        for r in all_events():
            d = dt.datetime.strptime(r["event_dt"], FMT).date()
            wd = d.weekday()
            if d == today:
                tag = "today"
                has_today = True
            else:
                tag = "has_sat" if wd == 5 else "has_sun" if wd == 6 else "has"
            marks[d] = tag
            titles.setdefault(d, []).append((group_pick.cal_title(r["title"]), r["reason"] or "", time_text(
                r["event_dt"], r["alert"], r["end_time"])))
            self.cal.calevent_create(d, r["title"], tag)
        marks[today] = "today"
        if not has_today:
            self.cal.calevent_create(today, "오늘", "today")
        self._marked_day = today
        try:
            self.cal._display_calendar()
        except Exception:
            pass

    def refresh_list(self):
        date_str = self.cal.get_date()
        try:
            hol = (holiday_name(dt.datetime.strptime(date_str, "%Y-%m-%d").date())
                   if self.cal.show_holidays else None)
        except (ValueError, AttributeError):
            hol = None
        self.form.configure(
            text=f"일정 추가 (양력 {date_str} / {lunar_text(date_str)})"
                 + (f" · {hol}" if hol else ""))
        self.detail_box.configure(text="상세 현황" + (f" · {hol}" if hol else ""))
        self.tree.delete(*self.tree.get_children())
        for n, r in enumerate(events_covering(self.cal.get_date()), 1):
            self.tree.insert("", "end", iid=str(r["id"]), values=(
                n, self.time_label(r), group_pick.detail_title(r["title"], r["reason"] or ""), r["reason"] or "", r["memo"] or ""))
        group_pick.fit_detail_rows(self)
        self.after_idle(self.update_tree_lines)
        self.after_idle(self.update_duty)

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
        """(오늘, 재적 명단, 근무자, 휴가자 {이름: 상태})"""
        roster = load_roster()
        today, ov = self.duty_overrides()
        leave = {}
        pm_in, pm_out, pm_man = {}, {}, set()
        pm_t = {}
        multi = {}
        rules = dict(load_reason_rules())
        from group_pick import is_work_reason
        load_titles()                      # 근무 항목 목록 갱신
        _td = dt.date.fromisoformat(today)
        day_off = _td.weekday() >= 5 or holiday_name(_td) is not None   # 휴일에는 여러 날 휴가에 포함하지 않음
        for r in events_covering(today):
            if day_off and r["end_date"]:
                continue
            reason = (r["reason"] or "").strip()
            if not reason:
                continue
            rule = rules.get(reason)
            if is_work_reason(reason):        # 야간근무 등: 근무이므로 부재로 계산하지 않음
                continue
            if rule == "x":                 # 휴가 아님(휴일근무, 야간근무 등)
                continue
            if rule is None:                # 시간 미지정(조퇴 등): 등록한 일정의 시간 사용
                has_t = r["alert"] or r["event_dt"][11:16] != "00:00"
                if has_t:
                    rule = (r["event_dt"][11:16], r["end_time"] or WORK_END)
                else:
                    rule = (WORK_START, WORK_END) if reason != "조퇴" else ("12:00", WORK_END)
            s_t, e_t = rule
            if e_t <= s_t:
                e_t = "24:00"      # 야간 종료(다음날 종료)는 당일 끝까지로 계산
            if s_t <= WORK_START and e_t >= WORK_END:
                kind, label = "full", reason
            elif s_t <= WORK_START:
                kind, label = "am", f"{reason} ~{e_t}"
            elif e_t >= WORK_END:
                kind, label = "pm", f"{s_t} {reason}"
            elif e_t <= "13:00":
                kind, label = "am", f"{reason} ~{e_t}"
            else:
                kind, label = "pm", f"{s_t}~{e_t} {reason}"
            for name in roster:
                if name in (r["title"] or ""):
                    if r["end_date"]:       # 여러 날 휴가: 설정 인원 줄에 표시
                        per = (r["event_dt"][5:10] + "~" + r["end_date"][5:10]).replace("-", "/")
                        multi.setdefault(name, [])
                        if per not in multi[name]:
                            multi[name].append(per)
                    if kind == "pm":        # 오전 근무, 오후 부재/조퇴
                        pm_out[name] = label
                        pm_t[name] = s_t
                    else:
                        leave.setdefault(name, []).append(reason)
                        if kind == "am":    # 오전 부재, 오후 출근
                            pm_in[name] = label
        from roster_groups import apply_group_absence
        apply_group_absence(events_covering(today), leave, pm_in, pm_out, pm_t)      # 지회총회/조합총회 일괄 부재
        leave = {n: "/".join(v) for n, v in leave.items()}
        other = {}
        for name, st in ov.items():
            if name not in roster:
                continue
            if st == "출근":
                leave.pop(name, None)
                pm_in.pop(name, None)
                pm_out.pop(name, None)
            elif st and st != "(자동)":
                if "오후" in st:            # 오후반차 등: 오전 근무, 오후 조퇴
                    pm_out[name] = st
                    pm_man.add(name)
                    continue
                leave.pop(name, None)
                other[name] = st
                if "오전" in st:            # 오전반차 등: 오후 출근
                    pm_in[name] = st
        work = [n for n in roster if n not in leave and n not in other]
        pm_work = [n for n in roster if n in pm_in or (
            n not in leave and n not in other and n not in pm_out)]
        self._pm = (pm_in, pm_out, pm_work)
        self._pm_man = pm_man
        self._multi = {n: "/".join(v) for n, v in multi.items()}
        self._pm_t = {n: t for n, t in pm_t.items() if n in pm_out and n not in leave}
        return today, roster, work, leave, other

    @staticmethod
    def day_part(r):
        """시간이 있는 사유 일정의 구분: 'am'(낮 12시 전 시작·13시 이전 종료), 'pm'(12시 이후 시작), 그 외 종일"""
        start = r["event_dt"][11:16]
        if not r["alert"] and start == "00:00":
            return None
        end = r["end_time"] or ""
        if start >= "12:00":
            return "pm"
        if end and end <= "13:00":
            return "am"
        return None

    def duty_switch_time(self):
        try:
            return normalize_time(self.settings.get("duty_switch", "12:00")) or "12:00"
        except ValueError:
            return "12:00"

    def update_duty(self):
        """변경 시간 전: 오전 근무자 / 이후: 오후 근무자 명단 표시"""
        try:
            today, roster, work, leave, other = self.duty_state()
            pm_in, pm_out, pm_work = self._pm
            pm_man = self._pm_man
            sw = self.duty_switch_time()
            now_hm = dt.datetime.now().strftime("%H:%M")
            # 오후 부재(조퇴) 예정자 중 아직 퇴근 시간 전인 사람은 근무자로 포함하고 시간 표시
            extra = {n for n, t in self._pm_t.items()
                     if n not in pm_man and n not in other and now_hm < t}
            aft = [n for n in roster if n in pm_work or n in extra]
            tag = lambda n: f"{n}({pm_out[n]})" if n in extra else n
            afternoon = dt.datetime.now().strftime("%H:%M") >= sw
            def order(lst):     # 시간이 달린 인원(조퇴 등)은 맨 뒤, 시간 순
                plain = [n for n in lst if n not in extra]
                timed = sorted((n for n in lst if n in extra), key=lambda n: self._pm_t[n])
                return plain + timed
            if afternoon:
                cur, names = "오후", aft
                absent = [n for n in roster if n not in aft]
                n_leave = len([n for n in absent if n in leave or (n in pm_out and n not in pm_man)])
                n_other = len([n for n in absent if n in other or n in pm_man])
            else:
                cur, names = "오전", work
                n_leave, n_other = len(leave), len(other)
            self.duty_box.configure(
                text=(f"금일 근무자 현황 ({today})  재적 {len(roster)}명"
                      f" · 휴가 {n_leave}명 · 기타 {n_other}명"))
            self._set_wrapped(self.lbl_work, f"{cur} 근무 {len(names)}명:",
                              [tag(n) for n in order(names)])
            _, ov = self.duty_overrides()
            # 인원별 상태 설정에서 직접 지정한 인원은 '기타 인원'에만 표시 (오전/오후 부재에서 제외)
            set_man = {n for n in roster if ov.get(n) and ov[n] != "(자동)"}
            pin_names = [n for n in roster if n in pm_in and n not in set_man]
            pout_names = [n for n in roster if n in pm_out and n not in set_man]
            self._set_wrapped(self.lbl_pm_in, f"오전 부재 {len(pin_names)}명:",
                              [f"{n}({pm_in[n]})" for n in pin_names])
            self._set_wrapped(self.lbl_pm_out, f"오후 부재 {len(pout_names)}명:",
                              [f"{n}({pm_out[n]})" for n in sorted(
                                  pout_names, key=lambda x: self._pm_t.get(x, "99:99"))])
            multi = getattr(self, "_multi", {})
            man = [((f"{n}({multi[n]})", "multi") if n in multi else f"{n}({ov[n]})")
               for n in roster if ov.get(n) and ov[n] != "(자동)"]     # 기간 휴가자는 기간 휴가자 글꼴로
            man += [(f"{n}({multi[n]})", "multi") for n in roster if n in multi
                    and not (ov.get(n) and ov[n] != "(자동)")]     # 여러 날 휴가자는 항상 맨 뒤
            self._set_wrapped(self.lbl_manual, "기타 인원:", man)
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

    def open_leave_stats(self):
        """재적 인원별 휴가 항목 통계 창"""
        try:
            from leave_stats_window import open_leave_stats
            open_leave_stats(self, holiday_fn=globals().get("holiday_name"),
                             db_path=globals().get("DB_PATH"))
        except Exception as e:
            from tkinter import messagebox
            messagebox.showerror("휴가(근무)통계", f"휴가(근무)통계 창을 열 수 없습니다.\n{e}", parent=self)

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
                            "(오늘 하루만 적용)\n상태 목록은 duty_statuses.txt에서 수정합니다.", justify="left").grid(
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
            cbx = ttk.Combobox(f, textvariable=v, values=self.duty_status_list(), width=10)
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

    @staticmethod
    def time_label(r):
        if r["end_date"]:
            return (r["event_dt"][5:10] + "~" + r["end_date"][5:10]).replace("-", "/")
        return time_text(r["event_dt"], r["alert"], r["end_time"])

    def toggle_panel(self):
        """오른쪽 일정 등록 패널을 접거나 펴면 달력이 함께 넓어지거나 좁아짐"""
        self.panel_visible = not self.panel_visible
        if self.panel_visible:
            self.right_panel.pack(side="right", fill="both", padx=8, pady=8,
                                  before=self.btn_panel)
            self.btn_panel.configure(image=self.arrow_r)
        else:
            self.right_panel.pack_forget()
            self.btn_panel.configure(image=self.arrow_l)
        self.settings["panel_visible"] = self.panel_visible
        save_settings(self.settings)
        self.cal.panel_open = self.panel_visible
        self.after(50, self._redraw_cal)

    def _redraw_cal(self):
        try:
            self.cal._display_calendar()
        except Exception:
            pass

    def on_toggle_titles(self):
        self.cal.show_titles = self.var_show_titles.get()
        self.settings["show_titles"] = self.var_show_titles.get()
        save_settings(self.settings)
        try:
            self.cal._display_calendar()
        except Exception:
            pass

    def on_toggle_time(self):
        self.cal.show_time = self.var_show_time.get()
        self.settings["show_time"] = self.var_show_time.get()
        save_settings(self.settings)
        try:
            self.cal._display_calendar()
        except Exception:
            pass

    def update_tree_lines(self):
        """상세 현황 표를 현재 테마/글꼴에 맞게 다시 그림 (구분선은 표가 직접 그림)"""
        try:
            self.tree.restyle()
        except Exception:
            pass

    def on_toggle_holidays(self):
        self.cal.show_holidays = self.var_holidays.get()
        self.settings["show_holidays"] = self.cal.show_holidays
        save_settings(self.settings)
        try:
            self.cal._display_calendar()
        except Exception:
            pass
        self.refresh_list()

    def apply_detail_rows(self):
        try:
            n = max(3, min(30, int(self.settings.get("detail_rows", 10))))
            self.tree.configure(height=n)
            self.after_idle(self.update_tree_lines)
        except (tk.TclError, ValueError, AttributeError):
            pass

    def on_detail_rows(self):
        try:
            self.settings["detail_rows"] = int(self.var_detail_rows.get())
        except ValueError:
            return
        save_settings(self.settings)
        self.apply_detail_rows()

    def open_in_notepad(self, path):
        if path == HOLIDAYS_EXTRA_PATH and not os.path.exists(path):
            try:
                with open(path, "w", encoding="utf-8-sig") as f:
                    f.write("# 추가 공휴일 - 한 줄에 하나씩 '날짜, 이름' 형식으로 입력 (예: 2026-06-03, 지방선거일)\n"
                            "# 임시공휴일·선거일처럼 프로그램이 미리 알 수 없는 날을 추가합니다.\n"
                            "# 저장 후 달력의 달을 다시 넘기면 반영됩니다.\n")
            except OSError as e:
                return messagebox.showerror("파일 만들기 실패", str(e))
        if not os.path.exists(path):
            return messagebox.showinfo("파일 없음", f"아직 만들어지지 않은 파일입니다.\n{path}")
        try:
            subprocess.Popen(["notepad.exe", path])
        except OSError:
            try:
                os.startfile(path)
            except Exception as e:
                messagebox.showerror("열기 실패", str(e))

    def on_toggle_fixed_h(self):
        self.cal.fixed_height = self.var_fixed_h.get()
        self.settings["fixed_height"] = self.var_fixed_h.get()
        save_settings(self.settings)
        try:
            self.cal._display_calendar()
        except Exception:
            pass

    def on_toggle_month_move(self):
        self.cal.allow_month_move = self.var_month_move.get()
        self.settings["month_move"] = self.var_month_move.get()
        save_settings(self.settings)

    def _update_ed_hint(self):
        """종료일이 비어 있고 커서가 없을 때만 흐릿한 12/29 안내 표시"""
        try:
            show = not self.var_enddate.get() and self.focus_get() is not self.ent_enddate
            if show:
                self.lbl_ed_hint.configure(bg=T.get("field", "white"))
                self.lbl_ed_hint.place(x=4, rely=0.5, anchor="w")
            else:
                self.lbl_ed_hint.place_forget()
        except (tk.TclError, KeyError):
            pass

    def _release_enddate_focus(self, event):
        """종료일 밖(빈 공간 포함)을 클릭하면 종료일의 커서 해제"""
        try:
            if event.widget in (self.ent_enddate, self.lbl_ed_hint):
                return
            if self.focus_get() is self.ent_enddate:
                self.focus_set()
            self.after_idle(self._update_ed_hint)
        except (tk.TclError, KeyError):
            pass

    def on_add(self):
        title = self.var_title.get().strip()
        if not title:
            return messagebox.showwarning("입력 오류", "제목을 입력하세요.")
        try:
            start = normalize_time(self.var_time.get())
            self.var_time.set(start)
        except ValueError:
            start = "?"
        try:
            base_date = (getattr(self, "editing_start", None)
                         if self.editing_id is not None else None) or self.cal.get_date()
            end_date = parse_end_date(base_date, self.var_enddate.get())
        except ValueError:
            return messagebox.showwarning(
                "입력 오류", "종료일은 시작 날짜와 같거나 이후의 날짜로 입력하세요. (예: 12/29)")
        if end_date:
            start = ""
            self.var_time.set("")
            self.var_end.set("")
        has_time = bool(start)
        try:
            event_dt = dt.datetime.strptime(
                f"{base_date} {start or '00:00'}", FMT)
            end_time = check_end(event_dt, self.var_end.get(), has_time)
        except ValueError:
            return messagebox.showwarning(
                "입력 오류",
                "시간은 HH:MM 형식으로 입력하고, 종료 시간은 시작 시간 이후로 입력하세요.")

        memo = self.var_memo.get().strip()
        reason = self.var_reason.get().strip()
        if self.editing_id is not None:
            update_event(self.editing_id, title, event_dt, memo, has_time, reason, end_time,
                         end_date)
            self.end_edit()
        else:
            add_event(title, event_dt, memo, has_time, reason, end_time, end_date)
        self.var_enddate.set("")
        self.var_title.set("")
        self.var_memo.set("")
        self.var_reason.set("")
        self.refresh_marks()
        self.refresh_list()

    def on_global_click(self, event):
        """프로그램의 빈 공간을 클릭하면 달력 날짜와 일정 목록의 선택을 모두 해제"""
        try:
            w = event.widget
            if w.winfo_toplevel() is not self:
                return
            if w.winfo_class() not in ("Tk", "TFrame", "Frame", "TLabel", "TLabelframe"):
                return
            p = w
            while p is not None:
                if p is self.cal or p is self.tree:
                    return
                p = p.master
        except Exception:
            return
        self.tree.selection_remove(*self.tree.selection())
        self.cal.clear_selection()
        try:
            if self.focus_get() in self.entries:
                self.focus_set()          # 입력칸 커서 제거
        except (KeyError, tk.TclError):
            pass

    def on_day_click(self, event):
        """달력 날짜를 한 번 클릭하면 입력칸 커서 제거 (더블클릭은 제목으로 이동)"""
        try:
            w = event.widget
            if w.winfo_toplevel() is not self:
                return
            for week in self.cal._calendar:
                for lab in week:
                    if w is lab or w.master is lab:
                        if self.focus_get() in self.entries:
                            self.focus_set()
                        return
        except Exception:
            return

    def on_global_double(self, event):
        """달력 날짜를 더블클릭하면 제목 입력칸으로 커서 이동"""
        try:
            w = event.widget
            if w.winfo_toplevel() is not self:
                return
            for week in self.cal._calendar:
                for lab in week:
                    if w is lab or w.master is lab:
                        if self.panel_visible:
                            self.focus_title_end()
                        else:
                            self.open_quick_add(lab)
                        return
        except Exception:
            return

    def open_quick_add(self, anchor=None):
        """입력 패널이 닫힌 상태에서 날짜 더블클릭 시 간단 일정 추가창 표시"""
        old = getattr(self, "quick_win", None)
        if old is not None:
            try:
                old.destroy()
            except tk.TclError:
                pass
        date_str = self.cal.get_date()
        win = self.quick_win = tk.Toplevel(self)
        win.title(f"일정 추가 ({date_str})")
        win.transient(self)
        win.resizable(False, False)
        win.withdraw()
        try:
            if self.attributes("-topmost"):
                win.attributes("-topmost", True)
        except tk.TclError:
            pass
        v_title, v_memo = tk.StringVar(), tk.StringVar()
        v_time, v_end, v_reason = tk.StringVar(), tk.StringVar(), tk.StringVar()
        f = ttk.Frame(win, padding=10)
        f.pack(fill="both", expand=True)
        f.columnconfigure(1, weight=1)
        ttk.Label(f, text="제목").grid(row=0, column=0, sticky="w", padx=4, pady=2)
        e_title = ttk.Combobox(
            f, textvariable=v_title, values=load_titles(), width=18, height=10,
            postcommand=lambda: e_title.configure(values=load_titles()))
        e_title.grid(row=0, column=1, sticky="ew", padx=4, pady=2)
        group_pick.bind_title_picker(e_title, v_title, win, load_roster, v_reason)
        ttk.Label(f, text="사유").grid(row=0, column=2, sticky="w", padx=4, pady=2)
        c_reason = ttk.Combobox(
            f, textvariable=v_reason, values=load_reasons(), width=9, height=10,
            postcommand=lambda: c_reason.configure(values=load_reasons()))
        c_reason.grid(row=0, column=3, sticky="ew", padx=4, pady=2)
        ttk.Label(f, text="메모").grid(row=1, column=0, sticky="w", padx=4, pady=2)
        e_memo = ttk.Entry(f, textvariable=v_memo, width=34)
        e_memo.grid(row=1, column=1, columnspan=3, sticky="ew", padx=4, pady=2)
        c_time, c_end = make_time_row(f, 2, v_time, v_end)
        v_enddate = tk.StringVar()
        ttk.Label(f, text="종료일").grid(row=3, column=0, sticky="w", padx=4, pady=2)
        e_enddate = ttk.Entry(f, textvariable=v_enddate, width=10)
        e_enddate.grid(row=3, column=1, sticky="w", padx=4, pady=2)
        ttk.Label(f, text="(비우면 하루 일정, 예: 12/29)").grid(
            row=3, column=2, columnspan=2, sticky="w", padx=4, pady=2)

        def close(_e=None):
            self.quick_win = None
            win.destroy()

        def submit(_e=None):
            title = v_title.get().strip()
            if not title:
                messagebox.showwarning("입력 오류", "제목을 입력하세요.", parent=win)
                return
            try:
                start = normalize_time(v_time.get())
                v_time.set(start)
            except ValueError:
                start = "?"
            try:
                end_date = parse_end_date(date_str, v_enddate.get())
            except ValueError:
                messagebox.showwarning(
                    "입력 오류",
                    "종료일은 시작 날짜와 같거나 이후의 날짜로 입력하세요. (예: 12/29)",
                    parent=win)
                return
            if end_date:
                start = ""
                v_time.set("")
                v_end.set("")
            try:
                event_dt = dt.datetime.strptime(f"{date_str} {start or '00:00'}", FMT)
                end_time = check_end(event_dt, v_end.get(), bool(start))
            except ValueError:
                messagebox.showwarning(
                    "입력 오류",
                    "시간은 HH:MM 형식으로 입력하고, 종료 시간은 시작 시간 이후로 입력하세요.",
                    parent=win)
                return
            add_event(title, event_dt, v_memo.get().strip(), bool(start),
                      v_reason.get().strip(), end_time, end_date)
            close()
            self.refresh_marks()
            self.refresh_list()

        bt = ttk.Frame(f)
        bt.grid(row=4, column=0, columnspan=4, pady=(8, 0))
        ttk.Button(bt, text="등록", command=submit).pack(side="left", padx=3)
        ttk.Button(bt, text="닫기", command=close).pack(side="left", padx=3)
        e_title.bind("<Return>", lambda e: e_memo.focus_set())
        e_memo.bind("<Return>", lambda e: c_time.focus_set())
        c_time.bind("<Return>", lambda e: c_end.focus_set())
        c_end.bind("<Return>", lambda e: e_enddate.focus_set())
        e_enddate.bind("<Return>", submit)
        win.bind("<Escape>", close)
        win.protocol("WM_DELETE_WINDOW", close)
        for e in (e_title, e_memo):
            e.bind("<FocusIn>", lambda ev: win.after(40, lambda: set_hangul_mode(win)), add="+")

        win.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        wl, wt, sw, sh = 0, 0, self.winfo_screenwidth(), self.winfo_screenheight() - 60
        if sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes
                r = wintypes.RECT()
                if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):
                    wl, wt, sw, sh = r.left, r.top, r.right, r.bottom   # 작업 영역(작업표시줄 제외)
            except Exception:
                pass
        h += 50                                  # 제목 표시줄/테두리 여유
        try:
            ax, ay = anchor.winfo_rootx(), anchor.winfo_rooty()
            aw, ah = anchor.winfo_width(), anchor.winfo_height()
            if ax - w - 4 >= 0:                 # 1순위: 날짜 칸 왼쪽
                x, y = ax - w - 4, ay
            elif ax + aw + 4 + w <= sw:         # 2순위: 날짜 칸 오른쪽
                x, y = ax + aw + 4, ay
            else:                               # 좌우 모두 불가: 아래, 안 되면 위
                x = ax + (aw - w) // 2
                if ay + ah + 4 + h <= sh:
                    y = ay + ah + 4
                elif ay - h - 4 >= 0:
                    y = ay - h - 4
                else:
                    y = (sh - h) // 2
        except Exception:
            x = self.winfo_x() + (self.winfo_width() - w) // 2
            y = self.winfo_y() + (self.winfo_height() - h) // 2
        x = max(wl, min(x, sw - w))
        y = max(wt, min(y, sh - h))
        win.geometry(f"+{x}+{y}")
        win.deiconify()
        win.update_idletasks()
        try:                                     # 실제 크기로 한 번 더 보정
            over = win.winfo_rooty() + win.winfo_height() + 8 - sh
            if over > 0:
                win.geometry(f"+{win.winfo_x()}+{max(wt, win.winfo_y() - over)}")
        except tk.TclError:
            pass
        set_titlebar_color(win, self.settings.get("titlebar_bg"),
                           self.settings.get("titlebar_fg"))
        win.lift()
        win.focus_force()
        e_title.focus_set()

    def on_field_enter(self, idx):
        """엔터: 제목 → 메모 → 시간 → 알림 순으로 이동 (잠긴 칸은 건너뜀)"""
        for nxt in self.entries[idx + 1:]:
            try:
                if str(nxt.cget("state")) == "disabled":
                    break
                nxt.focus_set()
                nxt.selection_clear()
                nxt.icursor("end")
            except tk.TclError:
                pass
            break
        return "break"

    def on_tree_enter(self, event):
        """일정 목록에서 엔터: 선택(또는 커서가 놓인) 일정 수정"""
        if not self.tree.selection():
            cur = self.tree.focus()
            if cur:
                self.tree.selection_set(cur)
        self.on_edit()
        return "break"

    def on_tree_double_click(self, event):
        """일정 행을 더블클릭하면 '선택 일정 수정'과 같이 수정 모드로 전환"""
        if self.tree.identify_region(event.x, event.y) not in ("cell", "tree"):
            return
        row = self.tree.identify_row(event.y)
        if not row:
            return
        self.tree.selection_set(row)
        self.on_edit()
        return "break"

    def on_edit(self):
        sel = self.tree.selection()
        if not sel:
            return messagebox.showinfo("수정", "수정할 일정을 목록에서 선택하세요.")
        if len(sel) > 1:
            return messagebox.showinfo("수정", "수정은 일정을 한 건만 선택했을 때 가능합니다.")
        eid = int(sel[0])
        with db() as c:
            ev = c.execute("SELECT * FROM events WHERE id=?", (eid,)).fetchone()
        if not ev:
            return
        self.editing_id = eid
        self.editing_start = ev["event_dt"][:10]      # 기간 일정은 중간 날짜에서 수정해도 시작일 유지
        self.var_title.set(ev["title"])
        self.var_memo.set(ev["memo"] or "")
        self.var_reason.set(ev["reason"] or "")
        has_time = bool(ev["alert"]) or ev["event_dt"][11:] != "00:00"
        self.var_time.set(ev["event_dt"][11:] if has_time else "")
        self.var_end.set(ev["end_time"] or "")
        self.var_enddate.set((ev["end_date"] or "")[5:].replace("-", "/"))
        self.btn_add.configure(text="수정 저장")
        self.btn_cancel.pack(side="left", padx=2)
        self.focus_title_end()

    def focus_title_end(self):
        """제목 입력칸으로 포커스를 옮기고 커서를 글 맨 끝에 둠"""
        def go():
            try:
                ent = self.entries[0]
                ent.focus_set()
                ent.selection_clear()
                ent.icursor("end")
                ent.xview_moveto(1.0)
            except Exception:
                pass
        go()
        self.after_idle(go)

    def on_cal_selected(self, event=None):
        """수정 중 다른 날짜를 선택하면 수정을 취소하고 입력칸을 초기화"""
        if getattr(self, "editing_id", None) is not None:
            self.end_edit()
        self.refresh_list()

    def end_edit(self):
        self.editing_id = None
        self.editing_start = None
        self.var_title.set("")
        self.var_memo.set("")
        self.var_reason.set("")
        self.var_time.set("")
        self.var_end.set("")
        self.var_enddate.set("")
        self.btn_add.configure(text="등록")
        self.btn_cancel.pack_forget()

    def on_delete(self):
        sel = self.tree.selection()
        if not sel:
            return
        ids = [int(i) for i in sel]
        msg = ("선택한 일정을 삭제할까요?" if len(ids) == 1
               else f"선택한 일정 {len(ids)}건을 모두 삭제할까요?")
        if not messagebox.askyesno("삭제", msg):
            return
        for eid in ids:
            delete_event(eid)
            if self.editing_id == eid:
                self.end_edit()
        self.refresh_marks()
        self.refresh_list()

    def on_delete_all(self):
        """상세 현황에 표시된 모든 일정 삭제"""
        ids = [int(i) for i in self.tree.get_children()]
        if not ids:
            return messagebox.showinfo("전체 삭제", "삭제할 일정이 없습니다.")
        msg = (f"{self.cal.get_date()} 상세 현황의 일정 {len(ids)}건을 모두 삭제할까요?\n"
               "(여러 날 일정은 기간 전체가 삭제됩니다.)")
        if not messagebox.askyesno("전체 삭제", msg, icon="warning"):
            return
        for eid in ids:
            delete_event(eid)
        if self.editing_id in ids:
            self.end_edit()
        self.refresh_marks()
        self.refresh_list()

    def poll_day_rollover(self):
        if self._marked_day != dt.date.today():
            self.refresh_marks()
        self.after(1000, self.poll_day_rollover)


def main():
    init_db()
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
