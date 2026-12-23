# -*- coding: utf-8 -*-
"""창 제목 표시줄/작업 표시줄 아이콘(schedule.ico) 적용 (로직 모듈, 오류가 나도 앱은 계속 실행)"""
import os
import sys

ICON_NAME = "schedule.ico"


def icon_path():
    """schedule.ico 위치: 실행 파일 폴더 -> PyInstaller 내부 폴더 -> 소스 폴더 순서로 찾는다"""
    cands = []
    if getattr(sys, "frozen", False):
        cands.append(os.path.join(os.path.dirname(sys.executable), ICON_NAME))
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            cands.append(os.path.join(meipass, ICON_NAME))
    cands.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ICON_NAME))
    for p in cands:
        if os.path.exists(p):
            return p
    return None


def apply_icon(window):
    """메인 창에 적용하면 이후에 여는 설정창 등 모든 창에도 같은 아이콘이 쓰인다 (Windows)"""
    path = icon_path()
    if not path:
        return False
    try:
        window.iconbitmap(default=path)
        return True
    except Exception:
        try:
            window.iconbitmap(path)
            return True
        except Exception:
            return False
