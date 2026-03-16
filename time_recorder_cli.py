#!/usr/bin/env python3
"""
Pure‑CLI time‑recorder – only the Python standard library.

Features
--------
* SQLite storage (tasks + logs)
* Interactive menu:
    1) List tasks
    2) Add a task
    3) Delete a task
    4) Log time (start/stop timer)
    5) Show recent logs
    6) Export logs to CSV
    7) Quit
* Timer logs store start and optional end timestamps.
*Here’s an updated version of the script that adds:

* **Timer‑style logging** – you start a timer for a task and later stop it, storing a `start_time` and an optional `end_time`.
* **CSV export** – all logs (with computed duration) can be written to a CSV file.
* **Delete‑task** option – removes a task and its associated logs (cascades via a foreign‑key).

```python
#!/usr/bin/env python3

Pure‑CLI time‑recorder – only the Python standard library.

Features
--------
* SQLite storage (tasks + logs)
* Interactive menu:
    1) List tasks
    2) Add a task
    3) Delete a task
    4) Log time (start/stop timer)
    5) Show recent logs
    6) Export logs to CSV
    7) Quit
* Timer logs store start and optional end timestamps.
* Export logs to CSV for external analysis.
"""

import csv
import sqlite3
import sys
from datetime import datetime

DB_FILE = "time_recorder.db"


def get_conn():
    """Create a DB connection with foreign‑key support enabled."""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create the required tables if they do not already exist."""
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id   INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS logs (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id    INTEGER NOT NULL,
                start_time TEXT NOT NULL,
                end_time   TEXT,
                FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
            );
            """
        )
        conn.commit()


def list_tasks():
    """Print all tasks and return the rows."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, name FROM tasks ORDER BY name"
        ).fetchall()
        if not rows:
            print("  (no tasks yet)")
        else:
            for row in rows:
                print(f"  [{row['id']}] {row['name']}")
    return rows


def add_task():
    """Prompt for a task name and insert it."""
    name = input("Enter new task name: ").strip()
    if not name:
        print("  → name cannot be empty")
        return
    try:
        with get_conn() as conn:
            conn.execute("INSERT INTO tasks (name) VALUES (?)", (name,))
            conn.commit()
        print(f'  → task "{name}" added')
    except sqlite3.IntegrityError:
        print(f'  → task "{name}" already exists')


def delete_task():
    """Prompt for a task ID and delete it (cascades logs)."""
    tasks = list_tasks()
    if not tasks:
        return
    try:
        task_id = int(input("Enter task ID to delete: ").strip())
    except ValueError:
        print("  → invalid number")
        return
    if not any(t["id"] == task_id for t in tasks):
        print("  → no such task")
        return
    confirm = input(
        f'  → Are you sure you want to delete task {task_id}? (y/N): '
    ).strip().lower()
    if confirm != "y":
        print("  → deletion cancelled")
        return
    with get_conn() as conn:
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.commit()
    print(f"  → task {task_id} deleted (logs removed)")


def toggle_timer():
    """
    Start a timer for a task, or stop the running timer if one exists.
    A running timer is a log entry with a NULL end_time.
    """
    tasks = list_tasks()
    if not tasks:
        print("  → add a task first")
        return
    try:
        task_id = int(input("Enter task ID to start/stop: ").strip())
    except ValueError:
        print("  → invalid number")
        return
    if not any(t["id"] == task_id for t in tasks):
        print("  → no such task")
        return

    with get_conn() as conn:
        active = conn.execute(
            "SELECT id, start_time FROM logs "
            "WHERE task_id = ? AND end_time IS NULL",
            (task_id,),
        ).fetchone()

        now = datetime.utcnow().isoformat(timespec="seconds")
        if active:
            # Stop the timer
            conn.execute(
                "UPDATE logs SET end_time = ? WHERE id = ?",
                (now, active["id"]),
            )
            conn.commit()
            start = datetime.fromisoformat(active["start_time"])
            end = datetime.fromisoformat(now)
            duration = end - start
            print(
                f"  → stopped timer (duration {duration}) at {now} UTC"
            )
        else:
            # Start a new timer
            conn.execute(
                "INSERT INTO logs (task_id, start_time) VALUES (?, ?)",
                (task_id, now),
            )
            conn.commit()
            print(f"  → started timer at {now} UTC")


def show_logs(limit: int = 10):
    """Display the most recent logs, including duration when available."""
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT l.start_time,
                   l.end_time,
                   t.name AS task_name
            FROM logs l
            JOIN tasks t ON l.task_id = t.id
            ORDER BY l.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    if not rows:
        print("  (no logs yet)")
        return
    print("\nRecent logs (most recent first):")
    for r in rows:
        start = r["start_time"]
        end = r["end_time"] or "(in progress)"
        if r["end_time"]:
            start_dt = datetime.fromisoformat(start)
            end_dt = datetime.fromisoformat(r["end_time"])
            duration = end_dt - start_dt
            dur_str = f" ({duration})"
        else:
            dur_str = ""
        print(f"  {start} → {end} – {r['task_name']}{dur_str}")
    print()


def export_logs_csv():
    """Write all logs to a CSV file (task, start, end, duration)."""
    timestamp = datetime.utcnow().strftime("%d%b%Y_%I-%M%p")
    filename = f"logs_{timestamp}.csv"

    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT l.start_time,
                   l.end_time,
                   t.name AS task_name
            FROM logs l
            JOIN tasks t ON l.task_id = t.id
            ORDER BY l.id
            """
        ).fetchall()
    if not rows:
        print("  (no logs to export)")
        return
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["task_name", "start_time", "end_time", "duration"])
        for r in rows:
            start = r["start_time"]
            end = r["end_time"]
            if end:
                start_dt = datetime.fromisoformat(start)
                end_dt = datetime.fromisoformat(end)
                duration = str(end_dt - start_dt)
            else:
                duration = ""
            writer.writerow([r["task_name"], start, end or "", duration])
    print(f"  → exported {len(rows)} logs to '{filename}'")


def main_menu():
    MENU = """
=== Time Recorder (CLI) ===
1) List tasks
2) Add a task
3) Delete a task
4) Log time (start/stop)
5) Show recent logs
6) Export logs to CSV
7) Quit
Choose an option: """
    while True:
        choice = input(MENU).strip()
        if choice == "1":
            list_tasks()
        elif choice == "2":
            add_task()
        elif choice == "3":
            delete_task()
        elif choice == "4":
            toggle_timer()
        elif choice == "5":
            show_logs()
        elif choice == "6":
            export_logs_csv()
        elif choice == "7":
            print("Good‑bye!")
            sys.exit(0)
        else:
            print("  → unknown option, try again")


if __name__ == "__main__":
    init_db()
    main_menu()