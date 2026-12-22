4단계: 단일 파일 schedule_app.py를 모듈로 분할 (동작 변경 없음)
실행: python main.py  (schedule_app.py는 main.py를 호출하는 호환용 파일)
로직(tkinter 미사용): db, settings_io, duty, report, holidays_kr, timeutil
화면: main, ui_main(App), ui_window, ui_appearance, ui_settings, ui_duty, ui_quickadd, ui_calendar, ui_widgets, ui_theme, winapi
18개 파일을 같은 폴더(schedule.db, settings.json이 있는 폴더)에 복사. 
