1단계 변경 요약
[새 파일] report.py : 휴가 통계 집계 + 엑셀 출력 (tkinter 미사용, openpyxl만 사용)
[수정] schedule_app.py : DB leave_type 칸 자동 추가, 일정 추가/수정/빠른 추가에 '차감 휴가' 선택칸,
  설정 > 근무자 설정 탭의 '휴가 통계 엑셀 저장' 영역, export_leave_report 메서드
[자동 생성] leave_categories.txt, leave_quota.txt (처음 사용할 때 프로그램 폴더에 생성)
적용: 두 파일을 기존 schedule_app.py와 같은 폴더에 덮어쓰기 (기존 DB는 시작 시 자동 변환)
