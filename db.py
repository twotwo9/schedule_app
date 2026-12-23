# -*- coding: utf-8 -*-
"""SQLite 일정 저장소 (로직 전용, tkinter 미사용)."""
import os
import sqlite3

from settings_io import BASE_DIR

DB_PATH = os.path.join(BASE_DIR, "schedule.db")
FMT = "%Y-%m-%d %H:%M"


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
        if "leave_type" not in cols:
            c.execute("ALTER TABLE events ADD COLUMN leave_type TEXT DEFAULT ''")


def add_event(title, event_dt, memo, has_time, reason="", end_time="", end_date="",
              leave_type=""):
    with db() as c:
        cur = c.execute(
            "INSERT INTO events (title, event_dt, remind_min, memo, alert, reason, end_time, "
            "end_date, leave_type) VALUES (?,?,0,?,?,?,?,?,?)",
            (title, event_dt.strftime(FMT), memo, int(has_time), reason, end_time, end_date,
             leave_type))
        return cur.lastrowid


def update_event(event_id, title, event_dt, memo, has_time, reason="", end_time="",
                 end_date="", leave_type=None):
    """leave_type이 None이면 저장된 차감 휴가 값을 건드리지 않는다"""
    with db() as c:
        if leave_type is None:
            c.execute(
                "UPDATE events SET title=?, event_dt=?, memo=?, alert=?, reason=?, "
                "end_time=?, end_date=? WHERE id=?",
                (title, event_dt.strftime(FMT), memo, int(has_time), reason, end_time,
                 end_date, event_id))
        else:
            c.execute(
                "UPDATE events SET title=?, event_dt=?, memo=?, alert=?, reason=?, "
                "end_time=?, end_date=?, leave_type=? WHERE id=?",
                (title, event_dt.strftime(FMT), memo, int(has_time), reason, end_time,
                 end_date, leave_type, event_id))


def set_leave_type(event_id, leave_type):
    with db() as c:
        c.execute("UPDATE events SET leave_type=? WHERE id=?", (leave_type, event_id))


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
