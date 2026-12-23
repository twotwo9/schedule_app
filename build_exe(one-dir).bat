@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"
title Schedule App - build (one-dir)

rem ===== 설정 =====
set "APP_NAME=ScheduleApp"
set "ENTRY=main.py"
set "WORK=C:\ScheduleBuild"
set "RELEASE=C:\ScheduleApp"

echo ==================================================
echo  스케줄 관리 프로그램 빌드 (폴더 방식, one-dir)
echo  작업 폴더: %CD%
echo ==================================================

rem ===== 1. Python 찾기 =====
set "PY="
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY (
    where python >nul 2>nul
    if not errorlevel 1 set "PY=python"
)
if not defined PY goto :no_python
%PY% --version
if errorlevel 1 goto :no_python

rem ===== 2. 필요한 소스 파일 확인 =====
set "MISSING="
for %%F in (main.py ui_main.py ui_window.py ui_appearance.py ui_settings.py ui_duty.py ui_quickadd.py ui_calendar.py ui_widgets.py ui_theme.py winapi.py appicon.py db.py settings_io.py duty.py report.py holidays_kr.py timeutil.py) do (
    if not exist "%%F" (
        echo [없음] %%F
        set "MISSING=1"
    )
)
if defined MISSING goto :missing_files

rem ===== 3. 패키지 설치 (인터넷 필요, 이미 설치돼 있으면 건너뜀) =====
echo.
echo [1/4] 필요한 패키지를 설치/갱신합니다...
%PY% -m pip install --upgrade pyinstaller tkcalendar babel openpyxl korean-lunar-calendar
if errorlevel 1 (
    echo [경고] 패키지 설치에 실패했습니다. 인터넷이 없다면 이미 설치된 패키지로 계속 진행합니다.
)
%PY% -m PyInstaller --version >nul 2>nul
if errorlevel 1 goto :no_pyinstaller

rem ===== 4. 빌드 (경로가 길어 생기는 오류를 피하려고 C:\ScheduleBuild 에서 빌드) =====
echo.
echo [2/4] 소스를 %WORK%\src 로 복사하고 PyInstaller로 빌드합니다... (몇 분 걸릴 수 있습니다)
if exist "%WORK%" rmdir /s /q "%WORK%"
mkdir "%WORK%\src" 2>nul
if not exist "%WORK%\src" goto :no_write
robocopy "%~dp0." "%WORK%\src" *.py /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto :copy_failed

rem 아이콘: schedule.ico가 있으면 exe 아이콘과 창 제목 표시줄 아이콘으로 사용
set "ICON_ARGS="
if not exist "%~dp0schedule.ico" goto :skip_icon
copy /y "%~dp0schedule.ico" "%WORK%\src\schedule.ico" >nul
set ICON_ARGS=--icon "%WORK%\src\schedule.ico" --add-data "%WORK%\src\schedule.ico;."
goto :icon_done
:skip_icon
echo [경고] schedule.ico가 이 폴더에 없어 아이콘 없이 빌드합니다.
:icon_done

%PY% -m PyInstaller --noconfirm --clean --onedir --windowed ^
    --name "%APP_NAME%" ^
    --distpath "%WORK%\out" --workpath "%WORK%\work" --specpath "%WORK%\spec" ^
    --hidden-import babel.numbers --collect-data babel --collect-data tkcalendar ^
    --hidden-import korean_lunar_calendar ^
    %ICON_ARGS% ^
    "%WORK%\src\%ENTRY%"
if errorlevel 1 goto :build_failed
if not exist "%WORK%\out\%APP_NAME%\%APP_NAME%.exe" goto :build_failed

rem ===== 5. 실행 폴더로 복사 (기존 데이터 파일은 건드리지 않음) =====
echo.
echo [3/4] 실행 폴더로 복사합니다: %RELEASE%
if not exist "%RELEASE%" mkdir "%RELEASE%" 2>nul
if not exist "%RELEASE%" goto :no_write
robocopy "%WORK%\out\%APP_NAME%" "%RELEASE%" /E /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto :copy_failed

rem 데이터 파일은 실행 폴더에 없을 때만 복사 (덮어쓰지 않음)
echo [4/4] 데이터 파일 확인...
for %%F in (schedule.db settings.json absence_reasons.txt title_presets.txt staff_roster.txt duty_statuses.txt holidays_extra.txt leave_categories.txt leave_quota.txt staff_info.txt leave_records.db) do (
    if exist "%%F" (
        if not exist "%RELEASE%\%%F" (
            copy "%%F" "%RELEASE%\%%F" >nul
            echo   복사: %%F
        ) else (
            echo   유지: %%F ^(실행 폴더에 이미 있음^)
        )
    )
)

echo.
echo ==================================================
echo  빌드 완료
echo  실행 파일: %RELEASE%\%APP_NAME%.exe
echo  이 폴더 전체를 사용할 PC에 복사해서 쓰세요. (임시 빌드 폴더: %WORK%)
echo  schedule.db, settings.json, *.txt는 exe와 같은 폴더에 있어야 합니다.
echo ==================================================
explorer "%RELEASE%"
goto :done

:no_python
echo [오류] Python을 찾을 수 없습니다. python.org에서 설치하고 "Add python.exe to PATH"를 선택하세요.
goto :done
:missing_files
echo [오류] 위 파일이 이 폴더에 없습니다. 모듈 파일을 모두 같은 폴더에 두세요.
goto :done
:no_pyinstaller
echo [오류] PyInstaller를 사용할 수 없습니다. 인터넷에 연결해 다시 실행하세요.
goto :done
:build_failed
echo [오류] 빌드에 실패했습니다. 위 메시지를 확인하세요.
goto :done
:no_write
echo [오류] C:\ 에 폴더를 만들 수 없습니다. 관리자 권한으로 실행하거나, 배치 파일 위쪽의 WORK / RELEASE 경로를 쓰기 가능한 짧은 경로로 바꾸세요.
goto :done
:copy_failed
echo [오류] 파일을 복사하지 못했습니다. 프로그램이 실행 중이면 종료한 뒤 다시 시도하세요.
goto :done

:done
echo.
pause
endlocal
