# -*- coding: utf-8 -*-
"""Windows 전용 창 기능(제목 표시줄 색, 창 고정, 한글 입력 상태)"""
import sys
import tkinter.font as tkfont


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
