# -*- coding: utf-8 -*-
"""테마·색·레이아웃 상수와 현재 테마 사전 T (다른 화면 모듈이 공유)"""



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


def contrast(hex_color):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#000000" if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else "#ffffff"


# ---------- 달력 (일요일 시작, 일/토 색상) ----------
MONTH_LABEL_WIDTH_KO = 4   # "12월" 표시 폭 (잘리면 5로 늘리세요)


MONTH_LABEL_WIDTH_EN = 9   # "September" 등 영문 월 이름 폭


FIXED_LINES = 3  # '날짜 세로크기 유지' 사용 시 칸마다 표시하는 제목 줄 수
