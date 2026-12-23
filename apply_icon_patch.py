# -*- coding: utf-8 -*-
"""ui_main.py에 아이콘 적용 코드를 넣는다 (한 번만 실행하면 되고, 여러 번 실행해도 안전).
사용: python apply_icon_patch.py            (같은 폴더의 ui_main.py를 수정, ui_main.py.bak 백업)
      python apply_icon_patch.py 파일경로.py"""
import re
import shutil
import sys

target = sys.argv[1] if len(sys.argv) > 1 else "ui_main.py"
src = open(target, encoding="utf-8").read()
if "apply_icon" in src:
    print("이미 적용되어 있습니다:", target)
    sys.exit(0)

m = re.search(r"^import tkinter as tk\s*$", src, re.M)
init = re.search(r"class App\(.*?\):.*?\n    def __init__\(self\):\n        super\(\)\.__init__\(\)\n", src, re.S)
if not m or not init:
    print("수정할 위치를 찾지 못했습니다. 아래 두 줄을 직접 넣어 주세요.")
    print("  1) import 부분에:  from appicon import apply_icon")
    print("  2) App.__init__ 의 super().__init__() 바로 아래:  apply_icon(self)")
    sys.exit(1)

shutil.copy(target, target + ".bak")
out = src[:init.end()] + "        apply_icon(self)            # schedule.ico를 제목 표시줄/작업 표시줄에 표시\n" + src[init.end():]
out = out[:m.end()] + "\nfrom appicon import apply_icon" + out[m.end():]
open(target, "w", encoding="utf-8").write(out)
print("적용 완료:", target, "(백업: " + target + ".bak)")
