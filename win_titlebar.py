# -*- coding: utf-8 -*-
"""창 제목 표시줄 색(과 창 테두리 색)을 메인 화면 설정(settings.json의 titlebar_bg / titlebar_fg)과 같게 맞춘다.
Windows 11(빌드 22000 이상)에서만 색이 바뀌고, 그 외 환경에서는 아무 일도 하지 않는다.

이 모듈을 import 하면(맨 아래 install()) 프로그램 안에서 만들어지는 모든 tk.Toplevel 창에 자동으로 적용된다.
새 창을 만들 때 따로 코드를 넣지 않아도 같은 방식(숨김 -> 구성 -> 색 적용 -> 한 번 그린 뒤 표시)으로 열린다.

apply_soon(창, 설정폴더=None, border=False) - 직접 호출해도 되고(이미 적용된 창이면 설정만 갱신),
                                border=True 면 창 테두리를 검정 계통으로 칠한다.
"""
import json
import os
import re
import sys
import tkinter as tk

BASE_DIR = (os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
            else os.path.dirname(os.path.abspath(__file__)))
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
DEFAULT_BORDER = "#1e1e1e"   # border=True 인 창의 테두리색(검정 계통). settings.json의 "window_border"가 있으면 모든 창에 그 색을 씀
_cache = {}


def _colors(folder):
    path = os.path.join(folder or BASE_DIR, "settings.json")
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        return None, None, None
    hit = _cache.get(path)
    if hit and hit[0] == stamp:
        return hit[1], hit[2], hit[3]
    bg = fg = bd = None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        bg, fg, bd = data.get("titlebar_bg"), data.get("titlebar_fg"), data.get("window_border")
    except (OSError, ValueError, AttributeError):
        pass
    bg = bg if isinstance(bg, str) and _HEX.match(bg) else None
    fg = fg if isinstance(fg, str) and _HEX.match(fg) else None
    bd = bd if isinstance(bd, str) and _HEX.match(bd) else None
    _cache[path] = (stamp, bg, fg, bd)
    return bg, fg, bd


def apply(win, folder=None, quiet=False):
    """제목 표시줄/테두리 색을 적용. 색이 지난번과 같으면 아무것도 하지 않는다(창이 깜빡이지 않게).
    quiet=True 이면 화면을 건드리는 update_idletasks()도 부르지 않는다."""
    if sys.platform != "win32":
        return
    try:
        if not win.winfo_exists():
            return
        folder = getattr(win, "_wt_folder", None) or folder
        bg, fg, bd = _colors(folder)
        if bd is None and getattr(win, "_wt_border", False):
            bd = DEFAULT_BORDER
        if getattr(win, "_wt_last", None) == (bg, fg, bd):
            return
        import ctypes
        from ctypes import wintypes
        if not quiet:
            win.update_idletasks()
        user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
        user32.GetParent.argtypes = [wintypes.HWND]
        user32.GetParent.restype = wintypes.HWND
        dwm.DwmSetWindowAttribute.argtypes = [
            wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()

        def colorref(h):
            return int(h[1:3], 16) | (int(h[3:5], 16) << 8) | (int(h[5:7], 16) << 16)

        for attr, val in ((35, bg), (36, fg), (34, bd)):   # CAPTION_COLOR, TEXT_COLOR, BORDER_COLOR
            if attr == 34 and not val:
                continue                                    # 테두리는 지정한 창에만
            c = ctypes.c_uint(colorref(val) if val else 0xFFFFFFFF)   # 값이 없으면 시스템 기본색
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(c), ctypes.sizeof(c))
        win._wt_last = (bg, fg, bd)
    except Exception:
        pass


def apply_soon(win, folder=None, border=False):
    """창을 만든 직후(자동 호출됨). 메인 화면의 설정 창과 같은 방식으로 깜빡임을 막는다:
    창을 숨기고(withdraw) 투명하게 둔 채 내용을 다 채운 뒤, 색을 적용하고 화면에 올려 한 번 그린 다음
    투명을 푼다. (숨긴 동안 grab_set()이 실패해도 창이 보일 때까지 기다렸다가 실행한다)
    앱 코드가 직접 withdraw()한 창(나중에 직접 보여 주는 창)과 overrideredirect 창(팝업)은 억지로 띄우지 않는다."""
    if sys.platform != "win32":
        return
    if folder:
        win._wt_folder = folder
    if border:
        win._wt_border = True
    if getattr(win, "_wt_managed", False):
        win._wt_last = None              # 새 설정(폴더/테두리)을 곧 다시 적용
        return
    win._wt_managed = True
    try:
        win.withdraw()
        win.attributes("-alpha", 0.0)
    except Exception:
        pass
    try:                                  # 이후 앱 코드가 직접 숨기거나 보이면 기록
        orig_withdraw, orig_deiconify = win.withdraw, win.deiconify

        def withdraw():
            win._wt_user_hidden = True
            orig_withdraw()

        def deiconify():
            win._wt_user_hidden = False
            orig_deiconify()
        win.withdraw, win.deiconify = withdraw, deiconify
    except Exception:
        pass
    try:
        orig_grab = win.grab_set

        def grab_set():
            try:
                orig_grab()
            except tk.TclError:
                if win.winfo_exists():
                    win.after(30, grab_set)
        win.grab_set = grab_set
    except Exception:
        pass
    apply(win, folder)                   # 숨겨진 상태에서 먼저 색 적용

    def reveal():
        try:
            if not win.winfo_exists():
                return
            win._wt_last = None
            apply(win, folder, quiet=True)
            if win.overrideredirect() or getattr(win, "_wt_user_hidden", False):
                win.attributes("-alpha", 1.0)     # 팝업/앱이 직접 보여 줄 창: 투명만 풀어 둠
                return
            win.deiconify()
            win.lift()
            win._wt_last = None
            apply(win, folder, quiet=True)        # 보이기 직전에 한 번 더
            win.update()                          # 투명한 채로 먼저 그려 둠
            win.attributes("-alpha", 1.0)
            win.focus_force()
        except Exception:
            try:
                win.attributes("-alpha", 1.0)
            except Exception:
                pass

    def sync(e):
        if e.widget is win:              # 메인 설정에서 색을 바꿨을 때만 다시 적용됨
            apply(win, folder, quiet=True)

    try:
        win.after(20, reveal)
        win.bind("<FocusIn>", sync, add="+")
    except Exception:
        pass


_installed = False


def install(folder=None):
    """프로그램 안의 모든 tk.Toplevel 이 만들어질 때 apply_soon 이 자동으로 실행되게 한다 (한 번만)"""
    global _installed
    if _installed or sys.platform != "win32":
        return
    original = tk.Toplevel.__init__

    def init(self, *args, **kwargs):
        original(self, *args, **kwargs)
        try:
            apply_soon(self, folder)
        except Exception:
            pass
    tk.Toplevel.__init__ = init
    _installed = True


install()
